"""Library of analysed songs. Stores only features, never audio."""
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
import time
from concurrent.futures import CancelledError, ProcessPoolExecutor

import numpy as np

import ahead
import analysis
import features
import rhythm
import structure
import surge
import band
import bounce
import genre
import hits
import journey
import marks
import memory
import moments
import toll
import tease
import tones
import vibe
from maths import clamp
from tuning import SMALL

RECENT = 600  # seconds that a song stays ready to play after it was last needed
IDLE = 60  # seconds without work after which the separate process stops
EXT = (".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aif", ".aiff")
VERSION = 2  # layout of the features; other versions are unusable
HEARD = 2  # only songs that certainly came from Spotify itself
# Calculation method: changes along automatically with every change to the analysis or the genre. Everything
# calculated with another version is recalculated from the stored features; build-ups, tension and plans are
# calculated at every use anyway. Which version of the analysis made the stored songs. Raise it whenever a change in
# analysis.py, genre.py or genre.npz should reach songs that were analysed before: the server then analyses them all
# again.
REV = "779c5930ae18"
# The name of the genre folder helps choose the style: (minimum, maximum) of the club score
GENRES = {("techno", "house", "hardstyle", "hardcore", "drum", "dnb", "dubstep", "industrial", "trance",
        "rave"): (0.85, 1.0),
          ("carnaval", "foute"): (0.65, 1.0),
          ("chill", "lounge", "ambient", "klassiek", "classical", "sleep"): (0.0, 0.15)}


def genre_range(genre):
    g = genre.lower()
    return next((r for words, r in GENRES.items() if any(w in g for w in words)), (0.0, 1.0))


def folder_genre(rel, tag=""):
    """Which genre belongs to a file: the first folder on its path that names a known genre, otherwise the tag in the
    file itself, and otherwise simply the first folder. Music loose in the main folder only gets a genre if the
    tag says so."""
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
        r = av.AudioResampler(format="s16", layout="mono", rate=features.SR)
        for f in c.decode(audio=0):
            for q in r.resample(f):
                out.append(q.to_ndarray().ravel())
                n += len(out[-1])
            if n > 1200 * features.SR:
                break
        out += [q.to_ndarray().ravel() for q in r.resample(None)]
    return np.concatenate(out)[:1200 * features.SR].astype(np.float32) / 32768


def probe(path):
    """(title, artist, duration, genre tag) of a music file."""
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
    """How the algorithm sees a song, for the song list: how energetic the show gets, how danceable and how busy it
    is, and how much of it is loud, calm or build-up."""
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
    """(analysis, character)"""
    a = analysis.analyse_track(F)
    c = character(F, a, name)
    a["half"] = bool(a.get("half")) and c["energy"] < rhythm.HEAVY  # drum & bass does count at full tempo
    return a, c


def tempo(a):
    """The tempo as you would tap it."""
    return a["bpm"] * (2 if a.get("fast") else 0.5 if a.get("half") else 1)


def analyse_file(path, rel=""):
    """Runs in a separate process, so the lamps do not stutter. None = too short (samples, effects)."""
    title, artist, dur, tag = probe(path)
    if dur < 60:
        return None
    if FFMPEG:
        r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-t", "1200", "-ac",
                "1",
                            "-ar", str(features.SR), "-f", "s16le", "-"], capture_output=True, timeout=180)
        if r.returncode:
            raise RuntimeError(r.stderr.decode(errors="replace")[-200:])
        x = np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768
    else:
        x = av_decode(path)
    F = features.Extractor().feed(x)
    name = folder_genre(rel, tag)
    return title, artist, F.astype(np.float16), *analyse(F, name), name


def analyse_saved(path, name=""):
    return analyse(np.load(path).astype(np.float32), name)


def lower_priority():
    memory.lean()
    if hasattr(os, "nice"):
        os.nice(10)


SAMPLE = re.compile(r"cymatics|sample.?pack|instrument collection|(^|[\\/])(loops|samples|stems)[\\/]"
                    r"|\b\d{2,3}\s?bpm\b.*\b[a-g][#b]?\s?(min|maj)", re.I)


def is_sample(meta):
    """Loose loop or sound effect from a sample pack: not a song to recognise by ear, because it matches everything
    by chance."""
    return meta["source"] == "bestand" and bool(SAMPLE.search(meta["id"]) or SAMPLE.search(meta["title"]))


def climbs(drive, drops, per):
    """Long, calm run-ups: [(start, drop)]. Walks back from each drop as long as the music is calm (apart from a
    short spike)."""
    out, q = [], np.convolve(np.asarray(drive, float), np.ones(40) / 40, "same")
    for d in drops:
        i = j = min(int(d * 10) - 25, len(q) - 1)
        low = out[-1][1] * 10 if out else 0
        while i > max(low, j - 1200) and q[i] < 0.45:
            i -= 1
        if j - i >= 160 * per:  # at least sixteen beats, otherwise it is an ordinary short break
            out.append((i / 10, float(d)))
    return out


class Entry:
    _read = None  # the sound of the song, only while something is being calculated from it

    def __init__(self, meta, path):
        self.meta = meta
        self.path = path
        self.a = meta["analysis"]
        self._F = None
        self.used = 0.0  # when this song was last needed
        self.gate = threading.RLock()
        self._blank()
        lo, hi = genre_range(meta.get("genre", ""))
        self.club = min(max(self.a["club"], lo), hi)

    def _blank(self):
        """Nothing calculated yet."""
        self.top = self.drive = self.pace = self.wave = self.flow = self.trip = self.falls = self.growl = None
        self.energy = None
        self.genres = []
        self.like = ""
        self.riff = None
        # the notes of riff or melody, and how clear they are
        self.notes, self.tune = np.zeros((0, 4)), np.zeros(1)
        self.bloom = None
        self.drums = []
        self.drum_t = []
        self.wall = None
        self.mid = None
        self.fast = None  # do the lamps count twice as fast as the grid? (200 bpm hardcore)
        self.might = np.full(1, 0.7)  # how powerful this moment is within the song, 0..1 per 0.5 s
        self.lean = np.zeros(1)  # will it go up or down in the coming half minute? Per 0.5 s
        self.vibe, self.good = None, []  # the sound per half second (see vibe.py), and how good each build-up is
        self.teases = []  # fake peaks: the light builds up along, but saves everything for the real drop
        self.climbs = []
        self.marks, self.mark_t, self.own, self.weights = None, None, [], None  # what makes this song special
        self.lift = None
        self.force = None
        self.nature = (0.0, 0.4, 0.0)
        self.traits = None

    def forget(self):
        """Lets go of everything that ready() calculated. If the song plays again, it calculates the same again."""
        with self.gate:
            if self._F is None and time.monotonic() - self.used > RECENT:
                self._blank()

    def shape(self):
        """The waveform for the page."""
        with self.gate:
            self.used = time.monotonic()
            if self.wave is None:
                self.wave = wave(np.asarray(self.F, np.float32))
            return self.wave

    @property
    def F(self):
        """What is heard in the song. Read as a whole and never mapped: on Linux every file that was mapped once goes on
        counting as memory of the app, and with a large collection that adds up to hundreds of megabytes."""
        F = self._F if self._F is not None else self._read
        return np.load(self.path) if F is None else F

    def keep(self, on):
        """Keeps the features in memory as long as the song plays."""
        self._F = np.array(np.load(self.path), np.float32) if on and self._F is None else self._F if on else None
        if on:
            self.ready()
        return self

    def ready(self):
        with self.gate:  # the reanalysis and the light can prepare the same song at the same time
            self.used = time.monotonic()
            return self._ready()

    def _ready(self):
        """Calculates how loud and how tense the song is at every moment."""
        if self._F is None and self.drive is None:
            self._read = np.load(self.path)  # once for all these sums; apart from _F, which belongs to a playing song
        try:
            return self._work_out()
        finally:
            self._read = None

    def _work_out(self):
        if self.drive is None:
            self.drive = structure.settle(self.F, self.a, structure.drive_curve(self.F))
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
        # only if it sounds like it too: pop and loose samples can have the same pattern
        if self.fast is None:
            self.fast = bool(self.a.get("fast")) and float(np.mean(np.asarray(self.drive) > 0.5)) >= 0.2 \
                and genre.song(self.F, self.drive, "", done=self.traits)[0] >= rhythm.HEAVY
        if self.riff is None:
            self.riff = genre.riff(self.F)
            self.notes = tones.notes(self.F) if self.meta["source"] != "plan" else np.zeros((0, 4))
            self.tune = tones.clear(self.notes, len(self.F))
        if self.lift is None:
            self.lift = genre.course(self.force)
            # a plan from Spotify has no real sound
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
            self.mid = structure.rolling(self.F)
            self.bare = moments.bare(self.F, self.a["bpm"]) if self.meta["source"] != "plan" else np.zeros((2, 1))
            self.drum_t = [i / features.FPS for i, w in self.drums]
        if self.pace is None:  # a plan from Spotify counts fewer separate onsets than real sound
            self.pace = structure.pace_curve(self.F, 2.5 if self.meta["source"] == "plan" else 3.5)
        if self.flow is None:
            self.flow = structure.flow(self.F, self.a, self.drive)
            self.hits = hits.rolls(self.F, 60 / self.a["bpm"], self.flow[1], self.a["drops"])
            self.hit_t = [h[0] for h in self.hits]
            self.boom_t = [h[0] for h in self.a["boom"]]
            self.teases = (tease.plan(self.F, self.a, self.drive, structure.tension_parts(self.F), self.flow[1])
                    if self.dance() else [])
            self.climbs = climbs(self.drive, self.a["drops"], 60 / self.a["bpm"])
            self.good = [self.rate(stop) for stop, _ in self.flow[2]]
            for q in self.teases:
                q["good"] = self.rate(q["top"])
        return self

    def growls(self):
        """Does it sound like dubstep, whatever the names say?"""
        if self.growl is None:
            self.growl = self.meta["source"] != "plan" and bounce.sniff(self.F)
        return self.growl

    def rate(self, end):
        """How good the build-up ending at `end` (s) is, 0..1. What happens in the last breath before the drop does
        not count."""
        return 0.5 if self.vibe is None else vibe.rate(self.vibe, end, 60 / self.a["bpm"])

    def dance(self):
        """Dance music in which the light may flash? Only there does dimming before the drop make sense."""
        return (self.club > 0.35
                and genre.heat(self.energy, genre.lively(self.genres, self.nature[2]), self.genres) >= 0.55)

    def cue(self, pos):
        """State of the song at position `pos` (s)."""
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
        if len(b) > 40:  # music that speeds up or slows down: count with the tempo of this moment
            j = min(max(i, 0), len(b) - 17)
            now = (b[j + 16] - b[j]) / 16
            per = now if 0.01 < abs(now / per - 1) < 0.5 else per
        bpm = 60 / per
        self.ready()
        # very fast music: the lamps count every kick, the analysis grid stays at half
        if self.fast:
            beat, ph, bpm = 2 * beat + (ph >= 0.5), ph * 2 % 1, 2 * bpm
        k = bisect.bisect_right(a["kicks"], pos) - 1
        d = bisect.bisect_right(a["drops"], pos) - 1
        since = pos - a["drops"][d] if d >= 0 else 99.0
        if self.weights is None:
            self.weights = marks.weights(self.F, a) if self.meta["source"] != "plan" else []
        heavy = lambda k: self.weights[k] if 0 <= k < len(self.weights) else 1.0
        ten, builds, stops, arc, rest = self.ready().flow
        tension = float(np.interp(pos * 10, np.arange(len(ten)), ten))
        sec, to, prog = "groove", None, 0.0
        for s, e in rest:
            if s <= pos < e:
                sec = "break"
        if since < 16 * per and heavy(d) >= SMALL:
            sec = "drop"
        flash, small = sec != "break", False
        for (s, e), first in zip(builds, a["flash"]):
            if s <= pos < e:
                sec, to, prog, flash = "build", e - pos, clamp((tension - 0.2) / 0.8, 0, 1), pos >= first
                if heavy(d + 1) < SMALL:  # it does build up, but not to anything big: swell along, promise nothing
                    to, flash, prog, small = None, False, prog * (0.3 + 0.6 * heavy(d + 1)), True
        run, good = 0.0, 0.5
        for (s, e), r, first, q in zip(builds, a["run"], a["flash"], self.good):
            if s <= pos < e:
                good = q
            if r <= pos < e:  # full at the moment the flashes start
                good, run = q, clamp((pos - r) / max(first - r, 0.1), 0.01, 1)
        lv, hit = a["level"], None
        q = bisect.bisect_right(self.boom_t, pos) - 1
        boom = (q, pos - self.boom_t[q], a["boom"][q][1]) if q >= 0 and pos - self.boom_t[q] < 2 else None
        k2 = bisect.bisect_right(self.hit_t, pos) - 1
        if k2 >= 0 and pos - self.hit_t[k2] < (self.hits[k2][2] or 0.8 * per) + 0.02:
            hit = (k2, pos - self.hit_t[k2], *self.hits[k2][1:])
        step = a["steps"][min(i, len(a["steps"]) - 1)] if a.get("steps") and sec == "build" and i >= 0 else 0
        held = None
        if run and any(q["d"] and pos < q["s"] < pos + 40 * per for q in self.teases):
            run = 0.0  # the run-up only starts where the climb starts
        for q in self.teases:
            # the same as for a real drop: nobody may see that it is not coming
            if q["s"] <= pos < q["top"]:
                x, good = (pos - q["s"]) / (q["top"] - q["s"]), q["good"]
                sec, to, flash, prog = "build", q["top"] - pos, pos >= q["first"], float(max(0.15 + 0.85 * x,
                        prog if sec == "build" else 0))
                run = clamp((pos - q["s"]) / max(q["first"] - q["s"], 0.1), 0.01, 1)
                tension = max(tension, 0.2 + 0.8 * x)
            elif q["top"] <= pos < q["end"]:
                left = q["d"] - pos if q["d"] else None
                if pos >= q["again"]:
                    sec, to, flash, run, prog = "build", left, True, 1.0, clamp(1 - left / (q["d"] - q["again"]),
                            0.3, 1)
                else:
                    sec, to, flash, run, prog, hit, boom = "build", left, False, 0.0, 0.0, None, None
                    held = (pos - q["top"]) * a["bpm"] / 60
                    tension = 0.3
        F = self.F
        if self.falls is None:
            self.falls = surge.course(F) if self.meta["source"] != "plan" else (np.zeros(0, int), [])
        parts, falls = self.falls
        past = bisect.bisect_right(falls, pos)
        if self.trip is None:  # the course of the whole song, on the bars the show counts
            num = np.asarray(getattr(self, "num", np.arange(len(b))))
            on1 = np.flatnonzero(num % 4 == 0)
            self.trip = journey.Journey(F, np.asarray(b, float)[on1], num[on1] // 4, a["drops"], builds, rest)
        if self.marks is None:
            self.marks = (marks.song(F, a, builds, self.hits, self.trip.parts, self.good, self.bare[0])
                    if self.meta["source"] != "plan" else [])
            self.mark_t = np.array([m.t for m in self.marks])
            self.own = marks.nature(self.marks, a["dur"])
        story = self.trip.at(pos, per)
        mark, due = marks.at(self.marks, self.mark_t, pos, per)
        drive = float(self.drive[min(max(int(pos * 10), 0), len(self.drive) - 1)])
        mid = float(self.mid[min(max(int(pos * 10), 0), len(self.mid) - 1)]) if len(self.mid) else 0.0
        # the run-up to the drop: the light grows, flashes only come in the build-up itself
        if run and sec != "build":
            sec, drive, flash, hit = "break", min(drive, 0.3), False, None
        elif sec == "break" and story.get("part") in ("drop", "groove"):
            # a short dip within a loud part: just carry on
            sec, drive, flash = "groove", max(drive, 0.6), True
        hi = F[int(np.clip(pos * features.FPS, 0, len(F) - 1)), 8] / a["hi"]
        pace = float(self.pace[min(max(int(pos * 10), 0), len(self.pace) - 1)])
        climb = next((clamp((pos - s) / (e - s), 0, 1) for s, e in self.climbs if s <= pos < e), 0.0)
        lift = float(self.lift[min(max(int(pos * 10), 0), len(self.lift) - 1)]) if len(self.lift) else 0.0
        force = float(self.force[min(max(int(pos * 10), 0), len(self.force) - 1)]) if len(self.force) else 0.0
        bloom = (float(self.bloom[min(max(int(pos * features.FPS), 0), len(self.bloom) - 1)]) if len(self.bloom)
                else 0.0)
        j = bisect.bisect_right(self.drum_t, pos) - 1
        drum = ((self.drum_t[j], pos - self.drum_t[j], self.drums[j][1]) if j >= 0 and pos - self.drum_t[j] < 1
                else None)
        wall = float(self.wall[min(max(int(pos * features.FPS), 0), len(self.wall) - 1)]) if len(self.wall) else 0.0
        kaal, gat = (float(q) for q in self.bare[:, min(max(int(pos * 10), 0), self.bare.shape[1] - 1)])
        note, tune = tones.at(self.notes, self.tune, pos)
        weight = heavy(d)
        return dict(mark=mark, due=due, weight=weight,
                course=int(parts[min(max(int(pos * 10), 0), len(parts) - 1)]) if len(parts) else None,
                fell=min(pos - falls[past - 1], surge.NEVER - 1) if past else surge.NEVER,
                falls=falls[past] - pos if past < len(falls) else None,
                step=step if held is None and sec == "build" else 0, note=note, tune=tune,
                wub=bounce.wub(F, int(pos * features.FPS)) if sec in ("drop", "groove") else 0.0,
                toll=float(self.toll[min(max(int(pos * 10), 0), len(self.toll) - 1)]),
                air=float(self.air[min(max(int(pos * 2), 0), len(self.air) - 1)]), bare=kaal, gap=gat, good=good,
                power=float(self.might[min(max(int(pos * 2), 0), len(self.might) - 1)]),
                lean=float(self.lean[min(max(int(pos * 2), 0), len(self.lean) - 1)]), held=held, wall=wall,
                bloom=bloom, drum=drum, mid=mid, lift=lift, force=force, zest=self.nature[0], busy=self.nature[1],
                vim=self.nature[2], climb=climb, club=self.club, drive=drive, section=sec, beat=beat,
                phase=clamp(ph, 0, 0.999), bpm=bpm,
                    level=lv[int(np.clip(pos * 10, 0, len(lv) - 1))] if lv else 0.5,
                    since_kick=pos - a["kicks"][k] if k >= 0 else 9.0, since_drop=since, to_drop=to, tension=tension,
                        **{"arc": float(np.interp(pos * 10, np.arange(len(arc)), arc)),
                        "song": self.meta["id"], **story},
                        dark=not small and any(s <= pos < e for s, e in stops),
                    progress=prog, run=run, flash=flash, pace=pace, hit=hit, boom=boom,
                        riff=float(self.riff[min(max(int(pos * 10), 0), len(self.riff) - 1)]),
                        high=clamp(hi, 0, 1), pattern=self.pattern,
                    change=structure.tonal_change(
                        F[max(0, int(pos * features.FPS) - 85):max(0, int(pos * features.FPS) + 10)]))

    def pattern(self, bar):
        """The real notes (kick, low, snare, hi-hat) of this bar, per 16th note."""
        b, F = self.a["beats"], self.F
        if self.top is None:
            self.top = np.percentile(np.asarray(F[::3, 5:9], np.float32), 97, axis=0) + 0.05
        out = np.zeros((16, 4))
        for q in range(16):
            i = bar * 4 + q // 4
            if 0 <= i < len(b) - 1:
                c = int(round((b[i] + (b[i + 1] - b[i]) * (q % 4) / 4) * features.FPS))
                if 1 <= c < len(F) - 3:
                    out[q] = np.asarray(F[c - 1:c + 3, 5:9], np.float32).max(0) / self.top
        if not out.any():
            raise IndexError("no notes in this bar")
        return np.minimum(out, 1.2)


def words(t, every=False):
    """Words of a title without additions like (Radio Edit), feat. or remaster. With every, brackets count too,
    because they often say who made the remix."""
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    if not every:
        t = re.sub(r"[(\[].*?[)\]]", " ", t)
    t = re.sub(r"\b(feat|ft|featuring|remaster(ed)?|radio|extended|original|edit|mix|version)\b.*", " ", t)
    return set(re.findall(r"[a-z0-9]+", t))


def belongs(e, name, dur):
    """Is this stored analysis really of the song with this title and length? When you skip quickly, title and id can
    get mixed up, and then the light would follow a completely different song."""
    a, b = words(e.meta["title"]), words(name)
    if e.meta["title"].strip().lower() == name.strip().lower() or a and a == b:
        return True
    # a title in another script has no words to compare: then the length decides
    return abs(e.a["dur"] - dur) < 3 and bool(a & b or not a or not b)


def wave(F, have=None, bins=360):
    """Waveform of the song itself: per piece [volume, bass, mid, high] from 0 to 100, or None if not heard yet."""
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
    """The server is stopping: the song simply stays in the queue."""


def same(F, own):
    """Is this the same recording? Compares 10 s pieces spread over the whole song, at (almost) the same spot."""
    n = 10 * features.FPS
    if min(len(F), len(own)) < 3 * n:
        return False
    at = np.linspace(0, len(F) - n, 14)[1:-1].astype(int)
    return bool(np.median([analysis.align(F[i:i + n], own, i - 200, i + 200)[1] for i in at]) > 0.5)


class Library:
    closed = False

    def close(self):
        self.closed = True
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)

    def __init__(self, folder, music=None):
        self.dir, self.music = folder, music
        os.makedirs(folder, exist_ok=True)
        self.items = {}
        self.busy = ""
        self.pool, self.hold, self.running, self.worked = None, threading.Lock(), 0, 0.0
        self.gen = 0
        for f in os.listdir(folder):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(folder, f), encoding="utf8") as fh:
                        m = json.load(fh)
                    if m.get("source") == "spotify" and m.get("heard") != HEARD:
                        continue  # learned when the PC program could still hear another program: learn again
                    if m.get("version") == VERSION:
                        m["analysis"] = memory.pack(m["analysis"])
                        self.items[m["id"]] = Entry(m, os.path.join(folder, f[:-5] + ".npy"))
                except (OSError, ValueError, KeyError) as e:
                    print("Skipped:", f, e)

    def _path(self, tid):
        return os.path.join(self.dir, hashlib.sha256(tid.encode()).hexdigest()[:24])

    def work(self, fn, *args):
        """Runs heavy calculations in a separate low-priority process."""
        if self.closed:
            raise Closed
        with self.hold:
            if self.pool is None:
                self.pool = ProcessPoolExecutor(1, multiprocessing.get_context("spawn"), lower_priority)
            job = self.pool.submit(fn, *args)
            self.running += 1
        try:
            return job.result()
        finally:
            with self.hold:
                self.running, self.worked = self.running - 1, time.monotonic()

    def tidy(self):
        """Every now and then: gives back the memory of songs that are over, and of the process that has nothing to
        do."""
        with self.hold:
            if self.pool and not self.running and time.monotonic() - self.worked > IDLE:
                self.pool.shutdown(wait=False)
                self.pool = None
        for e in list(self.items.values()):
            if e.drive is not None or e.wave is not None:
                e.forget()
        memory.trim()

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
        return self.show(Entry({**m, "analysis": memory.pack(a)}, p + ".npy"))

    def show(self, e):
        self.items = {**self.items, e.meta["id"]: e}  # new dict: safe towards other threads
        self.gen += 1
        return e

    def renew(self, e):
        """Recalculates a stored song with the current method. The features and all other data stay."""
        if e.meta.get("rev") == REV:
            return e
        a, seen = self.work(analyse_saved, e.path, e.meta.get("genre", ""))
        m = {**e.meta, "rev": REV, "analysis": a, "seen": seen}
        if e.meta["id"] not in self.items:  # removed in the meantime
            return e
        p = e.path[:-4]
        with open(p + ".tmp", "w", encoding="utf8") as f:
            json.dump(m, f)
        os.replace(p + ".tmp", p + ".json")
        return self.show(Entry({**m, "analysis": memory.pack(a)}, e.path))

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
        """Deletes all analyses of one kind: "bestand" (own music) or "spotify" (learned by listening)."""
        for tid in [k for k, e in self.items.items() if e.meta["source"] == source]:
            self.remove(tid)
        if source == "bestand":
            try:
                os.remove(os.path.join(self.dir, "overgeslagen2.txt"))
            except FileNotFoundError:
                pass

    def own(self, title, artist, dur):
        """Own file that belongs to this Spotify song: same title, artist and (almost) the same length."""
        t, a = words(title), words(artist)
        exact, best = words(title, True), None
        for e in self.items.values():
            d = abs(e.a["dur"] - dur)
            if e.meta["source"] != "bestand" or d > 2 or not t:
                continue
            w = words(e.meta["title"])
            name = os.path.splitext(e.meta["id"].split(":")[1].replace("\\", "/").split("/")[-1])[0]
            w2 = w | words(e.meta["artist"]) | words(name)
            # Spotify writes "Titel - X Remix", a file is often called "Titel (X Remix)"
            full = words(e.meta["title"], True)
            if (w == t or t <= w2 or t <= w2 | full | words(name, True)) and a & w2:
                # the same remix goes before another version with the same length
                r = (full != exact, d)
                if best is None or r < best[0]:
                    best = (r, e)
        return best and best[1]

    def alias(self, name, artist, dur, real=None):
        """Under which id was this Spotify song already learned? Windows does not know Spotify's id, so title, artist
        and length count too."""
        t, a = words(name), words(artist)
        known = self.items.get("spotify:" + real) if real else None
        exact = known and (words(known.meta["title"]) == t if t else known.meta["title"] == name)
        if exact:
            return real
        for k, e in self.items.items():
            if (e.meta["source"] == "spotify" and k.startswith("spotify:") and abs(e.a["dur"] - dur) < 2
                    and words(e.meta["title"]) == t and a & words(e.meta["artist"])):
                return k[8:]
        # an id of another song does not count
        return None if known and not belongs(known, name, dur) else real

    def listing(self):
        return [dict(id=k, title=e.meta["title"], artist=e.meta["artist"], source=e.meta["source"],
                genre=e.meta.get("genre", ""), bpm=round(tempo(e.a)),
                     dur=round(e.a["dur"]), drops=len(e.a["drops"]),
                         **{q: e.meta.get("seen", {}).get(q)
                         for q in ("level", "groove", "busy", "vim", "hard", "calm", "builds", "like")})
                for k, e in sorted(self.items.items(), key=lambda x: x[1].meta["title"].lower())]

    # --- own files -------------------------------------------------------
    def scan(self, settled=0):
        """Analyses new music files. Runs in its own thread. `settled`: only files that nobody has touched for this
        many seconds, so one that is still being copied has to wait."""
        if self.busy:
            return
        skipf = os.path.join(self.dir, "overgeslagen2.txt")
        try:
            old = [e for e in self.items.values() if e.meta.get("rev") != REV]
            old.sort(key=lambda e: e.meta["source"] != "spotify")  # what you played on Spotify first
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
            # do not analyse the same file again in a moved folder
            tail = lambda tid, name: (name, *tid.rsplit(":", 2)[1:])
            have = {tail(k, re.split(r"[\\/]", k.rsplit(":", 2)[0])[-1].removeprefix("file:"))
                    for k in [*self.items, *skip] if k.startswith("file:")}
            for root, _, files in os.walk(self.music):
                for f in files:
                    p = os.path.join(root, f)
                    if f.lower().endswith(EXT) and not f.startswith("._"):
                        st, rel = os.stat(p), os.path.relpath(p, self.music)
                        tid = f"file:{rel}:{st.st_size}:{int(st.st_mtime)}"
                        if settled and 0 <= time.time() - max(st.st_mtime, st.st_ctime) < settled:
                            continue
                        if tail(tid, f) not in have:
                            todo.append((genre_range(rel)[0] == 0, tid, p, rel))
            todo.sort()  # dance music first
            for i, (_, tid, p, rel) in enumerate(todo):
                self.busy = f"analysing {i + 1} of {len(todo)}"
                try:
                    r = self.work(analyse_file, p, rel)
                    if r:
                        self.add(tid, r[0], r[1], "bestand", r[2], r[3], seen=r[4], genre=r[5])
                        continue
                except (Exception, CancelledError) as e:
                    if self.closed:  # restart: skip nothing, continue later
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
    """A song that is not fully heard yet. If you rewind, you get the planned show right away for the part already
    heard."""

    def __init__(self, track, F, a, until):
        super().__init__(dict(id="heard:" + track["id"], title=track["name"], artist=track["artist"],
                source="gehoord", analysis=a, rev=REV),
                "")
        self._F, self.tid, self.until = np.asarray(F, np.float32), track["id"], until

    def keep(self, on):
        return self.ready() if on else self


class Learner:
    """Collects features of Spotify songs while they play.

    Pieces are merged: pausing, seeking or listening on later is no problem. When a song is later heard more
    completely, the analysis is made again."""

    def __init__(self):
        self.track = None
        self.rows = []
        self.offs = []
        self.skip = False
        self.parts = {}  # id -> (track, F, heard mask, coverage at the last analysis)

    def cover(self):
        """Part of the current song that has been heard (0..1). What was heard twice counts only once."""
        if not self.track:
            return 0.0
        n = max(int(self.track["dur"] * features.FPS), 1)
        p = self.parts.get(self.track["id"])
        have = p[2].copy() if p else np.zeros(n, bool)
        off = float(np.median(self.offs)) if self.offs else None
        for t0, rows in list(self.rows) if off is not None else []:
            i = int(round((t0 + off) * features.FPS))
            have[max(0, i):max(0, i + len(rows))] = True
        return float(have.mean())

    def cut(self):
        """Closes the current piece, e.g. when switching audio source."""
        done = self.commit()
        self.rows, self.offs, self.skip = [], [], False
        return done

    def jumped(self, now):
        """Someone seeked. What was heard around the jump belongs in another place: leave it out."""
        self.rows = [r for r in self.rows if r[0] < now - 2]
        self.skip = True

    def spotify(self, track, pos, now, known=None):
        """New measurement from Spotify. Returns (track, F) when enough has been heard for a (better) analysis."""
        done, off = None, pos - now
        if self.track and track and track["id"] == self.track["id"] and track.get("name") != self.track.get("name"):
            # same id with another title: what was heard may belong to another song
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
                done = self.commit()  # enough heard: learn right away, not only when the song is over
                self.rows = []
            if known is not None and track["id"] not in self.parts and len(known) == int(track["dur"] * features.FPS):
                F = np.array(known, np.float32)
                self.parts[track["id"]] = (track, F, have := F.any(1), float(have.mean()))
        return done

    def audio(self, t0, rows):
        if self.track and len(rows) and not self.skip:
            self.rows.append((t0, rows))

    def view(self):
        """(F, heard) of the current song so far, without changing anything."""
        if not self.track or not self.offs:
            return None
        n = int(self.track["dur"] * features.FPS)
        p = self.parts.get(self.track["id"])
        F, have = (p[1].copy(), p[2].copy()) if p else (np.zeros((n, features.NF), np.float32), np.zeros(n, bool))
        off = float(np.median(self.offs))
        for t0, rows in list(self.rows):
            i = int(round((t0 + off) * features.FPS))
            a, b = max(0, -i), min(len(rows), n - i)
            if b > a:
                F[i + a:i + b], have[i + a:i + b] = rows[a:b], True
        return F, have

    def ahead(self, pos):
        """(F, coverage, up to where) if the part after `pos` has been heard before. A gap of at most one second does
        not count."""
        v = self.view()
        if v is None or pos < 0:
            return None
        F, have = v
        i, n = int(pos * features.FPS), 0
        blok = (have[i:i + (len(have) - i) // features.FPS * features.FPS].reshape(-1, features.FPS).mean(
                1) if i < len(have)
                else np.zeros(0))
        while n < len(blok) and blok[n:n + 2].max() >= 0.5:
            n += 1
        return F, float(have.mean()), pos + n

    def commit(self):
        if not self.track or len(self.offs) < 3 or not self.rows:
            return None
        tid, n = self.track["id"], int(self.track["dur"] * features.FPS)
        if n < 30 * features.FPS or n > 1200 * features.FPS:
            return None
        _, F, have, last = (self.parts.pop(tid, None)
                or (0, np.zeros((n, features.NF), np.float32), np.zeros(n, bool), 0.0))
        off = float(np.median(self.offs))
        for t0, rows in self.rows:
            i = int(round((t0 + off) * features.FPS))
            a, b = max(0, -i), min(len(rows), n - i)
            if b > a:
                F[i + a:i + b], have[i + a:i + b] = rows[a:b], True
        cov = float(have.mean())
        ready = cov >= 0.9 and cov > last + 0.02 and np.percentile(F[:, 0], 60) > 1e-3
        self.parts[tid] = (self.track, F, have, cov if ready else last)
        while len(self.parts) > 8:
            self.parts.pop(next(iter(self.parts)))
        return (self.track, F.copy()) if ready else None
