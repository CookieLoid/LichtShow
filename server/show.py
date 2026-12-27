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

from accents import Accents
from bounce import Bounce, LAMP_RATE
from builds import Builds
from festival import Festival
from fixtures import Fixtures
from flashes import Flashes
from glow import Glow
from lamps import Brake, FlashLimiter, LAMP_HZ, auto_palette, beat_sub, brightest, flash_group, focus_pace
from laser import Lasers
from maths import clamp
from motion import Motion, of
from picture import SAY, Picture
from tuning import CALM_LAG, GENTLE, MODES, TUNE, allowed


class Show(Glow, Flashes, Builds, Bounce, Accents, Picture):

    def __init__(self, seed=None, rig=True):
        self.rng = random.Random(seed)
        # LED bars, strobes, blinders and LED balls on the stage
        self.extra = Fixtures(seed or 0)
        # the moving spots; without `rig` only if the lamps move with them
        self.rig, self.motion = rig, Motion(seed=seed or 0)
        self.limiter, self.fest = FlashLimiter(), Festival(seed or 0)
        self.pal_step, self.pal_key = 0, None
        self.song, self.pals, self.looks, self.pal0 = None, {}, {}, self.rng.randrange(1000)
        self.prev, self.prev_t, self.eased = None, 0.0, None
        self.laser, self.beam = Lasers(), None  # the lasers of mode High, and their picture for the page
        self.heat, self.feather = 1.0, 0.0  # the page may already ask for this before the first frame
        self.n = 0
        self.brake, self.mild, self.mild_t = Brake(), None, -99.0  # Focus: the light after softening

    def reset(self, n):
        self.fest.reset(n)
        # special moments
        self.bloom_at, self.bloom_power, self.bloom_colour = np.full(n, -99.0), np.zeros(n), np.zeros((n, 3))
        self.drift_t = 0.0
        self.drift_level = 0.0
        self.drift_place = 0.2
        self.drift_speed = 1.0
        self.drift_way = 1
        self.drift_part = None
        self.swell_now = np.zeros((n, 3))
        self.bloom_last = -99.0
        self.bloom_count = 0
        self.bloom_order = list(range(n))
        self.top = 0.0
        self.moment_t = 0.0
        self.drum_at = np.full(n, -99.0)
        self.drum_power = np.zeros(n)
        self.drum_colour = np.zeros((n, 3))
        self.drum_last = []
        self.drum_id = None
        self.solo = 0.0
        self.often = 0.0
        self.lifted = self.mood_t = self.lively = self.zesty = 0.0
        # how long a rest has lasted, the music just before it, how empty it was and how long the band is back
        self.rest, self.before, self.hollow, self.back, self.heard_level, self.lowest = 9.0, None, 0.0, 9.0, 0.0, 1.0
        # how far the light now gives way to a tone that keeps coming back
        self.toll_level = 0.0
        # how far each lamp is dimmed because the instruments dropped out
        self.veiled, self.veil_turn = np.zeros(n), 0
        self.swell_at = np.full(n, -99.0)
        self.swell_colour = np.zeros((n, 3))
        self.swell_power = np.ones(n)
        self.swell_last = -9.0
        self.swell_tick = None
        self.swell_lamps = []
        self.stream_t = self.stream_calm = self.stream_level = self.stream_place = 0.0
        # how good the build-up is, -1..1 and followed slowly
        self.build_quality, self.build_quality_t, self.faint = 0.0, -9.0, False
        # how powerful the moment is within the song
        self.strength = 0.7
        self.line = 1.0  # how bright the whole part burns, see shape
        self.duo = None  # with two lamps: which one waits for a moment
        self.pulse_at, self.pulse_power, self.pulse_colour, self.spot_of, self.pulse_times = np.full(n,
                -99.0), np.zeros(n), np.zeros((n, 3)), of(n), []
        # which one gets a pulse on the coming beat; these are the pulses on the movement of the spots
        self.pulse_due = np.zeros(n)
        self.pulse_heard = np.full(n, -99.0)
        self.lead_at = np.full(n, -99.0)
        self.pulse_tick = None
        # the notes of a riff
        self.note_at = np.full(n, -99.0)
        self.note_power = np.zeros(n)
        self.note_colour = np.zeros((n, 3))
        self.note_fall = np.ones(n)
        self.note_id = None
        self.note_level = 0.0
        self.bounce_reset(n)
        self.accents_reset(n)
        self.picture_reset(n)
        self.rouse_at, self.rouse_colour = np.full(n, -99.0), np.ones((n, 3))
        self.rouse_was = np.zeros(n)  # the glow just before, to see which lamps are coming up
        self.rouse_t, self.rouse_level, self.rouse_beat, self.rouse_last = 0.0, 0.0, None, []
        self.note_lamp = {}
        self.note_part = None
        self.note_lamps = []
        self.note_last = -99.0
        self.note_t = 0.0
        self.leaning = 0.0  # where it is heading, followed slowly
        self.stream_part = None
        self.stream_way = 1
        self.stream_wide = 0.8
        self.stream_speed = 1.0
        self.stream_width = 0.8
        self.n = n
        self.flash_colour = np.zeros((n, 3))  # flash per lamp
        self.flash_at, self.flash_hold, self.flash_tail = np.full(n, -99.0), np.ones(n), np.ones(n)
        self.flash_is_white = np.zeros(n, bool)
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
        self.glow_share, self.glow_share_t, self.loudness = 1.0, None, 0.5
        self.glow_from, self.glow_to = np.zeros((n, 3)), np.zeros((n, 3))  # glow: from colour, to colour
        self.glow_at = np.full(n, -99.0)
        self.glow_rise = np.ones(n)
        self.glow_hold = np.zeros(n)
        self.glow_fall = np.ones(n)
        self.glow_tick, self.glow_last = None, []
        self.last, self.last_t = 0, -9.0
        self.order, self.after = None, None
        self.accent_at = np.full(n, -99.0)
        self.accent_power = np.zeros(n)
        self.accent_rise = np.ones(n)
        self.accent_fall = np.ones(n)
        self.accent_colour = np.zeros((n, 3))
        self.accent_last = -9.0
        self.level_watch = None
        # fast hits
        self.hit_used = np.full(n, -9.0)
        self.hit_lamps = []
        self.hit_colour = np.zeros(3)
        self.hit_count = 1
        self.hit_name = None
        self.hit_at = -9.0
        self.hit_end = -9.0
        self.run = None
        self.run_count = 0
        self.fill_t = -99.0
        self.art, self.art_at = None, 0.0
        self.boom_k, self.boom_l, self.boom_c = None, [], 0  # single heavy hit: which one, which lamps, which colour
        self.first = 0
        self.drop_move = None
        self.opened = True
        self.drops = 0
        self.luck, self.bar0 = (0.5, 0.5, 0.5), -9  # calm genres: sometimes one hit more, sometimes one less
        self.heat, self.flash_rise = 1.0, np.full(n, 0.02)  # how slowly each lamp turns on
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
            self.art, self.art_at = art, cue.t
        elif self.art and (cue.section == "stil" or 0 <= cue.t - self.art_at < 4):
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
        # how hard the music itself is, whatever the mode: house stays house, also at High
        self.hard = s["hard"] = clamp((allowed(cue.heat, 1.0, s["genre"]) - 0.7) / 0.25, 0, 1)
        cue = replace(cue, heat=allowed(cue.heat, s["intensity"], s["genre"]))
        if s["builds"] != 1 and (cue.section == "build" or cue.run or cue.climb):
            cue = self.tuned_build(cue, s["builds"])
        # in calmer genres the light grows toward a climax, without strobes and without black
        if cue.heat < 0.7 and cue.section == "build":
            cue = replace(cue, flash=False, dark=False, to_drop=None)
        # by ear a weak run-up stays a soft swell, also in dance music
        if (cue.section == "build" or cue.run) and self.grade(cue) and cue.flash and cue.to_drop is None:
            cue = replace(cue, flash=False)
        # strobes belong to the last stretch before the drop: until then a build-up only swells
        if cue.section == "build" and cue.flash and cue.step < 2 and self.pushing(cue) < 0.6 - 0.25 * self.hard:
            cue = replace(cue, flash=False, run=min(cue.run, 0.48))
        self.heat, gentle = cue.heat, cue.heat < GENTLE
        dt = clamp(cue.t - self.mood_t, 0, 0.1)
        if gentle:
            cue = self.remember(cue, dt)
        self.mood_t = cue.t
        self.lifted += min(1.0, dt / 1.0) * ((cue.lift if gentle else 0.0) - self.lifted)
        self.lively += (min(1.0, dt / 1.5)
                * ((max(clamp((cue.force - 0.2) / 0.5, 0, 1), 0.9 * cue.edge * cue.wall) if gentle else 0.0)
                - self.lively))
        self.zesty += (min(1.0, dt / 3.0)
                * ((cue.zest * min(1.0, s["beat"]) * (1 - 0.4 * tame)
                * (0.7 + 0.3 * clamp(cue.heat / 0.08, 0, 1))
                if gentle else 0.0)
                - self.zesty))
        self.strength += min(1.0, dt / (0.9 if cue.power > self.strength else 1.8)) * (cue.power - self.strength)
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
                    self.glow_share = min(self.glow_share, 2 * float(np.median(self.prev.max(1))))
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
            hit = self.motion.hits[self.spot_of]
            self.pulse_due = np.where(
                    (hit > 0) | (cue.t - self.pulse_heard > 18 / cue.bpm) | (cue.t < self.pulse_heard),
                    hit, self.pulse_due)
            self.pulse_heard = np.where(hit > 0, cue.t, self.pulse_heard)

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
            self.glow_to[:], self.glow_at[:], self.glow_hold[:], self.glow_share = out, cue.t - 9, 9 + 0.5 * np.arange(
                    n), 1.0
        else:
            # in the white window the strobes lead on the beat
            strikes, white, painted = None, self.white(cue, s) if sec == "drop" and strobe else 0.0, False
            quiet = sec == "break" or cue.drive < 0.3 and sec != "build"
            if (cue.hit and strobe and cue.club > 0.3 and self.worth(cue)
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
                    glow = self.rouse(cue, n, pal, glow)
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
                elif self.glow_share > 0.5 and sec != "drop":
                    glow = brightest(glow, self.accent(cue, n, pal))
                painted = not fest and not gentle and cue.club > 0.3 and (cue.pulse or not quiet)
                glow = self.paint(cue, n, pal, glow, painted,
                        0.0 if white else 0.35 if strikes is not None else max(0.4, self.glow_share))
                if not fest:
                    glow = self.stream(cue, n, glow)
                    glow = (self.drift(cue, n, pal, self.sway(cue, n, pal, glow)) if gentle
                            else self.rouse(cue, n, pal, self.follow(cue, n, pal, glow, quiet)))
                if gentle:
                    extra = self.moments(cue, n, pal)
                    # during a drum solo the glow gives way to the hits
                    glow = brightest(glow * (1 - 0.5 * self.solo), extra)
                # calm genre: the build-up is just light that grows slowly, without a heartbeat
                if gentle and sec == "build":
                    glow = glow * (0.7 + 0.3 * cue.progress)
                out, black = brightest(brightest(flash, glow),
                        self.falling(cue, n)), strobe and (self.glow_share < 0.5 or white > 0 or fest and not gentle)
            if cue.boom and strobe and (quiet or sec == "groove" and cue.drive < 0.5) and not cue.dark:
                out = self.boom(cue, n, pal, np.clip(out, 0, 1))
            if strobe and not hold and not fest and (cue.bounce or self.bounce_level):
                out = self.rebound(cue, n, pal, out, max_hz, white if sec == "drop" else 0.0)
                black = black or self.bounce_level > 0.5
            out = self.shape(cue, np.clip(out, 0, 1), gentle, dt)
            if s["intensity"] >= 0.25 and not cue.dark and cue.held is None:
                out = self.special(cue, n, pal, out, gentle, dt)
            if (strobe and s.get("lasers", True) and cue.held is None
                    and (wild > 0.5 or s.get("lasers_default") and s["intensity"] > 0.85)):
                self.beam = self.laser.step(cue, pal, self.first)
                lead = self.laser.lead if not gentle else 0.0
                if lead > 0.02:  # the lasers lead: the same picture rolls through the room, and the rest gives way
                    # the accelerating flashes of a build-up and the heavy hits remain
                    keep = 0.35 if sec == "build" else 0.5 if n > 3 else 0.85
                    out, black = brightest(out * (1 - keep * lead), self.laser.light(n) * min(1.0, 1.15 * lead)), True
            if (wild and strobe and cue.held is None and not cue.dark
                    and not (sec == "build" and cue.to_drop is not None and cue.to_drop * cue.bpm < 66)):
                out = self.moved(cue, n, pal, out, gentle, max_hz)
            if strobe and not gentle and cue.held is None:
                out = self.blackout(cue, n, out, white, dt)
                black = black or self.peak_dark > 0
        out = np.clip(out, 0, 1)
        if black:
            out = out * hi if not hold else out
        else:
            lum = out.max(1, keepdims=True)
            hue = np.where(lum < 1e-3, pal[0], out / np.maximum(lum, 1e-3))
            low = lo * (1 - self.image_on)  # under the moving picture a lamp may really go out
            out = hue * (low + (hi - low) * lum)
        if not fast and self.prev is not None and len(self.prev) == n:
            out = self.prev + 0.12 * (out - self.prev)
        dt, self.prev_t = clamp(cue.t - self.prev_t, 0, 0.1), cue.t
        # safety net: whatever happens, calm light never changes abruptly
        if gentle and not hold and self.prev is not None and len(self.prev) == n:
            k = (1
                    - math.exp(
                    -dt / max(0.05 if self.solo > 0.3 else 0.08,
                    CALM_LAG
                    * (1 - 0.6 * self.lively * (1 - self.zesty) - self.zesty - 0.9 * self.solo
                        - 0.25 * cue.edge * self.lively
                    - 1.1 * min(1.0, max(0.0, cue.heat - 0.22) / 0.26)))))
            out = self.mellow(cue, out)
            self.eased = self.prev.copy() if self.eased is None else self.eased + k * (out - self.eased)
            out = self.breathe(cue, self.prev + k * (self.eased - self.prev), dt)
        else:
            self.eased = None
        out = self.ease(np.clip(out, 0, 1), dt, cue, s, gentle)
        out = self.limiter.apply(np.clip(out, 0, 1), cue.t, LAMP_HZ)
        if self.bounce_level > 0.02:  # a fast growl rolls on through the lamps, but never makes one lamp flicker
            out = self.bounce_limit.apply(out, cue.t, LAMP_RATE)
        if n == 2 and not gentle and (sec == "build" or wild):
            out = self.apart(out, cue.t)
        if not gentle and not hold:
            out = self.steady(out, cue.t, dt, (0 <= cue.t - self.hit_used) & (cue.t - self.hit_used < 0.14)
                    | bool(cue.dark or self.peak_dark > 0.3))
        self.prev = out
        return self.bow(cue, self.veil(cue, n, out, gentle, dt), gentle, dt) if not hold else out

    def shape(self, cue, out, gentle, dt):
        """The big line of the song: a quiet part burns lower and a full part fuller. So you also see how much energy
        the music gives without following the rhythm, and a drop has something to rise above. A build-up climbs from
        the one to the other."""
        c, p = self.s["contrast"], self.strength
        want = (1 - min(0.7, 0.35 * c) * clamp((0.5 - p) / 0.35, 0, 1) if gentle
                else 1 - min(0.8, 0.65 * c) * clamp((0.62 - p) / 0.4, 0, 1))
        if cue.section == "drop":
            want = 1.0
        elif cue.section == "build" or cue.run:
            want += (1 - want) * clamp(1.4 * max(cue.progress, cue.run), 0, 1)
        up = 1.2 if gentle else 0.12 if cue.section == "drop" else 0.5
        self.line += (want - self.line) * (1 - math.exp(-dt / (up if want > self.line else 1.5)))
        # fuller only where something really drives: right after a hard song a calm intro still counts as full
        push = clamp(2.5 * max(cue.drive, cue.wall), 0, 1) * (1 - min(1.0, self.bounce_level))
        full = 0.0 if gentle else 0.35 * clamp((p - 0.58) / 0.3, 0, 1) * push
        # only for the lamps that really strike: the glow in between stays low. White keeps to its own brightness
        top = out.max(1)
        more = np.where(out.min(1) > 0.85 * top, 0.0, full * np.clip((top - 0.3) / 0.3, 0, 1))
        return np.minimum(out * (self.line + more)[:, None], 1.0)

    def bow(self, cue, out, gentle, dt):
        """Calm music with a heavy, long tone that keeps coming back: every time it sounds, the light bends down with
        it, and when it dies away the light comes back slowly. So you see the tone come and go."""
        want = cue.toll if gentle else 0.0
        self.toll_level += (want - self.toll_level) * (1 - math.exp(-dt / (0.35 if want > self.toll_level else 0.9)))
        return out * (1 - 0.8 * self.toll_level) if self.toll_level > 0.005 else out

    def moved(self, cue, n, pal, out, gentle, room):
        """Mode High: the lamps feel the spots move. If a spot swings slowly, its lamp waves softly with it; if it
        turns toward the audience, the lamp swells; and if it whooshes past on the beat or reaches its turning
        point there, its lamp gives a pulse. If the music flashes on that beat itself, that lamp gets the flash
        (see steer); otherwise a pulse is only added if there is room for it, and never on all lamps together.
        Calm music only gets the wave."""
        m, h, t, k = self.motion, self.spot_of, cue.t, self.wild * (1 - 0.7 * self.laser.lead)
        slow = np.clip(1 - m.speed / 45, 0, 1) * np.clip(m.speed / 4, 0, 1)
        wave = np.clip((m.p[1] - 36) / 14, -1, 1) * slow
        rise = np.clip(m.v[1] / 60, 0, 1)
        now = out.max(1)
        out = out * (1 + k * (0.5 * wave + 0.5 * rise))[h][:, None]
        if gentle:
            return out
        lead = (0 <= t - self.lead_at) & (t - self.lead_at < 0.3)
        if lead.any():
            # whoever flashes together with the front lamp stays a bit softer
            out[~lead & (t - self.flash_at < 0.3)] *= 1 - 0.35 * k
            # only on the beat or half beat: the fast hits in between belong to the music alone
            for i in np.flatnonzero(self.lead_at == t) if abs((cue.phase * 2 + 0.5) % 1 - 0.5) < 0.16 else ():
                c = pal[h[i] % len(pal)]
                self.pulse_at[i], self.pulse_power[i], self.pulse_colour[i] = t, 0.8, c / max(float(np.max(c)), 1e-6)
        # a pulse always falls on the beat or the half beat, and never in a build-up: that has its own flashes
        # the softer the music, the fewer: there the lamps mostly wave along
        room, most = room * (0.15 + 0.85 * self.hard), max(1, round((0.2 + 0.3 * self.hard) * n))
        tick, late = int(2 * (cue.beat + cue.phase)), cue.phase * 2 % 1 < 0.16
        self.pulse_times = [q for q in self.pulse_times if 0 <= t - q < 1]
        if ((tick != self.pulse_tick or late) and cue.pulse and cue.section in ("groove", "drop")
                and self.pulse_due.any()):
            was = self.prev.max(1) if self.prev is not None and len(self.prev) == n else now
            # which ones are jumping up already
            busy = ((t - self.flash_at < 0.2) | (t - self.hit_used < 0.2) | (t - self.pulse_at < 0.2) | (now
                    - was > 0.12))
            free = [i
                    for i in np.flatnonzero(self.pulse_due) if t - self.pulse_at[i] > 0.45
                        and t - self.flash_at[i] > 0.3
                    and not busy[i] and now[i] < 0.6]
            free = sorted(free,
                    key=lambda i: (-self.pulse_due[i], (i * 5 + cue.beat) % n))[:max(0,
                        most - int(busy.sum()))]
            # together with a flash that is already there
            same = t - self.last_t < 0.09 or self.pulse_times and t - self.pulse_times[-1] < 0.09
            if (free
                    and (same
                    or len(self.pulse_times) + sum(t - q < 1 for q in self.times) < room and t - self.last_t > 0.14
                    and (not self.pulse_times or t - self.pulse_times[-1] > 0.14))):
                for i in free:
                    c = out[i] if now[i] > 0.2 else pal[h[i] % min(2, len(pal))]
                    self.pulse_at[i], self.pulse_power[i] = t, 0.6 + 0.4 * self.pulse_due[i]
                    self.pulse_colour[i] = c / max(float(c.max()), 1e-6)
                if not same:
                    self.pulse_times.append(t)
            self.pulse_due[:] = 0
        self.pulse_tick = tick
        x, fall = t - self.pulse_at, 0.55 * 60 / cue.bpm
        env = (np.clip(x / 0.05, 0, 1) * np.exp(-np.maximum(x - 0.08, 0) / fall * 2) * (x < 3 * fall)
                * self.pulse_power
                * k)
        # together with the flashes never more than half of the room: the oldest pulse makes way
        over = [i
                for i in np.argsort(-self.pulse_at, kind="stable") if env[i] > 0.4 and now[i] <= 0.5][max(0,
                max(1, (n + 1) // 2) - int((now > 0.5).sum())):]
        env[over] = 0.4
        full = brightest(out, self.pulse_colour * env[:, None])
        # when all spots swing as one, their lamps still never jump up together: one keeps the light it had
        if n > 1 and self.prev is not None and len(self.prev) == n:
            was, up = self.prev.max(1), full.max(1)
            if (up - was > 0.3).all():
                i = int(np.argmin(now))
                full[i] *= (was[i] + 0.25) / up[i]
        return full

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
                flash=False, mark=None, due=0.0)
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
            if self.toll_level > 0.4:
                return "Dimming with the returning tone"
            if self.solo > 0.5:
                return "Following the drums"
            if 0 <= cue.t - self.bloom_last < 2.2:
                return "Opening up with the melody"
            if sec == "build":
                return "Slowly growing brighter"
            if cue.t - self.swell_last < 1.2 and (self.zesty > 0.52 or self.heat > 0.23 and cue.since_kick < 1):
                return "One light on every kick"
            if self.drift_level > 0.45:
                return "Drifting along with the music"
            return "Swelling with the music" if self.lively > 0.3 else "Soft glow, following the melody"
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
        if self.bounce_level > 0.6:
            return "Bouncing with the bass"
        if sec == "drop":
            return ("Drop! White flashes on the beat" if self.white(cue, s) and s["white"] > 0.05
                    else "Drop! Colours at full speed")
        if sec == "break":
            if self.stream_level > 0.4 or cue.run:
                return ("Colours rolling towards the drop" if cue.to_drop is not None
                        else "Colours rolling, the tension rises")
            return "Waking up, a colour on every beat" if self.rouse_level > 0.5 else "Quiet part, soft glow"
        if self.rare(cue, "fill") and cue.t - self.hit_at < 0.6:
            return "A drum fill that stands out"
        if self.burst and cue.t - self.burst[1] < 2 and self.burst[2] > 0.5:
            return dict(entry="Everything comes in, the room opens up", gap="And the music is back").get(self.burst[0],
                    "The rhythm changes, so does the light")
        if cue.t - self.hit_at < 0.6:
            return "Following every fast hit"
        if self.image_name and cue.t - self.image_t < 0.5 and cue.t - self.last_t > 0.5:
            return SAY[self.image_name]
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
            return peak * min(1.25, 0.55 + 0.45 * drops) * (0.7 + 0.3 * cue.weight)
        if cue.section == "build":
            return 2.5 + (peak - 2.5) * cue.progress
        return 3 + 2.5 * energy * (0.5 + 0.5 * cue.arc)
