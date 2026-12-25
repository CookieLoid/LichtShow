"""Two kinds of moments that make a calm song exciting: a voice or melody that swells for a moment, and a short drum
solo. Everything only looks back in time, so it works the same for a known song as for music playing for the first
time now."""
import numpy as np

from maths import percentile, quantile

import toll

FPS = 50
WARM = 3 * FPS  # in the first seconds there is nothing to compare with yet


def mean(x, n):
    """Average over the last n frames."""
    c = np.r_[0.0, np.cumsum(x, dtype=float)]
    i = np.arange(1, len(x) + 1)
    return (c[i] - c[np.maximum(i - n, 0)]) / np.minimum(i, n)


def back(x, n):
    return np.r_[np.full(min(n, len(x)), x[0]), x[:-n]] if len(x) > n else np.full(len(x), x[0])


def bloom(F):
    """How strongly the voice or melody is swelling now compared to the seconds before, 0..1. Drums or bass alone do
    not count."""
    F = np.asarray(F, float)
    v = 0.35 * F[:, 2] + F[:, 3] + 0.6 * F[:, 4]
    now, was = mean(v, 20), back(mean(v, 200), 25)
    rise = np.clip((now / (was + 0.06) - 1.25) / 0.45, 0, 1)
    held = np.clip((mean(v, 12) / (now + 1e-3) - 0.6) / 0.3, 0, 1)  # a single tick is not a held sound
    free = 1 - np.clip((mean(F[:, 1], 25) - 0.12) / 0.2, 0, 1)
    there = np.clip((mean(F[:, 0], 20) - 0.02) / 0.02, 0, 1)
    out = rise * held * free * there
    out[:WARM] = 0
    return out


def held(F):
    """Is there a long, held note or choir singing now while the strumming and hammering briefly drop away? 0..1. The
    volume does not have to rise."""
    F = np.asarray(F, float)
    f, v = F[:, 5:9].sum(1), 0.35 * F[:, 2] + F[:, 3] + 0.6 * F[:, 4]
    calm, busy = mean(f, 32), back(mean(f, 250), 32)
    # there must be something that drops away
    still = np.clip((0.86 - calm / (busy + 0.02)) / 0.22, 0, 1) * np.clip((busy - 0.12) / 0.08, 0, 1)
    full = np.clip((mean(v, 20) / (back(mean(v, 200), 32) + 0.05) - 0.82) / 0.2, 0, 1)
    # and the note does not die away
    even = np.clip((mean(v, 8) / (mean(v, 32) + 1e-3) - 0.75) / 0.2, 0, 1)
    free = 1 - np.clip((mean(F[:, 1], 32) - 0.2) / 0.15, 0, 1)
    out = still * full * even * free * np.clip((mean(F[:, 0], 20) - 0.02) / 0.02, 0, 1)
    out[:WARM] = 0
    return out


def voice(F):
    """Every moment where the voice or melody gets the attention: it swells or holds a long note."""
    return np.maximum(bloom(F), 0.65 * held(F))


def wall(F):
    """How full and intense the mids and highs sound, 0..1: a wall of guitars is powerful without any sharp hits in
    it."""
    F = np.asarray(F, float)
    return np.clip((mean(F[:, 3] + F[:, 4], 75) - 0.65) / 0.5, 0, 1)


def drums(F):
    """Hits of a short drum solo: (frame, power 0..1). Drums that come in where there was little low sound just
    before."""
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
        near = pk[max(0, i - 45):i].sum()  # a single hit is not a solo yet
        # a few very heavy hits, at most twelve seconds after the drums come in and before a steady beat runs: they
        # announce something
        solo = (heavy[i] and 1 <= heavy[max(0, i - 200):i].sum() and heavy[max(0, i - 400):i].sum() < 8
                and not heavy[max(0, i - 1000):max(0, i - 600)].any())
        w = max(rise[min(i + 5, len(F) - 1)] * min(1.0, 0.35 + 0.35 * near), 0.75 * solo)
        # a drum comes in: the low end jumps up. A consonant of a voice over a swelling note does not do that
        was = low[max(0, i - 6):i]
        w *= min(1.0, max(0.0, (low[i:i + 5].max() - was.min()) / (was.mean() + 0.1) - 0.42) / 0.25)
        if w > 0.25 and i - last >= 5:
            out.append((int(i), float(w)))
            last = i
    return out


class Watch:
    """The same moments for music playing now. A voice or a wall of guitars changes slowly: looking ten times per
    second is enough. A drum hit counts right away, but only where a hit just fell is there anything to
    recalculate."""

    def __init__(self):
        self.at = 0
        self.slow = -1
        self.voice = 0.0
        self.wall = 0.0
        self.high = 1e-06
        self.hit = None
        self.air = 0.0
        self.toll = 0.0

    def step(self, F, count, born):
        """F: the memory of the listening, `count`: how many frames there have been, `born`: where this song began."""
        if count == self.at:
            return
        new, self.at = max(1, count - self.at), count
        w = F[-min(len(F), max(count - born, 1), 1100):]
        if count // 5 != self.slow:
            self.slow = count // 5
            self.high = float(percentile(F[-400:, 8], 97)) + 1e-6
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
    """How floaty the music sounds now, 0..1, every half second over the last eight seconds: long notes and reverb
    that linger and flow into each other, without sharp attacks or ticking hihats. This is separate from how loud
    or powerful it is."""
    F, w = np.asarray(F, np.float32), 8 * FPS
    out = np.zeros(max(1, len(F) // step))
    if len(F) < w // 2:
        return out
    v = F[:, 2] + F[:, 3]
    dips = np.lib.stride_tricks.sliding_window_view(v, 30)[::10]
    floor = dips.min(1) / (dips.max(1) + 1e-6)  # how much keeps sounding between two attacks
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
    """What dropped away in the `span` frames before frame `i` compared to the ten seconds before that, as (bare,
    gap), each 0..1. Bare: bass and kick are gone and a voice or melody remains. Gap: the rolls drop away too, as
    often just before a drop. If it lasts longer, it becomes the new normal and this sinks away by itself."""
    now, old = F[max(0, i - span):i], F[max(0, i - span - 10 * FPS):max(0, i - span)]
    if len(old) < 4 * FPS or len(now) < span:
        return 0.0, 0.0
    vol, bass = quantile(old[:, 0], 0.6), quantile(old[:, 1], 0.6)
    kick, rest = quantile(old[:, 5], 0.97), quantile(old[:, 6] + old[:, 8], 0.97)
    if vol < 0.02 or kick < 0.1:
        return 0.0, 0.0
    still = np.clip((0.55 - now[:, 5].max() / kick) / 0.2, 0, 1)
    low = np.clip((0.45 - now[:, 1].mean() / max(bass, 0.05)) / 0.17, 0, 1) if bass > 0.08 else 0.0
    roll = (now[:, 6] + now[:, 8]).max() / max(rest, 0.1)
    soft = np.clip((0.6 - now[:, 0].mean() / vol) / 0.2, 0, 1) * np.clip((0.7 - roll) / 0.25, 0, 1)
    # the music is back: do not wait until the whole beat is full again
    soft *= np.clip((0.95 - now[-4:, 0].mean() / vol) / 0.2, 0, 1)
    return float(still * max(low, soft)), float(still * max(soft, low * np.clip((0.5 - roll) / 0.2, 0, 1)))


def span_of(bpm):
    """Listen for one beat: between two ordinary kicks nothing has dropped away yet."""
    return int(FPS * min(0.95, max(0.45, 60 / max(bpm, 40) * 1.05)))


def bare(F, bpm):
    """(bare, gap) for a whole song, per 0.1 s, right from the point where the rhythm drops away until it comes back.
    A single hit in the middle of a bare part does not break it, an ordinary rest of one beat does not count, and
    what happens all the time is simply part of the rhythm."""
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
