"""The movement: where each spot points. The page draws this, and in High mode the real lamps pulse along with it
(see Show.moved).

Copied from festivals: a moving spot has two motors, pan and tilt, that get going slowly, have a top speed and brake
before they arrive. A designer rarely lets them just swing around. He picks a pose or a figure per musical phrase,
lets one spot leave just after the other, lets every move arrive on beat one, and also regularly just holds everything
still:
- calm part: a slow wave, and in silent music they hang parked;
- groove: something else every 16 beats, alternated with a fixed fan;
- the more energetic the music, the more each spot goes its own way; the floatier, the more they move together as a
  whole (see apart and own);
- every figure has its own character: swaying, turning, snapping and holding, sweeping, lifting, pointing. Two of the
  same kind never follow each other (see KIND);
- almost every figure uses both motors: only up and down soon looks dull. They seek each other out, cross, part again
  or draw a figure eight;
- build-up: everything slides towards the dj, the beams get narrower, and the last beats it stands still. In the dark
  just before the drop the spots already turn unseen to their starting point;
- drop: they snap open from the middle over the audience and stay there; after that come the bigger figures.

pan 0 = straight at the audience, 90 = to the right; tilt 0 = straight down, 90 = towards the horizon. The figures
stay away from straight down: there a small movement of the beam would need half a turn of the yoke."""
import math
import random

import numpy as np

from laserist import seed
from maths import clamp

# the app drives this many spots; a stage with more or fewer divides them, like the lamps
HEADS = 8
TOP = np.array([[180.0], [150.0]])  # top speed of pan and tilt (degrees/s), as with real spots
PUSH = 500.0  # top acceleration (degrees/s2)
# on an ordinary stage the outermost spot hangs this far to the side, in multiples of its height; the page calculates
# with the real position
WIDE = 1.1
FIT = {"park": ("park",),
       "calm": ("tide", "mirror", "fan", "drift", "lean", "weave", "search", "breathe", "seek", "rest"),
       "warm": ("mirror", "drift", "wave", "lean", "weave", "eight", "roam", "search", "breathe", "seek",
           "step", "duel", "point", "lift", "run", "rest"),
       "groove": ("rest", "wave", "mirror", "cancan", "circle", "cross", "bump", "peel", "scissor", "eight", "weave",
           "roam", "free", "sweep", "step", "point", "duel", "cone", "lift", "run"),
       "build": ("gather",), "rise": ("bloom",),
       "drop": ("split", "cancan", "whip", "peel", "rest", "cross", "scissor", "eight", "free", "roam", "bally",
           "sweep", "step", "point", "duel", "cone", "lift", "run")}
# what a figure looks like from the hall. Two in a row are never of the same kind, or it all seems one movement
KIND = {f: k for k, names in dict(
        wave="tide wave roam", together="drift cone sweep whip step", braid="weave lean scissor circle",
        wings="mirror fan breathe eight bally lift cross search", turns="peel run cancan duel split bump",
        own="free", aim="point seek", rest="rest").items() for f in names.split()}
# How wide the beam is, chosen with the figure
LENS = {"narrow": 0.7, "beam": 1.0, "wide": 1.3}
# beats per figure
PHRASE = {"park": 32, "calm": 32, "warm": 16, "groove": 16, "drop": 16, "build": 4096, "rise": 4096}
# they leave this many beats before the new phrase, so they arrive on beat one
LEAD = {"calm": 6, "warm": 4, "groove": 2, "drop": 2}
TAU = 2 * math.pi
STILL = ("park", "gather", "ready", "open", "bloom")  # here all spots belong together, whatever is playing


def ease(u):
    """0..1: a soft start and a soft arrival."""
    return 0.5 - 0.5 * np.cos(math.pi * np.clip(u, 0, 1))


def beats_for(a, beats, bpm):
    """The shortest round (beats) in which a spot can swing `a` degrees back and forth, at least `beats`: if it does
    not fit, it takes twice as long."""
    while True:
        w = TAU / (beats * 60 / bpm)
        if a * w <= 0.75 * TOP[1, 0] and a * w * w <= 0.75 * PUSH:
            return beats
        beats *= 2


def of(n, heads=HEADS):
    """Which spot does each lamp belong to? The same division as on the stage; if more spots hang on one lamp, the
    middle one counts."""
    if n == 1:
        return np.array([(heads - 1) // 2])
    lamp = np.floor(np.arange(heads) * (n - 1) / max(heads - 1, 1) + 0.5).astype(int)
    out = np.floor(np.arange(n) * (heads - 1) / (n - 1) + 0.5).astype(int)
    for i in range(min(n, heads)):
        k = np.flatnonzero(lamp == i)
        if len(k):
            out[i] = k[len(k) // 2] if i < n / 2 else k[(len(k) - 1) // 2]
    return out


class Motion:
    def __init__(self, n=HEADS, seed=0):
        self.n, self.seed, self.name, i = n, seed, "park", np.arange(n)
        self.i, self.u = i, (i + 0.5) / n * 2 - 1  # position from left (-1) to right (1)
        self.mid, self.odd = np.abs(self.u), 1 - 2 * (i % 2)
        self.pair = np.floor(np.abs(i - (n - 1) / 2)).astype(int)  # which pair number counting from the middle
        self.far = np.maximum(self.pair.max(), 1)
        self.p = self.pose(0.0)  # where they point now
        # how fast they turn, and where they should be now
        self.v, self.r = np.zeros((2, n)), self.p.copy()
        self.lap, self.big = 32, 12.0  # beats per wave and how wide it is, see pace
        # width of the beam, how much everything aims at the dj, how far the build-up is
        self.zoom, self.meet, self.near = 1.0, 0.0, 0.0
        self.lens = "beam"
        self.t = None
        self.x = 0.0
        self.key = None
        self.song = None
        self.sec = None
        self.start, self.from_, self.dur, self.wait = self.p.copy(), 0.0, 1.0, np.zeros(n)
        self.last = []
        self.renew = False  # the music changed: a new figure, also in the middle of a phrase
        self.used = {}
        self.loud = 0.5
        self.level = 0.5
        self.hard = 0.5
        self.quiet = False
        self.still = False
        self.k = 1.0
        self.dir = 1
        self.size = 1.0
        self.base = 0.0
        self.alt = 0.5
        # how much each spot goes its own way, and what each spot drew for that
        self.alone, self.lots = 0.0, np.random.default_rng(seed).random((6, n))
        self.top = np.zeros(n)
        self.ran = np.zeros(n)
        self.hits = np.zeros(n)
        self.speed = np.zeros(n)

    # --- what belongs to this moment -------------------------------------------
    def part(self, cue):
        # only when it is really silent: an ordinary break keeps swinging slowly
        if (cue.section == "stil"
                or self.quiet and self.level < (0.15 if cue.heat >= 0.5 else 0.22)
                and cue.section not in ("build", "drop") and not cue.run):
            return "park"
        if cue.heat < 0.5:  # no dance music: everything stays slow, and a chorus may be a bit wider
            return ("rise" if cue.section == "build"
                    else "warm" if cue.power > 0.55 and self.hard > 0.4 or self.name_of("warm") and cue.power > 0.4
                    else "calm")
        if (cue.section == "drop"
                or cue.section == "groove" and cue.since_drop * cue.bpm < 60 * 47 and self.name_of("drop")
                and self.hard > 0.5):
            return "drop"  # the part after the hit still belongs to the drop
        if cue.section == "build" or cue.run > 0.05:
            return "build"
        return "calm" if cue.section == "break" or self.hard < (0.3 if self.name_of("groove") else 0.42) else "groove"

    def pace(self, cue, part):
        """How many beats a slow wave takes, and how wide it is. Outside dance music the clock counts, not the beat:
        then the spots swing back and forth in four to seven seconds, as briskly as the lamps swell. In a
        breakdown and in silent music it stays slow."""
        self.lap, self.big = {"calm": 32, "warm": 16}.get(part, 8), 12.0
        if cue.heat < 0.5 and part in ("calm", "warm"):
            soft = self.loud < 0.35
            want = (6.5 - 2.5 * min(1.0, cue.power)) * (1.8 if soft or part == "calm" else 1.2) * cue.bpm / 60
            self.lap, self.big = min((4, 8, 16, 32, 64),
                    key=lambda b: abs(math.log(b / want))), 12.0 if soft else 18.0

    def name_of(self, part):
        return self.key is not None and self.key[0] == part

    def pick(self, cue, part, nr):
        """The figure for this phrase: fixed per song, but different on each return, and never what was just there."""
        r = random.Random(seed(cue, 100 * nr + self.seed) ^ 0x5F3759DF)
        self.dir, self.size, self.base, self.alt = r.choice((-1, 1)), r.uniform(0.8, 1.15), r.uniform(-4,
                5), r.random()
        self.lots = np.random.default_rng(r.getrandbits(32)).random((6, self.n))
        want = self.apart(cue)
        menu = [f for f in FIT[part] if f not in self.last[-2:]] or list(FIT[part])
        force = cue.heat * (0.4 + 0.6 * cue.drive)
        if part == "drop" and nr <= 0:
            return "open"  # the first phrase of a drop: snap open and stay there
        if want < 0.35:  # floaty or calm: together, not each on its own
            menu = [f for f in menu if f not in ("roam", "free")] or menu
        if want < 0.2 and cue.air > 0.5:
            menu = [f for f in menu if f in ("tide", "mirror", "fan", "drift")] or menu
        if part == "groove" and force < 0.6:
            menu = [f for f in menu if f not in ("bump", "peel", "cancan", "scissor", "lift", "run", "duel")] or menu
        if "bally" in menu and (nr < 2 or force < 0.75 or self.used.get("bally", 0) > 1):
            menu.remove("bally")  # the biggest movement stays rare
        kind = KIND.get(self.last[-1]) if self.last else None
        menu = [f for f in menu if KIND.get(f) != kind or kind is None] or menu
        if "rest" in menu and r.random() < 0.15:
            return "rest"  # regularly just still: then the next movement stands out
        menu = [f for f in menu if f != "rest"] or menu
        # every kind gets its turn, also the kinds with only a few figures
        turns = {}
        for f, n in self.used.items():
            turns[KIND.get(f)] = turns.get(KIND.get(f), 0) + n
        return min(menu, key=lambda f: self.used.get(f, 0) + 0.6 * turns.get(KIND.get(f), 0) + 1.3 * r.random()
                - (0.6 * want if f in ("roam", "free") else 0))

    def apart(self, cue):
        """How much each spot may go its own way now, 0..1: energy pulls them apart, long floating sounds keep them
        together."""
        push = (0.55 * cue.drive + 0.45 * cue.power if cue.heat >= 0.5
                else 0.35 * cue.power + 0.9 * cue.heat + 0.25 * cue.drive)
        return float(np.clip((push - 0.32) / 0.38, 0, 1) * (1 - 0.85 * cue.air))

    def go(self, cue, x, beats, wait=0.0):
        """Start from where they are now. A big move naturally takes longer than a small one."""
        self.start = self.p + self.v * np.abs(self.v) / (1.6 * PUSH)  # whoever is still turning brakes first
        self.from_, self.wait = x, wait * np.ones(self.n)
        d, bps = np.abs(self.pose(x + beats) - self.start), cue.bpm / 60
        self.dur = max(beats, float(max((1.7 * d / TOP).max(), np.sqrt(5.4 * d / PUSH).max())) * bps)
        if self.key and self.key[0] in ("calm", "warm"):  # in calm music a change of figure is calm too
            self.dur = max(self.dur, 1.7 * float(d.max()) / (16 if self.key[0] == "calm" else 38) * bps)
        self.r = self.start.copy()

    # --- one frame further --------------------------------------------------------
    def step(self, cue, first=0, together=False):
        """Moves each spot one frame further. Whatever is asked, it never goes faster than the motors."""
        dt = clamp(cue.t - self.t, 0, 0.1) if self.t is not None else 0.0
        self.t = cue.t
        true = cue.beat + cue.phase
        jump = cue.song != self.song or abs(true - self.x) > 3
        # an adjusted tempo gives no jolt
        self.x = (true if jump
                else self.x + dt * cue.bpm / 60 + (true - self.x - dt * cue.bpm / 60) * (1 - math.exp(-dt / 0.3)))
        if cue.song != self.song:
            self.song, self.last, self.used, self.key, self.near = cue.song, [], {}, None, 0.0
        x, self.k = self.x, cue.bpm
        self.loud += (0.6 * cue.power + 0.4 * cue.level - self.loud) * (1 - math.exp(-dt / 2.0))
        self.level += (cue.level - self.level) * (1 - math.exp(-dt / 1.5))
        self.hard += (cue.drive - self.hard) * (1 - math.exp(-dt / 1.5))
        self.alone += (self.apart(cue) * (0.2 if together else 1) - self.alone) * (1 - math.exp(-dt / 2.5))
        self.quiet = self.loud < (0.42 if self.quiet else 0.3)
        left = cue.to_drop * cue.bpm / 60 if cue.to_drop is not None else None
        part = self.part(cue)
        if self.name_of("build") and part not in ("drop", "build") and (cue.held is not None or cue.dark):
            part = "build"  # after a false peak everything stays where it was
        at = (cue.since_drop * cue.bpm / 60 if part == "drop" else x - 4 * first) + (LEAD.get(part, 0))
        # the first picture of a drop stands for eight beats
        nr = max(0, int((at + 8 * (part == "drop")) // PHRASE[part]))
        fresh = self.key is None or self.key[0] != part
                # no new figure just before another section
        if self.key is None or jump or fresh and (part in ("build", "rise", "drop")
                or self.key[0] in ("build", "rise") or cue.section == "break" != self.sec or x - self.from_ > 8) \
                or not fresh and (nr != self.key[1] and x - self.from_ > 8 and (cue.left is None
                    or cue.left > 4 + LEAD.get(part, 0)) or self.renew and part not in ("build", "rise")):
            self.renew = False
            if part == "build" and fresh:
                self.near = 0.0
            self.key, self.sec, name = (part, nr), cue.section, self.pick(cue, part, nr)
            if fresh or name != self.name or name != "park":
                self.name = name
                self.pace(cue, part)
                self.lens = ("narrow", "beam", "wide")[int(3 * self.lots[5, 0])]
                self.last, self.used[name] = (self.last + [name])[-4:], self.used.get(name, 0) + 1
                # on a drop the middle leaves first; on a change it goes pair by pair or together
                wait = (0.25 * self.pair if name == "open"
                        else 0.25 * (self.pair if self.alt < 0.5 else self.far - self.pair) * (self.alt < 0.8)
                        if part in ("groove", "drop") else 0.0)
                self.go(cue, x,
                        1.25 if name == "open"
                        else 8 if part in ("park", "build", "rise")
                        else 4 if fresh and part in ("calm", "warm") else LEAD.get(part, 4),
                        wait)
        part = self.key[0]
        # the build-up: how far everything already points at the dj. Just before the drop it stands still, and in the
        # dark they already turn to their starting point
        dark = part == "build" and (cue.dark and (left is None or left < 4) or left is not None and left < 1)
        self.still = (part == "build"
                and (cue.dark or dark or cue.held is not None or left is not None and left < 2.5
                or cue.progress > 0.97))
        if part == "build" and not self.still:
            self.near = max(self.near, min(1.0, max(cue.progress, 0.3 * cue.run)))
        if dark and cue.held is None and self.name != "ready":
            self.name = "ready"
            self.go(cue, x, 1.0)
        elif self.name == "ready" and part == "build" and not dark:  # not yet after all: back to the dj
            self.name = "gather"
            self.go(cue, x, 4)
        want = self.start + (self.pose(x) - self.start) * ease((x - self.from_ - self.wait) / self.dur)
        self.drive(want, dt)
        meet = float(ease((self.near - 0.3) / 0.55)) if self.name == "gather" else 0.0
        self.meet += clamp(meet - self.meet, -1.6 * dt, 1.6 * dt)
        wide = LENS[self.lens]
        zoom = 1 - 0.5 * self.near if part == "build" else 1.12 * wide if part == "drop" else wide
        self.zoom += clamp((zoom - self.zoom) * (1 - math.exp(-dt / 0.3)), -1.2 * dt, 1.2 * dt)
        self.feel(dt)

    def drive(self, want, dt):
        """The two motors of each spot: they follow their target, with a top speed and a limit on how abruptly they
        accelerate and brake."""
        if dt <= 0:
            return
        k = max(1, math.ceil(dt / 0.021))
        h, move = dt / k, (want - self.r) / dt
        for _ in range(k):
            self.r = self.r + move * h
            e = self.r - self.p
            v = np.clip(np.clip(move, -TOP, TOP)
                    + np.sign(e) * np.minimum(6 * np.abs(e), np.sqrt(0.8 * PUSH * np.abs(e))),
                    -TOP, TOP)
            self.v = self.v + np.clip(v - self.v, -PUSH * h, PUSH * h)
            self.p = self.p + self.v * h

    def feel(self, dt):
        """What the lamps should feel: how fast each beam goes through the hall, and who just whooshes past or
        reaches its turning point."""
        was = self.speed
        self.speed = np.hypot(self.v[0] * np.sin(np.radians(self.p[1])), self.v[1])
        self.top = np.maximum(self.top * math.exp(-dt / 2), self.speed)
        whip = (self.ran < 1) & (self.speed > 75) & (self.speed < was)  # at its fastest: it whooshes past
        turn = (self.top > 32) & (self.speed < 0.25 * self.top)
        self.hits = np.where(whip | turn & (self.ran < 1), np.clip(self.top / 110, 0.3, 1), 0.0)
        self.ran = np.where(turn, 0.0, np.where(whip, 1.0, self.ran))
        self.top = np.where(turn, 0.0, self.top)

    @property
    def aim(self):
        """Compact for the page: beam width and aiming at the dj in percent, then pan and tilt of each spot in tenths
        of a degree."""
        return [round(100 * self.zoom), round(100 * self.meet), *np.round(self.p.T.ravel() * 10).astype(int).tolist()]

    def pose(self, x):
        """(2, n): where the current figure wants each spot at beat x."""
        pan, tilt = getattr(self, "f_" + self.name)(x)
        out = np.stack((pan * np.ones(self.n), tilt * np.ones(self.n)))
        if self.name in STILL or self.name in ("roam", "free", "rest"):
            return out
        # only a touch of its own: more would turn every figure into the same swaying
        return (out
                + (0.0 if KIND[self.name] in ("aim", "turns", "together") else 0.1) * self.alone * self.own(x)
                * np.array([[1.0], [0.6]]))

    def own(self, x):
        """The own movement of each spot, as an offset from where it belongs: each its own direction, its own round
        and its own moment, but on the beat."""
        a, b, q = 20.0, np.array([4, 6, 8, 8, 12, 16])[(self.lots[0] * 6).astype(int)] * (1
                if self.key[0] in ("groove", "drop") else 2), self.lots
        for i in range(self.n):
            b[i] = beats_for(1.6 * a, b[i], self.k)
        way = np.where(q[1] < 0.5, 1, -1)
        return np.stack((a * (0.7 + 0.6 * q[2]) * np.sin(TAU * (x / b * way + q[3])),
                0.6 * a * (0.6 + 0.6 * q[4]) * np.sin(TAU * (x / b * way + q[3] + 0.15 + 0.2 * q[5]))))

    # --- the figures: (pan, tilt) of each spot at beat x ---------------------------
    def wave(self, x, beats, a, phase):
        return a * np.sin(TAU * (x / beats_for(a, beats, self.k) * self.dir - phase))

    # They are drawn as you see them from the hall: `side` is how far a beam leans to the left (-) or the right (+) in
    # the picture, `deep` how far it comes towards the audience.
    @staticmethod
    def seen(side, deep):
        """The pan and tilt that give this picture (degrees)."""
        a, b = np.tan(np.radians(side)), np.tan(np.radians(deep))
        return np.degrees(np.arctan2(a, b)), np.degrees(np.arctan(np.hypot(a, b)))

    def mild(self):
        """In a breakdown the widest swings are a little smaller, so the motors never look hurried."""
        return 0.65 if self.key[0] == "calm" else 1.0

    def round(self, beats):
        """The beats of one swing: at least so many, more if the motors need it, and outside dance music also more
        if it would look hurried."""
        beats = beats_for(62, beats, self.k)
        while self.key[0] in ("calm", "warm") and beats * 60 / self.k < (12 if self.key[0] == "calm" else 5.5):
            beats *= 2
        return beats

    def lap_of(self, beats):
        """The beats of one swing: from the clock in calm music, from the beat in dance music."""
        return self.round(self.lap if self.key[0] in ("calm", "warm") else beats)

    @staticmethod
    def hop(x, every, beats):
        """0, 1, 0, 1: change position, each time arriving in time on a multiple of `every` beats."""
        n, u = (x + beats) // every, ((x + beats) % every) / beats
        return np.where(n % 2 == 0, 1 - ease(u), ease(u))

    def quick(self, a, beats):
        """How many beats a jump of `a` degrees takes at least, at any tempo."""
        s = max(1.7 * a / TOP[1, 0], math.sqrt(5.6 * a / PUSH))
        return next(b for b in (beats, 1.5 * beats, 2 * beats, 4 * beats, 8 * beats) if b * 60 / self.k >= s)

    def swap(self, x, every, a, late=0.0):
        """Like hop, but never so often that there is no time left to hold still."""
        beats = self.quick(a, 1)
        while beats > 0.6 * every:
            every *= 2
        return self.hop(x - late, every, beats)

    def f_park(self, x):
        return 12 * self.u, 16.0

    def f_rest(self, x):
        """A fixed picture: a wide fan, all beams crossed, all of them parallel, or a zigzag."""
        kind = int(4 * self.alt)
        side = (52 * self.u, -42 * self.u, 32.0 * self.dir * np.ones(self.n), 30.0 * self.odd)[kind]
        return self.seen(side * self.size, 40)

    def f_tide(self, x):
        """A slow wave through the row: the beams bend one after the other, like grass in the wind."""
        z = TAU * (x / self.lap_of(16) * self.dir - self.i / self.n)
        return self.seen(6 * self.u + 34 * self.mild() * self.size * np.sin(z), 38 + 5 * np.cos(z))

    def f_wave(self, x):
        """Faster and shorter: two waves at the same time in the row, so the beams bunch up and spread again."""
        z = TAU * (x / self.lap_of(8) * self.dir - 2 * self.i / self.n)
        return self.seen(8 * self.u + 30 * self.size * np.sin(z), 44.0)

    def f_mirror(self, x):
        """Two wings: each half stays parallel, and together they fold open and shut."""
        z = 0.5 - 0.5 * np.cos(TAU * x / self.lap_of(8))
        return self.seen(np.sign(self.u) * (-16 + 66 * z * min(1, self.size)), 44.0)

    def f_fan(self, x):
        """All beams straight up next to each other, and slowly open to a fan as wide as it goes."""
        z = 0.5 - 0.5 * math.cos(TAU * x / self.lap_of(16))
        return self.seen(self.u * (4 + 56 * z), 34 + 8 * z)

    def f_breathe(self, x):
        """From crossed over the middle to wide open, very slowly."""
        z = 0.5 - 0.5 * np.cos(TAU * x / self.slow())
        return self.seen(self.u * (-46 + 98 * z), 40.0)

    def f_drift(self, x):
        """Parallel beams that lean over together, slowly, from one side to the other."""
        z = TAU * x / min(64, 2 * self.lap_of(8)) * self.dir
        return self.seen(5 * self.u + 40 * self.size * np.sin(z), 40.0)

    def f_lean(self, x):
        """Two by two: the beams of a pair bend towards each other until they touch, while the pair beside it opens."""
        z = TAU * (x / self.lap_of(8) + 0.5 * (self.i // 2 % 2))
        return self.seen(self.odd * 34 * self.size * np.sin(z), 42.0)

    def f_weave(self, x):
        """Braiding: the even beams go to one side while the odd ones go to the other, through each other."""
        z = TAU * x / self.lap_of(8)
        return self.seen(self.odd * 40 * self.mild() * self.size * np.sin(z), 44.0)

    def f_eight(self, x):
        """A lying figure eight, the halves mirrored: out, over the audience, in and back up."""
        z = TAU * (x / (2 * self.lap_of(8)) * self.dir)
        return self.seen(np.sign(self.u) * (14 + 32 * np.sin(z)), 40 + 14 * np.sin(2 * z))

    def f_roam(self, x):
        """Each spot wanders its own way."""
        d = self.own(x)
        return self.seen(10 * self.u + (1.5 if self.key[0] in ("groove", "drop") else 1.25) * d[0], 42 + 0.8 * d[1])

    def f_free(self, x):
        """Each spot jumps on its own beat to a new place and stays there a while: never the same picture twice."""
        side, deep = np.zeros(self.n), np.zeros(self.n)
        for i in range(self.n):
            every = (4, 4, 8)[int(3 * self.lots[0, i])]
            beats = min(self.quick(70, 2), every)
            z = x - int(4 * self.lots[1, i]) + beats
            k, u = int(z // every), float(ease((z % every) / beats))
            # spread out, without repeats
            spot = lambda j: ((self.lots[2, i] + 0.618034 * j) % 1, (self.lots[3, i] + 0.754878 * j) % 1)
            (p0, t0), (p1, t1) = spot(k - 1), spot(k)
            side[i], deep[i] = 96 * (p0 + (p1 - p0) * u) - 48, 38 + 14 * (t0 + (t1 - t0) * u)
        return self.seen(side, deep)

    def f_scissor(self, x):
        """Scissors: a zigzag that snaps over to its mirror image, and holds."""
        k = self.swap(x, 4 if self.name_of("drop") else 8, 70)
        return self.seen(self.odd * 34 * self.size * (1 - 2 * k), 48.0)

    def f_cancan(self, x):
        """Legs in the air: the even and the odd beams kick outwards in turns, and stand straight in between."""
        k = self.swap(x, 2, 40)
        kick = np.where(self.odd > 0, k, 1 - k)
        return self.seen(np.sign(self.u) * 44 * kick, 46.0)

    def f_circle(self, x):
        """Circles: every beam draws its own, one half round behind its neighbour."""
        z = TAU * (x / self.round(8) * self.dir + 0.5 * (self.odd > 0))
        return self.seen(10 * self.u + 30 * self.size * np.sin(z), 42 + 14 * np.cos(z))

    def f_cross(self, x):
        """From a wide fan to crossed over the middle, in one snap."""
        k = self.swap(x, 8, 90)
        return self.seen(self.u * (52 - 98 * k), 48.0)

    def f_bump(self, x):
        """A flick on the bar: one half jabs outwards and springs back, then the other half."""
        mine = np.where((self.u < 0) == (self.dir > 0), 0, 4)
        def place(k):
            return np.sign(self.u) * (8 + 34 * (k % 8 == 1)), 46
        return self.places(x, 1, 32, place, mine)

    def f_peel(self, x):
        """Dominoes: all beams lean to the left, and one after the other they fall over to the right. Then back."""
        order = self.i if self.alt < 0.5 else self.n - 1 - self.i
        k = self.swap(x, 8, 80, 4 * order / self.n)
        return self.seen(self.dir * 42 * (2 * k - 1), 48.0)

    def f_open(self, x):
        """From the dj over the audience: the middle first, and then stay there."""
        return self.u * (-26 if self.alt < 0.5 else 44) * self.size, 54.0

    def f_ready(self, x):
        """In the dark already ready for the drop: the yoke is in position, the beam still low."""
        return self.u * (-26 if self.alt < 0.5 else 44) * self.size, 26.0

    def f_split(self, x):
        """The left half and the right half do something else: one points up, the other lies wide open. They swap."""
        k = self.swap(x, 4, 60)
        flat = np.where(self.u < 0, k, 1 - k)
        return self.seen(np.sign(self.u) * (4 + 50 * flat), 46.0)

    def f_whip(self, x):
        """All beams parallel, and in one crack over to the other side."""
        k = self.swap(x, 4, 80, 0.5 * (self.i if self.dir > 0 else self.n - 1 - self.i) / self.n)
        return self.seen(42 * self.size * (1 - 2 * k), 50.0)

    def f_bally(self, x):
        """The big mill: the halves turn against each other, the inner spots ahead of the outer ones."""
        z = TAU * (x / self.round(8) - 0.5 * self.pair / self.n)
        return self.seen(np.sign(self.u) * (8 + 46 * np.sin(z)), 42 + 12 * np.cos(z))

    def places(self, x, every, a, place, late=0.0, raw=False):
        """From one place to the next, on time on every so many beats, and then hold. `a`: the biggest jump in
        degrees, `place(k)`: the picture of place k (see `seen`), or with `raw` the pan and tilt themselves."""
        beats, first = self.quick(a, 1), every
        if self.key[0] in ("calm", "warm"):  # outside dance music they turn calmly, and still hold between two moves
            beats = max(beats, 1.7 * a / 40 * self.k / 60)
        while beats > (every if self.key[0] in ("groove", "drop") else 0.75 * every):
            every *= 2
        z = x - late * every / first + beats * np.ones(self.n)
        k, u = np.floor(z / every).astype(int), ease((z % every) / beats)
        to = (lambda *q: q) if raw else self.seen
        spots = {q: np.stack([v * np.ones(self.n) for v in to(*place(q))]) for q in range(k.min() - 1, k.max() + 1)}
        i = self.i
        return np.array([spots[q - 1][:, j] * (1 - w) + spots[q][:, j] * w for q, w, j in zip(k, u, i)]).T

    def slow(self):
        """The beats of one round that takes ten seconds or more, for the widest calm figures."""
        beats = 16
        while beats * 60 / self.k < 10:
            beats *= 2
        return max(beats, self.lap)

    def f_sweep(self, x):
        """Searchlights: all beams side by side in one great sweep from wall to wall."""
        z = TAU * (x / self.round(8) * self.dir - 0.02 * self.i)
        return self.seen(54 * np.sin(z), 50.0)

    def f_search(self, x):
        """Two lighthouses for calm music: the left half and the right half turn slowly past each other."""
        z = TAU * x / self.slow() * self.dir
        return self.seen(np.sign(self.u) * 48 * self.mild() * np.sin(z), 42 - 6 * np.cos(2 * z))

    def f_step(self, x):
        """Like the hand of a clock: all beams tick from left to right in four notches, and swing back at once."""
        def place(k):
            return self.dir * (30 * (k % 4) - 45), 50
        return self.places(x, 1 if self.k < 100 else 2, 70, place)

    def aimed(self, side, front):
        """The pan and tilt with which every beam lands on one point, in multiples of the height."""
        d = side - WIDE * self.u
        return np.degrees(np.arctan2(d, front)), np.degrees(np.arctan(np.hypot(d, front)))

    def f_point(self, x):
        """All beams meet in one point over the audience, and that point jumps through the hall."""
        first = int(6 * self.lots[0, 0])
        spots = ((-0.9, 1.1), (0.9, 1.1), (0.0, 1.5), (0.9, 0.8), (-0.9, 0.8), (0.0, 0.7))
        jump = 110 if self.key[0] == "warm" else 60
        return self.places(x, 4, jump, lambda k: self.aimed(*spots[(k * self.dir + first) % 6]), raw=True)

    def f_seek(self, x):
        """The same, but the point wanders calmly."""
        z = TAU * x / self.slow() * self.dir
        return self.aimed(0.8 * math.sin(z), 1.2 + 0.3 * math.cos(2 * z))

    def f_duel(self, x):
        """Question and answer: one half swings all the way across and back while the other half waits."""
        mine = np.where((self.u < 0) == (self.dir > 0), 0, 4)
        def place(k):
            return np.sign(self.u) * (40 - 76 * (k % 4 == 1)), 48
        return self.places(x, 2, 70, place, mine)

    def f_cone(self, x):
        """All beams draw the same big circle together, as if one hand holds them."""
        z = TAU * x / self.round(8) * self.dir
        return self.seen(38 * self.size * np.sin(z), 38 + 18 * np.cos(z))

    def f_lift(self, x):
        """A curtain: all beams straight next to each other, then at once wide open, and shut again."""
        def place(k):
            return self.u * (2 + 56 * (k % 2)), 36 + 12 * (k % 2)
        return self.places(x, 4, 60, place)

    def f_run(self, x):
        """A run along the row: every beam swings aside for a moment, one after the other."""
        order = self.i if self.dir > 0 else self.n - 1 - self.i
        def place(k):
            return self.dir * (48 * (k % 4 == 1) - 14), 46
        return self.places(x, 2, 48, place, 8 * order / self.n)

    def f_gather(self, x):
        """The build-up: an open fan that slides slowly towards the dj, with a wave that gets smaller."""
        k = float(ease((self.near - 0.3) / 0.55))
        # the dj is this far to the side, seen from this spot, and a little in front of him on the floor
        side = -WIDE * self.u
        pan, tilt = np.degrees(np.arctan2(side, 0.45)), np.degrees(np.arctan(np.hypot(side, 0.45)))
        fan = 34 * self.u * (1 - 0.6 * min(1.0, self.near / 0.5)), 38 + self.wave(x, 8, 10 * (1 - k), self.i / self.n)
        return fan[0] * (1 - k) + pan * k, fan[1] * (1 - k) + tilt * k

    def f_bloom(self, x):
        """Calm music that grows: the fan opens slowly, without a beat."""
        k = min(1.0, max(self.near, 0.0))
        return self.u * (14 + 30 * k), 26 + 22 * k + self.wave(x, 16, 6, self.i / self.n)
