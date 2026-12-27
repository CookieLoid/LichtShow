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

import band
import bounce
import config
import features
import genre
import hearing
import meters
import marks
import moments
import stages
import surge
from config import DEFAULTS, LOCKED, LOOK, MUSIC, PRESETS, SIM, STAGE, clean, modern, palettes
from following import Following
from hue import Hue
from lamps import Brake, focus_pace
from library import Learner, Library
from lyrics import Lyrics
from maths import clamp
from media import Media
from names import Names
from page import Page
from plans import Plans
from preview import Examples, scene
from show import Show
from spotify import Spotify
from tuning import Cue, MODES


HUSH = 60  # silence counts as part of the song for this long after the last sound


class Core(Following, Page):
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
        self.drawn = self.shipped = 0  # how many frames there have been, and how many the page has
        self.special = None, marks.Ear()  # by ear: what makes this song special
        self.shown_t = 0.0  # up to which moment the page has the lasers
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
        self.sp_seen = 0
        self.learn_src = None
        self.pairing = None
        self.trail_id = None
        self.last_ent = None
        self.other = set()
        self.good = (None, 0)
        self.again = 0.0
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
        # the learned song whose sound has matched, and the id under which a wrong song turned out to be stored
        self.matched, self.strange = None, None
        # title, artist and id playing now, and a signal when that changes
        self.on, self.turn = None, asyncio.Event()
        self.taught = -99.0  # last time a plan learned more
        self.pulse_t = -99.0  # last time of a real beat
        self.beat_key, self.beat_s, self.beat_at = None, 0.0, None  # how long what is playing now already had a beat
        self.media, self.agent_ws = Media(), None  # video or other player on the PC
        self.heard = -99.0  # when there was last sound
        self.bounce = 0.0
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
        by_sound = (self.lock and self.lock[2] == "geluid" and self.lock[0] is self.last_ent
                and self.sp.playing and self.sp.track and now - self.sp.pos_t < 20)
        if self.moved(now) or by_sound and abs(now - self.lock[1] - self.sp.position(now)) > 2:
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

    def bouncing(self, names, now):
        """How much this music bounces; a new verdict slides in within half a second."""
        e, src = self.sounding(), self.source(now)
        ear = self.ears[src] if src else None
        want = bounce.bouncy(names, e.like if e else ear.what if ear and ear.sure > 0.5 else None,
                e.growls() if e else bool(src) and self.live[src].sniff.yes)
        self.bounce += clamp(want - self.bounce, -0.04, 0.04)
        return self.bounce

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
        if self.special[0] != (id(lv), lv.born):  # another song: other habits
            self.special = (id(lv), lv.born), marks.Ear()
        roll = lv.ear.hits[-1][1] if lv.ear.follow and lv.ear.hits else 0.0
        mark, due = self.special[1].hear(now, beat + ph, 60 / max(bpm, 40), lv.section, lv.drive, lv.level(), kaal, gat,
                roll)
        # how much of its power the song really gives after this drop; the first second nobody can tell yet
        fresh = now - lv.last_drop
        weight = clamp((lv.ahead.power() - 0.3) / 0.35, 0.2, 1) if 1.2 < fresh < 12 else 1.0
        # the big moment that is on its way: hold back just before it, and let a build-up end exactly there
        left, sure = lv.expects(t)
        omen, climbing = lv.ahead.omen(), max(min(1.0, 0.85 * lv.brain.near + 0.2 * lv.tension * lv.swell(t)),
                0.75 * climb.run if climb else 0.0)
        if left is not None:
            due = max(due, (0.65 + 0.35 * sure) * clamp(2 - left * bpm / 60, 0, 1))
            climbing = max(climbing, sure * clamp(1 - left / 6, 0, 1))
            omen = max(omen, 0.45 + 0.4 * sure) if omen is not None and left < 14 else omen
        note, tune = lv.tones.at((t - lv.time_of(0)) * features.FPS)
        wub = bounce.wub(lv.F, len(lv.F) - 1) if len(lv.F) else 0.0
        return Cue(t=now, mark=mark, due=due, weight=weight, course=lv.surge.part,
                fell=lv.surge.since(), doubt=lv.surge.doubt(),
                step=lv.step, wub=wub, note=note, tune=tune, air=mo.air, toll=mo.toll, bare=kaal, gap=gat,
                lean=lv.ahead.lean(), power=lv.ahead.power(),
                good=lv.ahead.feel.good if lv.section == "build" or climb and climb.run else 0.5,
                omen=omen, mid=lv.mid, swell=lv.swell(t), wall=mo.wall, bloom=mo.voice, drum=drum,
                lift=ear.lift if ear else 0.0, force=ear.past[-1] if ear and ear.past else 0.0,
                zest=ear.nature[0] if ear else 0.0, busy=ear.nature[1] if ear else 0.4,
                vim=ear.nature[2] if ear else 0.0, riff=ear.riff if ear else 0.0, club=lv.style, drive=lv.drive,
                section=lv.section, held=held, run=climb.run if climb else 0.0, beat=beat, phase=ph, bpm=bpm,
                   level=lv.level(), since_kick=now - lv.last_kick, since_drop=now - lv.last_drop,
                   progress=climbing if lv.section == "build" and held is None else 0,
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
                c.update(state="klaar", text=f"Set to {self.s["delay_ms"]} ms")
                return
            c["last"] = d if sure > 1.12 else None
        else:
            c["text"] = "Listening"
        if dur > 60:
            c.update(state="mislukt",
                    text="No clear measurement. Turn the music up, hold your phone closer to the speaker or pick "
                         "another song.")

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
                self.cue.bounce = self.bouncing(names, now)
                # a new genre verdict slides in, without a jolt; only a drop opens everything at once
                want, up = surge.steer(self.cue, want)
                self.heat += clamp(want - self.heat, -0.01, up)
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
            self.drawn += 1
            self.frames = [*self.frames[-3:], (np.clip(self.colours, 0, 1) * 255).astype(int).tolist()]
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
