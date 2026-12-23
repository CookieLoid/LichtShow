"""Valse climaxen: de muziek klimt lang naar een top, en net als je de drop verwacht valt alles weg.

Zo'n klim hoeft geen extra slagen te hebben: vaak is het enkel ruis of een filter dat steeds verder opengaat. Wie het nummer kent, weet
dat de drop pas later komt. Het licht bouwt dan gewoon mee op, dooft op de top samen met de muziek en bewaart alles voor de echte drop."""
import numpy as np

FPS = 50


def box(x, n):
    n = max(1, int(n))
    c = np.cumsum(np.concatenate([[0.0], np.pad(np.asarray(x, float), (n // 2, n - 1 - n // 2), mode="edge")]))
    return (c[n:] - c[:-n]) / n


def lines(F, raw, per):
    """Vier lijnen per 0,1 s, tegenover de rest van het nummer: volume, bas, lucht (ruis en hoge tonen) en spanning."""
    F = np.asarray(F, np.float32)
    n = 4 * per * FPS
    vol = box(F[:, 0], FPS)[::5] / (np.percentile(F[:, 0], 95) + 1e-6)
    bas = box(F[:, 1], FPS)[::5] / (np.percentile(F[:, 1], 95) + 1e-6)
    air = box(F[:, 4], n)[::5] / (np.percentile(box(F[:, 4], n)[::5], 98) + 1e-6)
    m = min(len(vol), len(raw))
    return vol[:m], bas[:m], air[:m], box(raw, n / 5)[:m]


def climb(x, top, low, per, give=0.12):
    """Vanaf waar klimt x onafgebroken naar x[top]? Kleine terugvallen (hoogstens `give`) tellen niet."""
    i, best, peak = top, top, x[top]
    while i > low:
        i -= 1
        if x[i] < x[best]:
            best = i
        if x[i] > x[best] + give or x[i] > peak + 0.04:
            break
    return best


def find(F, a, drive, raw, rise=0.3):
    """[(begin, top, einde, echte drop of None)] in seconden."""
    per = 60 / a["bpm"]
    beat = 10 * per
    vol, bas, air, ten = lines(F, raw, per)
    n = min(len(vol), len(drive))
    hard = np.asarray(drive[:n]) >= 0.5
    out, i = [], 0
    while i < n:
        if hard[i]:
            i += 1
            continue
        j = i
        while j < n and (not hard[j] or not hard[j:j + int(4 * beat)].mean() > 0.8):
            j += 1
        d = next((d for d in a["drops"] if abs(d * 10 - j) < 4 * beat), None)
        e = int(d * 10) if d is not None else j
        if e - i > 16 * beat:
            best = None
            for x in (air, 0.5 * (air + ten)):
                for t in range(i + int(14 * beat), min(e, n) - int(3 * beat)):
                    if x[t] < x[max(i, t - int(2 * beat)):t + int(2 * beat)].max() or x[t] < 0.35:
                        continue
                    u = t                               # de top kan even blijven hangen: hij eindigt waar het geluid echt wegzakt
                    while u + 1 < min(e, t + 12 * beat) and x[u + 1] > x[t] - 0.15:
                        u += 1
                    k = slice(u + int(2 * beat), min(u + int(6 * beat), e))
                    if k.stop - k.start < 3 or x[t] - x[k].mean() < 0.25:
                        continue
                    was = vol[max(0, t - int(4 * beat)):u + 1].mean()
                    if vol[k].mean() > 0.72 * was:
                        continue
                    s = climb(x, t, i, per)
                    if x[t] - x[s] < rise or t - s < 14 * beat:
                        continue
                    if best is None or x[t] - x[s] > best[0]:
                        best = (x[t] - x[s], s, u, was)
            if best:
                _, s, u, was = best
                last = box(F[:, 0], 10)[::5][:n] / (np.percentile(F[:, 0], 95) + 1e-6)      # waar precies valt het weg?
                w = np.flatnonzero(last[u:min(u + int(5 * beat), e)] < 0.72 * was)
                u += int(w[0]) if len(w) else 0
                h, stay = u + int(beat), int(3 * beat)
                while h < e and not (vol[h] > 0.8 * was and vol[h:min(h + stay, n)].mean() > 0.8 * was):
                    h += 1
                out.append((s / 10, u / 10, h / 10, d))
        i = max(j, i + 1)
    return out


def plan(F, a, drive, raw, builds):
    """Wat het licht met elke valse top doet: [dict(s, first, top, end, again, d)].

    s..top meebouwen (flitsen vanaf `first`), top..end inhouden, en vanaf `again` de laatste aanloop naar de echte drop `d`."""
    per, out = 60 / a["bpm"], []
    ten = box(raw, 10)
    for s, top, h, d in find(F, a, drive, raw):
        near = d is not None and d - top <= 64 * per
        for b, e in builds:             # begon de gewone opbouw al wat eerder, dan is het een en dezelfde
            if near and e == d and s - 32 * per <= b < s:
                s = b
        end = min(h, d) if near else min(h, top + 8 * per)
        if near and end < d and d - end < 6 * per:
            end = d
        again = end
        if near and end == d and d - top > 8 * per:
            i, j, m = (int(10 * q) for q in (top + per, d - 4 * per, d - per))
            if ten[j:m].mean() > ten[i:j].mean() + 0.08:       # de muziek zelf gaat nog een laatste keer omhoog
                again = d - 4 * per
        out.append(dict(s=s, first=max(s + 0.35 * (top - s), top - 32 * per), top=top, end=end, again=again, d=d if near else None))
    return out
