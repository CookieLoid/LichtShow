"""Lasers: de regie van twee rijen lasers, op de rand van het podium en aan de truss. Alleen in de stand High.

Afgekeken van echte shows, beeld per beeld gemeten:
- in de opbouw hebben de lasers de leiding: dichte waaiers vanaf de vloer die hun houding vasthouden en traag verschuiven, terwijl er op de
  noten telkens andere oplichten. Op het einde komt de bovenste rij erbij, en op het einde van een blok valt alles even zwart;
- in een break staan er brede waaiers of dunne vlakken in de rook, bijna stil;
- vlak voor de drop gaat alles uit, en de drop zelf is voor de gewone lampen.
Wanneer ze meedoen en met welke figuur, beslist laserist.py; dit bestand laat de figuren bewegen op de muziek.
De lampen in de kamer doen mee: hebben de lasers de leiding, dan rolt hetzelfde beeld door de kamer, nooit alle lampen tegelijk."""
import math
import random

import numpy as np

from laserist import Laserist, seed

SIDE = 5                                    # lasers per rij
N = 2 * SIDE
# plaats van elke laser, van links naar rechts; aan de truss hangen ze tussen de spots
U = np.r_[np.linspace(-1, 1, SIDE), -1, -2 / 3, 0, 2 / 3, 1]
TOP = np.repeat([0.0, 1.0], SIDE)           # 0 = op de vloer, 1 = aan de truss
ODD = np.tile(np.arange(SIDE) % 2, 2)
RANK = np.tile(np.arange(SIDE), 2)           # de hoeveelste laser van zijn rij
# figuren die uit zichzelf al op elke noot wisselen
NOTES = ("wall", "chase", "blinds", "star", "fingers", "lattice", "bounce")
BOTH = ("burst", "lattice", "bounce", "stairs")   # figuren die zelf kiezen welke rij brandt
MID = np.abs(U)
TAU = 2 * math.pi
# breedste waaier: 60 graden, wat een scanner echt haalt. Nog breder is het werk van een paar lasers naast elkaar
WIDE = 0.35
GLIDE = math.radians(45)                     # sneller dan dit (per seconde) verschuift een brandende straal nooit

def pure(c):
    """Laserlicht is altijd vol en zuiver van kleur."""
    c = np.asarray(c, float)
    c = c - 0.9 * c.min()
    return c / max(c.max(), 1e-3)


def notes(P, bpm):
    """De 16e noten waarop de lasers van houding wisselen: die van de melodie als er een duidelijk loopje klinkt, anders elke halve tel."""
    m = P[:, 2] + 0.4 * P[:, 3] + 0.3 * P[:, 1]
    near = np.maximum(np.r_[0, m[:-1]], np.r_[m[1:], 0])
    on = [int(i) for i in np.flatnonzero((m >= near) & (m > 0.55 * max(float(m.max()), 0.4)))]
    least = 2 if bpm < 158 else 4           # sneller dan een keer heen en weer per tel volgt het oog niet
    out = []
    for i in on:
        if not out or i - out[-1] >= least:
            out.append(i)
    off = sum(i % 4 != 0 for i in out)
    return out if 4 <= len(out) <= 8 and off >= 2 else list(range(0, 16, least))


class Lasers:
    def __init__(self):
        self.lead, self.level, self.name, self.t, self.last = 0.0, 0.0, "", 0.0, None
        self.bars, self.block, self.pick, self.x0, self.kind = {}, None, None, None, "wall"
        self.a = self.w = self.g = self.d = np.zeros(N)
        self.was = None                          # waar de stralen in het vorige beeld stonden, en welke er brandden
        self.start, self.dir, self.two, self.high, self.tint = 0.0, 1, False, False, 0.0
        self.colour, self.rnd, self.mind = np.zeros((2, 3)), random.Random(1), Laserist()

    # --- de muziek -----------------------------------------------------------
    def swing(self, cue, x):
        """-1..1: de houding van dit moment. Op elke noot staat ze volledig links of rechts; ook hoeveelste noot, en hoe lang geleden."""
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
        # een lange noot wordt aangehouden; de volgende houding is er precies op tijd
        move = min(nxt[1] - h, 0.75)
        u = min(1.0, max(0.0, (x - (nxt[1] - move)) / max(move, 0.05)))
        p = 1 - 2 * (k % 2)
        return p * math.cos(math.pi * u), k, x - h

    # --- de regie --------------------------------------------------------------
    def choose(self, cue, x, first):
        return self.mind.decide(cue, x, first)

    def step(self, cue, pal, s, first):
        """Een beeld verder. Geeft wat de pagina moet tekenen, of None als er geen lasers branden."""
        t, x = cue.t, cue.beat + cue.phase
        dt, self.t = float(np.clip(t - self.t, 0, 0.1)), t
        if cue.song != self.last or self.x0 is not None and not -0.6 < x - self.x0 < 4:
            self.bars, self.last = {}, cue.song        # ander nummer of een sprong: de noten opnieuw lezen
        self.x0 = x
        want = self.choose(cue, x, first)
        if cue.boom and cue.boom[1] < 0.5 and cue.section == "break" and cue.heat >= 0.5:
            # een losse zware klap in een rustig stuk
            want = ("burst", 0.9 * cue.boom[2] * math.exp(-cue.boom[1] / 0.18), 0.0, 1)
        level, lead = (want[1], want[2]) if want else (0.0, 0.0)
        soft = cue.section == "break" and not cue.run or cue.heat < 0.5
        if want:
            new = (cue.section, want[3], want[0])
            # een andere figuur begint altijd vanuit het donker, zodat geen enkele straal zichtbaar verspringt
            if new != self.block and self.level > 0.03:
                if soft and want[0] != "burst" != self.kind:
                    # in een rustig stuk dooft de vorige eerst traag uit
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
        r = lambda v, k=100: np.round(np.asarray(v) * k).astype(int).tolist()
        rgb = r(np.clip(self.colour, 0, 1), 255)
        return [round(100 * self.level), round(100 * self.lead), self.lines, round(100 * self.round),
                round(100 * self.sheet),
                round(100 * self.grad), round(100 * (self.flow % 1 if self.grad >= 0.1 else 0.5 * self.pair)),
                    *rgb[0], *rgb[1], *r(self.a), *r(self.w), *r(np.clip(self.g, 0, 1)), *r(np.clip(self.d, 0, 0.95))]

    # --- de figuren --------------------------------------------------------------
    def draw(self, cue, x, first):
        """Vult voor elke laser: hoe ver hij opzij wijst (a) en over het publiek (d), hoe breed zijn waaier is (w) en hoe fel hij brandt (g).

        Alles moet in het echt kunnen, zoals op de beelden van echte shows: een laser maakt een waaier, een bundel, een vlak of een holle
        kegel van dunne rechte stralen, en houdt zijn houding vast of glijdt traag naar de volgende. De muziek zit in het licht: op elke noot
        brandt een andere laser, want een straal kan wel in een oogwenk aan of uit."""
        sw, k, age = self.swing(cue, x)
        # een roffel: het licht volgt dan elke slag, de figuur zelf blijft
        roll = cue.hit and cue.section == "groove" and cue.heat >= 0.5 and cue.hit[1] < 0.3
        if roll:
            k, age = int(cue.hit[0]), 2 * cue.hit[1]
        # y = tellen sinds deze figuur begon
        self.sw, self.k, self.age, self.x, self.y = sw, k, age, x, x - self.start
        late = cue.section == "build" and cue.progress > 0.6
        self.pose = self.glide(x, 4)
        self.hit = 0.55 + 0.45 * math.exp(-2.2 * age)
        self.lines, self.round, self.sheet, self.flow, self.pair = 10, 0.0, 0.0, x / 32 + self.tint, 0.0
        # een waaier heeft een kleur, of twee delen die traag opschuiven
        self.grad = 1.0 if self.two else 0.0
        self.w, self.g, self.d = np.full(N, 0.12), np.ones(N), np.full(N, 0.45)
        getattr(self, "f_" + self.kind)(cue, x - 4 * first)
        if roll and self.kind not in NOTES:
            self.g = self.g * np.where(ODD == k % 2, 1.0, 0.35)
        # meestal vanaf de vloer, soms vanaf de truss, en enkel op het einde van een opbouw allebei
        if self.kind not in BOTH:
            self.g = self.g * (1.0 if late and x % 16 >= 8 else TOP if self.high else 1 - TOP)
        self.w = np.minimum(self.w, WIDE)
        lit = self.g > 0.03
        rows = [lit & (TOP == r) for r in (0, 1)]
        # twee rijen brede waaiers door elkaar worden een net: de tweede rij maakt er smalle bundels van
        if not self.round and all((self.w[r] > 0.11).any() for r in rows):
            r = TOP == (0 if self.high else 1)
            self.w = np.where(r, np.minimum(self.w, 0.05), self.w)

    def slow(self, dt):
        """Wat brandt, glijdt altijd traag naar zijn nieuwe richting, ook bij een vlug tempo. Een donkere laser mag wel meteen verspringen."""
        if self.was is not None and 0 < dt < 0.1:
            a, d, w, lit = self.was
            lit = lit & (self.g * self.level > 0.02)
            move = np.stack((self.a - a, self.d - d)) * 1.3
            k = np.minimum(1, GLIDE * dt / np.maximum(np.hypot(*move), 1e-9))
            self.a, self.d = np.where(lit, a + move[0] / 1.3 * k, self.a), np.where(lit, d + move[1] / 1.3 * k,
                    self.d)
            self.w = np.where(lit, w + np.clip(self.w - w, -GLIDE * dt / 1.5, GLIDE * dt / 1.5), self.w)
        self.was = self.a.copy(), self.d.copy(), self.w.copy(), self.g * self.level > 0.02

    @staticmethod
    def glide(x, beats):
        """-1..1: van de ene houding traag naar de andere, en dan even stil."""
        n, u = int(x // beats), min(1.0, x % beats / (0.6 * beats))
        return (1 - 2 * (n % 2)) * (2 * u * u * (3 - 2 * u) - 1)

    @staticmethod
    def ease(u):
        """0..1 met een zacht begin en einde."""
        u = np.clip(u, 0, 1)
        return u * u * (3 - 2 * u)

    @property
    def rank(self):
        """De volgorde van de lasers in hun rij, vanaf de kant waar deze figuur begint."""
        return RANK if self.dir > 0 else SIDE - 1 - RANK

    def f_wall(self, cue, at):
        """Vijf dichte waaiers naast elkaar die samen traag hellen; op elke noot nemen de even en de oneven het van elkaar over."""
        b, q = at % 8, max(cue.progress, 0.35)
        self.a, self.w, self.lines = 0.2 * U + 0.13 * self.pose * self.dir, np.full(N, 0.13 + 0.09 * q), 12
        self.d = np.full(N, 0.42 + 0.12 * self.glide(self.x + 2, 8))
        self.g = np.where(ODD == self.k % 2, self.hit, 0.3)
        self.grad, self.pair = 0.0, float(at % 16 >= 8)        # na acht tellen de andere kleur
        if b >= 7.5 and cue.section == "build":
            self.g = self.g * 0.0                               # een halve tel zwart voor het volgende blok

    def f_scissor(self, cue, at):
        """Smalle bundels die twee aan twee traag over elkaar schuiven."""
        self.a, self.w, self.lines = (1 - 2 * ODD) * 0.2 * self.pose + 0.1 * U, np.full(N, 0.06), 6
        self.g = np.full(N, self.hit)

    def f_snake(self, cue, at):
        """Een trage golf die van laser naar laser door de rij loopt."""
        z = TAU * (self.x / 12 * self.dir - 0.3 * U)
        self.a, self.w, self.lines = 0.26 * np.sin(z), np.full(N, 0.09), 8
        self.d = 0.45 + 0.16 * np.cos(z)
        self.g = np.full(N, 0.7 + 0.3 * self.hit)

    def f_chase(self, cue, at):
        """De waaiers staan stil; op elke noot licht de volgende op, vanuit het midden of van links naar rechts."""
        i = self.k % SIDE if self.dir > 0 else self.k % (SIDE // 2 + 1)
        d = ((i - np.arange(SIDE)) % SIDE if self.dir > 0
                else (i - np.abs(np.arange(SIDE) - SIDE // 2)) % (SIDE // 2 + 1))
        g = np.exp(-(d + 1.6 * self.age) / 0.9)
        self.a, self.g, self.w, self.lines = 0.3 * U, np.r_[g, g[::-1]], np.full(N, 0.24), 13

    def f_blinds(self, cue, at):
        """Rechte bundels over het publiek: even en oneven branden om de beurt."""
        on = np.where((ODD + self.k) % 2 == 0, 1.0, 0.0)
        self.a, self.w, self.lines, self.g = 0.14 * U, np.full(N, 0.04), 4, on * self.hit
        self.d = np.full(N, 0.5 + 0.08 * self.pose)

    def f_breathe(self, cue, at):
        """Dunne vlakken in de rook die traag open- en dichtgaan: in een aanloop steeds breder."""
        u = max(cue.run, cue.progress, 0.35 if cue.section == "break" else 0.7)
        self.z = 0.5 - 0.5 * math.cos(TAU * self.x / (4 if u > 0.6 else 8))
        self.a, self.w = 0.42 * U * (0.6 + 0.4 * u), np.full(N, 0.05 + (0.1 + 0.2 * u) * self.z)
        self.g = np.clip(u * 6 - 3.2 * MID, 0, 1)       # laser na laser erbij
        self.lines, self.sheet = 12, 0.85
        self.d = np.full(N, 0.4 + 0.12 * self.z)

    def f_sky(self, cue, at):
        """Drie waaiers van dunne stralen naast elkaar, samen een brede hemel boven het publiek, die heel traag draaien."""
        self.a, self.w, self.lines = 0.3 * (RANK - 2) + 0.06 * np.sin(TAU * self.x / 32 + 3 * U), np.full(N, 0.35), 9
        self.g = 1.0 * np.isin(RANK, (1, 2, 3))
        self.d = 0.48 + 0.06 * np.sin(TAU * self.x / 32 + 1.5 * (RANK - 2))

    def f_star(self, cue, at):
        """Een grote waaier uit het midden, met twee smallere aan de zijkant die naar buiten wijzen."""
        mid = MID < 0.1
        self.a, self.w, self.lines = 0.42 * U + 0.05 * self.pose, np.where(mid, 0.35, 0.24), 13
        self.g = np.where(mid | (MID > 0.9), np.where(mid == (self.k % 2 == 0), self.hit, 0.45), 0.0)

    def f_cross(self, cue, at):
        """Alle stralen wijzen naar een punt boven het publiek, dat om de acht tellen traag verschuift."""
        n = int(self.x // 8)
        old, r = (random.Random(q * 7 + seed(cue, 3)) for q in (n - 1, n))
        u = min(1.0, self.x % 8 / 7)
        u = u * u * (3 - 2 * u)
        fx, fy, fz = (old.uniform(-0.45, 0.45) * (1 - u) + r.uniform(-0.45, 0.45) * u for _ in range(3))
        h = np.where(TOP > 0, 0.62 - 0.25 * fy, 0.62 + 0.25 * fy)
        self.a, self.w, self.lines = np.arctan((fx - U) / h) / 1.3, np.full(N, 0.02), 3
        self.d = np.arctan((1.0 + 0.5 * fz) / np.hypot(fx - U, h)) / 1.3
        self.g = np.full(N, self.hit)

    def f_cone(self, cue, at):
        """Holle kegels die traag draaien: naar het publiek gericht wordt dat een tunnel."""
        self.round, self.lines = 1.0, 22
        self.w = np.full(N, 0.22 + 0.05 * math.sin(TAU * self.x / 16))
        self.a, self.flow = 0.16 * self.pose * U, self.x / 16 * self.dir
        self.g = np.where(np.isin(np.arange(N), (1, 3, SIDE + 1, SIDE + 3)), 0.75 + 0.25 * self.hit, 0.0)
        self.d, self.grad = np.full(N, 0.62), 0.0

    def f_fingers(self, cue, at):
        """Bundels met een vaste richting: op elke slag brandt een ander paar, links en rechts gelijk."""
        k, age = self.k, self.age
        on = random.Random(k * 31 + seed(cue, 5)).sample(range(SIDE // 2 + 1), 1 + k % 2)
        self.a, self.w, self.lines = np.where(ODD > 0, -0.12, 0.34) * np.sign(U) * np.maximum(MID, 0.5), np.full(N,
                0.05), 5
        self.g = np.isin(np.round(MID * (SIDE // 2)).astype(int), on) * (0.3 + 0.7 * math.exp(-2.5 * age))

    def f_sweep(self, cue, at):
        """Evenwijdige bundels die in twee maten samen over de hele zaal vegen."""
        u = (self.x / 8) % 2
        self.a = np.full(N, 0.42 * self.dir * math.cos(math.pi * u))
        self.w, self.lines, self.d = np.full(N, 0.07), 7, np.full(N, 0.42 + 0.16 * math.sin(math.pi * u) ** 2)

    def f_liquid(self, cue, at):
        """Twee brede vlakken in de rook die als een wateroppervlak boven het publiek op en neer deinen."""
        z = TAU * self.y / 32
        self.a, self.w, self.lines, self.sheet = (0.22
                + 0.06 * np.sin(z)) * np.sign(U), 0.32 + 0.03 * np.sin(z + 2 * U), 21, 1.0
        self.g, self.d, self.grad = 1.0 * np.isin(RANK, (1, 3)), 0.72 + 0.14 * np.sin(z + 1.6 * U), 0.6

    def f_arc(self, cue, at):
        """Een enkele straal die in vier maten een grote boog door de zaal schrijft."""
        z = TAU * self.y / 16
        self.a, self.w, self.lines, self.grad = np.full(N, 0.46 * self.dir * math.sin(z)), np.zeros(N), 1, 0.0
        self.d, self.g = np.full(N, 0.42 - 0.26 * math.cos(z)), 1.0 * (RANK == SIDE // 2)

    def f_pendulum(self, cue, at):
        """Slingers: elke straal zwaait op zijn eigen tempo. Ze vertrekken samen, lopen uiteen, en vinden elkaar terug."""
        self.a, self.w, self.lines = 0.3 * np.cos(TAU * self.y / 64 * (3 + 0.5 * self.rank)) * self.dir, np.full(N,
                0.012), 2
        self.d, self.g = np.full(N, 0.3), np.full(N, 0.7 + 0.3 * self.hit)

    def f_tunnel(self, cue, at):
        """Een grote holle kegel uit het midden die traag in- en uitademt."""
        self.round, self.lines, self.flow, self.grad = 1.0, 30, self.y / 24 * self.dir, 0.0
        self.w, self.a = np.full(N, 0.24 - 0.13 * math.cos(TAU * self.y / 16)), np.full(N,
                0.1 * math.sin(TAU * self.y / 32))
        self.d, self.g = np.full(N, 0.58), 1.0 * (RANK == SIDE // 2)

    def f_gate(self, cue, at):
        """Een poort: links en rechts staan gekruist voor het podium, zwaaien in twee maten open en gaan weer dicht."""
        self.a = -np.sign(U) * (0.3 + 0.04 * MID) * math.cos(TAU * self.y / 16)
        self.w, self.lines, self.d = np.where(MID < 0.1, 0.02, 0.05), 5, np.full(N, 0.34)
        self.g = np.where(MID < 0.1, 0.5, 0.6 + 0.4 * self.hit)

    def f_domino(self, cue, at):
        """Rechte bundels die een voor een omvallen, van de ene kant van de zaal naar de andere, en daarna weer terug."""
        n, u = self.y // 16, self.ease((self.y % 16 - 2 * self.rank) / 6)
        self.a, self.w, self.lines = 0.3 * self.dir * (1 - 2 * (n % 2)) * (1 - 2 * u), np.full(N, 0.03), 4
        self.d, self.g = np.full(N, 0.36), 0.45 + 0.55 * np.sin(math.pi * u) ** 2

    def f_stairs(self, cue, at):
        """Een trap: om de twee tellen landt er vanaf de truss een bundel een trede verder in de zaal, en de eerste verdwijnt weer."""
        t = self.y % 16 - 2 * self.rank
        self.a, self.w, self.lines = np.zeros(N), np.full(N, 0.045), 5
        self.d = 0.06 + 0.17 * self.rank + 0.02 * math.sin(TAU * self.y / 16)
        self.g = TOP * np.where((t >= 0) & (t < 8), 0.6 + 0.4 * np.exp(-0.8 * np.maximum(t, 0)), 0.0)

    def f_comb(self, cue, at):
        """Kammen van licht waarvan om de vier tellen de helft van de tanden wegvalt; in een opbouw komen ze er net bij."""
        i = int(self.y % 16 // 4)
        self.lines = (17, 9, 5, 3)[3 - i if cue.section == "build" else i]
        self.a, self.w, self.grad = -0.2 * U + 0.05 * math.sin(TAU * self.y / 32), np.full(N, 0.35), 0.0
        self.d, self.g = np.full(N, 0.4 + 0.08 * math.sin(TAU * self.y / 16)), np.where(np.isin(RANK, (0, 4)),
                0.7 + 0.3 * self.hit, 0.0)

    def f_lattice(self, cue, at):
        """Een traliewerk: de rij op de vloer en die aan de truss staan schuin tegen elkaar in, en schuiven traag."""
        self.a, self.w, self.lines = np.full(N, self.dir * (0.3 + 0.1 * math.sin(TAU * self.y / 16))), np.full(N,
                0.045), 3
        self.d, self.g = np.full(N, 0.12), np.where(TOP == self.k % 2, self.hit, 0.5)

    def f_unfold(self, cue, at):
        """Gestapelde waaiers die een voor een openvouwen, elk rond zijn eigen rechte rand, en samen weer dichtgaan."""
        y = self.y % 16
        o = self.ease((y - 1.4 * self.rank) / 4) - self.ease((y - 11.8) / 4)
        self.w, self.lines, self.d = 0.02 + 0.24 * o, 10, 0.28 + 0.09 * self.rank
        self.a, self.g = self.dir * (1.5 * self.w - 0.42) / 1.3, 0.5 + 0.5 * o

    def f_snap(self, cue, at):
        """Elke maat springen de waaiers open, bevriezen, en vallen een halve tel weg voor de volgende."""
        t = (self.y + 0.5) % 4 - 0.5
        u, out = float(self.ease(t / 2.5)), int((self.y + 0.5) // 4) % 2 == 0
        self.a, self.w, self.lines = 0.3 * U * (u if out else -u), np.full(N, 0.03 + 0.2 * u), 9
        self.g = np.full(N, 0.45 + 0.55 * math.exp(-1.1 * t) if t >= 0 else 0.0)

    def f_bounce(self, cue, at):
        """Kaatsen: op elke noot een enkele bundel, om de beurt vanaf de vloer en vanaf de truss, zodat het licht zigzaggend door de zaal loopt."""
        self.a, self.w, self.lines = np.full(N, 0.24 * self.dir), np.full(N, 0.02), 3
        self.d, self.g = np.full(N, 0.24), (self.rank == self.k % SIDE) * (TOP == self.k % 2) * self.hit

    def f_burst(self, cue, at):
        self.a, self.w, self.lines, self.d = 0.3 * U, np.full(N, 0.28), 12, np.full(N, 0.5)
        self.g = 1 - TOP

    # --- de lampen in de kamer -----------------------------------------------------
    def light(self, n):
        """Hetzelfde beeld voor n lampen: (n, 3), 0..1. Ongeveer de helft brandt, de rest is donker."""
        u = np.linspace(-1, 1, n) if n > 1 else np.zeros(1)
        i, kind = np.arange(n), self.kind
        out = np.abs(u) if n > 2 else i          # van het midden naar buiten; twee lampen wisselen elkaar af
        m = min(n, 8)
        j = i * m // n                            # met veel lampen lopen ze in groepjes door de kamer
        # raak op de noot, op het moment dat de lasers hun houding bereiken, en dan uitdoven
        hit = 0.2 + 0.8 * math.exp(-2.4 * self.age)
        if n == 1:
            b = np.array([0.55 + 0.45 * self.sw])
        elif kind == "wall":                # links op de ene noot, rechts op de volgende
            on = np.where(np.abs(u) < 1e-6, self.k % 4 == 0, np.sign(u) * self.dir == 1 - 2 * (self.k % 2))
            b = on * hit * (0.0 if self.g.max() < 0.05 else 1.0)
        elif kind in ("scissor", "blinds"):
            b = (i % 2 == self.k % 2) * hit
        elif kind == "chase":
            to = (self.k % m) if self.dir > 0 else m - 1 - self.k % m
            b = np.exp(-((to - j) * self.dir % m + 1.2 * self.age) / 0.8)
        elif kind in ("sweep", "arc", "domino"):
            # een lichtvlek die met de stralen mee door de kamer trekt
            c = (self.dir
                    * (math.cos(math.pi * ((self.x / 8) % 2)) if kind == "sweep"
                    else math.sin(TAU * self.y / 16) if kind == "arc" else -math.cos(TAU * (self.y - 1) / 32)))
            b = np.exp(-((u - c) / (0.45 if n > 4 else 0.6)) ** 2)
        elif kind == "breathe":             # van het midden naar buiten en terug
            b = np.exp(-((out - self.z) / 0.33) ** 2)
        elif kind in ("gate", "tunnel"):
            # links en rechts gespiegeld, van het midden naar buiten zoals de stralen
            b = np.exp(-((out - (0.5 - 0.5 * math.cos(TAU * self.y / 16))) / 0.36) ** 2)
        elif kind == "liquid":
            b = (0.5 + 0.5 * np.sin(TAU * (self.y / 16 * self.dir - i / n))) ** 2
        elif kind == "pendulum":
            b = (0.5 + 0.5 * np.cos(TAU * (self.y / 64 * (6 + 4 * i / n) + 0.5 * i))) ** 4
        elif kind == "unfold":                  # lamp na lamp erbij en weer weg, zoals de waaiers
            b = np.clip(1.5 - np.abs((self.y / 16 - (i if self.dir > 0 else n - 1 - i) / n + 0.5) % 1 - 0.5) * 5, 0,
                    1)
        elif kind == "stairs":
            to = int(self.y // 2)
            b = np.exp(-((to - (j if self.dir > 0 else m - 1 - j)) % m + 0.5 * (self.y % 2)) / 0.9)
        elif kind == "bounce":
            # heen en weer: een lamp links, een lamp rechts, telkens een plaats verder
            b = (j == (self.k // 2 % m if self.k % 2 == 0 else m - 1 - self.k // 2 % m)) * hit
        elif kind in ("lattice", "comb"):
            b = ((i // 2 if n > 3 else i) % 2 == self.k % 2) * hit
        elif kind == "snap":
            # elke maat een andere helft, die blijft hangen en net voor de volgende dooft
            r = random.Random(int((self.y + 0.5) // 4) * 17 + n)
            b = np.isin(i, r.sample(range(n), max(1, n // 2))) * self.g.max()
        elif kind == "cone":
            z = TAU * (self.x / 4 * self.dir - i / n)
            b = (0.5 + 0.5 * np.cos(z)) ** 2.5
        elif kind == "snake":
            b = (0.5 + 0.5 * np.sin(TAU * (self.x / 4 * self.dir - i / n))) ** 2.5
        else:                               # sky, star, cross en fingers: op elke noot een ander groepje
            r = random.Random(self.k * 13 + n)
            on = r.sample(range(n), max(1, round(n / 3)))
            b = np.isin(i, on) * (0.3 + 0.7 * math.exp(-2.2 * self.age))
        mix = (np.full(n, self.pair) if self.grad < 0.1
                else 0.5 + 0.5 * np.sin(TAU * (self.flow + 0.5 * i / max(n, 1))))
        mix = np.where(mix > 0.5, 1.0, 0.0)[:, None]         # zuivere kleuren, geen mengsel
        return (self.colour[0] * (1 - mix) + self.colour[1] * mix) * b[:, None]
