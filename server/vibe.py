"""How energetic does this moment sound, and how good is this build-up? The same measures for a known song and by
ear.

About twenty possible measures were compared on hundreds of songs, each time on songs nothing had been tuned on.
Almost everything was already in volume, bass and attacks. This is what really added something:
- a wall of sound: loud, noisy and without separate hits is power too, like distorted guitars in a chorus;
- brightness: in a real build-up the sound shifts upwards (bass gone, highs open) and keeps shifting;
- noise: the less you hear separate notes, the fuller the tension."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

FPS, ROW, SPAN = 50, 25, 100  # one row per half second, each over the last two seconds
LOUD, BASS, BRIGHT, NOISE, SHARP = range(5)
LEAST = np.array([0.05, 0.05, 0.15, 0.03, 0.1])  # differences smaller than this say nothing
# what each part is worth; learned from real run-ups versus calm without a drop
WEIGH = dict(bright=3.3, climb=1.4, noise=0.9, long=0.15)
MID, WIDE = 4.0, 0.8  # this is how an average build-up in dance music scores, and how far they spread


def rows(F):
    """(n, 5): volume, bass, brightness (0 = all low, 3 = all high), noise (0 = a pure note, 1 = all pitches equally
    strong) and how separate the hits sound."""
    F = np.asarray(F, np.float32)
    n = len(F) // ROW
    if not n:
        return np.zeros((0, 5), np.float32)
    G = np.concatenate([np.zeros((SPAN - ROW, F.shape[1]), np.float32), F[:n * ROW]])
    view = lambda x: sliding_window_view(x, SPAN, axis=0)[::ROW]
    c = G[:, 9:21] / (G[:, 9:21].sum(1, keepdims=True) + 1e-3)
    lv, on = view(G[:, 1:5]).mean(2), view(np.minimum(G[:, 5:9], 3).sum(1))
    return np.stack([view(G[:, 0]).mean(1), np.percentile(view(G[:, 1]), 88, axis=1),
            lv @ np.arange(4) / (lv.sum(1) + 1e-3),
                     view(-(c * np.log(c + 1e-6)).sum(1)).mean(1) / np.log(12),
                         np.percentile(on, 95, axis=1) - np.median(on, axis=1)],
                         1).astype(
                         np.float32)


def place(H, now=None):
    """Where each row stands between the lowest and the highest of this song, 0..1. `now`: only these rows."""
    live = H[H[:, LOUD] > 1e-3]
    lo, hi = np.percentile(live if len(live) > 8 else H, [8, 92], axis=0)
    return np.clip(((H if now is None else now) - lo) / np.maximum(hi - lo, LEAST), -0.2, 1.2)


def wall(H, Z, top):
    """A wall of sound, 0..1: loud and noisy, without separate hits sticking out. `top`: the loudest of this song."""
    return (np.clip(H[:, LOUD] / (top + 1e-6), 0, 1) * np.clip(Z[:, NOISE], 0, 1)
            * np.clip((1.2 - H[:, SHARP]) / 0.6, 0, 1))


def parts(Z, per):
    """The parts of a build-up that ends with the last row of Z, over sixteen beats. `per`: frames per beat."""
    k = max(4, int(round(16 * per / ROW)))
    w = Z[-k:]
    q, b = max(1, len(w) // 4), w[:, BRIGHT]
    bass = np.flatnonzero(Z[:-1, BASS] > 0.45)
    gone = (len(Z) - 2 - (bass[-1] if len(bass) else -1)) * ROW / per  # how many beats the bass has been gone
    return dict(bright=float(b.mean()), climb=float(b[-q:].mean() - b[:q].mean()), noise=float(w[:, NOISE].mean()),
            long=float(np.log1p(max(gone, 0))))


def quality(p):
    """How good that build-up is, 0..1; an average build-up in dance music is at 0.5."""
    x = (sum(WEIGH[k] * v for k, v in p.items()) - MID) / WIDE
    return float(1 / (1 + np.exp(-np.clip(x, -30, 30))))


def rate(Z, end, per):
    """How good is the build-up that ends at `end` (s)? What the music does in the last breath before the drop does
    not count."""
    k = int(min(end / 0.5, len(Z)))
    return quality(parts(Z[:k], per * FPS)) if k >= 12 else 0.5


class Feel:
    """The same by ear: twice per second a row is added, compared with everything that has been heard of this song."""
    KEEP = 1200  # at most ten minutes of memory

    def __init__(self):
        self.reset()

    def reset(self):
        self.H, self.wall, self.good = np.zeros((0, 5), np.float32), np.zeros(0), 0.5

    def step(self, F, per):
        """`F` ends now and is at least two seconds long, `per`: frames per beat."""
        self.H = np.concatenate([self.H[1 - self.KEEP:], rows(F[-SPAN:])[-1:]])
        Z = place(self.H)
        self.wall = wall(self.H, Z, np.percentile(self.H[:, LOUD], 96))
        # in the first twenty seconds there is still little to compare with: then it stays at average
        if len(self.H) >= 12:
            q = 0.5 + (quality(parts(Z, per)) - 0.5) * min(1.0, len(self.H) / 40)
            self.good += 0.25 * (q - self.good)
