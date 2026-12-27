"""Analyses a whole song in one go, and finds where in it a piece of live sound belongs."""
import numpy as np

import drift
from features import FPS, NF, smooth
from rhythm import LAG, click, club_score, fast, halved, steady, tempo, track_beats
from structure import drive_curve, hard_starts, just_begins, roll_drops


def analyse_track(F):
    """Full analysis of a song. Returns a dict with times in seconds."""
    F = np.asarray(F, np.float32)
    n = len(F)
    p, clar, _ = tempo(F)
    vast = steady(F, p)
    if vast:
        p = vast[0]
        beats = np.arange(vast[1] % p, n, p) - LAG
        beats = beats[beats >= 0] if beats[0] < -LAG else np.maximum(beats, 0)
    else:
        beats = track_beats(click(F), p) - LAG
    moving = drift.beats(F, p, beats, bool(vast))  # does the music speed up or slow down?
    if moving is not None:
        beats, p = moving[(moving >= 0) & (moving < n)], float(np.median(np.diff(moving)))
    # club score per block of 8 s
    blocks = []
    for a in range(0, n, 8 * FPS):
        S = F[a:a + 8 * FPS]
        if len(S) < 4 * FPS:
            break
        blocks.append(club_score(S, *tempo(S)))
    club = float(np.percentile(blocks, 70)) if blocks else 0.0

    bass = smooth(F[:, 1], FPS)
    ref = np.percentile(bass, 85) + 1e-6
    low = bass < 0.45 * ref
    drops, builds, breaks = [], [], []
    kick_lv = np.percentile(F[:, 1], 95)
    ref_mean = np.median(bass[~low]) if (~low).any() else ref
    high = smooth(F[:, 3] + F[:, 4] + F[:, 7] + F[:, 8], 2 * FPS)
    i = 0
    while i < n:
        if not low[i]:
            i += 1
            continue
        j = i
        while j < n and low[j]:
            j += 1
        if j - i >= 3 * FPS:
            after = bass[min(j + FPS, n - 1):j + 7 * FPS]
            if club > 0.35 and i > 4 * FPS and len(after) > 3 * FPS and after.mean() > 0.6 * ref:
                # exact moment: first strong bass onset around the end of the silent bass period
                w0, w1 = max(0, j - FPS), min(n, j + 3 * FPS)
                hit = [q for q in range(w0, w1) if F[q:q + 2, 1].max() > 0.5 * kick_lv
                       and F[q:q + 2 * FPS, 1].mean() > 0.7 * ref_mean]
                d = hit[0] if hit else j
                blen = min(d - i, int(16 * p))
                seg = high[max(i, d - blen):d]
                rising = len(seg) > FPS and seg[-FPS // 2:].mean() > 1.1 * seg[:FPS].mean()
                bs = d - blen if rising else max(i, d - int(8 * p))
                drops.append(d / FPS)
                builds.append((bs / FPS, d / FPS))
                breaks.append((i / FPS, bs / FPS))
            else:
                breaks.append((i / FPS, j / FPS))
        i = j
    if club > 0.35:
        for d in hard_starts(F, p, drops):
            drops.append(d)
            builds.append((max(0.0, d - 16 * p / FPS), d))
        for d in roll_drops(F, p, drops):
            drops.append(d)
            builds.append((max(0.0, d - 16 * p / FPS), d))
        # after a drop it stays hard; a single heavy note in a silent intro is not one
        hard = drive_curve(F) if drops else None
        echt = [d for d in drops if hard[int(d * 10):int(d * 10) + 60].mean() > 0.15
                and not just_begins(F, d, p / FPS, hard)]
        drops, builds = sorted(echt), sorted(b for b in builds if b[1] in echt)
    fb = F[:, 5]
    thr = max(np.percentile(fb, 90) * 0.6, 1e-3)
    pk = np.where((fb[1:-1] >= fb[:-2]) & (fb[1:-1] > fb[2:]) & (fb[1:-1] > thr))[0] + 1
    lev = smooth(F[:, 0], FPS // 2)
    lev = np.clip(lev / (np.percentile(lev, 95) + 1e-9), 0, 1)
    return dict(bpm=60 * FPS / p, fast=fast(F, p), half=halved(F, beats, p), clarity=clar, club=club, dur=n / FPS,
                beats=(beats / FPS).round(3).tolist(), kicks=(pk / FPS).round(3).tolist(),
                drops=drops, builds=builds, breaks=breaks,
                level=lev[::5].round(3).tolist(), hi=float(np.percentile(F[:, 8], 97)) + 1e-6)


def align_view(F):
    """Onsets plus the relative, lightly smoothed note strengths."""
    G = np.array(F[:, 5:NF], float)
    c = G[:, 4:] - G[:, 4:].mean(1, keepdims=True)
    G[:, 4:] = np.stack([smooth(x, 5) for x in c.T], 1)
    return G


def align(live, stored, lo=None, hi=None):
    """Finds where the live fragment fits in the stored song.

    Returns (start frame, score, score of the best other point)."""
    m, n = len(live), len(stored)
    if m < 4 * FPS or n < m:
        return 0, 0.0, 0.0
    live, stored = align_view(live), align_view(stored)
    size = 1 << int(np.ceil(np.log2(n + m)))
    num, dl, ds = 0, 0, 0
    for c in range(live.shape[1]):
        a, b = live[:, c], stored[:, c]
        a, b = a / (a.std() + 1e-6), b / (b.std() + 1e-6)
        a = a - a.mean()
        FB = np.fft.rfft(b, size)
        num = num + np.fft.irfft(FB * np.conj(np.fft.rfft(a, size)), size)[:n - m + 1]
        cs, cq = np.cumsum(np.r_[0, b]), np.cumsum(np.r_[0, b * b])
        s, q = cs[m:] - cs[:-m], cq[m:] - cq[:-m]
        ds = ds + np.maximum(q - s * s / m, 0)
        dl = dl + (a * a).sum()
    r = num / np.sqrt(dl * ds + m)
    a = 0 if lo is None else int(np.clip(lo, 0, len(r) - 1))
    b = len(r) if hi is None else int(np.clip(hi, a + 1, len(r)))
    k = a + int(r[a:b].argmax())
    o = r.copy()
    o[max(0, k - 5):k + 6] = -1
    return k, float(r[k]), float(o.max())
