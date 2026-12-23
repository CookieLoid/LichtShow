"""Twee soorten momenten die een rustig nummer spannend maken: een stem of melodie die even opzwelt, en een korte drumsolo.
Alles kijkt enkel terug in de tijd, dus het werkt hetzelfde voor een bekend nummer als voor muziek die nu voor het eerst speelt."""
import numpy as np

FPS = 50
WARM = 3 * FPS     # in de eerste seconden is er nog niets om mee te vergelijken


def mean(x, n):
    """Gemiddelde over de laatste n beelden."""
    c = np.r_[0.0, np.cumsum(x, dtype=float)]
    i = np.arange(1, len(x) + 1)
    return (c[i] - c[np.maximum(i - n, 0)]) / np.minimum(i, n)


def back(x, n):
    return np.r_[np.full(min(n, len(x)), x[0]), x[:-n]] if len(x) > n else np.full(len(x), x[0])


def bloom(F):
    """Hoe sterk de stem of melodie nu opzwelt tegenover de seconden ervoor, 0..1. Drums of bas alleen tellen niet."""
    F = np.asarray(F, float)
    v = 0.35 * F[:, 2] + F[:, 3] + 0.6 * F[:, 4]
    now, was = mean(v, 20), back(mean(v, 200), 25)
    rise = np.clip((now / (was + 0.06) - 1.25) / 0.45, 0, 1)
    held = np.clip((mean(v, 12) / (now + 1e-3) - 0.6) / 0.3, 0, 1)          # een losse tik is geen aangehouden klank
    free = 1 - np.clip((mean(F[:, 1], 25) - 0.12) / 0.2, 0, 1)
    there = np.clip((mean(F[:, 0], 20) - 0.02) / 0.02, 0, 1)
    out = rise * held * free * there
    out[:WARM] = 0
    return out


def held(F):
    """Klinkt er nu een lange, aangehouden toon of samenzang terwijl het getokkel en gehamer even wegvalt? 0..1. Het volume hoeft niet te stijgen."""
    F = np.asarray(F, float)
    f, v = F[:, 5:9].sum(1), 0.35 * F[:, 2] + F[:, 3] + 0.6 * F[:, 4]
    calm, busy = mean(f, 32), back(mean(f, 250), 32)
    still = np.clip((0.86 - calm / (busy + 0.02)) / 0.22, 0, 1) * np.clip((busy - 0.12) / 0.08, 0, 1)       # er moet wel iets zijn dat wegvalt
    full = np.clip((mean(v, 20) / (back(mean(v, 200), 32) + 0.05) - 0.82) / 0.2, 0, 1)
    even = np.clip((mean(v, 8) / (mean(v, 32) + 1e-3) - 0.75) / 0.2, 0, 1)                                 # en de toon sterft niet uit
    free = 1 - np.clip((mean(F[:, 1], 32) - 0.2) / 0.15, 0, 1)
    out = still * full * even * free * np.clip((mean(F[:, 0], 20) - 0.02) / 0.02, 0, 1)
    out[:WARM] = 0
    return out


def voice(F):
    """Elk moment waarop de stem of melodie de aandacht krijgt: ze zwelt op of houdt een lange toon aan."""
    return np.maximum(bloom(F), 0.65 * held(F))


def wall(F):
    """Hoe vol en fel het midden en hoog klinken, 0..1: een muur van gitaren is krachtig zonder dat er scherpe slagen in zitten."""
    F = np.asarray(F, float)
    return np.clip((mean(F[:, 3] + F[:, 4], 75) - 0.65) / 0.5, 0, 1)


def drums(F):
    """Slagen van een korte drumsolo: (beeld, kracht 0..1). Trommels die invallen waar er net nog weinig laag geluid was."""
    F = np.asarray(F, float)
    if len(F) < 100:
        return []
    f = F[:, 5] + F[:, 6]
    low = F[:, 1] + F[:, 2]
    top = np.maximum(mean(f, 400) * 2.2, 0.22)
    pk = np.r_[False, (f[1:-1] > f[:-2]) & (f[1:-1] >= f[2:]) & (f[1:-1] > top[1:-1]), False]
    rise = np.clip((mean(low, 30) / (back(mean(low, 200), 40) + 0.08) - 1.35) / 0.8, 0, 1)
    heavy = pk & (f > np.maximum(3.2 * mean(f, 400), 0.75))
    out, last = [], -9
    for i in np.flatnonzero(pk):
        if i < WARM:
            continue
        near = pk[max(0, i - 45):i].sum()                 # een losse klap is nog geen solo
        # enkele heel zware slagen, hoogstens twaalf seconden nadat de drums invallen en voor er een vaste beat loopt: ze kondigen iets aan
        solo = heavy[i] and 1 <= heavy[max(0, i - 200):i].sum() and heavy[max(0, i - 400):i].sum() < 8 and not heavy[max(0, i - 1000):max(0, i - 600)].any()
        w = max(rise[min(i + 5, len(F) - 1)] * min(1.0, 0.35 + 0.35 * near), 0.75 * solo)
        if w > 0.25 and i - last >= 5:
            out.append((int(i), float(w)))
            last = i
    return out


class Watch:
    """Dezelfde momenten bij muziek die nu speelt. Een stem of een muur van gitaren verandert traag: tien keer per seconde kijken is genoeg.
    Een drumslag telt meteen, maar enkel waar er net een slag viel is er iets te herrekenen."""

    def __init__(self):
        self.at, self.slow, self.voice, self.wall, self.high, self.hit = 0, -1, 0.0, 0.0, 1e-6, None

    def step(self, F, count, born):
        """F: het geheugen van het gehoor, `count`: hoeveel beelden er al waren, `born`: waar dit nummer begon."""
        if count == self.at:
            return
        new, self.at = max(1, count - self.at), count
        w = F[-min(len(F), max(count - born, 1), 1100):]
        if count // 5 != self.slow:
            self.slow = count // 5
            self.high = float(np.percentile(F[-400:, 8], 97)) + 1e-6
            self.wall = float(wall(F[-100:])[-1])
            self.voice = float(voice(w[-320:])[-1]) if len(w) > WARM else 0.0
        if len(w) <= WARM:
            self.hit = None
            return
        f = w[-new - 8:, 5] + w[-new - 8:, 6]
        if ((f[1:-1] > f[:-2]) & (f[1:-1] >= f[2:]) & (f[1:-1] > 0.22)).any():
            h = drums(w)
            self.hit = (count - len(w) + h[-1][0], h[-1][1]) if h else None
