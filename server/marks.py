"""What makes this song different? Finds the moments that stand out, and says for each one how special it is.

The other layers know what every song has: a beat, a break, a drop. This one looks for what this song does and others do
not, or not like this: a sudden hole in the bass, a drum fill, a beat that falls back to half speed, a part that sounds
like nothing else in the song. Two questions decide how special a moment is, together a chance of 0..1:

- how strong is it compared to the same thing in hundreds of other songs?
- how rare is it within this song? What comes back every eight bars is simply the groove; what happens once is an event.

A song that plays for the first time gets the same by ear. There the layer also learns the habits of the song: a fill at
the end of every sixteenth beat is expected there the next time."""
from dataclasses import dataclass

import numpy as np

from features import FPS, smooth
from maths import clamp

KINDS = ("entry", "gap", "fill", "solo", "riser", "switch", "twist")
# how strong each kind usually is and how often it comes per minute, on 622 songs of all genres: the 20, 50, 80 and 95
# percent points
USUAL = dict(entry=((0.19, 0.23, 0.31, 0.41), (0.23, 0.57, 1.14, 1.75)),
        gap=((0.35, 0.43, 0.58, 0.72), (0.0, 0.63, 1.44, 2.81)),
        fill=((0.42, 0.53, 0.67, 0.91), (0.77, 1.66, 2.71, 3.86)),
        solo=((0.21, 0.33, 0.73, 1.0), (0.5, 1.04, 1.79, 3.05)),
        riser=((0.25, 0.52, 0.72, 0.81), (0.0, 0.64, 0.98, 1.28)),
        switch=((0.56, 0.68, 0.99, 1.0), (0.0, 0.61, 1.26, 2.25)),
        twist=((0.21, 0.33, 0.54, 0.79), (0.0, 0.0, 0.25, 0.43)))
SAY = dict(entry="big entries", gap="sudden gaps", fill="drum fills", solo="bare voice or melody",
        riser="strong build-ups",
        switch="rhythm switches",
        twist="a part unlike the rest")
RANK = (0.2, 0.5, 0.8, 0.95)


@dataclass
class Mark:
    t: float  # when it starts (s)
    kind: str
    size: float  # how strong, 0..1
    dur: float = 0.0  # how long it lasts (s)
    odds: float = 0.5  # how special it is, 0..1


def mean(x, a, b):
    """Mean of x between a and b steps, for a running sum x."""
    n = len(x) - 1
    a, b = np.clip(a, 0, n), np.clip(b, 0, n)
    return (x[b] - x[a]) / np.maximum(b - a, 1)


def strong(F):
    """How full every moment sounds compared to the fullest of the song, per 0.1 s: volume, bass and hits together."""
    F = np.asarray(F, np.float32)
    out = 0
    for x, w, k in ((F[:, 0], 0.5, 50), (np.maximum(F[:, 1], F[:, 2]), 0.3, 50),
            (np.minimum(F[:, 5:9], 2).sum(1), 0.2, 75)):
        c, i = np.r_[0.0, np.cumsum(x, dtype=float)], np.arange(0, len(x), 5)
        y = mean(c, i - k // 2, i + (k + 1) // 2)
        out = out + w * y / (np.percentile(y, 95) + 1e-6)
    return np.clip(out, 0, 1.15)


def entries(F, e, least=0.17):
    """Where the music suddenly gets fuller and stays that way: [(s, jump)]. Six seconds after against four before."""
    n, c = len(e), np.r_[0.0, np.cumsum(e)]
    t = np.arange(n)
    jump = mean(c, t, t + 60) - mean(c, t - 40, t)
    jump[:40], jump[max(0, n - 60):] = 0, 0
    q = np.asarray(F[:, 0], float) / (np.percentile(F[:, 0], 95) + 1e-6) + 0.7 * np.maximum(F[:, 1], F[:, 2])
    s, out = np.r_[0.0, np.cumsum(q)], []
    while n > 100 and jump.max() > least:
        i = int(jump.argmax())
        h = float(jump[i])
        jump[max(0, i - 70):i + 71] = 0
        w = np.arange(max(50, 5 * i - 150), min(len(F) - 101, 5 * i + 150))
        if len(w) < 2:
            continue
        # exactly where: from here on it stays full. A roll or a breath right before the hit is not the hit itself
        j = int(w[int(np.argmax((s[w + 100] - s[w]) / 100 - (s[w] - s[w - 50]) / 50))])
        j = max(range(max(1, j - 8), min(len(F) - 1, j + 9)), key=lambda r: F[r, 5] + F[r, 6] + 0.5 * F[r, 7])
        out.append((j / FPS, h))
    return sorted(out)


def gaps(F, per):
    """Short holes in full music, where bass and volume drop out together and come right back: [(s, depth, length)]."""
    k = 10
    v, b = (np.convolve(np.asarray(x, float), np.ones(k) / k, "same")[::5] for x in (F[:, 0],
            np.maximum(F[:, 1], F[:, 2])))
    x = 0.5 * v / (np.percentile(v, 90) + 1e-6) + 0.5 * b / (np.percentile(b, 90) + 1e-6)
    n, out, i = len(x), [], 60
    while i < n - 20:
        was = float(np.median(x[i - 60:i]))
        if was < 0.5 or x[i] > 0.5 * was:
            i += 1
            continue
        j = i
        while j < n and x[j] < 0.62 * was:
            j += 1
        long, after = (j - i) / 10 / per, float(x[j + 3:j + 23].mean()) if j + 10 < n else 0.0
        if 0.8 <= long <= 9 and after > 0.75 * was:
            deep = clamp(1 - float(x[i:j].mean()) / was, 0, 1)
            out.append((i / 10, deep * clamp(0.45 + 0.14 * long, 0, 1), (j - i) / 10))
            i = j + 20
        else:
            i = max(j, i + 1)
    return out


def switches(kicks, e, per, dur):
    """Where the kick suddenly hits at another speed, such as half time in the middle of a drop: [(s, how much)]."""
    k, out = np.asarray(kicks, float), []
    if len(k) < 40:
        return out
    w = 16 * per
    t = np.arange(w, dur - w, per)
    a, b = np.searchsorted(k, t) - np.searchsorted(k, t - w), np.searchsorted(k, t + w) - np.searchsorted(k, t)
    r = np.abs(np.log2((b + 1.0) / (a + 1.0)))
    level = lambda q: e[np.clip((q * 10).astype(int), 0, len(e) - 1)]
    c = np.r_[0.0, np.cumsum(e)]
    i = (t * 10).astype(int)
    loud = np.minimum(mean(c, i - int(10 * w), i), mean(c, i, i + int(10 * w)))
    ok = (r > 0.8) & (loud > 0.6) & (level(t) > 0.5)
    while ok.any():
        m = int(np.argmax(np.where(ok, r, 0)))
        out.append((float(t[m]), clamp(float(r[m]) / 1.6, 0, 1)))
        ok[max(0, m - 16):m + 17] = False
    return sorted(out)


def special(kind, size, times):
    """How special a moment is, 0..1. `size`: how strong; `times`: how often this kind comes in this song."""
    against = float(np.interp(size, (0.0, *USUAL[kind][0], 1.0), (0.0, *RANK, 1.0)))
    return clamp(0.15 + 0.85 * (0.55 * against + 0.45 / (1 + (max(times, 1) - 1) / 3)), 0, 1)


def song(F, a, builds, runs, parts, good, bare):
    """All moments of a known song that stand out, in order. `runs`: rolls (see hits.py), `parts`: the journey, `good`:
    how good each build-up is, `bare`: per 0.1 s how bare it is (see moments.py)."""
    per, dur, drops = 60 / a["bpm"], len(F) / FPS, np.asarray(a["drops"], float)
    e = strong(F)
    near = lambda t, d: bool(len(drops)) and float(np.abs(drops - t).min()) < d
    inside = lambda t: any(s - per <= t < d + per for s, d in builds)
    M = [Mark(t, "entry", h) for t, h in entries(F, e) if not near(t, 2.5)]
    M += [Mark(t, "gap", h, d) for t, h, d in gaps(F, per) if not inside(t)]
    fill = {}
    for t, w, _, run in runs:
        fill.setdefault(run, []).append((t, w))
    for q in fill.values():
        t, w = [x[0] for x in q], [x[1] for x in q]
        quick = len(q) > 4 and (t[-1] - t[0]) / (len(q) - 1) < 0.55 * per
        if quick and np.mean(w) > 0.5 and not inside(t[0]) and not near(t[-1], 2 * per):
            M.append(Mark(t[0], "fill", clamp((float(np.mean(w)) - 0.3) * (0.7 + 0.06 * len(q)), 0, 1), t[-1] - t[0]))
    on = np.flatnonzero(np.diff(np.r_[0, (np.asarray(bare) > 0.5).astype(int), 0]))
    for i, j in zip(on[::2], on[1::2]):
        if (j - i) / 10 > 2 * per and not inside(i / 10):
            M.append(Mark(i / 10, "solo", clamp((j - i) / 10 / per / 16, 0.2, 1), (j - i) / 10))
    M += [Mark(s, "riser", q, d - s) for (s, d), q in zip(builds, good) if near(d, 0.2)]
    M += [Mark(t, "switch", h) for t, h in switches(a["kicks"], e, per, dur) if not near(t, 4 * per)]
    alone = {}
    for p in parts:
        if p.kind not in ("build", "intro", "outro"):
            alone.setdefault(p.look, []).append(p)
    for q in alone.values():
        if len(q) == 1 and q[0].bars >= 8 and len(alone) > 1 and q[0].t0 > 8:
            M.append(Mark(q[0].t0, "twist", clamp(q[0].bars / 24, 0.2, 1) * clamp(0.4 + q[0].heat, 0, 1),
                    q[0].t1 - q[0].t0))
    for m in M:  # only what is about as strong makes a moment less rare: one huge fill among small ones is an event
        m.odds = special(m.kind, m.size, sum(q.kind == m.kind and q.size > 0.85 * m.size for q in M))
    return sorted(M, key=lambda m: m.t)


def weights(F, a, e=None):
    """How much of the full power of the song every drop really brings, 0..1. A drop where only the bass comes in while
    the rest stays small is no reason for the biggest show."""
    e = strong(F) if e is None else e
    if not a["drops"] or len(e) < 100:
        return []
    c, top = np.r_[0.0, np.cumsum(e)], float(np.percentile(e, 92)) + 1e-6
    per = 60 / a["bpm"]
    after = [float(mean(c, int(10 * d) + 3, int(10 * (d + 16 * per)))) / top for d in a["drops"]]
    was = [float(mean(c, int(10 * (d - 12 * per)), int(10 * d))) / top for d in a["drops"]]
    level, low = (_around(F[:, k], a["drops"], per) for k in (0, 1))
    out = []
    for x, y, (now, old), (deep, thin) in zip(after, was, level, low):
        # a big drop comes close to the fullest this song ever gets. One that stays well below is only the beat again,
        # however much bass comes back with it
        full = clamp((now - 0.7) / 0.18, 0, 1)
        # after a loud roll the volume hardly rises any more, but the bass that returns is a drop just as well
        more = max(clamp((now - old - 0.08) / 0.25, 0, 1), clamp((deep - thin - 0.15) / 0.3, 0, 1))
        out.append(round(full * (0.4 + 0.6 * more) * clamp((x - 0.42) / 0.38, 0, 1)
                * clamp(0.75 + 1.2 * (x - y), 0.4, 1), 3))
    return out


def _around(x, drops, per):
    """[(four bars after, three bars before)] of every drop, as a share of the fullest stretch of the song."""
    x = np.asarray(x, float)
    c = np.r_[0.0, np.cumsum(x)]
    part = lambda s, e: float(mean(c, int(max(0, s) * FPS), int(max(0, e) * FPS)))
    after = [part(d + per, d + 16 * per) for d in drops]
    # a beat is short and loud: measure over whole seconds how full a part sounds
    # in some songs no drop is the fullest part: then the best drop sets the measure
    top = max(0.85 * float(np.percentile(smooth(x, 2 * FPS), 97)), *after) + 1e-6
    return [(q / top, part(d - 12 * per, d - per) / top) for q, d in zip(after, drops)]


def nature(M, dur):
    """What sets this song apart, strongest first: [(kind, how much more than usual 0..1)]."""
    out = []
    for k in KINDS:
        m = [q for q in M if q.kind == k]
        if m:
            often = float(np.interp(60 * len(m) / max(dur, 30), (0.0, *USUAL[k][1][1:], 9.0), (0.0, *RANK[1:], 1.0)))
            big = float(np.interp(max(q.size for q in m), (0.0, *USUAL[k][0], 1.0), (0.0, *RANK, 1.0)))
            out.append((k, round(0.5 * often + 0.5 * big, 3)))
    return sorted(out, key=lambda q: -q[1])


def words(own, most=2):
    """The same in words, for the page. Only what really stands out."""
    return [SAY[k] for k, x in own if x > 0.7][:most]


class Ear:
    """The same for a song that plays for the first time. Remembers where in the block of 32 beats something special
    happened, and so how likely it is there the next time."""
    BLOCK = 32

    def __init__(self):
        self.reset()

    def reset(self):
        self.times = dict.fromkeys(KINDS, 0)
        self.habit = np.zeros((len(KINDS), self.BLOCK))
        self.block, self.blocks = None, 0
        self.mark, self.last = None, dict.fromkeys(KINDS, -99.0)
        # what the ear was hearing: a hole, a voice alone, a roll, and how loud it was lately
        self.hole, self.lone, self.filling, self.level = None, 0.0, False, 0.5
        self.t, self.at, self.section, self.since = 0.0, None, "groove", 0.0

    def note(self, kind, t, size, beat):
        """Something special just happened."""
        if t - self.last[kind] < 2.0:
            return
        self.last[kind] = t
        self.times[kind] += 1
        self.habit[KINDS.index(kind), int(beat) % self.BLOCK] += 1
        # what came exactly where it was expected is a habit by now, no surprise
        used = self.chance(kind, beat, 0.0)
        self.mark = Mark(t, kind, size, 0.0, special(kind, size, self.times[kind]) * (1 - 0.35 * used))

    def beat(self, beat):
        """Call on every beat: old habits fade when they do not come back."""
        if beat // self.BLOCK != self.block:
            self.block, self.blocks = beat // self.BLOCK, self.blocks + 1
            self.habit *= 0.8

    def chance(self, kind, beat, ahead=1.0):
        """How likely this kind of moment is `ahead` beats from now, 0..1, from what the song did so far."""
        row, i = self.habit[KINDS.index(kind)], int(beat + ahead) % self.BLOCK
        # half a block or a whole block back counts the same: most fills close off eight or sixteen beats
        seen = max(row[i], 0.7 * row[(i + 16) % self.BLOCK])
        known = sum(0.8 ** q for q in range(1, min(self.blocks, 13)))  # the block that is going on does not count yet
        return clamp(float(seen) / (known + 0.8), 0, 1)

    def hear(self, t, count, period, section, drive, level, bare, gap, fill):
        """Everything the ear can tell right now. `count`: beats so far, `fill`: how strong the roll is that is being
        followed, or 0. Returns what the light needs: (the last special moment, how likely the next one is)."""
        beat = int(count)
        if beat != self.at:
            self.at = beat
            self.beat(beat)
        dt = clamp(t - self.t, 0, 0.5)
        self.t, self.level = t, self.level + (level - self.level) * min(1.0, dt / 3)
        # a hole: known the moment the music is back
        if gap > 0.6 and self.hole is None:
            self.hole = t
        elif gap < 0.3 and self.hole is not None:
            long = (t - self.hole) / period
            if 0.4 < long < 9 and section != "build":
                self.note("gap", t, clamp(0.4 + 0.1 * long, 0, 1), beat)
            self.hole = None
        # the beat comes in, or comes back after a calm part
        if section != self.section:
            if self.section == "break" and section == "groove" and drive >= 0.5 and t - self.since > 8 * period:
                self.note("entry", t, clamp(0.15 + 0.6 * max(0.0, level - self.level), 0, 1), beat)
            self.section, self.since = section, t
        if fill and not self.filling and section in ("groove", "drop"):
            self.note("fill", t, clamp(fill, 0, 1), beat)
        self.filling = bool(fill)
        if bare > 0.6 and gap < 0.5 and section != "build":
            self.lone += dt
            if self.lone > 2 * period:
                self.note("solo", t, 0.4, beat)
        else:
            self.lone = 0.0
        # half a beat to two beats from now: is something due that this song keeps doing there?
        due = 0.0
        if self.blocks > 2:
            due = max(self.chance(k, count, q) for k in ("fill", "gap") for q in (0.5, 1, 1.5, 2))
        m = self.mark
        return ((m.t, m.kind, t - m.t, m.size, m.odds, m.dur) if m and 0 <= t - m.t < 6 else None), due


def at(M, T, pos, per):
    """For a known song: (the special moment of now, how special the next one is as it comes within two beats).
    `T`: the start of every mark."""
    i, now = int(np.searchsorted(T, pos + 1e-6, "right")), None
    for m in M[max(0, i - 6):i]:
        # it counts as long as it lasts, and a few beats longer for what it leaves behind
        if pos - m.t < m.dur + 6 * per and (now is None or m.odds + 0.2 * (m.kind != "solo") >= now.odds):
            now = m
    due = 0.0
    for m in M[i:i + 4]:
        left = (m.t - pos) / per
        if left > 2:
            break
        if m.kind in ("entry", "gap", "fill", "switch"):
            due = max(due, m.odds * min(1.0, 2 - left))
    return ((now.t, now.kind, pos - now.t, now.size, now.odds, now.dur) if now else None), due
