"""Which notes does the riff or melody play? While the beat leads, the lamps follow that. When it falls away or is
not there yet, there is often a run, a bass line or a melody that gets the attention. This layer finds those
notes, with their pitch: the same note will get the same lamp, so a riff that comes back is also seen coming back.
Continuous sounds without a clear start give nothing."""
import numpy as np

from maths import clamp, percentile

FPS, GAP = 50, 0.17  # notes closer together than 0.17 s belong together


def onset(F, top):
    """Per row how strongly a new note starts: something suddenly gets louder, or the sound jumps to another note."""
    F = np.asarray(F, np.float32)
    lv = np.minimum(F[:, 1:4] / top, 1.3)
    up = np.zeros(len(F))
    if len(F) < 12:
        return up
    rise = np.maximum(lv[6:] - np.minimum(lv[:-6], lv[3:-3]), 0)  # over 0.12 s
    c = F[:, 9:21] / (np.linalg.norm(F[:, 9:21], axis=1, keepdims=True) + 0.15)
    turn = np.clip(1 - (c[6:] * c[:-6]).sum(1), 0, 1) * lv[6:].max(1)
    up[6:] = 0.8 * rise.max(1) + 0.4 * rise.mean(1) + 0.5 * turn
    up[4:] = 0.6 * up[4:] + 0.4 * F[4:, 5:8].max(1) * np.minimum(1, lv[4:].max(1) * 1.5)
    return up


def key(F, i):
    """Note of the note that starts on row i: (pitch class 0..11, height 0..1)."""
    f = F[i + 1:i + 9]
    if len(f) < 3:
        return 0, 0.5
    lv = f[:, 1:5].mean(0)
    return int(f[:, 9:21].mean(0).argmax()), float((lv * (0.0, 0.35, 0.75, 1.0)).sum() / (lv.sum() + 1e-6))


def notes(F, top=None):
    """All notes: rows (row in F, weight 0..1, pitch class, height)."""
    F = np.asarray(F, np.float32)
    if len(F) < 2 * FPS:
        return np.zeros((0, 4))
    top = percentile(F[::3, 1:4], 95, axis=0) + 0.05 if top is None else top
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
    """How clearly there are notes to follow, 0..1, ten times a second: enough firm attacks, but no drum roll or wall
    of sound."""
    m = n // hop + 1
    if not len(N):
        return np.zeros(m)
    t, c = N[:, 0] / hop, np.zeros(m)
    np.add.at(c, np.minimum(t.astype(int), m - 1), N[:, 1])
    k = np.hanning(43)[1:-1]
    k /= k.sum()
    sum1 = np.convolve(np.pad(c, 20), k, "valid")[:m] * 10  # weighted notes per second
    return np.clip((sum1 - 0.4) / 0.7, 0, 1)


def at(N, C, pos, hop=5):
    """((which, age, weight, note, height) or None, clarity) at second `pos`, from the notes of a whole song."""
    i = int(np.searchsorted(N[:, 0], pos * FPS, "right")) - 1 if len(N) else -1
    c = float(C[min(max(int(pos * FPS / hop), 0), len(C) - 1)]) if len(C) else 0.0
    if i < 0 or pos - N[i, 0] / FPS > 1.5:
        return None, c
    return (i, pos - N[i, 0] / FPS, *(float(q) for q in N[i, 1:3]), float(N[i, 3])), c


class Ear:
    """The same while the music plays: every note is known three rows after its start."""

    def __init__(self):
        self.n = 0
        self.top = None
        self.last = None
        self.got = []

    def frame(self, F, count):
        """Call this for every new row; `count` is the number of the last row of F."""
        if len(F) < 2 * FPS:
            return
        self.n += 1
        if self.top is None or self.n % 50 == 0:
            self.top = percentile(F[-20 * FPS::3, 1:4], 95, axis=0) + 0.05
        if not F[-70:].any():
            return  # silence has no notes
        s = onset(F[-70:], self.top)
        x = s[-4:] - np.median(s[6:])
        if not (x[1] > x[0] and x[1] >= x[2] and x[1] > 0.16):
            return
        # the peak fell two rows ago, the note started two rows earlier
        at, v = count - 4, float(min(1.0, x[1] / 0.6))
        if self.last and at - self.last[0] < GAP * FPS:
            return
        self.last = (at, v, *key(F, len(F) - 5))
        self.got = [q for q in self.got if at - q[0] < 4 * FPS] + [(at, v)]

    def at(self, count):
        """Like at() above, for the note of now."""
        c = clamp((sum(v for i, v in self.got if count - i < 4 * FPS) / 4 - 0.4) / 0.7, 0, 1)
        if not self.last or count - self.last[0] > 1.5 * FPS:
            return None, c
        return (self.last[0], (count - self.last[0]) / FPS, self.last[1], float(self.last[2]), self.last[3]), c
