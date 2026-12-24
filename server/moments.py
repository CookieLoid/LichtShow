"""Twee soorten momenten die een rustig nummer spannend maken: een stem of melodie die even opzwelt, en een korte drumsolo.
Alles kijkt enkel terug in de tijd, dus het werkt hetzelfde voor een bekend nummer als voor muziek die nu voor het eerst speelt."""
import numpy as np

import toll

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
    # er moet wel iets zijn dat wegvalt
    still = np.clip((0.86 - calm / (busy + 0.02)) / 0.22, 0, 1) * np.clip((busy - 0.12) / 0.08, 0, 1)
    full = np.clip((mean(v, 20) / (back(mean(v, 200), 32) + 0.05) - 0.82) / 0.2, 0, 1)
    # en de toon sterft niet uit
    even = np.clip((mean(v, 8) / (mean(v, 32) + 1e-3) - 0.75) / 0.2, 0, 1)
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
        # enkele heel zware slagen, hoogstens twaalf seconden nadat de drums invallen en voor er een vaste beat loopt:
        # ze kondigen iets aan
        solo = (heavy[i] and 1 <= heavy[max(0, i - 200):i].sum() and heavy[max(0, i - 400):i].sum() < 8
                and not heavy[max(0, i - 1000):max(0, i - 600)].any())
        w = max(rise[min(i + 5, len(F) - 1)] * min(1.0, 0.35 + 0.35 * near), 0.75 * solo)
        # een trommel slaat in: het laag springt op. Een medeklinker van een stem boven een aanzwellende toon doet dat
        # niet
        was = low[max(0, i - 6):i]
        w *= min(1.0, max(0.0, (low[i:i + 5].max() - was.min()) / (was.mean() + 0.1) - 0.42) / 0.25)
        if w > 0.25 and i - last >= 5:
            out.append((int(i), float(w)))
            last = i
    return out


class Watch:
    """Dezelfde momenten bij muziek die nu speelt. Een stem of een muur van gitaren verandert traag: tien keer per seconde kijken is genoeg.
    Een drumslag telt meteen, maar enkel waar er net een slag viel is er iets te herrekenen."""

    def __init__(self):
        self.at, self.slow, self.voice, self.wall, self.high, self.hit, self.air, self.toll = 0, -1, 0.0, 0.0, 1e-6, None, 0.0, 0.0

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
            self.toll = toll.now(F[-min(len(F), max(count - born, 1)):])
            if self.slow % 5 == 0:
                self.air = float(airy(w[-8 * FPS:], len(w[-8 * FPS:]))[-1])
            self.voice = float(voice(w[-320:])[-1]) if len(w) > WARM else 0.0
        if len(w) <= WARM:
            self.hit = None
            return
        f = w[-new - 8:, 5] + w[-new - 8:, 6]
        if ((f[1:-1] > f[:-2]) & (f[1:-1] >= f[2:]) & (f[1:-1] > 0.22)).any():
            h = drums(w)
            self.hit = (count - len(w) + h[-1][0], h[-1][1]) if h else None


def airy(F, step=25):
    """Hoe zweverig de muziek nu klinkt, 0..1, elke halve seconde over de laatste acht seconden: lange tonen en galm die blijven hangen en in
    elkaar overvloeien, zonder scherpe aanslagen of tikkende hihats. Dat staat los van hoe luid of krachtig het is."""
    F, w = np.asarray(F, np.float32), 8 * FPS
    out = np.zeros(max(1, len(F) // step))
    if len(F) < w // 2:
        return out
    v = F[:, 2] + F[:, 3]
    dips = np.lib.stride_tricks.sliding_window_view(v, 30)[::10]
    floor = dips.min(1) / (dips.max(1) + 1e-6)          # hoeveel er tussen twee aanslagen blijft klinken
    move, loud = np.cumsum(np.r_[0, 0, np.abs(np.diff(v))]), np.cumsum(np.r_[0, v])
    for j in range(len(out)):
        b = min((j + 1) * step, len(F))
        a = max(0, b - w)
        if b - a < w // 2 or (loud[b] - loud[a]) / (b - a) < 0.02:
            continue
        keep, rough = np.median(floor[a // 10:max(a // 10 + 1, (b - 30) // 10)]), (move[b] - move[a]) / (loud[b]
                - loud[a])
        hat = np.partition(F[a:b, 8], int(0.9 * (b - a)))[int(0.9 * (b - a))]
        out[j] = (np.clip((keep - 0.30) / 0.14, 0, 1) * np.clip((0.165 - rough) / 0.04, 0, 1)
                * np.clip((0.30 - hat) / 0.12, 0, 1))
    return out


def gone(F, i, span):
    """Wat er in de `span` beelden voor beeld `i` wegviel tegenover de tien seconden ervoor, als (kaal, gat), elk 0..1. Kaal: bas en kick zijn weg en
    er blijft een stem of melodie over. Gat: ook de roffels vallen weg, zoals vaak vlak voor een drop. Duurt het langer, dan wordt
    dat het nieuwe gewoon en zakt dit vanzelf weer weg."""
    now, old = F[max(0, i - span):i], F[max(0, i - span - 10 * FPS):max(0, i - span)]
    if len(old) < 4 * FPS or len(now) < span:
        return 0.0, 0.0
    vol, bass = np.quantile(old[:, 0], 0.6), np.quantile(old[:, 1], 0.6)
    kick, rest = np.quantile(old[:, 5], 0.97), np.quantile(old[:, 6] + old[:, 8], 0.97)
    if vol < 0.02 or kick < 0.1:
        return 0.0, 0.0
    still = np.clip((0.55 - now[:, 5].max() / kick) / 0.2, 0, 1)
    low = np.clip((0.45 - now[:, 1].mean() / max(bass, 0.05)) / 0.17, 0, 1) if bass > 0.08 else 0.0
    roll = (now[:, 6] + now[:, 8]).max() / max(rest, 0.1)
    soft = np.clip((0.6 - now[:, 0].mean() / vol) / 0.2, 0, 1) * np.clip((0.7 - roll) / 0.25, 0, 1)
    return float(still * max(low, soft)), float(still * max(soft, low * np.clip((0.5 - roll) / 0.2, 0, 1)))


def span_of(bpm):
    """Een tel lang luisteren: tussen twee gewone kicks is er nog niets weggevallen."""
    return int(FPS * min(0.95, max(0.45, 60 / max(bpm, 40) * 1.05)))


def bare(F, bpm):
    """(kaal, gat) voor een heel nummer, per 0,1 s, meteen vanaf het punt waar het ritme wegvalt tot waar het terugkomt. Een losse klap midden in een
    kaal stuk breekt het niet, een gewone rust van een tel telt niet, en wat om de haverklap gebeurt, hoort gewoon bij het ritme."""
    F, w = np.asarray(F, np.float32), span_of(bpm)
    g = np.array([gone(F, i, w) for i in range(0, len(F), 5)]).reshape(-1, 2)
    if len(g) < 10:
        return np.zeros((2, 1))
    k = int(round(w / 5))
    kaal, gat = np.array([g[i:i + k].max(0) for i in range(len(g))]).T
    kaal = np.array([max(kaal[i], min(kaal[max(0, i - 4):i + 1].max(), kaal[i:i + 5].max()))
            for i in range(len(kaal))])
    on = np.flatnonzero(np.diff(np.r_[0, kaal > 0.5, 0]))
    for a, b in zip(on[::2], on[1::2]):
        if b - a < 11:
            kaal[max(0, a - 3):b + 3] = 0
    return np.stack((kaal * min(1.0, 0.16 / max(float((kaal > 0.5).mean()), 1e-6)), gat))
