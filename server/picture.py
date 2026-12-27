"""The moving picture: the lamps as one row on which something travels, opens or answers, in time with the music. Part
of Show (see show.py).

This carries the show in every part with a beat. A flash is a full stop; this is the sentence. What it looks like
follows the feeling of the part: held back it breathes and flows, at full power it runs and hits on the beat."""
import math

import numpy as np

from lamps import brightest, fade
from maths import clamp

FIGURES = {"soft": ("breath", "tide", "cross", "open"), "warm": ("sweep", "answer", "pump", "cross", "open"),
        "full": ("chase", "ripple", "answer", "sweep", "pump")}
SAY = dict(breath="The room breathes with the music", tide="A slow wave rolls through the room",
        cross="Two waves glide through each other", open="The light opens up from the middle",
        sweep="A wave sweeps along your lights", answer="Left and right answer each other",
        pump="The room pumps with the kick", chase="The light runs along your lamps",
        ripple="Every beat ripples outwards")


class Picture:
    """The moving picture under the hits."""

    def picture_reset(self, n):
        self.image_name, self.image_was, self.image_block, self.image_t = None, None, None, -9.0
        self.image_last, self.image_energy, self.image_way = [], 0.5, 1
        self.peak_dark, self.image_light = 0.0, None
        self.image_on, self.image_room, self.share_t = 0.0, 1.0, -9.0
        self.calm_v, self.calm_at, self.calm_up = None, np.full(n, -9.0), np.zeros(n, bool)

    def paint(self, cue, n, pal, glow, wanted, room):
        """Lays the picture over the glow. It comes and goes gradually, and gives way to the hits without a jerk: music
        that hovers around the limit must never make the lamps flicker."""
        dt, self.share_t = clamp(cue.t - self.share_t, 0, 0.1), cue.t
        self.image_on = clamp(self.image_on + (dt / 0.8 if wanted else -dt / 1.2), 0, 1)
        if self.image_on <= 0:
            self.image_room = room
            return glow
        self.image_room += (room - self.image_room) * (1 - math.exp(-dt / (0.12 if room < self.image_room else 0.35)))
        k = self.image_on * self.image_on * (3 - 2 * self.image_on)
        return brightest((1 - 0.75 * k) * glow, self.image(cue, n, pal, self.image_room * k))

    def figure(self, name, n, x, force):
        """How bright every lamp is, 0..1. x: beats; force: how hard the beat comes through."""
        u = np.arange(n) / (n - 1) if n > 1 else np.array([0.5])
        u = u if self.image_way > 0 else 1 - u
        mid, p = np.abs(2 * u - 1), x % 1
        wave = lambda q: 0.5 + 0.5 * np.cos(2 * math.pi * q)
        beat = 1 - force * (1 - (1 - p) ** 1.5)
        near = lambda at, wide: np.exp(-((u - at) / max(wide, 0.8 / n)) ** 2)
        if name == "breath":  # the middle first, the outside follows
            return 0.1 + 0.9 * wave(x / 8 - 0.3 * mid) ** 1.4
        if name == "tide":
            return 0.08 + 0.92 * wave(x / 16 - 0.7 * u) ** 1.8
        if name == "cross":
            return np.clip(0.75 * wave(x / 8 - 0.6 * u) ** 2 + 0.6 * wave(x / 12 + 0.6 * u) ** 2, 0.05, 1)
        if name == "open":  # in four bars from the middle to the whole room, and back again
            y = 0.5 - 0.5 * math.cos(2 * math.pi * x / 32)
            return np.clip(1.6 * y + 0.35 - 1.1 * mid, 0.05, 1) * (0.75 + 0.25 * beat)
        if name == "sweep":  # there in a bar, and back in a bar
            y = 0.5 - 0.5 * math.cos(2 * math.pi * x / 8)
            return 0.04 + 0.96 * near(y, 0.26) * beat
        if name == "answer":
            a = clamp((0.5 + 0.5 * math.sin(2 * math.pi * x / 4)) * 3 - 1, 0, 1)
            side = u < 0.5 if n > 1 else np.array([True])
            return np.where(side, a, 1 - a) * (0.4 + 0.6 * beat) + 0.03
        if name == "pump":  # everything gives way to the kick and swells back
            swell = 0.25 + 0.75 * p ** 0.8 * max(force, 0.4) + 0.5 * (1 - force)
            return swell * (0.55 + 0.45 * wave(x / 16 - 0.5 * u))
        if name == "chase":  # a head with a tail, around in a bar
            d = ((x / 4 - u * (n - 1) / n) % 1) if n > 1 else np.array([p])
            return np.exp(-3.4 * d) * (0.6 + 0.4 * beat)
        if name == "ripple":
            return np.exp(-((mid - 1.25 * p) / 0.4) ** 2) * (1 - 0.6 * p) + 0.03
        raise KeyError(name)

    def image(self, cue, n, pal, room):
        """The picture of this moment in colour, (n, 3). `room` 0..1: how much of it the hits on top leave."""
        dt, self.image_t = clamp(cue.t - self.image_t, 0, 0.1), cue.t
        want = clamp(0.65 * self.strength + 0.35 * max(cue.drive, cue.wall), 0, 1) * (0.5 + 0.5 * cue.heat)
        self.image_energy += (want - self.image_energy) * (1 - math.exp(-dt / 1.5))
        e = self.image_energy
        kind = "soft" if e < 0.42 or cue.section == "break" else "warm" if e < 0.68 else "full"
        block = (cue.section, (cue.beat // 4 - self.first) // 8)
        x = cue.beat + cue.phase
        force = clamp((e - 0.25) / 0.5, 0, 1) * min(1.0, 0.4 + 0.6 * self.s["beat"])
        if self.image_name is None or block != self.image_block and (
                self.image_name not in FIGURES[kind] or block[1] != (self.image_block or (0, None))[1]):
            opts = [k for k in FIGURES[kind] if k not in self.image_last[-2:]]
            if self.image_name:
                self.image_was = (self.image_name, self.image_way, cue.t)
            self.image_name, self.image_way = self.rng.choice(opts), self.rng.choice((-1, 1))
            self.image_last = (self.image_last + [self.image_name])[-3:]
        self.image_block = block
        light = self.figure(self.image_name, n, x, force)
        if self.image_was:  # one picture slides over into the next
            k = (cue.t - self.image_was[2]) * cue.bpm / 120
            if 0 <= k < 1:
                way, self.image_way = self.image_way, self.image_was[1]
                light = light * k + self.figure(self.image_was[0], n, x, force) * (1 - k)
                self.image_way = way
            else:
                self.image_was = None
        # the colour flows along too: two colours at a time, never the whole rainbow
        out = np.zeros((n, 3))
        for i in range(n):
            c = clamp(1.5 * math.cos(2 * math.pi * (x / 32 - 0.45 * i / max(n - 1, 1))) + 0.5, 0, 1)
            out[i] = fade(pal[1 % len(pal)], pal[0], c)
        # it flows: also on the beat a lamp swells up, and leaves the jumping to the real hits
        light = np.clip(light, 0, 1)
        if self.image_light is not None and len(self.image_light) == n:
            light = np.clip(light, self.image_light - dt / 0.3, self.image_light + dt / (0.3 - 0.12 * e))
        self.image_light = light
        size = (0.3 + 0.65 * e) * room
        return out * light[:, None] * size

    def steady(self, out, t, dt, free):
        """Many layers together make a lamp tremble: up, down and up again within a blink. A lamp that just rose must
        first rest before it jumps up again; a real hit may come back sooner than a ripple. `free`, per lamp: at a
        strobe peak, in a roll or a sudden black everything passes."""
        n, x = len(out), out.max(1)
        if self.calm_v is None or len(self.calm_v) != n:
            self.calm_v, self.calm_at, self.calm_up = out.copy(), np.full(n, -9.0), np.zeros(n, bool)
            return out
        v = self.calm_v.max(1)
        since, rise = t - self.calm_at, x - v
        rested = free | (since < 0) | (since >= np.where(rise > 0.3, 0.2, 0.34))
        start = (rise > 0.02) & ~self.calm_up & rested
        self.calm_at[start] = t
        self.calm_up = (rise >= -0.005) & (self.calm_up | start)
        want = np.where((rise > 0) & ~self.calm_up, np.minimum(x, v + 0.5 * dt), np.maximum(x, v - dt / 0.14))
        want = np.where(free, x, want)
        colour = np.where(x[:, None] > 0.01, out / np.maximum(x, 0.01)[:, None],
                self.calm_v / np.maximum(v, 0.01)[:, None])
        self.calm_v = np.clip(colour * want[:, None], 0, 1)
        return self.calm_v.copy()

    def blackout(self, cue, n, out, white, dt):
        """At the peak only the strobe counts: a few lamps hit, and everything else is really dark. Light, dark, light,
        dark. That is what makes a strobe a strobe."""
        peak = 1.0 if white > 0 else (clamp((self.pushing(cue) - 0.45) / 0.2, 0, 1)
                if cue.section == "build" and cue.flash and not cue.dark else 0.0)
        self.peak_dark = peak if peak > self.peak_dark else max(peak, self.peak_dark - dt / 0.8)
        if self.peak_dark <= 0 or n < 2:
            return out
        x = cue.t - self.flash_at
        on = (x >= 0) & (x < self.flash_hold + self.flash_tail) | (cue.t < self.hit_end + 0.03) & np.isin(np.arange(n),
                self.hit_lamps)
        # a fast roll jumps from lamp to lamp without a gap: the room as a whole must not blink ten times a second
        rolling = cue.t - self.hit_used < 0.14
        on, most = on | rolling, max(1, round(n / 3), int(rolling.sum()))
        if on.sum() > most:
            on[np.argsort(-np.where(on, out.max(1), -1), kind="stable")[most:]] = False
        return np.where(on[:, None], out, out * (1 - self.peak_dark))
