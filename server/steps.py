"""De trap in een opbouw: hoeveel slagen er per tel vallen. Eerst een klap op elke tel, dan twee, dan vier: zo versnelt een opbouw echt.

Daaruit volgt wat het licht hoort te doen. Vallen er losse klappen op de tel, dan past er een flits per klap; rolt het door met twee of meer
slagen per tel, dan passen strobes in datzelfde tempo. Is er geen van beide, dan zwelt het licht enkel aan.

Elke tel wordt in 24 stukjes geknipt en over enkele tellen gemiddeld. Slagen die bij het ritme horen vallen altijd op dezelfde plaats en
blijven staan; een melodie of losse geluiden vlakken uit."""
import numpy as np

FPS, CUT = 50, 24
HARD, SOFT = 0.5, 0.6       # zo hard moet een slag zijn tegenover de hardste van het nummer, en zo veel zachter is het ertussenin


def strength(F, top=None):
    """Hoe hard de kick, de snare en het hardste van de twee inslaan, per beeld. Hi-hats en melodie tellen niet mee."""
    F = np.asarray(F, np.float32)
    x = np.minimum(F[:, 5:7] / (loudest(F) if top is None else top), 1.2)
    return np.concatenate([x, x.max(1, keepdims=True)], 1)


def loudest(F):
    return np.percentile(np.asarray(F, np.float32)[::3, 5:7], 98, axis=0) + 0.12


def fold(x, beats):
    """Slagkracht op elk van de 24 stukjes van elke tel: (tellen, 3, 24). `beats` in beelden."""
    b = np.asarray(beats, float)
    at = b[:-1, None] + (b[1:] - b[:-1])[:, None] * np.arange(CUT) / CUT
    return x[np.clip(np.round(at).astype(int), 0, len(x) - 1)].transpose(0, 2, 1)


def level(w):
    """Slagen per tel (0, 1, 2, 3 of 4) in het gemiddelde beeld van een tel, (3, 24)."""
    best = 0
    for v in w:
        near = np.maximum(np.maximum(v, np.roll(v, 1)), np.roll(v, -1))
        on, half, off = near[1:4].max(), near[13:16].max(), min(near[7:10].max(), near[19:22].max())
        third = min(near[9:11].max(), near[17:19].max())
        low = np.sort(v)[:6].mean()                       # hoe stil het ertussen wordt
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
    """Voor een heel nummer: slagen per tel, voor elke tel van de analyse (tijden in seconden)."""
    if len(beats) < 9:
        return np.zeros(len(beats), int)
    b = np.asarray(beats, float) * FPS
    G = fold(strength(F), np.r_[b, 2 * b[-1] - b[-2]])
    out = np.zeros(len(b), int)
    for i in range(len(b)):                              # de tel zelf en die ernaast, zodat een sprong op zijn plaats blijft
        out[i] = max(level(G[max(0, i - 1):i + 1].mean(0)), level(G[i:i + 2].mean(0))) if i else level(G[:2].mean(0))
    return steady(out)


def steady(L):
    """Een losse tel die afwijkt van zijn buren hoort erbij: per tel het midden van vijf."""
    p = np.r_[[L[0]] * 2, L, [L[-1]] * 2]
    return np.median(np.stack([p[i:i + len(L)] for i in range(5)]), axis=0).astype(int)


def plan(L, beats, d, lo, drive):
    """Voor een drop op tijd d: (waar het begint door te rollen, waar de opbouw begint), of None als er geen trap naar de drop loopt.

    Tussen de roffel en de drop mag alles even stilvallen, tot twee maten. De roffel moet vlugger zijn dan wat ervoor kwam: drums die gewoon
    doorlopen zijn geen opbouw. `drive` (per 0,1 s) zegt of er een volle beat onder zit; daar stopt de weg terug."""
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
    if want == 4:                                       # wat er met twee per tel aan voorafgaat, hoort bij de roffel
        i, gap, two = s - 1, 0, s
        while i >= max(first, e - 40) and gap <= 2:
            two, gap = (i, 0) if L[i] >= 2 else (two, gap + 1)
            i -= 1
        if L[max(first, two - 8):two].mean() < 1.6 and s - two <= 34 or not any(map(full, range(two, s))):       # een beat die gewoon doorloopt niet
            s = two
    before = L[max(first, s - 16):s]
    if e - s > 40 or len(before) >= 4 and np.median(before) >= want or len(before) < 4 and want == 2:
        return None
    s = max(s, k - 36)                                  # langer na elkaar flitsen is te veel
    i, gap, start = s - 1, 0, s
    while i >= max(first, k - 96) and gap <= 6 and not full(i):      # de klappen op elke tel ervoor
        start, gap = (i, 0) if L[i] >= 1 else (start, gap + 1)
        i -= 1
    return float(b[s]), float(b[start])


class Roll:
    """Dezelfde trap, maar dan op gehoor: elke nieuwe tel hoeveel slagen er nu per tel vallen. `up` telt de tellen dat het al vlugger gaat dan ervoor."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.L, self.at, self.step, self.up = [], None, 0, 0

    def hear(self, F, beat, phase, period):
        """`F` loopt tot nu; de laatste hele tellen eindigen `phase` tel geleden."""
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
