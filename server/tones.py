"""Welke noten speelt de riff of melodie? Zolang de beat leidt, volgen de lampen die. Valt ze weg of is ze er nog niet, dan is er vaak een
loopje, een baslijn of een melodie die de aandacht krijgt. Deze laag zoekt die noten op, met hun toonhoogte: dezelfde noot krijgt straks dezelfde
lamp, zodat je een riff die terugkomt ook ziet terugkomen. Doorlopende klanken zonder duidelijke aanzet geven niets."""
import numpy as np

FPS, GAP = 50, 0.17                      # noten dichter bij elkaar dan 0,17 s horen samen


def onset(F, top):
    """Per rij hoe sterk er een nieuwe noot begint: iets wordt plots luider, of de klank springt naar een andere toon."""
    F = np.asarray(F, np.float32)
    lv = np.minimum(F[:, 1:4] / top, 1.3)
    up = np.zeros(len(F))
    if len(F) < 12:
        return up
    rise = np.maximum(lv[6:] - np.minimum(lv[:-6], lv[3:-3]), 0)                # over 0,12 s
    c = F[:, 9:21] / (np.linalg.norm(F[:, 9:21], axis=1, keepdims=True) + 0.15)
    turn = np.clip(1 - (c[6:] * c[:-6]).sum(1), 0, 1) * lv[6:].max(1)
    up[6:] = 0.8 * rise.max(1) + 0.4 * rise.mean(1) + 0.5 * turn
    up[4:] = 0.6 * up[4:] + 0.4 * F[4:, 5:8].max(1) * np.minimum(1, lv[4:].max(1) * 1.5)
    return up


def key(F, i):
    """Toon van de noot die op rij i begint: (toonklasse 0..11, hoogte 0..1)."""
    f = F[i + 1:i + 9]
    if len(f) < 3:
        return 0, 0.5
    lv = f[:, 1:5].mean(0)
    return int(f[:, 9:21].mean(0).argmax()), float((lv * (0.0, 0.35, 0.75, 1.0)).sum() / (lv.sum() + 1e-6))


def notes(F, top=None):
    """Alle noten: rijen (rij in F, gewicht 0..1, toonklasse, hoogte)."""
    F = np.asarray(F, np.float32)
    if len(F) < 2 * FPS:
        return np.zeros((0, 4))
    top = np.percentile(F[::3, 1:4], 95, axis=0) + 0.05 if top is None else top
    s, w = onset(F, top), FPS
    pad = np.pad(s, (w, w // 4), "edge")[::2]
    base = np.median(np.lib.stride_tricks.sliding_window_view(pad, (w + w // 4) // 2 + 1), axis=1)
    base = np.repeat(base, 2)[:len(s)]
    base = np.pad(base, (0, len(s) - len(base)), "edge")
    x, out = s - base, []
    hit = np.flatnonzero((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:]) & (x[1:-1] > 0.16)) + 1
    for i in hit:
        v = float(min(1.0, x[i] / 0.6))
        if out and i - out[-1][0] < GAP * FPS:
            if v > 1.25 * out[-1][1]:
                out[-1] = [i, v]
            continue
        out.append([i, v])
    return np.array([(max(0, i - 2), v, *key(F, i)) for i, v in out], float).reshape(-1, 4)


def clear(N, n, hop=5):
    """Hoe duidelijk er noten te volgen zijn, 0..1, tien keer per seconde: genoeg stevige aanzetten, maar geen roffel of muur van klank."""
    m = n // hop + 1
    if not len(N):
        return np.zeros(m)
    t, c = N[:, 0] / hop, np.zeros(m)
    np.add.at(c, np.minimum(t.astype(int), m - 1), N[:, 1])
    k = np.hanning(43)[1:-1]
    k /= k.sum()
    sum1 = np.convolve(np.pad(c, 20), k, "valid")[:m] * 10                      # gewogen noten per seconde
    return np.clip((sum1 - 0.4) / 0.7, 0, 1)


def at(N, C, pos, hop=5):
    """((welke, leeftijd, gewicht, toon, hoogte) of None, duidelijkheid) op seconde `pos`, uit de noten van een heel nummer."""
    i = int(np.searchsorted(N[:, 0], pos * FPS, "right")) - 1 if len(N) else -1
    c = float(C[min(max(int(pos * FPS / hop), 0), len(C) - 1)]) if len(C) else 0.0
    if i < 0 or pos - N[i, 0] / FPS > 1.5:
        return None, c
    return (i, pos - N[i, 0] / FPS, *(float(q) for q in N[i, 1:3]), float(N[i, 3])), c


class Ear:
    """Hetzelfde terwijl de muziek speelt: elke noot is drie rijen na haar begin bekend."""

    def __init__(self):
        self.n, self.top, self.last, self.got = 0, None, None, []

    def frame(self, F, count):
        """Roep dit op voor elke nieuwe rij; `count` is het nummer van de laatste rij van F."""
        if len(F) < 2 * FPS:
            return
        self.n += 1
        if self.top is None or self.n % 50 == 0:
            self.top = np.percentile(F[-20 * FPS::3, 1:4], 95, axis=0) + 0.05
        s = onset(F[-70:], self.top)
        x = s[-4:] - np.median(s[6:])
        if not (x[1] > x[0] and x[1] >= x[2] and x[1] > 0.16):
            return
        at, v = count - 4, float(min(1.0, x[1] / 0.6))              # de top viel twee rijen geleden, de noot begon twee rijen eerder
        if self.last and at - self.last[0] < GAP * FPS:
            return
        self.last = (at, v, *key(F, len(F) - 5))
        self.got = [q for q in self.got if at - q[0] < 4 * FPS] + [(at, v)]

    def at(self, count):
        """Zoals at() hierboven, voor de noot van nu."""
        c = float(np.clip((sum(v for i, v in self.got if count - i < 4 * FPS) / 4 - 0.4) / 0.7, 0, 1))
        if not self.last or count - self.last[0] > 1.5 * FPS:
            return None, c
        return (self.last[0], (count - self.last[0]) / FPS, self.last[1], float(self.last[2]), self.last[3]), c
