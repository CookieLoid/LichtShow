"""De beweging: waar elke spot naartoe wijst. De pagina tekent dit, en in de stand High pulsen de echte lampen ermee mee (zie Show.moved).

Afgekeken van festivals: een bewegende spot heeft twee motoren, pan en tilt, die traag op gang komen, een topsnelheid hebben en remmen voor ze
er zijn. Een ontwerper laat ze zelden zomaar zwaaien. Hij kiest per muzikale zin een houding of een figuur, laat de ene spot net na de andere
vertrekken, laat elke verplaatsing op tel een aankomen, en zet alles ook geregeld gewoon stil:
- rustig stuk: een trage golf, en in stille muziek hangen ze geparkeerd;
- groove: om de 16 tellen iets anders, afgewisseld met een vaste waaier;
- hoe energieker de muziek, hoe meer elke spot zijn eigen weg gaat; hoe zweveriger, hoe meer ze samen als een geheel bewegen (zie apart en own);
- bijna elke figuur gebruikt beide motoren: enkel op en neer oogt al vlug saai. Ze zoeken elkaar op, kruisen, gaan weer uiteen of schrijven een acht;
- opbouw: alles schuift naar de dj toe, de bundels worden smaller, en de laatste tellen staat het stil. In het donker vlak voor de drop draaien
  de spots al ongezien naar hun vertrekpunt;
- drop: ze klappen vanuit het midden open over het publiek en blijven hangen; daarna komen de grotere figuren.

pan 0 = recht naar het publiek, 90 = naar rechts; tilt 0 = recht naar beneden, 90 = naar de horizon. De figuren blijven weg van recht naar
beneden: daar zou een kleine beweging van de bundel een halve draai van de beugel vragen."""
import math
import random

import numpy as np

from laserist import seed

# zoveel spots stuurt de app aan; een podium met meer of minder verdeelt ze, net als de lampen
HEADS = 8
TOP = np.array([[180.0], [150.0]])      # hoogste snelheid van pan en tilt (graden/s), zoals bij echte spots
PUSH = 500.0                            # hoogste versnelling (graden/s2)
# op een gewoon podium hangt de buitenste spot zo ver opzij, in keren zijn hoogte; de pagina rekent met de echte
# plaats
WIDE = 1.1
FIT = {"park": ("park",), "calm": ("tide", "mirror", "fan", "drift", "lean", "weave", "rest"),
        "warm": ("mirror", "drift", "wave", "lean", "weave", "eight", "roam", "rest"),
       "groove": ("rest", "wave", "mirror", "cancan", "circle", "cross", "bump", "peel", "scissor", "eight", "weave",
           "roam", "free"),
           "build": ("gather",), "rise": ("bloom",),
       "drop": ("split", "cancan", "whip", "peel", "rest", "cross", "scissor", "eight", "free", "roam", "bally")}
# tellen per figuur
PHRASE = {"park": 32, "calm": 32, "warm": 16, "groove": 16, "drop": 16, "build": 4096, "rise": 4096}
# zoveel tellen voor de nieuwe zin vertrekken ze, zodat ze op tel een aankomen
LEAD = {"calm": 6, "warm": 4, "groove": 2, "drop": 2}
TAU = 2 * math.pi
STILL = ("park", "gather", "ready", "open", "bloom")      # hier horen alle spots bij elkaar, wat er ook speelt


def ease(u):
    """0..1: zacht vertrekken en zacht aankomen."""
    return 0.5 - 0.5 * np.cos(math.pi * np.clip(u, 0, 1))


def beats_for(a, beats, bpm):
    """De kortste ronde (tellen) waarin een spot `a` graden heen en weer kan zwaaien, minstens `beats`: past het niet, dan duurt ze dubbel zo lang."""
    while True:
        w = TAU / (beats * 60 / bpm)
        if a * w <= 0.75 * TOP[1, 0] and a * w * w <= 0.75 * PUSH:
            return beats
        beats *= 2


def of(n, heads=HEADS):
    """Bij welke spot hoort elke lamp? Dezelfde verdeling als op het podium; hangen er meer spots aan een lamp, dan telt de middelste."""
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
        self.i, self.u = i, (i + 0.5) / n * 2 - 1            # plaats van links (-1) naar rechts (1)
        self.mid, self.odd = np.abs(self.u), 1 - 2 * (i % 2)
        self.pair = np.floor(np.abs(i - (n - 1) / 2)).astype(int)       # hoeveelste paar vanaf het midden
        self.far = np.maximum(self.pair.max(), 1)
        self.p = self.pose(0.0)                                 # waar ze nu wijzen
        # hoe snel ze draaien, en waar ze nu zouden moeten zijn
        self.v, self.r = np.zeros((2, n)), self.p.copy()
        self.lap, self.big = 32, 12.0                             # tellen per golf en hoe breed ze is, zie pace
        # breedte van de bundel, hoezeer alles op de dj mikt, hoe ver de opbouw is
        self.zoom, self.meet, self.near = 1.0, 0.0, 0.0
        self.t, self.x, self.key, self.song, self.sec = None, 0.0, None, None, None
        self.start, self.from_, self.dur, self.wait = self.p.copy(), 0.0, 1.0, np.zeros(n)
        self.last, self.used, self.loud, self.level, self.hard, self.quiet, self.still = [], {}, 0.5, 0.5, 0.5, False, False
        self.k, self.dir, self.size, self.base, self.alt = 1.0, 1, 1.0, 0.0, 0.5
        # hoezeer elke spot zijn eigen weg gaat, en wat elke spot daarvoor trok
        self.alone, self.lots = 0.0, np.random.default_rng(seed).random((6, n))
        self.top, self.ran, self.hits, self.speed = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)

    # --- wat hoort er bij dit moment -------------------------------------------
    def part(self, cue):
        # enkel als het echt stil is: een gewone break zwaait traag door
        if (cue.section == "stil"
                or self.quiet and self.level < (0.15 if cue.heat >= 0.5 else 0.22)
                and cue.section not in ("build", "drop") and not cue.run):
            return "park"
        if cue.heat < 0.5:                  # geen dansmuziek: alles blijft traag, en een refrein mag wat ruimer
            return ("rise" if cue.section == "build"
                    else "warm" if cue.power > 0.55 and self.hard > 0.4 or self.name_of("warm") and cue.power > 0.4
                    else "calm")
        if (cue.section == "drop"
                or cue.section == "groove" and cue.since_drop * cue.bpm < 60 * 47 and self.name_of("drop")
                and self.hard > 0.5):
            return "drop"                   # het stuk na de klap hoort nog bij de drop
        if cue.section == "build" or cue.run > 0.05:
            return "build"
        return "calm" if cue.section == "break" or self.hard < (0.3 if self.name_of("groove") else 0.42) else "groove"

    def pace(self, cue, part):
        """Hoeveel tellen een trage golf duurt, en hoe breed ze is. Buiten dansmuziek telt de klok en niet de tel: dan zwaaien de spots in vier tot zeven
        seconden heen en weer, even vlot als de lampen aanzwellen. In een breakdown en in stille muziek blijft het traag."""
        self.lap, self.big = {"calm": 32, "warm": 16}.get(part, 8), 12.0
        if cue.heat < 0.5 and part in ("calm", "warm"):
            soft = self.loud < 0.35
            want = (6.5 - 2.5 * min(1.0, cue.power)) * (1.8 if soft else 1) * cue.bpm / 60
            self.lap, self.big = min((4, 8, 16, 32, 64),
                    key=lambda b: abs(math.log(b / want))), 12.0 if soft else 18.0

    def name_of(self, part):
        return self.key is not None and self.key[0] == part

    def pick(self, cue, part, nr):
        """De figuur voor deze zin: vast per nummer, maar bij elke terugkeer anders, en nooit wat er net was."""
        r = random.Random(seed(cue, 100 * nr + self.seed) ^ 0x5F3759DF)
        self.dir, self.size, self.base, self.alt = r.choice((-1, 1)), r.uniform(0.8, 1.15), r.uniform(-4,
                5), r.random()
        self.lots = np.random.default_rng(r.getrandbits(32)).random((6, self.n))
        want = self.apart(cue)
        menu = [f for f in FIT[part] if f not in self.last[-2:]] or list(FIT[part])
        force = cue.heat * (0.4 + 0.6 * cue.drive)
        if part == "drop" and nr <= 0:
            return "open"                   # de eerste zin van een drop: openklappen en blijven hangen
        if want < 0.35:                     # zweverig of rustig: samen, niet elk apart
            menu = [f for f in menu if f not in ("roam", "free")] or menu
        if want < 0.2 and cue.air > 0.5:
            menu = [f for f in menu if f in ("tide", "mirror", "fan", "drift")] or menu
        if part == "groove" and force < 0.6:
            menu = [f for f in menu if f not in ("bump", "peel", "cancan", "scissor")] or menu
        if "bally" in menu and (nr < 2 or force < 0.75 or self.used.get("bally", 0) > 1):
            menu.remove("bally")            # de grootste beweging blijft zeldzaam
        if "rest" in menu and r.random() < (0.3 if part in ("groove", "drop") else 0.15):
            return "rest"                   # geregeld gewoon stil: dan valt de volgende beweging op
        menu = [f for f in menu if f != "rest"] or menu
        return min(menu,
                key=lambda f: self.used.get(f, 0) + 1.3 * r.random() - (1.2 * want if f in ("roam", "free") else 0))

    def apart(self, cue):
        """Hoezeer elke spot nu zijn eigen weg mag gaan, 0..1: energie trekt ze uiteen, lange zwevende klanken houden ze bij elkaar."""
        push = (0.55 * cue.drive + 0.45 * cue.power if cue.heat >= 0.5
                else 0.35 * cue.power + 0.9 * cue.heat + 0.25 * cue.drive)
        return float(np.clip((push - 0.32) / 0.38, 0, 1) * (1 - 0.85 * cue.air))

    def go(self, cue, x, beats, wait=0.0, only=None):
        """Vertrek vanaf waar ze nu zijn. Een grote verplaatsing duurt vanzelf langer dan een kleine."""
        self.start = self.p + self.v * np.abs(self.v) / (1.6 * PUSH)        # wie nog draait, remt eerst
        self.from_, self.wait = x, wait * np.ones(self.n)
        d, bps = np.abs(self.pose(x + beats) - self.start), cue.bpm / 60
        self.dur = max(beats, float(max((1.7 * d / TOP).max(), np.sqrt(5.4 * d / PUSH).max())) * bps)
        self.r = self.start.copy()

    # --- een beeld verder --------------------------------------------------------
    def step(self, cue, first=0, together=False):
        """Zet elke spot een beeld verder. Wat er ook gevraagd wordt, sneller dan de motoren gaat het nooit."""
        dt = float(np.clip(cue.t - self.t, 0, 0.1)) if self.t is not None else 0.0
        self.t = cue.t
        true = cue.beat + cue.phase
        jump = cue.song != self.song or abs(true - self.x) > 3
        # een bijgesteld tempo geeft geen schok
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
            part = "build"                  # na een valse top blijft alles staan waar het stond
        at = (cue.since_drop * cue.bpm / 60 if part == "drop" else x - 4 * first) + (LEAD.get(part, 0))
        nr = max(0, int(at // PHRASE[part]))
        fresh = self.key is None or self.key[0] != part
                # geen nieuwe figuur vlak voor een ander deel
        if self.key is None or jump or fresh and (part in ("build", "rise", "drop")
                or self.key[0] in ("build", "rise") or cue.section == "break" != self.sec or x - self.from_ > 8) \
                or not fresh and nr != self.key[1] and x - self.from_ > 8 and (cue.left is None
                    or cue.left > 4 + LEAD.get(part, 0)):
            if part == "build" and fresh:
                self.near = 0.0
            self.key, self.sec, name = (part, nr), cue.section, self.pick(cue, part, nr)
            if fresh or name != self.name or name != "park":
                self.name = name
                self.pace(cue, part)
                self.last, self.used[name] = (self.last + [name])[-4:], self.used.get(name, 0) + 1
                # bij een drop vertrekt het midden eerst; bij een wissel gaat het paar per paar of samen
                wait = (0.25 * self.pair if name == "open"
                        else 0.25 * (self.pair if self.alt < 0.5 else self.far - self.pair) * (self.alt < 0.8)
                        if part in ("groove", "drop") else 0.0)
                self.go(cue, x,
                        1.25 if name == "open"
                        else 8 if part in ("park", "build", "rise")
                        else 4 if fresh and part in ("calm", "warm") else LEAD.get(part, 4),
                        wait)
        part = self.key[0]
        # de opbouw: hoe ver alles al naar de dj wijst. Vlak voor de drop staat het stil, en in het donker draaien ze
        # al naar hun vertrekpunt
        dark = part == "build" and (cue.dark and (left is None or left < 4) or left is not None and left < 1)
        self.still = (part == "build"
                and (cue.dark or dark or cue.held is not None or left is not None and left < 2.5
                or cue.progress > 0.97))
        if part == "build" and not self.still:
            self.near = max(self.near, min(1.0, max(cue.progress, 0.3 * cue.run)))
        if dark and cue.held is None and self.name != "ready":
            self.name = "ready"
            self.go(cue, x, 1.0)
        elif self.name == "ready" and part == "build" and not dark:       # toch nog niet: terug naar de dj
            self.name = "gather"
            self.go(cue, x, 4)
        want = self.start + (self.pose(x) - self.start) * ease((x - self.from_ - self.wait) / self.dur)
        self.drive(want, dt)
        meet = float(ease((self.near - 0.3) / 0.55)) if self.name == "gather" else 0.0
        self.meet += float(np.clip(meet - self.meet, -1.6 * dt, 1.6 * dt))
        zoom = 1 - 0.5 * self.near if part == "build" else 1.12 if part == "drop" else 1.0
        self.zoom += float(np.clip((zoom - self.zoom) * (1 - math.exp(-dt / 0.3)), -1.2 * dt, 1.2 * dt))
        self.feel(dt)

    def drive(self, want, dt):
        """De twee motoren van elke spot: ze volgen hun doel, met een topsnelheid en een grens op hoe bruusk ze optrekken en remmen."""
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
        """Wat de lampen moeten voelen: hoe snel elke bundel door de zaal gaat, en wie er net voorbij zoeft of zijn keerpunt bereikt."""
        was = self.speed
        self.speed = np.hypot(self.v[0] * np.sin(np.radians(self.p[1])), self.v[1])
        self.top = np.maximum(self.top * math.exp(-dt / 2), self.speed)
        whip = (self.ran < 1) & (self.speed > 75) & (self.speed < was)          # op zijn snelst: hij zoeft voorbij
        turn = (self.top > 32) & (self.speed < 0.25 * self.top)
        self.hits = np.where(whip | turn & (self.ran < 1), np.clip(self.top / 110, 0.3, 1), 0.0)
        self.ran = np.where(turn, 0.0, np.where(whip, 1.0, self.ran))
        self.top = np.where(turn, 0.0, self.top)

    @property
    def aim(self):
        """Kort voor de pagina: bundelbreedte en mikken op de dj in procent, dan van elke spot pan en tilt in tienden van een graad."""
        return [round(100 * self.zoom), round(100 * self.meet), *np.round(self.p.T.ravel() * 10).astype(int).tolist()]

    def pose(self, x):
        """(2, n): waar de figuur van nu elke spot op tel x wil."""
        pan, tilt = getattr(self, "f_" + self.name)(x)
        out = np.stack((pan * np.ones(self.n), tilt * np.ones(self.n)))
        if self.name in STILL or self.name in ("roam", "free", "rest"):
            return out
        return (out
                + (0.55 if self.key[0] in ("groove", "drop") else 0.27) * self.alone * self.own(x)
                * np.array([[1.0], [0.6]]))

    def own(self, x):
        """De eigen beweging van elke spot, als afwijking van waar hij hoort: elk zijn richting, zijn ronde en zijn moment, maar wel op de tel."""
        a, b, q = 20.0, np.array([4, 6, 8, 8, 12, 16])[(self.lots[0] * 6).astype(int)] * (1
                if self.key[0] in ("groove", "drop") else 2), self.lots
        for i in range(self.n):
            b[i] = beats_for(1.6 * a, b[i], self.k)
        way = np.where(q[1] < 0.5, 1, -1)
        return np.stack((a * (0.7 + 0.6 * q[2]) * np.sin(TAU * (x / b * way + q[3])),
                0.6 * a * (0.6 + 0.6 * q[4]) * np.sin(TAU * (x / b * way + q[3] + 0.15 + 0.2 * q[5]))))

    # --- de figuren: (pan, tilt) van elke spot op tel x ---------------------------
    def wave(self, x, beats, a, phase):
        return a * np.sin(TAU * (x / beats_for(a, beats, self.k) * self.dir - phase))

    @staticmethod
    def hop(x, every, beats):
        """0, 1, 0, 1: van stand wisselen, telkens op tijd aangekomen op een veelvoud van `every` tellen."""
        n, u = (x + beats) // every, ((x + beats) % every) / beats
        return np.where(n % 2 == 0, 1 - ease(u), ease(u))

    def quick(self, a, beats):
        """Hoeveel tellen een sprong van `a` graden minstens duurt, gelijk welk tempo."""
        s = max(1.7 * a / TOP[1, 0], math.sqrt(5.6 * a / PUSH))
        return next(b for b in (beats, 1.5 * beats, 2 * beats, 4 * beats, 8 * beats) if b * 60 / self.k >= s)

    def f_park(self, x):
        return 12 * self.u, 16.0

    def f_rest(self, x):
        """Een vaste houding: een waaier, laag of over het publiek, of om en om."""
        if self.alt < 0.35:
            return 40 * self.u * self.size, 46 + self.base
        if self.alt < 0.7:
            return 24 * self.u * self.size, 30 + self.base
        return 26 * self.u, np.where(self.odd > 0, 22, 48) + self.base

    def f_tide(self, x):
        """Een trage golf die van spot naar spot loopt: elke bundel schrijft een ovaal op de vloer."""
        b, a, z = self.lap if self.key[0] in ("calm", "warm") else 16, self.big * self.size, self.i / self.n
        return 20 * self.u + self.wave(x, b, 1.3 * a, z + 0.25), 34 + self.base + self.wave(x, b, 0.8 * a, z)

    def f_mirror(self, x):
        """Links en rechts gespiegeld: de twee helften komen naar elkaar toe en gaan weer uiteen."""
        a, z = self.big * self.size, 0.25 * self.mid
        return 20 * self.u + np.sign(self.u) * self.wave(x, self.lap, 1.5 * a, z), 36 + self.base + self.wave(x,
                self.lap, 0.7 * a, z + 0.25)

    def f_fan(self, x):
        """Een waaier die traag open- en dichtgaat."""
        z = 0.5 - 0.5 * math.cos(TAU * x / self.lap)
        return self.u * (12 + 30 * z * self.size), 28 + self.base + 14 * z

    def f_drift(self, x):
        """Evenwijdige bundels die samen traag over de zaal schuiven."""
        z = TAU * x / min(32, 2 * self.lap) * self.dir - 0.4 * self.u
        return 8 * self.u + 20 * self.size * np.sin(z), 36 + self.base + 7 * np.cos(z)

    def f_wave(self, x):
        b, z = 8 if self.name_of("groove") else min(16, self.lap), self.i / self.n
        return 22 * self.u + self.wave(x, b, 16 * self.size, z + 0.25), 36 + self.base + self.wave(x, b,
                12 * self.size, z)

    def f_lean(self, x):
        """Buren zoeken elkaar op: twee aan twee buigen ze naar elkaar toe tot de bundels raken, en weer weg."""
        b, z = self.lap, 0.5 * (self.i // 2 % 2)
        return 22 * self.u + self.odd * self.wave(x, b, 1.4 * self.big * self.size, z), 36 + self.base + self.wave(x,
                b, 0.5 * self.big, z + 0.25)

    def f_weave(self, x):
        """Vlechten: de even spots schuiven naar de ene kant, de oneven naar de andere, zodat de bundels elkaar telkens kruisen."""
        b = self.lap if self.key[0] in ("calm", "warm") else 8
        return 10 * self.u + self.odd * self.wave(x, b, 26 * self.size, 0.12 * self.mid), 38 + self.base + self.wave(
                x,
                b, 6, self.i / self.n)

    def f_eight(self, x):
        """Een liggende acht, de helften gespiegeld."""
        a, b = 24 * self.size, 8 if self.name_of("groove") or self.name_of("drop") else 2 * self.lap
        b = max(beats_for(a, b, self.k), 2 * beats_for(9, b / 2, self.k))
        z = TAU * (x / b * self.dir - 0.4 * self.mid)
        return 16 * self.u + a * np.sin(z) * np.sign(self.u), 40 + self.base + 9 * np.sin(2 * z)

    def f_roam(self, x):
        """Elke spot zwerft zijn eigen weg over de zaal."""
        d = (1.15 if self.key[0] in ("groove", "drop") else 1.05) * self.own(x)
        return 18 * self.u + d[0], 38 + self.base + 0.9 * d[1]

    def f_free(self, x):
        """Elke spot springt op zijn eigen tel naar een nieuwe plek en blijft daar even staan: nooit twee keer hetzelfde beeld."""
        pan, tilt = np.zeros(self.n), np.zeros(self.n)
        for i in range(self.n):
            every = (4, 4, 8)[int(3 * self.lots[0, i])]
            beats = min(self.quick(46, 2), every)
            z = x - int(4 * self.lots[1, i]) + beats
            k, u = int(z // every), float(ease((z % every) / beats))
            # verspreid, zonder herhaling
            spot = lambda j: ((self.lots[2, i] + 0.618034 * j) % 1, (self.lots[3, i] + 0.754878 * j) % 1)
            (p0, t0), (p1, t1) = spot(k - 1), spot(k)
            pan[i], tilt[i] = 46 * (p0 + (p1 - p0) * u) - 23, 24 + 26 * (t0 + (t1 - t0) * u)
        return 14 * self.u + pan, tilt + self.base

    def f_scissor(self, x):
        """Scharen: op tel klappen de buren door elkaar heen en blijven even staan, de buitenste paren net na de middelste."""
        a, beats = 20 * self.size, 4 if self.name_of("drop") else 8
        k = self.hop(x - 0.25 * self.pair, beats, self.quick(2 * a, 1.5))
        return 16 * self.u + self.odd * a * (1 - 2 * k), 38 + self.base + 8 * k

    def f_cancan(self, x):
        """De even en oneven spots gaan om de beurt op en neer, terwijl de waaier over twee keer zoveel tellen open- en dichtgaat."""
        big = 18 if self.name_of("drop") else 14
        return self.u * (22 + 10 * self.alt + self.wave(x, 16, 16, 0)), 36 + self.base + self.wave(x, 4,
                big * self.size, 0.5 * (self.odd > 0))

    def f_circle(self, x):
        """Cirkels, de ene spot net na de andere."""
        a = 13 * self.size
        z = TAU * (x / beats_for(1.4 * a, 8, self.k) * self.dir - self.i / self.n)
        return 14 * self.u + 1.4 * a * np.sin(z), 43 + a * np.cos(z)

    def f_cross(self, x):
        """Om de acht tellen kruisen de bundels, of net niet meer."""
        a = 28 * self.size
        k = self.hop(x - 0.25 * self.pair, 8, self.quick(2 * a, 2))
        return a * self.u * (1 - 2 * k), 34 + self.base + 8 * k

    def f_bump(self, x):
        """Een korte tik naar het publiek en weer blijven staan: links op de ene halve maat, rechts op de andere."""
        side = np.where((self.u < 0) == (self.dir > 0), 0, 2) if self.alt < 0.6 else np.where(self.odd > 0, 0, 2)
        k = self.hop(x - side, 4, self.quick(18, 1))
        return self.u * (34 * self.size - 18 * k), 28 + self.base + 14 * k

    def f_peel(self, x):
        """De ene spot vertrekt een halve tel na de andere, over het publiek en in de volgende twee maten weer terug."""
        late = ((self.i if self.dir > 0 else self.n - 1 - self.i) * 4 / self.n if self.alt < 0.6
                else self.pair * 4 / (self.far + 1))
        k = self.hop(x - late, 8, self.quick(30, 2))
        return 8 * self.u + 26 * (self.u if self.alt < 0.6 else -self.u) * self.size * k, 18 + self.base + 30 * k

    def f_open(self, x):
        """Vanaf de dj over het publiek: het midden eerst, en dan blijven hangen."""
        return self.u * (-26 if self.alt < 0.5 else 44) * self.size, 54.0

    def f_ready(self, x):
        """In het donker al klaar voor de drop: de beugel staat goed, de bundel nog laag."""
        return self.u * (-26 if self.alt < 0.5 else 44) * self.size, 26.0

    def f_split(self, x):
        """De ene helft op het podium, de andere over het publiek; om de acht tellen wisselen ze."""
        k = self.hop(x - 4 * (self.odd > 0), 8, self.quick(32, 2))
        return self.u * (32 + 8 * self.alt - 30 * k), 17 + self.base + 32 * k

    def f_whip(self, x):
        """Alle bundels evenwijdig opzij, om de maat, net na elkaar."""
        a = 22 * self.size
        k = self.hop(x - 0.5 * (self.i if self.dir > 0 else self.n - 1 - self.i) / self.n, 4, self.quick(2 * a, 1.5))
        return 10 * self.u + a * (1 - 2 * k), 46.0

    def f_bally(self, x):
        """De grote molen: de ene helft draait linksom, de andere rechtsom."""
        z = TAU * (x / beats_for(26, 8, self.k) - self.pair / self.n)
        return 22 * self.u + 26 * np.sin(z) * np.sign(self.u), 42 + 13 * np.cos(z)

    def f_gather(self, x):
        """De opbouw: een open waaier die traag naar de dj toe schuift, met een golf die kleiner wordt."""
        k = float(ease((self.near - 0.3) / 0.55))
        # zo ver opzij staat de dj, gezien vanaf deze spot, en iets voor hem op de vloer
        side = -WIDE * self.u
        pan, tilt = np.degrees(np.arctan2(side, 0.45)), np.degrees(np.arctan(np.hypot(side, 0.45)))
        fan = 34 * self.u * (1 - 0.6 * min(1.0, self.near / 0.5)), 38 + self.wave(x, 8, 10 * (1 - k), self.i / self.n)
        return fan[0] * (1 - k) + pan * k, fan[1] * (1 - k) + tilt * k

    def f_bloom(self, x):
        """Rustige muziek die groeit: de waaier gaat traag open, zonder tel."""
        k = min(1.0, max(self.near, 0.0))
        return self.u * (14 + 30 * k), 26 + 22 * k + self.wave(x, 16, 6, self.i / self.n)
