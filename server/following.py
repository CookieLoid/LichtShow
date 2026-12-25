"""Which song is playing, and where in it are we? Finds a known song, keeps in step with it, and learns new ones. Part
of Core (see core.py)."""
import asyncio
import time

import numpy as np

import analysis
import features
from journey import Trail
from library import HEARD, Heard, REV, belongs, is_sample, same
from spotify import song_key


class Following:
    """Which song is playing, and where in it are we? Finds a known song, keeps in step with it, and learns new ones.
    """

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
        if e and (self.strange == t["id"] or not belongs(e, t["name"], t["dur"])):
            e = None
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
        if not self.s["remember"] or self.learn.track is None or self.learn.track["id"] != t["id"]:
            return
        if now - self.part_t < 4 or self.part and self.part.tid == t["id"] and pos < self.part.until - 2:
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
                    if old and (self.strange == tr["id"] or not belongs(old, tr["name"], tr["dur"])):
                        old = None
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
                        if self.strange == t["id"]:  # learned again, from the right sound
                            self.strange = None
                        self.matched = "spotify:" + t["id"]  # comes straight from this sound, so it certainly fits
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
                        self.matched = ent.meta["id"]
                        self.lock, self.fail, self.wrong = (ent, t0 - k / features.FPS, "geluid"), 0, False
                        continue
                    part = ent.F[max(0, int(c)):max(0, int(c)) + len(L)]
                    if len(part) < len(L) // 2 or part.any(1).mean() < 0.7:
                        # this part was never heard before (or the song is over): that proves nothing
                        self.lock = self.clock()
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
                    if sure and ent.meta["source"] == "spotify" and self.fail >= 8 and self.matched != ent.meta["id"]:
                        # Spotify itself plays something else than was learned under this id: listen and learn again
                        self.strange = self.sp.track["id"]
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

    def patience(self, now):
        """How many seconds without a beat still belong to the music: 20, and more the longer there had been a beat.
        """
        video = self.media.shown(now, self.sp.playing) and self.media.cur["playing"]
        return min(20 + self.beat_s, 180 if video else 60)
