"""On which beat does the next big moment come? The network (see ahead.py) says roughly when, this layer says exactly
when. Big moments do not fall just anywhere: they come 8, 16 or 32 beats after an earlier one, on a round place in
the count, or as long after a piece as they came the previous time it sounded like that. Every beat of the next half
minute gets a chance from those clues together. The weights (coming.npz) were learned from songs, and hold no music.
"""
import os

import numpy as np

STEP, FPS = 5, 50  # one row per tenth of a second
AHEAD = 300  # rows: half a minute
LONGEST = 6400  # rows of memory
BACK, SOFT = 4.0, 0.17  # a moment: the six seconds after it are this much fuller than the four before it
APART, KNOWN = 70, 30  # rows between two moments, and how long to wait before one is certain
NEAR, FAR = 16, 32  # half seconds to compare: does it sound like then?
ROUND = (4, 8, 16, 32, 64)
_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "coming.npz")
GRID = np.load(_f)["grid"].astype(np.float32) if os.path.exists(_f) else None


def places(b):
    """How round is this number of beats? Per beat: a multiple of 4, 8, 16, 32, 64, and right beside one."""
    b = np.round(b).astype(int)
    return np.stack([b % q == 0 for q in ROUND] + [np.isin(b % 16, (1, 15)), np.isin(b % 8, (1, 7))], -1)


class Coming:
    COUNT = 4 * 7 + 6  # clues per beat

    def __init__(self):
        self.reset()

    def reset(self):
        self.raw = np.zeros((LONGEST + 320, 21), np.float32)
        self.own = np.zeros((LONGEST + 320, 21), np.float32)  # the same, so that two moments can be compared
        self.force = np.zeros((LONGEST + 320, 4), np.float32)  # loudness, bass, hits, and the strongest hit
        self.n = 0
        self.scale = np.full(9, -99.0)
        self.top = np.full(3, 1e-3)
        self.far = []  # per half second: the distance of that moment to everything before it
        self.up, self.down = [], []  # when it opened up and when it fell away: (row, how much)

    def add(self, F):
        """`F`: the last half second of features."""
        if self.n + 5 > len(self.raw):  # a DJ set: forget the oldest
            k = 320
            for a in (self.raw, self.own, self.force):
                a[:-k] = a[k:].copy()
            self.n -= k
            self.far = [d[k:] for d in self.far]
            self.up, self.down = ([(t - k, h) for t, h in q if t >= k] for q in (self.up, self.down))
        G, n = F[:25].reshape(5, STEP, 21), self.n
        r = self.raw[n:n + 5]
        r[:, :5], r[:, 5:9], r[:, 9:] = G[:, :, :5].mean(1), G[:, :, 5:9].max(1), G[:, :, 9:].mean(1)
        low = np.maximum(G[:, :, 1], G[:, :, 2]).mean(1)
        hits = np.minimum(G[:, :, 5:9], 2)
        self.force[n:n + 5] = np.stack([r[:, 0], low, hits.sum(2).mean(1),
                (G[:, :, 5] + G[:, :, 6] + 0.5 * G[:, :, 7]).max(1)], 1)
        self.n = n = n + 5
        self._compare(n)
        self._moments(n)

    def _compare(self, n):
        """Keeps the distance between now and every earlier moment. Loudness counts in steps of a factor two, so the
        earlier rows can stay as they are until the song gets clearly louder."""
        top = np.round(np.log2(np.maximum(self.raw[max(0, n - 600):n, :9].max(0), 0.02) * 0.8))
        new = slice(n - 5, n)
        if (top > self.scale).any():
            self.scale = np.maximum(top, self.scale)
            new = slice(0, n)
        r, o = self.raw[new], self.own[new]
        o[:, :9] = 0.5 * np.log(r[:, :9] / 2.0 ** self.scale + 0.05)
        o[:, 9:] = 0.7 * r[:, 9:] / (np.linalg.norm(r[:, 9:], axis=1, keepdims=True) + 1e-6)
        ends = range(n, max(0, n - 5 * FAR), -5)[::-1] if new.start == 0 else (n,)
        dist = [((self.own[:e] - self.own[e - 1]) ** 2).sum(1) for e in ends]
        self.far = (dist if new.start == 0 else self.far + dist)[-FAR:]

    def echo(self, count, most):
        """Where did the last `count` half seconds sound like this before? [(how much alike, how long ago in rows)]"""
        n = self.n
        m = n - 5 * count - 10  # an earlier time ends at least a second before this piece began
        if len(self.far) < count or m < 40:
            return []
        E = np.zeros(m, np.float32)
        for i in range(count):  # i half seconds back, on both sides
            d = self.far[-1 - i]
            E += d[5 * (count - 1 - i):][:m]
        E /= count
        usual, out = float(np.median(E)), []
        for _ in range(most):
            k = int(E.argmin())
            e = float(E[k])
            if not e < 0.75 * usual:
                break
            out.append((float(np.exp(-e / (0.18 * usual + 1e-6))), n - 1 - (k + 5 * (count - 1))))
            E[max(0, k - 15):k + 16] = np.inf
        return out

    def _moments(self, n):
        """Where did it open up, and where did it fall away? Known about three seconds after it happened."""
        if n < 80:
            return
        a = max(0, n - 200)
        S = self.force[a:n].astype(float)
        self.top = np.maximum(self.top * 0.9998, [np.convolve(S[-w:, i], np.ones(w) / w, "valid")[-1] if len(S) >= w
                else 0.0 for i, w in enumerate((10, 10, 15))])
        e = np.minimum(S[:, :3] / self.top, 1.1) @ (0.5, 0.3, 0.2)
        c = np.r_[0.0, np.cumsum(e)]
        t = np.arange(max(0, len(e) - 110), len(e) - KNOWN + 1)
        t = t[(t + a >= 40) & (t >= 20)]
        if not len(t):
            return
        b, f = np.minimum(t + 60, len(e)), np.maximum(t - 40, 0)
        J = (c[b] - c[t]) / (b - t) - (c[t] - c[f]) / (t - f)
        for z, known in ((1, self.up), (-1, self.down)):
            k = int((z * J).argmax())
            h, i = z * float(J[k]), int(t[k])
            if h < SOFT or k == len(t) - 1:  # nothing, or it is still growing
                continue
            i = self._exact(S, i, z)
            if known and i + a - known[-1][0] < APART:
                if h >= known[-1][1] - 0.01 and i + a >= known[-1][0] - APART:
                    known[-1] = (i + a, h)  # the same moment, seen better
            else:
                known.append((i + a, h))

    def now(self):
        """How full it sounds over the last two seconds, against the fullest so far."""
        if not self.n:
            return 0.0
        return float(np.minimum(self.force[max(0, self.n - 20):self.n, :3].mean(0) / self.top, 1.1) @ (0.5, 0.3, 0.2))

    def _exact(self, S, i, z):
        """From which row on does it stay full (or empty)? For a moment that opens up: the hit itself."""
        q = S[:, 0] / self.top[0] + 0.7 * S[:, 1]
        c = np.r_[0.0, np.cumsum(q)]
        w = np.arange(max(10, i - 30), min(len(S) - 10, i + 31))
        if len(w) < 2:
            return i
        b = np.minimum(w + 20, len(S))
        i = int(w[int((z * ((c[b] - c[w]) / (b - w) - (c[w] - c[w - 10]) / 10)).argmax())])
        if z > 0:
            near = np.arange(max(0, i - 2), min(len(S), i + 3))
            i = int(near[int(S[near, 3].argmax())])
        return i

    def clues(self, since, beat, count):
        """`since`: seconds since the last beat, `beat`: seconds per beat, `count`: the number of that beat in the
        song. Gives (in how many seconds each beat of the next half minute falls, the clues per beat)."""
        k = np.arange(int(np.ceil((since + 0.3) / beat)), int(np.ceil((since + 0.3) / beat)) + int(30 / beat))
        c, now = k * beat - since, self.n / 10
        f = np.zeros((len(c), self.COUNT), np.float32)
        up, down = [t / 10 - now for t, _ in self.up[-3:]], [t / 10 - now for t, _ in self.down[-1:]]
        for i, t in enumerate(up[::-1][:2] + [None] * (2 - min(2, len(up))) + (down or [None])):
            if t is not None:
                f[:, 7 * i:7 * i + 7] = places((c - t) / beat)
        f[:, 21:28] = places(count + k)
        if len(up) > 1:  # as long after the last one as that one came after the one before
            f[:, 28] = np.abs(c - (2 * up[-1] - up[-2])) < 0.55 * beat
        if len(up) > 2:
            f[:, 29] = np.abs(c - (up[-1] + up[-2] - up[-3])) < 0.55 * beat
        for j, (size, most) in enumerate(((NEAR, 4), (FAR, 3))):
            for like, ago in self.echo(size, most) if self.up else ():
                nxt = [t + ago - self.n for t, _ in self.up if t + ago > self.n]
                if nxt:
                    q = np.abs(c - nxt[0] / 10) / beat
                    f[:, 30 + 2 * j] = np.maximum(f[:, 30 + 2 * j], like * (q < 0.6))
                    f[:, 31 + 2 * j] = np.maximum(f[:, 31 + 2 * j], like * (q < 2.5))
        return c, f

    def odds(self, p, since, beat, count):
        """The chance per tenth of a second, half a minute ahead. `p`: what the network says per two seconds, and
        last the chance that nothing comes."""
        out, mid = np.zeros(AHEAD), 2 * np.arange(len(p) - 1) + 1.0
        if GRID is None or not 0.25 < beat < 1.1:
            return np.interp(np.arange(AHEAD) / 10, mid, p[:-1]) / 20
        c, f = self.clues(since, beat, count)
        z = f @ GRID[:-1] + GRID[-1] * np.log(np.interp(c, mid, p[:-1]) + 1e-4)
        z = np.exp(z - z.max())
        i = np.round(10 * c).astype(int)
        ok = (i >= 0) & (i < AHEAD)
        np.add.at(out, i[ok], (z / z.sum() * (1 - p[-1]))[ok])
        return out
