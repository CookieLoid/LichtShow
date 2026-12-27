"""Build-ups and drops: from the first rise to the hit. Part of Show (see show.py)."""
import math
from dataclasses import replace

import numpy as np

from lamps import brightest, fade, ladder, many
from maths import clamp
from tuning import SMALL

REST = 25.0  # seconds between two strobe peaks


class Builds:
    """Build-ups and drops: from the first rise to the hit."""
    strobe_t = -99.0  # when the last strobe peak started

    @staticmethod
    def tuned_build(cue, k):
        """Weaker or stronger build-up. At zero the light simply carries on until the drop."""
        if k < 0.05:
            sec = ("groove" if cue.drive >= 0.5 else "break") if cue.section == "build" else cue.section
            return replace(cue, section=sec, run=0.0, climb=0.0, tension=0.0, flash=False, dark=False, to_drop=None,
                    progress=0.0)
        up = lambda v: min(1.0, v * k)
        return replace(cue, progress=up(cue.progress), run=up(cue.run),
                climb=up(cue.climb) if cue.climb is not None else None, tension=up(cue.tension),
                       flash=cue.flash and k > 0.35, to_drop=cue.to_drop if k >= 0.6 else None)

    def open(self, cue, n, s):
        """The hit on beat one of the drop: one or two white lamps, the others open in colour and fade out slowly."""
        self.opened, self.flash_at[:] = True, -99
        self.scene.move = self.drop_move or self.scene.move
        # the first drop still holds something back
        a = self.pick(n, many(n, 1 if self.drops % 2 and s["drops"] < 1.5 or n < 4 else 2), "random")
        white = s["white"] > 0.05 and cue.big and cue.heat >= 0.7 and cue.weight >= SMALL
        self.fire(a, np.ones(3) * self.power(s, 1) if white else self.scene.pal[0], cue.t, 0.16, 0.05)
        self.times.append(cue.t)
        self.after = (cue.t,
                np.array([self.scene.pal[i % len(self.scene.pal)] * (i not in a) for i in range(n)])
                * min(0.8, 0.3 * s["drops"]) * (0.5 + 0.5 * cue.weight))
        self.bar, self.done = None, int(cue.beat * 4 + int(cue.phase * 4))

    def falling(self, cue, n):
        if self.after is None or len(self.after[1]) != n or cue.t - self.after[0] > 240 / cue.bpm:
            return np.zeros((n, 3))
        return self.after[1] * (1 - (cue.t - self.after[0]) * cue.bpm / 240) ** 2

    @staticmethod
    def window(cue, s):
        """How many beats the strobes at a drop last: one bar, or two for a drop at full power with much energy.
        Only with the drops turned up very far three. Longer, and it is no longer a hit."""
        bars = round((1.1 + 1.4 * s["energy"]) * s["drops"] * (0.6 + 0.4 * cue.weight) * cue.bpm / 240)
        most = 3 if s["drops"] > 1.6 else 2
        return 4 * min(max(1, bars), most if s.get("hard", 1) > 0.5 and cue.weight > 0.7 else 1)

    def white(self, cue, s):
        """How far the strobe window at the drop has progressed (0..1], or 0 outside it. The setting `white` only
        decides the colour of these strobes: with white off, a drop is still a drop."""
        # a drop that does not stay hard was not one
        if not cue.big or cue.heat < 0.7 or cue.drive < 0.3 and cue.since_drop > 0.6:
            return 0.0
        # three beats without kick: the drop is over, so the white is too
        if cue.since_drop > 0.6 and cue.since_kick * cue.bpm > 180:
            return 0.0
        if cue.weight < SMALL:  # the music holds back most of its power here, so the light does too
            return 0.0
        # a strobe that keeps coming back is no peak any more: after one the room first gets a rest
        start = cue.t - cue.since_drop
        if abs(start - self.strobe_t) > 1:
            if 0 < start - self.strobe_t < REST:
                return 0.0
            self.strobe_t = start
        x = cue.since_drop * cue.bpm / 60 / self.window(cue, s)
        return max(0.02, x) if x < 1 else 0.0

    # --- build-up and drop ----------------------------------------------------
    @staticmethod
    def whiter(q):
        """How much white is in the build-up flashes: the build-up starts in colour and is white halfway."""
        return clamp((q - 0.12) / 0.35, 0, 1)

    @staticmethod
    def power(s, q):
        """Brightness of a white flash. The setting applies on average: softer early in a build-up, brightest at the
        peak of the drop."""
        return min(1.0, s.get("strobe_level", 1) * (0.75 + 0.85 * q))

    def knock(self, cue, n, pal, max_hz):
        """A build-up with a hit on every beat asks for no strobes but separate flashes: other lamps each time,
        brighter toward the drop."""
        key = ("klap", cue.beat)
        if key == self.done or cue.phase > 0.5 or cue.t - self.last_t < 0.9 / max_hz:
            return
        self.done = key
        u = max(cue.run, cue.progress)
        self.flash_at[:] = -99
        self.fire(self.pick(n, many(n, 1 + (u > 0.5 and n > 3)), "random"),
                pal[cue.beat // 4 % len(pal)] * (0.6 + 0.4 * u), cue.t, 0.15, 0.12)

    def pushing(self, cue):
        """0..1: how far the flashing part of the build-up is. This way a short build-up still goes through all
        steps."""
        # by ear: nobody knows when the drop falls, so start slowly and speed up
        if cue.to_drop is None:
            if not cue.flash:
                return cue.progress
            dt = cue.t - self.push_t
            if not 0 <= dt < 6:  # a moment of doubt is not a new build-up
                self.push_at, self.push_q, dt = cue.t, 0.0, 0.0
            self.push_t = cue.t
            run, near = (cue.t - self.push_at) * cue.bpm / 60, clamp((cue.progress - 0.45) / 0.35, 0, 1)
            # the last speed-up falls at the end of a block of 16 beats; if no drop comes then, it starts again
            self.push_q = max(self.push_q - 0.4 * min(dt, 0.1),
                    0.2 + 0.45 * min(1.0, run / 20) + 0.35 * near * cue.swell ** 1.5)
            return self.push_q
        if not cue.flash:
            return cue.progress
        if self.push0 is None or not 0 <= cue.t - self.push_t < 1:
            self.push0 = max(cue.to_drop, 0.5)
        self.push_t = cue.t
        left = 1 - cue.to_drop / self.push0
        return clamp(left if self.push0 * cue.bpm < 60 * 17 else max(cue.progress, left ** 2), 0, 1)

    def grade(self, cue):
        """Tracks how good this build-up is compared with an average build-up, -1..1, and says whether it is too weak
        to flash. Follows slowly, because by ear the judgement changes along the way. Only in dance music: in calm
        music this measure says nothing."""
        dt, self.build_quality_t = cue.t - self.build_quality_t, cue.t
        g = (2 * cue.good - 1) * min(1.0, max(0.0, (cue.heat - 0.4) / 0.3))
        if cue.to_drop is not None:
            g = max(g, -0.5)  # the drop is certainly coming: then the build-up may at most be a bit more restrained
        self.build_quality = (g if not 0 <= dt < 1
                else self.build_quality + min(1.0, dt / 0.8) * (g - self.build_quality))
        self.faint = self.build_quality < (-0.55 if self.faint and 0 <= dt < 1 else -0.7)
        return self.faint

    def hush(self, cue, n, pal):
        """After a false peak: everything off, together with the music. After that at most one lamp per group of six
        breathes along very softly, so the real drop can still make the whole room burst open. In real silence and
        in the last beats before the drop it stays completely dark."""
        self.stream_level, self.push0, self.done, self.fade, self.fade_t = 0.0, None, None, 0.0, cue.t
        self.flash_at[:] = -99
        out, left = np.zeros((n, 3)), 99.0 if cue.to_drop is None else cue.to_drop * cue.bpm / 60
        up = min(1.0, max(0.0, (cue.held - 1.5) / 3)) * min(1.0, max(0.0, (left - 1) / 2))
        if up <= 0 or cue.level < 0.1:
            return out
        x = cue.held / 8  # every two bars the next lamp takes over
        for g in range(max(1, n // 6)):
            for k, w in ((int(x), 1 - max(0.0, x % 1 - 0.7) / 0.3), (int(x) + 1, max(0.0, x % 1 - 0.7) / 0.3)):
                i = (self.first + 3 * g + 5 * k) % n if n > 1 else 0
                out[i] = np.maximum(out[i],
                        pal[k % len(pal)] * w * up * (0.1 + 0.14 * min(1.0, cue.level + cue.bloom)))
        return out

    def build(self, cue, n, pal, s, calm, max_hz, strikes=None):
        """The tension grows with the music, in two steps. In the run-up the glow pulls back briefly and then returns
        lamp by lamp, brighter and with an ever faster heartbeat. In the build-up itself it flashes: from once per
        beat to faster, first in colour and then white. Just before the drop the light holds its breath along with
        the music."""
        p, t, r, x = cue.progress, cue.t, self.rng, cue.beat + cue.phase
        # the last beat is dark, unless the roll runs on up to the drop: then only a very short breath
        if cue.dark or (cue.to_drop is not None and cue.to_drop < (60 if strikes is None else 18) / cue.bpm):
            return np.zeros((n, 3)), True
        u = cue.run or p
        g = self.build_quality
        q = self.pushing(cue)
        if self.order is None or len(self.order) != n:
            self.order = r.sample(range(n), n)
        # the bed: lamp after lamp added, with a heartbeat that gets deeper and faster
        bed, lit = np.zeros((n, 3)), max(1.0, n * (0.2 + 0.85 * u) * (1 + 0.2 * g))
        # from one hit per four beats to one per two, without a jump
        fast = min(1.0, max(0.0, (u - 0.3) / 0.1))
        white = 0.5 * u ** 3 * s["white"]
        size = ((0.33 + 0.65 * u if cue.run else 0.08 + 0.2 * p) if not cue.flash
                else max(0.12 + 0.26 * q, 0.6 - 2.4 * q))
        size *= 1 + 0.3 * g - 0.8 * max(0.0, -0.55 - g)  # a run-up without flashes also stays soft
        turn = [pal[c % len(pal)] for c in (0, 1, 0, 2)]
        for j, i in enumerate(self.order):  # each lamp its own colour and hit: in turn, never all the same
            # softly up and down, no flash
            slow, quick = (0.5 + 0.5 * math.cos(2 * math.pi * (x / b + 0.5 * (j % 2))) for b in (4, 2))
            pulse = (1 - 0.4 * (1 - fast) * slow - 0.35 * fast * quick) * (1 - 0.12 * (j % 3))
            c = x / 8 + j / n  # lamp after lamp moves on to the next colour
            mix = min(1.0, max(0.0, (c % 1 - 0.8) / 0.2))
            tint = fade(turn[(j + int(c)) % 4], turn[(j + int(c) + 1) % 4], mix)
            bed[i] = (tint * (1 - white) + white) * clamp(lit - j, 0, 1) * size * pulse
        short = self.push0 is not None and self.push0 * cue.bpm < 60 * 17 and cue.to_drop is not None
        steps = ladder(cue.bpm / 60,
                max(max_hz, 3.5 + 2.5 * s["energy"] * q) if short or cue.to_drop is None else max_hz,
                1 if short else 0.5)
        rate = steps[min(int(q * (1 + 0.2 * g) * len(steps)), len(steps) - 1)]
        # by ear, only follow every hit once the drop seems really close: build up calmly first
        known = cue.to_drop is not None
        roll, sub = cue.step >= 2 and cue.flash, max(1, cue.step)
        if roll:  # a roll: strobes at exactly the same tempo, as fast as allowed
            while sub > 1 and sub * cue.bpm / 60 > max(max_hz, 3.5 + 2.5 * s["energy"] * q) * 1.05:
                sub = sub / 2 if sub != 3 else 1
            rate, q = max(sub, 1), max(q, 0.35 if cue.step < 3 else 0.7)
        if (strikes is not None and not roll
                and (cue.dark
                or (known or q > 0.8 or 0 < 48 / cue.bpm / rate <= cue.hit[3])
                and (not short or 0 < cue.hit[3] <= 72 / cue.bpm / rate))):
            # the music plays a roll itself: follow it, with the rest a bit darker
            self.done = None
            return brightest(strikes, bed * 0.45), True
        if not cue.flash and cue.step == 1 and cue.run + p > 0.05:
            self.knock(cue, n, pal, max_hz)
            # separate hits: a flash on each hit, while the glow underneath keeps growing
            pop = np.clip(1 - (t - self.flash_at - self.flash_hold) / np.maximum(self.flash_tail, 0.03), 0, 1)[:,
                    None]
            bed = brightest(self.flash_colour * pop, bed * (0.8 - 0.25 * u))
        if not cue.flash:  # the ordinary glow makes way for the run-up
            if not cue.run:  # not sure a drop is coming: only grow along softly
                self.fade, self.fade_t = 1.0, t
                return np.minimum(calm * (0.75 + 0.35 * min(1.0, p / 0.7)) + 0.5 * bed, 1), False
            self.fade, self.fade_t = clamp(1 - 2.5 * u, 0, 1), t
            return brightest(bed, calm * self.fade), False
        # the first flashes are soft and swell: the longer the build-up, the more gradual
        gone = ((self.push0 - cue.to_drop if cue.to_drop is not None and self.push0 is not None else t - self.push_at)
                * cue.bpm / 60)
        full = (min(12.0, 0.6 * self.push0 * cue.bpm / 60) if cue.to_drop is not None and self.push0 is not None
                else 12.0)
        soft = 0.4 + 0.6 * clamp(gone / max(full, 2.0), 0, 1)
        # the flashes: as fast as the moment asks; single hits in the music do not stop the speed-up
        key = (rate, int(x * rate * 2 + 1e-6) // 2)
        if key != self.done:
            fresh = not isinstance(self.done, tuple) or key[1] != self.done[1] or key[0] == self.done[0]
            self.done = key
            if fresh and t - self.last_t > 0.9 / max(max_hz, rate * cue.bpm / 60):
                w = min(1.0, self.whiter(q) * (1 + 0.3 * g)) * s["white"]
                c = pal[0] * (1 - w) + w
                self.flash_at[:] = -99
                gap = 60 / cue.bpm / rate
                # toward the drop more and more often two lamps at once
                k = 2 if n > 3 and r.random() < 0.15 + 0.75 * q + 0.3 * g else 1
                k += n > 5 and k == 2 and r.random() < 1.5 * q * g  # and in a very good build-up three
                self.fire(self.pick(n, many(n, k), "random"),
                        c * soft * (0.7 + 0.3 * q) * (1 + 0.25 * g) * (1 - w + w * self.power(s, q)), t,
                        clamp(0.42 * gap, 0.07, 0.15), 0.03)
        on = (t - self.flash_at < self.flash_hold)[:, None]
        # the glow gradually gives way to the flashes
        want, dt = clamp(0.8 - 1.6 * max(u - 0.5, q), 0, 1), t - self.fade_t
        self.fade = (min(want, 0.4) if not 0 <= dt < 0.5
                else self.fade + clamp(want - self.fade, -dt / 0.5, dt / 0.8))
        self.fade_t = t
        return np.where(on, brightest(self.flash_colour, bed), brightest(bed, calm * self.fade)), self.fade < 0.5
