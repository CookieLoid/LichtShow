"""The staircase in a build-up: how many hits fall per beat. First a hit on every beat, then two, then four: that is
how a build-up really speeds up.

From this follows what the light should do. If separate hits fall on the beat, one flash per hit fits; if it rolls on
with two or more hits per beat, strobes at that same tempo fit. If it is neither, the light only swells.

Each beat is cut into 24 slices and averaged over a few beats. Hits that are part of the rhythm always fall in the
same place and remain; a melody or stray sounds even out."""
import numpy as np

from maths import percentile

FPS, CUT = 50, 24
# a hit must be this hard compared to the hardest of the song, and it is this much softer in between
HARD, SOFT = 0.5, 0.6


def strength(F, top=None):
    """How hard the kick, the snare and the harder of the two hit, per frame. Hi-hats and melody do not count."""
    F = np.asarray(F, np.float32)
    x = np.minimum(F[:, 5:7] / (loudest(F) if top is None else top), 1.2)
    return np.concatenate([x, x.max(1, keepdims=True)], 1)


def loudest(F):
    return percentile(np.asarray(F, np.float32)[::3, 5:7], 98, axis=0) + 0.12


def fold(x, beats):
    """Hit strength on each of the 24 slices of every beat: (beats, 3, 24). `beats` in frames."""
    b = np.asarray(beats, float)
    at = b[:-1, None] + (b[1:] - b[:-1])[:, None] * np.arange(CUT) / CUT
    return x[np.clip(np.round(at).astype(int), 0, len(x) - 1)].transpose(0, 2, 1)


def level(w):
    """Hits per beat (0, 1, 2, 3 or 4) in the average picture of a beat, (3, 24)."""
    best = 0
    for v in w:
        near = np.maximum(np.maximum(v, np.roll(v, 1)), np.roll(v, -1))
        on, half, off = near[1:4].max(), near[13:16].max(), min(near[7:10].max(), near[19:22].max())
        third = min(near[9:11].max(), near[17:19].max())
        low = np.sort(v)[:6].mean()  # how quiet it gets in between
        if on < HARD:
            continue
        if half > 0.7 * on and off > 0.62 * on and np.median(v) > 0.45 * on and min(half, off) > 0.4:
            best = max(best, 4)
        elif half > 0.7 * on and low < SOFT * on:
            best = max(best, 2)
        elif third > 0.75 * on and half < 0.6 * on and low < 0.5 * on:
            best = max(best, 3)
        elif low < 0.45 * on and half < 0.7 * on:
            best = max(best, 1)
    return best


def ladder(F, beats):
    """For a whole song: hits per beat, for every beat of the analysis (times in seconds)."""
    if len(beats) < 9:
        return np.zeros(len(beats), int)
    b = np.asarray(beats, float) * FPS
    G = fold(strength(F), np.r_[b, 2 * b[-1] - b[-2]])
    out = np.zeros(len(b), int)
    # the beat itself and the ones next to it, so a jump stays in its place
    for i in range(len(b)):
        out[i] = max(level(G[max(0, i - 1):i + 1].mean(0)), level(G[i:i + 2].mean(0))) if i else level(G[:2].mean(0))
    return steady(out)


def steady(L):
    """A single beat that differs from its neighbours goes along with them: per beat the median of five."""
    p = np.r_[[L[0]] * 2, L, [L[-1]] * 2]
    return np.median(np.stack([p[i:i + len(L)] for i in range(5)]), axis=0).astype(int)


def plan(L, beats, d, lo, drive):
    """For a drop at time d: (where it starts rolling on, where the build-up begins), or None if no staircase leads
    to the drop.

    Between the drum roll and the drop everything may go quiet for a moment, up to two bars. The roll must be faster
    than what came before: drums that just carry on are not a build-up. `drive` (per 0.1 s) says whether there is a
    full beat underneath; the way back stops there."""
    b = np.asarray(beats, float)
    k, first = int(np.searchsorted(b, d - 0.05)), int(np.searchsorted(b, lo))
    full = lambda i: drive[min(int(b[i] * 10), len(drive) - 1)] >= 0.5
    for want, least, breath in ((4, 2, 9), (2, 6, 6)):
        e = k
        while e > max(first, k - breath) and L[e - 1] < want:
            e -= 1
        s = e
        while s > first and L[s - 1] >= want:
            s -= 1
        if e - s >= least and (L[s:k] >= 1).mean() > 0.4:
            break
    else:
        return None
    if want == 4:  # what comes before it with two per beat belongs to the drum roll
        i, gap, two = s - 1, 0, s
        while i >= max(first, e - 40) and gap <= 2:
            two, gap = (i, 0) if L[i] >= 2 else (two, gap + 1)
            i -= 1
        # a beat that just carries on does not
        if L[max(first, two - 8):two].mean() < 1.6 and s - two <= 34 or not any(map(full, range(two, s))):
            s = two
    before = L[max(first, s - 16):s]
    if e - s > 40 or len(before) >= 4 and np.median(before) >= want or len(before) < 4 and want == 2:
        return None
    s = max(s, k - 36)  # flashing longer in a row is too much
    i, gap, start = s - 1, 0, s
    while i >= max(first, k - 96) and gap <= 6 and not full(i):  # the hits on every beat before that
        start, gap = (i, 0) if L[i] >= 1 else (start, gap + 1)
        i -= 1
    return float(b[s]), float(b[start])


class Roll:
    """The same staircase, but by ear: at every new beat how many hits fall per beat now. `up` counts the beats it
    has already been going faster than before."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.L = []
        self.at = None
        self.step = 0
        self.up = 0

    def hear(self, F, beat, phase, period):
        """`F` runs up to now; the last whole beats ended `phase` beat ago."""
        if beat == self.at or len(F) < 6 * period + 4:
            return
        self.at = beat
        end = len(F) - 1 - phase * period
        G = fold(strength(F, loudest(F[-30 * FPS:])), end - period * np.arange(4, -1, -1))
        self.L = (self.L + [max(level(G[-2:].mean(0)), level(G[-3:-1].mean(0)))])[-64:]
        last = sorted(self.L[-3:])
        self.step = last[1] if len(last) == 3 else 0
        n = 0
        while n < len(self.L) - 1 and max(self.L[-1 - n], self.L[-2 - n]) >= 2:
            n += 1
        before = self.L[max(0, len(self.L) - n - 16):len(self.L) - n]
        self.up = n if self.step >= 2 and n <= 36 and len(before) >= 6 and np.median(before) < 2 else 0
