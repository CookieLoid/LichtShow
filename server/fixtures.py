"""The other lamps on the stage: LED bars, strobes, blinders and LED balls. On a real stage each has its own job, and
gets it here too.

- LED bar: a row of small heads that each give light separately and tilt. Together they make curtains, waves and
  chasers: movement and surfaces, through the whole song, and in a build-up the row fills up;
- strobe: rhythm and tension. Only in the last part of a build-up, in the first beats of a drop and as a short burst
  at the end of a phrase. Always in time, and never in calm genres;
- blinder: the big hit towards the audience. Short and rare: when a drop lands and at the end of a long phrase. In pop
  and rock it opens warm and slow when the chorus starts, like an incandescent bulb;
- LED balls: atmosphere. They glow warmest when the rest is calm, make way for a build-up, and twinkle along briefly
  in a drop.

These lamps only exist on the stage in the app. What is decided here depends on the same listening as the real lamps.
"""
import math
import random


from maths import clamp
from tuning import SMALL

FIGURES = {"calm": ("tide", "breath"), "build": ("rise",), "groove": ("run", "swap", "wave", "meter"),
        "drop": ("fan", "split", "run", "swap")}
NAMES = ("tide", "breath", "rise", "run", "swap", "wave", "meter", "fan", "split", "solo")
HARD = 0.6  # from here on it is music that can take flashes
FASTEST = 10.0  # there are never more flashes per second than this, however fast the song is


class Fixtures:
    def __init__(self, seed=0):
        self.rng = random.Random(seed + 7)
        self.t = self.block = self.part = self.goal = None
        self.name = "tide"
        self.level = 0.0
        self.tilt = 0.2
        self.bulb = 0.0
        self.spark = 0.0
        # how far the blinders are open, slow or fast, and when they last opened
        self.blind, self.slow, self.last = 0.0, False, -99.0
        self.flash = (0, 0.0, 0)
        self.now = None

    def open(self, t, v, slow=False, rest=4.0):
        """The blinders open, but never twice shortly after each other: then they are nothing special any more."""
        if t - self.last >= rest:
            self.last, self.slow, self.goal = t, slow, v

    def step(self, cue, s, first=0, lead=0.0):
        """What each kind does now, ready to send on: [figure, light, tilt, flashes per beat, brightness, who,
        blinders, slow, balls, twinkle]."""
        dt = 0.02 if self.t is None or not 0 <= cue.t - self.t < 1 else cue.t - self.t
        if self.t is not None and cue.t < self.t:
            self.last = -99.0
        self.t = cue.t
        force = s.get("strobe_level", 1)
        hard, gentle, sec, beat = cue.heat >= HARD, cue.heat < 0.5, cue.section, 60 / max(cue.bpm, 40)
        kind = ("calm" if sec in ("break", "stil") or cue.drive < 0.3 and sec != "build" or gentle and sec != "build"
                else sec)
        left = cue.to_drop / beat if cue.to_drop is not None else None
        dark = (sec == "build" and (cue.dark or left is not None and left < 0.8)
                or cue.held is not None and cue.held < 1)
        x = cue.beat + cue.phase - 4 * first
        since = cue.since_drop / beat
        entered = sec != self.part
        # --- the LED bars -------------------------------------------------------
        block = (kind, int(x // 16))
        if block != self.block:
            menu = [k for k in FIGURES[kind] if k != self.name] or FIGURES[kind]
            # now and then each head of an LED bar goes its own way; mostly they move together
            alone = hard and kind in ("groove", "drop") and self.name != "solo" and self.rng.random() < 0.18
            self.name, self.block = "fan" if kind == "drop" and (self.block
                    or (0,))[0] != "drop" else "solo" if alone else self.rng.choice(
                    menu), block
        prog = clamp(max(cue.progress, cue.run), 0, 1)
        goal, tilt = {"calm": (0.2 + 0.3 * cue.power + 0.25 * cue.bloom, 0.18 + 0.2 * cue.bloom),
                "build": (0.35 + 0.55 * prog, 0.35 * (1 - prog)),
                      "groove": (0.45 + 0.3 * cue.drive * cue.heat, 0.35), "drop": (0.8 + 0.2 * cue.power, 0.7)}[kind]
        if sec == "stil":
            goal = 0.0
        self.level += (1 - math.exp(-dt / (0.08 if kind == "drop" else 0.5))) * (goal * (1 - 0.8 * lead) - self.level)
        self.tilt += (1 - math.exp(-dt / 0.6)) * (tilt - self.tilt)
        # --- the strobes: how many flashes per beat, and who -------------------
        rate, power, who = 0, 0.0, 0
        if hard and s["strobe"] and force > 0 and not dark:
            if sec == "build" and cue.flash and prog > 0.35:
                rate, power = 1 if prog < 0.55 else 2 if prog < 0.75 else 4, 0.5 + 0.5 * (prog - 0.35) / 0.65
            elif sec == "drop" and since < (8 if cue.weight > 0.65 else 4) and cue.weight >= SMALL:
                rate, power, who = 4, 1.0, 1
            elif sec == "drop" and x % 16 >= 14:
                rate, power, who = 4, 0.85, 1
            elif sec == "groove" and s.get("hard", 1) * cue.drive > 0.5 and x % 32 >= 31:
                rate, power, who = 4, 0.7, 1
            while rate > 1 and rate / beat > FASTEST:
                rate //= 2
            power *= (0.5 + 0.5 * force) * (1 - 0.15 * lead)  # the lasers never take over their job
        self.flash = (rate, power, who)
        # --- the blinders ----------------------------------------------------------
        quick = hard and s["strobe"]
        if sec == "drop" and entered and cue.heat >= HARD:
            self.open(cue.t, 1.0 if cue.big and cue.weight >= SMALL else 0.5, not quick)
        elif sec == "drop" and hard and 31 <= x % 32 < 31.5:
            self.open(cue.t, 0.8, not quick, 6.0)
        elif 0.25 <= cue.heat < HARD and self.part in ("break", "build") and sec in ("groove", "drop") and entered:
            self.open(cue.t, 0.35 + 0.35 * cue.power, True, 12.0)  # the chorus
        if self.goal is not None:
            self.blind += (1 - math.exp(-dt / (0.35 if self.slow else 0.015))) * (self.goal - self.blind)
            if cue.t - self.last > (0.9 if self.slow else 0.06):
                self.goal = None
        else:
            self.blind *= math.exp(-dt / (1.4 if self.slow else 0.38))
        # --- the LED balls -----------------------------------------------------------
        glow = (0.25 if sec == "stil"
                else 0.55 + 0.35 * cue.bloom + 0.1 * cue.air if kind == "calm"
                else 0.6 - 0.45 * prog if kind == "build" else 0.4 if kind == "groove" else 0.3)
        self.bulb += (1 - math.exp(-dt / 0.8)) * (glow * (1 - 0.6 * lead) - self.bulb)
        spark = (0.0 if not quick or dark
                else (1.0 if since < 8 else 0.45) if sec == "drop" else 0.15 if sec == "groove" else 0.0)
        self.spark += (1 - math.exp(-dt / 0.15)) * (spark - self.spark)
        if dark:  # the breath before the drop: everything off, this too
            self.level = self.bulb = self.blind = self.spark = 0.0
            self.goal = None
        self.part = sec
        pc = lambda v: int(round(100 * min(1.0, max(0.0, v))))
        self.now = [NAMES.index(self.name), pc(self.level), pc(self.tilt), self.flash[0], pc(self.flash[1]),
                self.flash[2], pc(self.blind), int(self.slow), pc(self.bulb), pc(self.spark)]
        return self.now
