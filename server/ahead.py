"""Looks up to thirty seconds ahead: where is this song going?

brain.py hears what is just around the corner. This layer remembers the whole song so far. If it sounds like before,
what followed then usually follows again; and even without repetition, the length of earlier parts and what slowly
rises or falls say a lot about what is coming. Twice a second a small neural network estimates how hard and how
powerful the music will be in 2 to 30 seconds, and whether a drop, a climax or a break is coming. It is an
expectation, not a certainty: the further away, the more cautiously the light reacts to it."""
import os

import numpy as np

import coming
import turns
import vibe
from maths import clamp, percentile

FPS, ROW = 50, 25  # one row per half second
AT = (2, 4, 8, 16, 24, 30)  # this many seconds ahead
SOON = (8, 16, 30)
OUT = ([f"hard{h}" for h in AT] + [f"force{h}" for h in AT]
        + [f"{k}{h}" for k in ("drop", "rise", "fall") for h in SOON])
WEIGH = {4: 0.2, 8: 0.3, 16: 0.3, 30: 0.2}  # how much each distance weighs in what the light already shows
LONGEST = 1200  # at most ten minutes of memory
_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ahead.npz")
NET = {k: v.astype(np.float32) for k, v in np.load(_f).items()} if os.path.exists(_f) else None
_c = os.path.join(os.path.dirname(os.path.abspath(__file__)), "coming.npz")
COMING = {k: v.astype(np.float32) for k, v in np.load(_c).items()} if os.path.exists(_c) else None
SPAN = 2  # the expected course comes in pieces of this many seconds
# show a moment from this chance, remove it again below this one, and how much the earlier belief counts
SHOW_IT, DROP_IT, HOLD = 0.4, 0.08, 0.5
PIECES = 15  # thirty seconds in total
# rows of a tenth of a second: a moment counts as expected in this window, and is pinned down with this one
WIDE, SHARP = np.ones(31), np.hanning(11)[1:-1]


def course(F, force, n, wall=None):
    """How powerful each moment sounds compared to the rest of the song, 0..1 per 0.1 s: volume and pounding
    together. `wall`: a wall of sound (see vibe.py) counts as much as pounding, per half second over the last two."""
    vol = np.convolve(F[:, 0], np.ones(2 * FPS) / (2 * FPS), "same")[::5][:n]
    vol = np.minimum(vol / (percentile(vol, 96) + 1e-6), 1.1)
    f = np.asarray(force, float)[:len(vol)]
    if len(f) == len(vol):
        f = np.minimum(f / (percentile(f, 96) + 0.05), 1)
        if wall is not None and len(wall):
            f = np.maximum(f, np.interp(np.arange(len(f)) / 10, np.arange(len(wall)) / 2 - 0.5, wall))
        vol = 0.55 * vol + 0.45 * f
    e = np.clip(vol, 0, 1)
    return np.convolve(e, np.ones(15) / 15, "same")


def power(e):
    """Where does each moment sit between the quietest and the loudest of this song? 0..1; if everything is equally
    loud, it stays around 0.7."""
    lo, hi = percentile(e, [8, 90])
    trust = min(1.0, max(0.0, (hi - lo - 0.05) / 0.2))
    return 0.7 * (1 - trust) + trust * np.clip((e - lo) / max(hi - lo, 0.05), 0, 1)


def lean(change):
    """-1..1: will it go up or down in the next half minute? `change`: seconds ahead -> expected change of the power.
    """
    return clamp(1.4 * sum(w * change(h) for h, w in WEIGH.items()), -1, 1)


def think(net, x):
    """Runs a small network; gives the answer of each of the nets separately."""
    h = np.clip((x - net["m"]) / net["s"], -4, 4)
    for i in (1, 2):
        h = np.einsum("...i,...ij->...j", h, net[f"w{i}"]) + net[f"b{i}"]
        h = np.maximum(h, 0.1 * h)
    return np.einsum("ni,nij->nj", h, net["w3"]) + net["b3"]


class Ahead:
    def __init__(self):
        self.reset()

    def reset(self, beat=0):
        """`beat`: the number of the beat on which the new song starts."""
        # how full it sounds and how good the build-up is, over the last two seconds
        self.feel, self.tail = vibe.Feel(), np.zeros((0, 21), np.float32)
        # 9 bands, how hard according to the rule, and according to the brain
        self.H = np.zeros((LONGEST + 64, 11), np.float32)
        self.C = np.zeros((LONGEST + 65, 11), np.float32)
        self.n = 0
        self.top = np.full(9, 0.001)
        self.parts = []
        self.hard = False
        self.since = 0
        self.out = None
        self.old = 0
        # the loudest so far over two seconds, the expected course, and how full it sounds now
        self.loud, self.line, self.full = 1e-3, None, 0.0
        self.turns, self.S = turns.Turns(), None
        # the chance per tenth of a second that something big happens, half a minute ahead
        self.grid, self.odds = coming.Coming(), np.zeros(coming.AHEAD)
        # when the next big moment is expected (in half seconds since the start), and how sure
        self.goal, self.sure = None, 0.0
        self.first = beat

    def add(self, rows, raw, hard):
        """`rows`: the last half second of features."""
        if self.n >= LONGEST + 64:  # a DJ set: forget the oldest
            self.H[:LONGEST] = self.H[64:].copy()
            self.n = LONGEST
            self.turns.forget(64)
            self.C[1:self.n + 1] = np.cumsum(self.H[:self.n], 0)
        v = np.concatenate([rows[:, :5].mean(0), np.minimum(rows[:, 5:9], 3).mean(0)])
        self.top = np.maximum(self.top * 0.9995, np.maximum(v, self.top + 0.25 * np.maximum(v - self.top, 0)))
        self.H[self.n] = np.r_[v, raw, hard]
        self.C[self.n + 1] = self.C[self.n] + self.H[self.n]
        self.n += 1
        self.old += 1
        if self.n >= 4:
            self.loud = max(self.loud, float(self.C[self.n, 0] - self.C[self.n - 4, 0]) / 4)
        on = 0.5 * (raw + hard) >= 0.5
        self.turns.add(self.C, self.n, self.loud)
        self.since += 1
        if on != self.hard and self.since >= (6 if on else 4):  # a part lasts at least two to three seconds
            self.parts = self.parts[-7:] + [self.since]
            self.hard, self.since = on, 0

    def mean(self, a, b):
        a, b = max(0, a), max(1, b)
        return (self.C[b] - self.C[a]) / max(1, b - a)

    def recall(self, q, Z, S):
        """Where did the past q rows sound like this before, and what followed then? Per horizon: how hard, how loud,
        and how much evidence."""
        n, m = self.n, len(AT)
        # an earlier time must be at least six seconds back
        e = n - 12 - q
        if e < 4:
            return np.concatenate([np.full(2 * m, 0.5), np.zeros(m), [1.0]])
        k = q // 4  # compare in four pieces: the order counts too
        B = (S[k:] - S[:-k]) / k
        d = sum(np.abs(B[q - (i + 1) * k:q - (i + 1) * k + e] - B[n - (i + 1) * k]).mean(1) for i in range(4)) / 4
        w = np.exp(-(d - d.min()) / 0.03) * np.exp(-d / 0.12)
        hard = self.H[:n, 9:11].mean(1)
        o = np.zeros((m, 3))
        for i, h in enumerate(AT):
            v = w[:max(0, n - q - 2 * h)]  # what followed then must already have been heard
            a = q + 2 * h
            s = float(v.sum())
            o[i] = (float(v @ hard[a:a + len(v)]) + 0.005) / (s + 0.01), (float(v @ Z[a:a + len(v), 0]) + 0.005) / (s
                    + 0.01), min(s,
                    3.0)
        return np.concatenate([o[:, 0], o[:, 1], np.log1p(o[:, 2]), [d.min()]])

    def look(self, per, seen, say):
        """All features of this moment. `per`: frames per beat, `seen`: features from brain.py, `say`: drive, club
        and how energetic it sounds."""
        n = self.n
        t = self.top[:9]
        now = self.mean(n - 16, n)
        x = [np.log(now[:9] / t + 0.03)]
        for q in (4, 32, 64, 128, n):  # 2, 16, 32, 64 s and everything, compared to the last 8 s
            m = self.mean(n - q, n)
            x.append(np.r_[np.log((m[:9] + 0.03 * t) / (now[:9] + 0.03 * t)), m[9:11]])
        for q in (16, 32, 60):  # what is slowly rising or falling?
            a, b, c = self.mean(n - q, n - 2 * q // 3), self.mean(n - 2 * q // 3, n - q // 3), self.mean(n - q // 3,
                    n)
            x.append(
                    np.r_[(c - a)[[0, 1, 3, 4, 7, 8]] / t[[0, 1, 3, 4, 7, 8]],
                    np.minimum(b - a, c - b)[[0, 4, 7]] / t[[0, 4, 7]]])
        beat = 2 * per / FPS
        p = [q / beat for q in self.parts[-4:]]
        p = [0.0] * (4 - len(p)) + p
        s = self.since / beat
        x.append(
                np.r_[np.log1p(p), np.log1p(s), self.hard, min(len(self.parts), 8) / 4, np.log1p(self.old),
                s / (p[-2] + 8) if p[-2] else 0.0,
                       [f(2 * np.pi * s / k) for k in (16, 32, 64) for f in (np.sin, np.cos)]])
        Z = self.H[:n, :9] / self.top
        S = np.concatenate([np.zeros((1, 9), np.float32), np.cumsum(Z, 0)])
        x += [self.recall(16, Z, S), self.recall(32, Z, S), seen, say]
        return np.concatenate(x).astype(np.float32)

    def past(self):
        """For the course: how loud and hard the past minute was, and what followed the times it sounded like this
        before. Everything is measured against the loudest so far, because we do not know what is still coming."""
        n, m = self.n, 2 * SPAN
        V, W = self.C[:n + 1, 0] / self.loud, self.C[:n + 1, 9:11].mean(1)
        b = np.maximum(n - m * np.arange(32), 0)
        a = np.maximum(b - m, 0)
        w, ok = np.maximum(b - a, 1), b > 0
        o = [np.where(ok, (V[b] - V[a]) / w, -0.3), np.where(ok, (W[b] - W[a]) / w, -0.3)]
        Z = np.log(self.H[:n, :9] / self.top + 0.05)
        S = self.S = np.concatenate([np.zeros((1, 9), np.float32), np.cumsum(Z, 0)])
        for q in (16, 32, 64):
            # what followed must have been heard for at least four seconds
            e = n - 8 - q
            if e < 4:
                o.append(np.r_[np.full(2 * PIECES, -0.3), 0.0])
                continue
            k = q // 4
            B = (S[k:] - S[:-k]) / k
            d = sum(np.abs(B[q - (i + 1) * k:q - (i + 1) * k + e] - B[n - (i + 1) * k]).mean(1) for i in range(4)) / 4
            like, at = np.exp(-(d - d.min()) / 0.04), q + np.arange(e)
            v = np.zeros((2, PIECES))
            for h in range(PIECES):
                c = max(0, min(e, n - q - m * (h + 1) + 1))
                x, g = at[:c] + m * h, like[:c]
                t = float(g.sum()) + 0.02
                v[0, h] = (float(g @ (V[x + m] - V[x])) / m + 0.015) / t
                v[1, h] = (float(g @ (W[x + m] - W[x])) / m + 0.012) / t
            o.append(np.r_[v[0], v[1], np.exp(-d.min() / 0.2)])
        return np.concatenate(o).astype(np.float32)

    def step(self, rows, per, seen, say, raw, hard, beat=(0.0, 0)):
        """`beat`: how many frames ago the last beat was, and its number."""
        self.add(rows, raw, hard)
        self.grid.add(rows)
        self.tail = np.concatenate([self.tail, rows])[-vibe.SPAN:]
        self.feel.step(self.tail, per)
        if NET is None or self.n < 12:
            return None
        x = self.look(per, seen, say)
        y = think(NET, x)
        if COMING is not None:
            since, count = beat[0] / max(per, 1), beat[1] - self.first
            place = [f(2 * np.pi * (since + count) / k) for k in (4, 8, 16, 32) for f in (np.sin, np.cos)]
            z = np.concatenate([x, self.past()])  # this also fills S, which the turns need
            z = think(COMING, np.concatenate([z, self.turns.feats(self.S, per / FPS), rows.mean(0),
                    rows[:, 5:9].max(0), [self.feel.good, self.feel.wall[-1]], place])).astype(float)
            self.aim(z, beat[0] / FPS, per / FPS, count)
        self.out = dict(zip(OUT, (1 / (1 + np.exp(-np.clip(y, -30, 30)))).mean(0).astype(float)))
        return self.out

    def aim(self, z, since, per, count):
        """When does the next big moment (the chorus, the drop) come? The net gives a chance per two seconds, and
        coming.py finds the beat it falls on. Those chances shift along with time and are adjusted with every new
        estimate. Once a moment is fixed, it just counts down; it only moves if another beat is clearly more likely,
        and disappears when its chance is really gone. On 206 songs the net did not know, 56 of 100 moments that were
        announced here really came within 3 s of the time given, and 41 within one second."""
        p = z[:, :PIECES + 1]
        p = np.exp(p - p.max(1, keepdims=True))
        p = (p / p.sum(1, keepdims=True)).mean(0)
        self.odds = (HOLD * np.append(self.odds[coming.STEP:], np.zeros(coming.STEP))
                + (1 - HOLD) * self.grid.odds(p, since, per, count))
        self.full = self.grid.now()
        self.line = self.full + z[:, -PIECES:].mean(0)
        near, sharp = np.convolve(self.odds, WIDE, "same"), np.convolve(self.odds, SHARP, "same")
        k = int(sharp.argmax())
        if self.goal is not None:
            left = 5 * (self.goal - self.old)
            i = int(np.clip(round(left), 0, len(near) - 1))
            self.sure = float(near[i])
            if left <= 0 or self.sure < DROP_IT and left > 15:
                self.goal = None
                return
            a, b = max(0, i - 40), i + 41
            k = a + int(sharp[a:b].argmax())
            if sharp[k] > 1.15 * sharp[max(0, i - 2):i + 3].max():
                self.goal = self.old + k / 5
        elif near[k] > SHOW_IT and k > 10:
            self.goal, self.sure = self.old + k / 5, float(near[k])

    def left(self):
        """(in how many seconds the next big moment is expected, how sure 0..1), or None."""
        return ((self.goal - self.old) / 2, self.sure) if self.goal is not None else None

    def sketch(self):
        """What to expect in the next 30 s, for the playback bar: per two seconds how loud it gets (100 = the loudest
        so far) and how far off that usually is, and in how many seconds the drop comes. On 206 listened songs the
        net did not know, the direction was right for 9 out of 10 clear turns; beyond ten seconds the height itself
        quickly becomes uncertain, and the bar shows that too."""
        if not self.out or self.line is None:
            return None
        pc = lambda v, top: int(round(100 * min(top, max(0.0, float(v)))))
        soon = self.left()
        return dict(level=[pc(v, 1.3) for v in self.line], doubt=[pc(1.4 * v, 1.0) for v in COMING["doubt"]],
                drop=round(soon[0], 1) if soon else None, sure=round(self.sure, 2))

    def lean(self):
        """A guess automatically counts less: the less sure the net, the closer the expected change is to zero."""
        return lean(lambda h: 2 * self.out[f"force{h}"] - 1) if self.out else 0.0

    def power(self):
        """The same as power() above, by ear. If the net still expects something much more powerful, then what plays
        now is not full out yet, even if it is the loudest so far."""
        n = self.n
        if n < 12:
            return 0.6
        H = self.H[:n]
        f = H[:, 9:11].mean(1)
        m = min(n, len(self.feel.wall))
        f[n - m:] = np.maximum(f[n - m:], self.feel.wall[len(self.feel.wall) - m:])
        e = 0.55 * np.minimum(H[:, 0] / self.top[0], 1.1) + 0.45 * f
        now = float(e[-3:].mean())
        lo, hi = percentile(e, [8, 90])
        if self.out:
            to = [2 * self.out[f"force{h}"] - 1 for h in (8, 16, 24, 30)]
            hi, lo = max(hi, now + max(to)), min(lo, now + 0.6 * min(to))
        trust = min(1.0, max(0.0, (hi - lo - 0.05) / 0.2)) * min(1.0, n / 40)
        return 0.7 * (1 - trust) + trust * min(1.0, max(0.0, (now - lo) / max(hi - lo, 0.05)))

    def omen(self):
        """0..1: how close a drop seems, from as far as half a minute away. None while too little has been heard."""
        o = self.out
        return float(0.35 * o["drop30"] + 0.35 * o["drop16"] + 0.3 * o["drop8"]) if o else None
