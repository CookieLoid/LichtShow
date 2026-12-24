"""Bibliotheek van geanalyseerde nummers. Bewaart alleen kenmerken, nooit audio."""
import bisect
import hashlib
import json
import os
import unicodedata
import re
import multiprocessing
import shutil
import subprocess
import threading
from concurrent.futures import CancelledError, ProcessPoolExecutor

import numpy as np

import ahead
import analysis as A
import band
import genre
import hits
import journey
import moments
import toll
import tease
import tones
import vibe

EXT = (".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aif", ".aiff")
VERSION = 2   # opbouw van de kenmerken; andere versies zijn onbruikbaar
HEARD = 2     # alleen nummers die zeker van Spotify zelf kwamen
# Rekenwijze: verandert vanzelf mee met elke wijziging aan de analyse of het genre. Alles wat met een andere versie
# berekend is,
# wordt herberekend uit de bewaarde kenmerken; opbouwen, spanning en plannen worden sowieso bij elk gebruik berekend.
def _rev():
    h = hashlib.sha256()
    for m in (A.__file__, genre.__file__,
            os.path.join(os.path.dirname(os.path.abspath(genre.__file__)), "genre.npz")):
        with open(m, "rb") as f:
            h.update(f.read().replace(b"\r", b""))
    return h.hexdigest()[:12]


REV = _rev()
# De naam van de genremap helpt om de stijl te kiezen: (minimum, maximum) van de clubscore
GENRES = {("techno", "house", "hardstyle", "hardcore", "drum", "dnb", "dubstep", "industrial", "trance",
        "rave"): (0.85, 1.0),
          ("carnaval", "foute"): (0.65, 1.0),
          ("chill", "lounge", "ambient", "klassiek", "classical", "sleep"): (0.0, 0.15)}


def genre_range(genre):
    g = genre.lower()
    return next((r for words, r in GENRES.items() if any(w in g for w in words)), (0.0, 1.0))


def folder_genre(rel, tag=""):
    """Welk genre bij een bestand hoort: de eerste map op zijn pad die een bekend genre noemt, anders het label in het bestand zelf, en
    anders gewoon de eerste map. Muziek die los in de hoofdmap staat, krijgt enkel een genre als het label dat zegt."""
    parts = re.split(r"[\\/]", rel)[:-1]
    return (next((p for p in parts if genre.named(p)), None) or (tag if tag and genre.named(tag) else None)
            or (parts[0] if parts else ""))


# without them (Windows) the av package does the same work
FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def av_probe(path):
    import av
    with av.open(path) as c:
        t = {k.lower(): v for s in c.streams.audio[:1] for k, v in s.metadata.items()}
        t.update({k.lower(): v for k, v in c.metadata.items()})
        return t, (c.duration or 0) / 1e6


def av_decode(path):
    """Mono samples, -1..1, at most twenty minutes."""
    import av
    out, n = [], 0
    with av.open(path) as c:
        r = av.AudioResampler(format="s16", layout="mono", rate=A.SR)
        for f in c.decode(audio=0):
            for q in r.resample(f):
                out.append(q.to_ndarray().ravel())
                n += len(out[-1])
            if n > 1200 * A.SR:
                break
        out += [q.to_ndarray().ravel() for q in r.resample(None)]
    return np.concatenate(out)[:1200 * A.SR].astype(np.float32) / 32768


def probe(path):
    """(titel, artiest, duur, genrelabel) van een muziekbestand."""
    name = os.path.splitext(os.path.basename(path))[0]
    if not FFMPEG:
        t, dur = av_probe(path)
        return t.get("title") or name, t.get("artist", ""), dur, str(t.get("genre", ""))[:60]
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=title,artist,genre",
            "-of", "json",
                        path], capture_output=True, timeout=30)
    f = json.loads(r.stdout or b"{}").get("format", {})
    t = {k.lower(): v for k, v in f.get("tags", {}).items()}
    return t.get("title") or name, t.get("artist", ""), float(f.get("duration", 0)), str(t.get("genre", ""))[:60]


def character(F, a, name=""):
    """Hoe het algoritme een nummer ziet, voor de lijst met nummers: hoe energiek de show wordt, hoe dansbaar en hoe druk het is, en hoeveel
    er hard, rustig of opbouw is."""
    e = Entry(dict(id="", title="", artist="", source="bestand", analysis=a, genre=name), None)
    e._F = F
    e.ready()
    a["fast"] = e.fast
    drive = np.asarray(e.drive)
    groove, busy, vim = e.nature
    groove, vim = genre.groovy(e.genres, groove), genre.lively(e.genres, vim)
    return dict(level=round(genre.level(genre.heat(e.energy, vim, e.genres), vim, groove), 3),
            energy=round(float(e.energy), 3), groove=round(float(groove), 3), busy=round(float(busy), 3),
                vim=round(float(vim), 3), hard=round(float((drive >= 0.6).mean()), 3),
                    calm=round(float((drive < 0.3).mean()), 3), builds=len(e.flow[1]), like=e.like)


def analyse(F, name=""):
    """(analyse, karakter)"""
    a = A.analyse_track(F)
    c = character(F, a, name)
    a["half"] = bool(a.get("half")) and c["energy"] < A.HEAVY       # drum & bass telt wel op het volle tempo
    return a, c


def tempo(a):
    """Het tempo zoals je het zou meetikken."""
    return a["bpm"] * (2 if a.get("fast") else 0.5 if a.get("half") else 1)


def analyse_file(path, rel=""):
    """Draait in een apart proces, zodat de lampen niet haperen. None = te kort (samples, effecten)."""
    title, artist, dur, tag = probe(path)
    if dur < 60:
        return None
    if FFMPEG:
        r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-t", "1200", "-ac",
                "1",
                            "-ar", str(A.SR), "-f", "s16le", "-"], capture_output=True, timeout=180)
        if r.returncode:
            raise RuntimeError(r.stderr.decode(errors="replace")[-200:])
        x = np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768
    else:
        x = av_decode(path)
    F = A.Extractor().feed(x)
    name = folder_genre(rel, tag)
    return title, artist, F.astype(np.float16), *analyse(F, name), name


def analyse_saved(path, name=""):
    return analyse(np.load(path).astype(np.float32), name)


def lower_priority():
    if hasattr(os, "nice"):
        os.nice(10)


SAMPLE = re.compile(r"cymatics|sample.?pack|instrument collection|(^|[\\/])(loops|samples|stems)[\\/]"
                    r"|\b\d{2,3}\s?bpm\b.*\b[a-g][#b]?\s?(min|maj)", re.I)


def is_sample(meta):
    """Losse loop of geluidseffect uit een samplepakket: geen nummer om op gehoor te herkennen, want het lijkt toevallig op alles."""
    return meta["source"] == "bestand" and bool(SAMPLE.search(meta["id"]) or SAMPLE.search(meta["title"]))


def climbs(drive, drops, per):
    """Lange, rustige aanlopen: [(begin, drop)]. Loopt vanaf elke drop terug zolang de muziek (op een korte uitschieter na) rustig is."""
    out, q = [], np.convolve(np.asarray(drive, float), np.ones(40) / 40, "same")
    for d in drops:
        i = j = min(int(d * 10) - 25, len(q) - 1)
        low = out[-1][1] * 10 if out else 0
        while i > max(low, j - 1200) and q[i] < 0.45:
            i -= 1
        if j - i >= 160 * per:              # minstens zestien tellen, anders is het een gewone korte break
            out.append((i / 10, float(d)))
    return out


class Entry:
    def __init__(self, meta, path):
        self.meta, self.path, self.a, self._F = meta, path, meta["analysis"], None
        self.gate = threading.RLock()
        self.top = self.drive = self.pace = self.wave = self.flow = self.trip = None
        self.energy, self.genres, self.like, self.riff = None, [], "", None
        # de noten van riff of melodie, en hoe duidelijk die zijn
        self.notes, self.tune = np.zeros((0, 4)), np.zeros(1)
        self.bloom, self.drums, self.drum_t, self.wall, self.mid = None, [], [], None, None
        self.fast = None        # tellen de lampen dubbel zo snel als het raster? (hardcore van 200 bpm)
        self.might = np.full(1, 0.7)    # hoe krachtig dit moment is binnen het nummer, 0..1 per 0,5 s
        self.lean = np.zeros(1) # gaat het de komende halve minuut omhoog of omlaag? Per 0,5 s
        self.vibe, self.good = None, []         # de klank per halve seconde (zie vibe.py), en hoe goed elke opbouw is
        self.teases = []        # valse toppen: het licht bouwt mee op, maar bewaart alles voor de echte drop
        self.climbs, self.lift, self.force, self.nature, self.traits = [], None, None, (0.0, 0.4, 0.0), None
        lo, hi = genre_range(meta.get("genre", ""))
        self.club = min(max(self.a["club"], lo), hi)

    @property
    def F(self):
        return np.load(self.path, mmap_mode="r") if self._F is None else self._F

    def keep(self, on):
        """Houdt de kenmerken in het geheugen zolang het nummer speelt."""
        self._F = np.array(np.load(self.path), np.float32) if on and self._F is None else self._F if on else None
        if on:
            self.ready()
        return self

    def ready(self):
        with self.gate:                 # de heranalyse en het licht kunnen hetzelfde nummer tegelijk klaarmaken
            return self._ready()

    def _ready(self):
        """Berekent hoe hard en hoe gespannen het nummer op elk moment is."""
        if self.drive is None:
            self.drive = A.settle(self.F, self.a, A.drive_curve(self.F))
        if self.force is None:
            self.traits = X, w = genre.parts(self.F, self.drive)
            self.force = genre.power(self.F, self.drive)
            self.nature = genre.nature(np.average(X, axis=0, weights=w) if len(X) else None, self.force, self.F)
        if self.energy is None:
            self.energy, self.genres, self.like = genre.song(self.F, self.drive, self.meta.get("genre", ""),
                    done=self.traits, vim=self.nature[2])
            self.played = band.whole(self.F)
            self.energy, self.genres = genre.remade(self.energy, self.genres, self.traits[0], self.played[0],
                    len(self.a["drops"]))
        # enkel als het ook zo klinkt: pop en losse samples kunnen hetzelfde patroon hebben
        if self.fast is None:
            self.fast = bool(self.a.get("fast")) and float(np.mean(np.asarray(self.drive) > 0.5)) >= 0.2 \
                and genre.song(self.F, self.drive, "", done=self.traits)[0] >= A.HEAVY
        if self.riff is None:
            self.riff = genre.riff(self.F)
            self.notes = tones.notes(self.F) if self.meta["source"] != "plan" else np.zeros((0, 4))
            self.tune = tones.clear(self.notes, len(self.F))
        if self.lift is None:
            self.lift = genre.course(self.force)
            # een plan van Spotify heeft geen echte klank
            H = vibe.rows(self.F) if self.meta["source"] != "plan" else np.zeros((0, 5))
            self.vibe = vibe.place(H) if len(H) >= 8 else None
            e = ahead.course(self.F, self.force, len(self.drive),
                    None if self.vibe is None else vibe.wall(H, self.vibe, np.percentile(H[:, 0], 96)))
            self.lean = (np.array([ahead.lean(lambda h: e[min(i + 10 * h, len(e) - 1)] - e[i])
                    for i in range(0, len(e), 5)])
                    if len(e) else np.zeros(1))
            self.might = ahead.power(e)[::5] if len(e) else np.full(1, 0.7)
        if self.bloom is None:
            self.bloom, self.drums = moments.voice(
                    self.F), moments.drums(self.F) if self.meta["source"] != "plan" else []
            self.wall = moments.wall(self.F)
            self.air = moments.airy(self.F)
            self.toll = toll.song(self.F) if self.meta["source"] != "plan" else np.zeros(1)
            self.mid = A.rolling(self.F)
            self.bare = moments.bare(self.F, self.a["bpm"]) if self.meta["source"] != "plan" else np.zeros((2, 1))
            self.drum_t = [i / A.FPS for i, w in self.drums]
        if self.pace is None:  # een plan van Spotify telt minder losse aanslagen dan echt geluid
            self.pace = A.pace_curve(self.F, 2.5 if self.meta["source"] == "plan" else 3.5)
        if self.flow is None:
            self.flow = A.flow(self.F, self.a, self.drive)
            self.hits = hits.rolls(self.F, 60 / self.a["bpm"], self.flow[1], self.flow[0], self.a["drops"])
            self.hit_t = [h[0] for h in self.hits]
            self.boom_t = [h[0] for h in self.a["boom"]]
            self.teases = (tease.plan(self.F, self.a, self.drive, A.tension_parts(self.F), self.flow[1])
                    if self.dance() else [])
            self.climbs = climbs(self.drive, self.a["drops"], 60 / self.a["bpm"])
            self.good = [self.rate(stop) for stop, _ in self.flow[2]]
            for q in self.teases:
                q["good"] = self.rate(q["top"])
        return self

    def rate(self, end):
        """Hoe goed de opbouw is die op `end` (s) eindigt, 0..1. Wat er in de laatste adem voor de drop gebeurt, telt niet mee."""
        return 0.5 if self.vibe is None else vibe.rate(self.vibe, end, 60 / self.a["bpm"])

    def dance(self):
        """Dansmuziek waarin het licht mag flitsen? Enkel daar heeft doven voor de drop zin."""
        return (self.club > 0.35
                and genre.heat(self.energy, genre.lively(self.genres, self.nature[2]), self.genres) >= 0.55)

    def cue(self, pos):
        """Toestand van het nummer op positie `pos` (s)."""
        a, b = self.a, self.a["beats"]
        per = 60 / a["bpm"]
        i = bisect.bisect_right(b, pos) - 1
        if not b:
            beat, ph = int(pos / per), pos / per % 1
        elif i < 0:
            beat, ph = -1, ((pos - b[0]) / per) % 1
        elif i + 1 < len(b):
            beat, ph = i, (pos - b[i]) / (b[i + 1] - b[i])
        else:
            x = (pos - b[-1]) / per
            beat, ph = i + int(x), x % 1
        bpm = a["bpm"]
        self.ready()
        # heel snelle muziek: de lampen tellen elke kick, het raster van de analyse blijft op de helft
        if self.fast:
            beat, ph, bpm = 2 * beat + (ph >= 0.5), ph * 2 % 1, 2 * bpm
        k = bisect.bisect_right(a["kicks"], pos) - 1
        d = bisect.bisect_right(a["drops"], pos) - 1
        since = pos - a["drops"][d] if d >= 0 else 99.0
        ten, builds, stops, arc, rest = self.ready().flow
        tension = float(np.interp(pos * 10, np.arange(len(ten)), ten))
        sec, to, prog = "groove", None, 0.0
        for s, e in rest:
            if s <= pos < e:
                sec = "break"
        if since < 16 * per:
            sec = "drop"
        flash = sec != "break"
        for (s, e), first in zip(builds, a["flash"]):
            if s <= pos < e:
                sec, to, prog, flash = "build", e - pos, float(np.clip((tension - 0.2) / 0.8, 0, 1)), pos >= first
        run, good = 0.0, 0.5
        for (s, e), r, first, q in zip(builds, a["run"], a["flash"], self.good):
            if s <= pos < e:
                good = q
            if r <= pos < e:  # vol op het moment dat de flitsen beginnen
                good, run = q, float(np.clip((pos - r) / max(first - r, 0.1), 0.01, 1))
        lv, hit = a["level"], None
        q = bisect.bisect_right(self.boom_t, pos) - 1
        boom = (q, pos - self.boom_t[q], a["boom"][q][1]) if q >= 0 and pos - self.boom_t[q] < 2 else None
        k2 = bisect.bisect_right(self.hit_t, pos) - 1
        if k2 >= 0 and pos - self.hit_t[k2] < (self.hits[k2][2] or 0.8 * per) + 0.02:
            hit = (k2, pos - self.hit_t[k2], *self.hits[k2][1:])
        step = a["steps"][min(i, len(a["steps"]) - 1)] if a.get("steps") and sec == "build" and i >= 0 else 0
        held = None
        if run and any(q["d"] and pos < q["s"] < pos + 40 * per for q in self.teases):
            run = 0.0                           # de aanloop begint pas waar de klim begint
        for q in self.teases:
            # hetzelfde als voor een echte drop: niemand mag zien dat hij niet komt
            if q["s"] <= pos < q["top"]:
                x, good = (pos - q["s"]) / (q["top"] - q["s"]), q["good"]
                sec, to, flash, prog = "build", q["top"] - pos, pos >= q["first"], float(max(0.15 + 0.85 * x,
                        prog if sec == "build" else 0))
                run = float(np.clip((pos - q["s"]) / max(q["first"] - q["s"], 0.1), 0.01, 1))
                tension = max(tension, 0.2 + 0.8 * x)
            elif q["top"] <= pos < q["end"]:
                left = q["d"] - pos if q["d"] else None
                if pos >= q["again"]:
                    sec, to, flash, run, prog = "build", left, True, 1.0, float(
                            np.clip(1 - left / (q["d"] - q["again"]), 0.3, 1))
                else:
                    sec, to, flash, run, prog, hit, boom = "build", left, False, 0.0, 0.0, None, None
                    held = (pos - q["top"]) * a["bpm"] / 60
                    tension = 0.3
        F = self.F
        if self.trip is None:  # het verloop van het hele nummer, op de maten die de show telt
            num = np.asarray(getattr(self, "num", np.arange(len(b))))
            on1 = np.flatnonzero(num % 4 == 0)
            self.trip = journey.Journey(F, np.asarray(b, float)[on1], num[on1] // 4, a["drops"], builds, rest)
        story = self.trip.at(pos, per)
        drive = float(self.drive[min(max(int(pos * 10), 0), len(self.drive) - 1)])
        mid = float(self.mid[min(max(int(pos * 10), 0), len(self.mid) - 1)]) if len(self.mid) else 0.0
        if run and sec != "build":  # de aanloop naar de drop: het licht groeit, flitsen komen pas in de opbouw zelf
            sec, drive, flash, hit = "break", min(drive, 0.3), False, None
        elif sec == "break" and story.get("part") in ("drop", "groove"):
            # een korte dip binnen een hard deel: gewoon doorgaan
            sec, drive, flash = "groove", max(drive, 0.6), True
        hi = F[int(np.clip(pos * A.FPS, 0, len(F) - 1)), 8] / a["hi"]
        pace = float(self.pace[min(max(int(pos * 10), 0), len(self.pace) - 1)])
        climb = next((float(np.clip((pos - s) / (e - s), 0, 1)) for s, e in self.climbs if s <= pos < e), 0.0)
        lift = float(self.lift[min(max(int(pos * 10), 0), len(self.lift) - 1)]) if len(self.lift) else 0.0
        force = float(self.force[min(max(int(pos * 10), 0), len(self.force) - 1)]) if len(self.force) else 0.0
        bloom = float(self.bloom[min(max(int(pos * A.FPS), 0), len(self.bloom) - 1)]) if len(self.bloom) else 0.0
        j = bisect.bisect_right(self.drum_t, pos) - 1
        drum = ((self.drum_t[j], pos - self.drum_t[j], self.drums[j][1]) if j >= 0 and pos - self.drum_t[j] < 1
                else None)
        wall = float(self.wall[min(max(int(pos * A.FPS), 0), len(self.wall) - 1)]) if len(self.wall) else 0.0
        kaal, gat = (float(q) for q in self.bare[:, min(max(int(pos * 10), 0), self.bare.shape[1] - 1)])
        note, tune = tones.at(self.notes, self.tune, pos)
        return dict(step=step if held is None and sec == "build" else 0, note=note, tune=tune,
                toll=float(self.toll[min(max(int(pos * 10), 0), len(self.toll) - 1)]),
                air=float(self.air[min(max(int(pos * 2), 0), len(self.air) - 1)]), bare=kaal, gap=gat, good=good,
                power=float(self.might[min(max(int(pos * 2), 0), len(self.might) - 1)]),
                lean=float(self.lean[min(max(int(pos * 2), 0), len(self.lean) - 1)]), held=held, wall=wall,
                bloom=bloom, drum=drum, mid=mid, lift=lift, force=force, zest=self.nature[0], busy=self.nature[1],
                vim=self.nature[2], climb=climb, club=self.club, drive=drive, section=sec, beat=beat,
                phase=float(np.clip(ph, 0, 0.999)), bpm=bpm,
                    level=lv[int(np.clip(pos * 10, 0, len(lv) - 1))] if lv else 0.5,
                    since_kick=pos - a["kicks"][k] if k >= 0 else 9.0, since_drop=since, to_drop=to, tension=tension,
                        **{"arc": float(np.interp(pos * 10, np.arange(len(arc)), arc)),
                        "song": self.meta["id"], **story},
                        dark=any(s <= pos < e for s, e in stops),
                    progress=prog, run=run, flash=flash, pace=pace, hit=hit, boom=boom,
                        riff=float(self.riff[min(max(int(pos * 10), 0), len(self.riff) - 1)]),
                        high=float(np.clip(hi, 0, 1)), pattern=self.pattern,
                    change=A.tonal_change(F[max(0, int(pos * A.FPS) - 85):max(0, int(pos * A.FPS) + 10)]))

    def pattern(self, bar):
        """De echte noten (kick, laag, snare, hihat) van deze maat, per 16e noot."""
        b, F = self.a["beats"], self.F
        if self.top is None:
            self.top = np.percentile(np.asarray(F[::3, 5:9], np.float32), 97, axis=0) + 0.05
        out = np.zeros((16, 4))
        for q in range(16):
            i = bar * 4 + q // 4
            if 0 <= i < len(b) - 1:
                c = int(round((b[i] + (b[i + 1] - b[i]) * (q % 4) / 4) * A.FPS))
                if 1 <= c < len(F) - 3:
                    out[q] = np.asarray(F[c - 1:c + 3, 5:9], np.float32).max(0) / self.top
        if not out.any():
            raise IndexError("no notes in this bar")
        return np.minimum(out, 1.2)


def words(t, every=False):
    """Woorden van een titel zonder toevoegingen als (Radio Edit), feat. of remaster. Met every tellen haakjes mee, want daar staat vaak wie de remix maakte."""
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    if not every:
        t = re.sub(r"[(\[].*?[)\]]", " ", t)
    t = re.sub(r"\b(feat|ft|featuring|remaster(ed)?|radio|extended|original|edit|mix|version)\b.*", " ", t)
    return set(re.findall(r"[a-z0-9]+", t))


def wave(F, have=None, bins=360):
    """Golfvorm van het nummer zelf: per stukje [volume, bas, midden, hoog] van 0 tot 100, of None als het nog niet gehoord is."""
    n = len(F)
    X = np.stack([F[:, 0], np.maximum(F[:, 1], F[:, 2]), F[:, 3], F[:, 4]], 1).astype(np.float32)
    ok = np.ones(n, bool) if have is None else have
    if not ok.any():
        return [None] * bins
    top = np.percentile(X[ok], 99, axis=0) + 1e-6
    e = np.linspace(0, n, bins + 1).astype(int)
    out = []
    for a, b in zip(e[:-1], e[1:]):
        m = ok[a:b]
        out.append([int(q) for q in np.clip(np.percentile(X[a:b][m], 80, axis=0) / top, 0, 1) * 100] if m.any()
                else None)
    return out


class Closed(Exception):
    """De server stopt: het nummer blijft gewoon in de rij staan."""


def same(F, own):
    """Is dit dezelfde opname? Vergelijkt stukken van 10 s verspreid over het hele nummer, op (bijna) dezelfde plek."""
    n = 10 * A.FPS
    if min(len(F), len(own)) < 3 * n:
        return False
    at = np.linspace(0, len(F) - n, 14)[1:-1].astype(int)
    return bool(np.median([A.align(F[i:i + n], own, i - 200, i + 200)[1] for i in at]) > 0.5)


class Library:
    closed = False

    def close(self):
        self.closed = True
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)

    def __init__(self, folder, music=None):
        self.dir, self.music = folder, music
        os.makedirs(folder, exist_ok=True)
        self.items, self.busy, self.pool, self.gen = {}, "", None, 0
        for f in os.listdir(folder):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(folder, f), encoding="utf8") as fh:
                        m = json.load(fh)
                    if m.get("source") == "spotify" and m.get("heard") != HEARD:
                        continue  # geleerd toen het pc-programma nog een ander programma kon horen: opnieuw leren
                    if m.get("version") == VERSION:
                        self.items[m["id"]] = Entry(m, os.path.join(folder, f[:-5] + ".npy"))
                except (OSError, ValueError, KeyError) as e:
                    print("Skipped:", f, e)

    def _path(self, tid):
        return os.path.join(self.dir, hashlib.sha256(tid.encode()).hexdigest()[:24])

    def work(self, fn, *args):
        """Voert zwaar rekenwerk uit in een apart proces met lage prioriteit."""
        if self.closed:
            raise Closed
        if self.pool is None:
            self.pool = ProcessPoolExecutor(1, multiprocessing.get_context("spawn"), lower_priority)
        return self.pool.submit(fn, *args).result()

    def add(self, tid, title, artist, source, F, a=None, **extra):
        if a is None:
            a, extra["seen"] = self.work(analyse, np.asarray(F, np.float32), extra.get("genre", ""))
        m = dict(version=VERSION, rev=REV, id=tid, title=title, artist=artist, source=source, analysis=a, **extra)
        p = self._path(tid)
        np.save(p + ".new.npy", F.astype(np.float16))
        with open(p + ".tmp", "w", encoding="utf8") as f:
            json.dump(m, f)
        os.replace(p + ".new.npy", p + ".npy")
        os.replace(p + ".tmp", p + ".json")
        return self.show(Entry(m, p + ".npy"))

    def show(self, e):
        self.items = {**self.items, e.meta["id"]: e}  # nieuwe dict: veilig tegenover andere threads
        self.gen += 1
        return e

    def renew(self, e):
        """Herberekent een opgeslagen nummer met de huidige rekenwijze. De kenmerken en alle andere gegevens blijven."""
        if e.meta.get("rev") == REV:
            return e
        a, seen = self.work(analyse_saved, e.path, e.meta.get("genre", ""))
        m = {**e.meta, "rev": REV, "analysis": a, "seen": seen}
        if e.meta["id"] not in self.items:  # intussen verwijderd
            return e
        p = e.path[:-4]
        with open(p + ".tmp", "w", encoding="utf8") as f:
            json.dump(m, f)
        os.replace(p + ".tmp", p + ".json")
        return self.show(Entry(m, e.path))

    def remove(self, tid):
        if tid in self.items:
            self.items = {k: v for k, v in self.items.items() if k != tid}
            self.gen += 1
            for e in (".json", ".npy"):
                try:
                    os.remove(self._path(tid) + e)
                except FileNotFoundError:
                    pass

    def clear(self, source):
        """Wist alle analyses van een soort: "bestand" (eigen muziek) of "spotify" (geleerd door te luisteren)."""
        for tid in [k for k, e in self.items.items() if e.meta["source"] == source]:
            self.remove(tid)
        if source == "bestand":
            try:
                os.remove(os.path.join(self.dir, "overgeslagen2.txt"))
            except FileNotFoundError:
                pass

    def own(self, title, artist, dur):
        """Eigen bestand dat bij dit Spotify-nummer hoort: zelfde titel, artiest en (bijna) dezelfde lengte."""
        t, a = words(title), words(artist)
        exact, best = words(title, True), None
        for e in self.items.values():
            d = abs(e.a["dur"] - dur)
            if e.meta["source"] != "bestand" or d > 2 or not t:
                continue
            w = words(e.meta["title"])
            name = os.path.splitext(e.meta["id"].split(":")[1].replace("\\", "/").split("/")[-1])[0]
            w2 = w | words(e.meta["artist"]) | words(name)
            # Spotify schrijft "Titel - X Remix", een bestand heet vaak "Titel (X Remix)"
            full = words(e.meta["title"], True)
            if (w == t or t <= w2 or t <= w2 | full | words(name, True)) and a & w2:
                # dezelfde remix gaat voor op een andere versie met dezelfde lengte
                r = (full != exact, d)
                if best is None or r < best[0]:
                    best = (r, e)
        return best and best[1]

    def alias(self, name, artist, dur, real=None):
        """Onder welk id is dit Spotify-nummer al geleerd? Windows kent het id van Spotify niet, dus telt ook titel, artiest en lengte."""
        t, a = words(name), words(artist)
        known = self.items.get("spotify:" + real) if real else None
        # een id van een ander nummer telt niet
        if known and (words(known.meta["title"]) & t if t else known.meta["title"] == name):
            return real
        for k, e in self.items.items():
            if (e.meta["source"] == "spotify" and k.startswith("spotify:") and abs(e.a["dur"] - dur) < 2
                    and words(e.meta["title"]) == t and a & words(e.meta["artist"])):
                return k[8:]
        return real

    def listing(self):
        return [dict(id=k, title=e.meta["title"], artist=e.meta["artist"], source=e.meta["source"],
                genre=e.meta.get("genre", ""), bpm=round(tempo(e.a)),
                     dur=round(e.a["dur"]), drops=len(e.a["drops"]),
                         **{q: e.meta.get("seen", {}).get(q)
                         for q in ("level", "groove", "busy", "vim", "hard", "calm", "builds", "like")})
                for k, e in sorted(self.items.items(), key=lambda x: x[1].meta["title"].lower())]

    # --- eigen bestanden -------------------------------------------------
    def scan(self):
        """Analyseert nieuwe muziekbestanden. Draait in een eigen thread."""
        if self.busy:
            return
        skipf = os.path.join(self.dir, "overgeslagen2.txt")
        try:
            old = [e for e in self.items.values() if e.meta.get("rev") != REV]
            old.sort(key=lambda e: e.meta["source"] != "spotify")  # wat je op Spotify speelde eerst
            for i, e in enumerate(old):
                self.busy = f"improving {i + 1} of {len(old)}"
                try:
                    self.renew(self.items.get(e.meta["id"], e))
                except (Exception, CancelledError) as x:
                    if self.closed:
                        return
                    print("Improving failed:", e.meta["title"], type(x).__name__, x)
                    if "Broken" in type(x).__name__:
                        self.pool = None
            if not self.music or not os.path.isdir(self.music):
                return
            self.busy = "searching"
            skip = set()
            if os.path.exists(skipf):
                with open(skipf, encoding="utf8") as f:
                    skip = set(f.read().splitlines())
            todo = []
            # hetzelfde bestand in een verplaatste map niet opnieuw analyseren
            tail = lambda tid, name: (name, *tid.rsplit(":", 2)[1:])
            have = {tail(k, re.split(r"[\\/]", k.rsplit(":", 2)[0])[-1].removeprefix("file:"))
                    for k in [*self.items, *skip] if k.startswith("file:")}
            for root, _, files in os.walk(self.music):
                for f in files:
                    p = os.path.join(root, f)
                    if f.lower().endswith(EXT) and not f.startswith("._"):
                        st, rel = os.stat(p), os.path.relpath(p, self.music)
                        tid = f"file:{rel}:{st.st_size}:{int(st.st_mtime)}"
                        if tail(tid, f) not in have:
                            todo.append((genre_range(rel)[0] == 0, tid, p, rel))
            todo.sort()  # dansmuziek eerst
            for i, (_, tid, p, rel) in enumerate(todo):
                self.busy = f"analysing {i + 1} of {len(todo)}"
                try:
                    r = self.work(analyse_file, p, rel)
                    if r:
                        self.add(tid, r[0], r[1], "bestand", r[2], r[3], seen=r[4], genre=r[5])
                        continue
                except (Exception, CancelledError) as e:
                    if self.closed:  # herstart: niets overslaan, straks verder
                        return
                    print("Analysis failed:", os.path.basename(p), type(e).__name__, e)
                    if "Broken" in type(e).__name__:
                        self.pool = None
                    if not os.path.exists(p):  # schijf even weg of bestand verplaatst
                        continue
                with open(skipf, "a", encoding="utf8") as f:
                    f.write(tid + "\n")
        finally:
            self.busy = ""


class Heard(Entry):
    """Een nummer dat nog niet helemaal gehoord is. Wie terugspoelt, krijgt voor het stuk dat al gehoord is meteen de geplande show."""

    def __init__(self, track, F, a, until):
        super().__init__(dict(id="heard:" + track["id"], title=track["name"], artist=track["artist"],
                source="gehoord", analysis=a, rev=REV),
                "")
        self._F, self.tid, self.until = np.asarray(F, np.float32), track["id"], until

    def keep(self, on):
        return self.ready() if on else self


class Learner:
    """Verzamelt kenmerken van Spotify-nummers terwijl ze spelen.

    Stukken worden samengevoegd: pauzeren, spoelen of later verder luisteren is geen probleem. Wordt een
    nummer daarna vollediger gehoord, dan wordt de analyse opnieuw gemaakt."""

    def __init__(self):
        self.track, self.rows, self.offs, self.skip = None, [], [], False
        self.parts = {}  # id -> (track, F, gehoord-masker, dekking bij de laatste analyse)

    def cover(self):
        """Deel van het huidige nummer dat al gehoord is (0..1). Wat twee keer te horen was, telt maar een keer."""
        if not self.track:
            return 0.0
        n = max(int(self.track["dur"] * A.FPS), 1)
        p = self.parts.get(self.track["id"])
        have = p[2].copy() if p else np.zeros(n, bool)
        off = float(np.median(self.offs)) if self.offs else None
        for t0, rows in list(self.rows) if off is not None else []:
            i = int(round((t0 + off) * A.FPS))
            have[max(0, i):max(0, i + len(rows))] = True
        return float(have.mean())

    def cut(self):
        """Sluit het lopende stuk af, bv. als er van audiobron gewisseld wordt."""
        done = self.commit()
        self.rows, self.offs, self.skip = [], [], False
        return done

    def jumped(self, now):
        """Er is gespoeld. Wat er rond de sprong te horen was, hoort op een andere plek: niet meenemen."""
        self.rows = [r for r in self.rows if r[0] < now - 2]
        self.skip = True

    def spotify(self, track, pos, now, known=None):
        """Nieuwe meting van Spotify. Geeft (track, F) als er genoeg gehoord is voor een (betere) analyse."""
        done, off = None, pos - now
        if self.track and track and track["id"] == self.track["id"] and track.get("name") != self.track.get("name"):
            # hetzelfde id bij een andere titel: wat er gehoord is, hoort misschien bij een ander nummer
            self.rows, self.offs, self.track = [], [], None
        other = self.track is None or track is None or track["id"] != self.track["id"]
        if other or (self.offs and abs(off - float(np.median(self.offs))) > 1.0):
            done = self.cut()
            self.track = track
        self.skip = False
        if track:
            self.offs.append(off)
            if (done is None and self.rows and self.cover() >= 0.9
                    and (self.parts.get(track["id"]) or (0, 0, 0, 0.0))[3] < 0.9):
                done = self.commit()        # genoeg gehoord: meteen leren, niet pas als het nummer gedaan is
                self.rows = []
            if known is not None and track["id"] not in self.parts and len(known) == int(track["dur"] * A.FPS):
                F = np.array(known, np.float32)
                self.parts[track["id"]] = (track, F, have := F.any(1), float(have.mean()))
        return done

    def audio(self, t0, rows):
        if self.track and len(rows) and not self.skip:
            self.rows.append((t0, rows))

    def view(self):
        """(F, gehoord) van het lopende nummer tot nu toe, zonder iets te veranderen."""
        if not self.track or not self.offs:
            return None
        n = int(self.track["dur"] * A.FPS)
        p = self.parts.get(self.track["id"])
        F, have = (p[1].copy(), p[2].copy()) if p else (np.zeros((n, A.NF), np.float32), np.zeros(n, bool))
        off = float(np.median(self.offs))
        for t0, rows in list(self.rows):
            i = int(round((t0 + off) * A.FPS))
            a, b = max(0, -i), min(len(rows), n - i)
            if b > a:
                F[i + a:i + b], have[i + a:i + b] = rows[a:b], True
        return F, have

    def ahead(self, pos):
        """(F, dekking, tot waar) als het stuk na `pos` al eens gehoord is. Een gaatje van hoogstens een seconde telt niet."""
        v = self.view()
        if v is None or pos < 0:
            return None
        F, have = v
        i, n = int(pos * A.FPS), 0
        blok = (have[i:i + (len(have) - i) // A.FPS * A.FPS].reshape(-1, A.FPS).mean(1) if i < len(have)
                else np.zeros(0))
        while n < len(blok) and blok[n:n + 2].max() >= 0.5:
            n += 1
        return F, float(have.mean()), pos + n

    def commit(self):
        if not self.track or len(self.offs) < 3 or not self.rows:
            return None
        tid, n = self.track["id"], int(self.track["dur"] * A.FPS)
        if n < 30 * A.FPS or n > 1200 * A.FPS:
            return None
        _, F, have, last = self.parts.pop(tid, None) or (0, np.zeros((n, A.NF), np.float32), np.zeros(n, bool), 0.0)
        off = float(np.median(self.offs))
        for t0, rows in self.rows:
            i = int(round((t0 + off) * A.FPS))
            a, b = max(0, -i), min(len(rows), n - i)
            if b > a:
                F[i + a:i + b], have[i + a:i + b] = rows[a:b], True
        cov = float(have.mean())
        ready = cov >= 0.9 and cov > last + 0.02 and np.percentile(F[:, 0], 60) > 1e-3
        self.parts[tid] = (self.track, F, have, cov if ready else last)
        while len(self.parts) > 8:
            self.parts.pop(next(iter(self.parts)))
        return (self.track, F.copy()) if ready else None
