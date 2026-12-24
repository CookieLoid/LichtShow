"""How fast the music goes and where the beats fall."""
import os

import numpy as np

from features import FPS, onset, smooth
from maths import clamp


def tempo(F, near=None):
    """Returns (period in frames, clarity of the pulse 0..1, slow?). `near` = current period."""
    n = len(F)
    if n < 3 * FPS or F[:, 5:9].std() < 1e-5:
        return near or 24.0, 0.0, True
    size = 1 << int(np.ceil(np.log2(2 * n)))
    acs = []
    for c in range(5, 9):
        x = smooth(F[:, c], 3)
        x = x - smooth(x, FPS)
        a = np.fft.irfft(np.abs(np.fft.rfft(x, size)) ** 2)[:n]
        if a[0] > 1e-7 * n:
            acs.append((1.5 if c == 5 else 1.0, a / a[0] * n / np.maximum(n - np.arange(n), n // 4)))
    lags = np.arange(60 / 185 * FPS, 60 / 92 * FPS, 0.1)
    if not acs:
        return near or 24.0, 0.0, True
    # the band with the clearest rhythm weighs most: vocals or noise in the other bands then hardly count
    w = []
    for prior, a in acs:
        s = sum(np.interp(k * lags, np.arange(n), a) for k in (1, 2, 4))
        w.append(prior * (0.02 + max(float(s.max()) / 3, 0) ** 2))
    ac = sum(q * a for q, (_, a) in zip(w, acs)) / sum(w)
    at = lambda l: np.interp(l, np.arange(n), ac)
    score = ((at(lags) + 0.6 * at(2 * lags) + 0.6 * at(4 * lags))
            * np.exp(-0.5 * (np.log2(3000 / lags / 132) / 0.7) ** 2))
    if near:
        score = score + 0.15 * np.abs(score).max() * (np.abs(lags / near - 1) < 0.03)
    p = float(lags[score.argmax()])
    q = p * 2 / 3  # drum & bass and hard techno sometimes look like 2/3 of the real tempo
    if 60 * FPS / q <= 185 and at(4 * q) + at(8 * q) > at(2 * p) + at(4 * p):
        near_q = lags[np.abs(lags / q - 1) < 0.03]
        p = float(near_q[at(4 * near_q).argmax()])
    slow = bool(at(p) < 0.6 * at(2 * p))
    clar = clamp(max(at(p), at(2 * p), at(4 * p)), 0, 1)
    for k in (4, 8):  # refine on multiples: much more precise than a 20 ms frame
        if p * k < n * 0.6:
            c = np.arange(p * k - 1.5, p * k + 1.5, 0.05)
            p = float(c[at(c).argmax()] / k)
    return p, clar, slow


# this energetic (0..1, by ear) is how music sounds that is really above 185 bpm; pop with a kick on every eighth
# stays below it
HEAVY = 0.7
FAST = 115  # up to this (bpm) the found tempo can be half of the real one


def twice(F, p):
    """Is there an equally heavy kick between every two beats, as in 200 bpm hardcore? From 1 certainly, below 0.4
    certainly not. A run of eighth notes does not count: you hear it in the onsets, but not equally hard in the
    bass."""
    n = len(F)
    if 60 * FPS / p > FAST or n < 5 * p:
        return 0.0
    out, size = [], 1 << int(np.ceil(np.log2(2 * n)))
    for c, share, least in ((1, 0.6, 0.2), (5, 0.8, 0.35)):
        x = smooth(F[:, c], 3)
        x = x - smooth(x, FPS)
        a = np.fft.irfft(np.abs(np.fft.rfft(x, size)) ** 2)[:n]
        if a[0] < 1e-7 * n:
            return 0.0
        a = a / a[0] * n / np.maximum(n - np.arange(n), n // 4)
        half, full = (float(np.interp(p * np.array(q), np.arange(n), a).mean())
                for q in ((0.5, 1.5, 2.5, 3.5), (1, 2, 3, 4)))
        out += [half / max(full, 0.05) / share, half / least]
    return float(max(0.0, min(out)))


def halved(F, beats, p):
    """Does the grid tick twice as fast as you would tap along? In a calm rock or pop beat the kick then falls only
    every four beats (on 1, with the snare on 3) and not every two, as in really fast music. Only for the tempo
    you get to see."""
    i = np.asarray(beats, float).round().astype(int)
    i = i[(i > 10 * FPS) & (i < len(F) - 3 * FPS)]
    if 60 * FPS / p < 138 or len(i) < 64:
        return False
    k = np.max([F[i + d, 5] for d in range(-2, 3)], axis=0) / (np.percentile(F[:, 5], 97) + 0.05)
    k = k - k.mean()
    two, four = (float((k[n:] * k[:-n]).mean() / ((k * k).mean() + 1e-6)) for n in (2, 4))
    return four > 0.35 and four - two > 0.3 and two < 0.15


def fast(F, p):
    """The same for a whole song: does it hold in enough parts where the bass plays?"""
    if 60 * FPS / p > FAST:
        return False
    w, ref = 12 * FPS, np.percentile(F[:, 1], 90) + 1e-9
    v = [twice(F[a:a + w], p) for a in range(0, max(1, len(F) - w + 1), w // 2) if F[a:a + w, 1].mean() > 0.35 * ref]
    return sum(q > 0.7 for q in v) > max(1, 0.25 * len(v))


def click(F):
    """How strongly a beat seems to fall here. A kick is first a click in the mid and high tones; the bass only
    swells after it.

    In hardstyle and hardcore that is 60 to 90 ms later, or even half a beat (reverse bass). Aiming at the bass puts
    the beat too late."""
    x = np.maximum(F[:, 5:9] - np.median(F[:, 5:9], 0), 0)
    x = np.minimum(x / (np.percentile(x, 97, axis=0) + 0.05), 1.3)
    bas = x[:, 0].copy()
    for q in range(1, 5):
        bas[:-q] = np.maximum(bas[:-q], x[q:, 0])
    return x @ np.array([0.2, 0.6, 1, 0.2]) + 0.4 * bas * np.minimum(x[:, 1:].sum(1), 1)


def comb(on, p, steps=32):
    """Average strength at every possible phase of a fixed grid with period p."""
    k = np.arange(max(int(len(on) / p) - 1, 1))
    ph = np.arange(steps) * p / steps
    return ph, np.interp(ph[:, None] + k[None] * p, np.arange(len(on)), on).mean(1)


LAG = 0.8  # frames between an onset and its peak in the features
_ph = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase.npz")
PHASE = {k: v.astype(np.float64) for k, v in np.load(_ph).items()} if os.path.exists(_ph) else None
MEM, TURN, NUDGE = 0.983, 0.4, 0.5
BINS, SLOW = 16, 32.6  # longer than this (slower than 92 per minute): then the judgement listens to half beats


def lines(F):
    """Onsets and volume per band, each compared to this part itself."""
    fl = np.maximum(F[:, 5:9] - np.median(F[:, 5:9], 0), 0)
    lv = F[:, 1:5]
    return np.concatenate([np.minimum(fl / (np.percentile(fl, 97, axis=0) + 0.05), 1.3),
            (lv - lv.mean(0)) / (lv.std(0) + 0.05)],
            1)


def vote(F, last, p):
    """Where does the beat fall? Gives per sixteenth of a beat how likely it is that it lies there, counted from
    `last` (a frame number in F). Learned from the hand-placed beats of over a hundred DJ songs: how kick, clap,
    hihat and bass lie around a real beat."""
    X, n = lines(F), len(F)
    k = np.arange(int(np.floor(last / p)) + 1)
    t = last - k[:, None] * p + np.arange(BINS) * p / BINS
    ok = (t >= 0) & (t < n - 1)
    t = np.clip(t, 0, n - 1.001)
    i = t.astype(int)
    a = (t - i)[..., None]
    w = (ok * 0.97 ** k[:, None])[..., None]
    P = ((X[i] * (1 - a) + X[i + 1] * a) * w).sum(0) / (w.sum(0) + 1e-6)
    P = (P - PHASE["mu"]) / PHASE["sd"]
    on = P[:, :4].sum(1, keepdims=True)
    Q = np.concatenate([P, np.minimum(P[:, :1], 2) * np.minimum(P[:, 1:2], 2),
            np.minimum(P[:, 2:3], 2) * np.minimum(P[:, :1], 2), 0.5 * (on - np.roll(on, BINS // 2, 0))],
            1)
    z = np.array([(np.roll(Q, -q, 0) * PHASE["W"]).sum() for q in range(BINS)])
    return z - z.max()


def steady(F, p0):
    """Electronic music runs on a fixed grid. Finds it over the whole song together: (period, phase), or None if the
    tempo drifts."""
    on = smooth(click(F), 3)
    on = on - smooth(on, FPS)
    n, w = len(on), 8 * FPS
    if n < 4 * w:
        return None
    best = (-1.0, p0, 0.0)
    for p in np.arange(p0 * 0.994, p0 * 1.006, p0 * p0 / n / 12):
        ph, v = comb(on, p)
        i = int(v.argmax())
        best = max(best, (float(v[i]), float(p), float(ph[i])))
    # producers work with whole tempos: if such a tempo fits the whole song almost as well, it is that one
    bpm, half = 60 * FPS / best[1], 2 if 60 * FPS / best[1] < 92 else 1
    for b in {np.floor(bpm * half) / half, np.ceil(bpm * half) / half}:
        if abs(b / bpm - 1) < 0.004:
            ph, v = comb(on, 60 * FPS / b)
            if v.max() > (0.8 if abs(b - bpm) > 0.03 else 0) * best[0]:
                best = (float(v.max()), 60 * FPS / b, float(ph[v.argmax()]))
                break
    _, p, phase = best
    ph, v = comb(on, p, 64)
    i = int(np.abs((ph - phase + p / 2) % p - p / 2).argmin())
    # beat or off-beat? When in doubt it is the one the file starts on, because a song usually starts on a beat
    begin = lambda q: 0.12 * v.max() * (min(ph[q], p - ph[q]) < 3.5)
    half = (i + 32) % 64
    if v[half] + begin(half) > v[i] + begin(i):
        i = half
    phase, off, q, z = float(ph[i]), [], p / 2 if p > SLOW else p, []
    for s in range(0, n - w, w // 2) if PHASE else ():
        S = F[s:s + w]
        if S[:, 0].mean() > 0.02:
            z.append(np.maximum(vote(S, phase - s + np.floor((w - 1 - phase + s) / q) * q, q), -6))
    # the learned judgement over the whole song: sometimes the heaviest hit lies right between the beats
    if len(z) > 3:
        z = np.mean(z, 0)
        b = int(z.argmax())
        if z[b] - max(z[0], z[1], z[-1]) > 0.8:
            goal = (phase + b * q / BINS) % p
            near = np.abs((ph - goal + p / 2) % p - p / 2) < 0.08 * p
            phase = float(ph[near][v[near].argmax()])
    for s in range(0, n - w, w // 2):  # do the separate parts follow this grid too?
        if on[s:s + w].std() < 0.05:
            continue
        a, b = comb(on[s:s + w], p)
        off.append(((s + a[b.argmax()] - phase) / p * 2 + 0.5) % 1 - 0.5)
    if len(off) < 4 or np.mean(np.abs(off) < 0.26) < 0.6:
        return None
    return p, phase


def lock(F, p, pred=None, trust=0.12):
    """Period and last beat together, on the 8 s in F. `pred` = where the beat lies according to the current grid."""
    n = len(F)
    on = smooth(click(F), 3)
    k = np.arange(int(n / p) - 1)
    ph = np.arange(0, p, 0.5)
    pers = p * np.linspace(0.988, 1.012, 13)
    t = (n - 1) - ph[None, :, None] - k[None, None, :] * pers[:, None, None]
    s = (np.interp(t, np.arange(n), on) * 0.96 ** k).sum(2)
    s /= s.max() + 1e-9
    if pred is not None:  # when in doubt the beat stays where it was
        d = (n - 1 - ph - pred + p / 2) % p - p / 2
        s = s + trust * np.exp(-0.5 * (d / (0.06 * p)) ** 2)
    i, j = np.unravel_index(s.argmax(), s.shape)
    return float(pers[i]), (n - 1) - float(ph[j])


def club_score(F, p, clarity, slow=False):
    """0 = calm/ambient, 1 = nightclub. Reference points come from real songs per genre."""
    busy = np.clip((onset(F).mean() - 0.05) / 0.04, 0, 1)
    pulse = np.clip((clarity - 0.15) / 0.25, 0, 1)
    fast = np.clip((60 * FPS / p - 108) / 14, 0, 1)
    return float(busy * pulse * (0.6 + 0.4 * fast) * (0.75 if slow else 1))


def track_beats(on, p):
    """Beat tracking with dynamic programming (Ellis)."""
    n = len(on)
    o = on / (on.std() + 1e-9)
    lo, hi = int(round(p * 0.6)), int(round(p * 1.6))
    lag = np.arange(hi, lo - 1, -1)
    pen = -100 * np.log(lag / p) ** 2
    C, back = o.copy(), np.full(n, -1)
    for i in range(hi, n):
        c = C[i - hi:i - lo + 1] + pen
        j = int(c.argmax())
        if c[j] > 0:
            C[i] += c[j]
            back[i] = i - lag[j]
    i = max(0, n - hi) + int(C[-hi:].argmax())
    out = []
    while i >= 0:
        out.append(i)
        i = back[i]
    return np.array(out[::-1])
