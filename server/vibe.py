"""Hoe energiek klinkt dit moment, en hoe goed is deze opbouw? Dezelfde maten voor een bekend nummer en op gehoor.

Een twintigtal mogelijke maten zijn vergeleken op honderden nummers, telkens op nummers waaraan niets was afgesteld. Bijna alles zat al in
volume, bas en aanslagen. Dit is wat er echt iets aan toevoegde:
- een muur van klank: luid, ruisend en zonder losse slagen is ook kracht, zoals vervormde gitaren in een refrein;
- helderheid: in een echte opbouw schuift de klank naar boven (de bas weg, het hoog open) en blijft hij verder schuiven;
- ruis: hoe minder je losse tonen hoort, hoe voller de spanning."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

FPS, ROW, SPAN = 50, 25, 100            # een rij per halve seconde, telkens over de laatste twee seconden
LOUD, BASS, BRIGHT, NOISE, SHARP = range(5)
LEAST = np.array([0.05, 0.05, 0.15, 0.03, 0.1])     # verschillen kleiner dan dit zeggen niets
# wat elk deel waard is; geleerd uit echte aanlopen tegenover rust zonder drop
WEIGH = dict(bright=3.3, climb=1.4, noise=0.9, long=0.15)
MID, WIDE = 4.0, 0.8                    # zo scoort een doorsnee opbouw in dansmuziek, en zo ver lopen ze uiteen


def rows(F):
    """(n, 5): volume, bas, helderheid (0 = alles laag, 3 = alles hoog), ruis (0 = een zuivere toon, 1 = alle tonen even sterk) en hoe los de slagen klinken."""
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
    """Waar elke rij staat tussen het laagste en het hoogste van dit nummer, 0..1. `now`: alleen deze rijen."""
    live = H[H[:, LOUD] > 1e-3]
    lo, hi = np.percentile(live if len(live) > 8 else H, [8, 92], axis=0)
    return np.clip(((H if now is None else now) - lo) / np.maximum(hi - lo, LEAST), -0.2, 1.2)


def wall(H, Z, top):
    """Een muur van klank, 0..1: luid en ruisend, zonder dat er losse slagen bovenuit komen. `top`: het luidste van dit nummer."""
    return (np.clip(H[:, LOUD] / (top + 1e-6), 0, 1) * np.clip(Z[:, NOISE], 0, 1)
            * np.clip((1.2 - H[:, SHARP]) / 0.6, 0, 1))


def parts(Z, per):
    """De delen van een opbouw die met de laatste rij van Z eindigt, over zestien tellen. `per`: beelden per tel."""
    k = max(4, int(round(16 * per / ROW)))
    w = Z[-k:]
    q, b = max(1, len(w) // 4), w[:, BRIGHT]
    bass = np.flatnonzero(Z[:-1, BASS] > 0.45)
    gone = (len(Z) - 2 - (bass[-1] if len(bass) else -1)) * ROW / per           # hoeveel tellen de bas al weg is
    return dict(bright=float(b.mean()), climb=float(b[-q:].mean() - b[:q].mean()), noise=float(w[:, NOISE].mean()),
            long=float(np.log1p(max(gone, 0))))


def quality(p):
    """Hoe goed die opbouw is, 0..1; een doorsnee opbouw in dansmuziek zit op 0,5."""
    x = (sum(WEIGH[k] * v for k, v in p.items()) - MID) / WIDE
    return float(1 / (1 + np.exp(-np.clip(x, -30, 30))))


def rate(Z, end, per):
    """Hoe goed is de opbouw die op `end` (s) eindigt? Wat de muziek in de laatste adem voor de drop doet, telt niet mee."""
    k = int(min(end / 0.5, len(Z)))
    return quality(parts(Z[:k], per * FPS)) if k >= 12 else 0.5


class Feel:
    """Hetzelfde op gehoor: twee keer per seconde een rij erbij, vergeleken met alles wat er van dit nummer al te horen was."""
    KEEP = 1200                         # hoogstens tien minuten geheugen

    def __init__(self):
        self.reset()

    def reset(self):
        self.H, self.wall, self.good = np.zeros((0, 5), np.float32), np.zeros(0), 0.5

    def step(self, F, per):
        """`F` eindigt nu en is minstens twee seconden lang, `per`: beelden per tel."""
        self.H = np.concatenate([self.H[1 - self.KEEP:], rows(F[-SPAN:])[-1:]])
        Z = place(self.H)
        self.wall = wall(self.H, Z, np.percentile(self.H[:, LOUD], 96))
        # de eerste twintig seconden is er nog weinig om mee te vergelijken: dan blijft het bij gemiddeld
        if len(self.H) >= 12:
            q = 0.5 + (quality(parts(Z, per)) - 0.5) * min(1.0, len(self.H) / 40)
            self.good += 0.25 * (q - self.good)
