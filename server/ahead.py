"""Kijkt tot dertig seconden vooruit: waar gaat dit nummer naartoe?

brain.py hoort wat er vlak voor de deur staat. Deze laag onthoudt het hele nummer tot nu toe. Klinkt het zoals eerder, dan volgt er meestal ook
wat er toen volgde; en ook zonder herhaling zeggen de lengte van de vorige delen en wat langzaam stijgt of daalt veel over wat er komt.
Twee keer per seconde schat een klein neuraal netwerk hoe hard en hoe krachtig de muziek over 2 tot 30 seconden is, en of er een drop,
een climax of een rustig stuk aankomt. Het is een verwachting, geen zekerheid: hoe verder weg, hoe voorzichtiger het licht erop reageert."""
import os

import numpy as np

import turns
import vibe

FPS, ROW = 50, 25                       # een rij per halve seconde
AT = (2, 4, 8, 16, 24, 30)              # zoveel seconden vooruit
SOON = (8, 16, 30)
OUT = ([f"hard{h}" for h in AT] + [f"force{h}" for h in AT]
        + [f"{k}{h}" for k in ("drop", "rise", "fall") for h in SOON])
WEIGH = {4: 0.2, 8: 0.3, 16: 0.3, 30: 0.2}  # hoe zwaar elke afstand telt in wat het licht al laat merken
LONGEST = 1200                          # hoogstens tien minuten geheugen
_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ahead.npz")
NET = {k: v.astype(np.float32) for k, v in np.load(_f).items()} if os.path.exists(_f) else None
_c = os.path.join(os.path.dirname(os.path.abspath(__file__)), "course.npz")
COURSE = {k: v.astype(np.float32) for k, v in np.load(_c).items()} if os.path.exists(_c) else None
SPAN = 2                                # het verwachte verloop komt in stukken van zoveel seconden
_m = os.path.join(os.path.dirname(os.path.abspath(__file__)), "turns.npz")
MOMENT = {k: v.astype(np.float32) for k, v in np.load(_m).items()} if os.path.exists(_m) else None
# vanaf deze kans een moment tonen, eronder weer weghalen, en hoe zwaar wat het al dacht meetelt
SHOW_IT, DROP_IT, HOLD = 0.35, 0.05, 0.5
SLOT = (np.arange(60) + 0.5) / 2        # per halve seconde, een halve minuut vooruit
PIECES = 15                             # samen dertig seconden


def course(F, force, n, wall=None):
    """Hoe krachtig elk moment klinkt tegenover de rest van het nummer, 0..1 per 0,1 s: volume en beukwerk samen. `wall`: een muur van klank
    (zie vibe.py) telt even zwaar als beukwerk, per halve seconde over de laatste twee."""
    vol = np.convolve(F[:, 0], np.ones(2 * FPS) / (2 * FPS), "same")[::5][:n]
    vol = np.minimum(vol / (np.percentile(vol, 96) + 1e-6), 1.1)
    f = np.asarray(force, float)[:len(vol)]
    if len(f) == len(vol):
        f = np.minimum(f / (np.percentile(f, 96) + 0.05), 1)
        if wall is not None and len(wall):
            f = np.maximum(f, np.interp(np.arange(len(f)) / 10, np.arange(len(wall)) / 2 - 0.5, wall))
        vol = 0.55 * vol + 0.45 * f
    e = np.clip(vol, 0, 1)
    return np.convolve(e, np.ones(15) / 15, "same")


def power(e):
    """Waar staat elk moment tussen het stilste en het luidste van dit nummer? 0..1; klinkt alles even hard, dan blijft het rond 0,7."""
    lo, hi = np.percentile(e, [8, 90])
    trust = min(1.0, max(0.0, (hi - lo - 0.05) / 0.2))
    return 0.7 * (1 - trust) + trust * np.clip((e - lo) / max(hi - lo, 0.05), 0, 1)


def lean(change):
    """-1..1: gaat het de komende halve minuut omhoog of omlaag? `change`: seconden vooruit -> verwachte verandering van de kracht."""
    return float(np.clip(1.4 * sum(w * change(h) for h, w in WEIGH.items()), -1, 1))


def think(net, x):
    """Rekent een klein netwerk door; geeft het antwoord van elk van de netten apart."""
    h = np.clip((x - net["m"]) / net["s"], -4, 4)
    for i in (1, 2):
        h = np.einsum("...i,...ij->...j", h, net[f"w{i}"]) + net[f"b{i}"]
        h = np.maximum(h, 0.1 * h)
    return np.einsum("ni,nij->nj", h, net["w3"]) + net["b3"]


class Ahead:
    def __init__(self):
        self.reset()

    def reset(self):
        # hoe vol het klinkt en hoe goed de opbouw is, over de laatste twee seconden
        self.feel, self.tail = vibe.Feel(), np.zeros((0, 21), np.float32)
        # 9 banden, hoe hard volgens de regel, en volgens het brein
        self.H = np.zeros((LONGEST + 64, 11), np.float32)
        self.C = np.zeros((LONGEST + 65, 11), np.float32)
        self.n, self.top, self.parts, self.hard, self.since, self.out, self.old = 0, np.full(9,
                1e-3), [], False, 0, None, 0
        # het luidste tot nu toe over twee seconden, en het verwachte verloop
        self.loud, self.line = 1e-3, None
        self.turns, self.odds, self.S, self.per = turns.Turns(), np.zeros(len(SLOT)), None, 0.0
        # wanneer de volgende drop verwacht wordt (in halve seconden sinds het begin), en hoe zeker
        self.goal, self.sure = None, 0.0

    def add(self, rows, raw, hard):
        """`rows`: de laatste halve seconde aan kenmerken."""
        if self.n >= LONGEST + 64:                              # een dj-set: het oudste vergeten
            self.H[:LONGEST] = self.H[64:].copy()
            self.n = LONGEST
            self.turns.forget(64)
            self.C[1:self.n + 1] = np.cumsum(self.H[:self.n], 0)
        v = np.concatenate([rows[:, :5].mean(0), np.minimum(rows[:, 5:9], 3).mean(0)])
        self.top = np.maximum(self.top * 0.9995, np.maximum(v, self.top + 0.25 * np.maximum(v - self.top, 0)))
        self.H[self.n] = np.r_[v, raw, hard]
        self.C[self.n + 1] = self.C[self.n] + self.H[self.n]
        self.n += 1
        self.old += 1
        if self.n >= 4:
            self.loud = max(self.loud, float(self.C[self.n, 0] - self.C[self.n - 4, 0]) / 4)
        on = 0.5 * (raw + hard) >= 0.5
        self.turns.add(self.C, self.n, self.loud)
        self.since += 1
        if on != self.hard and self.since >= (6 if on else 4):  # een deel duurt minstens twee tot drie seconden
            self.parts = self.parts[-7:] + [self.since]
            self.hard, self.since = on, 0

    def mean(self, a, b):
        a, b = max(0, a), max(1, b)
        return (self.C[b] - self.C[a]) / max(1, b - a)

    def recall(self, q, Z, S):
        """Waar klonk de voorbije q rijen al eens zo, en wat volgde er toen? Per horizon: hoe hard, hoe luid, en hoeveel bewijs."""
        n, m = self.n, len(AT)
        # een vorige keer moet minstens zes seconden terug liggen
        e = n - 12 - q
        if e < 4:
            return np.concatenate([np.full(2 * m, 0.5), np.zeros(m), [1.0]])
        ends = np.arange(q, n - 12)
        k = q // 4                                              # in vier stukken vergelijken: ook de volgorde telt
        B = (S[k:] - S[:-k]) / k
        d = sum(np.abs(B[q - (i + 1) * k:q - (i + 1) * k + e] - B[n - (i + 1) * k]).mean(1) for i in range(4)) / 4
        w = np.exp(-(d - d.min()) / 0.03) * np.exp(-d / 0.12)
        hard = self.H[:n, 9:11].mean(1)
        o = np.zeros((m, 3))
        for i, h in enumerate(AT):
            v = w[:max(0, n - q - 2 * h)]                       # wat toen volgde, moet al te horen geweest zijn
            a = q + 2 * h
            s = float(v.sum())
            o[i] = (float(v @ hard[a:a + len(v)]) + 0.005) / (s + 0.01), (float(v @ Z[a:a + len(v), 0]) + 0.005) / (s
                    + 0.01), min(s,
                    3.0)
        return np.concatenate([o[:, 0], o[:, 1], np.log1p(o[:, 2]), [d.min()]])

    def look(self, per, seen, say):
        """Alle kenmerken van dit moment. `per`: beelden per tel, `seen`: kenmerken van brain.py, `say`: drive, club en hoe energiek het klinkt."""
        n = self.n
        t = self.top[:9]
        now = self.mean(n - 16, n)
        x = [np.log(now[:9] / t + 0.03)]
        for q in (4, 32, 64, 128, n):                           # 2, 16, 32, 64 s en alles, tegenover de laatste 8 s
            m = self.mean(n - q, n)
            x.append(np.r_[np.log((m[:9] + 0.03 * t) / (now[:9] + 0.03 * t)), m[9:11]])
        for q in (16, 32, 60):                                  # wat stijgt of daalt er langzaam?
            a, b, c = self.mean(n - q, n - 2 * q // 3), self.mean(n - 2 * q // 3, n - q // 3), self.mean(n - q // 3,
                    n)
            x.append(
                    np.r_[(c - a)[[0, 1, 3, 4, 7, 8]] / t[[0, 1, 3, 4, 7, 8]],
                    np.minimum(b - a, c - b)[[0, 4, 7]] / t[[0, 4, 7]]])
        beat = 2 * per / FPS
        p = [q / beat for q in self.parts[-4:]]
        p = [0.0] * (4 - len(p)) + p
        s = self.since / beat
        x.append(
                np.r_[np.log1p(p), np.log1p(s), self.hard, min(len(self.parts), 8) / 4, np.log1p(self.old),
                s / (p[-2] + 8) if p[-2] else 0.0,
                       [f(2 * np.pi * s / k) for k in (16, 32, 64) for f in (np.sin, np.cos)]])
        Z = self.H[:n, :9] / self.top
        S = np.concatenate([np.zeros((1, 9), np.float32), np.cumsum(Z, 0)])
        x += [self.recall(16, Z, S), self.recall(32, Z, S), seen, say]
        return np.concatenate(x).astype(np.float32)

    def past(self):
        """Voor het verloop: hoe luid en hoe hard de voorbije minuut was, en wat er volgde op de keren dat het al eens zo klonk. Alles telt
        tegenover het luidste tot nu toe, want wat er nog komt, weten we niet."""
        n, m = self.n, 2 * SPAN
        V, W = self.C[:n + 1, 0] / self.loud, self.C[:n + 1, 9:11].mean(1)
        b = np.maximum(n - m * np.arange(32), 0)
        a = np.maximum(b - m, 0)
        w, ok = np.maximum(b - a, 1), b > 0
        o = [np.where(ok, (V[b] - V[a]) / w, -0.3), np.where(ok, (W[b] - W[a]) / w, -0.3)]
        Z = np.log(self.H[:n, :9] / self.top + 0.05)
        S = self.S = np.concatenate([np.zeros((1, 9), np.float32), np.cumsum(Z, 0)])
        for q in (16, 32, 64):
            # wat volgde, moet minstens vier seconden lang te horen geweest zijn
            e = n - 8 - q
            if e < 4:
                o.append(np.r_[np.full(2 * PIECES, -0.3), 0.0])
                continue
            k = q // 4
            B = (S[k:] - S[:-k]) / k
            d = sum(np.abs(B[q - (i + 1) * k:q - (i + 1) * k + e] - B[n - (i + 1) * k]).mean(1) for i in range(4)) / 4
            like, at = np.exp(-(d - d.min()) / 0.04), q + np.arange(e)
            v = np.zeros((2, PIECES))
            for h in range(PIECES):
                c = max(0, min(e, n - q - m * (h + 1) + 1))
                x, g = at[:c] + m * h, like[:c]
                t = float(g.sum()) + 0.02
                v[0, h] = (float(g @ (V[x + m] - V[x])) / m + 0.015) / t
                v[1, h] = (float(g @ (W[x + m] - W[x])) / m + 0.012) / t
            o.append(np.r_[v[0], v[1], np.exp(-d.min() / 0.2)])
        return np.concatenate(o).astype(np.float32)

    def step(self, rows, per, seen, say, raw, hard):
        self.add(rows, raw, hard)
        self.tail = np.concatenate([self.tail, rows])[-vibe.SPAN:]
        self.feel.step(self.tail, per)
        if NET is None or self.n < 12:
            return None
        x = self.look(per, seen, say)
        y = think(NET, x)
        if COURSE is not None:
            z = np.concatenate([x, self.past()])
            self.line = think(COURSE, z).mean(0)
            if MOMENT is not None:
                self.per = per / 50                             # van stapjes naar seconden per tel
                self.aim(z)
        self.out = dict(zip(OUT, (1 / (1 + np.exp(-np.clip(y, -30, 30)))).mean(0).astype(float)))
        return self.out

    def aim(self, x):
        """Wanneer komt de volgende grote wending (het refrein, de drop)? Het net geeft een kans per twee seconden. Die kansen schuiven met de tijd
        mee en worden met elke nieuwe schatting bijgesteld. Staat er een moment vast, dan telt het gewoon af; het verdwijnt pas als de kans erop echt
        weg is. Op 206 nummers die het net niet kende, kwam ongeveer de helft van wat hier aangekondigd werd ook echt, op 3 s na."""
        y = np.concatenate([think({k[6:]: v for k, v in MOMENT.items() if k.startswith(g)}, q)
                for g, q in (("alles", np.concatenate([x, self.turns.feats(self.S, self.per)])), ("basis", x))])
        p = np.exp(y - y.max(1, keepdims=True))
        p = (p / p.sum(1, keepdims=True)).mean(0)
        self.odds = (HOLD * np.append(self.odds[1:], self.odds[-1])
                + (1 - HOLD) * np.interp(SLOT, 2 * np.arange(PIECES) + 1.0, p[:PIECES]) / 4)
        # de kans dat het binnen twee seconden rond dat moment valt
        near = np.convolve(self.odds, np.ones(9), "same")
        k = int(near.argmax())
        if self.goal is not None:
            left = self.goal - self.old
            self.sure = float(near[int(np.clip(left, 0, len(near) - 1))])
            if left <= 0 or self.sure < DROP_IT and left > 4:
                self.goal = None
            elif abs(k - left) <= 8 and near[k] > 0.5 * SHOW_IT:
                self.goal += 0.1 * (self.old + 2 * SLOT[k] - self.goal)
        elif near[k] > SHOW_IT and SLOT[k] > 2:
            self.goal, self.sure = self.old + 2 * SLOT[k], float(near[k])

    def sketch(self):
        """Wat er de komende 30 s te verwachten valt, voor de afspeelbalk: per twee seconden hoe luid het wordt (100 = het luidste tot nu toe) en hoe
        ver dat er doorgaans naast zit, en over hoeveel seconden de drop komt. Op 206 beluisterde nummers die het net niet kende, klopte bij 8 op 10
        voorspelde wendingen de richting; verder dan tien seconden wordt de hoogte zelf snel onzeker, en dat toont de balk ook."""
        if not self.out or self.line is None:
            return None
        pc = lambda v, top: int(round(100 * min(top, max(0.0, float(v)))))
        return dict(level=[pc(v, 1.3) for v in self.line[:PIECES]],
                doubt=[pc(1.4 * v, 1.0) for v in self.line[PIECES:]],
                    drop=round((self.goal - self.old) / 2, 1) if self.goal else None, sure=round(self.sure, 2))

    def lean(self):
        """Een gok telt vanzelf minder: hoe onzekerder het net, hoe dichter de verwachte verandering bij nul ligt."""
        return lean(lambda h: 2 * self.out[f"force{h}"] - 1) if self.out else 0.0

    def power(self):
        """Hetzelfde als power() hierboven, op gehoor. Verwacht het net nog iets veel krachtigers, dan is wat er nu speelt nog niet voluit,
        ook al is het het luidste tot nu toe."""
        n = self.n
        if n < 12:
            return 0.6
        H = self.H[:n]
        f = H[:, 9:11].mean(1)
        m = min(n, len(self.feel.wall))
        f[n - m:] = np.maximum(f[n - m:], self.feel.wall[len(self.feel.wall) - m:])
        e = 0.55 * np.minimum(H[:, 0] / self.top[0], 1.1) + 0.45 * f
        now = float(e[-3:].mean())
        lo, hi = np.percentile(e, [8, 90])
        if self.out:
            to = [2 * self.out[f"force{h}"] - 1 for h in (8, 16, 24, 30)]
            hi, lo = max(hi, now + max(to)), min(lo, now + 0.6 * min(to))
        trust = min(1.0, max(0.0, (hi - lo - 0.05) / 0.2)) * min(1.0, n / 40)
        return 0.7 * (1 - trust) + trust * min(1.0, max(0.0, (now - lo) / max(hi - lo, 0.05)))

    def omen(self):
        """0..1: hoe dichtbij een drop lijkt, al van een halve minuut ver. None zolang er nog te weinig te horen was."""
        o = self.out
        return float(0.35 * o["drop30"] + 0.35 * o["drop16"] + 0.3 * o["drop8"]) if o else None
