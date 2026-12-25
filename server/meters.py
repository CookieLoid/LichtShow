"""What the music looks like right now: a spectrum of 48 bars from low to high, and how hard the kick just hit.
Separate from the analysis, so it only serves the page."""
import numpy as np

from maths import percentile

SR, HOP, KEEP, N = 22050, 441, 400, 48          # 50 rows per second, 8 seconds of history, 48 bars
LOW, HIGH = 36.0, 10500.0
EDGE = LOW * (HIGH / LOW) ** (np.arange(N + 1) / N)
MID = np.sqrt(EDGE[1:] * EDGE[:-1])


def _weights(size):
    """Maps the FFT bins onto the bars. Low bars are narrower than one bin, so they take a share of their neighbours.
    """
    f, W = np.fft.rfftfreq(size, 1 / SR), np.zeros((N, size // 2 + 1), np.float32)
    df = f[1]
    for i in range(N):
        a, b = EDGE[i], EDGE[i + 1]
        if b - a < 1.5 * df:
            W[i] = np.clip(1 - np.abs(f - MID[i]) / df, 0, 1)
        else:
            W[i] = np.clip((np.minimum(f + df / 2, b) - np.maximum(f - df / 2, a)) / df, 0, 1)
    return W / np.maximum(W.sum(1, keepdims=True), 1e-6)


def scale(rows, tilt=3.0):
    """Heights 0..100 of the last moment. Every bar is measured against its own loudest recent moments, mixed with the
    loudest part of the whole."""
    # high tones carry less energy but sound just as loud
    q = 20 * np.log10(np.asarray(rows, np.float32) + 1e-6) + tilt * np.log2(MID / 1000)
    top = percentile(q, 97, axis=0)
    all_ = top.max()
    if all_ < -62:
        return [0] * N
    top = np.maximum(0.6 * top + 0.4 * all_, all_ - 26)
    now = q[-3:].max(0)
    return [int(v) for v in np.clip(100 * (now - top + 30) / 30, 0, 100) ** 1.15 / 100 ** 0.15]


def punch(rise):
    """0..100: jumps on every kick and falls back within a fifth of a second."""
    k = np.asarray(rise[-12:], float) / (percentile(rise, 98) + 1e-9)
    k = np.where(k > 0.35, np.minimum(k, 1), 0) * np.exp(-np.arange(len(k))[::-1] / 3.5)
    return int(100 * k.max()) if len(k) and np.max(rise) > 0.02 else 0


class Meters:
    def __init__(self):
        self.buf = np.zeros(2048 - HOP, np.float32)
        self.rows = np.zeros((0, N), np.float32)
        self.rise = np.zeros(0)
        self.prev = []
        self.W, self.win, self.ref = _weights(2048), np.hanning(2048).astype(np.float32), 1e-3
        self.low = MID < 115

    def feed(self, x):
        self.buf = np.concatenate([self.buf, np.asarray(x, np.float32)])
        m = (len(self.buf) - 2048) // HOP + 1
        if m <= 0:
            return
        m, skip = min(m, KEEP), max(0, m - KEEP)
        w = np.lib.stride_tricks.sliding_window_view(self.buf, 2048)[skip * HOP::HOP][:m]
        rows = (np.sqrt((np.abs(np.fft.rfft(w * self.win, axis=1)) ** 2) @ self.W.T) / 512 if w.any()
                else np.zeros((m, N)))  # exact silence
        self.buf = self.buf[(skip + m) * HOP:]
        for r in rows:
            low = float(np.sqrt((r[self.low] ** 2).mean()))
            self.ref = max(self.ref * 0.999, low, 1e-2)
            now = np.log1p(12 * low / self.ref)
            self.rise = np.append(self.rise, max(now - min(self.prev), 0) if self.prev else 0.0)[-KEEP:]
            self.prev = (self.prev + [now])[-3:]
        self.rows = np.concatenate([self.rows, rows.astype(np.float32)])[-KEEP:]

    def read(self):
        """(bars, kick)"""
        return (scale(self.rows), punch(self.rise)) if len(self.rows) >= 20 else ([0] * N, 0)


def from_features(F):
    """The same picture from a stored analysis, for a known song that plays without sound reaching the server. It only
    holds four bands and the twelve notes, so the bars in between follow the notes."""
    F = np.asarray(F[-KEEP:], np.float32)
    if len(F) < 20:
        return [0] * N, 0
    at = np.log2(np.array([75.0, 250.0, 1200.0, 6000.0]))
    lv = (np.array([np.interp(np.log2(MID), at, r) for r in F[-3:, 1:5]]).max(0) / (percentile(F[:, 1:5], 97)
            + 1e-6))
    note = F[-3:, 9:21].mean(0)
    note = note / (note.max() + 1e-6)
    k = note[np.round(12 * np.log2(MID / 261.63)).astype(int) % 12]
    body = np.exp(-((np.log2(MID) - np.log2(700)) / 1.9) ** 2)
    return [int(v) for v in np.clip(100 * lv * (1 - 0.45 * body * (1 - k)), 0, 100)], punch(F[:, 5])
