"""Waar in een nummer iets groots gebeurt: het refrein, de drop, het deel waar alles inkomt. Onthoudt de vorige keren, en geeft het voorspellende
net mee hoe lang dat geleden is, hoe het in de maat valt, en hoe lang het de vorige keren na zo'n moment nog duurde."""
import numpy as np

# halve seconden: zo lang wachten om een sprong te horen, het stuk ervoor, en de rust tussen twee
LAG, BEFORE, REST = 6, 8, 16
JUMP = 0.17
BINS = 15                               # per twee seconden, samen dertig seconden vooruit


class Turns:
    def __init__(self):
        self.reset()

    def reset(self):
        self.at, self.jump, self.top, self.n = [], [], 1e-3, 0

    def forget(self, k):
        """De voorspeller vergat de oudste `k` halve seconden."""
        self.at, self.n = [t - k for t in self.at if t >= k], self.n - k

    def add(self, C, n, loud):
        """`C`: lopende som van de banden per halve seconde, `loud`: het luidste tot nu toe."""
        self.n = n
        k = lambda a, b: float(C[b, 1] + C[b, 2] - C[a, 1] - C[a, 2]) / 2 / max(1, b - a)
        v = lambda a, b: float(C[b, 0] - C[a, 0]) / max(1, b - a)
        if n >= 4:
            self.top = max(self.top, k(n - 4, n))
        t = n - LAG
        j = (0.0 if t < 4
                else 0.6 * (v(t, n) - v(max(0, t - BEFORE), t)) / loud
                + 0.4 * (k(t, n) - k(max(0, t - BEFORE), t)) / self.top)
        self.jump = self.jump[-8:] + [j]
        if (len(self.jump) == 9 and self.jump[6] > JUMP and self.jump[6] >= max(self.jump)
                and (not self.at or t - 2 - self.at[-1] >= REST)):
            self.at.append(t - 2)

    def feats(self, S, per):
        """`S`: lopende som van de klank per halve seconde (voor wat er al eens zo klonk), `per`: seconden per tel, of 0."""
        n, at = self.n, self.at
        ago = [(n - t) / 2 for t in at[::-1][:3]]
        o = [np.r_[[min(2.0, a / 60) for a in ago] + [2.0] * (3 - len(ago)), min(1.0, len(at) / 8)],
                np.array(self.jump[-8:] + [0.0] * (8 - len(self.jump[-8:])))]
        beat, last = 2 * np.arange(BINS)[None] + np.array([[0.0], [2.0]]), ago[0] if ago else n / 2
        if per > 0:
            b = last / per
            o.append(
                    np.concatenate([[np.sin(2 * np.pi * b / q), np.cos(2 * np.pi * b / q)] for q in (8, 16, 32, 64)]))
            o += [(np.floor((beat[1] + last) / per / q) > np.floor((beat[0] + last) / per / q)).astype(float)
                    for q in (32, 64)]
        else:
            o.append(np.zeros(8 + 2 * BINS))
        gap = np.zeros(BINS)
        for g in np.diff(at[-5:]) / 2:                           # even lang wachten als de vorige keren
            d = g - last
            if 0 <= d < 2 * BINS:
                gap[int(d // 2)] += 0.5
        o.append(gap)
        T = np.array(at, float)
        for q in (16, 32):                                       # wat zo klonk als nu: hoe lang duurde het toen nog?
            e, w = n - 8 - q, np.zeros(BINS + 2)
            if e >= 4 and len(at):
                k = q // 4
                B = (S[k:] - S[:-k]) / k
                d = (sum(np.abs(B[q - (i + 1) * k:q - (i + 1) * k + e] - B[n - (i + 1) * k]).mean(1)
                        for i in range(4)) / 4)
                like, x = np.exp(-(d - d.min()) / 0.04), q + np.arange(e)
                i = np.searchsorted(T, x, side="right")
                nxt = np.where(i < len(T), T[np.minimum(i, len(T) - 1)] - x, 1e9) / 2
                # niets gehoord telt pas als er lang genoeg niets kwam
                known = (nxt < 1e8) | (n - x >= 4 * BINS + 10)
                like = like * known
                w[:BINS + 1] = (np.bincount(np.minimum(nxt // 2, BINS).astype(int), like, BINS + 1) / (like.sum()
                        + 0.02))
                w[-1] = np.exp(-d.min() / 0.2)
            o.append(w)
        return np.concatenate(o).astype(np.float32)
