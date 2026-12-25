"""Lasers: the direction of two rows of lasers, on the edge of the stage and on the truss.
At High, or at Default on request.

Copied from real shows, measured frame by frame:
- in the build-up the lasers lead: dense fans from the floor that hold their pose and shift slowly, while on the notes
  different ones light up each time. At the end the top row joins, and at the end of a block everything goes black for
  a moment;
- in a break there are wide fans or thin sheets in the haze, almost still;
- just before the drop everything goes off, and the drop itself is for the ordinary lamps. When they join in and with
  which figure is decided by laserist.py; this file makes the figures move to the music. The lamps in the room join
  in: when the lasers lead, the same picture rolls through the room, never all lamps at once."""
import math
import random

import numpy as np

from laserist import Laserist, seed
from maths import clamp

SIDE = 5  # lasers per row
N = 2 * SIDE
# position of each laser, from left to right; on the truss they hang between the spots
U = np.r_[np.linspace(-1, 1, SIDE), -1, -2 / 3, 0, 2 / 3, 1]
TOP = np.repeat([0.0, 1.0], SIDE)  # 0 = on the floor, 1 = on the truss
ODD = np.tile(np.arange(SIDE) % 2, 2)
RANK = np.tile(np.arange(SIDE), 2)  # the number of each laser within its row
# figures that already change on every note by themselves
NOTES = ("wall", "chase", "blinds", "star", "fingers", "lattice", "bounce")
BOTH = ("burst", "lattice", "bounce", "stairs")  # figures that choose themselves which row is lit
MID = np.abs(U)
TAU = 2 * math.pi
# widest fan: 60 degrees, which a real scanner manages. Anything wider is the work of a few lasers side by side
WIDE = 0.35
GLIDE = math.radians(45)  # a lit ray never shifts faster than this (per second)

def pure(c):
    """Laser light is always full and pure in colour."""
    c = np.asarray(c, float)
    c = c - 0.9 * c.min()
    return c / max(c.max(), 1e-3)


def notes(P, bpm):
    """The 16th notes on which the lasers change pose: those of the melody if a clear riff can be heard, otherwise
    every half beat."""
    m = P[:, 2] + 0.4 * P[:, 3] + 0.3 * P[:, 1]
    near = np.maximum(np.r_[0, m[:-1]], np.r_[m[1:], 0])
    on = [int(i) for i in np.flatnonzero((m >= near) & (m > 0.55 * max(float(m.max()), 0.4)))]
    least = 2 if bpm < 158 else 4  # the eye cannot follow faster than once back and forth per beat
    out = []
    for i in on:
        if not out or i - out[-1] >= least:
            out.append(i)
    off = sum(i % 4 != 0 for i in out)
    return out if 4 <= len(out) <= 8 and off >= 2 else list(range(0, 16, least))


class Lasers:
    def __init__(self):
        self.lead = 0.0
        self.level = 0.0
        self.name = ""
        self.t = 0.0
        self.last = None
        self.bars = {}
        self.block = None
        self.pick = None
        self.x0 = None
        self.kind = "wall"
        # per laser: where it points (left - right), how wide its fan is, how bright (0..1), and how far it leans over
        # the
        # crowd (0..1); every figure f_... below sets these four
        self.aim = self.spread = self.shine = self.tilt = np.zeros(N)
        self.was = None  # where the rays were in the previous frame, and which ones were lit
        self.start = 0.0
        self.dir = 1
        self.two = False
        self.high = False
        self.tint = 0.0
        self.colour, self.rnd, self.mind = np.zeros((2, 3)), random.Random(1), Laserist()

    # --- the music -----------------------------------------------------------
    def swing(self, cue, x):
        """-1..1: the pose of this moment. On every note it is fully left or right; also which note number, and how
        long ago."""
        bar = int(math.floor(x / 4))
        for b in (bar - 1, bar, bar + 1):
            if b not in self.bars:
                try:
                    P = np.nan_to_num(np.asarray(cue.pattern(b), float)) if cue.pattern else np.zeros((16, 4))
                except (IndexError, ValueError):
                    P = np.zeros((16, 4))
                before = self.bars.get(b - 1)
                self.bars[b] = (before[0] + len(before[1]) if before else 0,
                        [4 * b + i / 4 for i in notes(P, cue.bpm)])
        if len(self.bars) > 12:
            self.bars = {b: v for b, v in self.bars.items() if abs(b - bar) < 4}
        seq = [(k0 + i, h) for b in (bar - 1, bar, bar + 1) for k0, hs in (self.bars[b],) for i, h in enumerate(hs)]
        was = [q for q in seq if q[1] <= x] or seq[:1]
        nxt = next((q for q in seq if q[1] > x), (was[-1][0] + 1, was[-1][1] + 1))
        k, h = was[-1]
        # a long note is held; the next pose is there exactly in time
        move = min(nxt[1] - h, 0.75)
        u = min(1.0, max(0.0, (x - (nxt[1] - move)) / max(move, 0.05)))
        p = 1 - 2 * (k % 2)
        return p * math.cos(math.pi * u), k, x - h

    # --- the direction --------------------------------------------------------------
    def choose(self, cue, x, first):
        return self.mind.decide(cue, x, first)

    def step(self, cue, pal, first):
        """One frame further. Returns what the page must draw, or None if no lasers are on."""
        t, x = cue.t, cue.beat + cue.phase
        dt, self.t = clamp(t - self.t, 0, 0.1), t
        if cue.song != self.last or self.x0 is not None and not -0.6 < x - self.x0 < 4:
            self.bars, self.last = {}, cue.song  # other song or a jump: read the notes again
        self.x0 = x
        want = self.choose(cue, x, first)
        if cue.boom and cue.boom[1] < 0.5 and cue.section == "break" and cue.heat >= 0.5:
            # a single heavy hit in a calm part
            want = ("burst", 0.9 * cue.boom[2] * math.exp(-cue.boom[1] / 0.18), 0.0, 1)
        level, lead = (want[1], want[2]) if want else (0.0, 0.0)
        soft = cue.section == "break" and not cue.run or cue.heat < 0.5
        if want:
            new = (cue.section, want[3], want[0])
            # a different figure always starts from the dark, so no ray visibly jumps
            if new != self.block and self.level > 0.03:
                if soft and want[0] != "burst" != self.kind:
                    # in a calm part the previous one first fades out slowly
                    level = 0.0
                else:
                    self.level, self.was = 0.0, None
                    return None
            elif new != self.block:
                self.block, self.kind, self.start = new, want[0], 4.0 * round(x / 4)
                self.rnd = random.Random(seed(cue, want[3] + 1))
                self.dir, self.two, self.high, self.tint = self.rnd.choice((-1,
                        1)), self.rnd.random() < 0.5, self.rnd.random() < 0.25, self.rnd.random()
                two = [c for c in pal[1:] if np.abs(pure(c) - pure(pal[0])).max() > 0.25]
                self.colour = np.array([pure(pal[0]),
                        pure(two[self.rnd.randrange(len(two))]) if two else pure(np.roll(pal[0], 1))])
            self.draw(cue, x, first)
            self.slow(dt)
        kick = math.exp(-min(cue.since_kick, 2.0) / 0.12) if cue.pulse and cue.heat >= 0.5 else 0.5
        self.level += ((level * (0.74 + 0.26 * kick) - self.level)
                * (1
                - math.exp(-dt / (0.5 if soft and self.kind != "burst" else 0.02 if level > self.level else 0.05))))
        self.lead += (lead * min(1.0, 4 * level) - self.lead) * (1 - math.exp(-dt / 0.06))
        self.name = self.kind if self.level > 0.05 else ""
        if self.level < 0.02:
            self.level = 0.0 if not want else self.level
            return None
        # directions in thousandths: in hundredths a slow ray would visibly go in steps
        r = lambda v, k=1000: np.round(np.asarray(v) * k).astype(int).tolist()
        rgb = r(np.clip(self.colour, 0, 1), 255)
        return [round(100 * self.level), round(100 * self.lead), self.lines, round(100 * self.round),
                round(100 * self.sheet),
                round(100 * self.grad),
                round(1000 * (self.flow % 1 if self.grad >= 0.1 or self.round else 0.5 * self.pair)),
                    *rgb[0], *rgb[1], *r(self.aim), *r(self.spread), *r(np.clip(self.shine, 0, 1), 100),
                        *r(np.clip(self.tilt, 0, 0.95))]

    # --- the figures --------------------------------------------------------------
    def draw(self, cue, x, first):
        """Fills in for each laser: how far it points sideways (a) and over the audience (d), how wide its fan is (w)
        and how bright it burns (g).

        Everything must be possible for real, as in footage of real shows: a laser makes a fan, a beam, a sheet or a
        hollow cone of thin straight rays, and holds its pose or glides slowly to the next. The music is in the light:
        on every note a different laser burns, because a ray can turn on or off in the blink of an eye."""
        sw, k, age = self.swing(cue, x)
        # a drum roll: the light then follows every hit, the figure itself stays
        roll = cue.hit and cue.section == "groove" and cue.heat >= 0.5 and cue.hit[1] < 0.3
        if roll:
            k, age = int(cue.hit[0]), 2 * cue.hit[1]
        # y = beats since this figure started
        self.sw, self.k, self.age, self.x, self.y = sw, k, age, x, x - self.start
        late = cue.section == "build" and cue.progress > 0.6
        self.pose = self.glide(x, 4)
        self.hit = 0.55 + 0.45 * math.exp(-2.2 * age)
        self.lines, self.round, self.sheet, self.flow, self.pair = 10, 0.0, 0.0, x / 32 + self.tint, 0.0
        # a fan has one colour, or two parts that shift slowly
        self.grad = 1.0 if self.two else 0.0
        self.spread, self.shine, self.tilt = np.full(N, 0.12), np.ones(N), np.full(N, 0.45)
        getattr(self, "f_" + self.kind)(cue, x - 4 * first)
        if roll and self.kind not in NOTES:
            self.shine = self.shine * np.where(ODD == k % 2, 1.0, 0.35)
        # usually from the floor, sometimes from the truss, and only at the end of a build-up both
        if self.kind not in BOTH:
            self.shine = self.shine * (1.0 if late and x % 16 >= 8 else TOP if self.high else 1 - TOP)
        self.spread = np.minimum(self.spread, WIDE)
        lit = self.shine > 0.03
        rows = [lit & (TOP == r) for r in (0, 1)]
        # two rows of wide fans through each other become a net: the second row makes narrow beams instead
        if not self.round and all((self.spread[r] > 0.11).any() for r in rows):
            r = TOP == (0 if self.high else 1)
            self.spread = np.where(r, np.minimum(self.spread, 0.05), self.spread)

    def slow(self, dt):
        """What is lit always glides slowly to its new direction, also at a fast tempo. A dark laser may jump right
        away."""
        if self.was is not None and 0 < dt < 0.1:
            a, d, w, lit = self.was
            lit = lit & (self.shine * self.level > 0.02)
            move = np.stack((self.aim - a, self.tilt - d)) * 1.3
            k = np.minimum(1, GLIDE * dt / np.maximum(np.hypot(*move), 1e-9))
            self.aim, self.tilt = np.where(lit, a + move[0] / 1.3 * k, self.aim), np.where(lit, d + move[1] / 1.3 * k,
                    self.tilt)
            self.spread = np.where(lit, w + np.clip(self.spread - w, -GLIDE * dt / 1.5, GLIDE * dt / 1.5),
                    self.spread)
        self.was = self.aim.copy(), self.tilt.copy(), self.spread.copy(), self.shine * self.level > 0.02

    @staticmethod
    def glide(x, beats):
        """-1..1: from one pose slowly to the other, and then still for a moment."""
        n, u = int(x // beats), min(1.0, x % beats / (0.6 * beats))
        return (1 - 2 * (n % 2)) * (2 * u * u * (3 - 2 * u) - 1)

    @staticmethod
    def ease(u):
        """0..1 with a soft start and end."""
        u = np.clip(u, 0, 1)
        return u * u * (3 - 2 * u)

    @property
    def rank(self):
        """The order of the lasers in their row, from the side where this figure starts."""
        return RANK if self.dir > 0 else SIDE - 1 - RANK

    def f_wall(self, cue, at):
        """Five dense fans side by side that lean slowly together; on every note the even and the odd ones take over
        from each other."""
        b, q = at % 8, max(cue.progress, 0.35)
        self.aim, self.spread, self.lines = 0.2 * U + 0.13 * self.pose * self.dir, np.full(N, 0.13 + 0.09 * q), 12
        self.tilt = np.full(N, 0.42 + 0.12 * self.glide(self.x + 2, 8))
        self.shine = np.where(ODD == self.k % 2, self.hit, 0.3)
        self.grad, self.pair = 0.0, float(at % 16 >= 8)  # after eight beats the other colour
        if b >= 7.5 and cue.section == "build":
            self.shine = self.shine * 0.0  # half a beat of black before the next block

    def f_scissor(self, cue, at):
        """Narrow beams that slide slowly over each other two by two."""
        self.aim, self.spread, self.lines = (1 - 2 * ODD) * 0.2 * self.pose + 0.1 * U, np.full(N, 0.06), 6
        self.shine = np.full(N, self.hit)

    def f_snake(self, cue, at):
        """A slow wave that runs through the row from laser to laser."""
        z = TAU * (self.x / 12 * self.dir - 0.3 * U)
        self.aim, self.spread, self.lines = 0.26 * np.sin(z), np.full(N, 0.09), 8
        self.tilt = 0.45 + 0.16 * np.cos(z)
        self.shine = np.full(N, 0.7 + 0.3 * self.hit)

    def f_chase(self, cue, at):
        """The fans stand still; on every note the next one lights up, from the middle or from left to right."""
        i = self.k % SIDE if self.dir > 0 else self.k % (SIDE // 2 + 1)
        d = ((i - np.arange(SIDE)) % SIDE if self.dir > 0
                else (i - np.abs(np.arange(SIDE) - SIDE // 2)) % (SIDE // 2 + 1))
        g = np.exp(-(d + 1.6 * self.age) / 0.9)
        self.aim, self.shine, self.spread, self.lines = 0.3 * U, np.r_[g, g[::-1]], np.full(N, 0.24), 13

    def f_blinds(self, cue, at):
        """Straight beams over the audience: even and odd burn in turns."""
        on = np.where((ODD + self.k) % 2 == 0, 1.0, 0.0)
        self.aim, self.spread, self.lines, self.shine = 0.14 * U, np.full(N, 0.04), 4, on * self.hit
        self.tilt = np.full(N, 0.5 + 0.08 * self.pose)

    def f_breathe(self, cue, at):
        """Thin sheets in the haze that slowly open and close: wider and wider in a run-up."""
        u = max(cue.run, cue.progress, 0.35 if cue.section == "break" else 0.7)
        self.z = 0.5 - 0.5 * math.cos(TAU * self.x / (4 if u > 0.6 else 8))
        self.aim, self.spread = 0.42 * U * (0.6 + 0.4 * u), np.full(N, 0.05 + (0.1 + 0.2 * u) * self.z)
        self.shine = np.clip(u * 6 - 3.2 * MID, 0, 1)  # adding laser after laser
        self.lines, self.sheet = 12, 0.85
        self.tilt = np.full(N, 0.4 + 0.12 * self.z)

    def f_sky(self, cue, at):
        """Three fans of thin rays side by side, together a wide sky above the audience, turning very slowly."""
        self.aim, self.spread, self.lines = 0.3 * (RANK - 2) + 0.06 * np.sin(TAU * self.x / 32 + 3 * U), np.full(N,
                0.35), 9
        self.shine = 1.0 * np.isin(RANK, (1, 2, 3))
        self.tilt = 0.48 + 0.06 * np.sin(TAU * self.x / 32 + 1.5 * (RANK - 2))

    def f_star(self, cue, at):
        """A large fan from the middle, with two narrower ones at the sides pointing outwards."""
        mid = MID < 0.1
        self.aim, self.spread, self.lines = 0.42 * U + 0.05 * self.pose, np.where(mid, 0.35, 0.24), 13
        self.shine = np.where(mid | (MID > 0.9), np.where(mid == (self.k % 2 == 0), self.hit, 0.45), 0.0)

    def f_cross(self, cue, at):
        """All rays point to one spot above the audience, which shifts slowly every eight beats."""
        n = int(self.x // 8)
        old, r = (random.Random(q * 7 + seed(cue, 3)) for q in (n - 1, n))
        u = min(1.0, self.x % 8 / 7)
        u = u * u * (3 - 2 * u)
        fx, fy, fz = (old.uniform(-0.45, 0.45) * (1 - u) + r.uniform(-0.45, 0.45) * u for _ in range(3))
        h = np.where(TOP > 0, 0.62 - 0.25 * fy, 0.62 + 0.25 * fy)
        self.aim, self.spread, self.lines = np.arctan((fx - U) / h) / 1.3, np.full(N, 0.02), 3
        self.tilt = np.arctan((1.0 + 0.5 * fz) / np.hypot(fx - U, h)) / 1.3
        self.shine = np.full(N, self.hit)

    def f_cone(self, cue, at):
        """Hollow cones that turn slowly: aimed at the audience this becomes a tunnel."""
        self.round, self.lines = 1.0, 22
        self.spread = np.full(N, 0.22 + 0.05 * math.sin(TAU * self.x / 16))
        self.aim, self.flow = 0.16 * self.pose * U, self.x / 16 * self.dir
        self.shine = np.where(np.isin(np.arange(N), (1, 3, SIDE + 1, SIDE + 3)), 0.75 + 0.25 * self.hit, 0.0)
        self.tilt, self.grad = np.full(N, 0.62), 0.0

    def f_fingers(self, cue, at):
        """Beams with a fixed direction: on every hit another pair burns, left and right alike."""
        k, age = self.k, self.age
        on = random.Random(k * 31 + seed(cue, 5)).sample(range(SIDE // 2 + 1), 1 + k % 2)
        self.aim, self.spread, self.lines = np.where(ODD > 0, -0.12, 0.34) * np.sign(U) * np.maximum(MID,
                0.5), np.full(N,
                0.05), 5
        self.shine = np.isin(np.round(MID * (SIDE // 2)).astype(int), on) * (0.3 + 0.7 * math.exp(-2.5 * age))

    def f_sweep(self, cue, at):
        """Parallel beams that sweep together over the whole hall in two bars."""
        u = (self.x / 8) % 2
        self.aim = np.full(N, 0.42 * self.dir * math.cos(math.pi * u))
        self.spread, self.lines, self.tilt = np.full(N, 0.07), 7, np.full(N, 0.42 + 0.16 * math.sin(math.pi * u) ** 2)

    def f_liquid(self, cue, at):
        """Two wide sheets in the haze that bob up and down above the audience like a water surface."""
        z = TAU * self.y / 32
        self.aim, self.spread, self.lines, self.sheet = (0.22
                + 0.06 * np.sin(z)) * np.sign(U), 0.32 + 0.03 * np.sin(z + 2 * U), 21, 1.0
        self.shine, self.tilt, self.grad = 1.0 * np.isin(RANK, (1, 3)), 0.72 + 0.14 * np.sin(z + 1.6 * U), 0.6

    def f_arc(self, cue, at):
        """A single ray that draws a large arc through the hall in four bars."""
        z = TAU * self.y / 16
        self.aim, self.spread, self.lines, self.grad = np.full(N, 0.46 * self.dir * math.sin(z)), np.zeros(N), 1, 0.0
        self.tilt, self.shine = np.full(N, 0.42 - 0.26 * math.cos(z)), 1.0 * (RANK == SIDE // 2)

    def f_pendulum(self, cue, at):
        """Pendulums: each ray swings at its own tempo. They start together, drift apart, and find each other again.
        """
        self.aim, self.spread, self.lines = 0.3 * np.cos(TAU * self.y / 64
                * (3 + 0.5 * self.rank)) * self.dir, np.full(
                N,
                0.012), 2
        self.tilt, self.shine = np.full(N, 0.3), np.full(N, 0.7 + 0.3 * self.hit)

    def f_tunnel(self, cue, at):
        """A large hollow cone from the middle that slowly breathes in and out."""
        self.round, self.lines, self.flow, self.grad = 1.0, 30, self.y / 24 * self.dir, 0.0
        self.spread, self.aim = np.full(N, 0.24 - 0.13 * math.cos(TAU * self.y / 16)), np.full(N,
                0.1 * math.sin(TAU * self.y / 32))
        self.tilt, self.shine = np.full(N, 0.58), 1.0 * (RANK == SIDE // 2)

    def f_gate(self, cue, at):
        """A gate: left and right are crossed in front of the stage, swing open in two bars and close again."""
        self.aim = -np.sign(U) * (0.3 + 0.04 * MID) * math.cos(TAU * self.y / 16)
        self.spread, self.lines, self.tilt = np.where(MID < 0.1, 0.02, 0.05), 5, np.full(N, 0.34)
        self.shine = np.where(MID < 0.1, 0.5, 0.6 + 0.4 * self.hit)

    def f_domino(self, cue, at):
        """Straight beams that tip over one by one, from one side of the hall to the other, and then back again."""
        n, u = self.y // 16, self.ease((self.y % 16 - 2 * self.rank) / 6)
        self.aim, self.spread, self.lines = 0.3 * self.dir * (1 - 2 * (n % 2)) * (1 - 2 * u), np.full(N, 0.03), 4
        self.tilt, self.shine = np.full(N, 0.36), 0.45 + 0.55 * np.sin(math.pi * u) ** 2

    def f_stairs(self, cue, at):
        """A staircase: every two beats a beam from the truss lands one step further into the hall, and the first
        disappears again."""
        t = self.y % 16 - 2 * self.rank
        self.aim, self.spread, self.lines = np.zeros(N), np.full(N, 0.045), 5
        self.tilt = 0.06 + 0.17 * self.rank + 0.02 * math.sin(TAU * self.y / 16)
        self.shine = TOP * np.where((t >= 0) & (t < 8), 0.6 + 0.4 * np.exp(-0.8 * np.maximum(t, 0)), 0.0)

    def f_comb(self, cue, at):
        """Combs of light where every four beats half of the teeth drop out; in a build-up they are added instead."""
        i = int(self.y % 16 // 4)
        self.lines = (17, 9, 5, 3)[3 - i if cue.section == "build" else i]
        self.aim, self.spread, self.grad = -0.2 * U + 0.05 * math.sin(TAU * self.y / 32), np.full(N, 0.35), 0.0
        self.tilt, self.shine = np.full(N, 0.4 + 0.08 * math.sin(TAU * self.y / 16)), np.where(np.isin(RANK, (0, 4)),
                0.7 + 0.3 * self.hit, 0.0)

    def f_lattice(self, cue, at):
        """A lattice: the row on the floor and the one on the truss lean against each other, and slide slowly."""
        self.aim, self.spread, self.lines = np.full(N,
                self.dir * (0.3 + 0.1 * math.sin(TAU * self.y / 16))), np.full(N,
                0.045), 3
        self.tilt, self.shine = np.full(N, 0.12), np.where(TOP == self.k % 2, self.hit, 0.5)

    def f_unfold(self, cue, at):
        """Stacked fans that unfold one by one, each around its own straight edge, and close again together."""
        y = self.y % 16
        o = self.ease((y - 1.4 * self.rank) / 4) - self.ease((y - 11.8) / 4)
        self.spread, self.lines, self.tilt = 0.02 + 0.24 * o, 10, 0.28 + 0.09 * self.rank
        self.aim, self.shine = self.dir * (1.5 * self.spread - 0.42) / 1.3, 0.5 + 0.5 * o

    def f_snap(self, cue, at):
        """Every bar the fans snap open, freeze, and drop away half a beat before the next."""
        t = (self.y + 0.5) % 4 - 0.5
        u, out = float(self.ease(t / 2.5)), int((self.y + 0.5) // 4) % 2 == 0
        self.aim, self.spread, self.lines = 0.3 * U * (u if out else -u), np.full(N, 0.03 + 0.2 * u), 9
        self.shine = np.full(N, 0.45 + 0.55 * math.exp(-1.1 * t) if t >= 0 else 0.0)

    def f_bounce(self, cue, at):
        """Bouncing: on every note a single beam, in turns from the floor and from the truss, so the light zigzags
        through the hall."""
        self.aim, self.spread, self.lines = np.full(N, 0.24 * self.dir), np.full(N, 0.02), 3
        self.tilt, self.shine = np.full(N, 0.24), (self.rank == self.k % SIDE) * (TOP == self.k % 2) * self.hit

    def f_burst(self, cue, at):
        self.aim, self.spread, self.lines, self.tilt = 0.3 * U, np.full(N, 0.28), 12, np.full(N, 0.5)
        self.shine = 1 - TOP

    # --- the lamps in the room -----------------------------------------------------
    def light(self, n):
        """The same picture for n lamps: (n, 3), 0..1. About half are lit, the rest are dark."""
        u = np.linspace(-1, 1, n) if n > 1 else np.zeros(1)
        i, kind = np.arange(n), self.kind
        out = np.abs(u) if n > 2 else i  # from the middle outwards; two lamps take turns
        m = min(n, 8)
        j = i * m // n  # with many lamps they run through the room in small groups
        # right on the note, at the moment the lasers reach their pose, and then fading out
        hit = 0.2 + 0.8 * math.exp(-2.4 * self.age)
        if n == 1:
            b = np.array([0.55 + 0.45 * self.sw])
        elif kind == "wall":  # left on one note, right on the next
            on = np.where(np.abs(u) < 1e-6, self.k % 4 == 0, np.sign(u) * self.dir == 1 - 2 * (self.k % 2))
            b = on * hit * (0.0 if self.shine.max() < 0.05 else 1.0)
        elif kind in ("scissor", "blinds"):
            b = (i % 2 == self.k % 2) * hit
        elif kind == "chase":
            to = (self.k % m) if self.dir > 0 else m - 1 - self.k % m
            b = np.exp(-((to - j) * self.dir % m + 1.2 * self.age) / 0.8)
        elif kind in ("sweep", "arc", "domino"):
            # a patch of light that moves through the room with the rays
            c = (self.dir
                    * (math.cos(math.pi * ((self.x / 8) % 2)) if kind == "sweep"
                    else math.sin(TAU * self.y / 16) if kind == "arc" else -math.cos(TAU * (self.y - 1) / 32)))
            b = np.exp(-((u - c) / (0.45 if n > 4 else 0.6)) ** 2)
        elif kind == "breathe":  # from the middle outwards and back
            b = np.exp(-((out - self.z) / 0.33) ** 2)
        elif kind in ("gate", "tunnel"):
            # left and right mirrored, from the middle outwards like the rays
            b = np.exp(-((out - (0.5 - 0.5 * math.cos(TAU * self.y / 16))) / 0.36) ** 2)
        elif kind == "liquid":
            b = (0.5 + 0.5 * np.sin(TAU * (self.y / 16 * self.dir - i / n))) ** 2
        elif kind == "pendulum":
            b = (0.5 + 0.5 * np.cos(TAU * (self.y / 64 * (6 + 4 * i / n) + 0.5 * i))) ** 4
        elif kind == "unfold":  # lamp after lamp added and gone again, like the fans
            b = np.clip(1.5 - np.abs((self.y / 16 - (i if self.dir > 0 else n - 1 - i) / n + 0.5) % 1 - 0.5) * 5, 0,
                    1)
        elif kind == "stairs":
            to = int(self.y // 2)
            b = np.exp(-((to - (j if self.dir > 0 else m - 1 - j)) % m + 0.5 * (self.y % 2)) / 0.9)
        elif kind == "bounce":
            # back and forth: a lamp on the left, a lamp on the right, one place further each time
            b = (j == (self.k // 2 % m if self.k % 2 == 0 else m - 1 - self.k // 2 % m)) * hit
        elif kind in ("lattice", "comb"):
            b = ((i // 2 if n > 3 else i) % 2 == self.k % 2) * hit
        elif kind == "snap":
            # every bar another half, which lingers and fades just before the next
            r = random.Random(int((self.y + 0.5) // 4) * 17 + n)
            b = np.isin(i, r.sample(range(n), max(1, n // 2))) * self.shine.max()
        elif kind == "cone":
            z = TAU * (self.x / 4 * self.dir - i / n)
            b = (0.5 + 0.5 * np.cos(z)) ** 2.5
        elif kind == "snake":
            b = (0.5 + 0.5 * np.sin(TAU * (self.x / 4 * self.dir - i / n))) ** 2.5
        else:  # sky, star, cross and fingers: a different small group on every note
            r = random.Random(self.k * 13 + n)
            on = r.sample(range(n), max(1, round(n / 3)))
            b = np.isin(i, on) * (0.3 + 0.7 * math.exp(-2.2 * self.age))
        mix = (np.full(n, self.pair) if self.grad < 0.1
                else 0.5 + 0.5 * np.sin(TAU * (self.flow + 0.5 * i / max(n, 1))))
        mix = np.where(mix > 0.5, 1.0, 0.0)[:, None]  # pure colours, no mix
        return (self.colour[0] * (1 - mix) + self.colour[1] * mix) * b[:, None]
