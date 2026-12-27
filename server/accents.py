"""What only this song does, made visible: a hole in the bass, a rare drum fill, the beat that falls back to half speed.
Part of Show (see show.py); which moments those are and how special each one is, is decided in marks.py.

The more special the moment, the bigger the gesture. What a song does all the time gets nothing extra: then the ordinary
show already follows it. And right before something special the room holds back a little, so that it stands out."""
import numpy as np

from lamps import brightest
from maths import clamp

# from this chance on a moment gets its own gesture, per kind
FROM = dict(entry=0.5, gap=0.55, switch=0.6, solo=0.6, fill=0.6, riser=2.0, twist=0.5)


class Accents:
    """The moments that make this song special."""

    def accents_reset(self, n):
        self.accent_id = None
        self.burst = None  # (kind, when, how big 0..1, light per lamp, how late each lamp is)
        self.others = self.shown = np.zeros((0, 3))  # the light of the other lamps, and of the previous picture
        self.held_back = 0.0  # how far the room is holding back for what comes
        self.lone_lamp = 0

    def rare(self, cue, kind):
        """How special the moment of this kind is that is going on now, 0..1; 0 if there is none."""
        m = cue.mark
        if m is None or m[1] != kind or m[4] < FROM[kind] or m[2] > m[5] + 0.3:
            return 0.0
        return m[4]

    def special(self, cue, n, pal, out, gentle, dt):
        """Adds the gesture of a special moment to the light of this moment."""
        self.shown = self.add_special(cue, n, pal, out, gentle, dt)
        return self.shown

    def add_special(self, cue, n, pal, out, gentle, dt):
        m, beat = cue.mark, 60 / cue.bpm
        if m is not None:
            when, kind, age, size, odds, dur = m
            # a hole counts at its end: when everything comes back
            start = age - dur if kind == "gap" else age
            key = (cue.song, kind, round(when, 1))
            if key != self.accent_id and 0 <= start < 0.35 and odds >= FROM[kind] and cue.section != "build":
                self.accent_id = key
                self.gesture(cue, n, pal, kind, odds, gentle, out)
        # something special is coming: hold back, but only where the light would otherwise go full out
        want = cue.due * (cue.due > 0.6) * (cue.section in ("groove", "drop")) * (not gentle)
        self.held_back += (want - self.held_back) * min(1.0, dt / (0.25 if want > self.held_back else 0.05))
        if self.held_back > 0.02:
            out = out * (1 - 0.3 * self.held_back)
        alone = self.rare(cue, "solo") * (cue.section in ("groove", "break")) * (cue.drive < 0.5) * (not gentle)
        if alone and n > 2:  # one lamp carries the voice, the others step back; every two bars another one
            i = (cue.beat // 8 * 5 + self.lone_lamp) % n
            back = np.full(n, 1 - 0.5 * alone)
            back[i] = 1.0
            out = out * back[:, None]
            out[i] = np.maximum(out[i], pal[0] * (0.45 + 0.35 * alone) * (0.8 + 0.2 * cue.level))
        if not self.burst:
            return out
        if not gentle and cue.t - self.burst[1] < 0.12 and len(self.others) == n:
            out = np.minimum(out, self.others)  # the flashes of the beat itself do not come on top at that instant
        return brightest(out, self.bloom_open(cue, n, beat))

    def gesture(self, cue, n, pal, kind, odds, gentle, out):
        big = clamp((odds - 0.45) / 0.5, 0.15, 1)
        if kind in ("switch", "twist"):  # the music becomes another one: new picture, new movement
            self.scene, self.motion.renew = None, True
        if kind in ("fill", "solo", "riser"):  # the hits themselves are followed one by one, see strike()
            self.lone_lamp = self.rng.randrange(n)
            return
        if kind in ("switch", "twist") and gentle:
            return
        # how many lamps join: never the whole room at once, that belongs to the drop, and a flash takes at most half
        k = min(max(1, round(n * (0.35 + 0.35 * big))), max(1, n - 1 if gentle else n // 2))
        # the lamps that are lit already go first: then the others can stay as they are
        lamps = sorted(range(n), key=lambda i: (-round(float(out[i].max()), 1), self.rng.random()))[:k]
        light = np.zeros((n, 3))
        for q, i in enumerate(lamps):
            light[i] = pal[q % len(pal)] * (0.55 + 0.45 * big)
        late = np.zeros(n)
        late[lamps] = np.arange(len(lamps)) * (0.25 if gentle else 0.03)
        self.burst = kind, cue.t, big, light, late
        rest = [i for i in range(n) if i not in lamps]
        self.others = np.ones((n, 3))
        self.others[rest] = self.shown[rest] if len(self.shown) == n else 0.0

    def bloom_open(self, cue, n, beat):
        kind, t0, big, light, late = self.burst
        gentle, x = cue.heat < 0.5, cue.t - t0
        long = (6 if kind == "entry" else 3) * beat * (0.6 + 0.6 * big)
        if len(light) != n or not 0 <= x < long + 2:
            self.burst = None
            return np.zeros((n, 3))
        a = x - late
        rise, hold = (0.7, 0.6) if gentle else (0.03, 0.12)
        env = np.where(a < rise, np.clip(a / rise, 0, 1), np.clip(1 - (a - rise - hold) / long, 0, 1) ** 2)
        return light * env[:, None]
