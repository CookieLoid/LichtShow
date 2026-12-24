"""The heart of the server: sound comes in, the cue for this moment is made, and light goes out."""
import asyncio
import collections
import json
import math
import os
import secrets
import time
import traceback

import aiohttp
import numpy as np

import analysis
import band
import config
import features
import genre
import hearing
import meters
import moments
import stages
from config import DEFAULTS, LOCKED, LOOK, MUSIC, PALETTES, PRESETS, SIM, STAGE, VERSION, clean, modern, palettes
from hue import Hue
from journey import Trail
from lamps import Brake, focus_pace
from library import Entry, HEARD, Heard, Learner, Library, REV, is_sample, same, wave
from lyrics import Lyrics
from maths import clamp
from media import Media
from names import Names
from plans import Plans
from preview import Demo, Examples, scene
from show import Show
from spotify import Spotify, song_key
from tuning import Cue, MODES


HUSH = 60  # silence counts as part of the song for this long after the last sound


class Core:
    def __init__(self):
        os.makedirs(config.DATA, exist_ok=True)
        self.path = os.path.join(config.DATA, "config.json")
        try:
            with open(self.path, encoding="utf8") as f:
                c = json.load(f)
        except FileNotFoundError:
            c = {}
        self.cfg = c
        c.setdefault("key", secrets.token_hex(6))
        c.setdefault("cookie", secrets.token_urlsafe(32))
        c.setdefault("presets", PRESETS)
        c["palettes"] = palettes(c.get("palettes"))
        c.setdefault("hue", {})
        c.setdefault("spotify", {})
        if c.get("versie", 1) < 3:  # one time: convert settings from before version 0.1
            c["presets"] = {k: {**LOOK, **modern(v)} for k, v in c["presets"].items()}
            c["settings"] = modern(c.get("settings", {}))
            c["versie"] = 3
        # someone who already linked a bridge gets no beginner explanation
        c.setdefault("setup", bool(c["hue"].get("user")))
        # one time: the app's own names in English
        old = {"Feest": "Party", "Nachtclub": "Nightclub", "Gamen": "Gaming"}
        if any(k in c["presets"] and v not in c["presets"] for k, v in old.items()):
            c["presets"] = {old[k] if k in old and old[k] not in c["presets"] else k: v
                    for k, v in c["presets"].items()}
        self.s = c["settings"] = {**DEFAULTS, **clean(c.get("settings", {})), "panic": False}
        self.s["stage"] = {**STAGE, **self.s["stage"]}
        # after a restart everything stays locked too, and what must come back stays known
        if self.s["focus"]:
            c["before"] = {**{q: self.s[q] for q in LOOK}, **self.only_look(c.get("before"))}
            self.s.update(LOCKED)
        else:
            c.pop("before", None)
        self.save()
        self.hue = Hue(c["hue"], self.save)
        self.sp = Spotify(c["spotify"], self.save)
        self.sp.find = lambda *q: self.lib.alias(*q)
        self.lib = Library(os.path.join(config.DATA, "tracks"), c.get("music") or MUSIC)
        self.stages = stages.Stages(os.path.join(config.DATA, "stages.json"))
        self.plans = Plans(os.path.join(config.DATA, "plans"))  # Spotify's own analysis, via Spicetify
        self.learn = Learner()
        self.live = {"pc": hearing.Live(), "gsm": hearing.Live()}
        self.bars = {"pc": meters.Meters(), "gsm": meters.Meters()}
        self.show, self.lock = Show(), None
        self.brake, self.brake_t = Brake(), 0.0  # Focus: the last brake, right before the real lamps
        self.colours, self.cue, self.known = np.zeros((6, 3)), Cue(), None
        self.gone_key, self.gone = None, (0.0, 0.0)     # what just dropped away in the music, and for which sound
        self.frames = []  # the last frames, for the stage on the page
        # and what else happens on that stage, delayed just like the lamps
        self.scenes = collections.deque(maxlen=100)
        self.demos, self.demo = set(), None  # pages that want to see the demo song
        # pages that show the four modes
        self.viewers, self.examples, self.trial, self.odd = set(), Examples(), Examples(), False
        # when there was last sound while Spotify plays; since when the server has been running
        self.heard_t, self.t0 = time.monotonic(), time.time()
        self.loud_t = time.monotonic()
        self.age = self.age_t = 0.0  # how many seconds of music this show has lasted
        # stopped by yourself? then the show does not restart by itself within the same song
        self.by_hand, self.quiet_t = False, time.monotonic()
        # after an error: until when only by ear counts; which errors were already reported
        self.by_ear, self.told = 0.0, set()
        self.calib = None  # running or last measurement of the speaker delay
        self.queue = []  # calculated light still waiting for a slow speaker
        self.holds, self.clients, self.tasks = {}, set(), set()
        self.heat = 0.74
        self.sp_seen, self.learn_src, self.pairing, self.trail_id = 0, None, None, None
        self.last_ent, self.other, self.good, self.again = None, set(), (None, 0), 0.0
        self.lock_t = -99.0  # when the current song started
        self.watch = {}
        self.ears = {k: genre.Ear() for k in self.live}  # genre of music nobody knows yet
        self.names = Names(os.path.join(config.DATA, "genres.json"))
        # who is on the stage, and what the page already knows about that
        self.band, self.shown = band.Band(), None
        self.lyrics = Lyrics(os.path.join(config.DATA, "lyrics.json"))
        self.spot = None  # (song, position, moment, playing) from last time, to notice seeking
        self.part, self.part_t = None, -99.0  # what has been heard of a song that is not fully known yet
        self.jump_t = -99.0  # when there was last a seek, or another song started
        self.new_t = -99.0  # when Spotify last moved to another song
        self.agent = {}  # what the PC program is listening to
        self.fail, self.wrong, self.mine = 0, False, (None, 0, None, None)
        # title, artist and id playing now, and a signal when that changes
        self.on, self.turn = None, asyncio.Event()
        self.taught = -99.0  # last time a plan learned more
        self.pulse_t = -99.0  # last time of a real beat
        self.beat_key, self.beat_s, self.beat_at = None, 0.0, None  # how long what is playing now already had a beat
        self.media, self.agent_ws = Media(), None  # video or other player on the PC
        self.heard = -99.0  # when there was last sound
        self.felt = None  # the latest verdict on genre and energy

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(self.cfg, f, indent=1)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def spawn(self, coro):
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    def tell(self, where, e):
        """Reports a fault in the log, each kind once."""
        if (where, repr(e)) not in self.told:
            self.told.add((where, repr(e)))
            traceback.print_exception(e)
            print("Fault in", where, "| song:", self.known, flush=True)

    async def keep(self, loop):
        """A background loop never stays down: after a fault it starts again a second later."""
        while True:
            try:
                return await loop()
            except asyncio.CancelledError as e:
                # a page that drops out can cancel what it shares; only stopping the app may end the loop
                if asyncio.current_task().cancelling():
                    raise
                self.tell(loop.__name__, e)
            except Exception as e:
                self.tell(loop.__name__, e)
            await asyncio.sleep(1)

    def source(self, now):
        """Name of the active audio source, or None. The chosen source goes first, the other one steps in."""
        order = ("gsm", "pc") if self.s["source"] == "gsm" else ("pc", "gsm")
        return next((k for k in order if not self.live[k].silent(now)), None)

    def audio(self, kind, x, now):
        lv = self.live[kind]
        lv.floor = 0.75 if self.s["genre"] < 0.3 else 0.0
        first, rows = lv.push(x, now)
        self.bars[kind].feed(x)
        if kind == "pc" and self.media.shown(now, self.sp.playing):
            self.media.audio(lv.time_of(first), rows, features.FPS, lv.last_drop)
        if kind == self.source(now) and self.sp.playing and self.s["remember"] and self.from_spotify(kind, now):
            if self.learn_src != kind:  # never mix two sources in one chunk
                self.learn_src = kind
                self.learn.cut()
            self.learn.audio(lv.time_of(first), rows)

    def from_spotify(self, kind, now):
        """Is this certainly Spotify's sound? Only then may the app learn a Spotify song from it."""
        if self.wrong:
            return False
        return (kind == "gsm"
                or self.agent.get("app") == "spotify" and self.agent.get("state") == "ok"
                and now - self.agent["t"] < 30)

    def entry(self):
        """Analysis of the song Spotify is playing: your own file with the same title and length, or what was learned
        before. Your own file is complete, clean and knows its genre. Only if it turns out to be another version
        does the learned data count."""
        t = self.sp.track
        if not t:
            return None
        if self.mine[:2] != (t["id"], self.lib.gen) or self.mine[3] != (t["name"], t["artist"]):
            self.mine = (t["id"], self.lib.gen, self.lib.own(t["name"], t["artist"], t["dur"]),
                    (t["name"], t["artist"]))
        e, own = self.lib.items.get("spotify:" + t["id"]), self.mine[2]
        if e:
            return own if own and t["id"] not in self.other and not e.meta.get("anders") else e
        # Spotify's own analysis, only if you want it
        plan = self.plans.items.get(t.get("real") or t["id"]) if self.s["spotify_data"] else None
        if self.part and self.part.tid == t["id"] and self.sp.position(time.monotonic()) < self.part.until - 2:
            plan = self.part  # this part has been heard before
        if t["id"] in self.other:
            return plan
        return own or plan

    def fits(self, sc):
        """The sound matches your own file. A few clear matches: then it is the same version, and later at most other
        sound interferes."""
        tid = self.sp.track["id"]
        self.good = (tid, (self.good[1] if self.good[0] == tid else 0) + (sc > 0.5))
        if self.good[1] >= 4:
            self.other.discard(tid)

    async def heard_before(self, now):
        """Rewound in a song that is not fully known yet: use what has already been heard of it."""
        t, pos = self.sp.track, self.sp.position(now)
        if not self.s["remember"] or self.learn.track is None or self.learn.track["id"] != t["id"] or now - self.part_t < 4 \
                or self.part and self.part.tid == t["id"] and pos < self.part.until - 2:
            return
        self.part_t = now
        v = await asyncio.to_thread(self.learn.ahead, pos)
        if v and v[1] > 0.3 and v[2] - pos > 15:
            a = await asyncio.to_thread(self.lib.work, analysis.analyse_track, v[0])
            e = await asyncio.to_thread(Heard(t, v[0], a, v[2]).keep, True)
            if self.sp.track and self.sp.track["id"] == t["id"]:
                self.part = e

    def clock(self):
        """(entry, time of 0:00, 'klok') according to Spotify; the median damps the jitter. None if there is no
        analysis of this song yet, for example because Spotify just moved to another song."""
        ent = self.entry()
        if ent is None:
            return None
        o = (self.learn.offs[-7:]
                if self.learn.track and self.sp.track and self.learn.track["id"] == self.sp.track["id"] else [])
        nul = self.sp.pos_t - self.sp.pos
        mid = -float(np.median(o)) if o else nul
        # just seeked: the old measurements no longer count
        return ent, (nul if abs(mid - nul) > 1.5 else mid), "klok"

    def jumped(self, now):
        """Someone seeked: follow the new spot right away. The sound from before says nothing about where we are now.
        """
        self.jump_t = now
        self.lock = self.clock()
        self.learn.jumped(now)
        for lv in self.live.values():
            if self.sp.position(now) < 10:  # from the start: the story starts over too
                lv.trail = Trail(lv.trail.song + 1)
            lv.fresh()

    def moved(self, now):
        """Was there a seek in the song? Also applies to a song the app does not know yet."""
        t, on, pos, old = self.sp.track, self.sp.playing, self.sp.position(now), self.spot
        same = bool(t and old and old[0] == t["id"])
        # paused: remember where it stopped
        self.spot = (t and t["id"], pos if on or not same else old[1], now, on)
        if not same or not on:
            return False
        # pause and resume sometimes arrive seconds later
        return abs(pos - old[1] - (now - old[2]) * old[3]) > (2 if old[3] else 8)

    # --- song recognition -------------------------------------------------
    async def matcher(self):
        """Keeps track of which known song is playing and at what position."""
        miss = 0
        while True:
            try:
                # another song: do not wait for the next round
                await asyncio.wait_for(self.turn.wait(), 1.5)
            except TimeoutError:
                pass
            self.turn.clear()
            try:
                now = time.monotonic()
                if self.sp.seen != self.sp_seen or (self.learn.track and not self.sp.track):
                    self.sp_seen = self.sp.seen
                    tid = self.sp.track and song_key(self.sp.track["name"], self.sp.track["artist"])
                    if tid and tid != self.trail_id:  # a new song starts a new story
                        self.trail_id = tid
                        self.jump_t = self.new_t = now  # what was just heard was the previous song
                        for lv in self.live.values():
                            lv.trail = Trail(lv.trail.song + 1)
                            lv.fresh(min(max(self.sp.position(now), 0), 10), new=True)
                    tr = self.sp.track if self.sp.playing else None
                    old = self.lib.items.get("spotify:" + tr["id"]) if tr else None
                    done = self.learn.spotify(tr, self.sp.pos, self.sp.pos_t, old and old.F)
                    if done and self.s["remember"]:
                        t, F = done
                        # another version has the same genre too
                        own = self.lib.own(t["name"], t["artist"], t["dur"])
                        diff = bool(own) and not await asyncio.to_thread(same, F, own.F)
                        (self.other.add if diff else self.other.discard)(t["id"])
                        await asyncio.to_thread(self.lib.add, "spotify:" + t["id"], t["name"], t["artist"],
                                "spotify", F, heard=HEARD,
                                                anders=diff, genre=own.meta.get("genre", "") if own else "")
                src = self.source(now)
                pid = self.sp.track and self.s["spotify_data"] and (self.sp.track.get("real") or self.sp.track["id"])
                if pid and pid not in self.plans.items:
                    await asyncio.to_thread(self.plans.load, pid)
                if self.sp.playing and self.sp.track:
                    known = self.entry()
                    if known is None or known.meta["source"] == "plan":
                        await self.heard_before(now)
                ent = self.entry() if self.sp.playing else None
                if ent and ent.meta["source"] != "plan" and ent.meta.get("rev") != REV and ent is not self.last_ent:
                    ent = await asyncio.to_thread(self.lib.renew, ent)  # the playing song gets priority
                if ent is not self.last_ent:
                    self.last_ent, self.fail, self.wrong = ent, 0, False
                    self.lock_t = self.jump_t = now
                    self.lock = None
                    if ent:  # start right away with the advance analysis; the sound only fine-tunes later
                        if ent._F is None:
                            await asyncio.to_thread(ent.keep, True)
                        self.lock = self.clock()
                # the playing song gets a new analysis first, also when it was recognised by ear
                if self.lock and self.lock[0].meta["source"] != "plan":
                    was = self.lock[0]
                    now_e = self.lib.items.get(was.meta["id"])
                    if now_e and now_e.meta.get("rev") != REV:
                        now_e = await asyncio.to_thread(self.lib.renew, now_e)
                    if now_e and now_e is not was:
                        if now_e._F is None:
                            await asyncio.to_thread(now_e.keep, True)
                        if self.lock and self.lock[0] is was:
                            self.lock = (now_e, *self.lock[1:])
                        if self.last_ent is was:
                            self.last_ent = ent = now_e
                playing = self.lock and self.lock[0]
                for e in list(self.lib.items.values()):
                    if e._F is not None and e is not ent and e is not playing:
                        e.keep(False)
                if ent and ent._F is None:
                    await asyncio.to_thread(ent.keep, True)
                if ent and ent.meta["source"] == "plan":  # exact position from Spotify itself
                    self.lock, self.fail, self.wrong = self.clock(), 0, False
                    if (src and self.from_spotify(src, now) and now - self.taught > 4 and self.learn.track
                            and (self.learn.track.get("real") or self.learn.track["id"]) == ent.tid):
                        self.taught = now  # from what has been heard, the plan learns what is still coming
                        v = self.learn.view()
                        new = v and await asyncio.to_thread(ent.teach, *v)
                        if new and self.sp.track and (self.sp.track.get("real") or self.sp.track["id"]) == new.tid:
                            self.plans.put(new.tid, new)
                            self.last_ent, self.lock = new, (new, *self.lock[1:])
                    continue
                if src is None:
                    # no sound: only on Spotify's clock. If the sound just dropped out, it was probably paused: wait
                    # for word from Spotify
                    self.lock = self.clock() if ent and now - self.heard > 2 else None
                    continue
                lv = self.live[src]
                span = min(10.0, now - (self.jump_t if ent else self.new_t) - 0.5)
                if span < 6 and not ent:
                    # too soon after a change: otherwise the app recognises the previous song again
                    self.lock = None
                    continue
                if span < 6 and self.lock and self.lock[2] == "klok" and not lv.silent(now):
                    self.lock = self.clock()  # not enough heard since the seek to compare yet
                    continue
                L = lv.F[-int(max(span, 6) * features.FPS):].copy()
                t0 = lv.time_of(lv.count - len(L))
                if lv.silent(now) or len(L) < 6 * features.FPS:
                    self.lock = None
                    continue
                own = (self.mine[2] if self.sp.playing and self.sp.track and self.mine[0] == self.sp.track["id"]
                        else None)
                if own and ent is not own and self.mine[0] in self.other and now - self.again > 4:
                    self.again = now  # judged too fast after all? Then your own file comes back
                    self.fits(
                            (await asyncio.to_thread(analysis.align, L, own.F,
                                self.sp.position(t0) * features.FPS - 200,
                            self.sp.position(t0) * features.FPS + 200))[1])
                if self.lock and self.lock[2] == "geluid" and (not ent or self.lock[0] is ent):
                    e, off, _ = self.lock
                    c = (t0 - off) * features.FPS
                    k, sc, _ = await asyncio.to_thread(analysis.align, L, e.F, c - 15, c + 16)
                    if e is own:
                        self.fits(sc)
                    if sc > 0.35:
                        self.lock, miss = (e, off + 0.5 * (t0 - k / features.FPS - off), "geluid"), 0
                        continue
                    miss += 1
                    if miss < 3 and t0 - off < e.a["dur"] - 8:
                        continue
                    self.lock = None
                miss = 0
                if ent:
                    c = self.sp.position(t0) * features.FPS
                    k, sc, _ = await asyncio.to_thread(analysis.align, L, ent.F, c - 200, c + 200)
                    if ent is own:
                        self.fits(sc)
                    if sc > 0.42:
                        self.lock, self.fail, self.wrong = (ent, t0 - k / features.FPS, "geluid"), 0, False
                        continue
                    self.fail += 1
                    sure = src == "pc" and self.agent.get("app") == "spotify" and now - self.agent["t"] < 30
                    if sure and ent.meta["source"] == "bestand" and self.fail >= 8 \
                            and not (self.good[0] == self.sp.track["id"] and self.good[1] >= 4):
                        old = self.lib.items.get("spotify:" + self.sp.track["id"])
                        if old and not old.meta.get("anders") and await asyncio.to_thread(same, old.F, ent.F):
                            # what was learned before proves it is the same version
                            self.good = (self.sp.track["id"], 4)
                            continue
                        # your own file is another version: follow live and learn again
                        self.other.add(self.sp.track["id"])
                        self.lock, self.wrong = None, False
                        continue
                    self.wrong = self.fail >= 4  # 6 s of something other than what Spotify plays
                    self.lock = self.clock()  # the advance analysis goes first, on Spotify's clock
                    continue
                best = await asyncio.to_thread(self.search, L, 60 * features.FPS / lv.period)
                self.lock = (best[0], t0 - best[1] / features.FPS, "geluid") if best else None
            except Exception as e:  # the show must keep running
                print("Recognition:", type(e).__name__, e)

    def search(self, L, bpm):
        """Matches the fragment against songs with the same tempo; only a clear winner counts."""
        res = []
        near = [e
                for e in self.lib.items.values() if not is_sample(e.meta)
                and any(abs(bpm * m / e.a["bpm"] - 1) < 0.015 for m in (0.5, 1, 2))]
        for e in near[:150]:
            time.sleep(0.001)  # let the light loop go first
            k, sc, second = analysis.align(L, e.F)
            res += [(sc, k, e), (second, -1, e)]
        res.sort(key=lambda r: -r[0])
        if res and res[0][0] > 0.55 and res[0][1] >= 0 and res[0][0] - res[1][0] > 0.08:
            return res[0][2].keep(True), res[0][1]
        return None

    # --- light loop -------------------------------------------------------
    def make_cue(self, now):
        t = now + self.s["latency_ms"] / 1000
        src = self.source(now)
        n = self.sp.track and (self.sp.track["id"], self.sp.track["name"], self.sp.track["artist"])
        # another song: drop the previous one right away, also when skipping quickly
        if n != self.on:
            if self.on and n and n[1:] != self.on[1:]:
                self.lock = None
            self.on = n
            self.turn.set()
        if self.moved(
                now) or self.lock and self.lock[2] == "geluid" and self.lock[0] is self.last_ent and self.sp.playing and self.sp.track and now - self.sp.pos_t < 20 \
                and abs(now - self.lock[1] - self.sp.position(now)) > 2:
            self.jumped(now)
        lock = self.lock
        if src:
            self.heard = now
        paused = src == "pc" and self.sp.linked(now) and not self.sp.playing
        if not src and lock and lock[2] == "geluid":
            lock = None  # music stopped
        elif lock and lock[2] == "klok" and not self.sp.playing:
            lock = None
        if lock and lock[0].meta["source"] == "plan" and src and self.from_spotify(src, now):
            # the app hears the music: then its own analysis leads. What Spotify knows itself is only a fallback
            lock = None
        if lock:
            pos = t - lock[1]
            if 0 <= pos <= lock[0].a["dur"] + 1:
                self.known = lock[0].meta["title"] or (self.sp.track or {}).get("name") or "?"
                c = Cue(t=now, **lock[0].cue(pos))
                # never heard: the drop is an estimate
                if lock[0].meta["source"] == "plan" and lock[0].sure is None:
                    c.to_drop, c.dark = None, False
                return c
        self.known = None
        lv = self.live.get(src)
        # we just heard it: this is silence within the song, or the end
        if lv is None and self.sp.playing and now - self.heard < HUSH:
            return Cue(t=now, club=0.0, drive=0.0, pulse=False, level=0.05, power=0.0, bare=1.0, gap=1.0)
        if lv is None and self.sp.playing:  # music we cannot hear and do not know: calmly moving light
            return Cue(t=now, club=0.0, drive=0.0, pulse=False, level=0.6)
        if lv is not None:
            self.count_beat(lv, now)
        # Spotify paused: music from e.g. YouTube counts, talking or game sound does not. The longer there was music,
        # the longer a break may last: a break in a DJ set is not silence.
        if lv is None or (paused and now - self.pulse_t > self.patience(now)):
            self.beat_s = 0.0
            return Cue(t=now, section="stil", level=0.4)
        return self.live_cue(lv, t, now)

    def count_beat(self, lv, now):
        m = self.media.cur if self.media.shown(now, self.sp.playing) else None
        key = (self.agent.get("app") or "", m["id"] if m else "")
        if key[0] and key != self.beat_key:  # ander programma of andere video: opnieuw beginnen
            self.beat_key, self.beat_s = key, 0.0
            lv.fresh(new=True)
        if lv.pulse:
            self.pulse_t = now
            self.beat_s += min(max(now - self.beat_at, 0), 0.2) if self.beat_at is not None else 0
        self.beat_at = now

    def patience(self, now):
        """How many seconds without a beat still belong to the music: 20, and more the longer there had been a beat.
        """
        video = self.media.shown(now, self.sp.playing) and self.media.cur["playing"]
        return min(20 + self.beat_s, 180 if video else 60)

    async def genre_loop(self):
        """Listens along for which genre is playing, separate from the lamps so they never stutter."""
        while True:
            await asyncio.sleep(0.5)
            try:
                src = self.source(time.monotonic())
                e = self.sounding()
                if src and e:
                    self.ears[src].known(e.energy)  # what comes next starts with what is playing now
                elif src:
                    await asyncio.to_thread(self.ears[src].step, self.live[src])
                    self.live[src].heavy = self.ears[src].now
                if src or e:
                    await asyncio.to_thread(self.perform, time.monotonic(), src, e)
            except Exception as e:
                print("Genre:", type(e).__name__, e)

    def perform(self, now, src, e):
        """Decides who is on the stage. A known song is judged in one go, the rest while it plays."""
        md, t, lv = self.media.shown(now,
                self.sp.playing), self.sp.track if self.sp.playing else None, self.live.get(src)
        self.band.step(now, t["id"] if t else self.media.cur["id"] if md else (src, lv and lv.born), self.feel()[1],
                e and e.energy, e and e.played, (lv.F, lv.count, lv.born) if lv else None,
                       (e.like if e else self.ears[src].what if src else None) or None)

    def sounding(self):
        """The known song playing now, if its sound has really been heard or read."""
        if self.wrong:  # the sound does not match the title: then what the app hears wins
            return None
        e = self.lock[0] if self.known and self.lock else None
        return e if e and e.energy is not None and e.meta.get("source") != "plan" else None

    def feel(self):
        """(energy, genres) of what is playing now."""
        now = time.monotonic()
        e, src = self.sounding(), self.source(now)
        if not e and not src and self.felt and now - self.heard < HUSH:
            return self.felt  # the song goes quiet for a moment or fades out: then it stays what it was
        energy = e.energy if e else self.ears[src].now if src else 0.85
        t = self.sp.track if self.sp.playing else None
        tags = (self.names.of(t.get("lead"), t.get("album"), t.get("name"),
                energy if e or src and self.ears[src].sure > 0.4 else None)
                if t and self.s["lookup"] and not self.wrong else [])
        # own file: the folder already says how energetic it is, the database at most more precisely what it is
        if e and e.genres:
            level = genre.named(*e.genres)[0]
            near = [n
                    for n, _ in tags if genre.exact(n) == 1 and abs(genre.named(n)[0] - level) < 0.13
                    and genre.norm(n) not in map(genre.norm, e.genres)]
            self.felt = energy, near[:1] + e.genres
        else:
            self.felt = genre.tagged(energy, tags)
        return self.felt

    def picture(self, now):
        """The picture the LED screen may show now, because the song sings about it; usually ""."""
        if self.media.shown(now, self.sp.playing):
            return (self.lyrics.at("", self.media.cur.get("name", ""), self.media.at(now), self.cue, False)
                    if self.media.cur["playing"] else "")
        t = self.sp.track
        if not t or not self.sp.playing or self.wrong:
            return ""
        return self.lyrics.at(t.get("lead"), t.get("name"), self.sp.position(now), self.cue, self.s["lyrics"])

    async def names_loop(self):
        """Looks up the genre of song, artist and album, and the pictures for the lyrics, each only if it is turned
        on."""
        while True:
            await asyncio.sleep(1)
            t = self.sp.track
            if self.s["lookup"] and self.sp.playing and t and t.get("lead"):
                try:
                    await self.names.look(t["lead"], time.monotonic(), t.get("album", ""), t.get("name", ""))
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError) as e:
                    print("Genre lookup:", type(e).__name__)
            if self.s["lyrics"] and self.sp.playing and t and t.get("lead"):
                try:
                    await self.lyrics.look(t["lead"], t.get("name", ""), t.get("dur") or 0,
                            time.monotonic())
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError) as e:
                    print("Lyrics lookup:", type(e).__name__)

    def live_cue(self, lv, t, now):
        """State by ear only."""
        beat, ph, bpm = lv.count_at(t)
        # special moments: a swelling voice, a wall of guitars, a drum hit
        mo = self.watch.setdefault(id(lv), moments.Watch())
        if len(lv.F):
            mo.step(lv.F, lv.count, lv.born or 0)
        f = lv.F[-3:, 8].max() / mo.high
        ear = next((o for k, o in self.ears.items() if self.live[k] is lv), None)
        climb, d = lv.climb if lv.section in ("break", "build") else None, mo.hit
        held = climb and climb.held  # after a fake peak everything holds back until the bass returns
        drum = (d[0], (lv.count - d[0]) / features.FPS, d[1]) if d and lv.count - d[0] < 50 else None
        # new sound comes in ten times a second, a cue goes out fifty times
        key = lv, lv.count, moments.span_of(bpm)
        if key != self.gone_key:
            self.gone_key, self.gone = key, moments.gone(lv.F, len(lv.F), key[2]) if len(lv.F) else (0.0, 0.0)
        kaal, gat = self.gone
        note, tune = lv.tones.at((t - lv.time_of(0)) * features.FPS)
        return Cue(t=now, step=lv.step, note=note, tune=tune, air=mo.air, toll=mo.toll, bare=kaal, gap=gat,
                lean=lv.ahead.lean(), power=lv.ahead.power(),
                good=lv.ahead.feel.good if lv.section == "build" or climb and climb.run else 0.5,
                omen=lv.ahead.omen(), mid=lv.mid, swell=lv.swell(t), wall=mo.wall, bloom=mo.voice, drum=drum,
                lift=ear.lift if ear else 0.0, force=ear.past[-1] if ear and ear.past else 0.0,
                zest=ear.nature[0] if ear else 0.0, busy=ear.nature[1] if ear else 0.4,
                vim=ear.nature[2] if ear else 0.0, riff=ear.riff if ear else 0.0, club=lv.style, drive=lv.drive,
                section=lv.section, held=held, run=climb.run if climb else 0.0, beat=beat, phase=ph, bpm=bpm,
                   level=lv.level(), since_kick=now - lv.last_kick, since_drop=now - lv.last_drop,
                   progress=max(min(1.0, 0.85 * lv.brain.near + 0.2 * lv.tension * lv.swell(t)), 0.75 * climb.run)
                       if lv.section == "build" and held is None else 0,
                       tension=lv.tension if lv.section in ("break", "build") else 0,
                   **lv.trail.at(), dark=lv.section == "build" and lv.level() < 0.12, flash=lv.flash,
                       pace=lv.pace * (1 if lv.seen > 40 else 0.3), high=clamp(f, 0, 1), pulse=lv.pulse,
                   change=lv.change(), pattern=lv.pattern, big=lv.big, hit=lv.ear.at(t) if held is None else None,
                   boom=(lv.boom[0], t - lv.boom[0], lv.boom[1])
                       if lv.boom and held is None and 0 <= t - lv.boom[0] < 2 else None)

    def delayed(self, out, now, direct=False):
        """Holds the light back a moment for a Bluetooth speaker. A microphone hears that speaker itself, so not
        there."""
        d = self.s["delay_ms"] / 1000
        if direct or not d or self.source(now) == "gsm":
            self.queue = []
            return out
        self.queue.append((now, out))
        while len(self.queue) > 1 and self.queue[1][0] <= now - d:
            self.queue.pop(0)
        old = self.queue[0]
        return old[1] if old[0] <= now - d and len(old[1]) == len(out) else np.zeros_like(out)

    def calibrate(self, now):
        """Compares PC and microphone until two measurements in a row say the same."""
        c = self.calib
        if not c or c["state"] != "bezig":
            return
        pc, mic = (not self.live[k].silent(now) for k in ("pc", "gsm"))
        dur = now - c["t0"]
        if not (pc and mic):
            c["text"] = "Waiting for " + ("the microphone" if pc else "sound from your PC")
            c["since"] = now
        elif now - c["since"] >= 7:
            c["text"] = "Comparing the speaker with your PC"
            d, sure = hearing.speaker_delay(self.live["pc"], self.live["gsm"], now, min(now - c["since"] - 0.5, 30))
            if sure > 1.12 and c["last"] is not None and abs(d - c["last"]) < 0.03:
                ms = 0 if d < 0.04 else int(round(d * 100) * 10)
                self.s["delay_ms"] = min(ms, 1500)
                self.save()
                c.update(state="klaar", text=f"Set to {self.s['delay_ms']} ms")
                return
            c["last"] = d if sure > 1.12 else None
        else:
            c["text"] = "Listening"
        if dur > 60:
            c.update(state="mislukt",
                    text="No clear measurement. Turn the music up, hold your phone closer to the speaker or pick another song.")

    async def calib_loop(self):
        while True:
            try:
                self.calibrate(time.monotonic())
            except Exception as e:
                print("Measuring the delay:", type(e).__name__, e)
            await asyncio.sleep(1)

    async def lights(self):
        nxt = time.monotonic()
        while True:
            now = time.monotonic()
            try:
                n = len(self.lamps())
                self.cue = self.sound_cue(now) if now < self.by_ear else self.make_cue(now)
                e, names = self.feel()
                self.cue.vim = genre.lively(names, self.cue.vim)
                want = genre.heat(e, self.cue.vim, names)
                # a new genre verdict slides in, without a jolt
                self.heat += clamp(want - self.heat, -0.01, 0.01)
                self.cue.heat = self.heat
                self.cue.zest = genre.groovy(names, self.cue.zest)
                self.cue.edge = genre.edge(names)
                bad = [k for k, v in vars(self.cue).items() if isinstance(v, float) and not np.isfinite(v)]
                if bad:
                    raise ValueError("not a number: " + ", ".join(bad))
                hold = None if self.s["focus"] else next(iter(self.holds.values()), None)
                self.auto(now)
                if self.s["running"] or self.s["panic"]:
                    out = self.render(now, n, hold)
                    self.colours = self.braked(self.delayed(out, now, direct=self.s["panic"] or bool(hold)), now)
                    self.hue.send(self.colours)
                else:
                    self.colours, self.queue = np.zeros((n, 3)), []
                    # the lamps are no longer listening: a new start fades up calmly from the dark
                    if not self.hue.proc:
                        self.brake.last = self.colours
            except Exception as e:
                self.rescue(e, now, n)
            on = self.s["running"] and not self.s["panic"]
            self.scenes.append((now,
                    scene(self.cue, self.picture(now), self.show.extra.now if on and not self.s["focus"] else None),
                    self.show.beam if on else None, self.show.motion.aim if on and self.moving() else None))
            self.odd = not self.odd
            if self.viewers and self.odd:
                try:
                    self.examples.step(self.cue, min(6, max(1, sum(q["on"] for q in self.lamps()))), self.s,
                            self.media.colours() if self.media.shown(now, self.sp.playing) else self.sp.palette, now,
                            self.show)
                except Exception as e:  # a preview must never disturb the real lamps
                    self.examples = Examples()
                    if repr(e) not in self.told:
                        self.told.add(repr(e))
                        traceback.print_exception(e)
            self.frames = [*self.frames[-1:], (np.clip(self.colours, 0, 1) * 255).astype(int).tolist()]
            nxt = max(nxt + 0.02, now)
            await asyncio.sleep(max(0, nxt - time.monotonic()))

    def aging(self, now):
        """Counts how long the show has been running. A stage can have something in store after a few hours (see
        blaze.js); what has started continues through silence. A new evening starts over: after stopping the show,
        or after an hour without music."""
        dt, self.age_t = min(max(now - self.age_t, 0), 1), now
        if not self.s["running"] or now - self.loud_t > 3600:
            self.age = 0.0
        elif self.cue.section != "stil" or 0 <= self.age - self.fate() < 90:
            self.age += dt

    def fate(self):
        d = self.stages.all.get(self.s["stage"]["set"]) or {}
        return d["after"]["hours"] * 3600 if "after" in d else math.inf

    def auto(self, now):
        """Starts the show by itself when music plays, and stops it after a long silence. If you stop it yourself,
        you stay in charge until the music ends."""
        self.aging(now)
        if self.cue.section != "stil":
            if (self.s["autostart"] and not self.s["running"] and not self.s["panic"] and not self.by_hand
                    and now - self.quiet_t > 1.5):
                self.s["running"] = True
                self.save()
            self.loud_t = now
            return
        if now - self.loud_t > 8:
            self.by_hand, self.quiet_t = False, now
        if self.s["stop_after"] and self.s["running"] and now - self.loud_t > 60 * self.s["stop_after"]:
            self.s["running"] = False
            self.save()

    def render(self, now, n, hold=None):
        L = self.lamps()
        on = [i for i, q in enumerate(L) if q["on"]] if n == len(L) else list(range(n))
        out = self.show.render(self.cue, len(on), self.s,
                self.media.colours() if self.media.shown(now, self.sp.playing) else self.sp.palette, hold)
        if not np.isfinite(out).all():
            raise ValueError("light is not a number")
        full = np.zeros((n, 3))  # a lamp that is off stays dark; the show spreads over the others
        full[on] = out
        return full

    def moving(self):
        """Do the spots on the stage turn? Not in Focus, not when Motion is set to still, and not when the spots are
        stuck."""
        return not self.s["focus"] and self.s["stage"]["moving"] and self.s["stage"]["motion"] != "still"

    def braked(self, out, now):
        """In Focus nothing can startle the real lamps: not a lamp that joins, an error, a start or another delay
        either. Outside Focus the light passes through here unchanged."""
        dt, self.brake_t = clamp(now - self.brake_t, 0, 0.04), now
        if self.s["focus"]:
            return self.brake.apply(out, dt, *focus_pace(self.s["intensity"])).copy()
        self.brake.last = np.array(out, float)
        return out

    @staticmethod
    def only_look(d):
        return {k: v for k, v in clean(d if isinstance(d, dict) else {}).items() if k in LOOK}

    def look(self):
        """What the show looks like. In Focus, for what is locked, your own choice from before counts, so a mood does
        not lose it."""
        s = {q: self.s[q] for q in LOOK}
        return {**s, **{q: self.cfg["before"][q] for q in LOCKED}} if self.s["focus"] else s

    def take(self, v):
        """Takes over checked settings; what Focus locks stays locked."""
        if "stage" in v:
            v["stage"] = {**self.s["stage"], **v["stage"]}
        if self.s["focus"]:
            v = {**{q: x for q, x in v.items() if q != "stage"}, **LOCKED}
        self.s.update(v)

    def focus(self, on):
        """Turns Focus on or off. On remembers how everything was, off restores exactly that."""
        if on == self.s["focus"]:
            return
        if on:
            self.cfg["before"] = {q: self.s[q] for q in LOOK}
            self.holds.clear()
            self.s.update(LOCKED, focus=True, intensity=min(self.s["intensity"], MODES["calm"]))
        else:
            self.s.update(self.only_look(self.cfg.pop("before", None)), focus=False)

    def whole(self):
        """The settings for a backup: with Focus on it contains what must come back after Focus."""
        return {**self.s, **(self.cfg["before"] if self.s["focus"] else {})}

    def lamps(self):
        """Every lamp of the chosen zone, from left to right: id, name and whether it takes part."""
        off = set(self.cfg["hue"].get("off", []))
        L = self.hue.lamps or [{"id": f"voorbeeld{i}", "name": f"Light {i + 1}"} for i in range(6)]
        return [dict(q, on=q["id"] not in off) for q in L]

    def sound_cue(self, now):
        """Without advance analysis: only what can be heard now."""
        src = self.source(now)
        return (self.live_cue(self.live[src], now + self.s["latency_ms"] / 1000, now) if src
                else Cue(t=now, section="stil", level=0.4))

    def rescue(self, e, now, n):
        """An error must never freeze the lamps: start with a clean show and follow only by ear for 10 s."""
        if str(e) not in self.told:
            self.told.add(str(e))
            traceback.print_exception(e)
            print("Light loop:", type(e).__name__, e, "| song:", self.known, flush=True)
        self.by_ear, self.show = now + 10, Show()
        try:
            self.cue = self.sound_cue(now)
            if self.s["running"] or self.s["panic"]:
                self.colours = self.braked(self.delayed(self.render(now, n), now), now)
                self.hue.send(self.colours)
        except Exception:
            self.colours, self.by_ear = np.zeros((n, 3)), 0.0

    async def hue_loop(self):
        while True:
            try:
                want = (self.s["running"] or self.s["panic"]) and not SIM
                if want:
                    await self.hue.start()
                    await self.hue.check()
                elif self.hue.proc:
                    await self.hue.stop()
            except Exception as e:
                self.hue.status = f"error: {type(e).__name__}"
                print("Hue:", type(e).__name__, e)
            await asyncio.sleep(0.5)

    def state(self):
        now, c, sp = time.monotonic(), self.cue, self.sp
        src = self.source(now)
        md = self.media if self.media.shown(now, sp.playing) else None
        if src or not sp.playing:
            self.heard_t = now
        look = self.look()
        return dict(
            video=md and dict(app=self.agent.get("app") or "", seek=md.cur["seek"] and md.cur["dur"] > 0),
            settings=self.s, version=VERSION, setup=self.cfg["setup"],
                doing=self.show.doing(self.cue) if self.s["running"] else "", beat=bool(c.pulse),
                age=round(self.age, 1),
            presets=[dict(name=k, intensity=v.get("intensity", 1), palette=v.get("palette"),
                on=all(look[q] == v[q] for q in LOOK if q in v))
                for k, v in self.cfg["presets"].items()],
            palettes=[dict(name=k, colors=v) for k, v in self.cfg["palettes"].items()], palettes_max=PALETTES,
                stages=self.stages.rev,
            colours=(np.clip(self.show.scene.pal[:6], 0, 1) * 255).astype(int).tolist()
                if hasattr(self.show, "scene") else [],
                rising=bool(c.run),
            music=dict(path=self.lib.music or "", ok=bool(self.lib.music) and os.path.isdir(self.lib.music)),
            track=md.track() if md
                else sp.track and {k: sp.track[k] for k in ("id", "name", "artist", "art", "dur")},
                playing=md.cur["playing"] if md else sp.playing,
            pos=round(md.at(now), 2) if md else round(max(0.0, sp.position(now)), 2) if sp.track else None,
                shuffle=sp.shuffle, repeat=sp.repeat,
            control=md.cur["pause"] and self.agent_ws is not None if md
                else self.agent_ws is not None if sp.at_pc(now) else sp.can_control,
            agent={k: self.agent.get(k) for k in ("state", "app", "dev", "outs")}
                if self.agent and now - self.agent["t"] < 30 else None,
            wrong=self.wrong, level=round(float(c.level), 2),
            known=self.known, plan=bool(self.lock and self.lock[0].meta["source"] == "plan"),
                origin=self.lock[0].meta["source"] if self.lock and self.known else None,
                sync=self.lock[2] if self.lock and self.known else None,
            learning=round(self.learn.cover(), 2) if sp.playing and self.learn.rows else None,
            silent=now - self.heard_t > 12, feather=round(self.show.feather, 2), heat=round(float(self.heat), 2),
                pairing=self.pairing["code"] if self.pairing and not self.pairing["ok"] else None,
            source=src, connected={k: now - v.last_rx < 1.5 for k, v in self.live.items()},
            section=c.section, club=round(c.club * (0.1 + 0.9 * c.drive), 2), style=round(c.club, 2),
                bpm=round(c.bpm),
            # None as long as it is not certain
            tempo=round(c.bpm * (0.5 if self.lock[0].a.get("half") else 1)) if self.known and self.lock
                else self.live[src].bpm() if src else None,
            # only for what is not fully known yet
            ahead=self.live[src].ahead.sketch()
                if src and (md.cur["playing"] if md else sp.playing)
                and (not self.known or self.lock and self.lock[0].meta["source"] == "gehoord")
                else None,
            to_drop=c.to_drop and round(c.to_drop, 1), genre=self.genre_text(),
            hue=dict(status="simulatie" if SIM else self.hue.status, ip=self.cfg["hue"].get("ip"),
                paired=bool(self.cfg["hue"].get("user")),
                     areas=[{k: a[k] for k in ("id", "name", "n")} for a in self.hue.areas],
                         area=self.cfg["hue"].get("area"), lamps=self.lamps()),
            spotify=dict(status=sp.status, client_id=self.cfg["spotify"].get("client_id", ""),
                         linked=bool(self.cfg["spotify"].get("refresh")), pc=sp.at_pc(now)),
            calib=self.calib and {q: self.calib[q] for q in ("state", "text")},
            library=dict(count=len(self.lib.items), busy=self.lib.busy))

    def genre_text(self):
        """Genre, how energetically the show treats the song, and whether it has a danceable beat."""
        e, names = self.feel()
        k, src = self.sounding(), self.source(time.monotonic())
        like = k.like if k else self.ears[src].what if src else ""
        groove, _, vim = k.nature if k else self.ears[src].nature if src else (0.0, 0.0, 0.0)
        vim, groove = genre.lively(names, vim), genre.groovy(names, groove)
        h = genre.heat(e, vim, names)
        ear = self.ears[src] if src and not k else None
        # not enough heard yet: then say so, and do not guess
        if ear and ear.sure < 0.5 and len(ear.past) < 4 and not any(genre.exact(n) == 1 for n in names):
            return dict(name="", wait=True, energy=round(float(h), 2), groove=0.0, level=-1)
        return dict(name=", ".join(names[:2]) if names else "sounds like " + (like or genre.words(e)),
                energy=round(float(h), 2), groove=round(groove, 2),
                    level=round(genre.level(h, vim, groove), 2))

    def meters(self):
        """The spectrum of this moment and how hard the kick just hit, both 0..100, for the page."""
        now = time.monotonic()
        src = self.source(now)
        if self.cue.section == "stil":
            return [0] * meters.N, 0
        if src:
            return self.bars[src].read()
        # known song without sound
        if self.lock and self.lock[2] == "klok" and self.lock[0] and self.lock[0]._F is not None:
            i = int((now - self.lock[1]) * features.FPS)
            return meters.from_features(self.lock[0]._F[max(0, i - 400):max(0, i)])
        return [0] * meters.N, 0

    def wave(self):
        """Waveform of the playing song, with build-up and drops. An unknown song grows while you listen."""
        if self.media.shown(time.monotonic(), self.sp.playing):
            return self.media.wave()
        t = self.sp.track
        e = self.entry()
        if not t:
            return {"id": None}
        if e and e.meta["source"] == "gehoord":
            F, have = self.learn.view() or (e.F, np.asarray(e.F).any(1))
            return dict(id=t["id"], full=False, bins=wave(F, have), dur=t["dur"],
                    drops=[d for d in e.a["drops"] if d < e.until],
                        builds=[b for b in e.ready().flow[1] if b[1] < e.until], breaks=[])
        if e:
            if e.wave is None:
                e.wave = wave(np.asarray(e.F, np.float32))
            a = e.a
            lead = self.known is not None or e.meta["source"] != "plan"  # only show drops that the light follows too
            return dict(id=t["id"], full=True, bins=e.wave, dur=a["dur"], drops=a["drops"] if lead else [],
                    builds=e.ready().flow[1] if lead else [], breaks=a["breaks"])
        v = self.learn.view() if self.learn.track and self.learn.track["id"] == t["id"] else None
        return dict(id=t["id"], full=False, bins=wave(*v) if v else [], dur=t["dur"], drops=[], builds=[], breaks=[])

    def course(self, e):
        """How a song from the library progresses, as the algorithm sees it."""
        if e.wave is None:
            e.wave = wave(np.asarray(e.F, np.float32))
        a = e.a
        return dict(id=e.meta["id"], full=True, bins=e.wave, dur=a["dur"], drops=a["drops"],
                builds=Entry(e.meta, e.path).ready().flow[1], breaks=a["breaks"])

    def message(self, i):
        bars, kick = self.meters()
        late = time.monotonic() - (self.s["delay_ms"] / 1000 if self.queue else 0)
        # the whole list: with a slow speaker this lies up to 1.5 s back
        then = [q for q in self.scenes if q[0] <= late][-2:]
        # the last two frames: this way the page shows every flash
        m = {"lamps": self.frames, "sp": bars, "k": kick, "fx": then[-1][1] if then else None}
        if any(q[2] for q in then):  # two laser frames, like those of the lamps
            m["lz"] = [q[2] for q in then]
        if then and then[-1][3]:  # where each spot points now; without this they hang still
            m["mv"] = then[-1][3]
        if self.viewers:
            m["modes"] = self.examples.at(late)
        if self.demos:
            m["demo"], m["demo_txt"], m["demo_fx"], m["demo_lz"] = self.demo.frames(self.s)
            m["demo_mv"] = self.demo.aim
            if self.viewers:  # the four modes at the same moment of the demo song
                d = self.demo
                q = Cue(t=d.t, **d.song.cue(d.t % d.dur))
                q.heat = 0.95
                self.trial.step(q, 6, dict(self.s, running=True), None, d.t, d.show)
                m["demo_modes"] = self.trial.out[-1][1]
        if i % 8 == 0:
            try:
                m["state"] = self.state()
            except Exception as e:          # the stage and the meters go on without it
                self.tell("state", e)
        if self.band.act != self.shown:  # small, and only when something changes or a page joins
            m["act"] = self.shown = self.band.act
        return m

    async def broadcast(self):
        i = 0
        while True:
            await asyncio.sleep(1 / 25)
            i += 1
            if not self.clients:
                continue
            try:
                txt = json.dumps(self.message(i))
            except Exception as e:          # one bad moment costs one message, not the whole page
                self.tell("broadcast", e)
                continue
            for ws in list(self.clients):
                try:
                    await asyncio.wait_for(ws.send_str(txt), 0.5)
                except (Exception, asyncio.CancelledError):
                    self.clients.discard(ws)
                    if asyncio.current_task().cancelling():
                        raise

    # --- commands from the page and the PC program ---------------------
    def command(self, m, who):
        k = m.get("cmd")
        if k == "set" and isinstance(m.get("values"), dict):
            v = clean(m["values"])
            if v.get("running"):
                self.s["panic"] = False
            if "running" in v:
                self.by_hand = not v["running"]
            if "focus" in v:
                self.focus(v.pop("focus"))
            self.take(v)
        elif k == "burn" and self.s["running"]:
            # whoever knows the secret need not wait; and can also undo it
            self.age = self.fate() if self.age < self.fate() < math.inf else 0.0
        elif k == "preset" and m.get("name") in self.cfg["presets"]:
            self.take(self.only_look(self.cfg["presets"][m["name"]]))
            self.s.update(running=True, panic=False)
        elif k == "preset_nr" and isinstance(m.get("nr"), int) and 0 <= m["nr"] < len(self.cfg["presets"]):
            return self.command(dict(cmd="preset", name=list(self.cfg["presets"])[m["nr"]]), who)
        elif k == "save_preset" and isinstance(m.get("name"), str) and m["name"].strip():
            if len(self.cfg["presets"]) < 30:
                self.cfg["presets"][m["name"].strip()[:30]] = self.look()
        elif k == "save_palette" and isinstance(m.get("name"), str):
            # save the current own colours; the same name replaces the old one
            self.cfg["palettes"] = palettes({**self.cfg["palettes"], m["name"]: list(self.s["custom"])})
        elif k == "del_palette":
            self.cfg["palettes"].pop(m.get("name"), None)
        elif k == "lamp" and isinstance(m.get("on"), bool):
            L, off = {q["id"] for q in self.lamps()}, set(self.cfg["hue"].get("off", []))
            pick = L if m.get("id") == "all" else L & {str(m.get("id"))}
            self.cfg["hue"]["off"] = sorted(off - pick if m["on"] else off | pick)
        elif k == "del_preset":
            self.cfg["presets"].pop(m.get("name"), None)
        elif k == "hold":
            if (m.get("kind") in ("white", "color") and self.s["running"] and not self.s["panic"]
                    and not self.s["focus"]):
                self.holds[who] = m["kind"]
            else:
                self.holds.pop(who, None)
            return
        elif k == "spice":
            if isinstance(m.get("id"), str) and isinstance(m.get("pos"), (int, float)):
                self.sp.exact(m["id"], float(m["pos"]), m.get("playing") is True, time.monotonic())
            return
        elif k == "agent":
            outs = [dict(name=str(o.get("name"))[:120], apps=[str(a)[:40] for a in list(o.get("apps") or [])[:8]])
                    for o in (m.get("outs") if isinstance(m.get("outs"), list) else [])[:32] if isinstance(o, dict)]
            self.agent = dict(t=time.monotonic(), outs=outs,
                    **{q: str(m.get(q) or "")[:120] for q in ("state", "app", "dev")})
            return
        elif k == "song":
            self.sp.local(m, time.monotonic())
            return
        elif k == "media":
            self.media.update(m, time.monotonic())
            return
        elif k == "calibrate":
            now = time.monotonic()
            self.calib = dict(state="bezig", text="Listening", t0=now, since=now, last=None)
            return
        elif k == "toggle":
            self.by_hand = self.s["running"]
            self.s.update(running=not self.s["running"], panic=False)
        elif k == "defaults":
            # the algorithm back to how it was meant; colours and brightness stay
            self.take({q: v
                    for q,
                    v in LOOK.items() if q not in ("palette", "custom", "bright", "saturation", "intensity",
                    "lighting")})
        elif k == "setup" and isinstance(m.get("done"), bool):
            self.cfg["setup"] = m["done"]
        elif k == "demo":  # a home-made song on the Look page, without the real lamps
            if m.get("on") is True and len(self.demos) < 20:
                self.demo = self.demo or Demo()
                self.demos.add(who)
            else:
                self.demos.discard(who)
            return
        elif k == "modes":  # a page that shows the four modes
            if m.get("on") is True and len(self.viewers) < 20:
                self.viewers.add(who)
            else:
                self.viewers.discard(who)
            return
        elif k == "panic":
            self.holds.clear()
            self.by_hand = True
            self.s.update(panic=True, running=False)  # Start resumes the show
        else:
            return
        self.save()
