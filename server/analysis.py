"""Muziekanalyse: live (frame per frame) en vooraf (heel nummer)."""
import os

import numpy as np

from hits import Ear
from journey import Trail
import ahead
import brain
import steps
import tease
import klap
import tones

SR, HOP, WIN, FPS = 22050, 441, 1024, 50
# 24 smalle banden, samengevat in vier groepen: bas, laag-midden, midden, hoog
EDGES = np.geomspace(30, 10000, 25)
GROUPS = [slice(0, 7), slice(7, 12), slice(12, 18), slice(18, 24)]
# Kolommen van een feature-rij: 0 = volume, 1-4 = niveau per groep, 5-8 = aanslag (flux) per groep,
# 9-20 = sterkte van de 12 tonen (chroma), om herhalende maten uit elkaar te houden
NF = 21
ONSET_W = np.array([7, 5, 6, 6]) / 24


class Extractor:
    """Zet PCM (float, mono, 22050 Hz) om in 50 feature-rijen per seconde."""

    def __init__(self):
        self.buf = np.zeros(WIN - HOP, np.float32)
        self.win = np.hanning(WIN).astype(np.float32)
        f = np.fft.rfftfreq(WIN, 1 / SR)
        self.M = np.zeros((24, len(f)), np.float32)
        for i, (a, b) in enumerate(zip(EDGES[:-1], EDGES[1:])):
            k = np.where((f >= a) & (f < b))[0]
            k = k if len(k) else [np.abs(f - (a * b) ** 0.5).argmin()]
            self.M[i, k] = 1 / len(k)
        # Elke band heeft een eigen volumeregeling: zo werkt de analyse ook met weinig bas of via een microfoon
        self.bref, self.gref = np.zeros(24), np.zeros(4)
        self.prev = []
        ton = np.where((f >= 180) & (f < 2200))[0]
        self.chroma = np.zeros((12, len(f)), np.float32)
        self.chroma[np.round(12 * np.log2(f[ton] / 440)).astype(int) % 12, ton] = 1
        self.ref = 1e-3  # automatische volumeregeling, zodat microfoon en pc-geluid vergelijkbaar zijn

    def feed(self, x):
        self.buf = np.concatenate([self.buf, np.asarray(x, np.float32)])
        rows = []
        while len(self.buf) >= WIN:
            w = self.buf[:WIN]
            self.buf = self.buf[HOP:]
            mag = np.abs(np.fft.rfft(w * self.win))
            rms = float(np.sqrt(np.mean(w * w)))
            b = np.sqrt(self.M @ (mag * mag))
            self.ref = max(self.ref * 0.9995, float(b.max()), 1e-2)
            self.bref = np.maximum(self.bref * 0.9985, b)
            g = np.array([np.sqrt(np.mean(b[q] ** 2)) for q in GROUPS])
            self.gref = np.maximum(self.gref * 0.9998, g)
            lv = g / np.maximum(self.gref, self.ref * 0.004)
            lg = np.log1p(20 * b / np.maximum(self.bref, self.ref * 0.004))
            d = np.maximum(lg - self.prev[0], 0) / 2 if len(self.prev) == 2 else np.zeros(24)
            self.prev = (self.prev + [lg])[-2:]
            rows.append(np.concatenate([[rms], lv, [d[q].mean() for q in GROUPS],
                                        np.log1p(self.chroma @ mag * 5 / self.ref)]))
        return np.array(rows, np.float32).reshape(-1, NF)


def smooth(x, n):
    n = max(1, int(n))
    c = np.cumsum(np.concatenate([[0.0], x]))
    i = np.arange(len(x))
    lo, hi = np.maximum(i - n // 2, 0), np.minimum(i + (n + 1) // 2, len(x))
    return (c[hi] - c[lo]) / np.maximum(hi - lo, 1)


def onset(F):
    return F[:, 5:9] @ ONSET_W


LONG = 30  # seconden


def tempo(F, near=None):
    """Geeft (periode in frames, duidelijkheid van de puls 0..1, traag?). `near` = huidige periode."""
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
    # de band met het duidelijkste ritme weegt het zwaarst: zang of ruis in de andere banden telt dan amper mee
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
    q = p * 2 / 3  # drum & bass en hard techno lijken soms op 2/3 van het echte tempo
    if 60 * FPS / q <= 185 and at(4 * q) + at(8 * q) > at(2 * p) + at(4 * p):
        near_q = lags[np.abs(lags / q - 1) < 0.03]
        p = float(near_q[at(4 * near_q).argmax()])
    slow = bool(at(p) < 0.6 * at(2 * p))
    clar = float(np.clip(max(at(p), at(2 * p), at(4 * p)), 0, 1))
    for k in (4, 8):  # verfijnen op veelvouden: veel preciezer dan een frame van 20 ms
        if p * k < n * 0.6:
            c = np.arange(p * k - 1.5, p * k + 1.5, 0.05)
            p = float(c[at(c).argmax()] / k)
    return p, clar, slow


# zo energiek (0..1, op gehoor) klinkt muziek die echt boven 185 bpm zit; pop met een kick op elke achtste blijft
# eronder
HEAVY = 0.7
FAST = 115      # tot zover (bpm) kan het gevonden tempo de helft van het echte zijn


def twice(F, p):
    """Slaat er tussen elke twee tellen nog een even zware kick in, zoals in hardcore van 200 bpm? Vanaf 1 zeker, onder 0,4 zeker niet.
    Een loopje van achtste noten telt niet: dat hoor je wel in de aanslagen, maar niet even hard in de bas."""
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
    """Tikt het raster dubbel zo snel als je zou meetikken? In een rustige rock- of popbeat valt de kick dan maar om de vier tellen
    (op 1, met de snare op 3) en juist niet om de twee, zoals in echt snelle muziek. Enkel voor het tempo dat je te zien krijgt."""
    i = np.asarray(beats, float).round().astype(int)
    i = i[(i > 10 * FPS) & (i < len(F) - 3 * FPS)]
    if 60 * FPS / p < 138 or len(i) < 64:
        return False
    k = np.max([F[i + d, 5] for d in range(-2, 3)], axis=0) / (np.percentile(F[:, 5], 97) + 0.05)
    k = k - k.mean()
    two, four = (float((k[n:] * k[:-n]).mean() / ((k * k).mean() + 1e-6)) for n in (2, 4))
    return four > 0.35 and four - two > 0.3 and two < 0.15


def fast(F, p):
    """Hetzelfde voor een heel nummer: geldt het in genoeg stukken waar de bas speelt?"""
    if 60 * FPS / p > FAST:
        return False
    w, ref = 12 * FPS, np.percentile(F[:, 1], 90) + 1e-9
    v = [twice(F[a:a + w], p) for a in range(0, max(1, len(F) - w + 1), w // 2) if F[a:a + w, 1].mean() > 0.35 * ref]
    return sum(q > 0.7 for q in v) > max(1, 0.25 * len(v))


def click(F):
    """Hoe sterk hier een tel lijkt te vallen. Een kick is eerst een klik in de midden- en hoge tonen; de bas zwelt pas daarna aan.

    In hardstyle en hardcore is dat 60 tot 90 ms later, of zelfs een halve tel (reverse bass). Op de bas mikken legt de tel dus te laat."""
    x = np.maximum(F[:, 5:9] - np.median(F[:, 5:9], 0), 0)
    x = np.minimum(x / (np.percentile(x, 97, axis=0) + 0.05), 1.3)
    bas = x[:, 0].copy()
    for q in range(1, 5):
        bas[:-q] = np.maximum(bas[:-q], x[q:, 0])
    return x @ np.array([0.2, 0.6, 1, 0.2]) + 0.4 * bas * np.minimum(x[:, 1:].sum(1), 1)


def comb(on, p, steps=32):
    """Gemiddelde sterkte op elke mogelijke fase van een vast raster met periode p."""
    k = np.arange(max(int(len(on) / p) - 1, 1))
    ph = np.arange(steps) * p / steps
    return ph, np.interp(ph[:, None] + k[None] * p, np.arange(len(on)), on).mean(1)


LAG = 0.8  # beeldjes tussen een aanslag en de piek ervan in de kenmerken


_ph = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase.npz")
PHASE = {k: v.astype(np.float64) for k, v in np.load(_ph).items()} if os.path.exists(_ph) else None
MEM, TURN, NUDGE = 0.983, 0.4, 0.5
BINS, SLOW = 16, 32.6       # langer dan dit (trager dan 92 per minuut): dan luistert het oordeel naar halve tellen


def lines(F):
    """Aanslagen en volume per band, elk tegenover dit stuk zelf."""
    fl = np.maximum(F[:, 5:9] - np.median(F[:, 5:9], 0), 0)
    lv = F[:, 1:5]
    return np.concatenate([np.minimum(fl / (np.percentile(fl, 97, axis=0) + 0.05), 1.3),
            (lv - lv.mean(0)) / (lv.std(0) + 0.05)],
            1)


def vote(F, last, p):
    """Waar valt de tel? Geeft per zestiende van een tel hoe aannemelijk het is dat ze daar ligt, gerekend vanaf `last` (een beeldnummer in F).
    Geleerd uit de met de hand gezette tellen van ruim honderd dj-nummers: hoe kick, clap, hihat en bas rond een echte tel liggen."""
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
    """Elektronische muziek loopt op een vast raster. Zoekt dat over het hele nummer samen: (periode, fase), of None als het tempo zweeft."""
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
    # producers werken met hele tempo's: past zo'n tempo bijna even goed op het hele nummer, dan is het dat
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
    # tel of tegentel? Bij twijfel is het die waarop het bestand begint, want een nummer start meestal op een tel
    begin = lambda q: 0.12 * v.max() * (min(ph[q], p - ph[q]) < 3.5)
    half = (i + 32) % 64
    if v[half] + begin(half) > v[i] + begin(i):
        i = half
    phase, off, q, z = float(ph[i]), [], p / 2 if p > SLOW else p, []
    for s in range(0, n - w, w // 2) if PHASE else ():
        S = F[s:s + w]
        if S[:, 0].mean() > 0.02:
            z.append(np.maximum(vote(S, phase - s + np.floor((w - 1 - phase + s) / q) * q, q), -6))
    if len(z) > 3:        # het geleerde oordeel over het hele nummer: soms ligt de zwaarste slag net tussen de tellen
        z = np.mean(z, 0)
        b = int(z.argmax())
        if z[b] - max(z[0], z[1], z[-1]) > 0.8:
            goal = (phase + b * q / BINS) % p
            near = np.abs((ph - goal + p / 2) % p - p / 2) < 0.08 * p
            phase = float(ph[near][v[near].argmax()])
    for s in range(0, n - w, w // 2):  # volgen de losse stukken dit raster ook?
        if on[s:s + w].std() < 0.05:
            continue
        a, b = comb(on[s:s + w], p)
        off.append(((s + a[b.argmax()] - phase) / p * 2 + 0.5) % 1 - 0.5)
    if len(off) < 4 or np.mean(np.abs(off) < 0.26) < 0.6:
        return None
    return p, phase


def fit_phase(on, p):
    """Beste beatfase: frame-index van de laatste beat."""
    n = len(on)
    k = np.arange(int(n / p) - 1)
    ph = np.arange(0, p, 0.25)
    t = (n - 1) - ph[:, None] - k[None, :] * p
    s = (np.interp(t, np.arange(n), on) * 0.95 ** k).sum(1)
    return (n - 1) - float(ph[s.argmax()])


def lock(F, p, pred=None, trust=0.12):
    """Periode en laatste beat samen, op de 8 s in F. `pred` = waar de beat volgens het huidige raster ligt.
"""
    n = len(F)
    on = smooth(click(F), 3)
    k = np.arange(int(n / p) - 1)
    ph = np.arange(0, p, 0.5)
    pers = p * np.linspace(0.988, 1.012, 13)
    t = (n - 1) - ph[None, :, None] - k[None, None, :] * pers[:, None, None]
    s = (np.interp(t, np.arange(n), on) * 0.96 ** k).sum(2)
    s /= s.max() + 1e-9
    if pred is not None:  # bij twijfel blijft de beat waar hij was
        d = (n - 1 - ph - pred + p / 2) % p - p / 2
        s = s + trust * np.exp(-0.5 * (d / (0.06 * p)) ** 2)
    i, j = np.unravel_index(s.argmax(), s.shape)
    return float(pers[i]), (n - 1) - float(ph[j])


def club_score(F, p, clarity, slow=False):
    """0 = rustig/ambient, 1 = nachtclub. IJkpunten komen van echte nummers per genre."""
    busy = np.clip((onset(F).mean() - 0.05) / 0.04, 0, 1)
    pulse = np.clip((clarity - 0.15) / 0.25, 0, 1)
    fast = np.clip((60 * FPS / p - 108) / 14, 0, 1)
    return float(busy * pulse * (0.6 + 0.4 * fast) * (0.75 if slow else 1))


def track_beats(on, p):
    """Beattracking met dynamisch programmeren (Ellis)."""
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


def analyse_track(F):
    """Volledige analyse van een nummer. Geeft een dict met tijden in seconden."""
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
    # clubscore per blok van 8 s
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
                # precies moment: eerste sterke bas-aanslag rond het einde van de stille basperiode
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
        # na een drop blijft het hard; een losse zware toon in een stille intro is er geen
        hard = drive_curve(F) if drops else None
        echt = [d for d in drops if hard[int(d * 10):int(d * 10) + 60].mean() > 0.15]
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


def roll_drops(F, p, drops):
    """Drops na een roffel die versnelt terwijl de bas gewoon doorloopt, zoals vaak in drum and bass: de slagen volgen elkaar steeds vlugger op, de
    roffel stopt, en dan komt de bas er voluit in."""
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
        # precies moment: de eerste zware slag waarna de bas voluit blijft
        full = 0.8 * F[d + bar // 2:d + 2 * bar, 1].mean()
        w = [q
                for q in range(max(0, d - bar // 2), d + bar) if F[q:q + 2, 5].max() > 0.3
                and F[q:q + bar // 2, 1].mean() > full]
        out.append((w[0] if w else d) / FPS)
    return out


def hard_starts(F, p, drops):
    """Drops waarbij de bas vooraf niet wegviel: na een lang rustig stuk slaat de muziek plots en blijvend hard toe."""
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
        # precies moment: de eerste harde slag waarna het volume hoog blijft
        w = range(max(0, k - FPS), min(len(F) - FPS, k + 2 * FPS))
        top = vol[k + FPS:k + 5 * FPS].mean()
        hit = [q for q in w if F[q, 5] > 0.5 * kick and F[q:q + FPS, 0].mean() > 0.75 * top]
        out.append((hit[0] if hit else k) / FPS)
    return out + [d for d in first_power(F, on, per) if all(abs(d - q) >= 16 * per for q in [*drops, *out])]


def first_power(F, on, per):
    """Waar een nummer na een lange kalme aanloop voor het eerst op volle kracht gaat. Er mag al een beat lopen: wat telt, is dat volume en
    bas daar samen opspringen naar een peil dat er al die tijd niet was, en er blijven. `on`: hard of niet, per 0,1 s."""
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
        if ok and (best is None or now[0] / max(was[0], low) > best[0]):      # voor de klap kan het doodstil zijn
            best = (now[0] / max(was[0], low), i, after[0])
        elif best and i - best[1] > 16 * beat:
            (_, i, top), best = best, None
            w, kick = range(max(0, 5 * i - FPS), 5 * i + FPS), np.percentile(F[:, 5], 95)
            hit = [q for q in w if F[q, 5] > 0.5 * kick and F[q:q + FPS, 0].mean() > 0.85 * top]
            out.append((hit[0] if hit else 5 * i) / FPS)
    return out


def full(F, drive, per):
    """Even luid en evenveel bas als in de harde delen, en de kick slaat ook in: dat is hard, ook al steken de losse slagen in een dichte mix
    of boven een doorlopende bas minder uit."""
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



def align_view(F):
    """Aanslagen plus de relatieve, licht gladgestreken toonsterktes."""
    G = np.array(F[:, 5:NF], float)
    c = G[:, 4:] - G[:, 4:].mean(1, keepdims=True)
    G[:, 4:] = np.stack([smooth(x, 5) for x in c.T], 1)
    return G


def align(live, stored, lo=None, hi=None):
    """Zoekt waar het live fragment in het opgeslagen nummer past.

    Geeft (startframe, score, score van het beste andere punt)."""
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


def punch(W, level):
    """Hoe hard de beats nu inslaan, 0..1. W: (..., frames, 4) aanslagen per band; level: volume tegenover luide stukken.

    Geijkt op een clubnummer (drop 0,7-0,95, rustig stuk 0,35-0,5) en op fragmenten uit twaalf genres."""
    top = np.sort(W, axis=-2)[..., -max(2, W.shape[-2] // 10):, :].mean(-2)
    s = (top - np.median(W, axis=-2)) @ np.array([1, 0.5, 0.5, 0.25]) * (0.4 + 0.6 * np.minimum(1, level / 0.75))
    return np.clip((s - 0.42) / 0.26, 0, 1)


def bass_gate(r):
    """Zonder kick en bas is het geen hard stuk, ook al tikken er claps en hihats. r: basvolume tegenover de luide stukken."""
    return np.clip((r - 0.4) / 0.25, 0, 1)


def drive_curve(F, half=30):
    """Drive per 0,1 s voor een heel nummer. Het venster kijkt ook vooruit, dus overgangen vallen precies."""
    F = np.asarray(F, np.float32)
    P = np.pad(F[:, 5:9], ((half, half), (0, 0)))
    W = np.lib.stride_tricks.sliding_window_view(P, 2 * half, axis=0)[:len(F):5].transpose(0, 2, 1)
    lv = smooth(F[:, 0], 2 * half)[::5] / (np.percentile(F[:, 0], 90) + 1e-6)
    x = punch(W, lv[:len(W)])
    b = np.lib.stride_tricks.sliding_window_view(np.pad(F[:, 1], (half, half)), 2 * half)[:len(F):5]
    x = np.minimum(x, bass_gate(np.percentile(b, 88, axis=1)[:len(x)] / (np.percentile(F[:, 1], 95) + 1e-6)))
    out, on = np.empty(len(x)), False
    for i, v in enumerate(x):  # hysterese: niet heen en weer springen
        on = v > (0.25 if on else 0.6)
        out[i] = max(v, 0.6) if on else min(v, 0.3)
    return out


def middle(F, k0=None, half=50, refs=None):
    """0..1 per 0,1 s: loopt er een beat door die minder hard inslaat dan de rest? De bas en het volume zitten dan nog op driekwart, zoals in
    een zachtere drop of een rollend tussenstuk. Zo'n stuk is geen rust."""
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
    """`middle` voor een heel nummer, als aan of uit: gaten en opflakkeringen korter dan vier seconden tellen niet."""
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
    """Wat spanning maakt, per 0,1 s en tegenover de rest van het nummer: volume, aantal aanslagen en hoge tonen."""
    F = np.asarray(F, np.float32)
    on = F[:, 6:9] / (np.percentile(F[:, 6:9], 97, axis=0) + 0.05)
    x = np.stack([smooth(F[:, 0], FPS), smooth(np.minimum(on, 1).sum(1), 2 * FPS), smooth(F[:, 3] + F[:, 4], FPS)],
            1)[::5]
    lo, hi = np.percentile(x, 8, axis=0), np.percentile(x, 92, axis=0)
    return np.clip((x - lo) / (hi - lo + 1e-6), 0, 1) @ np.array([0.3, 0.4, 0.3])


LOW, HIT = 0.30, 0.60  # zo zwaar moet een losse klap minstens zijn, hoe stil de rest van het nummer ook is
DENSE = 6.0      # aanslagen per seconde waarbij muziek zonder bas toch doorstuwt


def attacks(F):
    """Hoeveel duidelijke aanslagen per seconde, per 0,1 s over ongeveer twee seconden."""
    F = np.asarray(F, np.float32)
    d = np.minimum(F[:, 6:9] / (np.percentile(F[:, 6:9], 97, axis=0) + 0.05), 1).sum(1)
    hit = np.zeros(len(d), np.float32)
    hit[1:-1] = (d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:]) & (d[1:-1] > 0.6)
    return smooth(hit, 2 * FPS)[::5] * FPS


def pace_of(rate, vol, low=3.5):
    """Tempo van de muziek los van de kick, 0..1: een stuk zonder bas kan stil zijn, maar ook gewoon doorgaan.
    rate: aanslagen per seconde; vol: volume tegenover het luidste deel."""
    return np.clip((rate - low) / 3, 0, 1) * np.clip((vol - 0.12) / 0.28, 0, 1)


def pace_curve(F, low=3.5):
    vol = smooth(np.asarray(F[:, 0], np.float32), 2 * FPS)[::5] / (np.percentile(F[:, 0], 95) + 1e-6)
    return pace_of(attacks(F), vol, low)


def real_build(raw, rate, d, e, best, per):
    """Hoeveel tellen voor de drop de opbouw echt begint, en vanaf welk moment het licht mag flitsen.

    Luider dan een stille intro is nog geen opbouw: een lange aanloop telt alleen als de muziek doorstuwt met snelle
    slagen, of blijft klimmen zonder terug te zakken."""
    bar = max(3, int(4 * per * 10))
    line = smooth(raw, bar)
    # hoe lang druk zijn alleen al een opbouw mag heten, in tellen: geleidelijk, zodat een klein verschil in geluid
    # (je eigen
    # bestand of Spotify) nooit het verschil maakt tussen drie en dertig seconden flitsen
    busy = float(rate[max(0, int((d - 32 * per) * 10)):max(e, 2)].mean())
    most = 4 * round(2 * 16 ** float(np.clip((busy - DENSE) / 2.5, 0, 1)))
    for k in [k for k in (best, 96, 64, 48, 32, 16, 8) if k <= best]:
        s = max(0, int((d - k * per) * 10))
        w, q = line[s:max(e, s + 2)], rate[s:max(e, s + 2)]
        climbs = w[-1] - w[0] > 0.12 and (np.maximum.accumulate(w) - w).max() < 0.12
        if k <= 8:
            break
        if climbs:                      # hoe meer het stijgt, hoe langer de opbouw mag heten
            k = min(k, max(most, 4 * round(2 * 16 ** float(np.clip((w[-1] - w[0] - 0.1) / 0.2, 0, 1)))))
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
    # wat eenmaal flitst, moet ook blijven stijgen of stuwen
    go = [g for g in go if ((up[g:] > 0.35) | (q[g:] >= DENSE)).mean() > 0.85]
    first = (s + go[0]) / 10 if len(go) else d
    return k, min(first, d - min(k, 8) * per)


def surge(raw, rate, loud, d, e, lo, per):
    """Een opbouw met een adem erna: de muziek wordt samen luider en sneller tot een top, en houdt zich dan hooguit vier maten in voor de
    drop. Geeft (tellen voor de drop, vanaf wanneer flitsen past), of None. raw: spanning; rate: slagen per seconde; loud: volume 0..1."""
    a, beat = max(0, int(lo * 10)), per * 10
    line = smooth(raw, max(3, int(4 * beat)))[a:e]
    if len(line) < 24 * beat:
        return None
    back = int(20 * beat)                  # vier maten, en een maat speling voor het gladstrijken
    top = len(line) - back + int(line[-back:].argmax())
    i = int(line[:top].argmin()) if top > 0 else 0
    w, n = line[i:top + 1], top - i
    if n < 14 * beat or w[-1] - w[0] < 0.24 or (np.maximum.accumulate(w) - w).max() > 0.1:
        return None
    q = max(2, n // 4)
    r = rate[a + i:a + top + 1]
    if r[-q:].mean() < 1.2 * r[:q].mean() or r[-q:].mean() < DENSE + 1 or loud[a + top - q:a + top + 1].mean() < 0.4:
        return None                         # enkel luider of enkel sneller is geen opbouw, en een stil stuk ook niet
    half = i + int(np.flatnonzero(w - w[0] > 0.45 * (w[-1] - w[0]))[0])
    k = 4 * round((d - (a + i) / 10) / per / 4)
    return k, max((a + half) / 10, d - 32 * per)      # langer dan acht maten na elkaar flitsen is te veel


def intro_flash(raw, rate, d, first, per):
    """In een intro was er nog niets hards om mee te vergelijken, en druk zingen lijkt dan al snel op een opbouw. Langer dan
    acht tellen flitsen mag er dus alleen als de aanslagen of de spanning echt toenemen, en dan nog hoogstens zestien, vanaf
    waar het meeste van die spanning er is. Tot dan groeit enkel de gloed."""
    last = d - 8 * per
    i, e = int(first * 10), int((d - per) * 10)
    if first >= last or e - i < 6:
        return first
    m = max(0, i - int(16 * per * 10))
    if i - m < 10:                  # het nummer begint meteen zo: vergelijk het stuk met zichzelf
        m, i = i, i + (e - i) // 3
    half = (i + e) // 2
    up = rate[half:e].mean() > 1.2 * rate[m:i].mean() + 0.3 or raw[half:e].mean() > raw[m:i].mean() + 0.12
    if not up:
        return last
    x = smooth(raw[i:e], 5)
    low = np.flatnonzero(x < 0.6 * x.max())
    return max(first, min(last, max(d - 16 * per, (i + (low[-1] + 1 if len(low) else 0)) / 10)))


def bass_line(F, drive):
    """Basvolume per 0,1 s, tegenover de harde stukken van hetzelfde nummer (1 = zoals in een hard stuk)."""
    b = smooth(np.asarray(F[:, 1], np.float32), FPS)[::5][:len(drive)]
    hard = np.asarray(drive[:len(b)]) >= 0.6
    return b / ((np.median(b[hard]) if hard.sum() > 30 else np.percentile(b, 90)) + 1e-6)


def edges(F, drive, per):
    """Laat hard en rustig precies wisselen op de laatste en de eerste echte slag. De meting zelf kijkt een halve seconde rond,
    waardoor harde stukken aan beide kanten uitlopen: het licht zou dan te laat rustig worden.

    Muziek die veel stiller is dan de rest van het nummer is nooit hard, en een losse klap midden in de rust ook niet."""
    out, n = np.array(drive, float), len(drive)
    F = np.asarray(F, float)
    loud = smooth(F[:, 0], 75)[::5][:n]
    top = np.percentile(F[:, 0], 90) + 1e-6
    out[:len(loud)] = np.where(loud < 0.33 * top, np.minimum(out[:len(loud)], 0.3), out[:len(loud)])
    b, hit = np.maximum(F[:, 1], F[:, 2]), F[:, 5] + F[:, 6]
    on = out >= 0.5
    for i in np.flatnonzero(on[1:] != on[:-1]) + 1:
        k = 5 * i
        if on[i - 1]:                                 # hard -> rustig: tot net na de laatste zware slag
            pre = slice(max(0, k - 125), max(1, k - 25))
            lvl, h = np.percentile(b[pre], 80), np.percentile(hit[pre], 97)
            w = slice(max(0, k - 50), k)
            if lvl < 0.25 or k < 60:
                continue
            # een stem zonder bas is geen slag
            last = np.flatnonzero((b[w] >= 0.6 * lvl) | (hit[w] >= 0.6 * h) & (b[w] >= 0.4 * lvl))
            e = (w.start + (last[-1] if len(last) else 0)) // 5 + 1
            out[min(e, i):i] = np.minimum(out[min(e, i):i], 0.3)
        else:                                         # rustig -> hard: pas vanaf de eerste zware slag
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
    # een eiland met slagen over hoogstens twee tellen, en rust ervoor en lang erna
    while i < n:
        j = i
        while j < n and on[j] == on[i]:
            j += 1
        if (on[i] and i > 0 and (j - i) / 10 < 2.2 * per + 1.3 and not on[max(0, i - int(20 * per)):i].any()
                and not on[j:j + int(80 * per)].any()):
            # de meting smeert een klap uit over ruim een seconde: tel de slagen zelf
            s = b[5 * i:5 * j]
            s = np.flatnonzero(s >= 0.6 * s.max())
            if len(s) == 0 or (s[-1] - s[0]) / 50 < 2.2 * per:
                out[i:j] = np.minimum(out[i:j], 0.3)
        i = j
    return out


def settle(F, a, drive):
    """Een kort hard eilandje in een rustig stuk telt alleen als er ook bas onder zit. Anders is het een stem of een roffel
    die even opspringt: daar hoort het licht niet voor te gaan flitsen."""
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
    """Per drop: vanaf waar het licht al mag toegroeien. Is de bas al langer weg, dan voelt dat hele stuk als aanloop, ook als
    pas de laatste maten echt opbouwen."""
    per, b, out, prev = 60 / a["bpm"], bass_line(F, drive), [], 0.0
    for (s, d), first in zip(builds, a["flash"]):
        k = e = max(0, min(int(d * 10), len(b)) - 3)
        gap = 0
        # een losse bastoon van minder dan een maat onderbreekt de aanloop niet
        while k > prev * 10 and gap < 40 * per:
            # wat bas zonder beat eronder is ook aanloop
            gap = 0 if b[k] < 0.4 or b[k] < 0.7 and drive[min(k, len(drive) - 1)] < 0.4 else gap + 1
            e = k if gap == 0 else e
            k -= 1
        beats = 4 * int(min(32, (d - e / 10) / per + 1) // 4)
        # flitsen komen nooit uit het niets: na een rustig stuk groeit het licht eerst vier maten lang
        j = m = max(0, min(int(first * 10), len(drive)) - 1)
        while j > max(prev, first - 16 * per) * 10 and (drive[j] < 0.5 or m - j < 6):
            j -= 1
        lead = (j + (6 if drive[j] >= 0.5 else 0)) / 10
        out.append(float(min(s, max(prev, d - beats * per), max(prev, lead) if first - lead > 4 * per else s)))
        prev = d + 8 * per
    return out


def heavy(F, i, low, hit, after=10):
    """Is frame i een zware klap die ver boven zijn omgeving uitsteekt? Geeft het gewicht (ongeveer 1 = een kick uit het harde deel).

    `low` en `hit` zijn hoe zwaar de bas en de aanslag in het harde deel van dit nummer zijn."""
    if F[i, 5] + F[i, 6] < 0.9 * hit or i < 60:
        return 0.0
    b = np.maximum(F[i - 60:i + after, 1], F[i - 60:i + after, 2])
    x = float(b[60:].mean())
    return x / low if x > 0.62 * low and x > 2.2 * float(b[:57].mean()) else 0.0


def booms(F, drive, per):
    """Losse zware klappen in de rustige stukken: [(tijd, gewicht)]. Een kick die blijft doorlopen is een beat en hoort hier niet bij."""
    F = np.asarray(F, np.float32)
    hard = np.repeat(np.asarray(drive) >= 0.5, 5)[:len(F)]
    hard = np.pad(hard, (0, len(F) - len(hard)))
    lo, fl = np.maximum(F[:, 1], F[:, 2]), F[:, 5] + F[:, 6]
    if hard.sum() > 8 * FPS:
        low, hit = float(np.percentile(lo[hard], 80)), float(np.percentile(fl[hard], 95))
    else:                                       # een rustig nummer zonder hard deel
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
    """Een stuk dat niet gehoord werd (of digitale stilte) is geen rust: anders lijkt alles erna een opbouw.

    Zo'n gat van minstens een seconde krijgt in elke lijn de waarde van net ervoor, of aan het begin die van net erna."""
    gap = ~np.asarray(F).any(1)[::5]
    out = [np.array(x, np.float32) for x in lines]
    i, n = 0, len(gap)
    while i < n:
        j = i
        while j < n and gap[j] == gap[i]:
            j += 1
        if gap[i] and j - i >= 10 and j - i < n:
            lo, hi = max(0, i - 10), min(n, j + 10)     # de lijnen zijn uitgesmeerd: de randen tellen ook niet mee
            for x in out:
                w = x[max(0, lo - 20):lo] if lo > 5 else x[hi:hi + 20]
                if len(w):
                    x[lo:hi] = w.mean()
        i = j
    return out


def flow(F, a, drive):
    """Het verloop van het nummer: hoe de spanning naar elke drop toe groeit.

    Geeft (spanning 0..1 per 0,1 s, opbouwen [(begin, drop)], stiltes [(begin, drop)], energieboog 0..1 per 0,1 s,
    rust [(begin, einde)])."""
    per = 60 / a["bpm"]
    raw, rate = bridge(F, tension_parts(F), attacks(F))
    n = len(raw)
    ten = 0.2 * raw
    vol = np.asarray(F[:, 0], np.float32)
    loudness = smooth(vol, FPS)[::5] / (np.percentile(vol, 95) + 1e-6)
    builds, stops, prev = [], [], 0.0
    ladder = steps.ladder(F, a["beats"])
    a["steps"] = ladder.tolist()
    a["flash"] = []                           # per opbouw: vanaf wanneer flitsen passen
    for d in a["drops"]:
        e = min(int(d * 10), n - 1)
        r, bar = e - 1, 4 * per * 10
        while r > max(0, e - bar) and drive[min(r, len(drive) - 1)] >= 0.5:
            r -= 1                            # de drive loopt al op net voor de drop: daar niet stoppen
        loud = 0
        while r > prev * 10 and loud < bar:   # een korte uitschieter (een fill) hoort nog bij de rust
            loud = loud + 1 if drive[min(r, len(drive) - 1)] >= 0.5 else 0
            r -= 1
        room = d - max((r + loud) / 10, prev)  # hoe lang het al rustig is voor deze drop
        best = 16 if room >= 15 * per else min(8, max(4, int(room / per)))
        for k in (32, 48, 64):                # de langste aanloop die echt stijgt; de laatste maat valt vaak al stil
            if k * per > room + 4 * per or d - k * per < 0:
                break
            w = raw[int((d - k * per) * 10):max(int(e - bar), 1)]
            q, half = max(1, len(w) // 4), len(w) // 2
            if w[-q:].mean() > w[:q].mean() + 0.06 and w[half:].mean() > w[:half].mean() + 0.03:
                best = k
        # een lange aanloop zonder drums: de spanning springt op en blijft dan hangen tot de drop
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
        # versnellen de slagen naar de drop toe, dan is dat de opbouw, ook als de bas gewoon doorloopt
        trap = steps.plan(ladder, a["beats"], d, prev, drive)
        if trap:
            first, b = min(first, trap[0]), min(b, trap[1])
        a["flash"].append(float(max(first, b)))
        # stilte vlak voor de drop: de muziek valt weg, het licht ook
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
    # de grote boog van het nummer: intro bouwt op, na een drop zakt het wat, de outro dooft uit
    arc = smooth(raw * (0.5 + 0.5 * np.interp(np.arange(n), np.arange(len(drive)), drive)),
            max(8, int(16 * per * 10)))
    arc = np.clip(arc / (np.percentile(arc, 95) + 1e-6), 0, 1)
    # rust loopt door tot de opbouw echt begint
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
    """Hoe sterk de noten van de laatste 0,4 s verschillen van de 1,5 s ervoor (0..1)."""
    if len(F) < 95:
        return 0.0
    a, b = F[-20:, 9:21].mean(0), F[-95:-20, 9:21].mean(0)
    a, b = a - a.mean(), b - b.mean()
    q = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.clip(1 - a @ b / q, 0, 1)) if q > 1e-9 else 0.0


def speaker_delay(pc, mic, now, secs):
    """Hoeveel seconden de microfoon na het pc-geluid komt, en hoe zeker dat is (1 = even goed als een andere plaats)."""
    m = int(secs * FPS)
    t = now - 0.3 - np.arange(m)[::-1] / FPS
    top = int(1.7 * FPS)
    tot = np.zeros(top)
    def get(lv, c):
        i = (t - lv.time_of(lv.count - len(lv.F))) * FPS
        x = np.interp(i, np.arange(len(lv.F)), lv.F[:, c], left=0, right=0)
        x = x - smooth(x, FPS)
        x = np.minimum(x, np.percentile(x, 99))
        return x / (x.std() + 1e-6) * (x.std() > 1e-4)
    for c in range(5, 9):  # vier banden samen: een maat lijkt soms op de vorige, maar zelden in alle banden
        a, b = get(pc, c), get(mic, c)
        size = 1 << int(np.ceil(np.log2(2 * m)))
        x = np.fft.irfft(np.conj(np.fft.rfft(a, size)) * np.fft.rfft(b, size), size)[:top]
        tot += np.maximum(x / (m - np.arange(top)), -0.2)
    i = int(tot.argmax())
    rest = np.where(np.abs(np.arange(top) - i) > 5, tot, 0).max()
    d = float(i)
    if 0 < i < top - 1:
        l, q, r = tot[i - 1:i + 2]
        d += float(np.clip(0.5 * (l - r) / (l - 2 * q + r - 1e-9), -0.5, 0.5))
    return d / FPS, float(tot[i] / max(rest, 0.02)) if tot[i] > 0.25 else 0.0


# Een stevige aanslag per groep: driekwart van wat in 80 nummers van allerlei genres gewoon is. Zonder zo'n vaste maat
# lijkt in een
# stil begin elke tik een klap, want luider is er nog niets geweest.
FIRM = np.array([0.36, 0.34, 0.36, 0.44])


# vanaf hoeveel seconden het tempo gezocht wordt, hoeveel metingen gelijk moeten zijn en hoe duidelijk ze moeten zijn
EARLY, AGREE, CLEAR, FIRMLY, STAY = 3, 3, 0.3, 0.45, 4


class Live:
    """Realtime toestand van een audiobron."""
    KEEP = 45 * FPS

    def __init__(self):
        self.ex = Extractor()
        self.F = np.zeros((0, NF), np.float32)
        self.count = 0          # totaal aantal frames
        self.base = None        # monotone tijd van frame 0
        self.last_rx = 0.0
        # hoe lang het in dit nummer al hard ging; zonder hard stuk is er nog geen maat voor "druk"
        self.seen = 0
        self.top_n = 0
        self.top = FIRM         # sterkste aanslagen van dit nummer
        self.period, self.clar, self.beat0, self.beat_no = 24.0, 0.0, 0.0, 0
        self.club, self.section, self.sec_t = 0.0, "groove", 0.0
        # hoorbare beat? Stemmen, games en meldingen hebben er geen
        self.pulse, self.pulse_t, self.pulse_n = False, 0.0, 0
        self.bref, self.hot = 1e-6, 0
        # stijl van het nummer (traag) en hoe hard het nu gaat (snel)
        self.style, self.drive, self.soft_t = 0.0, 0.0, 0.0
        self.floor = 0.0        # kiest de gebruiker 'Club', dan worden drops altijd gezocht
        self.ear = Ear()        # snelle slagen en roffels
        self.tones = tones.Ear()        # de noten van riff of melodie
        self.ahead = ahead.Ahead()  # en waar het nummer de komende halve minuut naartoe gaat
        self.brain = brain.Brain()  # wat er waarschijnlijk komt, geleerd uit hele nummers
        # hoe hard volgens de vaste regel, en het oordeel van regel en brein samen
        self.raw, self.raw_n, self.on, self.off_n = 0.0, 0, False, 0
        self.climb = tease.Climb()  # een gestage klim van ruis of filter, ook zonder dat er slagen bij komen
        self.roll = steps.Roll()    # hoeveel slagen er per tel vallen, en of dat versnelt
        self.trail = Trail()    # het verloop van het nummer tot nu toe
        # tel waarop het voor het laatst weer hard werd: daar begint een blok van 8 en 16 tellen
        self.hard0 = None
        self.big = True         # had de laatste drop een echte opbouw?
        self.gone = None        # sinds wanneer de bas weg is binnen zo'n rustig stuk
        self.soft, self.calm_t = False, None  # rustig stuk zonder dat de bas wegviel, zoals een intro
        self.low_since = None
        self.tension, self.calm0 = 0.0, None  # spanning sinds de bas wegviel
        self.last_kick, self.last_drop = -9.0, -99.0
        self.intro = True       # dit nummer was nog niet hard
        # laatste losse metingen van het tempo, of ze het eens zijn, en het getal voor op de pagina
        self.tries, self.sure, self.shown = [], False, None
        self.sure_t = -99.0     # wanneer het tempo voor het laatst zeker was
        self.firm = 0           # hoeveel metingen na elkaar heel duidelijk waren
        self.beat_t = -99.0     # wanneer er voor het laatst duidelijk een beat in zat
        # frame waarop dit nummer begon: bewijs voor een opbouw komt alleen uit het nummer zelf
        self.born = 0
        self.booms = []
        # laatste losse zware klap (tijd, gewicht); hoe zwaar een kick hier is
        self.boom, self.low, self.hit = None, LOW, HIT
        self.kicks = []         # tijden van de kicks in de laatste 4 s
        self.high0 = 0.0
        self.loud_n, self.loud = -1, 0.0
        self.pace, self.vref = 0.0, 1e-6  # drukte los van de kick; luidste volume van dit nummer
        self.hard_t = None      # sinds wanneer het onafgebroken hard gaat
        self.back = None        # waarheen terug als een drop er toch geen blijkt
        self.trial, self.fail_t = None, -99.0  # drop die nog bevestigd moet worden; laatste valse drop
        self.beaten = 0.0                      # hoeveel van de laatste seconden er hard gebeukt werd, 0..1
        # sinds wanneer het niet hard is, hoe lang dat de vorige keer duurde, en of er toch een zachtere beat loopt
        self.mild_t, self.rest, self.mid = None, 0.0, 0.0
        self.pending = 0.0
        self.heavy = 1.0        # hoe energiek het klinkt, volgens het oor voor genres
        # telt de muziek dubbel zo snel als het raster? En wat de telling dan opschuift
        self.fast, self.fast_n, self.proof, self.extra = False, 0, 0, 0
        self.shift = 0          # hoe vaak na elkaar de beat ergens anders lijkt te liggen
        # bewijs voor waar de tel ligt tegenover het raster: over lang en over enkele seconden
        self.where, self.near = np.zeros(BINS), np.zeros(BINS)

    def time_of(self, idx):
        return (self.base or 0) + idx / FPS

    def push(self, x, now):
        """Voegt audio toe; geeft (eerste frame-index, nieuwe rijen)."""
        self.last_rx = now
        if self.base is not None:
            gap = now - self.time_of(self.count)
            if gap > 0.3:  # bron viel stil (WASAPI stuurt niets bij stilte)
                k = int(min(gap, 10) * FPS)
                self._add(np.zeros((k, NF), np.float32))
                if gap > 10:
                    self.base += gap - 10
        rows = self.ex.feed(x)
        first = self.count
        if len(rows):
            self._add(rows)
            b = now - self.count / FPS
            self.base = b if self.base is None else min(b, self.base + len(rows) / FPS * 0.002)
            for i in range(len(rows)):
                self._frame(first + i, len(self.F) - len(rows) + i)
        return first, rows

    def fresh(self, since=0.0, new=False):
        """Er begon een nieuw nummer, `since` seconden geleden (new), of er werd gespoeld: dan blijft het tempo gelden. De stijl en hoe luid alles klinkt blijven, maar een rustige intro
        is geen break van het vorige nummer: ze begint van nul en is pas een opbouw als ze zelf oploopt."""
        self.born = max(0, self.count - int(since * FPS))
        self.intro, self.hard_t = True, None        # hoe hard het vorige nummer nog ging, zegt niets over dit begin
        if new:                 # het tempo van het vorige nummer zegt niets over dit nummer
            self.clar, self.pending, self.shift, self.tries, self.sure, self.shown, self.firm = 0.0, 0, 0, [], False, None, 0
            if self.fast:
                self.extra += self.count_at(self.time_of(self.count))[0] // 16 * 16 // 2
            self.fast, self.fast_n, self.proof = False, 0, 0
            self.ahead.reset()
        self.brain.reset()
        self.climb.reset()
        self.roll.reset()
        self.trial, self.hard0, self.tension, self.calm0, self.gone = None, None, 0.0, None, None
        if self.section in ("break", "build"):
            self.section, self.soft, self.low_since = "break", True, self.time_of(self.born)

    def _add(self, rows):
        self.F = np.concatenate([self.F, rows])[-self.KEEP:]
        self.count += len(rows)

    def _frame(self, idx, k):
        F, t = self.F, self.time_of(idx)
        if k < 2 * FPS:
            return
        w = F[max(0, k - 4 * FPS):k + 1, 5]
        if F[k, 5] > max(0.5 * np.percentile(w, 98), 2.5 * w.mean(), 0.02) and t - self.last_kick > 0.12:
            self.last_kick = t
            self.kicks = [q for q in self.kicks if t - q < 4] + [t]
        up = self.tension if self.section in ("break", "build") else 0
        self.tones.frame(F[:k + 1], idx)
        self.ear.frame(F[:k + 1], t, self.period,
                0.35 + 0.65 * up if self.section == "build" else 0.4 if up > 0.2 else 0)
        if (k > 60 and F[k - 2, 5] + F[k - 2, 6] >= F[k - 5:k + 1, 5:7].sum(1).max()
                and (self.boom is None or t - self.boom[0] > 1.5 * self.period / FPS)):
            w = heavy(F[:k + 1], k - 2, self.low, self.hit, 3)
            if w and (len(self.booms) < 4 or t - self.booms[-4] > 16 * self.period / FPS):
                self.boom = (t - 2 / FPS, min(w, 1.3))
                self.booms = self.booms[-7:] + [t]
        if idx % 25 == 0:
            r = F[max(0, k - 30 * FPS):k + 1:2]
            self.low = max(float(np.percentile(np.maximum(r[:, 1], r[:, 2]), 92)), self.low * 0.997, LOW)
            self.hit = max(float(np.percentile(r[:, 5] + r[:, 6], 98)), self.hit * 0.997, HIT)
            self._retempo(k, idx)
        if idx % 25 == 24 and self.brain.x is not None:
            self.ahead.step(F[k - 24:k + 1], self.period, self.brain.x, (self.drive, self.club, self.heavy),
                    self.raw, self.brain.out["hard"])
        if idx % 5 == 0:
            self._pace(k)
            was = self.section
            self.roll.hear(F[:k + 1], *self.beat(t), self.period)
            self._sections(k, t)
            if was in ("break", "build") and self.section in ("drop", "groove"):
                self.hard0 = self.beat(t)[0]
            self.trail.step(F[:k + 1], self.beat(t)[0] // 4, self.period,
                    self.trial["was"]["section"] if self.trial else self.section)

    def _pace(self, k):
        w, ref = self.F[max(0, k - 2 * FPS):k + 1], self.F[max(0, k - 30 * FPS):k + 1:3]
        d = np.minimum(w[:, 6:9] / (np.maximum(np.percentile(ref[:, 6:9], 97, axis=0), FIRM[1:]) + 0.05), 1).sum(1)
        rate = ((d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:]) & (d[1:-1] > 0.6)).sum() * FPS / len(w)
        self.vref = max(float(np.percentile(ref[:, 0], 95)), self.vref * 0.9994, 1e-6)
        self.pace += 0.12 * (float(pace_of(rate, w[:, 0].mean() / self.vref)) - self.pace)

    def _own(self, k, sec):
        """De laatste `sec` seconden, maar nooit iets van voor dit nummer begon."""
        return self.F[max(0, k - sec * FPS, min(self.born - self.count + len(self.F), k)):k + 1]

    def _agree(self, p, c):
        """Het tempo mag getoond worden zodra enkele metingen na elkaar hetzelfde zeggen."""
        self.tries = self.tries[-9:] + [p if c > CLEAR else 0]
        self.firm = self.firm + 1 if c > FIRMLY else 0
        if not self.sure:       # een duidelijke puls: enkele metingen volstaan; een vage moet het langer volhouden
            q = self.tries[-(AGREE if self.firm >= AGREE else 2 * AGREE):]
            self.sure = (len(q) >= AGREE and (self.firm >= AGREE or len(q) == 2 * AGREE) and min(q) > 0
                    and max(q) / min(q) < 1.025)
        elif len(self.tries) == 10 and sum(abs(v / self.period - 1) < 0.03 for v in self.tries) < STAY:
            # vijf seconden lang iets anders: dat was toeval
            self.sure, self.tries = False, []

    def bpm(self):
        """Het tempo voor op de pagina, of None zolang het niet zeker is. Verspringt niet tussen twee getallen die bijna gelijk zijn."""
        b, t = 60 * FPS / self.period * (1 + self.fast), self.time_of(self.count)
        if self.sure and t - max(self.pulse_t, self.beat_t) <= 9:       # praten heeft ook een ritme, maar geen beat
            self.sure_t = t
            if self.shown is None or abs(b - self.shown) > 0.7:
                self.shown = round(b)
        elif t - self.sure_t > 6:       # even twijfelen midden in een nummer laat het getal staan
            self.shown = None
        return self.shown

    def _retempo(self, k, idx):
        S = self._own(k, 8)
        if len(S) < EARLY * FPS:
            return
        p, c, slow = tempo(S, self.period if self.clar > 0.2 else None)
        self._agree(p, c)
        if self.section in ("break", "build") and c < 0.4:
            return  # laat het beatraster doorlopen tijdens een break
        if abs(p / self.period - 1) > 0.04 and self.clar > 0.2 and self.pending < 5:
            self.pending += 1  # pas van tempo wisselen als het aanhoudt
            p = self.period
        elif abs(p / self.period - 1) > 0.04 and self.clar > 0.2 and self._related(p, k):
            p = self.period
        else:
            self.pending = 0
        s0 = idx - (len(S) - 1)
        firm = PHASE is not None and self.clar > 0.2 and abs(p / self.period - 1) < 0.025
        if firm:                # het tempo staat vast: enkel nog fijn bijsturen, met alles wat er al te horen was
            p = self._fine(k, p)
            last = self._aim(S, self.beat0 - s0, p)
        else:
            self.where[:], self.near[:] = 0, 0
            p, last = lock(S, p, self.beat0 - s0 if self.clar > 0.2 else None)
        last += s0
        p = self.period + 0.4 * (p - self.period) if abs(p / self.period - 1) < 0.02 else p
        self.period, self.clar = p, 0.7 * self.clar + 0.3 * c
        self._double(S, p, c)
        now = self.time_of(idx)
        self.pulse_n = self.pulse_n + 1 if self.club > 0.35 else 0
        # hangt van helderheid, drukte en tempo af; praten lijkt er soms heel even op
        if self.pulse and self.club > 0.15 or self.pulse_n > 3:
            self.pulse, self.pulse_t = True, now
        elif now - self.pulse_t > 3:
            self.pulse = False
            # al lang geen beat meer: het tempo moet zich opnieuw bewijzen
            if now - max(self.pulse_t, self.beat_t) > 9:
                self.sure, self.tries = False, []
        n = round((last - self.beat0) / p)
        err = last - (self.beat0 + n * p)
        if abs(err) <= 0.2 * p:
            self.beat0, self.shift = self.beat0 + n * p + 0.4 * err, 0
        elif self.clar < 0.2 or self.shift >= 3:
            self.beat0, self.shift = last, 0
        else:  # pas verspringen als het twee seconden aanhoudt
            self.beat0, self.shift = self.beat0 + n * p, self.shift + 1
        self.beat_no += n
        # korter is te weinig om een stijl uit te horen
        if self.section not in ("break", "build") and len(S) >= 4 * FPS:
            loud = np.sqrt((S[:, 0] ** 2).mean()) > 1e-3
            s = club_score(S, p, c, slow) if loud else 0.0
            if s > 0.35:
                self.beat_t = now
            self.club += 0.2 * (s - self.club)
            self.style = max(self.club, 0.985 * self.style)

    def _aim(self, S, b0, p):
        """Telt op waar de tel het vaakst lijkt te liggen. Pas als dat duidelijk ergens anders is, schuift het raster op: een fill of een
        off-beat bas brengt het zo niet in de war."""
        q = p / 2 if p > SLOW else p
        last = b0 + np.floor((len(S) - 1 - b0) / q) * q
        z = np.maximum(vote(S, last, q), -6) / 6
        self.where, self.near = MEM * self.where + z, 0.88 * self.near + z
        b = int(self.where.argmax())
        if self.where[b] - max(self.where[0], self.where[1], self.where[-1]) > TURN:
            step = (b if b <= BINS // 2 else b - BINS) * q / BINS
            self.where, self.near = np.roll(self.where, -b), np.roll(self.near, -b)
            self.beat0 += step
            last += step
        # en fijner dan een stapje
        w = np.exp(3 * (self.near[[-2, -1, 0, 1, 2]] - self.near[[-2, -1, 0, 1, 2]].max()))
        return last + NUDGE * float((w * np.arange(-2, 3)).sum() / w.sum()) * q / BINS

    def _fine(self, k, p):
        """De precieze periode uit de laatste 40 seconden: acht seconden is te kort, zeker bij breakbeats."""
        S = self._own(k, 40)
        if len(S) < 14 * FPS:
            return p
        on = smooth(click(S), 3)
        on, best = on - smooth(on, FPS), (-1.0, p)
        for q in self.period * np.linspace(0.985, 1.015, 31):
            best = max(best, (float(comb(on, q, 24)[1].max()), float(q)))
        return best[1]

    def _related(self, p, k):
        """Gesyncopeerde stukken lijken op 3/4 of 2/3 van het tempo. Zo'n sprong telt pas als ook de laatste 20 s dat vinden."""
        if (min(abs(p / self.period / r - 1) for r in (3 / 4, 4 / 3, 2 / 3, 3 / 2)) > 0.04
                or len(self._own(k, LONG)) < 14 * FPS or not LONG):
            return False
        return abs(tempo(self._own(k, LONG))[0] / p - 1) > 0.04

    def _drive(self, k, t):
        """Meteen aan bij harde beats; uit zodra het 0,6 s rustig is."""
        F = self.F
        self.bref = max(float(np.percentile(F[max(0, k - 30 * FPS):k + 1:3, 1], 95)), self.bref * 0.9994, 1e-6)
        if F[max(0, k - FPS):k + 1, 0].max() < 8e-4:
            self.bref = 1e-6
        gl = float(bass_gate(np.percentile(F[k - 49:k + 1, 1], 88) / self.bref))
        gk = float(bass_gate(np.percentile(F[k - 24:k + 1, 1], 80) / self.bref))
        ref = np.percentile(F[max(0, k - 30 * FPS):k + 1:3, 0], 90) + 1e-6
        lang = float(punch(F[k - 59:k + 1, 5:9], F[k - 59:k + 1, 0].mean() / ref)) * gl
        kort = float(punch(F[k - 24:k + 1, 5:9], F[k - 24:k + 1, 0].mean() / ref)) * gk
        self.hot = self.hot + 1 if kort > 0.8 else 0
        if lang > 0.6 or self.hot >= 3:
            self.raw, self.soft_t = max(lang, kort, 0.6), t
        elif lang > 0.35 and self.raw > 0.5:
            self.soft_t, self.raw = t, max(lang, 0.6)
        elif t - self.soft_t > 0.6:
            self.raw = min(lang, 0.3)
        self._weigh(k)
        # een intro is nog nergens zachter dan
        now = (float(middle(F[max(0, k - 99):k + 1], min(k, 99), 99, (self.bref, ref))[0])
                if self.drive < 0.5 and not self.intro else 0.0)
        self.mid += (0.08 if now > self.mid else 0.04 if self.drive < 0.5 else 0.3) * (now - self.mid)
        self.seen += self.drive > 0.6
        if F[max(0, k - FPS):k + 1, 0].max() < 8e-4:  # stilte: volgend nummer begint opnieuw
            self.top, self.seen = FIRM, 0
            self.style *= 0.9

    def _weigh(self, k):
        """De vaste regel hoort een beat het snelst, het brein weet beter of het ook hard blijft. Samen halveren ze de fouten."""
        y = self.brain.step(self.F[:k + 1], self.count - len(self.F) + k + 1 - self.born, self.period, self.clar,
                self.raw)
        if y is None:
            self.drive = self.raw
            return
        p = y["hard"]
        self.raw_n = self.raw_n + 1 if self.raw >= 0.5 else 0
        if self.on:
            self.off_n = self.off_n + 1 if p < 0.3 or self.raw < 0.5 and p < 0.5 else 0
            self.on = self.off_n < 2
        else:
            # blijft het beuken, dan wint de regel
            self.on, self.off_n = p > 0.65 or self.raw_n and p > max(0.1, 0.5 - 0.05 * self.raw_n), 0
        self.drive = max(self.raw, 0.6) if self.on else min(self.raw, 0.3)

    def _tension(self, k, t):
        """Spanning in een break: groeit met de tijd en vooral als volume, aanslagen en hoge tonen toenemen."""
        F = self.F
        w, ref = F[max(0, k - FPS):k + 1], F[max(0, k - 30 * FPS):k + 1:3]
        on = np.minimum(w[:, 6:9] / (np.percentile(ref[:, 6:9], 97, axis=0) + 0.05), 1).sum(1).mean()
        x = np.array([w[:, 0].mean() / (np.percentile(ref[:, 0], 90) + 1e-6), on,
                w[:, 3:5].sum() / FPS / (np.percentile(ref[:, 3:5].sum(1), 90) + 1e-6)])
        self.calm0 = x if self.calm0 is None else np.minimum(self.calm0, x)
        rise = float(np.clip((x - self.calm0) / np.array([0.5, 0.5, 0.6]), 0, 1) @ np.array([0.3, 0.4, 0.3]))
        beats = (t - self.low_since) * FPS / self.period
        goal = min(1.0, 0.35 * min(beats / 32, 1) + 0.9 * rise)
        self.tension += (0.12 if goal > self.tension else 0.02) * (goal - self.tension)

    def _swap(self, t):
        """Rustig of opbouw? Een opbouw telt alleen zolang er echt een drop lijkt te komen."""
        rise = self.brain.build or self.climb.run > 0 or self.climb.held is not None
        if self.section == "break" and rise:
            self.section, self.sec_t = "build", t
        elif self.section == "build" and not rise:
            self.section, self.sec_t = "break", t
        if t - self.calm_t > 20:  # al lang rustig: wellicht is dit gewoon een rustig nummer
            self.style = max(self.style * 0.994, min(self.style, 0.35))

    def _jump(self, k, factor):
        """Springt het volume nu op tegenover de paar seconden ervoor?"""
        v = self.F[:k + 1, 0]
        return v[-15:].mean() > factor * v[-3 * FPS:-FPS // 2].mean()

    def _kicking(self, k, t):
        """Loopt de kick gewoon door, even hard als in de rest van het nummer?"""
        f = self.F[:k + 1, 1]  # het basvolume: een snareroffel geeft wel tikken, maar geen bas
        return (self.drive > 0.5 and sum(t - q < 4 for q in self.kicks) >= 0.6 * 4 * FPS / self.period
                and np.percentile(f[-4 * FPS:], 95) > 0.7 * np.percentile(f, 95))

    def _hit(self, k, t, at, big, dur, soft):
        """De bas of het volume springt op: waarschijnlijk de drop. Bij twijfel eerst nog even luisteren."""
        o = self.brain.omen()
        # het brein hoorde de opbouw ook al bleef de gemeten spanning laag
        big = big or dur > 3 and (o[4] > 0.4 or o[5] > 0.6)
        was = {q: getattr(self, q)
                for q in ("section", "low_since", "tension", "calm0", "calm_t", "soft", "gone", "high0", "big",
                "last_drop", "style", "hard0", "sec_t")}
        self.trial = dict(t=t, n=0, stage=0, at=at, big=big, was=was,
                arg=(max(self.bref, 1e-6), dur, self.tension, soft))
        if self._chance(0, k, k) >= klap.SHOW:
            self._drop()

    def _chance(self, stage, k, k0):
        hint = np.r_[self.brain.omen(), self.raw, self.brain.parts, self.time_of(self.count) - self.fail_t < 4,
                self.intro]
        return klap.chance(stage, hint, self.F[:k + 1], k, k0, *self.trial["arg"], punch)

    def _drop(self, q=None):
        q = self.trial or q
        self.section, self.low_since, self.big, self.last_drop, self.style = "drop", None, q["big"], q["at"], max(
                self.style,
                0.85)
        self.back = q["was"] if q["was"]["section"] in ("break", "build") else None

    def _confirm(self, k, t):
        """Kijkt 0,3 en 0,6 s na de klap of het echt een drop was. True zolang dat nog niet zeker is."""
        q = self.trial
        q["n"] += 5
        if q["n"] < klap.WAIT[q["stage"] + 1]:
            return True
        q["stage"] += 1
        p = self._chance(q["stage"], k, k - q["n"])
        if p < klap.DROP[q["stage"] - 1]:  # vals: terug naar de opbouw of het rustige stuk alsof er niets gebeurd is
            self.trial, self.fail_t = None, t
            for a, v in q["was"].items():
                setattr(self, a, v)
            # geen grote drop, maar na zo'n rust mag het terugkomen van de beat wel een klap zijn
            if q["stage"] == 2 and self.on and q["arg"][1] > 8 * self.period / FPS:
                q["big"] = False
                self._drop(q)
                self.calm_t = t
                return False
            if q["stage"] == 2 and self.on:    # geen drop, maar het is wel weer hard: gewoon verder met de groove
                self.section, self.low_since, self.calm_t, self.big = "groove", None, t, False
            return True
        if self.section != "drop" and p > 0.5:
            self._drop()
        if q["stage"] < 2:
            return True
        if self.section != "drop":
            self._drop()
        self.trial, self.calm_t = None, t
        return False

    def _sections(self, k, t):
        self._drive(k, t)
        self.climb.step(self._own(k, 30), self.period / FPS, self.drive < 0.5 and self.section != "drop")
        if not self.flash:
            self.climb.lit = 0.0        # er flitste nog niets, dus er is ook niets om na de top in te houden
        self.hard_t = (self.hard_t or t) if self.drive >= 0.6 else None
        if self.hard_t and self.on and self.brain.out and self.brain.out["hard"] > 0.7:
            # het beukt: niet eerst een halve minuut bewijs verzamelen dat dit een clubnummer is
            self.style = max(self.style, 0.5)
        if self.drive < 0.45:
            self.mild_t = self.mild_t or t
        elif self.drive >= 0.6 and self.mild_t is not None:
            self.rest, self.mild_t = t - self.mild_t, None      # zo lang was het niet hard voor dit begon
        self.beaten += 0.07 * ((self.drive >= 0.6) - self.beaten)
        if self.trial and self._confirm(k, t):
            return
        if self.section == "drop" and self.back and not self.trial:
            if t - self.last_drop > 5:
                self.back = None
            elif self.drive < 0.3 and self.mild_t and t - self.mild_t > 0.8 and not self._kicking(k, t):
                # de beat valt meteen weer weg: een uitschieter midden in de opbouw, geen drop. Die loopt dus gewoon
                # door
                for a, v in self.back.items():
                    setattr(self, a, v)
                self.back, self.fail_t = None, t
        if self.hard_t and t - self.hard_t > 3:
            self.intro = False
        if self.drive > 0.4 or self.calm_t is None:
            self.calm_t = t  # laatste keer dat het hard was
        b = self.F[:k + 1, 1]
        sm = b[max(0, len(b) - FPS):].mean()
        ref = np.percentile(smooth(b, FPS)[::10], 85) + 1e-6
        hi = self.F[max(0, k - FPS):k + 1][:, [3, 4, 7, 8]].sum(1).mean()
        if len(b) < 6 * FPS or max(self.style, self.floor) < 0.3:
            self.section, self.low_since = "groove", None
            return
        if self.section in ("break", "build") and self.beaten > 0.7 and t - self.last_kick < 0.7 and self.drive > 0.5:
            # geen duidelijke drop, maar de beat is wel al twee seconden terug: niet in de opbouw blijven hangen
            self.section, self.low_since, self.calm_t, self.big, self.trial = "groove", None, t, False, None
        if self.section in ("break", "build"):
            self._tension(k, t)
            # valt de bas in een rustig stuk alsnog weg, dan is het een gewone break: de drop komt met de bas terug
            if self.soft:
                self.gone = (self.gone or t) if sm < 0.4 * ref and not self._kicking(k, t) else None
                if self.gone and t - self.gone > 3:
                    self.soft, self.low_since, self.gone = False, self.gone, None
            dur = t - self.low_since
            if self.soft and self.hard_t and self.drive > 0.6:
                # rustige intro voorbij: een drop als het volume duidelijk opspringt, anders gewoon de groove
                # ruim genomen: klap.py oordeelt of het echt de drop is
                hit = self._jump(k, 1.1) or dur > 6 and self.tension > 0.3
                if t - self.fail_t < 4 and (t - self.hard_t < 1.2 or t - self.last_kick > 0.7):
                    return  # net een losse klap gehoord: eerst zien of het hard blijft
                if hit and not 0 < t - self.fail_t < 4:  # net afgekeurd en toch hard: dan is het gewoon de groove
                    return self._hit(k, t, max(self.last_kick, t - 0.6), self.tension > 0.4, dur, True)
                self.section, self.low_since, self.calm_t, self.big = "groove", None, t, self.tension > 0.4
            elif self.soft and dur <= 60:
                self._swap(t)
            elif (self.hard_t and t - self.hard_t > 0.6 and dur > 3 and t - self.fail_t >= 4
                    and t - self.last_kick < 0.7):
                # hard, maar zonder duidelijke basklap
                return self._hit(k, t, self.hard_t, dur > 3 and self.tension > 0.25, dur, False)
            elif self.hard_t and t - self.hard_t > (1.2 if t - self.fail_t < 4 else 2) and t - self.last_kick < 0.7:
                self.section, self.low_since = "groove", None  # geen duidelijke drop, maar het is wel echt hard
            elif b[-10:].mean() > 0.6 * ref and t - self.last_kick < 0.25:
                # ook na een korte stilte van een maat valt de drop, als het volume dan duidelijk opspringt
                if dur > 3 or dur > 1.2 and self._jump(k, 1.5):
                    return self._hit(k, t, self.last_kick, dur > 3 and self.tension > 0.25, dur, False)
                self.section, self.low_since = "groove", None
            elif dur > 10 and self._kicking(k, t):
                self.section, self.low_since = "groove", None  # de kick loopt gewoon door: geen break of opbouw
            elif dur > 40 and not self.climb.on and self.climb.held is None:
                self.section, self.low_since = "groove", None
                self.club *= 0.5
            else:
                self._swap(t)
                self.high0 = min(self.high0, hi)
        elif (self.section == "groove" and self.hard_t and t - self.hard_t < 0.8 and self.rest > 4 * self.period / FPS
                and self._jump(k, 1.12)):
            # de kick liep zacht door, dus het heette geen rust, maar nu slaat het plots en veel harder in
            dur, self.rest = self.rest, 0.0
            self.low_since, self.tension, self.calm0 = None, max(self.brain.omen()[5], 0.3), None
            return self._hit(k, t, max(self.last_kick, t - 0.6), self.brain.omen()[4] > 0.4, dur, True)
        elif (self.section == "groove"
                and (self.brain.flash and self.brain.p[0] > 0.46 or self.climb.flash and not self.intro)
                and self.drive < 0.4 and t - self.calm_t > 0.8):
            # er komt duidelijk iets aan, ook al loopt de kick door
            self.section, self.sec_t, self.high0, self.soft, self.low_since = "build", t, hi, True, self.calm_t
            self.tension, self.calm0 = 0.0, None
        elif sm < 0.4 * ref and not (self._kicking(k, t)):
            self.low_since = self.low_since or t
            if t - self.low_since > 1.0:
                self.section, self.sec_t, self.high0, self.soft = "break", t, hi, False
                self.tension, self.calm0 = 0.0, None
        elif (self.section == "groove" and t - self.calm_t > (1.6 if self.brain.sure_calm() else 4)
                and not self._kicking(k, t)):
            # al enkele seconden geen harde beat: ook een intro is een rustig stuk dat ergens naartoe gaat
            self.section, self.sec_t, self.high0, self.soft, self.low_since = "break", t, hi, True, self.calm_t
            self.tension, self.calm0 = 0.0, None
        else:
            self.low_since = None
            if self.section == "drop" and t - self.last_drop > 16 * self.period / FPS:
                self.section = "groove"

    def pattern(self, bar):
        """Verwachte sterkte per 16e noot (16, 4) in maat `bar`, uit dezelfde plaatsen in de vorige acht maten."""
        F, n, per = self.F, len(self.F), self.period / 4
        s0 = self.beat0 - self.beat_no * self.period - (self.count - n)  # frame van slot 0
        hist = 8 * 16
        first = bar * 16 - hist
        c = np.round(s0 + np.arange(first, first + hist) * per).astype(int)
        ok = (c >= 2) & (c < n - 2)
        c = np.clip(c, 2, max(n - 3, 2))
        self.top = np.maximum(np.maximum(np.percentile(F[-hist * int(per + 1):, 5:9], 97, axis=0),
                0.9994 ** (self.count - self.top_n) * self.top),
                FIRM)
        self.top_n = self.count
        X = np.max([F[c + d, 5:9] for d in (-1, 0, 1, 2)], 0) / (self.top + 0.05)
        w = (ok * np.repeat(0.75 ** np.arange(7, -1, -1), 16)).reshape(8, 16, 1)
        X = np.minimum(X, 1.2).reshape(8, 16, 4)
        same = (X * w).sum(0) / (w.sum(0) + 1e-6)            # zelfde plaats in de maat
        beat = same.reshape(4, 4, 4).mean(0)                 # zelfde plaats in de beat
        return 0.8 * same + 0.2 * np.tile(beat, (4, 1))

    @property
    def flash(self):
        """Mag het licht flitsen in deze opbouw? Na een valse top niet, tot de echte drop."""
        # in een intro klinkt een beetje meer al snel als een klim: dan groeit enkel de gloed
        sure = self.climb.flash and not self.intro
        return (self.brain.flash or sure) and self.climb.held is None

    @property
    def step(self):
        """Slagen per tel in deze opbouw, voor losse flitsen of strobes in datzelfde tempo. 0: zelf kiezen.
        Of het een opbouw is, zegt de roffel niet: slagen versnellen ook vaak midden in een beat (gemeten: even vaak zonder drop erna)."""
        if (self.section != "build" or self.style <= 0.5 or self.climb.held is not None
                or max(self.brain.near, self.brain.p[0]) < 0.25):
            return 0
        s = self.roll.step if self.roll.step < 2 or self.roll.up >= 2 else 0
        return s // 2 if self.fast else s           # bij heel snelle muziek tellen de lampen dubbel

    def change(self):
        return tonal_change(self.F)

    def beat(self, t):
        """(beatnummer, fase 0..1) op tijd t; mag in de toekomst liggen."""
        x = (t - self.time_of(self.beat0)) / (self.period / FPS)
        return self.beat_no + int(np.floor(x)), float(x % 1)

    def count_at(self, t):
        """(beatnummer, fase, bpm) zoals de lampen tellen: bij heel snelle muziek op elke kick."""
        b, ph = self.beat(t)
        if self.fast:
            b, ph = 2 * b + (ph >= 0.5), ph * 2 % 1
        return b + self.extra, ph, 60 * FPS / self.period * (1 + self.fast)

    def _double(self, S, p, c):
        """Dubbel tellen of niet. Pas als het aanhoudt, en de telling loopt altijd vooruit."""
        # live is het oordeel over de klank nog voorzichtig
        if 60 * FPS / p > FAST or self.heavy < HEAVY - (0.15 if self.fast else 0.1):
            on, self.fast_n = False, 0
        elif c < 0.3 or len(S) < 5 * FPS:
            return
        else:
            v = twice(S, p)
            step = ((0 if self.drive < 0.5 else 1 if v >= 1 else 0.4 if v > 0.75 else 0 if v > 0.4 else -1)
                    if not self.fast else (-1 if v < 0.4 else 1 if v > 0.75 else 0))
            self.fast_n = max(0, self.fast_n + step) if not self.fast else min(0, self.fast_n + step)
            self.proof += self.fast and v > 0.75
            # eens bewezen, dan blijft het zo in een kalmer stuk
            on = (self.fast_n >= (3 if self.heavy > HEAVY + 0.1 else 8) if not self.fast
                    else self.fast_n > (-60 if self.proof > 8 else -8))
        if on != self.fast:
            t = self.time_of(self.count)
            old = self.count_at(t)[0]
            self.fast, self.fast_n, self.proof, self.shown = on, 0, 0, None
            new = self.count_at(t)[0]
            self.extra += -(-(old - new) // 16) * 16

    def swell(self, t):
        """Verwachting bij onbekende muziek, 0..1: groeit naar het einde van elk blok van 8 tellen, en het meest naar dat van 16.
        In dansmuziek valt ongeveer 60% van de drops op zo'n grens. Zeker is het nooit, dus het licht dooft er niet voor."""
        if self.hard0 is None:
            return 0.5
        b, ph = self.beat(t)
        x = (b + ph - self.hard0 + 1) % 16
        return (x % 8) / 8 * (1.0 if x >= 8 else 0.75)

    def silent(self, now):
        return now - self.last_rx > 1.5 or len(self.F) < 10 or self.F[-FPS:, 0].max() < 8e-4

    def level(self):
        f = self.F[:, 0]
        if self.count // 5 != self.loud_n:          # hoe luid het nummer klinkt verandert traag
            self.loud_n, self.loud = self.count // 5, float(np.percentile(f[-20 * FPS:], 95))
        return float(np.clip(f[-10:].mean() / (max(self.loud, 0.8 * self.vref) + 1e-9), 0, 1))
