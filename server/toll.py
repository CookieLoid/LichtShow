"""A heavy, long note that keeps coming back, like a bell or a dark cello: it is the moment itself. This layer
recognizes it, so the light can make way for it every time. It must be a long low note that returns in a fixed
rhythm, with rest in between and without drums; an ordinary bass line, a kick or a single heavy note does not
count."""
import numpy as np

from maths import percentile

FPS, HOP = 50, 5
BACK = 45 * FPS  # the listening looks back this far


def mean(x, n):
    c = np.r_[0.0, np.cumsum(x, dtype=float)]
    i = np.arange(1, len(x) + 1)
    return (c[i] - c[np.maximum(i - n, 0)]) / np.minimum(i, n)


def level(b):
    """How far the low end rises above its own floor, 0..1.2, compared to the last ten and twenty seconds."""
    w = np.lib.stride_tricks.sliding_window_view
    lo = percentile(w(np.pad(b, (99, 0), "edge"), 100)[:, ::2], 15, axis=1)
    hi = percentile(w(np.pad(b, (199, 0), "edge"), 200)[:, ::2], 93, axis=1)
    return np.clip((b - lo) / np.maximum(hi - lo, 0.18), 0, 1.2)


def tones(F):
    """All long low notes: (start, end, tone colour, is it still sounding). Start and end in rows of F."""
    F = np.asarray(F, np.float32)
    n = len(F) // HOP
    if n < 30:
        return []
    F = F[:n * HOP]
    low = F[:, 1] + 0.5 * F[:, 2]
    b = mean(low.reshape(n, HOP).mean(1), 3)
    e = level(b)
    f = F[:, 5]
    kick = np.r_[False, (f[1:-1] > f[:-2]) & (f[1:-1] >= f[2:]) & (f[1:-1] > 0.4), False]
    out, on = [], None
    for i in range(n + 1):
        if on is None:
            on = i if i < n and e[i] > 0.55 and b[i] > 0.22 else None
            continue
        if i < n and e[i] >= 0.36:
            continue
        live, s = i == n, on
        while s > 0 and on - s < 12 and b[s - 1] < b[s]:
            s -= 1
        r, on = slice(on, i), None
        long = (i - s) * HOP / FPS
        if long > 7 or long < (0.4 if live else 1.5):
            continue
        k = low[r.start * HOP:i * HOP]
        steady = percentile(mean(k, 4)[4:], 12) / (k.mean() + 1e-6) if len(k) > 8 else 1.0
        rest = max(b[max(0, s - 15):s + 1].min(), 0.0 if live else b[i:i + 15].min()) / (b[r].mean() + 0.01)
        beat = kick[max(0, s * HOP - FPS):i * HOP + FPS].sum() / ((i - s) * HOP / FPS + 2)
        if steady > 0.6 and rest < 0.5 and beat < 1.1:
            c = F[r.start * HOP:i * HOP, 9:21].mean(0)
            out.append((s * HOP, i * HOP, c / (np.linalg.norm(c) + 1e-6), live))
    return out


def back(T):
    """The notes that really come back: at least three that resemble each other, in a fixed rhythm."""
    out = []
    for a in T:
        like = [b
                for b in T if abs(b[0] - a[0]) < 28 * FPS and float(a[2] @ b[2]) > 0.8
                and (a[3] or b[3] or 0.4 < (a[1] - a[0]) / (b[1] - b[0]) < 2.5)]
        gap = np.diff([b[0] for b in like]) / FPS
        if (len(like) >= 3 and np.median(np.abs(gap - np.median(gap))) < 0.22 * np.median(gap)
                and np.median(gap) > 2.5):
            out.append(a)
    return out


def song(F):
    """For a whole song: ten times per second whether such a note sounds now, 0 or 1."""
    out = np.zeros(len(F) // HOP + 1, np.float32)
    for a in back(tones(F)):
        out[a[0] // HOP:max(a[1] // HOP - 2, a[0] // HOP + 1)] = 1
    return out


def now(F):
    """By ear: is such a note sounding again now? From the third time on."""
    T = tones(F[-BACK:])
    return float(bool(T) and T[-1][3] and any(a is T[-1] for a in back(T)))
