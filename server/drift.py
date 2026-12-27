"""Music that speeds up or slows down. Finds the tempo at every moment of a song and lays the beats along it.

Most songs run on one fixed tempo, and then the grid of rhythm.steady() is more precise. This one only takes over where
the beats it finds lie clearly better on the music than that grid does."""
import numpy as np

from features import FPS, smooth
from rhythm import LAG, click, steady

SLOW, QUICK, STEP = 60.0, 260.0, 0.008  # the tempos looked at (bpm) and the distance between two of them (log)
HOP, WIN = FPS // 2, 6 * FPS
LAGS = 60 * FPS / np.exp(np.arange(np.log(SLOW), np.log(QUICK), STEP))
TURN, JUMP = 0.035, 12.0  # what one step up or down costs, and a sudden other tempo


def pulse(F):
    """Onsets, without the slow course of the volume."""
    on = smooth(click(F), 3)
    return np.maximum(on - smooth(on, FPS), -0.2)


def gram(on):
    """How well every tempo fits, twice per second: (moments, tempos)."""
    x = np.pad(on, WIN // 2)
    W = np.lib.stride_tricks.sliding_window_view(x, WIN)[::HOP][:len(on) // HOP + 1] * np.hanning(WIN)
    A = np.fft.irfft(np.abs(np.fft.rfft(W, 2 * WIN)) ** 2)[:, :WIN]
    A = A / (A[:, :1] + 1e-3 * A[:, 0].max() + 1e-9)
    A = A / np.maximum(1 - np.arange(WIN) / WIN, 0.3)
    at = lambda l: np.stack([np.interp(l, np.arange(WIN), a) for a in A])
    return (at(LAGS) + 0.7 * at(2 * LAGS) + 0.5 * at(4 * LAGS)) / 2.2


def path(on, p):
    """The tempo through the whole song (frames per beat, per frame): it glides along, and only jumps for good."""
    G = gram(on) - 0.12 * np.abs(np.log2(LAGS / p))
    n, m = G.shape
    C, back = G[0].copy(), np.zeros((n, m), int)
    for i in range(1, n):
        best, frm = C.copy(), np.arange(m)
        for d in (1, 2, 3, 4):
            for s in (d, -d):
                v = np.full(m, -1e9)
                if s > 0:
                    v[s:] = C[:-s] - TURN * d
                else:
                    v[:s] = C[-s:] - TURN * d
                up = v > best
                best[up], frm[up] = v[up], np.arange(m)[up] - s
        top = int(C.argmax())
        up = C[top] - JUMP > best
        best[up], frm[up] = C[top] - JUMP, top
        back[i] = frm
        C = best + G[i]
    k, out = int(C.argmax()), []
    for i in range(n - 1, -1, -1):
        out.append(k)
        k = back[i, k]
    x = np.log(LAGS[out[::-1]])
    return np.exp(np.interp(np.arange(len(on)), np.arange(n) * HOP, smooth(x, 3)))


def follow(on, per):
    """Beat tracking with a tempo that changes along the way."""
    n, o = len(on), on / (on.std() + 1e-9)
    C, back = o.copy(), np.full(n, -1)
    log = np.log(np.arange(1, int(per.max() * 1.6) + 2))
    for i in range(int(per[0] * 1.5), n):
        p = per[i]
        a, b = max(0, i - int(p * 1.4)), i - int(p * 0.7)
        if b <= a:
            continue
        c = C[a:b] - 300 * (log[i - b:i - a][::-1] - np.log(p)) ** 2
        j = int(c.argmax())
        if c[j] > 0:
            C[i] += c[j]
            back[i] = a + j
    i, out = n - int(per[-1]) + int(C[-int(per[-1]):].argmax()), []
    while i >= 0:
        out.append(i)
        i = back[i]
    b = np.array(out[::-1], float)
    # on up to the edges
    head = np.arange(b[0] - per[int(b[0])], 0, -per[int(b[0])])[::-1]
    return np.r_[head, b]


def even(b):
    """Takes the trembling of single frames out of the beats, without losing where they go."""
    if len(b) < 9:
        return b
    x, k = np.arange(-4, 5), np.array([1, 2, 3, 4, 4, 4, 3, 2, 1.0])
    pad = np.r_[b[0] + (b[1] - b[0]) * np.arange(-4, 0), b, b[-1] + (b[-1] - b[-2]) * np.arange(1, 5)]
    W = np.lib.stride_tricks.sliding_window_view(pad, 9)
    sx, sxx = (k * x).sum(), (k * x * x).sum()
    return (sxx * (W * k).sum(1) - sx * (W * k * x).sum(1)) / (k.sum() * sxx - sx * sx)


def on_beat(F, b, p):
    """Beat or off-beat? Stretches the song until the tempo is fixed, and lets the judgement for that decide."""
    p = 60 * FPS / round(60 * FPS / p)  # a whole tempo, because that is what steady() prefers
    n, k = int(len(b) * p), np.arange(len(b)) * p
    at = np.clip(np.interp(np.arange(n), k, b), 0, len(F) - 1.001)
    i = at.astype(int)
    a = (at - i)[:, None].astype(np.float32)
    v = steady(F[i] * (1 - a) + F[i + 1] * a, p)
    if not v or abs(v[0] / p - 1) > 0.0005:
        return b
    x = (v[1] / p + 0.5) % 1 - 0.5
    j = np.arange(len(b)) + x
    return np.interp(j, np.arange(len(b)), b) + np.where(j < 0, j, 0) * (b[1] - b[0])


def beats(F, p, grid, sure=False):
    """The beats (frames) of a song with a tempo that moves, or None if it does not. `grid`: the beats found with one
    tempo, p: that tempo in frames per beat, sure: that grid fits most of the song."""
    n = len(F)
    if n < 20 * FPS or len(grid) < 16:
        return None
    on = pulse(F)
    per = path(on, p)
    # the same count as before: not twice as fast or half as fast over the whole song
    per = per * 2.0 ** np.round(np.log2(p / np.median(per)))
    loud = smooth(F[:, 0], 2 * FPS) > 0.15 * np.percentile(F[:, 0], 90)
    own = np.interp(np.arange(n), (grid[1:] + grid[:-1]) / 2, np.diff(grid))
    off = np.abs(np.log2(per / smooth(own, 4 * FPS)))
    # exactly half or double is the same tempo, only counted differently
    other = (np.abs(off - np.round(off)) > (0.04 if sure else 0.02)) & loud
    if other.sum() < 8 * FPS:
        return None
    b = even(follow(on, per))
    # who hits the music better there?
    x = np.maximum(on, 0)
    x = np.maximum(np.maximum(x, np.r_[x[1:], 0]), np.r_[0, x[:-1]])
    at = lambda q: np.clip(np.round(q).astype(int), 0, n - 1)
    grid = np.asarray(grid, float) + LAG
    if not sure or other.sum() > 0.4 * loud.sum():
        new, old = (x[at(q)][other[at(q)]] for q in (b, grid))
        better = len(new) > 11 and new.mean() > 1.2 * (old.mean() if len(old) else 0) and new.mean() > 1.5 * x[
                other].mean()
        return on_beat(F, b, p) - LAG if better else None
    # most of the song keeps to the grid: only the parts that leave it get beats of their own
    solid, out, moved = x[at(grid)][~other[at(grid)] & loud[at(grid)]], grid, False
    for lo, hi in parts(other):
        q, g = b[(b >= lo) & (b < hi)], grid[(grid >= lo) & (grid < hi)]
        if len(q) < 16 or len(g) < 8 or not len(solid):
            continue
        new, trust = x[at(q)].mean(), np.abs(np.diff(np.diff(q))).mean() / p
        if new < 1.5 * x[at(g)].mean() or new < 0.6 * solid.mean() or trust > 0.03:
            continue
        q = on_beat(F, q, float(np.median(np.diff(q))))
        near = 0.6 * float(np.median(np.diff(q)))
        out, moved = np.r_[out[out < q[0] - near], q, out[out > q[-1] + near]], True
    return out - LAG if moved else None


def parts(on, least=8 * FPS, gap=4 * FPS):
    """Where `on` holds for long enough: [(from, to)] in frames. A short gap does not interrupt it."""
    e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    out = []
    for a, b in zip(e[::2], e[1::2]):
        if out and a - out[-1][1] < gap:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out if b - a >= least]

