"""What the page shows next to the real lamps: the stage, the demo song and the four examples."""
import collections
import os

import numpy as np

import analysis
import features
from config import HERE
from library import Entry
from show import Show
from tuning import Cue, MODES


PARTS = {"break": 0, "build": 1, "groove": 2, "drop": 3, "stil": 4}


def scene(cue, picture="", extra=None):
    """What the stage on the page needs besides the lamps: which part, how far the build-up is, the place in the bar,
    how long ago the drop was, how wild the show may be, the tempo, whether it was a big drop, the picture that
    goes with the lyrics right now, and how loud it is now compared with the loud parts of the song (so the
    orchestra knows who joins in), and what the other lamps on the stage do (fixtures.py)."""
    return [PARTS.get(cue.section, 2), round(100 * min(1.0, max(cue.progress, cue.run))),
            round(cue.beat + cue.phase, 2), round(min(cue.since_drop, 99.0), 2),
            round(100 * cue.heat), round(cue.bpm), int(cue.big), picture,
                round(100 * min(1.0, max(0.0, float(cue.level)))), extra]


class Demo:
    """Plays a home-made one-minute song on six imaginary lamps, with the current show and settings."""

    song = None

    @classmethod
    def load(cls):
        """Calculates the demo song once. That takes a while, so not in the lamp loop."""
        F = np.load(os.path.join(HERE, "demo.npz"))["F"].astype(np.float32)
        e = Entry(dict(id="demo", title="Demo", artist="", source="bestand", genre="techno",
                analysis=analysis.analyse_track(F)),
                None)
        e._F = F
        cls.song, cls.dur = e.ready(), len(F) / features.FPS

    def __init__(self):
        if self.song is None:
            self.load()
        self.show, self.t = Show(5), 0.0

    def frames(self, s):
        """The next two frames, and what the show does there."""
        out, lasers = [], []
        for _ in range(2):
            self.t += 1 / features.FPS
            cue = Cue(t=self.t, **self.song.cue(self.t % self.dur))
            cue.heat = 0.95
            out.append(
                    (np.clip(self.show.render(cue, 6, dict(s, panic=False), None), 0, 1) * 255).astype(int).tolist())
            lasers.append(self.show.beam)
        self.aim = self.show.motion.aim
        return out, self.show.doing(cue), scene(cue, extra=self.show.extra.now), lasers if any(lasers) else None


class Examples:
    """The same music at the same moment, in each of the four modes: the real algorithm, so you see on the buttons
    what the difference is. If nothing is playing, they use the demo song."""

    def __init__(self):
        self.shows, self.t, self.out = [Show(7, rig=False) for _ in MODES], 0.0, collections.deque(maxlen=60)

    def step(self, cue, n, s, art, now, like):
        self.t += 0.04
        if cue.section == "stil":
            if Demo.song is None:
                return
            cue, art = Cue(t=self.t, **Demo.song.cue(self.t % Demo.dur)), None
            cue.heat = 0.95
        elif s["running"]:
            # same colours as the real lamps, so you only see the difference in intensity
            for w in self.shows:
                w.song, w.pals, w.pal0, w.pal_step, w.pal_key = like.song, dict(
                        like.pals), like.pal0, like.pal_step, like.pal_key
        s = dict(s, panic=False)
        self.out.append((now,
                [(np.clip(w.render(cue, n, dict(s, intensity=v), art), 0, 1) * 255).astype(int).tolist()
                for w, v in zip(self.shows, MODES.values())]))

    def at(self, late):
        return next((q for t, q in reversed(self.out) if t <= late), None)
