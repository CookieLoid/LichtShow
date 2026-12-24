"""Festival: a different way of lighting, copied from a large open-air stage at night. The algorithm stays the same:
it hears what is coming and how hard it may go. This layer only decides how that looks.

What stands out there, measured on a one-hour night set:
- a song is a colour world. Three quarters to almost all of the coloured light is family of one colour, often for
  five, six minutes; next to it is a neighbour colour and, only at high points, some white or a counter colour. Only
  with a new song does everything change, and then group by group;
- the whole installation is one picture. Lamps belong to groups: left and right, alternating, the middle and the
  outside. One group does something together, the other holds the picture. That way it looks big without everything
  blinking at once;
- a look stays for minutes or at least for many bars and changes at the start of a phrase of 8 bars, not somewhere in
  between;
- in a calm part it is almost dark: one or two points of light, and a slow wave;
- everything is saved for the drop. There the counter colour stays soft on the outside, every two beats almost white
  light bursts from the middle, sinking away again through the main colour, and at the end of a phrase the whole stage
  opens for one beat and then is suddenly dark."""
import colorsys
import math
import random

import numpy as np

from maths import clamp

# a colour world stays at least this long (s) if by ear nothing else points to a new song
HOLD = 180.0
FIGURES = {"calm": ("tide", "lone", "breath"), "groove": ("pairs", "halves", "wave", "heart", "wash"),
        "drop": ("burst", "halves", "pairs", "chase", "heart")}
BARS = {"calm": 8, "groove": 8, "drop": 4}


def shade(c, turn, light=0.0):
    """The same colour, shifted by `turn` (parts of the colour wheel) and `light` towards white."""
    h, s, v = colorsys.rgb_to_hsv(*[float(x) for x in c])
    return np.array(colorsys.hsv_to_rgb((h + turn) % 1, s * (1 - light), v))


def beside(c):
    """The neighbour colour: a small step further on the colour wheel, always away from green. Otherwise yellow would
    become bright lime green, a colour that does not belong to the song."""
    h = colorsys.rgb_to_hsv(*[float(x) for x in c])[0]
    return shade(c, -0.07 if h < 1 / 3 else 0.07)


def world(pal, step):
    """A colour world from the colours of the song: main colour, neighbour colour, and an accent for the high points.
    """
    pal = [np.asarray(c, float) for c in pal]
    main = pal[step % len(pal)]
    main = main / max(float(main.max()), 1e-6)
    hue = lambda c: colorsys.rgb_to_hsv(*[float(x) for x in c])[0]
    away = lambda c: abs((hue(c) - hue(main) + 0.5) % 1 - 0.5)
    near = [c for c in pal if 0.03 < away(c) <= 0.14]
    next_ = near[0] / max(float(near[0].max()), 1e-6) if near else beside(main)
    far = max(pal, key=away)
    accent = far / max(float(far.max()), 1e-6) if away(far) > 0.14 else shade(main, 0.0, 0.75)
    return np.array([main, next_, accent])


class Festival:
    def __init__(self, seed=0):
        self.rng, self.n = random.Random(seed), 0

    def reset(self, n):
        self.n = n
        # from left (-1) to right (1)
        self.u = (np.arange(n) + 0.5) / n * 2 - 1 if n > 1 else np.zeros(1)
        # 0 in the middle, 1 on the outside
        self.mid = np.abs(self.u) / max(float(np.abs(self.u).max()), 1e-6)
        self.mid = (self.mid - self.mid.min()) / max(float(np.ptp(self.mid)), 1e-6)
        self.odd = np.arange(n) % 2
        # which world, since when, and how many drops it has had
        self.song = None
        self.step = 0
        self.since = None
        self.had = 0
        self.old = self.new = None  # from which colours to which
        self.turn_t = -99.0
        self.part = None
        self.block = None
        self.name = None
        self.last = []
        self.v = np.zeros(n)
        self.near = np.zeros(n)
        self.was = None
        self.t = None
        self.lev, self.pow = 0.4, 0.6

    # --- colour -------------------------------------------------------------
    def colours(self, cue, pal, kind):
        """The three colours of each lamp, (n, 3, 3). A new world comes in lamp by lamp, from the middle."""
        fresh = cue.song != self.song
        late = self.since is not None and cue.t - self.since > HOLD and self.had >= 2
        # by ear: after two drops a new calm part is usually a new song
        if self.new is None or fresh or late and kind == "calm" and self.kind != "calm":
            self.step = 0 if fresh or self.new is None else self.step + 1
            self.song, self.since, self.had = cue.song, cue.t, 0
            goal = world(pal, self.step)
            self.old, self.new, self.turn_t = goal if self.new is None else self.new, goal, cue.t
        elif self.step == 0 or cue.t - self.turn_t > 12:
            # the cover art sometimes arrives later, or someone picks other colours
            goal = world(pal, self.step)
            if np.abs(goal - self.new).max() > 0.08:
                self.old, self.new, self.turn_t = self.new, goal, cue.t
        x = (cue.t - self.turn_t) / 6.0
        k = np.clip(x * 2 - self.mid, 0, 1)[:, None, None]
        if x >= 1.5 or np.array_equal(self.old, self.new):
            return np.repeat(self.new[None], self.n, 0), np.ones(self.n)
        # halfway a lamp dims briefly: then nothing mixes into muddy light
        return np.where(k < 0.5, self.old[None], self.new[None]), 1 - 0.75 * (1 - np.abs(2 * k[:, 0, 0] - 1))

    # --- looks: 0..1 per lamp, and which colour: 0 main colour, 1 neighbour colour, 2 accent. self.pale: how far a
    # lamp
    # goes towards white ---------
    def figure(self, name, x, deep):
        """x: beats since the start of the phrase. deep: how far the light dips on the beat."""
        n, u, mid, odd = self.n, self.u, self.mid, self.odd
        soft = lambda p: 0.5 + 0.5 * np.cos(2 * math.pi * p)  # a calm wave, 1 at p = 0
        hit = lambda p, d=1.0: (1 - p % 1) ** (1.6 / d)  # full on the beat, then sinking away
        if name == "tide":  # a wave that runs from one side to the other in 16 beats
            return 0.12 + 0.88 * soft(x / 16 - (u + 1) / 2) ** 2, soft(x / 32 - (u + 1) / 2)
        if name == "lone":  # a point of light that moves to another lamp every 8 beats
            a = x / 8
            i = lambda k: (int(k) * 3 + int(k) // max(n, 1)) % n if n > 3 else int(k) % n
            s = np.clip((a % 1 - 0.6) / 0.4, 0, 1)
            s = s * s * (3 - 2 * s)
            # the others breathe softly underneath, so no lamp ever stands still
            v = 0.06 + 0.2 * soft(x / 16 - (u + 1) / 2)
            v[i(a)] += 0.9 * (1 - s)
            v[i(a + 1)] += 0.9 * s
            return np.minimum(v, 1), np.full(n, 0.3)
        if name == "breath":  # the middle breathes, the outside follows half a wave later
            return 0.15 + 0.85 * soft(x / 16 - 0.5 * mid) ** 1.5, mid
        if name == "wash":  # the look holds, with a light push every beat and a slow wave
            return 0.55 + 0.3 * soft(x / 16 - u / 2) + 0.15 * hit(x), 0.5 + 0.5 * np.sin(2 * math.pi
                    * (x / 32 + u / 4))
        if name == "pairs":  # alternating: one half of the lamps hits, the other holds
            mine = (int(x) + odd) % 2 == 0
            return np.where(mine, 1 - deep * (1 - hit(x)), (1 - deep) * 0.75), odd.astype(float)
        if name == "halves":  # left and right, two beats each
            mine = (u < 0) == (int(x / 2) % 2 == 0) if n > 1 else np.array([True])
            return np.where(mine, 1 - 0.8 * deep * (1 - hit(x)), (1 - deep) * 0.7), (u >= 0).astype(float)
        if name == "wave":  # a wave from the middle, every two beats
            return (1 - deep) * 0.6 + (0.4 + 0.6 * deep) * soft(np.clip((x / 2 - 0.55 * mid) % 1, 0, 1)) ** 1.5, mid
        # the middle hits, the outside stays still in the neighbour colour; every fourth beat the other way round
        if name == "heart":
            core = mid < 0.5 if n > 2 else odd == 0
            mine = core if int(x) % 4 < 3 else ~core
            return np.where(mine, 1 - deep * (1 - hit(x)), 0.45 * (1 - 0.4 * deep)), np.where(core, 0.0, 1.0)
        if name == "burst":  # drop: every beat the light bursts open from the middle
            p = (x / 2 - 0.12 * mid) % 1
            core = mid < 0.75 if n > 2 else odd == int(x / 2) % 2
            on = np.where(core, (1 - p) ** 2.4, 0.0)
            # the outside gives the beat in between
            hold = np.where(core, 0.16, (0.34 + 0.4 * hit(x) * (int(x) % 2) * deep) * min(1.0, x % 16))
            self.pale = np.clip(1.6 * on - 0.6, 0, 1)
            return np.maximum(on, hold), np.where(on > 0.3, 0.0, 2.0)
        # a point of light with a tail chases over in two beats, and back in two
        if name == "chase":
            p = x / 2 % 2
            at = 2 * (p if p < 1 else 2 - p) - 1
            return 0.15 + 0.85 * np.exp(-((u - at) / max(0.42, 1.2 / n)) ** 2), (np.arange(n) % 3 == 0).astype(float)
        raise KeyError(name)

    def choose(self, cue, kind):
        opts = [f for f in FIGURES[kind] if f not in self.last[-2:]]
        # a warm groove usually just holds the look; in hard music the groups hit on the beat
        if kind == "groove":
            hard = cue.heat * cue.drive
            opts = [f for f in opts if f != "wash"] if hard > 0.65 else ["wash", "wave"] if hard < 0.4 else opts
            opts = [f for f in opts if [f] != self.last[-1:]] or opts
        if kind == "drop" and self.part != "drop":  # every drop starts with a hit from the middle
            opts = ["burst"]
        name = self.rng.choice(opts or list(FIGURES[kind]))
        self.last = (self.last + [name])[-3:]
        return name

    kind = None

    def light(self, cue, pal, s, first=0):
        """The light of this moment, (n, 3) in 0..1. The show does the build-up itself and the strobes of the drop;
        here is what goes under and around it."""
        dt = 0.02 if self.t is None else clamp(cue.t - self.t, 0, 0.1)
        self.t = cue.t
        gentle = cue.heat < 0.5
        kind = ("drop" if cue.section == "drop" and not gentle
                else "calm" if cue.section in ("break", "stil") or gentle or cue.drive < 0.3 or not cue.pulse
                else "groove")
        cols, turn = self.colours(cue, pal, kind)
        block = (kind, (cue.beat // 4 - first) // BARS[kind])
        block_new = block != self.block
        if block_new:
            if kind == "drop" and self.part != "drop":
                self.had += 1
            self.name = self.choose(cue, kind)
            self.block, self.part, self.start = block, kind, 4 * (first + block[1] * BARS[kind])
        self.kind = kind
        self.lev += min(1.0, dt / 0.8) * (clamp(cue.level, 0, 1) - self.lev)
        self.pow += min(1.0, dt / 1.2) * (cue.power - self.pow)
        x = max(0.0, cue.beat - self.start + cue.phase)
        fast = s["flow"] if kind == "calm" else 1.0
        # in calm music time, not tempo, decides how fast the wave runs
        if kind == "calm" and gentle:
            fast *= clamp(90 / max(cue.bpm, 40), 0.5, 1.2) * (1 + 0.8 * cue.heat)
        deep = (0.0 if kind == "calm"
                else clamp((0.25 + 0.65 * cue.drive * cue.heat) * (0.4 + 0.6 * s["beat"]), 0, 0.92))
        self.pale = np.zeros(self.n)
        v, near = self.figure(self.name, x * fast, deep)
        size = {"calm": 0.3 + 0.3 * self.pow
                + (0.3 * cue.force + 0.25 * cue.bloom * s["voice"] + 0.15 * cue.lift if gentle else 0.12 * cue.bloom),
                "groove": 0.5 + 0.25 * self.pow + 0.15 * cue.drive, "drop": 0.85 + 0.15 * self.pow}[kind]
        v = np.clip(v, 0, 1) * clamp(size, 0, 1) * turn
        if block_new:
            self.was = (self.v, self.near, cue.t) if kind != "drop" and len(self.v) == self.n else None
        # a new look slides over the previous one; only a drop slams in
        if self.was is not None:
            k = min(1.0, (cue.t - self.was[2]) * cue.bpm / 60 / (6 if kind == "calm" else 2))
            k = k * k * (3 - 2 * k)
            v, near = self.was[0] * (1 - k) + v * k, self.was[1] * (1 - k) + near * k if kind == "calm" else near
            self.was = self.was if k < 1 else None
        self.v, self.near = v, near
        # only in calm light do neighbour colours flow into each other; otherwise a lamp is one colour or the other
        if kind == "calm":
            near = 0.55 * np.clip(near, 0, 1)[:, None]
            c = cols[:, 0] * (1 - near) + cols[:, 1] * near
        else:
            c = cols[np.arange(self.n), np.clip(np.round(near), 0, 2).astype(int)]
        # the end of the phrase: from the middle everything opens for one beat, and then it is briefly dark
        if kind == "drop" and self.n > 1 and x % 16 >= 14:
            y = x % 16 - 14 - 0.5 * self.mid
            v = np.where(y < 0, 0.5 * v, np.clip(1 - y, 0, 1) ** 0.6 * size)
            c, self.pale = np.where((y >= 0)[:, None], cols[:, 0], c), np.where(y >= 0, np.clip(1 - y, 0, 1), 0.0)
        elif kind == "drop" and self.n > 1 and block[1] > 0 and x < 1:
            # and after that dark the light comes up again from the inside out
            v = v * np.clip(x / 0.2 - 2.5 * self.mid, 0, 1)
        w = (self.pale * 0.75 * s["white"] * (cue.heat >= 0.7))[:, None]  # white only belongs to dance music
        return np.clip((c * (1 - w) + w) * v[:, None], 0, 1)
