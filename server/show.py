"""Light show: turns the state of the music into colours per lamp.

Two layers, the same for every kind of music:
- glow: in calm music about two thirds of the lamps are lit, and on the beat another one swells each time. No flashes.
- flashes: only on the strongest attacks. `choose` weighs per 16th note how hard something hits, how loud and hard the
  part is, and whether it falls on the beat. The closer the flashes are together, the shorter they are and the darker
  it is in between. Build-up and drop have their own course. Per section the direction picks colours and a way of
  moving; which lamps join is random. Works with any number of lamps (from left to right)."""
import math
import random
from dataclasses import replace

import numpy as np

from builds import Builds
from festival import Festival
from fixtures import Fixtures
from flashes import Flashes
from glow import Glow
from lamps import Brake, FlashLimiter, LAMP_HZ, auto_palette, beat_sub, brightest, flash_group, focus_pace
from laser import Lasers
from maths import clamp
from motion import Motion, of
from tuning import CALM_LAG, GENTLE, MODES, TUNE, allowed


class Show(Glow, Flashes, Builds):

    def __init__(self, seed=None, rig=True):
        self.rng = random.Random(seed)
        # LED bars, strobes, blinders and LED balls on the stage
        self.extra = Fixtures(seed or 0)
        # the moving spots; without `rig` only if the lamps move with them
        self.rig, self.motion = rig, Motion(seed=seed or 0)
        self.lim, self.fest = FlashLimiter(), Festival(seed or 0)
        self.pal_step, self.pal_key = 0, None
        self.song, self.pals, self.looks, self.pal0 = None, {}, {}, self.rng.randrange(1000)
        self.prev, self.prev_t, self.lag = None, 0.0, None
        self.laser, self.beam = Lasers(), None  # the lasers of mode High, and their picture for the page
        self.heat, self.feather = 1.0, 0.0  # the page may already ask for this before the first frame
        self.n = 0
        self.brake, self.mild, self.mild_t = Brake(), None, -99.0  # Focus: the light after softening

    def reset(self, n):
        self.fest.reset(n)
        self.bl_t, self.bl_a, self.bl_c = np.full(n, -99.0), np.zeros(n), np.zeros((n, 3))  # special moments
        self.dw_t = 0.0
        self.dw_k = 0.0
        self.dw_p = 0.2
        self.dw_v = 1.0
        self.dw_to = 1
        self.dw_part = None
        self.sw_now = np.zeros((n, 3))
        self.bl_last = -99.0
        self.bl_n = 0
        self.bl_order = list(range(n))
        self.top = 0.0
        self.mo_t = 0.0
        self.dr_t = np.full(n, -99.0)
        self.dr_a = np.zeros(n)
        self.dr_c = np.zeros((n, 3))
        self.dr_last = []
        self.dr_id = None
        self.solo = 0.0
        self.often = 0.0
        self.li = self.li_t = self.vi = self.zi = 0.0
        # how far the light now gives way to a tone that keeps coming back
        self.to_k = 0.0
        # how far each lamp is dimmed because the instruments dropped out
        self.ve, self.ve_i = np.zeros(n), 0
        self.sw_t = np.full(n, -99.0)
        self.sw_c = np.zeros((n, 3))
        self.sw_a = np.ones(n)
        self.sw_k = -9.0
        self.sw_tick = None
        self.sw_last = []
        self.st_t = self.st_calm = self.st_k = self.st_p = 0.0
        # how good the build-up is, -1..1 and followed slowly
        self.gd, self.gd_t, self.faint = 0.0, -9.0, False
        # how powerful the moment is within the song
        self.pw = 0.7
        self.duo = None  # with two lamps: which one waits for a moment
        self.mv_t, self.mv_a, self.mv_c, self.mv_of, self.mv_n = np.full(n,
                -99.0), np.zeros(n), np.zeros((n, 3)), of(n), []
        # which one gets a pulse on the coming beat; these are the pulses on the movement of the spots
        self.mv_h = np.zeros(n)
        self.mv_w = np.full(n, -99.0)
        self.mv_s = np.full(n, -99.0)
        self.mv_k = None
        # the notes of a riff
        self.tn_t = np.full(n, -99.0)
        self.tn_a = np.zeros(n)
        self.tn_c = np.zeros((n, 3))
        self.tn_d = np.ones(n)
        self.tn_id = None
        self.tn_k = 0.0
        self.tn_map = {}
        self.tn_part = None
        self.tn_last = []
        self.tn_s = -99.0
        self.tn_p = 0.0
        self.le = 0.0  # where it is heading, followed slowly
        self.st_part = None
        self.st_dir = 1
        self.st_wide = 0.8
        self.st_v = 1.0
        self.st_w = 0.8
        self.n = n
        self.fcol = np.zeros((n, 3))  # flash per lamp
        self.ft, self.fdur, self.ftail = np.full(n, -99.0), np.ones(n), np.ones(n)
        self.fwhite = np.zeros(n, bool)
        # how long before the drop the flashes started
        self.push0, self.push_t = None, -9.0
        # the same by ear: when they started and how far they already are
        self.push_at, self.push_q = 0.0, 0.0
        self.fade, self.fade_t = 1.0, -9.0  # how much glow the build-up still leaves
        self.scene, self.scene_end, self.section = None, 0, None
        self.bar, self.notes, self.done = None, None, -1
        self.alone, self.vocal = np.zeros(48), [False] * 3
        # flashes in the last second; flashes per beat
        self.times, self.dense = [], 0.0
        # how much glow is allowed now
        self.g, self.g_t, self.lev = 1.0, None, 0.5
        self.gc0, self.gc1 = np.zeros((n, 3)), np.zeros((n, 3))  # glow: from colour, to colour
        self.gt = np.full(n, -99.0)
        self.gup = np.ones(n)
        self.ghold = np.zeros(n)
        self.gdown = np.ones(n)
        self.g_tick, self.g_last = None, []
        self.last, self.last_t = 0, -9.0
        self.order, self.after = None, None
        self.ac_t = np.full(n, -99.0)
        self.ac_a = np.zeros(n)
        self.ac_up = np.ones(n)
        self.ac_down = np.ones(n)
        self.ac_c = np.zeros((n, 3))
        self.ac_last = -9.0
        self.lv = None
        # fast hits
        self.h_used = np.full(n, -9.0)
        self.h_lamps = []
        self.h_col = np.zeros(3)
        self.h_k = 1
        self.h_name = None
        self.h_t = -9.0
        self.h_end = -9.0
        self.run = None
        self.run_i = 0
        self.fill_t = -99.0
        self.art, self.art_t = None, 0.0
        self.boom_k, self.boom_l, self.boom_c = None, [], 0  # single heavy hit: which one, which lamps, which colour
        self.first = 0
        self.drop_move = None
        self.opened = True
        self.drops = 0
        self.luck, self.bar0 = (0.5, 0.5, 0.5), -9  # calm genres: sometimes one hit more, sometimes one less
        self.heat, self.frise = 1.0, np.full(n, 0.02)  # how slowly each lamp turns on
        # soft transitions: peak per lamp, and what is lit now
        self.peak = np.zeros(n)
        self.peak_t = np.full(n, -9.0)
        self.soft = np.zeros(n)
        self.tint = np.zeros((n, 3))

    def colours(self, cue, s, art, whole=False):
        """The first colour is the main colour, the second the accent. They change per phrase, not per beat. `whole`:
        all colours of the song, without changing."""
        if cue.look is not None:  # the same music gets the same colours back, with a fixed change every 16 bars
            step = self.pals.setdefault(cue.look, 3 * len(self.pals)) + (cue.inpart // 16) % 3
        else:
            step = None
        # every 16 bars
        key = ((cue.song, step) if step is not None
                else (self.section, (cue.beat // 4 - self.first) // 16) if cue.club > 0.35 else int(cue.t // 40))
        if key != self.pal_key:
            self.pal_key, self.pal_step = key, self.pal_step + 1 if step is None else self.pal0 + step
        if art:
            self.art, self.art_t = art, cue.t
        elif self.art and (cue.section == "stil" or 0 <= cue.t - self.art_t < 4):
            art = self.art  # the new cover art is not in yet: keep the colours from just now
        fixed = art if s["palette"] == "art" and art else None
        if s["palette"] == "custom" and s["custom"]:
            fixed = [tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)) for c in s["custom"]]
        if whole:
            return list(fixed or auto_palette(self.pal0, s["saturation"]))
        if fixed:
            k = self.pal_step % len(fixed)
            return list(fixed[k:]) + list(fixed[:k])
        return auto_palette(self.pal_step, s["saturation"])

    def render(self, cue, n, s, art=None, hold=None):
        """Gives an (n, 3) array 0..1. `hold` = 'white' or 'color' while a strobe button is held."""
        if n == 0:
            return np.zeros((0, 3))
        if s.get("focus"):
            return self.focused(cue, n, s, art)
        lit, self.beam = self.beam is not None, None
        if n != self.n:
            self.reset(n)
        if s["panic"]:
            self.prev = np.tile([0.45, 0.32, 0.18], (n, 1))
            return self.prev
        s = {**TUNE, **s}
        if not s["strobe"]:  # flashes switched off: never beyond mode Soft
            s["intensity"] = min(s["intensity"], MODES["soft"])
        self.s, tame, wild = s, clamp((0.4 - s["intensity"]) / 0.3, 0, 1), clamp((s["intensity"] - 1) / 0.3, 0, 1)
        self.wild = wild
        if wild:  # High: harder on kick and bass, more hits and bigger drops
            s.update(beat=min(2.0, s["beat"] + 0.6 * wild), flow=min(2.0, s["flow"] + 0.2 * wild),
                    drops=min(2.0, s["drops"] + 0.3 * wild),
                     builds=min(2.0, s["builds"] + 0.2 * wild), energy=min(1.0, s["energy"] + 0.3 * wild))
        cue = replace(cue, heat=allowed(cue.heat, s["intensity"], s["genre"]))
        if s["builds"] != 1 and (cue.section == "build" or cue.run or cue.climb):
            cue = self.tuned_build(cue, s["builds"])
        # in calmer genres the light grows toward a climax, without strobes and without black
        if cue.heat < 0.7 and cue.section == "build":
            cue = replace(cue, flash=False, dark=False, to_drop=None)
        # by ear a weak run-up stays a soft swell, also in dance music
        if (cue.section == "build" or cue.run) and self.grade(cue) and cue.flash and cue.to_drop is None:
            cue = replace(cue, flash=False)
        self.heat, gentle = cue.heat, cue.heat < GENTLE
        dt = clamp(cue.t - self.li_t, 0, 0.1)
        self.li_t = cue.t
        self.li += min(1.0, dt / 1.0) * ((cue.lift if gentle else 0.0) - self.li)
        self.vi += (min(1.0, dt / 1.5)
                * ((max(clamp((cue.force - 0.2) / 0.5, 0, 1), 0.9 * cue.edge * cue.wall) if gentle else 0.0)
                - self.vi))
        self.zi += (min(1.0, dt / 3.0)
                * ((cue.zest * min(1.0, s["beat"]) * (1 - 0.4 * tame)
                * (0.7 + 0.3 * clamp(cue.heat / 0.08, 0, 1))
                if gentle else 0.0)
                - self.zi))
        self.pw += min(1.0, dt / (0.9 if cue.power > self.pw else 1.8)) * (cue.power - self.pw)
        if gentle:  # calm genre: each lamp swells separately and gradually, nothing flashes
            cue, self.opened = replace(cue, hit=None, boom=None), True
        if cue.heat < 0.7:  # white light belongs to dance music
            s["white"] = 0.0
        # a softer drop: the beat carries on, so the light does too
        if cue.mid > 0.5 and cue.section == "break" and cue.heat >= 0.55 and not cue.run:
            cue = replace(cue, section="groove", drive=max(cue.drive, 0.48))
        if cue.song != self.song:
            self.song, self.pals, self.looks, self.pal0, self.drops = cue.song, {}, {}, self.rng.randrange(1000), 0
        max_hz = self.rate(cue, s["energy"], s["drops"]) * (1 + 0.2 * wild)
        lo, hi = s["bright"]
        level = s.get("strobe_level", 1)
        sec = cue.section
        if sec != self.section:  # new part of the song = new scene
            self.section, self.scene, self.order = sec, None, None
            self.first = cue.beat // 4 + (cue.beat % 4 == 3)  # count phrases from here
            if sec == "drop":  # each drop looks different from the previous one
                self.drop_move = self.rng.choice([m
                        for m in ("random", "buur", "overkant", "spiegel") if m != self.drop_move])
                self.opened, self.drops = False, self.drops + 1
                if not gentle and self.prev is not None and len(self.prev) == n:
                    # if it was just dark, the whole room does not jump on at once
                    self.g = min(self.g, 2 * float(np.median(self.prev.max(1))))
        if cue.look is not None:  # count phrases from the real start of this part
            self.first = cue.beat // 4 - cue.inpart
        pal = np.array(self.colours(cue, s, art))
        fest = s.get("lighting") == "festival" and sec != "stil" and not hold
        # festival lighting: one colour world per song, and groups that form one picture together
        if fest:
            wash = self.fest.light(cue, self.colours(cue, s, art, whole=True), s, self.first)
            pal, self.pal_key = self.fest.new, ("festival", cue.song, self.fest.step)
        self.pal = pal
        strobe, black, fast = s["strobe"], False, True
        if self.scene is None:
            self.new_scene(cue, pal)
        if self.rig or wild:
            self.motion.step(cue, self.first, fest)
        self.extra.step(cue, s, self.first, self.laser.lead if lit else 0.0)
        if wild:  # remember until the next beat which spots just whooshed past or turned
            hit = self.motion.hits[self.mv_of]
            self.mv_h = np.where((hit > 0) | (cue.t - self.mv_w > 18 / cue.bpm) | (cue.t < self.mv_w), hit, self.mv_h)
            self.mv_w = np.where(hit > 0, cue.t, self.mv_w)

        if hold:
            sub = beat_sub(cue.bpm / 60, 4, 3 + 3 * s["energy"])  # on the beat, lamp by lamp
            on = (cue.phase * sub) % 1 < 0.5
            c = (np.ones(3) if hold == "white" else pal[int(cue.t * 2) % len(pal)]) * level * hi
            out = (np.where(flash_group(cue.beat * sub + int(cue.phase * sub), n)[:, None], c, 0.0) if on
                    else np.zeros((n, 3)))
            black = True
        elif sec == "stil":
            # no music = still light
            out, fast = np.tile(pal[0] * {"off": 0.0, "dim": 0.1}.get(s.get("idle"), 0.3), (n, 1)), False
            black = s.get("idle") in ("off", "dim")
            # when the music starts again, each lamp is released in turn within a few seconds
            self.gc1[:], self.gt[:], self.ghold[:], self.g = out, cue.t - 9, 9 + 0.5 * np.arange(n), 1.0
        else:
            # in the white window the strobes lead on the beat
            strikes, white = None, self.white(cue, s) if sec == "drop" and strobe else 0.0
            quiet = sec == "break" or cue.drive < 0.3 and sec != "build"
            if (cue.hit and strobe and cue.club > 0.3
                    and (cue.flash and cue.step < 2 if sec == "build"
                    else not quiet or cue.pace > 0.6 and sec != "break")
                    and not (sec == "drop" and (cue.since_drop * cue.bpm < 240 or white))):
                strikes = self.strike(cue, n, pal, s, max_hz)
            near = cue.to_drop is not None and cue.to_drop < 3.2
            if cue.held is not None and strobe and cue.heat >= 0.55:
                out, black = self.hush(cue, n, pal), True
            elif (not gentle
                    and (sec == "build" and strobe and cue.club > 0.25
                    and (cue.progress > 0.3 or near or cue.dark or cue.run)
                    or cue.run and sec == "break" and strobe)):
                # more and more lamps join from the middle, without a contrast colour: that belongs to the drop
                if fest:
                    glow, pal, self.order = wash, pal[:2], [int(i) for i in np.argsort(self.fest.mid, kind="stable")]
                else:
                    glow = self.stream(cue, n, brightest(self.calm(cue, n, 1.0), self.accent(cue, n, pal)))
                out, black = self.build(cue, n, pal, s, glow, max_hz, strikes)
            else:
                club = strobe  # style Ambient never flashes, not even at a drop
                if sec == "drop" and not self.opened and club and cue.since_drop < 0.3 and s["drops"] > 0.15:
                    self.open(cue, n, s)
                # only a lick still gives soft pulses there
                loose = gentle and (cue.riff < 0.3 or cue.heat < 0.05)
                # at a festival the groups hit on the beat themselves; separate flashes belong to the start of the
                # drop
                loose = loose or fest and not gentle and not white
                flash = (self.shine(cue.t, s) if loose
                        else self.flashes(cue, n, pal, s, max_hz, strikes is not None, white))
                flash = flash if strikes is None else np.maximum(strikes, 0.5 * flash)
                glow = (wash * (0.5 if strikes is not None else 0.7 if white else 1.0) if fest
                        else self.calm(cue, n,
                            1.0 if gentle else self.glowing(cue, white > 0 or strikes is not None)))
                if fest:
                    pass
                elif self.g > 0.5 and sec != "drop":
                    glow = brightest(glow, self.accent(cue, n, pal))
                if not fest:
                    glow = self.stream(cue, n, glow)
                    glow = (self.drift(cue, n, pal, self.sway(cue, n, pal, glow)) if gentle
                            else self.follow(cue, n, pal, glow, quiet))
                if gentle:
                    extra = self.moments(cue, n, pal)
                    # during a drum solo the glow gives way to the hits
                    glow = brightest(glow * (1 - 0.5 * self.solo), extra)
                # calm genre: the build-up is just light that grows slowly, without a heartbeat
                if gentle and sec == "build":
                    glow = glow * (0.7 + 0.3 * cue.progress)
                out, black = brightest(brightest(flash, glow),
                        self.falling(cue, n)), strobe and (self.g < 0.5 or white > 0 or fest and not gentle)
            if cue.boom and strobe and (quiet or sec == "groove" and cue.drive < 0.5) and not cue.dark:
                out = self.boom(cue, n, pal, np.clip(out, 0, 1))
            if wild > 0.5 and strobe and s.get("lasers", True) and cue.held is None:
                self.beam = self.laser.step(cue, pal, self.first)
                lead = self.laser.lead if not gentle else 0.0
                if lead > 0.02:  # the lasers lead: the same picture rolls through the room, and the rest gives way
                    # the accelerating flashes of a build-up and the heavy hits remain
                    keep = 0.35 if sec == "build" else 0.5 if n > 3 else 0.85
                    out, black = brightest(out * (1 - keep * lead), self.laser.light(n) * min(1.0, 1.15 * lead)), True
            if (wild and strobe and cue.held is None and not cue.dark
                    and not (sec == "build" and cue.to_drop is not None and cue.to_drop * cue.bpm < 66)):
                out = self.moved(cue, n, pal, out, gentle, max_hz)
        out = np.clip(out, 0, 1)
        if black:
            out = out * hi if not hold else out
        else:
            lum = out.max(1, keepdims=True)
            hue = np.where(lum < 1e-3, pal[0], out / np.maximum(lum, 1e-3))
            out = hue * (lo + (hi - lo) * lum)
        if not fast and self.prev is not None and len(self.prev) == n:
            out = self.prev + 0.12 * (out - self.prev)
        dt, self.prev_t = clamp(cue.t - self.prev_t, 0, 0.1), cue.t
        # safety net: whatever happens, calm light never changes abruptly
        if gentle and not hold and self.prev is not None and len(self.prev) == n:
            k = (1
                    - math.exp(
                    -dt / max(0.05 if self.solo > 0.3 else 0.08,
                    CALM_LAG
                    * (1 - 0.6 * self.vi * (1 - self.zi) - self.zi - 0.9 * self.solo - 0.25 * cue.edge * self.vi
                    - 1.1 * min(1.0, max(0.0, cue.heat - 0.22) / 0.26)))))
            self.lag = self.prev.copy() if self.lag is None else self.lag + k * (out - self.lag)
            out = self.prev + k * (self.lag - self.prev)
        else:
            self.lag = None
        out = self.ease(np.clip(out, 0, 1), dt, cue, s, gentle)
        out = self.lim.apply(np.clip(out, 0, 1), cue.t, LAMP_HZ)
        if n == 2 and not gentle and (sec == "build" or wild):
            out = self.apart(out, cue.t)
        self.prev = out
        return self.bow(cue, self.veil(cue, n, out, gentle, dt), gentle, dt) if not hold else out

    def bow(self, cue, out, gentle, dt):
        """Calm music with a heavy, long tone that keeps coming back: every time it sounds, the light bends down with
        it, and when it dies away the light comes back slowly. So you see the tone come and go."""
        want = cue.toll if gentle else 0.0
        self.to_k += (want - self.to_k) * (1 - math.exp(-dt / (0.35 if want > self.to_k else 0.9)))
        return out * (1 - 0.8 * self.to_k) if self.to_k > 0.005 else out

    def moved(self, cue, n, pal, out, gentle, room):
        """Mode High: the lamps feel the spots move. If a spot swings slowly, its lamp waves softly with it; if it
        turns toward the audience, the lamp swells; and if it whooshes past on the beat or reaches its turning
        point there, its lamp gives a pulse. If the music flashes on that beat itself, that lamp gets the flash
        (see steer); otherwise a pulse is only added if there is room for it, and never on all lamps together.
        Calm music only gets the wave."""
        m, h, t, k = self.motion, self.mv_of, cue.t, self.wild * (1 - 0.7 * self.laser.lead)
        slow = np.clip(1 - m.speed / 45, 0, 1) * np.clip(m.speed / 4, 0, 1)
        wave = np.clip((m.p[1] - 36) / 14, -1, 1) * slow
        rise = np.clip(m.v[1] / 60, 0, 1)
        now = out.max(1)
        out = out * (1 + k * (0.5 * wave + 0.5 * rise))[h][:, None]
        if gentle:
            return out
        lead = (0 <= t - self.mv_s) & (t - self.mv_s < 0.3)
        if lead.any():
            # whoever flashes together with the front lamp stays a bit softer
            out[~lead & (t - self.ft < 0.3)] *= 1 - 0.35 * k
            for i in np.flatnonzero(self.mv_s == t):
                c = pal[h[i] % len(pal)]
                self.mv_t[i], self.mv_a[i], self.mv_c[i] = t, 0.8, c / max(float(np.max(c)), 1e-6)
        # a pulse always falls on the beat or the half beat, and never in a build-up: that has its own flashes
        tick, late = int(2 * (cue.beat + cue.phase)), cue.phase * 2 % 1 < 0.16
        self.mv_n = [q for q in self.mv_n if 0 <= t - q < 1]
        if (tick != self.mv_k or late) and cue.pulse and cue.section in ("groove", "drop") and self.mv_h.any():
            was = self.prev.max(1) if self.prev is not None and len(self.prev) == n else now
            # which ones are jumping up already
            busy = (t - self.ft < 0.2) | (t - self.h_used < 0.2) | (t - self.mv_t < 0.2) | (now - was > 0.12)
            free = [i
                    for i in np.flatnonzero(self.mv_h) if t - self.mv_t[i] > 0.45 and t - self.ft[i] > 0.3
                    and not busy[i] and now[i] < 0.6]
            free = sorted(free,
                    key=lambda i: (-self.mv_h[i], (i * 5 + cue.beat) % n))[:max(0, (n // 2 or 1) - int(busy.sum()))]
            # together with a flash that is already there
            same = t - self.last_t < 0.09 or self.mv_n and t - self.mv_n[-1] < 0.09
            if (free
                    and (same
                    or len(self.mv_n) + sum(t - q < 1 for q in self.times) < room and t - self.last_t > 0.14
                    and (not self.mv_n or t - self.mv_n[-1] > 0.14))):
                for i in free:
                    c = out[i] if now[i] > 0.2 else pal[h[i] % min(2, len(pal))]
                    self.mv_t[i], self.mv_a[i], self.mv_c[i] = t, 0.6 + 0.4 * self.mv_h[i], c / max(float(c.max()),
                            1e-6)
                if not same:
                    self.mv_n.append(t)
            self.mv_h[:] = 0
        self.mv_k = tick
        x, fall = t - self.mv_t, 0.55 * 60 / cue.bpm
        env = np.clip(x / 0.05, 0, 1) * np.exp(-np.maximum(x - 0.08, 0) / fall * 2) * (x < 3 * fall) * self.mv_a * k
        # together with the flashes never more than half of the room: the oldest pulse makes way
        over = [i
                for i in np.argsort(-self.mv_t, kind="stable") if env[i] > 0.4 and now[i] <= 0.5][max(0,
                max(1, (n + 1) // 2) - int((now > 0.5).sum())):]
        env[over] = 0.4
        return brightest(out, self.mv_c * env[:, None])

    def apart(self, out, t):
        """Two lamps: in a build-up, and in mode High always, they never jump up together. The one that jumps up
        least waits for its turn."""
        if self.prev is None or len(self.prev) != 2:
            return out
        now, was = out.max(1), self.prev.max(1)
        up = now - was
        if self.duo is None or t - self.duo[1] > 0.15 or t < self.duo[1]:
            self.duo = (int(np.argmin(up)), t, float(was[np.argmin(up)])) if up.min() > 0.2 else None
        if self.duo:
            i, _, level = self.duo
            out = out.copy()
            out[i] *= min(1.0, (level + 0.1) / max(float(now[i]), 1e-6))
        return out

    def focused(self, cue, n, s, art):
        """Focus: the same show, but only its calm part. No flashes, lasers, white or black, soft colours and only
        slow transitions. The mode may be higher for more movement; here even High stays below Soft, so below
        everything that flashes."""
        was = self.mild if self.mild is not None and 0 <= cue.t - self.mild_t < 1 else self.prev
        # if the server stutters, the light does not catch up with a jump
        dt, self.mild_t = clamp(cue.t - self.mild_t, 0, 0.04), cue.t
        if was is None:
            was = np.zeros((n, 3))
        # Focus just turned on, or a lamp joined or left: carry on from the current light
        if was is not self.mild or len(was) != n:
            self.mild = np.array(was)[np.round(np.linspace(0, len(was) - 1, n)).astype(int)]
            self.brake.last = self.mild.copy()
        cue = replace(cue, dark=False, held=None, hit=None, boom=None, drum=None, to_drop=None, run=0.0, climb=None,
                flash=False)
        out = self.render(cue, n,
                {**s, "focus": False, "lighting": "own", "strobe": False, "lasers": False,
                "bright": [0.0, 1.0], **TUNE, "white": 0.0,
                                   "intensity": float(np.interp(s["intensity"], (0, 0.1, 0.4, 1.0, 1.3),
                                       (0, 0.1, 0.2, 0.32, 0.4)))},
                                       art)
        if not s["panic"]:
            lum = out.max(1, keepdims=True)
            hue = np.where(lum < 1e-3, self.pal[0], out / np.maximum(lum, 1e-3))
            hue = hue + 0.42 * (1 - hue)                # pastel
            lo, hi = s["bright"]
            hi = lo + 0.85 * (hi - lo)  # never full brightness
            if cue.section == "stil":
                out = hue * lum * hi if s.get("idle") in ("off", "dim") else hue * (lo + (hi - lo) * lum)
            else:  # as long as there is music, no lamp goes black
                out = hue * (lo + (hi - lo) * (0.2 + 0.8 * lum))
        self.mild = self.mild + (1 - math.exp(-dt / 0.5)) * (out - self.mild)
        return self.brake.apply(self.mild, dt, *focus_pace(s["intensity"])).copy()

    def doing(self, cue):
        """In a few words what the show is doing now, to show on the page."""
        s, sec, gentle = getattr(self, "s", None), cue.section, self.heat < GENTLE
        if s is None or sec == "stil":
            return "Waiting for music"
        if s["panic"]:
            return "Plain light"
        if gentle:
            if self.to_k > 0.4:
                return "Dimming with the returning tone"
            if self.solo > 0.5:
                return "Following the drums"
            if 0 <= cue.t - self.bl_last < 2.2:
                return "Opening up with the melody"
            if sec == "build":
                return "Slowly growing brighter"
            if cue.t - self.sw_k < 1.2 and (self.zi > 0.52 or self.heat > 0.23 and cue.since_kick < 1):
                return "One light on every kick"
            if self.dw_k > 0.45:
                return "Drifting along with the music"
            return "Swelling with the music" if self.vi > 0.3 else "Soft glow, following the melody"
        if self.beam and self.laser.lead > 0.3 and not cue.dark:
            return ("Lasers lead the build-up, your lights follow" if sec == "build"
                    else "Lasers on every note, your lights follow")
        if cue.held is not None:
            return "False alarm, saving the lights for the real drop"
        if sec == "build":
            if cue.dark or cue.to_drop is not None and cue.to_drop < 60 / cue.bpm:
                return "Holding its breath"
            if cue.gap > 0.6 and cue.progress > 0.5 and not gentle:
                return "Holding its breath"
            return "Building up, faster and faster" if cue.flash else "Something is building up"
        if sec == "drop":
            return "Drop! White flashes on the beat" if self.white(cue, s) else "Drop! Colours at full speed"
        if sec == "break":
            if self.st_k > 0.4 or cue.run:
                return ("Colours rolling towards the drop" if cue.to_drop is not None
                        else "Colours rolling, the tension rises")
            return "Quiet part, soft glow"
        if cue.t - self.h_t < 0.6:
            return "Following every fast hit"
        return ("Following the voice" if self.vocal[1]
                else "Flashing on the strongest hits" if cue.t - self.last_t < 2 else "Waiting for the next hit")

    def ease(self, out, dt, cue, s, gentle):
        """How gradually a lamp goes on and off. At zero it jumps from dark to full, like a real strobe. Higher, it
        ramps up and fades out: a short flash becomes a wave, which still reaches its full height because the peak
        is held briefly."""
        want = self.softly(cue, s)
        # getting sharp goes quickly, getting soft goes gradually
        self.feather += (want - self.feather) * (1 - math.exp(-dt / (0.12 if want < self.feather else 1.2)))
        fade = self.feather
        if fade < 0.02 or gentle or len(self.soft) != len(out):
            self.peak = self.soft = out.max(1)
            self.tint = out / np.maximum(self.peak, 1e-6)[:, None]
            self.peak_t = np.full(len(out), cue.t)
            return out
        up, down = 0.03 + 0.25 * fade, (0.06 + 0.7 * fade) * (0.5 if cue.dark else 1)
        # only the brightness ramps up and down; the colour stays pure, otherwise two colours mix into pale
        v = out.max(1)
        new = v >= self.peak - 0.02
        self.peak_t = np.where(new, cue.t, self.peak_t)
        low = v + (self.peak - v) * math.exp(-3 * dt / down)
        # as long as the flash dominates, the lamp keeps the colour of the flash
        self.tint = np.where((v > 0.5 * low)[:, None], out / np.maximum(v, 1e-6)[:, None], self.tint)
        self.peak = np.where(~new & (cue.t - self.peak_t < up), np.maximum(self.peak, v), np.maximum(low, v))
        self.soft = np.where(self.peak > self.soft, np.minimum(self.peak, self.soft + dt / up), self.peak)
        return self.tint * self.soft[:, None]

    feather, wild = 0.0, 0.0  # how soft the flashes are now, and how far the mode is above Default

    @staticmethod
    def rate(cue, energy, drops=1.0):
        """How many flashes per second the room may have at this moment: the music decides, Energy sets how far it
        goes."""
        peak = 3 + 3 * energy * (0.6 + 0.4 * cue.arc)  # the hottest drop of the song gets the most
        if cue.section == "drop":
            return peak * min(1.25, 0.55 + 0.45 * drops)
        if cue.section == "build":
            return 2.5 + (peak - 2.5) * cue.progress
        return 3 + 2.5 * energy * (0.5 + 0.5 * cue.arc)
