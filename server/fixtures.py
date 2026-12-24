"""De andere lampen op het podium: ledbars, stroboscopen, blinders en ledbollen. Elk heeft op een echt podium een eigen taak, en krijgt die hier ook.

- ledbar: een rij kleine koppen die elk apart licht geven en kantelen. Samen maken ze gordijnen, golven en looplichten: beweging en vlakken, het hele
  nummer door, en in een opbouw groeit de rij vol;
- stroboscoop: ritme en spanning. Enkel in het laatste stuk van een opbouw, in de eerste tellen van een drop en als korte uithaal op het einde van
  een zin. Altijd op de maat, en nooit in rustige genres;
- blinder: de grote klap naar het publiek. Kort en zeldzaam: als een drop inslaat en op het einde van een lange zin. In pop en rock gaat hij warm
  en traag open als het refrein begint, zoals een gloeilamp;
- ledbollen: sfeer. Ze gloeien het warmst als de rest rustig is, wijken voor een opbouw, en fonkelen even mee in een drop.

Deze lampen staan enkel op het podium in de app. Wat hier beslist wordt, hangt aan hetzelfde gehoor als de echte lampen."""
import math
import random

import numpy as np

FIGURES = {"calm": ("tide", "breath"), "build": ("rise",), "groove": ("run", "swap", "wave", "meter"),
        "drop": ("fan", "split", "run", "swap")}
NAMES = ("tide", "breath", "rise", "run", "swap", "wave", "meter", "fan", "split", "solo")
HARD = 0.6              # vanaf hier is het muziek die flitsen verdraagt
FASTEST = 10.0          # meer flitsen per seconde komen er nooit, hoe snel het nummer ook is


class Fixtures:
    def __init__(self, seed=0):
        self.rng = random.Random(seed + 7)
        self.t = self.block = self.part = self.goal = None
        self.name, self.level, self.tilt, self.bulb, self.spark = "tide", 0.0, 0.2, 0.0, 0.0
        # hoe open de blinders staan, traag of snel, en wanneer ze laatst opengingen
        self.blind, self.slow, self.last = 0.0, False, -99.0
        self.flash = (0, 0.0, 0)
        self.now = None

    def open(self, t, v, slow=False, rest=4.0):
        """De blinders gaan open, maar nooit twee keer kort na elkaar: dan zijn ze niets bijzonders meer."""
        if t - self.last >= rest:
            self.last, self.slow, self.goal = t, slow, v

    def step(self, cue, s, first=0, lead=0.0):
        """Wat elke soort nu doet, klaar om door te sturen: [figuur, licht, kanteling, flitsen per tel, felheid, wie, blinders, traag, bollen, fonkeling]."""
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
        # --- de ledbars -------------------------------------------------------
        block = (kind, int(x // 16))
        if block != self.block:
            menu = [k for k in FIGURES[kind] if k != self.name] or FIGURES[kind]
            # af en toe gaat elke kop van een ledbar zijn eigen weg; meestal lopen ze samen
            alone = hard and kind in ("groove", "drop") and self.name != "solo" and self.rng.random() < 0.18
            self.name, self.block = "fan" if kind == "drop" and (self.block
                    or (0,))[0] != "drop" else "solo" if alone else self.rng.choice(
                    menu), block
        prog = float(np.clip(max(cue.progress, cue.run), 0, 1))
        goal, tilt = {"calm": (0.2 + 0.3 * cue.power + 0.25 * cue.bloom, 0.18 + 0.2 * cue.bloom),
                "build": (0.35 + 0.55 * prog, 0.35 * (1 - prog)),
                      "groove": (0.45 + 0.3 * cue.drive * cue.heat, 0.35), "drop": (0.8 + 0.2 * cue.power, 0.7)}[kind]
        if sec == "stil":
            goal = 0.0
        self.level += (1 - math.exp(-dt / (0.08 if kind == "drop" else 0.5))) * (goal * (1 - 0.8 * lead) - self.level)
        self.tilt += (1 - math.exp(-dt / 0.6)) * (tilt - self.tilt)
        # --- de stroboscopen: hoeveel flitsen per tel, en wie -------------------
        rate, power, who = 0, 0.0, 0
        if hard and s["strobe"] and force > 0 and not dark:
            if sec == "build" and cue.flash and prog > 0.5:
                rate, power = 1 if prog < 0.7 else 2 if prog < 0.86 else 4, 0.35 + 0.6 * (prog - 0.5) * 2
            elif sec == "drop" and since < 4:
                rate, power, who = 4, 1.0, 1
            elif sec == "drop" and x % 16 >= 14:
                rate, power, who = 4, 0.75, 1
            elif sec == "groove" and cue.heat * cue.drive > 0.7 and x % 32 >= 31:
                rate, power, who = 2, 0.5, 1
            while rate > 1 and rate / beat > FASTEST:
                rate //= 2
            power *= (0.4 + 0.6 * force) * (1 - 0.7 * lead)
        self.flash = (rate, power, who)
        # --- de blinders ----------------------------------------------------------
        quick = hard and s["strobe"]
        if sec == "drop" and entered and cue.heat >= HARD:
            self.open(cue.t, 1.0 if cue.big else 0.6, not quick)
        elif sec == "drop" and hard and 31 <= x % 32 < 31.5:
            self.open(cue.t, 0.8, not quick, 6.0)
        elif 0.25 <= cue.heat < HARD and self.part in ("break", "build") and sec in ("groove", "drop") and entered:
            self.open(cue.t, 0.35 + 0.35 * cue.power, True, 12.0)            # het refrein
        if self.goal is not None:
            self.blind += (1 - math.exp(-dt / (0.35 if self.slow else 0.015))) * (self.goal - self.blind)
            if cue.t - self.last > (0.9 if self.slow else 0.06):
                self.goal = None
        else:
            self.blind *= math.exp(-dt / (1.4 if self.slow else 0.38))
        # --- de ledbollen -----------------------------------------------------------
        glow = (0.25 if sec == "stil"
                else 0.55 + 0.35 * cue.bloom + 0.1 * cue.air if kind == "calm"
                else 0.6 - 0.45 * prog if kind == "build" else 0.4 if kind == "groove" else 0.3)
        self.bulb += (1 - math.exp(-dt / 0.8)) * (glow * (1 - 0.6 * lead) - self.bulb)
        spark = (0.0 if not quick or dark
                else (1.0 if since < 8 else 0.45) if sec == "drop" else 0.15 if sec == "groove" else 0.0)
        self.spark += (1 - math.exp(-dt / 0.15)) * (spark - self.spark)
        if dark:                    # de adem voor de drop: alles uit, ook dit
            self.level = self.bulb = self.blind = self.spark = 0.0
            self.goal = None
        self.part = sec
        pc = lambda v: int(round(100 * min(1.0, max(0.0, v))))
        self.now = [NAMES.index(self.name), pc(self.level), pc(self.tilt), self.flash[0], pc(self.flash[1]),
                self.flash[2], pc(self.blind), int(self.slow), pc(self.bulb), pc(self.spark)]
        return self.now
