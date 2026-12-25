"""Rolls, fills and quick stabs: finds every hit in the music and weighs whether the lights should follow it one by
one.

This layer sits on top of the rest of the show. A steady hi-hat is expected and stays with the normal groove; a roll
in a build-up or a sudden fill is followed hit by hit."""
import numpy as np

from maths import clamp, percentile

FPS, MIN_GAP = 50, 0.075                 # closer together than 75 ms can't be seen on the lamps


def strength(F, top):
    """How hard something strikes, per frame. A snare, stab or clap hits mids and highs together, a kick roll the
    lows."""
    k, l, m, h = np.minimum(np.asarray(F)[:, 5:9] / top, 1.2).T
    return np.max([(m + h) / 2, (k + l) / 2, 0.75 * m, 0.7 * k, 0.45 * h], axis=0)


def peaks(s):
    """Frames where a hit starts: a clear bump that rises above what lies between the hits."""
    out, low, n = [], 1.0, len(s)
    for i in range(1, n - 1):
        low = min(low, s[i - 1])
        if s[i] > 0.3 and s[i] >= s[i - 1] and s[i] > s[i + 1] and s[i] - low > 0.18:
            if out and (i - out[-1]) / FPS < MIN_GAP:
                if s[i] > 1.3 * s[out[-1]]:
                    out[-1] = i
                continue
            out.append(i)
            low = s[i]
    return np.array(out, int)


def expected(s, i, bar):
    """What the previous eight bars had at this place. None when there is too little to go by."""
    v = w = 0.0
    for k in range(1, 9):
        c = int(round(i - k * bar))
        if c < 2:
            break
        v += 0.78 ** k * s[max(0, c - 2):c + 3].max()
        w += 0.78 ** k
    return v / w if w > 0.7 else None


def weight(s, i, bar, context):
    """0..1: how much this hit deserves its own flash. `context`: 1 = right before a drop, 0 = in the middle of a
    groove."""
    e = expected(s, i, bar)
    new = 0.0 if e is None else clamp((s[i] - 0.85 * e) / 0.45, 0, 1)
    around = s[max(0, i - int(bar / 4)):i + 1]
    clear = clamp((s[i] - np.median(around)) / 0.5, 0, 1)      # does it stand out from what lies between?
    return float(min(1.0, s[i] / 0.8)) * max(0.75 * new + 0.25 * new * clear, context * clear)


def rolls(F, per, builds, drops):
    """All hits worth following in a known song: (time, weight, seconds to the next hit in the run, run number)."""
    F = np.asarray(F, np.float32)
    top = percentile(F[::3, 5:9], 97, axis=0) + 0.05
    s, bar = strength(F, top), 4 * per * FPS
    ix = peaks(s)
    if len(ix) < 4:
        return []
    t = ix / FPS
    ctx = np.zeros(len(ix))
    for a, b in builds:
        m = (t >= a) & (t < b)
        ctx[m] = 0.35 + 0.65 * np.clip(1 - (b - t[m]) / (12 * per), 0, 1)
    for d in drops:                      # the last bars before a drop count, also when no build was recognised there
        m = (t < d) & (t > d - 4 * per)
        ctx[m] = np.maximum(ctx[m], 0.8)
    w = np.array([weight(s, i, bar, c) for i, c in zip(ix, ctx)])
    # hits that belong together form a run; the whole run is followed or left alone
    cut = np.flatnonzero(np.diff(t) > 1.3 * per) + 1
    out, busy, run = [], [], 0
    for q in np.split(np.arange(len(ix)), cut):
        # inside a long run only the stretch that is worth it
        v = np.convolve(np.r_[w[q[:1]], w[q], w[q[-1:]]], np.ones(3) / 3, "valid") if len(q) > 2 else w[q]
        on = v > np.where(ctx[q] > 0, 0.3, 0.5)
        edge = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        for a, b in zip(edge[::2], edge[1::2]):
            r = q[a:b]
            r = r[(w[r] > 0.18) | (ctx[r] > 0) & (s[ix[r]] > 0.4)]
            if len(r) < 3:
                continue
            fast = np.median(np.diff(t[r])) < 0.8 * per
            calm = ctx[r].mean() == 0
            used = (sum(min(y, t[r[0]]) - max(x, t[r[0]] - 64 * per) for x, y in busy if y > t[r[0]] - 64 * per) / (64
                    * per))
            if calm and (not fast or w[r].mean() < 0.42 + 1.5 * used):   # a groove full of fills is no longer special
                continue
            run += 1
            if calm:
                busy.append((t[r[0]], t[r[-1]]))
            for j, k in enumerate(r):
                out.append((float(t[k]), float(max(w[k], 0.35)),
                        float(t[r[j + 1]] - t[k]) if j + 1 < len(r) else 0.0, run))
    return out


class Ear:
    """The same for a song we only hear: decides while it plays, and predicts the next hit of a steady roll."""

    def __init__(self):
        self.hits = []
        self.follow = False
        self.run = 0
        self.used = 0.0
        self.n = 0
        self.top = None

    def frame(self, F, t, period, context):
        """Call for every new frame; the last row of F is time t. A hit is known two frames after it struck."""
        if len(F) < 4 * FPS:
            return
        self.n += 1
        if self.n % 25 == 0 or self.top is None:
            self.top = percentile(F[-20 * FPS::3, 5:9], 97, axis=0) + 0.05
        near = strength(F[-14:], self.top)
        i = len(near) - 2
        if not (near[i] > 0.3 and near[i] >= near[i - 1] and near[i] > near[i + 1]
                and near[i] - near[i - 6:i].min() > 0.18):
            if self.follow and self.hits and t - self.hits[-1][0] > 1.3 * period / FPS:
                self.follow = False
            return
        at = t - 1 / FPS
        if self.hits and at - self.hits[-1][0] < MIN_GAP:
            return
        s = strength(F[-int(33 * period) - 8:], self.top)
        w = weight(s, len(s) - 2, 4 * period, context)
        self.hits = self.hits[-15:] + [(at, w)]
        last = [q for q in self.hits[-4:] if at - q[0] < 3 * period / FPS]
        gaps = np.diff([q[0] for q in last])
        mean = np.mean([q[1] for q in last[-3:]])
        self.used *= 0.985
        ok = len(last) >= 3 and gaps[-1] < 1.3 * period / FPS and mean > (0.3 if context > 0 else 0.5 + self.used)
        if ok and context == 0 and np.median(gaps) > 0.8 * period / FPS:
            ok = False
        if ok and not self.follow:
            self.run += 1
        self.follow = bool(ok or self.follow and mean > 0.2)
        if self.follow and context == 0:
            self.used = min(0.4, self.used + 0.02)

    def at(self, t):
        """(name, age, weight, time to next, run) of the hit that counts now, or None when the lights should do their
        own thing."""
        if not self.follow or not self.hits:
            return None
        h, w = self.hits[-1]
        g = np.diff([q[0] for q in self.hits[-4:]])
        gap = float(g[-1]) if len(g) else 0.3
        if len(g) >= 2 and np.ptp(g[-2:]) < 0.25 * gap and t - h > 0.92 * gap and t - h < 1.6 * gap:
            h += gap            # a steady roll: the next hit is already there before we could have heard it
        return (round(h / MIN_GAP), t - h, max(w, 0.35), gap, self.run) if t >= h else None
