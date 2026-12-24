"""The bounce of dubstep: a heavy bass that growls and springs back. The light does not flash on the beat there but
moves like a ball on a spring: a stroke of the bass throws it to one side of the room, it shoots past, bounces back and
swings out, while its brightness breathes along with the growl itself."""
import math
import re

import numpy as np

from genre import norm
from lamps import FlashLimiter, brightest
from maths import clamp
from tuning import GENTLE

WUB = re.compile(r"\b(dubstep|brostep|riddim|drumstep|tearout|halftime)\b")
SOFT_WUB = re.compile(r"\b(bass music|trap edm|festival trap|future bass|glitch hop)\b")
LAMP_RATE = 3.2  # a single lamp swells at most about this often per second, however fast the bass growls
SPRING = 0.2  # damping: lower swings on for longer


def bouncy(names, heard=None):
    """How much this kind of music bounces, 0..1. What the song sounds like counts first, then the name."""
    N = [norm(n) for n in names]
    if heard == "dubstep" or any(WUB.search(n) for n in N):
        return 1.0
    return 0.5 if any(SOFT_WUB.search(n) for n in N) else 0.0


def wub(F, i):
    """How open the growling bass is at frame i, 0..1, compared with the two seconds before it."""
    w = F[max(0, i - 100):i + 1, 1:3] @ np.array([0.45, 0.55])
    if len(w) < 10:
        return 0.0
    lo, hi = np.percentile(w, [10, 95])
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
