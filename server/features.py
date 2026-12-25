"""What the show hears: sound turned into 21 numbers per frame, 50 times a second."""
import numpy as np


SR, HOP, WIN, FPS = 22050, 441, 1024, 50
# 24 smalle banden, samengevat in vier groepen: bas, laag-midden, midden, hoog
EDGES = np.geomspace(30, 10000, 25)
GROUPS = [slice(0, 7), slice(7, 12), slice(12, 18), slice(18, 24)]
# Columns of a feature row: 0 = volume, 1-4 = level per group, 5-8 = onset (flux) per group, 9-20 = strength of the
# 12 notes (chroma), to tell repeating bars apart
NF = 21
ONSET_W = np.array([7, 5, 6, 6]) / 24


class Extractor:
    """Turns PCM (float, mono, 22050 Hz) into 50 feature rows per second."""

    def __init__(self):
        self.buf = np.zeros(WIN - HOP, np.float32)
        self.win = np.hanning(WIN).astype(np.float32)
        f = np.fft.rfftfreq(WIN, 1 / SR)
        self.M = np.zeros((24, len(f)), np.float32)
        for i, (a, b) in enumerate(zip(EDGES[:-1], EDGES[1:])):
            k = np.where((f >= a) & (f < b))[0]
            k = k if len(k) else [np.abs(f - (a * b) ** 0.5).argmin()]
            self.M[i, k] = 1 / len(k)
        # Each band has its own volume control: this way the analysis also works with little bass or through a
        # microphone
        self.bref, self.gref = np.zeros(24), np.zeros(4)
        self.prev = []
        ton = np.where((f >= 180) & (f < 2200))[0]
        self.chroma = np.zeros((12, len(f)), np.float32)
        self.chroma[np.round(12 * np.log2(f[ton] / 440)).astype(int) % 12, ton] = 1
        self.ref = 1e-3  # automatic volume control, so microphone and PC audio are comparable

    def feed(self, x):
        self.buf = np.concatenate([self.buf, np.asarray(x, np.float32)])
        rows = []
        while len(self.buf) >= WIN:
            w = self.buf[:WIN]
            self.buf = self.buf[HOP:]
            if not w.any():  # exact silence: the row is all zeros, only the volume control moves on
                self.ref = max(self.ref * 0.9995, 1e-2)
                self.bref, self.gref = self.bref * 0.9985, self.gref * 0.9998
                self.prev = (self.prev + [np.zeros(24)])[-2:]
                rows.append(np.zeros(NF))
                continue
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


LONG = 30  # seconds
