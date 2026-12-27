"""Everything between the server and the page: what the page gets to see, and the commands that come back. Part of
Core (see core.py)."""
import asyncio
import json
import math
import os
import time

import numpy as np

import bounce
import credits
import features
import genre
import marks
import meters
import surge
from config import LOOK, PALETTES, SIM, VERSION, clean, palettes
from library import Entry, wave
from preview import Demo
from tuning import Cue


class Page:
    """Everything between the server and the page: what the page gets to see, and the commands that come back."""

    def credited(self, now):
        """The song Spotify plays, with all its artists and what the page needs to link to them."""
        t = self.sp.track
        own = self.lib.items.get(t["id"])
        who = credits.of(t, own.meta["artist"] if own else "", self.names.credit(t.get("lead"), t["name"]))
        return dict({k: t[k] for k in ("id", "name", "art", "dur")}, people=who,
                artist=", ".join(p["name"] for p in who), link=credits.song(t),
                on=dict(spotify=bool(self.cfg["spotify"].get("refresh")), app=self.sp.at_pc(now)))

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
                else sp.track and self.credited(now),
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
            own=marks.words(self.lock[0].own) if self.lock and self.known else [],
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
            a = e.a
            lead = self.known is not None or e.meta["source"] != "plan"  # only show drops that the light follows too
            return dict(id=t["id"], full=True, bins=e.shape(), dur=a["dur"], drops=self.falls(e) if lead else [],
                    builds=e.ready().flow[1] if lead else [], breaks=a["breaks"])
        v = self.learn.view() if self.learn.track and self.learn.track["id"] == t["id"] else None
        return dict(id=t["id"], full=False, bins=wave(*v) if v else [], dur=t["dur"], drops=[], builds=[], breaks=[])

    @staticmethod
    def falls(e):
        """The drops to show. Dubstep hides them from the ordinary analysis, see surge.py."""
        e.ready()
        if bounce.bouncy(e.genres, e.like, e.growls()) < 0.75 or e.meta["source"] == "plan":
            return e.a["drops"]
        if e.falls is None:
            e.falls = surge.course(e.F)
        return e.falls[1] or e.a["drops"]

    def course(self, e):
        """How a song from the library progresses, as the algorithm sees it."""
        a = e.a
        q = Entry(e.meta, e.path).ready()
        return dict(id=e.meta["id"], full=True, bins=e.shape(), dur=a["dur"], drops=self.falls(q),
                builds=q.flow[1], breaks=a["breaks"])

    def message(self, i):
        bars, kick = self.meters()
        late = time.monotonic() - (self.s["delay_ms"] / 1000 if self.queue else 0)
        # the whole list: with a slow speaker this lies up to 1.5 s back
        then = [q for q in self.scenes if q[0] <= late][-4:]
        # every frame since the previous message, once: this way the page shows every flash and moves evenly
        new = min(max(self.drawn - self.shipped, 1), len(self.frames))
        self.shipped = self.drawn
        m = {"lamps": self.frames[-new:], "sp": bars, "k": kick, "fx": then[-1][1] if then else None}
        fresh = [q[2] for q in then if q[0] > self.shown_t or late < self.shown_t]
        self.shown_t = late
        if any(fresh) or not fresh and then and then[-1][2]:  # an empty list: nothing new yet, keep what there is
            m["lz"] = fresh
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
        i, nxt = 0, time.monotonic()
        while True:
            # exactly 25 times a second: the time a message takes to make does not come on top of it
            nxt = max(nxt + 0.04, time.monotonic() - 0.04)
            await asyncio.sleep(max(0, nxt - time.monotonic()))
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
