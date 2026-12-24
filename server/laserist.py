"""The laserist: its own layer that decides when the lasers join in, how strongly, and with which figure. laser.py
draws what is chosen here.

At every block it listens to what will sound in the next four bars: a riff, a flowing melody, floating sounds, a drum
roll, a solid beat or a climb. From that follows how much the song asks for lasers:
- floaty parts get wide, thin and slow fans, soft behind the ordinary lamps: that is how an ambient moment should
  look;
- build-ups and breakdowns get lasers most easily, a groove only with a clear riff or another reason, and a drop only
  if the song really asks for it, and never in the first eight beats;
- the longer they have already been on, the more reason is needed. That way they stay special, and a song full of
  synths still gets more than a bare song;
- never non-stop: after a phrase in the groove they stay silent at least as long, and a long breakdown or build-up
  gets a pause every 64 beats;
- a section that comes back is treated like last time, but with a different figure."""
import math
import zlib

import numpy as np

from maths import clamp

# how well each figure fits what is sounding
FIGURES = {
    "wall": dict(riff=1.0, punch=0.35, lift=0.75), "scissor": dict(riff=0.6, punch=0.75, lift=0.2),
        "snake": dict(flow=1.0, lift=0.35),
    "chase": dict(roll=1.0, riff=0.35, lift=0.3), "blinds": dict(punch=0.9, roll=0.35),
        "breathe": dict(air=0.8, lift=0.7), "sky": dict(air=1.1, flow=0.2),
    "star": dict(punch=0.6, flow=0.45), "cross": dict(riff=0.8, flow=0.45),
        "cone": dict(air=0.45, punch=0.45, lift=0.45), "fingers": dict(roll=0.7, punch=0.5),
    "sweep": dict(flow=0.8, air=0.45), "liquid": dict(air=1.0, flow=0.3), "arc": dict(flow=0.8, air=0.6),
        "pendulum": dict(flow=0.9, riff=0.3, air=0.2),
    "tunnel": dict(air=0.6, lift=0.6), "gate": dict(lift=0.7, punch=0.5), "domino": dict(flow=0.7, riff=0.4),
        "stairs": dict(riff=0.6, lift=0.7, roll=0.2),
    "comb": dict(lift=0.9, air=0.3), "lattice": dict(punch=0.8, riff=0.5),
        "unfold": dict(flow=0.9, lift=0.4, air=0.3), "snap": dict(punch=1.0), "bounce": dict(roll=0.8, riff=0.8)}
FIT = {"build": ("wall", "scissor", "snake", "chase", "blinds", "breathe", "cone", "cross", "gate", "stairs", "comb",
        "lattice", "unfold", "tunnel", "pendulum"),
       "break": ("sky", "breathe", "cone", "snake", "sweep", "liquid", "arc", "pendulum", "tunnel", "unfold", "comb"),
       "groove": ("wall", "scissor", "snake", "chase", "blinds", "breathe", "star", "cross", "cone", "fingers",
           "sweep", "pendulum", "gate", "domino", "stairs", "unfold", "snap", "bounce"),
       "drop": ("wall", "scissor", "snake", "chase", "blinds", "star", "cross", "cone", "fingers", "lattice", "snap",
           "bounce")}
# for songs that do not go full out
SOFT = ("breathe", "sky", "snake", "liquid", "arc", "pendulum", "tunnel", "unfold")
CALM = ("sky", "liquid", "arc")  # for the calmest songs, in turns
SIZE = {"build": 8, "break": 32, "groove": 16, "drop": 8}  # beats per block
# each section first has this many beats for the ordinary lamps
WAIT = {"build": 0, "break": 4, "groove": 8, "drop": 8}
BASE = {"build": 0.62, "break": 0.58, "groove": 0.25, "drop": 0.08}
ENOUGH = 0.6
# they stay on at most this long (beats) without a pause, and this is how long the pause lasts
LONG, PAUSE = {"build": 56, "break": 32, "soft": 32}, {"build": 4, "break": 16, "soft": 16}


def seed(cue, n):
    """The same section of the same song always gets the same lasers; on each return they move up one place."""
    return zlib.crc32(f"{cue.song}|{cue.look if cue.look is not None else cue.section}|{cue.nth}|{n}".encode())


def ear(cue, bar, bars=4):
    """What sounds from this bar on, each 0..1: riff, flowing melody, floating, drum roll, solid beat and climb."""
    P = []
    for b in range(bar, bar + bars):
        try:
            P.append(np.nan_to_num(np.asarray(cue.pattern(b), float)) if cue.pattern else np.zeros((16, 4)))
        except (IndexError, ValueError):
            P.append(np.zeros((16, 4)))
    P = np.mean(P, 0)
    m, top = P[:, 2], max(float(P[:, 2].max()), 1e-3)
    hard = m > 0.6 * top  # the notes that stand out, and how clearly
    clear = (clamp((m[hard].mean() - (m[~hard].mean() if (~hard).any() else 0)) * 1.8, 0, 1) if top > 0.2
            else 0.0)
    off = sum(1 for i in np.flatnonzero(hard) if i % 4)  # off the beat: then it is a riff and not the snare
    punch = clamp(P[::4, 0].mean() * 1.2, 0, 1) * min(1.0, cue.drive * 1.2)
    dense = float(((P[:, 2] + P[:, 3]) / 2 > 0.4).mean())
    riff = max(clear * min(1.0, off / 4) * (0.6 if hard.sum() > 9 else 1.0), 0.8 * cue.riff)
    lift = max(cue.progress, 0.8 * cue.run, 0.6 * cue.tension)
    return dict(riff=float(riff), flow=float((1 - clear) * min(1.0, m.mean() * 1.6) * (1.15 - cue.busy)),
            air=float((1 - punch) * max(cue.bloom, 0.8 * cue.wall, 0.7 * cue.tension)),
                roll=clamp(dense * 1.3 - 0.35, 0, 1), punch=punch, lift=float(lift))


class Laserist:
    def __init__(self):
        self.reset(None)

    def reset(self, song):
        self.song = song
        self.block = None
        self.pick = None
        self.why = {}
        # beats with lasers, beats heard, and how "used up" they are
        self.x = None
        self.lit = 0.0
        self.heard = 0.0
        self.tired = 0.0
        # beats on or off in a row, and until which beat they stay silent for now
        self.on, self.off, self.rest = 0.0, 9.0, None
        # since which beat this figure has been on, its number, and how often each figure has appeared
        self.from_, self.nr, self.used = 0.0, 0, {}
        # the usual riff of this song, what each section got, and the last figures
        self.usual = None
        self.book = {}
        self.last = []
        self.here = {}

    def time(self, x, on):
        """Keeps track of how many lasers this song has already had."""
        d = x - self.x if self.x is not None else 0.0
        self.x = x
        if 0 < d < 4:
            self.heard += d
            self.lit += d * on
            self.off = 0.0 if on else self.off + d
            self.on = 0.0 if self.off >= 3 else self.on + d
            self.tired += ((1.0 if on else 0.0) - self.tired) * (1 - math.exp(-d / (64 if on else 48)))

    def want(self, cue, sec, m):
        """How much this part asks for lasers. From ENOUGH on they come."""
        # a riff that stands out counts more
        rare = m["riff"] + 0.5 * (m["riff"] - (self.usual if self.usual is not None else m["riff"]))
        ask = BASE[sec] + {"build": 0.35 * m["lift"] + 0.2 * max(m["riff"], m["roll"]),
                "break": 0.3 * m["air"] + 0.25 * m["lift"] + 0.15 * m["flow"],
                           "groove": 0.55 * rare + 0.2 * m["flow"] + 0.12 * m["roll"] + 0.15 * max(cue.lift, 0),
                               "drop": 0.6 * rare + 0.15 * m["punch"] + 0.1 * min(cue.nth, 2)}[sec]
        was = self.book.get((sec, cue.look)) if cue.look is not None else None
        share = self.lit / (self.heard + 96)
        return (ask + (0 if was is None else 0.08 if was else -0.08)
                - {"build": 0.2, "break": 0.2}.get(sec, 0.45) * self.tired
                - 1.2 * max(0.0, share - (0.42 if sec in ("groove", "drop") else 0.55)))

    def figure(self, cue, sec, m, n):
        """The figure that fits best, with some choice of its own per song, and not what was just there."""
        menu = [k for k in FIT[sec] if cue.heat > 0.7 or k in SOFT] or list(SOFT)
        def score(k):
            fit = sum(w * m[t] for t, w in FIGURES[k].items()) / sum(FIGURES[k].values()) ** 0.5
            if k == "sky" and sec == "break":
                # floating: the wide fans; if it is already climbing, the sheets that open up
                fit += 0.5 * m["air"] - 0.3 * m["lift"]
            # in a long part everything gets a turn
            return (fit + 0.22 * (zlib.crc32(f"{seed(cue, n)}{k}".encode()) % 1000) / 1000
                    - (0.6 if k in self.last[-1:] else 0.25 if k in self.last[-3:] else 0)
                    - 0.22 * self.here.get(k, 0) - 0.12 * min(self.used.get(k, 0), 4))
        return max(menu, key=score)

    def take(self, k, x, n):
        """This figure starts now, and stays at least one musical phrase of 16 beats."""
        self.here[k], self.used[k] = self.here.get(k, 0) + 1, self.used.get(k, 0) + 1
        self.last, self.from_, self.nr = (self.last + [k])[-4:], x, n
        return k

    def decide(self, cue, x, first):
        """(figure, brightness, lead over the lamps, number of the figure) for this moment, or None if the lasers are
        silent."""
        if cue.song != self.song or self.x is not None and not -8 < x - self.x < 8:
            self.reset(cue.song)
        out, soft = self._decide(cue, x, x - 4 * first), cue.heat < 0.5
        kind = "soft" if soft else self.block[0] if self.block else ""
        if (out is None or cue.to_drop is not None and cue.to_drop * cue.bpm < 60 * 20
                or cue.to_drop is None and cue.progress > 0.85 and cue.flash):
            self.rest = None  # the last part before the drop always carries on
        elif self.rest is None and kind in PAUSE and self.on >= LONG[kind] and x % 8 < 1:
            self.rest = x - x % 8 + PAUSE[kind]
        elif self.rest is not None and self.off > PAUSE[kind if kind in PAUSE else "break"] - 1.5 and x >= self.rest:
            self.rest = None
        if self.rest is not None and x < self.rest:
            out = None
        self.time(x, out is not None)
        return out

    def _decide(self, cue, x, at):
        # calm genres: only a sheet in the haze when the music really blossoms, and the lamps go their own way
        if cue.heat < 0.5:
            open_ = min(1.0, max(cue.bloom, (cue.force - 0.4) / 0.4))
            block = ("soft", int(at // 32))
            if (at >= 8 and block != self.block
                    and (self.pick or open_ > 0.35 or block[1] != (self.block or block)[1])):
                m = ear(cue, int(x // 4))
                need = (0.4 + 0.3 * max(open_, 0) + 0.2 * m["air"] + 0.15 * max(cue.lift, 0) - 0.6 * self.tired
                        - max(0.0, self.lit / (self.heard + 96) - 0.25))
                self.block, self.pick, self.why = block, self.take(min(CALM, key=lambda k: self.used.get(k, 0)), x,
                        block[1]) if need >= ENOUGH - 0.05 and open_ > 0.35 else None, dict(m,
                        need=need)
            return ((self.pick, 0.25 + 0.25 * max(open_, 0), 0.0, self.nr) if self.pick and self.block == block
                    else None)
        left = cue.to_drop * cue.bpm / 60 if cue.to_drop is not None else None
        if cue.dark or left is not None and left < 1:
            return None  # the breath before the drop: everything black
        sec = ("build" if cue.section == "build" or cue.run and cue.section != "drop"
                else "break" if cue.section == "break" or cue.section == "groove" and cue.drive < 0.35
                else cue.section)
        if sec not in SIZE:
            return None
        # a figure stays for a whole musical phrase, even if the beat drops out for a moment
        young = self.pick is not None and self.block[1] == cue.section and x - self.from_ < 15
        if young and sec != "build" != self.block[0]:
            sec = self.block[0]
        at = cue.since_drop * cue.bpm / 60 if sec == "drop" else at
        if at < WAIT[sec]:
            return None
        n = int(at // SIZE[sec])
        block = (sec, cue.section, n)
        if block != self.block:
            m = ear(cue, int(x // 4))
            same = self.block is not None and self.block[:2] == block[:2] and self.pick is not None
            if self.block is None or self.block[0] != sec:
                self.here = {}
            self.usual = m["riff"] if self.usual is None else self.usual + 0.15 * (m["riff"] - self.usual)
            going = same and (sec == "build" or young)  # a build-up is not broken off halfway
            need = self.want(cue, sec, m)
            on = going or need >= ENOUGH
            if sec == "groove" and self.on >= 7:
                on = False  # after a phrase with lasers first a phrase without
            kind = None
            if on:
                near = left is not None and left < 16.5 or cue.progress > 0.6
                if sec == "build" and cue.section != "build":
                    # the run-up: first the soft picture lingers, then the sheets open further and further
                    kind = (self.pick if self.pick in SOFT and (young or cue.run <= 0.4)
                            else "breathe" if cue.run > 0.4 else "sky")
                elif (sec == "build" and near and cue.flash and cue.heat > 0.7
                        and not (self.last[-1:] == ["wall"] and (left or 0) > 20)):
                    kind = "wall"  # the last part before the drop is for the LED wall
                else:
                    kind = self.pick if same and young else self.figure(cue, sec, m, n)
                if kind != self.pick or self.block[1] != cue.section:
                    self.take(kind, x, n)
            if cue.look is not None and sec != "build":
                self.book.setdefault((sec, cue.look), on)
            self.block, self.pick, self.why = block, kind, dict(m, need=need)
        if self.pick is None:
            return None
        q = max(cue.progress, 0.0)
        if sec == "build":
            if cue.section != "build":
                return self.pick, 0.35 + 0.5 * cue.run, 0.35 * cue.run, self.nr
            return ((self.pick, 0.7 + 0.3 * q, 0.45 + 0.25 * q, self.nr) if cue.flash
                    else (self.pick, 0.3 + 0.4 * q, 0.25, self.nr))
        if sec == "break":
            return self.pick, 0.35 + 0.35 * max(cue.tension, cue.bloom), 0.0, self.nr
        return self.pick, 0.9, 0.6 * min(1.0, cue.drive * 1.3), self.nr
