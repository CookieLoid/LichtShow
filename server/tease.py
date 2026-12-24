"""Valse climaxen: de muziek klimt lang naar een top, en net als je de drop verwacht valt alles weg.

Zo'n klim hoeft geen extra slagen te hebben: vaak is het enkel ruis of een filter dat steeds verder opengaat. Wie het nummer kent, weet
dat de drop pas later komt. Het licht bouwt dan gewoon mee op, dooft op de top samen met de muziek en bewaart alles voor de echte drop."""
import numpy as np

FPS = 50


def box(x, n):
    n = max(1, int(n))
    c = np.cumsum(np.concatenate([[0.0], np.pad(np.asarray(x, float), (n // 2, n - 1 - n // 2), mode="edge")]))
    return (c[n:] - c[:-n]) / n


def lines(F, raw, per):
    """Vier lijnen per 0,1 s, tegenover de rest van het nummer: volume, bas, lucht (ruis en hoge tonen) en spanning."""
    F = np.asarray(F, np.float32)
    n = 4 * per * FPS
    vol = box(F[:, 0], FPS)[::5] / (np.percentile(F[:, 0], 95) + 1e-6)
    bas = box(F[:, 1], FPS)[::5] / (np.percentile(F[:, 1], 95) + 1e-6)
    air = box(F[:, 4], n)[::5] / (np.percentile(box(F[:, 4], n)[::5], 98) + 1e-6)
    m = min(len(vol), len(raw))
    return vol[:m], bas[:m], air[:m], box(raw, n / 5)[:m]


def climb(x, top, low, per, give=0.12):
    """Vanaf waar klimt x onafgebroken naar x[top]? Kleine terugvallen (hoogstens `give`) tellen niet."""
    r = np.asarray(x[low:top + 1])[::-1]
    stop = np.flatnonzero((r > np.minimum.accumulate(r) + give) | (r > r[0] + 0.04))
    return top - int(r[:stop[0] if len(stop) else len(r)].argmin())


def peak(vol, air, ten, i, e, n, per, rise):
    """De grootste valse top tussen i en e: (begin, top, volume op de top), of None."""
    beat, best = 10 * per, None
    for x in (air, 0.5 * (air + ten)):
        for t in range(i + int(14 * beat), min(e, n) - int(3 * beat)):
            if x[t] < 0.35 or x[t] < x[max(i, t - int(2 * beat)):t + int(2 * beat)].max():
                continue
            # de top kan even blijven hangen: hij eindigt waar het geluid echt wegzakt
            u = t
            while u + 1 < min(e, t + 12 * beat) and x[u + 1] > x[t] - 0.15:
                u += 1
            k = slice(u + int(2 * beat), min(u + int(6 * beat), e))
            if k.stop - k.start < 3 or x[t] - x[k].mean() < 0.25:
                continue
            was = vol[max(0, t - int(4 * beat)):u + 1].mean()
            if vol[k].mean() > 0.72 * was:
                continue
            s = climb(x, t, i, per)
            s += int((vol[s:t] > 0.05).argmax())        # in echte stilte valt er niets op te bouwen
            if x[t] - x[s] < rise or t - s < 14 * beat or vol[s:t].mean() > 0.85:
                continue
            if best is None or x[t] - x[s] > best[0]:
                best = (x[t] - x[s], s, u, was)
    return best and best[1:]


def find(F, a, drive, raw, rise=0.3):
    """[(begin, top, einde, echte drop of None)] in seconden."""
    per = 60 / a["bpm"]
    beat = 10 * per
    vol, bas, air, ten = lines(F, raw, per)
    n = min(len(vol), len(drive))
    hard = np.asarray(drive[:n]) >= 0.5
    last = box(F[:, 0], 10)[::5][:n] / (np.percentile(F[:, 0], 95) + 1e-6)      # waar precies valt het weg?
    out, i = [], 0
    while i < n:
        if hard[i]:
            i += 1
            continue
        j = i
        while j < n and (not hard[j] or not hard[j:j + int(4 * beat)].mean() > 0.8):
            j += 1
        d = next((d for d in a["drops"] if abs(d * 10 - j) < 4 * beat), None)
        e = int(d * 10) if d is not None else j
        # komt er niets hards meer, dan is het gewoon het slot van het nummer
        todo = [(i, e)] if d is not None or hard[j:].any() else []
        # een lang rustig stuk kan je meer dan eens op het verkeerde been zetten
        while todo:
            lo, hi = todo.pop()
            best = peak(vol, air, ten, lo, hi, n, per, rise) if hi - lo > 16 * beat else None
            if not best:
                continue
            s, u, was = best
            w = np.flatnonzero(last[u:min(u + int(5 * beat), hi)] < 0.72 * was)
            u += int(w[0]) if len(w) else 0
            h, stay = u + int(beat), int(3 * beat)
            while h < hi and not (vol[h] > 0.8 * was and vol[h:min(h + stay, n)].mean() > 0.8 * was):
                h += 1
            out.append((s / 10, u / 10, h / 10, d))
            todo += [(lo, s), (max(h, u + int(4 * beat)), hi)]
        i = max(j, i + 1)
    return sorted(out, key=lambda q: q[0])


def plan(F, a, drive, raw, builds):
    """Wat het licht met elke valse top doet: [dict(s, first, top, end, again, d)].

    s..top meebouwen (flitsen vanaf `first`), top..end inhouden, en vanaf `again` de laatste aanloop naar de echte drop `d`."""
    per, out = 60 / a["bpm"], []
    ten = box(raw, 10)
    for s, top, h, d in find(F, a, drive, raw):
        near = d is not None and d - top <= 64 * per
        for b, e in builds:             # begon de gewone opbouw al wat eerder, dan is het een en dezelfde
            if near and e == d and s - 32 * per <= b < s:
                s = b
        end = min(h, d) if near else min(h, top + 8 * per)
        if near and end < d and d - end < 6 * per:
            end = d
        again = end
        if near and end == d and d - top > 8 * per:
            i, j, m = (int(10 * q) for q in (max(top + 4 * per, d - 20 * per), d - 4 * per, d - per))
            # de muziek zelf gaat nog een laatste keer omhoog: vanaf daar bouwt het licht weer mee
            if i < j < m <= len(ten) and ten[j:m].mean() > ten[i:j].mean() + 0.08:
                w = ten[i:m]
                k = np.flatnonzero(w < w.min() + 0.2 * (w[j - i:].max() - w.min()))
                again = min(d - 4 * per, max(top + 4 * per, (i + (k[-1] if len(k) else 0)) / 10))
        out.append(dict(s=s, first=max(s + 0.35 * (top - s), top - 32 * per), top=top, end=end, again=again,
                d=d if near else None))
    return out


class Climb:
    """Hetzelfde op gehoor: hoort een gestage klim terwijl hij bezig is, en merkt wanneer alles wegvalt zonder dat de drop komt.

    `run`: hoe ver de klim is (0 = geen), `flash`: lang en hoog genoeg om te flitsen, `held`: sinds hoeveel tellen het licht zich inhoudt."""
    # stappen van 0,1 s die het onthoudt; tellen voor een klim telt; zo lang blijft het hoogstens donker
    KEEP, LONG, REST = 900, 14, 32

    def __init__(self):
        self.top = np.full(5, 1e-6)         # het luidste van dit alles: volume, bas, lucht, slagen, hoge tonen
        self.reset()

    def reset(self):
        self.X, self.strong, self.age = [], None, 0
        self.stop()

    def stop(self, was=None):
        """De klim is voorbij. Met `was` (hoe luid hij was) begint het inhouden."""
        self.on, self.run, self.flash, self.held = False, 0.0, False, None if was is None else 0.0
        # lit: hoeveel tellen er al geflitst werd
        self.was, self.peak, self.low, self.lit = was or 0.0, 0.0, 9.0, 0.0
        self.miss = self.fell = self.loud = self.rose = 0

    def lines(self, per):
        """(lucht, lucht en spanning samen), elk over een maat, tegenover het luidste wat er al was."""
        X = np.array(self.X[-int(700 * per):])
        c = np.concatenate([np.zeros((1, 5)), np.cumsum(X, 0)])
        i = np.arange(1, len(X) + 1)
        n = lambda b: (lambda w: (c[i] - c[i - w]) / w[:, None])(np.minimum(i, max(1, int(b * 10 * per))))
        W, M = n(4) / self.top, n(2) / self.top
        return np.minimum(W[:, 2],
                1.3), np.minimum(0.5 * W[:, 2] + 0.5 * np.minimum(M[:, [0, 3, 4]], 1.2) @ np.array([0.3, 0.4, 0.3]),
                1.3)

    def step(self, F, per, calm):
        """Tien keer per seconde. `F` eindigt nu, `per` is een tel in seconden, `calm`: de beat is weg."""
        w = F[-5:]
        if self.strong is None or self.age % 20 == 0:       # hoe sterk een aanslag hier is
            self.strong = np.maximum(np.percentile(F[-1500::3, 6:9], 97, axis=0), 0.2) + 0.05
        self.age += 1
        on = np.minimum(w[:, 6:9] / self.strong, 1).sum()
        self.X = (self.X[1 - self.KEEP:]
                + [np.array([w[:, 0].mean(), w[:, 1].mean(), w[:, 4].mean(), on, w[:, 3:5].sum(1).mean()])])
        if len(self.X) < 30:
            return
        if self.age % 5 == 0:
            r = np.array(self.X[-300:])
            k = max(1, int(20 * per))
            r = r[:len(r) // k * k].reshape(-1, k, 5).mean(1) if len(r) >= 3 * k else r
            self.top = np.maximum(np.percentile(r, 95, axis=0), 0.9992 * self.top)
        beat = 10 * per
        q = np.array(self.X[-max(2, int(beat)):])[:, :3].mean(0) / self.top[:3]
        if not calm:
            return self.stop()
        if self.held is not None:
            return self.wait(q, per)
        good = False
        for x in self.lines(per):
            e = len(x) - 1
            s = climb(x, e, max(0, e - int(140 * beat)), per)
            up, n, k = x[e] - x[s], (e - s) / beat, int(6 * beat)
            old = x[max(0, e - int(16 * beat)):max(1, e - int(12 * beat))].mean()
            # wat blijft hangen, klimt niet meer; en komt bijna alles er in een keer bij, dan is het een nieuwe laag
            # en geen klim
            if n < self.LONG or x[e] < 0.35 or x[e] - old < 0.1 or (x[s + k:e + 1] - x[s:e + 1 - k]).max() > 0.7 * up:
                continue
            good = good or up > 0.22
            if up > 0.3 and q[0] < 0.85:
                self.on, self.run = True, max(self.run, 0.5 * min(1.0, n / 32) + 0.5 * min(1.0, up / 0.6))
        if not self.on:
            return
        self.was, self.peak = max(0.985 * self.was, q[0]), max(0.985 * self.peak, q[2])
        self.flash = self.flash or self.run > 0.65
        self.lit += self.flash / beat
        self.miss = 0 if good else self.miss + 1
        self.fell = self.fell + 1 if q[0] < 0.72 * self.was and q[1] < 0.4 and q[2] < 0.8 * self.peak else 0
        # er was echt iets beloofd: nu niet meer flitsen tot de drop
        if self.fell > 0.5 * beat and self.lit > 8:
            self.stop(self.was)
        elif self.fell > beat or self.miss > 6 * beat:
            self.stop()

    def wait(self, q, per):
        """Inhouden tot de bas terugkomt, de muziek zelf weer luid wordt of ze aan een laatste aanloop begint."""
        self.held += 0.1 / per
        self.low = min(self.low, q[2])
        self.loud = self.loud + 1 if q[0] > 0.8 * self.was or q[1] > 0.5 else 0
        self.rose = self.rose + 1 if q[2] > self.low + 0.25 and self.held > 8 else 0
        if self.held > self.REST or self.loud > 10 * per:
            self.stop()
        elif self.rose > 20 * per:
            self.stop()
            self.on, self.run, self.flash, self.lit = True, 1.0, True, 9.0
