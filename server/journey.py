"""The journey of a whole song: which parts it has, how hot each one is, and which parts are the same music coming
back.

The other layers look at the moment (beat, hit, drop). This one looks at the line through all of it, so that the
lights tell one story: the same chorus or groove returns with the same look, a part that matters more gets more light,
and every change of look falls on a change in the music."""
from dataclasses import dataclass

import numpy as np

FPS = 50
SAME = 0.62      # two parts closer than this are the same music
HARD = ("drop", "groove")


@dataclass
class Part:
    t0: float
    t1: float
    bar0: int
    bars: int
    kind: str          # intro, calm, build, drop, groove, outro
    heat: float = 0.5  # 0..1 compared with the rest of the song
    look: int = 0      # parts with the same number sound alike
    nth: int = 0       # how often this music was heard before


def bar_row(F):
    """What one bar sounds like: (energy ingredients, sound colour)."""
    m = np.nan_to_num(np.asarray(F, np.float32)).mean(0)
    c = m[9:21] / (m[9:21].sum() + 1e-6) * 12
    return np.r_[m[0], m[1], m[5:9].sum()], np.r_[np.log(m[1:5] + 0.02), np.sqrt(m[5:9]), 0.35 * c]


def energies(E):
    """Heat per bar, 0 for the calmest and 1 for the hottest bars of this song."""
    E = np.asarray(E, float)
    x = (E / (np.percentile(E, 95, axis=0) + 1e-6)) @ [0.45, 0.3, 0.25]
    lo, hi = np.percentile(x, (5, 92))
    # a song that hardly changes stays warm all the way instead of exaggerating tiny differences
    return np.clip(1 - (hi - x) / max(hi - lo, 0.35 * hi, 1e-6), 0, 1)


def scaled(Z):
    Z = np.asarray(Z, float)
    return (Z - Z.mean(0)) / np.maximum(Z.std(0), 0.25 * np.abs(Z.std(0)).max() + 1e-3)


def distance(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


class Journey:
    """For a song we know completely."""

    def __init__(self, F, starts, numbers, drops, builds, rest):
        ends = np.r_[starts[1:], len(F) / FPS] if len(starts) else []
        keep = [i for i in range(len(starts)) if ends[i] - starts[i] > 0.3 and starts[i] * FPS < len(F) - 5]
        self.parts, self.heat = [], np.zeros(0)
        if len(keep) < 8 or len(F) < 5:
            return
        T, num = np.r_[[starts[i] for i in keep], ends[keep[-1]]], [int(numbers[i]) for i in keep]
        n = len(keep)
        # the first beat can lie just before the start of the sound, so never ask for frames that do not exist
        at = [min(max(0, int(t * FPS)), len(F) - 5) for t in T]
        rows = [bar_row(F[at[i]:max(at[i + 1], at[i] + 5)]) for i in range(n)]
        self.T, self.heat, Z = T, energies([r[0] for r in rows]), scaled([r[1] for r in rows])
        near = lambda t: int(np.argmin(np.abs(T - t)))
        edges = {0, n} | {near(d) for d in drops} | {near(b) for b, _ in builds} | {near(t) for p in rest for t in p}
        # changes inside a part, such as a new melody or an extra drum layer
        new = np.array([distance(Z[max(0, b - 4):b].mean(0), Z[b:b + 4].mean(0)) if 4 <= b <= n - 4 else 0
                for b in range(n)])
        bar = new[new > 0].mean() + 0.8 * new.std() if (new > 0).any() else 9
        score = [new[b] * (1.2 if min((b - e) % 4 for e in edges if e <= b) == 0 else 1) for b in range(n)]
        for b in np.argsort(score)[::-1]:
            if new[b] < bar:
                continue
            if min(abs(int(b) - e) for e in edges) >= 8:
                edges.add(int(b))
        E = sorted(edges)
        E = [e for i, e in enumerate(E) if i == 0 or e == n or e - E[i - 1] >= 1]
        # a dip or spike of one or two bars is not a separate part of the song
        inside = lambda a, b, spans: any(s <= (T[a] + T[b]) / 2 < e for s, e in spans)
        kept = {near(d) for d in drops} | {near(b) for b, _ in builds}
        i = 1
        while i < len(E) - 1:
            a, b, c = E[i - 1], E[i], E[i + 1]
            small = c - b <= 2 and b not in kept
            if (small
                    and (inside(b, c, rest) and self.heat[b:c].mean() > 0.55
                    or inside(a, b, rest) == inside(b, c, rest))):
                E.pop(i)
            else:
                i += 1
        looks = []                      # (hard?, average sound, number of parts)
        for a, b in zip(E[:-1], E[1:]):
            mid = (T[a] + T[b]) / 2
            hard = not any(s <= mid < e for s, e in rest)
            kind = ("build" if any(s <= mid < e for s, e in builds)
                    else "calm" if not hard else "drop" if any(near(d) == a for d in drops) else "groove")
            p = Part(float(T[a]), float(T[b]), num[a], b - a, kind, float(self.heat[a:b].mean()))
            if kind != "build":
                z = Z[a:b].mean(0)
                best = min((q for q in range(len(looks)) if looks[q][0] == hard),
                        key=lambda q: distance(z, looks[q][1]), default=None)
                if best is not None and distance(z, looks[best][1]) < SAME:
                    p.look, p.nth = best, looks[best][2]
                    looks[best][2] += 1
                else:
                    p.look = len(looks)
                    looks.append([hard, z, 1])
            self.parts.append(p)
        for p, q in zip(self.parts, self.parts[1:]):
            if p.kind == "build":       # a build-up already wears the colours of what it leads to
                p.look, p.nth = q.look, q.nth
        P = self.parts
        for p in P:
            if p.kind in ("drop", "build"):
                break
            p.kind = "intro" if p.kind == "calm" or p.heat < 0.6 else p.kind
            if p.kind != "intro":
                break
        if len(P) > 2 and P[-1].kind in ("calm", "groove") and P[-1].heat < 0.7 * max(p.heat for p in P):
            P[-1].kind = "outro"
        self.t0 = [p.t0 for p in P]

    def at(self, pos, per):
        """Where we are in the story at position `pos` (s)."""
        if not self.parts:
            return {}
        i = max(0, int(np.searchsorted(self.t0, pos + 1e-6, "right")) - 1)
        p = self.parts[i]
        b = min(max(int(np.searchsorted(self.T, pos + 1e-6, "right")) - 1, 0), len(self.heat) - 1)
        q = self.parts[i + 1] if i + 1 < len(self.parts) else None
        return dict(part=p.kind, look=p.look, nth=p.nth,
                inpart=max(0, b - int(np.searchsorted(self.T, p.t0 - 1e-6))),
                arc=round(0.65 * p.heat + 0.35 * float(self.heat[b]), 3),
                    left=(p.t1 - pos) / per if q else None, then=q.kind if q else "end")


class Trail:
    """The same while a song is heard for the first time: it can only compare with what already played."""

    def __init__(self, song=0):
        self.song = song
        self.E = []
        self.Z = []
        self.kinds = []
        self.bar = None
        self.start = 0
        self.looks = []
        self.look = None
        self.nth = 0
        self.hot = 0.6
        self.kind = 'groove'

    def step(self, F, bar, period, section):
        """Call often; does its work once per bar. `F` ends now."""
        kind = {"build": "build", "break": "calm"}.get(section, "drop" if section == "drop" else "groove")
        same = kind == self.kind or {kind, self.kind} == {"drop", "groove"} and kind == "groove"
        if not same:                    # a new part starts here
            self.kind, self.start = kind, len(self.E)
            if kind != "build":
                self.look = None
        if bar == self.bar or len(F) < 4 * period:
            return
        self.bar = bar
        e, z = bar_row(F[-int(4 * period):])
        self.E, self.Z, self.kinds = self.E[-300:] + [e], self.Z[-300:] + [z], self.kinds[-300:] + [self.kind in HARD]
        if len(self.E) > 300:
            self.start = max(0, self.start - 1)
        now = float(energies(self.E)[-1]) if len(self.E) >= 12 else 0.7
        self.hot += 0.4 * ((max(now, 0.75) if self.kind == "drop" else now) - self.hot)
        n = len(self.E) - self.start
        if self.kind == "build" or n < 2 or len(self.E) < 6:
            return
        S = scaled(self.Z)
        here = S[max(self.start, len(S) - 4):].mean(0)
        if n >= 8 and n % 4 == 0 and distance(here, S[self.start:-4].mean(0)) > 1.5 * SAME:
            self.start, self.look = len(S) - 4, None      # the music itself changed, on a phrase border
        if self.look is None:
            hard = self.kind in HARD
            best = min(((distance(here, S[q["rows"][0]:q["rows"][1]].mean(0)), i) for i, q in enumerate(self.looks)
                        if q["hard"] == hard and q["rows"][1] <= len(S)), default=(9, 0))
            if best[0] < SAME:
                self.look, self.nth = best[1], self.looks[best[1]]["n"]
                self.looks[best[1]]["n"] += 1
            else:
                self.look, self.nth = len(self.looks), 0
                self.looks.append(dict(hard=hard, rows=(self.start, len(S)), n=1))
        elif n <= 8 and self.nth == 0:
            self.looks[self.look]["rows"] = (self.start, len(S))

    def at(self):
        look = self.look if self.look is not None else len(self.looks)
        return dict(part=self.kind, look=100 + look, nth=self.nth, inpart=max(0, len(self.E) - self.start),
                arc=round(0.25 + 0.75 * self.hot, 3), song=f"live{self.song}")
