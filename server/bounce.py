"""The bounce of dubstep: a heavy bass that growls and springs back. The light does not flash on the beat there but
moves like a ball on a spring: a stroke of the bass throws it to one side of the room, it shoots past, bounces back and
swings out, while its brightness breathes along with the growl itself."""
import math
import os
import re

import numpy as np

from features import FPS
from genre import brief, norm
from lamps import FlashLimiter, brightest
from maths import clamp, percentile
from tuning import GENTLE

WUB = re.compile(r"\b(dubstep|brostep|riddim|drumstep|tearout|halftime)\b")
OTHER = re.compile(r"\b(house|techno|trance|hardstyle|rawstyle|hardcore|gabber|drum and bass|dnb|jungle|disco|metal|"
        r"rock|punk|jazz|folk|country|schlager|classical|soundtrack|ambient|reggaeton|pop|rap|hip hop|r b|soul|"
        r"carnaval|carnival|chill\w*|lounge|industrial)\b")  # certainly no dubstep
SOFT_WUB = re.compile(r"\b(bass music|trap edm|festival trap|future bass|glitch hop)\b")
LAMP_RATE = 3.2  # a single lamp swells at most about this often per second, however fast the bass growls
SPRING = 0.2  # damping: lower swings on for longer


_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wub.npz")
M = {k: v.astype(np.float64) for k, v in np.load(_f).items()} if os.path.exists(_f) else None
PIECE = 4 * FPS
EDGES = [1, 2, 3.2, 4.5, 6, 8, 11, 16]  # how often per second the bass can growl


def growls(f):
    """How much four seconds of sound resemble dubstep: above zero it is likely. What counts most is how fast each
    band swells and sinks."""
    lv = f[:, 1:5] - f[:, 1:5].mean(0)
    P = np.abs(np.fft.rfft(lv * np.hanning(len(lv))[:, None], axis=0)) ** 2
    q = np.fft.rfftfreq(len(lv), 1 / FPS)
    tot = P[q >= 0.7].sum(0) + 1e-6
    mod = [P[(q >= a) & (q < b)].sum(0) / tot for a, b in zip(EDGES[:-1], EDGES[1:])]
    x = np.r_[brief(f), np.array(mod).ravel(), np.log(tot / len(lv) ** 2 + 1e-6)]
    return float(np.clip((x - M["m"]) / M["s"], -4, 4) @ M["v"][:-1] + M["v"][-1])


class Sniff:
    """Is this dubstep? Listens to the loud parts of a song that nobody knows the genre of."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.sum, self.n, self.at, self.loud, self.yes = 0.0, 0, 0, 0.0, False

    def step(self, F, count):
        f = F[-PIECE:]
        if M is None or len(f) < PIECE or count - self.at < PIECE:
            return self.yes
        r = float(f[:, 0].mean())
        self.loud = max(self.loud, r)
        if r > max(0.55 * self.loud, 0.05):
            self.at, self.n = count, self.n + 1
            self.sum += clamp(growls(f), -6, 6) + 1
            mean = self.sum / (self.n + 1) - 1  # starts from: probably not
            self.yes = mean > (-1.0 if self.yes else -0.5)
        return self.yes


def sniff(F):
    """The same verdict for a whole song."""
    s = Sniff()
    for i in range(PIECE, len(F) + 1, PIECE):
        s.step(np.asarray(F[i - PIECE:i], np.float32), i)
    return s.yes


def bouncy(names, heard=None, growl=False):
    """How much this kind of music bounces, 0..1. What the song sounds like counts first, then the name. `growl`: it
    sounds like it to Sniff, which only counts if no name says otherwise."""
    N = [norm(n) for n in names]
    if growl and not any(OTHER.search(n) for n in N):
        return 1.0
    if heard == "dubstep" or any(WUB.search(n) for n in N):
        return 1.0
    return 0.5 if any(SOFT_WUB.search(n) for n in N) else 0.0


def wub(F, i):
    """How open the growling bass is at frame i, 0..1, compared with the two seconds before it."""
    w = F[max(0, i - 100):i + 1, 1:3] @ np.array([0.45, 0.55])
    if len(w) < 10:
        return 0.0
    lo, hi = percentile(w, [10, 95])
    return clamp((w[-1] - lo) / max(hi - lo, 0.12), 0, 1)


class Bounce:
    """Part of the show. All state starts with `bounce_`; see bounce_reset."""

    def bounce_reset(self, n):
        self.bounce_level = self.bounce_open = self.bounce_place = self.bounce_speed = self.bounce_glow = 0.0
        self.bounce_t, self.bounce_last, self.bounce_side, self.bounce_count = 0.0, -99.0, 1, 0
        self.bounce_limit = FlashLimiter(0.12)
        self.bounce_low = 1.0  # how far the bass has closed since the last stroke

    def rebound(self, cue, n, pal, out, max_hz, white):
        """The show with the bouncing light over it. Outside drops and grooves, and in other music, nothing changes."""
        t, x = cue.t, cue.wub
        dt = clamp(t - self.bounce_t, 0, 0.1)
        self.bounce_t = t
        goal = 0.0
        if cue.section in ("drop", "groove") and not cue.dark and cue.gap < 0.6:
            # the white strobes at the start of a drop keep the lead
            goal = cue.bounce * clamp((cue.heat - GENTLE) / 0.15, 0, 1) * (0.55 if white else 1.0)
        self.bounce_level += clamp(goal - self.bounce_level, -dt / 0.3, dt / 0.25)
        if self.bounce_level <= 0.02:
            return out
        beat = 60 / clamp(cue.bpm, 60, 200)
        # opens fast and closes a little slower, like a real lamp
        self.bounce_open += (x - self.bounce_open) * (1 - math.exp(-dt / (0.02 if x > self.bounce_open else 0.06)))
        self.bounce_low = min(self.bounce_low, x)
        if x > 0.5 and x - self.bounce_low > 0.3 and t - self.bounce_last > max(0.12, 1 / max_hz):
            # the stroke: the light is thrown to the other side
            self.bounce_side, self.bounce_low = -self.bounce_side, 1.0
            self.bounce_last, self.bounce_count = t, self.bounce_count + 1
            self.bounce_place = 0.35 * self.bounce_place + 0.65 * self.bounce_side * (0.6 + 0.4 * x)
            self.bounce_speed = self.bounce_side * 5.0 * x
            self.bounce_glow = 0.6 + 0.4 * x
        # the spring pulls it back past the middle: one full swing per beat
        w = 2 * math.pi / beat
        for _ in range(4):
            h = dt / 4
            self.bounce_speed += h * (-w * w * self.bounce_place - 2 * SPRING * w * self.bounce_speed)
            self.bounce_place += h * self.bounce_speed
        self.bounce_place = clamp(self.bounce_place, -1.15, 1.15)
        self.bounce_glow *= math.exp(-dt / (0.9 * beat))
        at = np.linspace(-1, 1, n) if n > 1 else np.zeros(1)
        width = max(0.52, 1.1 / n)
        ball = np.exp(-((at - (self.bounce_place if n > 1 else 0.0)) / width) ** 2)
        # the growl itself, and what is left of the stroke: that is how you still see the rebound after the sound stops
        rest = self.bounce_glow * (0.35 + 0.65 * abs(self.bounce_place))
        light = np.clip(1.15 * ball * max(self.bounce_open, rest), 0, 1)
        back = self.bounce_place * self.bounce_side < 0  # on the way back it takes the next colour
        c = pal[(self.bounce_count // 4 + back) % len(pal)]
        k = self.bounce_level * min(1.0, self.s["beat"])
        return brightest(out * (1 - 0.7 * k), (light * k)[:, None] * c)
