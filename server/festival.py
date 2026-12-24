"""Festival: een andere manier van belichten, afgekeken van een grote openluchtstage bij nacht. Het algoritme blijft hetzelfde: het hoort wat er
komt en hoe hard het mag. Deze laag bepaalt enkel hoe dat eruitziet.

Wat daar opvalt, nagemeten op een nachtelijke set van een uur:
- een nummer is een kleurwereld. Drie kwart tot bijna al het gekleurde licht is familie van een kleur, vaak vijf, zes minuten lang; ernaast staat
  een buurkleur en, enkel op hoogtepunten, wat wit of een tegenkleur. Pas bij een nieuw nummer verandert alles, en dan groep na groep;
- de hele installatie is een beeld. Lampen horen bij groepen: links en rechts, om en om, het midden en de buitenkant. Een groep doet iets samen,
  de andere houdt het beeld vast. Zo oogt het groot zonder dat alles tegelijk knippert;
- een beeld blijft minuten of toch maten lang staan en wisselt op het begin van een zin van 8 maten, niet ergens tussenin;
- in een rustig stuk is het bijna donker: een of twee lichtpunten, en een trage golf;
- alles wordt gespaard voor de drop. Daar blijft de tegenkleur zacht aan de buitenkant staan, om de twee tellen barst er bijna wit licht uit het
  midden, dat via de hoofdkleur weer wegzakt, en op het einde van een zin gaat de hele stage een tel lang open en dan ineens donker."""
import colorsys
import math
import random

import numpy as np

HOLD = 180.0            # zo lang (s) blijft een kleurwereld minstens staan als er op gehoor niets anders op een nieuw nummer wijst
FIGURES = {"calm": ("tide", "lone", "breath"), "groove": ("pairs", "halves", "wave", "heart", "wash"), "drop": ("burst", "halves", "pairs", "chase", "heart")}
BARS = {"calm": 8, "groove": 8, "drop": 4}


def shade(c, turn, light=0.0):
    """Dezelfde kleur, `turn` (delen van de kleurencirkel) opgeschoven en `light` naar wit."""
    h, s, v = colorsys.rgb_to_hsv(*[float(x) for x in c])
    return np.array(colorsys.hsv_to_rgb((h + turn) % 1, s * (1 - light), v))


def beside(c):
    """De buurkleur: een klein stukje verder op de kleurencirkel, altijd weg van groen. Geel zou anders gifgroen worden, een kleur die niet bij het nummer hoort."""
    h = colorsys.rgb_to_hsv(*[float(x) for x in c])[0]
    return shade(c, -0.07 if h < 1 / 3 else 0.07)


def world(pal, step):
    """Een kleurwereld uit de kleuren van het nummer: hoofdkleur, buurkleur, en een accent voor de hoogtepunten."""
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
        self.u = (np.arange(n) + 0.5) / n * 2 - 1 if n > 1 else np.zeros(1)            # van links (-1) naar rechts (1)
        self.mid = np.abs(self.u) / max(float(np.abs(self.u).max()), 1e-6)              # 0 in het midden, 1 aan de buitenkant
        self.mid = (self.mid - self.mid.min()) / max(float(np.ptp(self.mid)), 1e-6)
        self.odd = np.arange(n) % 2
        self.song, self.step, self.since, self.had = None, 0, None, 0       # welke wereld, sinds wanneer, en hoeveel drops ze al gehad heeft
        self.old = self.new = None                                            # van welke kleuren naar welke
        self.turn_t, self.part, self.block, self.name, self.last = -99.0, None, None, None, []
        self.v, self.near, self.was, self.t = np.zeros(n), np.zeros(n), None, None
        self.lev, self.pow = 0.4, 0.6

    # --- kleur -------------------------------------------------------------
    def colours(self, cue, pal, kind):
        """De drie kleuren van elke lamp, (n, 3, 3). Een nieuwe wereld loopt lamp per lamp binnen, vanuit het midden."""
        fresh = cue.song != self.song
        late = self.since is not None and cue.t - self.since > HOLD and self.had >= 2
        if self.new is None or fresh or late and kind == "calm" and self.kind != "calm":        # op gehoor: na twee drops is een nieuw rustig stuk meestal een nieuw nummer
            self.step = 0 if fresh or self.new is None else self.step + 1
            self.song, self.since, self.had = cue.song, cue.t, 0
            goal = world(pal, self.step)
            self.old, self.new, self.turn_t = goal if self.new is None else self.new, goal, cue.t
        elif self.step == 0 or cue.t - self.turn_t > 12:        # de hoes komt soms later binnen, of iemand kiest andere kleuren
            goal = world(pal, self.step)
            if np.abs(goal - self.new).max() > 0.08:
                self.old, self.new, self.turn_t = self.new, goal, cue.t
        x = (cue.t - self.turn_t) / 6.0
        k = np.clip(x * 2 - self.mid, 0, 1)[:, None, None]
        if x >= 1.5 or np.array_equal(self.old, self.new):
            return np.repeat(self.new[None], self.n, 0), np.ones(self.n)
        return np.where(k < 0.5, self.old[None], self.new[None]), 1 - 0.75 * (1 - np.abs(2 * k[:, 0, 0] - 1))        # halverwege dimt een lamp even: dan mengt er niets tot vuil licht

    # --- beelden: 0..1 per lamp, en welke kleur: 0 hoofdkleur, 1 buurkleur, 2 accent. self.pale: hoe ver een lamp naar wit gaat ---------
    def figure(self, name, x, deep):
        """x: tellen sinds het begin van de zin. deep: hoe diep het licht op de tel zakt."""
        n, u, mid, odd = self.n, self.u, self.mid, self.odd
        soft = lambda p: 0.5 + 0.5 * np.cos(2 * math.pi * p)             # een rustige golf, 1 op p = 0
        hit = lambda p, d=1.0: (1 - p % 1) ** (1.6 / d)                    # vol op de tel, daarna wegzakkend
        if name == "tide":                      # een golf die in 16 tellen van de ene kant naar de andere loopt
            return 0.12 + 0.88 * soft(x / 16 - (u + 1) / 2) ** 2, soft(x / 32 - (u + 1) / 2)
        if name == "lone":                      # een lichtpunt dat om de 8 tellen naar een andere lamp schuift
            a = x / 8
            i = lambda k: (int(k) * 3 + int(k) // max(n, 1)) % n if n > 3 else int(k) % n
            s = np.clip((a % 1 - 0.6) / 0.4, 0, 1)
            s = s * s * (3 - 2 * s)
            v = 0.06 + 0.2 * soft(x / 16 - (u + 1) / 2)                        # de andere ademen er zachtjes onder, zodat er nooit een lamp stilstaat
            v[i(a)] += 0.9 * (1 - s)
            v[i(a + 1)] += 0.9 * s
            return np.minimum(v, 1), np.full(n, 0.3)
        if name == "breath":                    # het midden ademt, de buitenkant volgt een halve golf later
            return 0.15 + 0.85 * soft(x / 16 - 0.5 * mid) ** 1.5, mid
        if name == "wash":                      # het beeld staat, met elke tel een lichte duw en een trage golf
            return 0.55 + 0.3 * soft(x / 16 - u / 2) + 0.15 * hit(x), 0.5 + 0.5 * np.sin(2 * math.pi * (x / 32 + u / 4))
        if name == "pairs":                     # om en om: de ene helft van de lampen slaat, de andere houdt vast
            mine = (int(x) + odd) % 2 == 0
            return np.where(mine, 1 - deep * (1 - hit(x)), (1 - deep) * 0.75), odd.astype(float)
        if name == "halves":                    # links en rechts, elk twee tellen
            mine = (u < 0) == (int(x / 2) % 2 == 0) if n > 1 else np.array([True])
            return np.where(mine, 1 - 0.8 * deep * (1 - hit(x)), (1 - deep) * 0.7), (u >= 0).astype(float)
        if name == "wave":                      # een golf vanuit het midden, elke twee tellen
            return (1 - deep) * 0.6 + (0.4 + 0.6 * deep) * soft(np.clip((x / 2 - 0.55 * mid) % 1, 0, 1)) ** 1.5, mid
        if name == "heart":                     # het midden slaat, de buitenkant staat stil in de buurkleur; elke vierde tel andersom
            core = mid < 0.5 if n > 2 else odd == 0
            mine = core if int(x) % 4 < 3 else ~core
            return np.where(mine, 1 - deep * (1 - hit(x)), 0.45 * (1 - 0.4 * deep)), np.where(core, 0.0, 1.0)
        if name == "burst":                     # drop: elke tel barst het licht vanuit het midden open
            p = (x / 2 - 0.12 * mid) % 1
            core = mid < 0.75 if n > 2 else odd == int(x / 2) % 2
            on = np.where(core, (1 - p) ** 2.4, 0.0)
            hold = np.where(core, 0.16, (0.34 + 0.4 * hit(x) * (int(x) % 2) * deep) * min(1.0, x % 16))       # de buitenkant geeft de tel ertussen
            self.pale = np.clip(1.6 * on - 0.6, 0, 1)
            return np.maximum(on, hold), np.where(on > 0.3, 0.0, 2.0)
        if name == "chase":                     # een lichtpunt met een staart jaagt in twee tellen heen, en in twee terug
            p = x / 2 % 2
            at = 2 * (p if p < 1 else 2 - p) - 1
            return 0.15 + 0.85 * np.exp(-((u - at) / max(0.42, 1.2 / n)) ** 2), (np.arange(n) % 3 == 0).astype(float)
        raise KeyError(name)

    def choose(self, cue, kind):
        opts = [f for f in FIGURES[kind] if f not in self.last[-2:]]
        if kind == "groove":                                 # een warme groove houdt meestal gewoon het beeld vast; in harde muziek slaan de groepen op de tel
            hard = cue.heat * cue.drive
            opts = [f for f in opts if f != "wash"] if hard > 0.65 else ["wash", "wave"] if hard < 0.4 else opts
            opts = [f for f in opts if [f] != self.last[-1:]] or opts
        if kind == "drop" and self.part != "drop":          # elke drop begint met een klap vanuit het midden
            opts = ["burst"]
        name = self.rng.choice(opts or list(FIGURES[kind]))
        self.last = (self.last + [name])[-3:]
        return name

    kind = None

    def light(self, cue, pal, s, first=0):
        """Het licht van dit moment, (n, 3) in 0..1. De opbouw zelf en de strobes van de drop doet de show; hier komt wat er onder en rond staat."""
        dt = 0.02 if self.t is None else float(np.clip(cue.t - self.t, 0, 0.1))
        self.t = cue.t
        gentle = cue.heat < 0.5
        kind = "drop" if cue.section == "drop" and not gentle else "calm" if cue.section in ("break", "stil") or gentle or cue.drive < 0.3 or not cue.pulse else "groove"
        cols, turn = self.colours(cue, pal, kind)
        block = (kind, (cue.beat // 4 - first) // BARS[kind])
        block_new = block != self.block
        if block_new:
            if kind == "drop" and self.part != "drop":
                self.had += 1
            self.name = self.choose(cue, kind)
            self.block, self.part, self.start = block, kind, 4 * (first + block[1] * BARS[kind])
        self.kind = kind
        self.lev += min(1.0, dt / 0.8) * (float(np.clip(cue.level, 0, 1)) - self.lev)
        self.pow += min(1.0, dt / 1.2) * (cue.power - self.pow)
        x = max(0.0, cue.beat - self.start + cue.phase)
        fast = s["flow"] if kind == "calm" else 1.0
        if kind == "calm" and gentle:                        # in rustige muziek bepaalt de tijd en niet het tempo hoe vlug de golf loopt
            fast *= float(np.clip(90 / max(cue.bpm, 40), 0.5, 1.2)) * (1 + 0.8 * cue.heat)
        deep = 0.0 if kind == "calm" else float(np.clip((0.25 + 0.65 * cue.drive * cue.heat) * (0.4 + 0.6 * s["beat"]), 0, 0.92))
        self.pale = np.zeros(self.n)
        v, near = self.figure(self.name, x * fast, deep)
        size = {"calm": 0.3 + 0.3 * self.pow + (0.3 * cue.force + 0.25 * cue.bloom * s["voice"] + 0.15 * cue.lift if gentle else 0.12 * cue.bloom),
                "groove": 0.5 + 0.25 * self.pow + 0.15 * cue.drive, "drop": 0.85 + 0.15 * self.pow}[kind]
        v = np.clip(v, 0, 1) * float(np.clip(size, 0, 1)) * turn
        if block_new:
            self.was = (self.v, self.near, cue.t) if kind != "drop" and len(self.v) == self.n else None
        if self.was is not None:                             # een nieuw beeld schuift over het vorige heen; enkel een drop slaat in
            k = min(1.0, (cue.t - self.was[2]) * cue.bpm / 60 / (6 if kind == "calm" else 2))
            k = k * k * (3 - 2 * k)
            v, near = self.was[0] * (1 - k) + v * k, self.was[1] * (1 - k) + near * k if kind == "calm" else near
            self.was = self.was if k < 1 else None
        self.v, self.near = v, near
        if kind == "calm":                                    # enkel in rustig licht vloeien buurkleuren in elkaar over; anders is een lamp van de ene kleur of van de andere
            near = 0.55 * np.clip(near, 0, 1)[:, None]
            c = cols[:, 0] * (1 - near) + cols[:, 1] * near
        else:
            c = cols[np.arange(self.n), np.clip(np.round(near), 0, 2).astype(int)]
        if kind == "drop" and self.n > 1 and x % 16 >= 14:    # het einde van de zin: vanuit het midden gaat alles een tel open, en dan is het even donker
            y = x % 16 - 14 - 0.5 * self.mid
            v = np.where(y < 0, 0.5 * v, np.clip(1 - y, 0, 1) ** 0.6 * size)
            c, self.pale = np.where((y >= 0)[:, None], cols[:, 0], c), np.where(y >= 0, np.clip(1 - y, 0, 1), 0.0)
        elif kind == "drop" and self.n > 1 and block[1] > 0 and x < 1:       # en na dat donker komt het licht weer van binnen naar buiten op
            v = v * np.clip(x / 0.2 - 2.5 * self.mid, 0, 1)
        w = (self.pale * 0.75 * s["white"] * (cue.heat >= 0.7))[:, None]        # wit hoort enkel bij dansmuziek
        return np.clip((c * (1 - w) + w) * v[:, None], 0, 1)
