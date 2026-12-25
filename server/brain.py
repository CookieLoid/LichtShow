"""Listens along like a light technician who does not know the song: is it hard or calm now, and is a drop coming?

Ten times a second a small neural network looks at the last sixteen seconds, on seven time scales at once, and at how
long the music has been going on. It learned from hundreds of whole songs, of which the app knows exactly afterwards
what came."""
import os

import numpy as np

from maths import clamp, percentile

W = np.array([10, 25, 50, 100, 200, 400, 800])
_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brain.npz")
NET = {k: v.astype(np.float32) for k, v in np.load(_f).items()} if os.path.exists(_f) else None
FLASH = 0.42  # a build-up must be this sure before there is flashing
AGAIN = 0.55  # and this sure to keep it up for long
OUT = ("hard", "in1", "in4", "in8", "in16", "flash", "rise", "force", "lift")


class Brain:
    def __init__(self):
        self.reset()

    def reset(self):
        self.n = 0
        self.top = None
        self.kick = False
        self.since = 0
        self.run = 0
        self.out = None
        self.x = None
        self.past = []
        self.flash = False
        self.build = False
        self.near = 0.0
        self.p = [0.0, 0.0]
        self.c = [0, 0]
        self.real = False
        self.held = 0
        self.more = 0
        self.spent = False
        self.shut = 0
        # how long the previous calm and the previous hard part lasted, and how many hard parts there have been
        self.calm = 0
        self.hard = 0
        self.on_at = 0
        self.parts = 0

    def look(self, F, own, per, clar, drive):
        """Features of this moment. F: everything still in memory, `own`: how many frames of it belong to this song,
        `drive`: how hard the beats hit according to the fixed rule."""
        F = F[-min(own, len(F)):]
        if len(F) < 50:
            return None
        if self.n % 5 == 0 or self.top is None:
            q = F[-1500::3]
            now = np.concatenate([percentile(q[:, 0:5], 95, axis=0) + 1e-3,
                    percentile(q[:, 5:9], 97, axis=0) + 0.05])
            self.top = now if self.top is None else np.maximum(now, 0.9985 * self.top)
        self.n += 1
        X = np.minimum(F[-800:, :9] / self.top, 1.6)
        C = np.concatenate([np.zeros((1, 9), np.float32), np.cumsum(X, 0, dtype=np.float32)])
        m = len(X)
        w = np.minimum(W, m)
        means = (C[m] - C[m - w]) / w[:, None]
        d = X[-200:, 6:9].sum(1)
        pk = np.flatnonzero((d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:]) & (d[1:-1] > 0.6)) + 1
        k = X[-200:, 5]
        kk = np.flatnonzero((k[1:-1] > k[:-2]) & (k[1:-1] >= k[2:]) & (k[1:-1] > 0.4)) + 1
        z = len(d)
        rate = [(pk >= z - 50).sum(), (pk >= z - 100).sum() / 2, len(pk) / 4, (kk >= z - 50).sum(),
                (kk >= z - 100).sum() / 2, len(kk) / 4]
        g = np.diff(pk[pk >= z - 100])
        even = min(float(g.std() / g.mean()), 1.5) if len(g) > 3 else 1.0
        gap = float(np.median(g)) / per if len(g) > 2 else 1.5
        old = np.diff(pk[pk < z - 60])
        faster = (clamp(np.log((np.median(old) + 1) / (np.median(g[-4:]) + 1)), -1.5, 1.5)
                if len(g) > 3 and len(old) > 3 else 0.0)
        # a sung intro quickly sounds exciting, but only when the onsets increase or become a drum roll is something
        # really coming
        hits = means[:, 6:9].sum(1) + 0.01
        more = m > 500 and hits[4] > 1.2 * max(2 * hits[5] - hits[4], 0.02) or even < 0.25 and len(g) > 5
        self.more = min(self.more + 1, 20) if more else max(self.more - 1, 0)
        self.real = self.parts > 0 or self.more > 9
        on = drive >= 0.5
        self.since = 0 if on else self.since + 5
        if on != self.kick:
            if self.run > 8 * per:  # short interruptions belong to the part itself
                if self.kick:
                    self.hard, self.parts = self.run, self.parts + 1
                else:
                    self.calm = self.run
                if on:
                    self.on_at = 0
            self.kick, self.run = on, 0
        self.run += 5
        self.on_at += 5
        a, b, c = (2 * np.pi * q / per / k for q, k in ((self.run, 16), (self.run, 32), (self.on_at, 32)))
        # a second break often lasts as long as the first
        again = 0.0 if on or not self.calm else min(self.run / self.calm, 2.0)
        return np.concatenate([np.log(means + 0.02).ravel(), rate,
                [even, min(gap, 2), faster, np.log1p(min(own, 6000) / 50), np.log1p(self.since / 50),
                np.log1p(self.run / 50),
                                                                    np.sin(a), np.cos(a), np.sin(b), np.cos(b),
                                                                        3000 / per / 140, clar, np.sin(c), np.cos(c),
                                                                    again, np.log1p(self.calm / per) / 3,
                                                                        np.log1p(self.hard / per) / 3,
                                                                        min(self.parts, 4) / 2, drive]]).astype(
                                                                        np.float32)

    def step(self, F, own, per, clar, drive):
        x = self.look(F, own, per, clar, drive)
        if x is None or NET is None:
            return None
        self.x = x
        h = np.clip((x - NET["m"]) / NET["s"], -4, 4)  # something it never heard must not throw it off
        for i in (1, 2):
            h = np.einsum("...i,...ij->...j", h, NET[f"w{i}"]) + NET[f"b{i}"]
            h = np.maximum(h, 0.1 * h)
        y = np.einsum("ni,nij->nj", h, NET["w3"]) + NET["b3"]  # a few nets together judge a bit better than one
        return self.keep(
                np.concatenate([1 / (1 + np.exp(-np.clip(y[:, :8], -30, 30))), np.tanh(y[:, 8:])], 1).mean(0))

    def keep(self, y):
        self.out = dict(zip(OUT, y.astype(float)))
        self.past = self.past[-24:] + [y]
        self.p[0] += 0.35 * (0.6 * y[5] + 0.6 * y[2] + 0.2 * y[6] - self.p[0])
        self.p[1] += 0.35 * (y[6] - self.p[1])
        self.held = self.held + 1 if self.flash else max(0, self.held - 1)
        self.flash, self.build = self._gate(0, self.flash, FLASH, 0.67 * FLASH, 10), self._gate(1, self.build, 0.42,
                0.26, 12)
        # how close a drop seems: far away mainly the expectation at 16 and 8 s counts, and only just before it do
        # those at 4 and 1 s rise
        now = (0.15 * min(1, y[4] / 0.8) + 0.2 * min(1, y[3] / 0.7) + 0.35 * min(1, y[2] / 0.6)
                + 0.3 * min(1, y[1] / 0.4))
        self.near = max(float(now), self.near - 0.012)
        return self.out

    def sure_calm(self):
        return len(self.past) > 5 and max(y[0] for y in self.past[-5:]) < 0.2

    def _gate(self, i, on, high, low, wait):
        """On after 0.3 s above the threshold, off after a second clearly below it: the light must not hesitate."""
        self.c[i] = self.c[i] + 1 if (self.p[i] < low if on else self.p[i] > high) else 0
        # flashed for six seconds without the drop seeming really close: stop for a moment, but
        if i == 0:
            # back at once as soon as it does sound like it (in a DJ set a break sometimes lasts a minute)
            self.shut += 1
            if on and self.held > 60 and self.p[0] < AGAIN:
                self.spent, self.held, self.shut = True, 0, 0
            elif self.spent and (self.p[0] < low or self.shut > 20 and self.p[0] > AGAIN):
                self.spent, self.held = False, 0
            if self.spent or not self.real:
                self.c[i] = 0
                return False
        if self.c[i] < (wait + (4 if i == 0 else 0) if on else 3):
            return on
        self.c[i] = 0
        return not on

    def omen(self):
        """What could be expected over the past 2.5 s: (drop within 1, 4, 8, 16 s, flashing, run-up) and how hard it
        seems now."""
        if not self.past:
            return np.full(7, 0.1)
        q = np.array(self.past)
        return np.r_[q[:, 1:7].max(0), q[-1, 0]]
