"""Turns Spotify's own analysis (via the Spicetify extension) into a light plan, before the song even starts."""
import json
import os

import numpy as np

import features
import rhythm
import structure
from library import Entry

# Spotify's analysis is strong in position and looking ahead, but in heavily compressed music hears hardly any
# difference between a break and a drop. So during the song a plan learns from the real sound what sounds loud and
# calm here.


def valid(a):
    """Checks the shape and size of an incoming analysis."""
    try:
        S, b = a["segments"], a["beats"]
        ok = (20 <= float(a["dur"]) <= 1800 and 30 <= float(a["tempo"]) <= 300 and 16 <= len(b) <= 12000
                and 10 <= len(S) <= 12000)
        return ok and all(len(s) == 7 and len(s[5]) == 12 and len(s[6]) == 12 for s in S) and all(len(x) == 2
                for x in b) \
            and np.isfinite(np.array([s[:5] + s[5] + s[6] for s in S], float)).all() and np.isfinite(np.array(b,
                float)).all()
    except (KeyError, TypeError, ValueError):
        return False


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "raden.json"), encoding="utf8") as _f:
    _g = json.load(_f)
GUESS_W, GUESS_C = np.array(_g["w"]), _g["c"]


def own_tempo(F, have=None):
    """Tempo according to our own measurement, in windows of 12 s: (bpm, clarity). Spotify's tempo does not count
    here."""
    w, out = 12 * features.FPS, []
    for i in range(0, max(1, len(F) - w // 2), w // 2):
        G = np.asarray(F[i:i + w], np.float32)
        if len(G) < 6 * features.FPS or have is not None and have[i:i + w].mean() < 0.95:
            continue
        p, c, _ = rhythm.tempo(G)
        out.append((60 * features.FPS / p, c * c))
    if not out:
        return None, 0.0
    v, c = np.array(out).T
    # the tempo that most (and clearest) windows agree on
    score = [(c * (np.abs(v / x - 1) < 0.025)).sum() for x in v]
    m = np.abs(v / v[int(np.argmax(score))] - 1) < 0.025
    return float(np.average(v[m], weights=c[m] + 1e-9)), float(c[m].sum() / (c.sum() + 1e-9) * np.sqrt(c[m].mean()))


def set_tempo(beats, bars, bpm):
    """Puts Spotify's beats at the right tempo: sometimes it counts double or half. Returns (beats, bars, factor)."""
    now = 60 / float(np.median(np.diff(beats)))
    f = 1.0
    if bpm:
        f = min((0.5, 1.0, 2.0), key=lambda k: abs(np.log2(bpm / now / k)))
        if abs(np.log2(bpm / now / f)) > 0.08:
            f = 1.0
    if f == 1.0 and not 92 <= now <= 190:  # no clear measurement: at least put it in the normal range
        f = 2.0 if 46 <= now < 92 else 0.5 if now > 190 else 1.0
    if f == 2:
        beats = np.sort(np.r_[beats, (beats[:-1] + beats[1:]) / 2])
        bars = np.sort(np.r_[bars, (bars[:-1] + bars[1:]) / 2]) if len(bars) > 1 else bars
    elif f == 0.5:
        i = int(np.abs(beats - bars[0]).argmin()) % 2 if len(bars) else 0
        beats, bars = beats[i::2], bars[::2]
    return beats, bars, f


def smear(x, w):
    return np.convolve(np.pad(x, (w // 2, w - w // 2 - 1), "edge"), np.ones(w) / w, "valid")


class Song:
    """Everything Spotify knows about a song, calculated per beat."""

    def __init__(self, a, bpm=None):
        S = a["segments"]
        self.n = n = int(a["dur"] * features.FPS)
        st, L0, tm, L1 = (np.array([s[k] for s in S], float) for k in (0, 2, 3, 4))
        chroma, tim = np.array([s[5] for s in S], float), np.array([s[6] for s in S], float)
        beats = np.array([b[0] for b in a["beats"]], float)
        bars = np.array([b[0] for b in a.get("bars") or []], float)
        if bpm is None:  # nothing heard yet: find the tempo in the onsets ourselves
            E, c = np.zeros((n, features.NF), np.float32), np.clip(np.round(st * features.FPS).astype(int), 0, n - 1)
            np.maximum.at(E, c,
                    np.repeat(np.clip((L1 - L0 - 2) / 10, 0, 1.2)[:, None], features.NF, 1).astype(np.float32))
            bpm, sure = own_tempo(E)
            bpm = bpm if sure > 0.12 else None
        beats, self.bars, self.factor = set_tempo(beats, bars, bpm)
        bars = self.bars
        self.per = per = float(np.median(np.diff(beats)))
        # first beat of the list = first beat of a bar; Spotify sometimes shifts, so most bars decide
        if len(bars):
            i = int(np.bincount(np.abs(beats[None] - bars[:, None]).argmin(1) % 4).argmax())
            if i:
                beats = np.r_[beats[0] - per * np.arange(4 - i, 0, -1), beats]
        self.beats, self.st, self.total = beats, st, float(a.get("loud") or -8)
        # continuous volume; the onset of each piece comes at its own moment
        x = np.stack([st, st + np.maximum(tm, 0.005)], 1).ravel()
        dB = np.interp(np.arange(n) / features.FPS, x, np.stack([L0, L1], 1).ravel())
        ref = float(np.percentile(L1, 85))
        self.g = g = np.minimum(10 ** ((dB - ref) / 20), 1.4)
        att = np.clip((L1 - L0 - 2) / 10, 0, 1.2) * np.clip((L1 - ref + 18) / 14, 0, 1)
        on = np.abs(st[:, None] - beats[None]).min(1) < 0.055
        self.first = (np.abs(beats[:, None] - bars[None]).min(1) < 0.03 if len(bars)
                else np.arange(len(beats)) % 4 == 0)
        # per beat: how loud, and does something hit?
        self.hit, self.loud = np.zeros(len(beats)), np.full(len(beats), -60.0)
        k = np.abs(st[:, None] - beats[None]).argmin(1)
        for i in np.flatnonzero(on):
            self.hit[k[i]] = max(self.hit[k[i]], att[i])
        for i, b in enumerate(beats):
            w = dB[max(0, int(b * features.FPS)):max(1, int((b + per) * features.FPS))]
            if len(w):
                self.loud[i] = w.max()
        # sound around each beat, to learn what sounds "hard" in this song
        end = np.r_[st[1:], a["dur"]]
        self.X = np.zeros((len(beats), 24))
        for i, b in enumerate(beats):
            m = (end > b - 2 * per) & (st < b + 3 * per)
            if not m.any():
                self.X[i] = self.X[i - 1] if i else 0
                continue
            w = np.maximum(np.minimum(end[m], b + 3 * per) - np.maximum(st[m], b - 2 * per), 1e-3)
            av = lambda v: np.average(v[m], axis=0, weights=w)
            t = av(tim)
            self.X[i] = np.r_[av(L1), av(L0), L1[m].max(), (L1 - L0)[m].max(), m.sum(), av(chroma.mean(1)),
                              np.sqrt(np.average((tim[m] - t) ** 2, axis=0, weights=w))[:6], t]
        # features per frame, for waveform, colour changes and the notes in a bar
        F = self.F = np.zeros((n, features.NF), np.float32)
        seg = np.clip(np.searchsorted(st, np.arange(n) / features.FPS, "right") - 1, 0, len(st) - 1)
        bright = tim[:, 1] - np.median(tim[L1 > ref - 12, 1] if (L1 > ref - 12).any() else tim[:, 1])
        dark = 1 / (1 + np.exp(bright / 45))
        F[:, 0], F[:, 3], F[:, 4], F[:, 9:21] = g * 0.2, g * 0.8, g * (0.9 - 0.5 * dark[seg]), chroma[seg]
        c = np.clip(np.round(st * features.FPS).astype(int), 0, n - 1)
        for i, q in enumerate(c):
            kick = att[i] * (0.6 + 0.4 * dark[i]) if on[i] else 0.35 * att[i] * dark[i]
            v = (kick, 0.7 * att[i] * dark[i], att[i] * (0.8 - 0.4 * dark[i]), att[i] * (1 - dark[i]))
            for z, w in ((0, 1.0), (1, 0.6), (2, 0.3)):
                if q + z < n:
                    F[q + z, 5:9] = np.maximum(F[q + z, 5:9], np.array(v) * w)

    def feats(self):
        """Sound per beat compared with the rest of the song."""
        X = self.X
        L = np.stack([smear(v, 8) for v in (self.loud, self.hit, X[:, 0], X[:, 2] - X[:, 1])], 1)
        rank = np.argsort(np.argsort(L, axis=0), axis=0) / len(L)
        return np.c_[(X - X.mean(0)) / (X.std(0) + 1e-6), rank * 4 - 2]

    def guess(self):
        """How loud each beat is, from Spotify's data only. The model learned from songs whose real sound is known."""
        return 1 / (1 + np.exp(-(self.feats() @ GUESS_W + GUESS_C)))

    def learn(self, y, known):
        """Learns from the beats heard so far (y: loud or not) how loud the rest of the song will be. None if that is
        not possible yet."""
        hard = y[known] > 0.5
        if min(hard.sum(), (~hard).sum()) < 10:
            return None
        X = self.X[known]
        mu, sd = X.mean(0), X.std(0) + 1e-6
        Z, w, c = (X - mu) / sd, np.zeros(X.shape[1]), 0.0
        gew = np.where(hard, 0.5 / hard.mean(), 0.5 / (~hard).mean())
        for _ in range(300):
            e = (1 / (1 + np.exp(-(Z @ w + c))) - hard) * gew
            w -= 0.3 * (Z.T @ e / len(Z) + 3 / len(Z) * w)
            c -= 0.3 * e.mean()
        p = 1 / (1 + np.exp(-(np.clip((self.X - mu) / sd, -6, 6) @ w + c)))
        return np.where(known, y, p)


def outline(song, hard, learned=False):
    """Turns the loudness per beat into the course: drops, build-ups, calm and the drive line."""
    beats, loud, per, n = song.beats, song.loud, song.per, song.n
    state, on = np.zeros(len(hard)), False
    for i, v in enumerate(hard):
        on = v > (0.3 if on else 0.55)
        state[i] = on
    # changes shorter than a bar are noise (a fill or a breath)
    i = 0
    while i < len(state):
        j = i
        while j < len(state) and state[j] == state[i]:
            j += 1
        if j - i < 5 and i > 0:
            state[i:j] = state[i - 1]
        i = j
    drops, i = [], 0
    while i < len(state):
        j = i
        while j < len(state) and not state[j]:
            j += 1
        if j - i >= 6 and j < len(state):
            after, before = loud[j:j + 8], loud[max(i, j - 8):j]
            jump = after.mean() - before.mean() if len(after) >= 6 else 0
            if j - i >= 8 and state[j:j + 8].sum() >= (7 if learned else 6) and (learned or jump > 0):
                # the drop is the bar where full volume starts, with the biggest contrast; not the run-up before it
                c = [q for q in range(max(i + 2, j - 7), min(j + 9, len(beats) - 5)) if song.first[q]]
                kracht = loud + 6 * hard
                q = max(c, key=lambda q: kracht[q:q + 4].mean() - 0.5 * kracht[max(0, q - 4):q].mean(), default=j)
                state[i:q], state[q:max(q, j) + 1] = 0, 1
                j = max(j, q)
                drops.append(round(float(beats[q]), 3))
        i = max(j, i) + 1
    t10 = np.arange(0, n, 5) / features.FPS
    at = np.clip(np.searchsorted(beats, t10, "right") - 1, 0, len(beats) - 1)
    drive = np.where(state[at] > 0, np.maximum(hard[at], 0.65), np.minimum(hard[at], 0.25))
    F = song.F.copy()
    hs = np.interp(np.arange(n) / features.FPS, t10, drive)
    F[:, 1], F[:, 2] = song.g * (0.25 + 0.75 * hs), song.g * (0.3 + 0.5 * hs)
    lev = features.smooth(song.g, features.FPS // 2)
    lev = np.clip(lev / (np.percentile(lev, 95) + 1e-9), 0, 1)
    bpm, share = 60 / per, float(state.mean())
    kracht = 1.0 if learned else np.clip((song.total + 14) / 5, 0, 1)  # a quiet ballad is never really loud
    club = float(np.clip((bpm - 90) / 20, 0.35, 1) * np.clip(share / 0.25, 0, 1) * kracht)
    kicks = beats[(song.hit > 0.3) & (beats >= 0)]
    return F, dict(bpm=bpm, clarity=1.0, club=club, dur=n / features.FPS, beats=beats.round(3).tolist(),
            kicks=kicks.round(3).tolist(),
                   drops=drops, builds=[], breaks=[], level=lev[::5].round(3).tolist(),
                       hi=float(np.percentile(F[:, 8], 97)) + 1e-6), drive


class Plan(Entry):
    """Light plan from Spotify's analysis. `sure`: how well the forecasts have come true so far (None = not heard
    yet)."""

    def __init__(self, tid, a, song=None, hard=None, sure=None):
        self.tid = tid
        self.raw = a
        self.sure = sure
        self.known = None
        self.song = song or Song(a)
        self.hard = self.song.guess() if hard is None else hard
        F, an, drive = outline(self.song, self.hard, hard is not None)
        super().__init__(dict(id="plan:" + tid, title="", artist="", source="plan", analysis=an), None)
        self._F, self.drive = F, drive
        self.energy = 0.85  # a drawn plan has no sound: the genre comes from by ear
        self.ready()
        # beat numbers that follow Spotify's real bars: a bar can also have 3 or 5 beats once
        b, bars = np.array(an["beats"]), self.song.bars
        if len(bars):
            k = np.searchsorted(bars, b + 0.03, "right")  # 0 = before the first bar
            start = np.searchsorted(b, bars - 0.03)
            idx = np.arange(len(b)) - np.where(k > 0, start[np.maximum(k - 1, 0)], 0)
            lead = int((k == 0).sum())
            self.num = np.where(k > 0, 4 * (k - 1 + (lead + 3) // 4) + np.minimum(idx, 3),
                    np.arange(len(b)) + -lead % 4)
        else:
            self.num = np.arange(len(b))
        self.at = {int(n): i for i, n in reversed(list(enumerate(self.num)))}

    def keep(self, on):
        return self

    def teach(self, F, have):
        """Improves the plan with what has been heard. Returns a new plan, or None if too little is known yet."""
        have = np.asarray(have, bool)
        if have.sum() < 12 * features.FPS:
            return None
        b, y, known = self.song.beats, np.zeros(len(self.song.beats)), np.zeros(len(self.song.beats), bool)
        e = np.flatnonzero(np.diff(np.r_[0, have.astype(int), 0]))
        ref = np.asarray(F, np.float32)[have]
        # the real sound decides the tempo
        bpm, clear = own_tempo(np.asarray(F, np.float32), have)
        if bpm and clear > 0.2 and set_tempo(self.song.beats, self.song.bars, bpm)[2] != 1:
            return Plan(self.tid, self.raw, Song(self.raw, bpm))
        lines = structure.drive_curve(ref)  # everything heard together, so loud and quiet are weighed properly
        done = 0
        for i, j in zip(e[::2], e[1::2]):
            d = lines[done // 5:(done + j - i) // 5]
            done += j - i
            m = (b > i / features.FPS + 1) & (b < j / features.FPS - 1.2)
            if len(d) > 20:
                y[m] = np.interp(b[m] - i / features.FPS, np.arange(len(d)) / 10, d)
                known |= m
        hard = self.song.learn(y, known)
        if hard is None:
            return None
        sure = self.sure
        if self.sure is not None:  # how good was the previous forecast for what has just been added?
            new = known & ~self.known
            if new.sum() >= 2:
                ok = float(((self.hard[new] > 0.5) == (y[new] > 0.5)).mean())
                w = min(0.5, new.sum() / 24)
                sure = (1 - w) * self.sure + w * ok
        p = Plan(self.tid, self.raw, self.song, hard, 0.7 if sure is None else sure)
        p.known = known
        return p

    def cue(self, pos):
        c = super().cue(pos)
        i = c["beat"]
        c["beat"] = (int(self.num[i]) if 0 <= i < len(self.num)
                else i if i < 0 else int(self.num[-1]) + i - len(self.num) + 1)
        return c

    def pattern(self, bar):
        i = self.at.get(4 * bar)
        if i is None:
            raise IndexError("no such bar")
        b, F, out = self.a["beats"], self.F, np.zeros((16, 4))
        if self.top is None:
            self.top = np.percentile(F[::3, 5:9], 97, axis=0) + 0.05
        for q in range(16):
            j = i + q // 4
            if j < len(b) - 1 and self.num[j] // 4 == bar:
                c = int(round((b[j] + (b[j + 1] - b[j]) * (q % 4) / 4) * features.FPS))
                if 1 <= c < len(F) - 3:
                    out[q] = F[c - 1:c + 3, 5:9].max(0) / self.top
        if not out.any():
            raise IndexError("no notes in this bar")
        return np.minimum(out, 1.2)


class Plans:
    """Stores the raw analyses on disk and keeps the latest plans ready in memory."""

    def __init__(self, folder):
        self.dir, self.items, self.none = folder, {}, set()
        os.makedirs(folder, exist_ok=True)

    def add(self, tid, a, save=True):
        if not (isinstance(tid, str) and len(tid) == 22 and tid.isascii() and tid.isalnum() and valid(a)):
            raise ValueError("invalid analysis")
        p = Plan(tid, a)
        self.none.discard(tid)
        self.put(tid, p)
        if not save:
            return
        with open(os.path.join(self.dir, tid + ".tmp"), "w", encoding="utf8") as f:
            json.dump(a, f)
        os.replace(os.path.join(self.dir, tid + ".tmp"), os.path.join(self.dir, tid + ".json"))
        old = sorted((f for f in os.scandir(self.dir) if f.name.endswith(".json")), key=lambda f: f.stat().st_mtime)
        for f in old[:-2000]:  # clear out the oldest own copies
            os.remove(f.path)

    def put(self, tid, p):
        d = {k: v for k, v in self.items.items() if k != tid}
        d[tid] = p
        self.items = dict(list(d.items())[-6:])

    def load(self, tid):
        """Loads a previously received analysis from disk. May take a while, so not in the light loop."""
        if tid in self.items or tid in self.none:
            return
        try:
            with open(os.path.join(self.dir, os.path.basename(tid) + ".json"), encoding="utf8") as f:
                self.put(tid, Plan(tid, json.load(f)))
        except FileNotFoundError:
            self.none.add(tid)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            print("Unreadable plan:", type(e).__name__)
            self.none.add(tid)
