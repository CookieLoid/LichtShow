"""Where a song is calm, where it builds up and where it drops, measured over the whole song."""
import numpy as np

import steps
from features import FPS, smooth
from maths import clamp


def roll_drops(F, p, drops):
    """Drops after a drum roll that speeds up while the bass just keeps going, as often in drum and bass: the hits
    follow each other faster and faster, the roll stops, and then the bass comes in full out."""
    n, bar = len(F), int(4 * p)
    if n < 10 * bar:
        return []
    f = np.maximum(F[:, 5], F[:, 6])
    hit = np.r_[False, (f[1:-1] > f[:-2]) & (f[1:-1] >= f[2:]) & (f[1:-1] > 0.28), False]
    c, vol, low = (np.r_[0.0, np.cumsum(x, dtype=float)] for x in (hit, F[:, 0], F[:, 1]))
    i = np.arange(6 * bar, n - 3 * bar, 5)
    m = lambda x, a, b: (x[i + b] - x[i + a]) / (b - a)
    fast = FPS * np.maximum(m(c, -bar, -(bar // 8)), m(c, -2 * bar, -bar))
    before, after = FPS * m(c, -6 * bar, -3 * bar), FPS * m(c, bar // 4, 2 * bar)
    lift, loud = m(low, 0, 2 * bar) - m(low, -(bar // 2), 0), m(vol, 0, 2 * bar) / (m(vol, -2 * bar, 0) + 1e-6)
    ok = (fast >= 8) & (before < 0.5 * fast) & (after < 0.62 * fast) & (lift > 0.2) & (loud > 1.12)
    score, out = np.where(ok, fast - after + 4 * lift, 0), []
    for j in np.argsort(-score):
        if not score[j]:
            break
        d = int(i[j])
        if any(abs(d / FPS - q) < 12 * bar / FPS for q in [*drops, *out]):
            continue
        # exact moment: the first heavy hit after which the bass stays full out
        full = 0.8 * F[d + bar // 2:d + 2 * bar, 1].mean()
        w = [q
                for q in range(max(0, d - bar // 2), d + bar) if F[q:q + 2, 5].max() > 0.3
                and F[q:q + bar // 2, 1].mean() > full]
        out.append((w[0] if w else d) / FPS)
    return out


def hard_starts(F, p, drops):
    """Drops where the bass did not fall away beforehand: after a long break the music suddenly and lastingly hits
    hard."""
    per = p / FPS
    x = full(F, drive_curve(F), per)
    on, out = x >= 0.5, []
    vol, kick = smooth(F[:, 0], FPS), np.percentile(F[:, 5], 95)
    for i in range(1, len(on)):
        if (not on[i] or on[i - 1] or on[max(0, i - int(160 * per)):i].mean() > 0.12
                or on[i:i + int(160 * per)].mean() < 0.9):
            continue
        if i < 160 * per or i + 160 * per > len(on) or any(abs(i / 10 - d) < 16 * per for d in drops):
            continue
        k = i * 5
        if vol[k + FPS:k + 5 * FPS].mean() < 1.35 * vol[max(0, k - 8 * FPS):k - FPS].mean():
            continue
        # exact moment: the first hard hit after which the volume stays high
        w = range(max(0, k - FPS), min(len(F) - FPS, k + 2 * FPS))
        top = vol[k + FPS:k + 5 * FPS].mean()
        hit = [q for q in w if F[q, 5] > 0.5 * kick and F[q:q + FPS, 0].mean() > 0.75 * top]
        out.append((hit[0] if hit else k) / FPS)
    return out + [d for d in first_power(F, on, per) if all(abs(d - q) >= 16 * per for q in [*drops, *out])]


INTRO = 72  # beats: an intro is rarely longer; a first hit later in the song nearly always is the drop


def just_begins(F, d, per, hard):
    """Is this hit only the end of the intro, where the beat simply starts? A real first drop is announced: there is
    tension before it, or the volume leaps to about three times as much. An intro that is equally tense all along
    (much techno) announces nothing: then the volume must about double. hard: drive_curve(F)."""
    if d > INTRO * per or (hard[:int(max(d - 2 * per, 0) * 10)] >= 0.5).sum() >= 30:
        return False
    vol, ten = smooth(np.asarray(F[:, 0], np.float32), FPS // 2), tension_parts(F)
    mean = lambda x, r, a, b: float(x[max(0, int(a * r)):max(1, int(b * r), int(max(a, 0) * r) + 1)].mean())
    top = np.percentile(F[:, 0], 95) + 1e-6
    # a short silence right before the hit announces it too
    was = min(mean(vol, FPS, d - k * per, d - per / 2) for k in (4, 8)) / top
    now = mean(vol, FPS, d + per, d + 16 * per) / top
    part = [mean(ten, 10, d - a * per, d - b * per) for a, b in ((32, 24), (24, 16), (16, 8), (8, 0.5), (4, 0.5))]
    tense, rise = max(part[2:]), max(part[2:]) - min(part[:3])
    return now < 0.25 or tense < 0.42 and now < 2.8 * was or rise < 0.12 and now < 1.9 * was


def first_power(F, on, per):
    """Where a song goes to full power for the first time after a long calm lead-in. A beat may already be running:
    what counts is that volume and bass jump up together there to a level that was not there all that time, and
    stay. `on`: hard or not, per 0.1 s."""
    beat, n = 10 * per, len(on)
    v, b = (smooth(F[:, q], int(4 * per * FPS))[::5][:n] for q in (0, 1))
    c = np.cumsum(np.stack([np.r_[0, F[::5, 0][:n]], np.r_[0, F[::5, 1][:n]], np.r_[0, on.astype(float)]]), 1)
    mean = lambda i, j: (c[:, j] - c[:, i]) / (j - i)
    out, best, low = [], None, 0.02 * max(float(np.percentile(F[:, 0], 95)), 1e-6)
    for i in range(int(64 * beat), n - int(96 * beat)):
        after, now, was = mean(i + 10, i + int(64 * beat)), mean(i + 5, i + int(8 * beat)), mean(i - int(8 * beat),
                i - 5)
        old = slice(max(0, i - int(160 * beat)), i - int(2 * beat))
        ok = after[2] > 0.85 and now[0] > 1.35 * was[0] and now[1] > 1.35 * was[1] \
            and np.percentile(v[old], 90) < 0.82 * after[0] and np.percentile(b[old], 90) < 0.87 * after[1]
        if ok and (best is None or now[0] / max(was[0], low) > best[0]):  # it may be dead silent before the hit
            best = (now[0] / max(was[0], low), i, after[0])
        elif best and i - best[1] > 16 * beat:
            (_, i, top), best = best, None
            w, kick = range(max(0, 5 * i - FPS), 5 * i + FPS), np.percentile(F[:, 5], 95)
            hit = [q for q in w if F[q, 5] > 0.5 * kick and F[q:q + FPS, 0].mean() > 0.85 * top]
            out.append((hit[0] if hit else 5 * i) / FPS)
    return out


def full(F, drive, per):
    """Equally loud and as much bass as in the hard parts, and the kick hits too: that is hard, even if the separate
    hits stand out less in a dense mix or on top of a continuous bass."""
    out, n = np.array(drive, float), len(drive)
    hard = out >= 0.5
    if hard.sum() < 100:
        return out
    k = np.lib.stride_tricks.sliding_window_view(np.pad(F[:, 5], (FPS, FPS - 1)), 2 * FPS)[::5][:n]
    lines = [smooth(F[:, 0], FPS)[::5][:n], smooth(F[:, 1], FPS)[::5][:n], np.sort(k, 1)[:, -5]]
    on = np.all([x > q * np.median(x[hard]) for x, q in zip(lines, (0.88, 0.85, 0.5))], 0) & ~hard
    i = 0
    while i < n:
        j = i
        while j < n and on[j] == on[i]:
            j += 1
        if on[i] and (j - i > 40 * per or 0 < i and j < n and hard[i - 1] and hard[j]):
            out[i:j] = 0.6
        i = j
    return out


def punch(W, level):
    """How hard the beats hit now, 0..1. W: (..., frames, 4) onsets per band; level: volume compared to loud parts.

    Calibrated on a club song (drop 0.7-0.95, break 0.35-0.5) and on fragments from twelve genres."""
    top = np.sort(W, axis=-2)[..., -max(2, W.shape[-2] // 10):, :].mean(-2)
    s = (top - np.median(W, axis=-2)) @ np.array([1, 0.5, 0.5, 0.25]) * (0.4 + 0.6 * np.minimum(1, level / 0.75))
    return np.clip((s - 0.42) / 0.26, 0, 1)


def bass_gate(r):
    """Without kick and bass it is not a hard part, even if claps and hihats are ticking. r: bass volume compared to
    the loud parts."""
    return np.clip((r - 0.4) / 0.25, 0, 1)


def drive_curve(F, half=30):
    """Drive per 0.1 s for a whole song. The window also looks ahead, so transitions fall exactly."""
    F = np.asarray(F, np.float32)
    P = np.pad(F[:, 5:9], ((half, half), (0, 0)))
    W = np.lib.stride_tricks.sliding_window_view(P, 2 * half, axis=0)[:len(F):5].transpose(0, 2, 1)
    lv = smooth(F[:, 0], 2 * half)[::5] / (np.percentile(F[:, 0], 90) + 1e-6)
    x = punch(W, lv[:len(W)])
    b = np.lib.stride_tricks.sliding_window_view(np.pad(F[:, 1], (half, half)), 2 * half)[:len(F):5]
    x = np.minimum(x, bass_gate(np.percentile(b, 88, axis=1)[:len(x)] / (np.percentile(F[:, 1], 95) + 1e-6)))
    out, on = np.empty(len(x)), False
    for i, v in enumerate(x):  # hysteresis: do not jump back and forth
        on = v > (0.25 if on else 0.6)
        out[i] = max(v, 0.6) if on else min(v, 0.3)
    return out


def middle(F, k0=None, half=50, refs=None):
    """0..1 per 0.1 s: is a beat running that hits less hard than the rest? Bass and volume are then still at three
    quarters, as in a softer drop or a rolling in-between part. Such a part is not calm."""
    F = np.asarray(F, np.float32)
    bref, ref = refs or (np.percentile(F[:, 1], 95) + 1e-6, np.percentile(F[:, 0], 90) + 1e-6)
    x = np.arange(0, len(F), 5) if k0 is None else np.array([k0])
    out = np.zeros(len(x), np.float32)
    lo, hi = np.maximum(x - half, 0), np.minimum(x + (half if k0 is None else 1), len(F))
    c = np.concatenate([[0], np.cumsum(F[:, 0], dtype=np.float64)])
    for i, (a, b) in enumerate(zip(lo, hi)):
        w = F[a:b]
        vol = (c[b] - c[a]) / max(b - a, 1) / ref
        bas = np.percentile(w[:, 1], 88) / bref if vol > 0.5 else 0.0
        if bas > 0.45:
            out[i] = (np.clip((bas - 0.45) / 0.1, 0, 1) * np.clip((vol - 0.52) / 0.1, 0, 1)
                    * np.clip((float(punch(w[:, 5:9], vol)) - 0.12) / 0.1, 0, 1))
    return out


def rolling(F, gap=40):
    """`middle` for a whole song, as on or off: gaps and flare-ups shorter than four seconds do not count."""
    on = smooth(middle(F), 30) > 0.45
    for keep in (True, False):
        i = 0
        while i < len(on):
            j = i
            while j < len(on) and on[j] == on[i]:
                j += 1
            if on[i] != keep and j - i < gap and i > 0 and j < len(on):
                on[i:j] = keep
            i = j
    return on.astype(np.float32)


def tension_parts(F):
    """What creates tension, per 0.1 s and compared to the rest of the song: volume, number of onsets and high tones.
    """
    F = np.asarray(F, np.float32)
    on = F[:, 6:9] / (np.percentile(F[:, 6:9], 97, axis=0) + 0.05)
    x = np.stack([smooth(F[:, 0], FPS), smooth(np.minimum(on, 1).sum(1), 2 * FPS), smooth(F[:, 3] + F[:, 4], FPS)],
            1)[::5]
    lo, hi = np.percentile(x, 8, axis=0), np.percentile(x, 92, axis=0)
    return np.clip((x - lo) / (hi - lo + 1e-6), 0, 1) @ np.array([0.3, 0.4, 0.3])


LOW, HIT = 0.30, 0.60  # a single hit must be at least this heavy, however quiet the rest of the song is
DENSE = 6.0  # onsets per second at which music without bass still drives on


def attacks(F):
    """How many clear onsets per second, per 0.1 s over about two seconds."""
    F = np.asarray(F, np.float32)
    d = np.minimum(F[:, 6:9] / (np.percentile(F[:, 6:9], 97, axis=0) + 0.05), 1).sum(1)
    hit = np.zeros(len(d), np.float32)
    hit[1:-1] = (d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:]) & (d[1:-1] > 0.6)
    return smooth(hit, 2 * FPS)[::5] * FPS


def pace_of(rate, vol, low=3.5):
    """Tempo of the music apart from the kick, 0..1: a part without bass can be silent, but can also just carry on.
    rate: onsets per second; vol: volume compared to the loudest part."""
    return np.clip((rate - low) / 3, 0, 1) * np.clip((vol - 0.12) / 0.28, 0, 1)


def pace_curve(F, low=3.5):
    vol = smooth(np.asarray(F[:, 0], np.float32), 2 * FPS)[::5] / (np.percentile(F[:, 0], 95) + 1e-6)
    return pace_of(attacks(F), vol, low)


def real_build(raw, rate, d, e, best, per):
    """How many beats before the drop the build-up really starts, and from which moment the light may flash.

    Louder than a silent intro is not yet a build-up: a long lead-in only counts if the music keeps driving with fast
    hits, or keeps climbing without dropping back."""
    bar = max(3, int(4 * per * 10))
    line = smooth(raw, bar)
    # how long being busy alone may count as a build-up, in beats: gradual, so a small difference in sound (your own
    # file or Spotify) never makes the difference between three and thirty seconds of flashing
    busy = float(rate[max(0, int((d - 32 * per) * 10)):max(e, 2)].mean())
    most = 4 * round(2 * 16 ** clamp((busy - DENSE) / 2.5, 0, 1))
    for k in [k for k in (best, 96, 64, 48, 32, 16, 8) if k <= best]:
        s = max(0, int((d - k * per) * 10))
        w, q = line[s:max(e, s + 2)], rate[s:max(e, s + 2)]
        climbs = w[-1] - w[0] > 0.12 and (np.maximum.accumulate(w) - w).max() < 0.12
        if k <= 8:
            break
        if climbs:  # the more it rises, the longer the build-up may count
            k = min(k, max(most, 4 * round(2 * 16 ** clamp((w[-1] - w[0] - 0.1) / 0.2, 0, 1))))
            s = max(0, int((d - k * per) * 10))
            break
        if (q >= DENSE).mean() > 0.6:
            k = min(k, most)
            s = max(0, int((d - k * per) * 10))
            break
    x, q = raw[s:max(e, s + 2)], rate[s:max(e, s + 2)]
    up = smooth(x, 10)
    up = (up - up[0]) / max(up.max() - up[0], 0.15)
    go = np.flatnonzero((up > 0.5) | (q >= DENSE))
    # what flashes once must also keep rising or driving
    go = [g for g in go if ((up[g:] > 0.35) | (q[g:] >= DENSE)).mean() > 0.85]
    first = (s + go[0]) / 10 if len(go) else d
    return k, min(first, d - min(k, 8) * per)


def surge(raw, rate, loud, d, e, lo, per):
    """A build-up with a breath after it: the music gets louder and faster together up to a peak, and then holds back
    at most four bars before the drop. Returns (beats before the drop, from when flashing fits), or None. raw:
    tension; rate: hits per second; loud: volume 0..1."""
    a, beat = max(0, int(lo * 10)), per * 10
    line = smooth(raw, max(3, int(4 * beat)))[a:e]
    if len(line) < 24 * beat:
        return None
    back = int(20 * beat)  # four bars, and one bar of slack for the smoothing
    top = len(line) - back + int(line[-back:].argmax())
    i = int(line[:top].argmin()) if top > 0 else 0
    w, n = line[i:top + 1], top - i
    if n < 14 * beat or w[-1] - w[0] < 0.24 or (np.maximum.accumulate(w) - w).max() > 0.1:
        return None
    q = max(2, n // 4)
    r = rate[a + i:a + top + 1]
    if r[-q:].mean() < 1.2 * r[:q].mean() or r[-q:].mean() < DENSE + 1 or loud[a + top - q:a + top + 1].mean() < 0.4:
        return None  # only louder or only faster is not a build-up, and neither is a silent part
    half = i + int(np.flatnonzero(w - w[0] > 0.45 * (w[-1] - w[0]))[0])
    k = 4 * round((d - (a + i) / 10) / per / 4)
    return k, max((a + half) / 10, d - 32 * per)  # flashing longer than eight bars in a row is too much


def intro_flash(raw, rate, d, first, per):
    """In an intro there was nothing hard yet to compare with, and busy singing then quickly looks like a build-up.
    So flashing longer than eight beats is only allowed if the onsets or the tension really increase, and even
    then at most sixteen, from where most of that tension is. Until then only the glow grows."""
    last = d - 8 * per
    i, e = int(first * 10), int((d - per) * 10)
    if first >= last or e - i < 6:
        return first
    m = max(0, i - int(16 * per * 10))
    if i - m < 10:  # the song starts like this right away: compare the part with itself
        m, i = i, i + (e - i) // 3
    half = (i + e) // 2
    up = rate[half:e].mean() > 1.2 * rate[m:i].mean() + 0.3 or raw[half:e].mean() > raw[m:i].mean() + 0.12
    if not up:
        return last
    x = smooth(raw[i:e], 5)
    low = np.flatnonzero(x < 0.6 * x.max())
    return max(first, min(last, max(d - 16 * per, (i + (low[-1] + 1 if len(low) else 0)) / 10)))


def bass_line(F, drive):
    """Bass volume per 0.1 s, compared to the hard parts of the same song (1 = as in a hard part)."""
    b = smooth(np.asarray(F[:, 1], np.float32), FPS)[::5][:len(drive)]
    hard = np.asarray(drive[:len(b)]) >= 0.6
    return b / ((np.median(b[hard]) if hard.sum() > 30 else np.percentile(b, 90)) + 1e-6)


def edges(F, drive, per):
    """Makes hard and calm switch exactly on the last and the first real hit. The measurement itself looks half a
    second around, so hard parts run over on both sides: the light would then calm down too late.

    Music much quieter than the rest of the song is never hard, and neither is a single hit in the middle of the calm.
    """
    out, n = np.array(drive, float), len(drive)
    F = np.asarray(F, float)
    loud = smooth(F[:, 0], 75)[::5][:n]
    top = np.percentile(F[:, 0], 90) + 1e-6
    out[:len(loud)] = np.where(loud < 0.33 * top, np.minimum(out[:len(loud)], 0.3), out[:len(loud)])
    b, hit = np.maximum(F[:, 1], F[:, 2]), F[:, 5] + F[:, 6]
    on = out >= 0.5
    for i in np.flatnonzero(on[1:] != on[:-1]) + 1:
        k = 5 * i
        if on[i - 1]:  # hard -> calm: until just after the last heavy hit
            pre = slice(max(0, k - 125), max(1, k - 25))
            lvl, h = np.percentile(b[pre], 80), np.percentile(hit[pre], 97)
            w = slice(max(0, k - 50), k)
            if lvl < 0.25 or k < 60:
                continue
            # a voice without bass is not a hit
            last = np.flatnonzero((b[w] >= 0.6 * lvl) | (hit[w] >= 0.6 * h) & (b[w] >= 0.4 * lvl))
            e = (w.start + (last[-1] if len(last) else 0)) // 5 + 1
            out[min(e, i):i] = np.minimum(out[min(e, i):i], 0.3)
        else:  # calm -> hard: only from the first heavy hit
            post = slice(k + 25, k + 125)
            if post.start >= len(b):
                continue
            lvl, h = np.percentile(b[post], 80), np.percentile(hit[post], 97)
            w = slice(k, k + 50)
            if lvl < 0.25:
                continue
            first = np.flatnonzero(
                    (b[w] >= 0.6 * lvl) & (hit[max(0, w.start):w.stop] >= 0.3 * h) | (hit[w] >= 0.6 * h))
            e = i + (first[0] // 5 if len(first) else 0)
            out[i:e] = np.minimum(out[i:e], 0.3)
    on, i = out >= 0.5, 0
    # an island with hits over at most two beats, and calm before it and long after it
    while i < n:
        j = i
        while j < n and on[j] == on[i]:
            j += 1
        if (on[i] and i > 0 and (j - i) / 10 < 2.2 * per + 1.3 and not on[max(0, i - int(20 * per)):i].any()
                and not on[j:j + int(80 * per)].any()):
            # the measurement smears a hit over more than a second: count the hits themselves
            s = b[5 * i:5 * j]
            s = np.flatnonzero(s >= 0.6 * s.max())
            if len(s) == 0 or (s[-1] - s[0]) / 50 < 2.2 * per:
                out[i:j] = np.minimum(out[i:j], 0.3)
        i = j
    return out


def settle(F, a, drive):
    """A short hard island in a break only counts if there is bass under it too. Otherwise it is a voice or a drum
    roll that jumps up for a moment: the light should not start flashing for that."""
    per = 60 / a["bpm"]
    drive = edges(F, full(np.asarray(F), drive, per), per)
    out = np.array(drive, float)
    b, on, n, i = bass_line(F, drive), drive >= 0.5, len(drive), 0
    while i < n:
        j = i
        while j < n and on[j] == on[i]:
            j += 1
        near = any(-4 * per < d - i / 10 < (j - i) / 10 + 2 * per for d in a["drops"])
        alone = not on[max(0, i - int(40 * per)):i].any() and not on[j:j + int(40 * per)].any()
        if on[i] and (j - i) / 10 < 9 * per and alone and not near and b[i:j].mean() < 0.8:
            out[i:j] = np.minimum(out[i:j], 0.3)
        i = j
    return out


def run_ups(F, a, drive, builds):
    """Per drop: from where the light may already start growing towards it. If the bass has been gone for longer,
    that whole part feels like lead-in, even if only the last bars really build up."""
    per, b, out, prev = 60 / a["bpm"], bass_line(F, drive), [], 0.0
    for (s, d), first in zip(builds, a["flash"]):
        k = e = max(0, min(int(d * 10), len(b)) - 3)
        gap = 0
        # a single bass note of less than a bar does not interrupt the lead-in
        while k > prev * 10 and gap < 40 * per:
            # some bass without a beat under it is lead-in too
            gap = 0 if b[k] < 0.4 or b[k] < 0.7 and drive[min(k, len(drive) - 1)] < 0.4 else gap + 1
            e = k if gap == 0 else e
            k -= 1
        beats = 4 * int(min(32, (d - e / 10) / per + 1) // 4)
        # flashes never come out of nowhere: after a break the light first grows for four bars
        j = m = max(0, min(int(first * 10), len(drive)) - 1)
        while j > max(prev, first - 16 * per) * 10 and (drive[j] < 0.5 or m - j < 6):
            j -= 1
        lead = (j + (6 if drive[j] >= 0.5 else 0)) / 10
        out.append(float(min(s, max(prev, d - beats * per), max(prev, lead) if first - lead > 4 * per else s)))
        prev = d + 8 * per
    return out


def heavy(F, i, low, hit, after=10):
    """Is frame i a heavy hit that sticks out far above its surroundings? Returns the weight (about 1 = a kick from
    the hard part).

    `low` and `hit` are how heavy the bass and the onset are in the hard part of this song."""
    if F[i, 5] + F[i, 6] < 0.9 * hit or i < 60:
        return 0.0
    b = np.maximum(F[i - 60:i + after, 1], F[i - 60:i + after, 2])
    x = float(b[60:].mean())
    return x / low if x > 0.62 * low and x > 2.2 * float(b[:57].mean()) else 0.0


def booms(F, drive, per):
    """Single heavy hits in the breaks: [(time, weight)]. A kick that keeps going is a beat and does not belong here.
    """
    F = np.asarray(F, np.float32)
    hard = np.repeat(np.asarray(drive) >= 0.5, 5)[:len(F)]
    hard = np.pad(hard, (0, len(F) - len(hard)))
    lo, fl = np.maximum(F[:, 1], F[:, 2]), F[:, 5] + F[:, 6]
    if hard.sum() > 8 * FPS:
        low, hit = float(np.percentile(lo[hard], 80)), float(np.percentile(fl[hard], 95))
    else:  # a calm song without a hard part
        low, hit = float(np.percentile(lo, 98)), float(np.percentile(fl, 99.5))
    low, hit = max(low, LOW), max(hit, HIT)
    out, gap = [], int(1.5 * per * FPS)
    for i in np.flatnonzero((fl >= 0.9 * hit) & ~hard):
        if fl[i] < fl[max(0, i - 6):i + 7].max() or i > len(F) - 12:
            continue
        w = heavy(F, i, low, hit)
        if w and (not out or i / FPS - out[-1][0] > gap / FPS) and (len(out) < 4 or i / FPS - out[-4][0] > 16 * per):
            out.append((float(i / FPS), round(float(min(w, 1.3)), 2)))
    return out


def bridge(F, *lines):
    """A part that was not heard (or digital silence) is not calm: otherwise everything after it looks like a
    build-up.

    Such a gap of at least one second gets in every line the value from just before it, or at the start the value from
    just after it."""
    gap = ~np.asarray(F).any(1)[::5]
    out = [np.array(x, np.float32) for x in lines]
    i, n = 0, len(gap)
    while i < n:
        j = i
        while j < n and gap[j] == gap[i]:
            j += 1
        if gap[i] and j - i >= 10 and j - i < n:
            lo, hi = max(0, i - 10), min(n, j + 10)  # the lines are smeared out: the edges do not count either
            for x in out:
                w = x[max(0, lo - 20):lo] if lo > 5 else x[hi:hi + 20]
                if len(w):
                    x[lo:hi] = w.mean()
        i = j
    return out


def flow(F, a, drive):
    """The course of the song: how the tension grows towards each drop.

    Returns (tension 0..1 per 0.1 s, build-ups [(start, drop)], silences [(start, drop)], energy arc 0..1 per 0.1 s,
    calm [(start, end)])."""
    per = 60 / a["bpm"]
    raw, rate = bridge(F, tension_parts(F), attacks(F))
    n = len(raw)
    ten = 0.2 * raw
    vol = np.asarray(F[:, 0], np.float32)
    loudness = smooth(vol, FPS)[::5] / (np.percentile(vol, 95) + 1e-6)
    builds, stops, prev = [], [], 0.0
    ladder = steps.ladder(F, a["beats"])
    a["steps"] = ladder.tolist()
    a["flash"] = []  # per build-up: from when flashing fits
    for d in a["drops"]:
        e = min(int(d * 10), n - 1)
        r, bar = e - 1, 4 * per * 10
        while r > max(0, e - bar) and drive[min(r, len(drive) - 1)] >= 0.5:
            r -= 1  # the drive is already rising just before the drop: do not stop there
        loud = 0
        while r > prev * 10 and loud < bar:  # a short spike (a fill) still belongs to the calm
            loud = loud + 1 if drive[min(r, len(drive) - 1)] >= 0.5 else 0
            r -= 1
        room = d - max((r + loud) / 10, prev)  # how long it has been calm before this drop
        best = 16 if room >= 15 * per else min(8, max(4, int(room / per)))
        for k in (32, 48, 64):  # the longest lead-in that really rises; the last bar often already goes quiet
            if k * per > room + 4 * per or d - k * per < 0:
                break
            w = raw[int((d - k * per) * 10):max(int(e - bar), 1)]
            q, half = max(1, len(w) // 4), len(w) // 2
            if w[-q:].mean() > w[:q].mean() + 0.06 and w[half:].mean() > w[:half].mean() + 0.03:
                best = k
        # a long lead-in without drums: the tension jumps up and then stays until the drop
        lo = max(prev, d - min(room, 160 * per))
        w = smooth(raw[int(lo * 10):e], 20)
        if len(w) > 48 * per * 10:
            c = np.cumsum(w)
            q = np.arange(int(16 * per * 10), len(w) - int(32 * per * 10))
            step = (c[-1] - c[q]) / (len(w) - 1 - q) - c[q] / (q + 1)
            j = int(step.argmax())
            if step[j] > 0.18 and (d - lo - q[j] / 10) / per > best:
                best = min(128, round((d - lo - q[j] / 10) / per / 4) * 4)
        best, first = real_build(raw, rate, d, e, best, per)
        if (np.asarray(drive[:max(0, e - int(per * 10))]) >= 0.5).sum() < 30:
            first = max(first, intro_flash(raw, rate, d, first, per))
        push = surge(raw, rate, loudness, d, e, max(prev, d - min(room, 64 * per)), per)
        if push and push[0] > best:
            best, first = push[0], min(first, push[1])
        b = max(0.0, d - best * per)
        # if the hits speed up towards the drop, that is the build-up, even if the bass just keeps going
        trap = steps.plan(ladder, a["beats"], d, prev, drive)
        if trap:
            first, b = min(first, trap[0]), min(b, trap[1])
        a["flash"].append(float(max(first, b)))
        # silence just before the drop: the music falls away, so does the light
        i, stop = int(d * FPS), d - per
        w = vol[max(0, i - int(4 * per * FPS)):max(1, i - 2)]
        top = np.percentile(vol[max(0, i - int(8 * per * FPS)):max(1, i)], 80) + 1e-6
        m = len(w)
        while m > 0 and smooth(w, 5)[m - 1] < 0.4 * top:
            m -= 1
        if len(w) - m > 0.25 * per * FPS:
            stop = max(b, min(d - 0.5 * per, d - (len(w) - m + 2) / FPS))
        s0, s1 = int(b * 10), e
        if s1 > s0 + 2:
            x = np.linspace(0, 1, s1 - s0)
            rise = np.maximum.accumulate(raw[s0:s1])
            rise = (rise - rise[0]) / (rise[-1] - rise[0] + 1e-6)
            ten[s0:s1] = 0.2 + 0.8 * (0.55 * x + 0.45 * rise)
        builds.append((float(b), float(d)))
        stops.append((float(stop), float(d)))
        prev = d + 8 * per
    a["run"] = run_ups(F, a, drive, builds)
    a["boom"] = booms(F, drive, per)
    # the big arc of the song: intro builds up, after a drop it sinks a bit, the outro fades out
    arc = smooth(raw * (0.5 + 0.5 * np.interp(np.arange(n), np.arange(len(drive)), drive)),
            max(8, int(16 * per * 10)))
    arc = np.clip(arc / (np.percentile(arc, 95) + 1e-6), 0, 1)
    # calm continues until the build-up really starts
    calm = np.asarray(drive[:n]) < 0.5
    for b, _ in builds:
        calm[int(b * 10):int(_ * 10)] = False
    rest, i = [], 0
    while i < len(calm):
        j = i
        while j < len(calm) and calm[j] == calm[i]:
            j += 1
        if calm[i] and (j - i) / 10 >= 4 * per:
            rest.append((i / 10, j / 10))
        i = j
    return ten, builds, stops, arc, rest


def tonal_change(F):
    """How much the notes of the last 0.4 s differ from the 1.5 s before (0..1)."""
    if len(F) < 95:
        return 0.0
    a, b = F[-20:, 9:21].mean(0), F[-95:-20, 9:21].mean(0)
    a, b = a - a.mean(), b - b.mean()
    q = np.linalg.norm(a) * np.linalg.norm(b)
    return clamp(1 - a @ b / q, 0, 1) if q > 1e-9 else 0.0
