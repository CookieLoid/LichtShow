"""What real lamps can take: how fast they may flash or change, and small helpers for picking lamps and mixing
colours."""
import colorsys
import random

import numpy as np


LAMP_HZ = 4.0  # fixed safety limit: one and the same lamp may flash at most this often, whatever the music does


def auto_palette(step, sat=1.0):
    h = (step * 0.381966) % 1
    k = [0, 0.5, 0.08] if step % 2 else [0, 1 / 3, 2 / 3]
    return [colorsys.hsv_to_rgb((h + d) % 1, sat, 1) for d in k]


def brightest(a, b):
    """Per lamp the brighter of two layers. Adding colours would for example turn red and blue-green into unwanted
    white."""
    return np.where(a.max(1, keepdims=True) >= b.max(1, keepdims=True), a, b)


def fade(a, b, k):
    """From colour a to colour b. If they are far apart, the light dips briefly and the colour switches there,
    without a jump in brightness: mixing halfway gives pale or muddy light."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    mix = a * (1 - k) + b * k
    ma, mb = a.max(-1, keepdims=True), b.max(-1, keepdims=True)
    far = np.where((ma > 0.05) & (mb > 0.05),
            np.abs(a / np.maximum(ma, 1e-6) - b / np.maximum(mb, 1e-6)).max(-1, keepdims=True), 0.0) > 0.5
    hue = np.where(k < 0.5, a / np.maximum(ma, 1e-6), b / np.maximum(mb, 1e-6))
    turn = hue * (ma * (1 - k) + mb * k) * (0.6 + 0.4 * np.abs(2 * k - 1))
    return np.where(far, turn, mix)


def beat_sub(bps, want, max_hz):
    """Highest number of flashes per beat (1, 2, 3 or 4) that is asked for and fits within the limit."""
    return max([k for k in (1, 2, 3, 4) if k <= want and bps * k <= max_hz * 1.02], default=1)


def ladder(bps, max_hz, low=0.5):
    """Allowed speeds in flashes per beat, from slow to fast. If 2 per beat does not fit, then 3 per 2 beats."""
    ok = [k for k in (0.5, 1, 1.5, 2, 3, 4) if k >= low and (k <= 1 or bps * k <= max_hz * 1.02)]
    return [k for k in ok if k != 1.5 or 2 not in ok]


def many(n, k):
    """How many lamps join in together: k with six lamps, proportionally more with more lamps, but never more than
    half."""
    return k if n <= 6 else min(max(k, round(k * n / 6)), n // 2)


def flash_group(step, n, k=1):
    """Lamps for strobe flash number `step`: one at a time (or k), in a changing order without repeats."""
    def order(c):
        o = list(range(n))
        random.Random(c).shuffle(o)
        return o
    o = order(step // n)
    if n > 2 and o[0] == order(step // n - 1)[-1]:
        o[0], o[1] = o[1], o[0]
    return np.isin(np.arange(n), [o[(step + j * (n // 2)) % n] for j in range(min(k, max(1, n // 2)))])


class FlashLimiter:
    """Limits per lamp how often the brightness may jump up strongly."""

    def __init__(self, step=0.25):
        self.step = step  # a rise bigger than this counts as a flash
        self.low = self.last = self.lum = None

    def apply(self, rgb, now, max_hz):
        lum = rgb.max(1)
        if self.lum is None or len(self.lum) != len(lum):
            self.lum, self.low = lum.copy(), lum.copy()
            self.last = np.full(len(lum), -9.0)
            return rgb
        out = rgb.copy()
        for i in range(len(lum)):
            self.low[i] = min(self.low[i], self.lum[i])
            if lum[i] - self.low[i] > self.step:
                if self.lum[i] - self.low[i] <= self.step:  # start of a new flash
                    if now - self.last[i] < 0.9 / max_hz:
                        cap = self.low[i] + self.step
                        out[i] *= cap / lum[i]
                        self.lum[i] = cap
                        continue
                    self.last[i] = now
            if lum[i] < self.lum[i] - 0.02:
                self.low[i] = lum[i]
            self.lum[i] = lum[i]
        return out


class Brake:
    """The brake of Focus: how fast one lamp, and all lamps together on average, may change in light at most.
    Whatever is asked."""

    def __init__(self):
        self.last = None

    def apply(self, rgb, dt, lamp, room):
        if self.last is None or len(self.last) != len(rgb):
            # if something new starts, the light comes up calmly from dark; with a lamp more or less it carries on
            # from now
            self.last = (self.last[np.round(np.linspace(0, len(self.last) - 1, len(rgb))).astype(int)]
                    if self.last is not None and len(self.last) and len(rgb) else np.zeros((len(rgb), 3)))
        d = np.asarray(rgb, float) - self.last
        # straight line from colour to colour
        d *= np.minimum(1, lamp * dt / np.maximum(np.abs(d).max(1, keepdims=True), 1e-9))
        d *= min(1.0, room * dt / max(float(np.abs(d).max(1).mean()) if len(d) else 0.0, 1e-9))
        self.last = self.last + d
        return self.last


def focus_pace(intensity):
    """Top speed in Focus, in full brightnesses per second: (per lamp, the whole room). A higher mode moves more, but
    even on High a quarter more or less light still takes half a second: that is swaying, not flashing."""
    v = float(np.interp(intensity, (0.1, 0.4, 1.0, 1.3), (0.22, 0.3, 0.4, 0.48)))
    return v, 0.7 * v
