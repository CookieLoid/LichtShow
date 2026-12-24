"""Lichtshow: vertaalt de toestand van de muziek naar kleuren per lamp.

Twee lagen, voor elk soort muziek dezelfde:
- gloed: in rustige muziek brandt ongeveer twee derde van de lampen, en op de tel zwelt er telkens een andere aan. Geen flitsen.
- flitsen: alleen op de sterkste aanslagen. `choose` weegt per 16e noot hoe hard er iets inslaat, hoe luid en hard het stuk is,
  en of het op de tel valt. Hoe dichter de flitsen op elkaar zitten, hoe korter ze zijn en hoe donkerder het ertussen is.
Opbouw en drop hebben hun eigen verloop. Per deel kiest de regie kleuren en een manier van bewegen; welke lampen meedoen is toeval.
Werkt met elk aantal lampen (van links naar rechts)."""
import colorsys
import copy
import math
import random
from dataclasses import dataclass, replace

import numpy as np

from festival import Festival
from fixtures import Fixtures
from laser import Lasers
from motion import Motion, of

LAMP_HZ = 4.0  # vaste veiligheidsgrens: zo vaak mag een en dezelfde lamp hoogstens flitsen, wat de muziek ook doet

# De vier standen zijn plaatsen op een en dezelfde balk. Elke stand laat minder toe dan de volgende: Calm gloeit en
# ademt mee met het ritme,
# Soft zwelt duidelijk aan op de beat maar flitst nooit, Normal flitst zonder strobes en zonder wit, Hard doet alles
# wat de muziek vraagt.
MODES = {"calm": 0.1, "soft": 0.4, "default": 1.0, "high": 1.3}       # vaste plaatsen op de balk Intensity
# Regelaars van de show. Op deze waarden doet het algoritme wat het zelf het beste vindt.
TUNE = dict(intensity=1.0, softness=0.5, white=1.0, beat=1.0, flow=1.0, builds=1.0, drops=1.0, contrast=1.0,
        voice=1.0, genre=1.0)


def allowed(heat, intensity, genre=1.0):
    """Hoe voluit de show mag: wat bij het nummer past, begrensd door de gekozen stand. `genre` 0: elk nummer krijgt dezelfde volle show."""
    heat = heat + (1 - genre) * (1 - heat)
    # High: dansmuziek gaat een trap hoger, rustige muziek wordt levendiger maar flitst nog altijd niet
    if intensity >= 1:
        x = min(1.0, (intensity - 1) / 0.3)
        return min(1.0, heat + 0.2 * x) if heat >= GENTLE else min(GENTLE - 0.01, heat * (1 + 0.3 * x)) if x else heat
    at = (0.0, 0.1, 0.4, 0.7, 1.0)
    top = float(np.interp(intensity, at, (0.02, 0.12, 0.46, 0.64, 1.0)))
    return min(heat * float(np.interp(intensity, at, (0.3, 0.5, 0.85, 0.95, 1.0))), top * (0.9 + 0.1 * heat))


@dataclass
class Cue:
    t: float = 0.0              # tijd (s), loopt altijd door
    club: float = 0.0           # 0 = ambient, 1 = nachtclub
    section: str = "groove"     # groove, break, build, drop, stil
    beat: int = 0
    phase: float = 0.0
    bpm: float = 120.0
    level: float = 0.5
    since_kick: float = 9.0
    since_drop: float = 99.0
    to_drop: float | None = None  # alleen bekend bij vooraf geanalyseerde nummers
    progress: float = 0.0       # 0..1 binnen de opbouw
    # 0..1 hoe ver een lange, rustige aanloop naar de drop is; None = onbekend, dan schat de show het zelf
    climb: float | None = None
    run: float = 0.0            # 0..1 hoe ver de aanloop naar de drop gevorderd is, ook voor er iets flitst
    # slagen per tel in een opbouw: 1 = losse klappen, 2 of meer = een roffel, 0 = geen van beide
    step: int = 0
    flash: bool = True          # genoeg bewijs voor een opbouw om te flitsen?
    tension: float = 0.0        # spanning in het hele nummer: groeit in een break al voor de echte opbouw
    arc: float = 1.0            # de grote energieboog van het nummer, over ongeveer vier maten
    held: float | None = None   # na een valse top: hoeveel tellen de show zich al inhoudt voor de echte drop
    # waar het de komende halve minuut naartoe gaat, -1 (rustiger) .. 1 (een hoogtepunt); bij een gok dichter bij 0
    lean: float = 0.0
    power: float = 0.7          # hoe krachtig dit moment is tussen het stilste en het luidste van het nummer, 0..1
    # hoe goed de opbouw van nu is: 0 = een zwakke aanloop, 0,5 = doorsnee, 1 = een heel grote (zie vibe.py)
    good: float = 0.5
    omen: float | None = None   # op gehoor: hoe dichtbij een drop lijkt, 0..1
    dark: bool = False          # de muziek houdt de adem in, vlak voor de drop
    high: float = 0.0           # hoge tonen (hihats), 0..1
    pulse: bool = True          # is er echt een beat te horen?
    drive: float = 1.0          # hoe hard de beats nu inslaan, 0..1 (club is de stijl van het nummer)
    pace: float = 0.0           # hoe druk de muziek is los van de kick: tussen rustig en vol gas
    change: float = 0.0         # hoe sterk melodie of akkoord net veranderde, 0..1
    # kwam er een echte opbouw voor de drop? Na een korte stilte blijven de flitsen gekleurd
    big: bool = True
    # snelle slag die gevolgd moet worden: (naam, leeftijd, gewicht, tijd tot de volgende, reeks)
    hit: tuple | None = None
    boom: tuple | None = None   # losse zware klap in een rustig stuk: (welke, leeftijd, gewicht)
    heat: float = 1.0           # hoe voluit de show mag, volgens het genre: 1 = harde dansmuziek, 0 = filmmuziek
    # energie van dit stuk tegenover de rest van het nummer, -1..1 en al gewogen; 0 = volg het hele nummer
    lift: float = 0.0
    force: float = 0.0          # hoeveel kracht de muziek nu heeft, 0..1
    zest: float = 0.0           # karakter: een gelijkmatige dansbare puls die zijn kracht volhoudt, 0..1
    busy: float = 0.4           # karakter: vloeiend (0) of veel korte noten (1)
    vim: float = 0.0            # karakter: hoe levendig het nummer als geheel is, 0..1
    # stevige gitaarmuziek: het licht mag vlugger wisselen, maar nog altijd zonder te flitsen
    edge: float = 0.0
    wall: float = 0.0           # hoe vol het midden en hoog klinken, 0..1
    mid: float = 0.0            # er loopt een zachtere beat door, 0..1
    # klinkt er nu een zware, lange toon die telkens terugkomt? Dan wijkt het licht, 0 of 1
    toll: float = 0.0
    air: float = 0.0            # hoe zweverig het klinkt: lange tonen en galm die in elkaar overvloeien, 0..1
    bare: float = 0.0           # bas en kick zijn net weggevallen en er blijft een stem of melodie over, 0..1
    gap: float = 0.0            # alles valt even weg, zoals vaak vlak voor een drop, 0..1
    # op gehoor: hoe ver we in het blok van 16 tellen zitten, want op zo'n grens vallen de meeste drops
    swell: float = 0.0
    bloom: float = 0.0          # een stem of melodie zwelt nu op, 0..1
    drum: tuple | None = None   # laatste slag van een korte drumsolo: (welke, leeftijd, gewicht)
    riff: float = 0.0           # kort, afgebeten loopje: in rustigere genres mag dat er even uitspringen
    # laatste noot van riff of melodie: (welke, leeftijd, gewicht, toon 0..11, hoogte 0..1)
    note: tuple | None = None
    tune: float = 0.0           # hoe duidelijk er noten te volgen zijn, 0..1
    song: str = ""              # welk nummer: het verhaal van de lampen begint per nummer opnieuw
    part: str = ""              # intro, calm, build, drop, groove, outro
    look: int | None = None     # delen met hetzelfde nummer klinken hetzelfde en krijgen dezelfde aanblik
    nth: int = 0                # hoe vaak dit deel al terugkwam
    inpart: int = 0             # maten sinds het begin van dit deel
    left: float | None = None   # tellen tot het volgende deel, als dat bekend is
    then: str | None = None     # wat dat volgende deel is
    pattern: object = None      # functie: maat -> (16, 4) sterkte van kick, laag, snare/stem en hihat per 16e noot


def auto_palette(step, sat=1.0):
    h = (step * 0.381966) % 1
    k = [0, 0.5, 0.08] if step % 2 else [0, 1 / 3, 2 / 3]
    return [colorsys.hsv_to_rgb((h + d) % 1, sat, 1) for d in k]


def brightest(a, b):
    """Per lamp de felste van twee lagen. Kleuren optellen zou bijvoorbeeld van rood en blauwgroen ongewild wit maken."""
    return np.where(a.max(1, keepdims=True) >= b.max(1, keepdims=True), a, b)


def fade(a, b, k):
    """Van kleur a naar kleur b. Liggen ze ver uiteen, dan zakt het licht even en wisselt daar de kleur, zonder sprong in
    helderheid: halverwege mengen geeft bleek of vuil licht."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    mix = a * (1 - k) + b * k
    ma, mb = a.max(-1, keepdims=True), b.max(-1, keepdims=True)
    far = np.where((ma > 0.05) & (mb > 0.05),
            np.abs(a / np.maximum(ma, 1e-6) - b / np.maximum(mb, 1e-6)).max(-1, keepdims=True), 0.0) > 0.5
    hue = np.where(k < 0.5, a / np.maximum(ma, 1e-6), b / np.maximum(mb, 1e-6))
    turn = hue * (ma * (1 - k) + mb * k) * (0.6 + 0.4 * np.abs(2 * k - 1))
    return np.where(far, turn, mix)


def beat_sub(bps, want, max_hz):
    """Hoogste aantal flitsen per beat (1, 2, 3 of 4) dat gevraagd is en binnen de limiet past."""
    return max([k for k in (1, 2, 3, 4) if k <= want and bps * k <= max_hz * 1.02], default=1)


def ladder(bps, max_hz, low=0.5):
    """Toegelaten snelheden in flitsen per beat, van traag naar snel. Past 2 per beat niet, dan 3 per 2 beats."""
    ok = [k for k in (0.5, 1, 1.5, 2, 3, 4) if k >= low and (k <= 1 or bps * k <= max_hz * 1.02)]
    return [k for k in ok if k != 1.5 or 2 not in ok]


def many(n, k):
    """Hoeveel lampen er samen meedoen: k bij zes lampen, met meer lampen evenredig meer, maar nooit meer dan de helft."""
    return k if n <= 6 else min(max(k, round(k * n / 6)), n // 2)


def flash_group(step, n, k=1):
    """Lampen voor strobeflits nummer `step`: een per keer (of k), in een wisselende volgorde zonder herhaling."""
    def order(c):
        o = list(range(n))
        random.Random(c).shuffle(o)
        return o
    o = order(step // n)
    if n > 2 and o[0] == order(step // n - 1)[-1]:
        o[0], o[1] = o[1], o[0]
    return np.isin(np.arange(n), [o[(step + j * (n // 2)) % n] for j in range(min(k, max(1, n // 2)))])


class FlashLimiter:
    """Begrenst per lamp hoe vaak de helderheid fors mag opspringen."""

    def __init__(self):
        self.low = self.last = self.lum = None

    def apply(self, rgb, now, max_hz):
        lum = rgb.max(1)
        if self.lum is None or len(self.lum) != len(lum):
            self.lum, self.low = lum.copy(), lum.copy()
            self.last = np.full(len(lum), -9.0)
            return rgb
        out = rgb.copy()
        for i in range(len(lum)):
            self.low[i] = min(self.low[i], self.lum[i])
            if lum[i] - self.low[i] > 0.25:
                if self.lum[i] - self.low[i] <= 0.25:  # begin van een nieuwe flits
                    if now - self.last[i] < 0.9 / max_hz:
                        cap = self.low[i] + 0.25
                        out[i] *= cap / lum[i]
                        self.lum[i] = cap
                        continue
                    self.last[i] = now
            if lum[i] < self.lum[i] - 0.02:
                self.low[i] = lum[i]
            self.lum[i] = lum[i]
        return out


class Brake:
    """De rem van Focus: hoe snel een lamp, en alle lampen samen gemiddeld, hoogstens van licht mag veranderen. Wat er ook gevraagd wordt."""

    def __init__(self):
        self.last = None

    def apply(self, rgb, dt, lamp, room):
        if self.last is None or len(self.last) != len(rgb):
            # begint er iets nieuws, dan komt het licht rustig op vanuit het donker; met een lamp meer of minder gaat
            # het verder vanaf nu
            self.last = (self.last[np.round(np.linspace(0, len(self.last) - 1, len(rgb))).astype(int)]
                    if self.last is not None and len(self.last) and len(rgb) else np.zeros((len(rgb), 3)))
        d = np.asarray(rgb, float) - self.last
        # rechte lijn van kleur naar kleur
        d *= np.minimum(1, lamp * dt / np.maximum(np.abs(d).max(1, keepdims=True), 1e-9))
        d *= min(1.0, room * dt / max(float(np.abs(d).max(1).mean()) if len(d) else 0.0, 1e-9))
        self.last = self.last + d
        return self.last


def focus_pace(intensity):
    """Hoogste snelheid in Focus, in volle helderheden per seconde: (per lamp, de hele kamer). Een hogere stand beweegt meer, maar zelfs
    op High duurt een kwart meer of minder licht nog een halve seconde: dat is deinen, geen flitsen."""
    v = float(np.interp(intensity, (0.1, 0.4, 1.0, 1.3), (0.22, 0.3, 0.4, 0.48)))
    return v, 0.7 * v


def basic_pattern():
    """Gewone vierkwartsmaat, zolang er nog geen noten bekend zijn."""
    p = np.zeros((16, 4))
    p[::4, 0], p[2::4, 3], p[4::8, 2] = 1, 0.7, 0.8
    return p


def voice_or_bass(P):
    """Volgt het licht hier de stem of de bas? P: (stappen, 4), noten per 16e van enkele maten.

    Geeft per stap (alleen, stotter): hoe sterk er iets klinkt zonder kick of bas eronder, en of dat bij een stotter hoort:
    minstens vier dezelfde slagen kort na elkaar, met lucht ertussen. Alleen een stotter is het waard om de bas voor los te laten."""
    m, b = P[:, 2], np.maximum(P[:, 0], P[:, 1])      # een hihat is geen stem
    # een kick met een klik erin is nog altijd een kick
    alone = np.clip((m - b - 0.1) / 0.3, 0, 1) * np.clip((0.6 - b) / 0.2, 0, 1) * (m > 0.4)
    # midden en hoog samen op de tel
    snare = (np.arange(len(P)) % 4 == 0) & (np.minimum(P[:, 2], P[:, 3]) > 0.45)
    stut = np.zeros(len(P), bool)
    for gap in (1, 2, 3):
        for i in range(len(P) - 3 * gap):
            k = i + gap * np.arange(4)
            air = m[k[:-1] + 1] if gap > 1 else np.zeros(1)
            if m[k].min() > 0.6 and np.ptp(m[k]) < 0.35 and air.max() < 0.6 * m[k].min() and alone[k].mean() > 0.4:
                stut[k] = True
    return alone * ~snare, stut


# Welke 16e noten een flits verdienen. Geleerd uit de flitsen van een goede lichtshow op drie opnames, telkens getest
# op de opname
# die niet meedeed. Kick, laag, midden, hoog, plaatselijke piek, hard (drive), luid, energieboog, op de tel, hard x
# aanslag, hard x tel
CHOOSE_W = np.array([1.67, 0.9, 1.21, 0.87, 0.23, 0.75, 1.03, 0.71, 0.98, -2.63, 2.94])
CHOOSE_C = -5.04
BAND = np.array([0.25, 0.2, 0.4, 0.15])
GENTLE = 0.5   # onder deze energie flitst er niets meer: pop, rock, rustige muziek
CALM_LAG = 0.4     # rustige genres: hoe vloeiend elke lamp beweegt (s); korte uitschieters verdwijnen zo helemaal
HARDER = 1.8   # harde stukken mogen voluit gaan, rustige blijven rustig


class Scene:
    """Hoe dit deel van het nummer eruitziet: kleuren en beweging. Wat er flitst, bepaalt de muziek."""

    def __init__(self, rng, pal):
        self.bars = rng.choice((8, 8, 16))
        self.move = rng.choices(("random", "buur", "overkant", "spiegel"), (6, 1, 1.5, 1))[0]
        self.duo = rng.uniform(-0.15, 0.25)    # iets kleinere of grotere groepen dan gemiddeld
        k = min(len(pal), rng.choice((2, 2, 3)))
        self.pal = np.array([pal[0]] + rng.sample([c for c in pal[1:]], k - 1))
        self.mix = rng.uniform(0.0, 0.5)       # hoe vaak de lampen van een flits elk een eigen kleur krijgen


class Show:
    def __init__(self, seed=None, rig=True):
        self.rng = random.Random(seed)
        # ledbars, stroboscopen, blinders en ledbollen op het podium
        self.extra = Fixtures(seed or 0)
        # de bewegende spots; zonder `rig` enkel als de lampen ermee meedoen
        self.rig, self.motion = rig, Motion(seed=seed or 0)
        self.lim, self.fest = FlashLimiter(), Festival(seed or 0)
        self.pal_step, self.pal_key = 0, None
        self.song, self.pals, self.looks, self.pal0 = None, {}, {}, self.rng.randrange(1000)
        self.prev, self.prev_t, self.lag = None, 0.0, None
        self.laser, self.beam = Lasers(), None  # de lasers van de stand High, en hun beeld voor de pagina
        self.heat, self.feather = 1.0, 0.0      # de pagina kan dit al vragen voor het eerste beeld
        self.n = 0
        self.brake, self.mild, self.mild_t = Brake(), None, -99.0       # Focus: het licht na de verzachting

    def reset(self, n):
        self.fest.reset(n)
        self.bl_t, self.bl_a, self.bl_c = np.full(n, -99.0), np.zeros(n), np.zeros((n, 3))       # bijzondere momenten
        self.dw_t, self.dw_k, self.dw_p, self.dw_v, self.dw_to, self.dw_part, self.sw_now = 0.0, 0.0, 0.2, 1.0, 1, None, np.zeros(
                (n, 3))
        self.bl_last, self.bl_n, self.bl_order, self.top, self.mo_t = -99.0, 0, list(range(n)), 0.0, 0.0
        self.dr_t, self.dr_a, self.dr_c, self.dr_last, self.dr_id, self.solo, self.often = np.full(n,
                -99.0), np.zeros(n), np.zeros((n, 3)), [], None, 0.0, 0.0
        self.li = self.li_t = self.vi = self.zi = 0.0
        # hoe ver het licht nu wijkt voor een toon die telkens terugkomt
        self.to_k = 0.0
        # hoe ver elke lamp gedimd is omdat de instrumenten wegvielen
        self.ve, self.ve_i = np.zeros(n), 0
        self.sw_t, self.sw_c, self.sw_a, self.sw_k, self.sw_tick, self.sw_last = np.full(n,
                -99.0), np.zeros((n, 3)), np.ones(n), -9.0, None, []
        self.st_t = self.st_calm = self.st_k = self.st_p = 0.0
        # hoe goed de opbouw is, -1..1 en traag gevolgd
        self.gd, self.gd_t, self.faint = 0.0, -9.0, False
        # hoe krachtig het moment is binnen het nummer
        self.pw = 0.7
        self.duo = None                                                       # met twee lampen: wie er even wacht
        self.mv_t, self.mv_a, self.mv_c, self.mv_of, self.mv_n = np.full(n,
                -99.0), np.zeros(n), np.zeros((n, 3)), of(n), []
        # wie er straks op de tel een puls krijgt; dit zijn de pulsen op de beweging van de spots
        self.mv_h, self.mv_w, self.mv_s, self.mv_k = np.zeros(n), np.full(n, -99.0), np.full(n, -99.0), None
        # de noten van een riff
        self.tn_t, self.tn_a, self.tn_c, self.tn_d = np.full(n, -99.0), np.zeros(n), np.zeros((n, 3)), np.ones(n)
        self.tn_id, self.tn_k, self.tn_map, self.tn_part, self.tn_last, self.tn_s, self.tn_p = None, 0.0, {}, None, [], -99.0, 0.0
        self.le = 0.0                                                          # waar het naartoe gaat, traag gevolgd
        self.st_part, self.st_dir, self.st_wide, self.st_v, self.st_w = None, 1, 0.8, 1.0, 0.8
        self.n = n
        self.fcol = np.zeros((n, 3))                                          # flits per lamp
        self.ft, self.fdur, self.ftail = np.full(n, -99.0), np.ones(n), np.ones(n)
        self.fwhite = np.zeros(n, bool)
        # hoe lang voor de drop de flitsen begonnen
        self.push0, self.push_t = None, -9.0
        # hetzelfde op gehoor: wanneer ze begonnen en hoe ver ze al zijn
        self.push_at, self.push_q = 0.0, 0.0
        self.fade, self.fade_t = 1.0, -9.0                                    # hoeveel gloed de opbouw nog laat staan
        self.scene, self.scene_end, self.section = None, 0, None
        self.bar, self.notes, self.done = None, None, -1
        self.alone, self.vocal = np.zeros(48), [False] * 3
        # flitsen in de laatste seconde; flitsen per tel
        self.times, self.dense = [], 0.0
        # hoeveel gloed er nu mag zijn
        self.g, self.g_t, self.lev = 1.0, None, 0.5
        self.gc0, self.gc1 = np.zeros((n, 3)), np.zeros((n, 3))               # gloed: van kleur, naar kleur
        self.gt, self.gup, self.ghold, self.gdown = np.full(n, -99.0), np.ones(n), np.zeros(n), np.ones(n)
        self.g_tick, self.g_last = None, []
        self.last, self.last_t = 0, -9.0
        self.order, self.after = None, None
        self.ac_t, self.ac_a, self.ac_up, self.ac_down, self.ac_c, self.ac_last, self.lv = np.full(n,
                -99.0), np.zeros(n), np.ones(n), np.ones(n), np.zeros((n, 3)), -9.0, None
        self.h_used, self.h_lamps, self.h_col, self.h_k = np.full(n, -9.0), [], np.zeros(3), 1  # snelle slagen
        self.h_name, self.h_t, self.h_end, self.run, self.run_i, self.fill_t = None, -9.0, -9.0, None, 0, -99.0
        self.art, self.art_t = None, 0.0
        self.boom_k, self.boom_l, self.boom_c = None, [], 0  # losse zware klap: welke, welke lampen, welke kleur
        self.first, self.drop_move, self.opened, self.drops = 0, None, True, 0
        self.luck, self.bar0 = (0.5, 0.5, 0.5), -9          # rustige genres: soms een slag meer, soms een minder
        self.heat, self.frise = 1.0, np.full(n, 0.02)       # hoe traag elke lamp aangaat
        # zachte overgangen: piek per lamp, en wat er nu brandt
        self.peak, self.peak_t, self.soft, self.tint = np.zeros(n), np.full(n, -9.0), np.zeros(n), np.zeros((n, 3))

    def colours(self, cue, s, art, whole=False):
        """De eerste kleur is de hoofdkleur, de tweede het accent. Ze wisselen per frase, niet per beat. `whole`: alle kleuren van het nummer, zonder wissel."""
        if cue.look is not None:  # dezelfde muziek krijgt dezelfde kleuren terug, met een vaste wissel per 16 maten
            step = self.pals.setdefault(cue.look, 3 * len(self.pals)) + (cue.inpart // 16) % 3
        else:
            step = None
        # elke 16 maten
        key = ((cue.song, step) if step is not None
                else (self.section, (cue.beat // 4 - self.first) // 16) if cue.club > 0.35 else int(cue.t // 40))
        if key != self.pal_key:
            self.pal_key, self.pal_step = key, self.pal_step + 1 if step is None else self.pal0 + step
        if art:
            self.art, self.art_t = art, cue.t
        elif self.art and (cue.section == "stil" or 0 <= cue.t - self.art_t < 4):
            art = self.art                  # de nieuwe hoes is nog niet binnen: houd de kleuren van daarnet
        fixed = art if s["palette"] == "art" and art else None
        if s["palette"] == "custom" and s["custom"]:
            fixed = [tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)) for c in s["custom"]]
        if whole:
            return list(fixed or auto_palette(self.pal0, s["saturation"]))
        if fixed:
            k = self.pal_step % len(fixed)
            return list(fixed[k:]) + list(fixed[:k])
        return auto_palette(self.pal_step, s["saturation"])

    def render(self, cue, n, s, art=None, hold=None):
        """Geeft een (n, 3) array 0..1. `hold` = 'white' of 'color' bij een ingedrukte strobeknop."""
        if n == 0:
            return np.zeros((0, 3))
        if s.get("focus"):
            return self.focused(cue, n, s, art)
        lit, self.beam = self.beam is not None, None
        if n != self.n:
            self.reset(n)
        if s["panic"]:
            self.prev = np.tile([0.45, 0.32, 0.18], (n, 1))
            return self.prev
        s = {**TUNE, **s}
        if not s["strobe"]:                    # flitsen uitgezet: nooit verder dan de stand Soft
            s["intensity"] = min(s["intensity"], MODES["soft"])
        self.s, tame, wild = s, float(np.clip((0.4 - s["intensity"]) / 0.3, 0, 1)), float(
                np.clip((s["intensity"] - 1) / 0.3, 0, 1))
        self.wild = wild
        if wild:                               # High: harder op kick en bas, meer slagen en grotere drops
            s.update(beat=min(2.0, s["beat"] + 0.6 * wild), flow=min(2.0, s["flow"] + 0.2 * wild),
                    drops=min(2.0, s["drops"] + 0.3 * wild),
                     builds=min(2.0, s["builds"] + 0.2 * wild), energy=min(1.0, s["energy"] + 0.3 * wild))
        cue = replace(cue, heat=allowed(cue.heat, s["intensity"], s["genre"]))
        if s["builds"] != 1 and (cue.section == "build" or cue.run or cue.climb):
            cue = self.tuned_build(cue, s["builds"])
        # in rustigere genres groeit het licht naar een hoogtepunt, zonder strobes en zonder zwart
        if cue.heat < 0.7 and cue.section == "build":
            cue = replace(cue, flash=False, dark=False, to_drop=None)
        # op gehoor blijft een zwakke aanloop een zachte zwelling, ook in dansmuziek
        if (cue.section == "build" or cue.run) and self.grade(cue) and cue.flash and cue.to_drop is None:
            cue = replace(cue, flash=False)
        self.heat, gentle = cue.heat, cue.heat < GENTLE
        dt = float(np.clip(cue.t - self.li_t, 0, 0.1))
        self.li_t = cue.t
        self.li += min(1.0, dt / 1.0) * ((cue.lift if gentle else 0.0) - self.li)
        self.vi += (min(1.0, dt / 1.5)
                * ((max(float(np.clip((cue.force - 0.2) / 0.5, 0, 1)), 0.9 * cue.edge * cue.wall) if gentle else 0.0)
                - self.vi))
        self.zi += (min(1.0, dt / 3.0)
                * ((cue.zest * min(1.0, s["beat"]) * (1 - 0.4 * tame)
                * (0.7 + 0.3 * float(np.clip(cue.heat / 0.08, 0, 1)))
                if gentle else 0.0)
                - self.zi))
        self.pw += min(1.0, dt / (0.9 if cue.power > self.pw else 1.8)) * (cue.power - self.pw)
        if gentle:                             # rustig genre: elke lamp zwelt apart en geleidelijk aan, niets flitst
            cue, self.opened = replace(cue, hit=None, boom=None), True
        if cue.heat < 0.7:                     # wit licht hoort bij dansmuziek
            s["white"] = 0.0
        # een zachtere drop: de beat loopt door, dus het licht ook
        if cue.mid > 0.5 and cue.section == "break" and cue.heat >= 0.55 and not cue.run:
            cue = replace(cue, section="groove", drive=max(cue.drive, 0.48))
        if cue.song != self.song:
            self.song, self.pals, self.looks, self.pal0, self.drops = cue.song, {}, {}, self.rng.randrange(1000), 0
        max_hz = self.rate(cue, s["energy"], s["drops"]) * (1 + 0.2 * wild)
        lo, hi = s["bright"]
        level = s.get("strobe_level", 1)
        sec = cue.section
        if sec != self.section:  # nieuw deel van het nummer = nieuwe scene
            self.section, self.scene, self.order = sec, None, None
            self.first = cue.beat // 4 + (cue.beat % 4 == 3)  # frasen tellen vanaf hier
            if sec == "drop":  # elke drop ziet er anders uit dan de vorige
                self.drop_move = self.rng.choice([m
                        for m in ("random", "buur", "overkant", "spiegel") if m != self.drop_move])
                self.opened, self.drops = False, self.drops + 1
                if not gentle and self.prev is not None and len(self.prev) == n:
                    # was het net donker, dan springt niet de hele kamer tegelijk aan
                    self.g = min(self.g, 2 * float(np.median(self.prev.max(1))))
        if cue.look is not None:  # frasen tellen vanaf het echte begin van dit deel
            self.first = cue.beat // 4 - cue.inpart
        pal = np.array(self.colours(cue, s, art))
        fest = s.get("lighting") == "festival" and sec != "stil" and not hold
        # de belichting van een festival: een kleurwereld per nummer, en groepen die samen een beeld vormen
        if fest:
            wash = self.fest.light(cue, self.colours(cue, s, art, whole=True), s, self.first)
            pal, self.pal_key = self.fest.new, ("festival", cue.song, self.fest.step)
        self.pal = pal
        strobe, black, fast = s["strobe"], False, True
        if self.scene is None:
            self.new_scene(cue, pal)
        if self.rig or wild:
            self.motion.step(cue, self.first, fest)
        self.extra.step(cue, s, self.first, self.laser.lead if lit else 0.0)
        if wild:                                # onthoud tot de volgende tel welke spots net voorbij zoeven of keren
            hit = self.motion.hits[self.mv_of]
            self.mv_h = np.where((hit > 0) | (cue.t - self.mv_w > 18 / cue.bpm) | (cue.t < self.mv_w), hit, self.mv_h)
            self.mv_w = np.where(hit > 0, cue.t, self.mv_w)

        if hold:
            sub = beat_sub(cue.bpm / 60, 4, 3 + 3 * s["energy"])  # op de beat, lamp per lamp
            on = (cue.phase * sub) % 1 < 0.5
            c = (np.ones(3) if hold == "white" else pal[int(cue.t * 2) % len(pal)]) * level * hi
            out = (np.where(flash_group(cue.beat * sub + int(cue.phase * sub), n)[:, None], c, 0.0) if on
                    else np.zeros((n, 3)))
            black = True
        elif sec == "stil":
            # geen muziek = stilstaand licht
            out, fast = np.tile(pal[0] * {"off": 0.0, "dim": 0.1}.get(s.get("idle"), 0.3), (n, 1)), False
            black = s.get("idle") in ("off", "dim")
            # begint de muziek weer, dan komt elke lamp binnen enkele seconden om de beurt los
            self.gc1[:], self.gt[:], self.ghold[:], self.g = out, cue.t - 9, 9 + 0.5 * np.arange(n), 1.0
        else:
            # in het witte venster leiden de strobes op de tel
            strikes, white = None, self.white(cue, s) if sec == "drop" and strobe else 0.0
            quiet = sec == "break" or cue.drive < 0.3 and sec != "build"
            if (cue.hit and strobe and cue.club > 0.3
                    and (cue.flash and cue.step < 2 if sec == "build"
                    else not quiet or cue.pace > 0.6 and sec != "break")
                    and not (sec == "drop" and (cue.since_drop * cue.bpm < 240 or white))):
                strikes = self.strike(cue, n, pal, s, max_hz)
            near = cue.to_drop is not None and cue.to_drop < 3.2
            if cue.held is not None and strobe and cue.heat >= 0.55:
                out, black = self.hush(cue, n, pal), True
            elif (not gentle
                    and (sec == "build" and strobe and cue.club > 0.25
                    and (cue.progress > 0.3 or near or cue.dark or cue.run)
                    or cue.run and sec == "break" and strobe)):
                # vanuit het midden komen er steeds meer lampen bij, zonder tegenkleur: die hoort bij de drop
                if fest:
                    glow, pal, self.order = wash, pal[:2], [int(i) for i in np.argsort(self.fest.mid, kind="stable")]
                else:
                    glow = self.stream(cue, n, brightest(self.calm(cue, n, 1.0), self.accent(cue, n, pal)))
                out, black = self.build(cue, n, pal, s, glow, max_hz, strikes)
            else:
                club = strobe         # stijl Ambient flitst nooit, ook niet bij een drop
                if sec == "drop" and not self.opened and club and cue.since_drop < 0.3 and s["drops"] > 0.15:
                    self.open(cue, n, pal, s)
                # alleen een loopje geeft daar nog zachte pulsen
                loose = gentle and (cue.riff < 0.3 or cue.heat < 0.05)
                # op een festival slaan de groepen zelf op de tel; losse flitsen horen bij het begin van de drop
                loose = loose or fest and not gentle and not white
                flash = (self.shine(cue.t, s) if loose
                        else self.flashes(cue, n, pal, s, max_hz, strikes is not None, white))
                flash = flash if strikes is None else np.maximum(strikes, 0.5 * flash)
                glow = (wash * (0.5 if strikes is not None else 0.7 if white else 1.0) if fest
                        else self.calm(cue, n,
                            1.0 if gentle else self.glowing(cue, white > 0 or strikes is not None)))
                if fest:
                    pass
                elif self.g > 0.5 and sec != "drop":
                    glow = brightest(glow, self.accent(cue, n, pal))
                if not fest:
                    glow = self.stream(cue, n, glow)
                    glow = (self.drift(cue, n, pal, self.sway(cue, n, pal, glow)) if gentle
                            else self.follow(cue, n, pal, glow, quiet))
                if gentle:
                    extra = self.moments(cue, n, pal)
                    # tijdens een drumsolo wijkt de gloed voor de slagen
                    glow = brightest(glow * (1 - 0.5 * self.solo), extra)
                # rustig genre: de opbouw is gewoon licht dat langzaam groeit, zonder hartslag
                if gentle and sec == "build":
                    glow = glow * (0.7 + 0.3 * cue.progress)
                out, black = brightest(brightest(flash, glow),
                        self.falling(cue, n)), strobe and (self.g < 0.5 or white > 0 or fest and not gentle)
            if cue.boom and strobe and (quiet or sec == "groove" and cue.drive < 0.5) and not cue.dark:
                out = self.boom(cue, n, pal, np.clip(out, 0, 1))
            if wild > 0.5 and strobe and s.get("lasers", True) and cue.held is None:
                self.beam = self.laser.step(cue, pal, s, self.first)
                lead = self.laser.lead if not gentle else 0.0
                if lead > 0.02:             # de lasers leiden: hetzelfde beeld rolt door de kamer, en de rest wijkt
                    # de versnellende flitsen van een opbouw en de zware slagen blijven staan
                    keep = 0.35 if sec == "build" else 0.5 if n > 3 else 0.85
                    out, black = brightest(out * (1 - keep * lead), self.laser.light(n) * min(1.0, 1.15 * lead)), True
            if (wild and strobe and cue.held is None and not cue.dark
                    and not (sec == "build" and cue.to_drop is not None and cue.to_drop * cue.bpm < 66)):
                out = self.moved(cue, n, pal, out, gentle, max_hz)
        out = np.clip(out, 0, 1)
        if black:
            out = out * hi if not hold else out
        else:
            lum = out.max(1, keepdims=True)
            hue = np.where(lum < 1e-3, pal[0], out / np.maximum(lum, 1e-3))
            out = hue * (lo + (hi - lo) * lum)
        if not fast and self.prev is not None and len(self.prev) == n:
            out = self.prev + 0.12 * (out - self.prev)
        dt, self.prev_t = float(np.clip(cue.t - self.prev_t, 0, 0.1)), cue.t
        # vangnet: wat er ook gebeurt, rustig licht verandert nooit bruusk
        if gentle and not hold and self.prev is not None and len(self.prev) == n:
            k = (1
                    - math.exp(
                    -dt / max(0.05 if self.solo > 0.3 else 0.08,
                    CALM_LAG
                    * (1 - 0.6 * self.vi * (1 - self.zi) - self.zi - 0.9 * self.solo - 0.25 * cue.edge * self.vi
                    - 1.1 * min(1.0, max(0.0, cue.heat - 0.22) / 0.26)))))
            self.lag = self.prev.copy() if self.lag is None else self.lag + k * (out - self.lag)
            out = self.prev + k * (self.lag - self.prev)
        else:
            self.lag = None
        out = self.ease(np.clip(out, 0, 1), dt, cue, s, gentle)
        out = self.lim.apply(np.clip(out, 0, 1), cue.t, LAMP_HZ)
        if n == 2 and not gentle and (sec == "build" or wild):
            out = self.apart(out, cue.t)
        self.prev = out
        return self.bow(cue, self.veil(cue, n, out, gentle, dt), gentle, dt) if not hold else out

    def bow(self, cue, out, gentle, dt):
        """Rustige muziek met een zware, lange toon die telkens terugkomt: elke keer als hij klinkt, buigt het licht mee naar beneden, en als hij
        wegsterft komt het traag terug. Zo zie je de toon komen en gaan."""
        want = cue.toll if gentle else 0.0
        self.to_k += (want - self.to_k) * (1 - math.exp(-dt / (0.35 if want > self.to_k else 0.9)))
        return out * (1 - 0.8 * self.to_k) if self.to_k > 0.005 else out

    def veil(self, cue, n, out, gentle, dt):
        """Vallen de instrumenten weg, dan dimt de kamer: een lamp ademt zacht mee met de stem, de rest gaat bijna uit. Komt de band terug, dan
        komen in rustige muziek de lampen kort na elkaar weer op. In dansmuziek telt enkel een echt gat, zodat roffels en strobes doorlopen; daar
        gaat het vlug donker en slaat de drop in een donkere kamer in."""
        want = (0.0 if cue.section == "stil" or cue.held is not None
                else cue.bare if gentle
                else cue.gap
                if cue.section == "groove" or cue.section == "build" and cue.progress > 0.5
                or cue.section == "drop" and cue.since_drop > 1
                else 0.0)
        if want > 0.3 and self.ve.max() < 0.05:
            self.ve_i = int(np.argmax(out.max(1)))
        late = (np.arange(n) * 5 + self.ve_i) % n / max(n, 1)
        tau = np.where(want > self.ve, 0.3 if gentle else 0.08, 0.1 + 0.3 * late if gentle else 0.03)
        self.ve = self.ve + (want - self.ve) * (1 - np.exp(-dt / tau))
        if self.ve.max() < 0.01:
            return out
        down = np.full(n, 0.88 if gentle else 0.94)
        if gentle or n == 1:
            down[self.ve_i % n] = 0.55 - 0.25 * cue.bloom
        return out * (1 - down * self.ve)[:, None]

    def steer(self, lamps, n, t):
        """De stand High: een flits van de muziek gaat naar de lamp waarvan de spot net voorbij zoeft of keert, en anders naar die van de spot die het
        snelst beweegt. Even veel flitsen, maar je ziet ze bewegen. De eerste gaat voorop: die straalt na, de andere blijven wat zachter."""
        want = (2 * self.mv_h + np.minimum(1, self.motion.speed[self.mv_of] / 90)
                + np.array([0.15 * self.rng.random() for _ in range(n)]))
        free = sorted((i for i in range(n) if i not in lamps and t - self.ft[i] > 0.3), key=lambda i: -want[i])
        out = [free.pop(0) if free and want[free[0]] > want[i] + 0.15 and self.rng.random() < self.wild else i
                for i in lamps]
        if out:
            first = max(out, key=lambda i: want[i])
            if want[first] > 0.45:
                self.mv_s[first] = t
        self.mv_h[out] = 0
        return out

    def moved(self, cue, n, pal, out, gentle, room):
        """De stand High: de lampen voelen de spots bewegen. Zwaait een spot traag, dan golft zijn lamp zacht mee; draait hij naar de zaal toe, dan
        zwelt ze aan; en zoeft hij op de tel voorbij of bereikt hij daar zijn keerpunt, dan geeft zijn lamp een puls. Flitst de muziek op die tel zelf,
        dan krijgt die lamp de flits (zie steer); anders komt er enkel een puls bij als er plaats voor is, en nooit bij alle lampen samen. Rustige
        muziek krijgt alleen de golf."""
        m, h, t, k = self.motion, self.mv_of, cue.t, self.wild * (1 - 0.7 * self.laser.lead)
        slow = np.clip(1 - m.speed / 45, 0, 1) * np.clip(m.speed / 4, 0, 1)
        wave = np.clip((m.p[1] - 36) / 14, -1, 1) * slow
        rise = np.clip(m.v[1] / 60, 0, 1)
        now = out.max(1)
        out = out * (1 + k * (0.5 * wave + 0.5 * rise))[h][:, None]
        if gentle:
            return out
        lead = (0 <= t - self.mv_s) & (t - self.mv_s < 0.3)
        if lead.any():
            # wie samen met de voorste lamp flitst, blijft wat zachter
            out[~lead & (t - self.ft < 0.3)] *= 1 - 0.35 * k
            for i in np.flatnonzero(self.mv_s == t):
                c = pal[h[i] % len(pal)]
                self.mv_t[i], self.mv_a[i], self.mv_c[i] = t, 0.8, c / max(float(np.max(c)), 1e-6)
        # een puls valt altijd op de tel of de halve tel, en nooit in een opbouw: die heeft zijn eigen flitsen
        tick, late = int(2 * (cue.beat + cue.phase)), cue.phase * 2 % 1 < 0.16
        self.mv_n = [q for q in self.mv_n if 0 <= t - q < 1]
        if (tick != self.mv_k or late) and cue.pulse and cue.section in ("groove", "drop") and self.mv_h.any():
            was = self.prev.max(1) if self.prev is not None and len(self.prev) == n else now
            # wie er nu al opspringt
            busy = (t - self.ft < 0.2) | (t - self.h_used < 0.2) | (t - self.mv_t < 0.2) | (now - was > 0.12)
            free = [i
                    for i in np.flatnonzero(self.mv_h) if t - self.mv_t[i] > 0.45 and t - self.ft[i] > 0.3
                    and not busy[i] and now[i] < 0.6]
            free = sorted(free,
                    key=lambda i: (-self.mv_h[i], (i * 5 + cue.beat) % n))[:max(0, (n // 2 or 1) - int(busy.sum()))]
            # samen met een flits die er al is
            same = t - self.last_t < 0.09 or self.mv_n and t - self.mv_n[-1] < 0.09
            if (free
                    and (same
                    or len(self.mv_n) + sum(t - q < 1 for q in self.times) < room and t - self.last_t > 0.14
                    and (not self.mv_n or t - self.mv_n[-1] > 0.14))):
                for i in free:
                    c = out[i] if now[i] > 0.2 else pal[h[i] % min(2, len(pal))]
                    self.mv_t[i], self.mv_a[i], self.mv_c[i] = t, 0.6 + 0.4 * self.mv_h[i], c / max(float(c.max()),
                            1e-6)
                if not same:
                    self.mv_n.append(t)
            self.mv_h[:] = 0
        self.mv_k = tick
        x, fall = t - self.mv_t, 0.55 * 60 / cue.bpm
        env = np.clip(x / 0.05, 0, 1) * np.exp(-np.maximum(x - 0.08, 0) / fall * 2) * (x < 3 * fall) * self.mv_a * k
        # samen met de flitsen nooit meer dan de helft van de kamer: de oudste puls maakt plaats
        over = [i
                for i in np.argsort(-self.mv_t, kind="stable") if env[i] > 0.4 and now[i] <= 0.5][max(0,
                max(1, (n + 1) // 2) - int((now > 0.5).sum())):]
        env[over] = 0.4
        return brightest(out, self.mv_c * env[:, None])

    def apart(self, out, t):
        """Twee lampen: in een opbouw, en in de stand High altijd, springen ze nooit samen op. Wie het minst opspringt, wacht even op zijn beurt."""
        if self.prev is None or len(self.prev) != 2:
            return out
        now, was = out.max(1), self.prev.max(1)
        up = now - was
        if self.duo is None or t - self.duo[1] > 0.15 or t < self.duo[1]:
            self.duo = (int(np.argmin(up)), t, float(was[np.argmin(up)])) if up.min() > 0.2 else None
        if self.duo:
            i, _, level = self.duo
            out = out.copy()
            out[i] *= min(1.0, (level + 0.1) / max(float(now[i]), 1e-6))
        return out

    def focused(self, cue, n, s, art):
        """Focus: dezelfde show, maar enkel het rustige deel ervan. Geen flitsen, lasers, wit of zwart, zachte kleuren en alleen trage
        overgangen. De stand mag hoger voor meer beweging; ook High blijft hier onder Soft, dus onder alles wat flitst."""
        was = self.mild if self.mild is not None and 0 <= cue.t - self.mild_t < 1 else self.prev
        # hapert de server, dan haalt het licht dat niet in met een sprong
        dt, self.mild_t = float(np.clip(cue.t - self.mild_t, 0, 0.04)), cue.t
        if was is None:
            was = np.zeros((n, 3))
        # Focus gaat net aan, of er doet een lamp meer of minder mee: ga verder vanaf het licht van nu
        if was is not self.mild or len(was) != n:
            self.mild = np.array(was)[np.round(np.linspace(0, len(was) - 1, n)).astype(int)]
            self.brake.last = self.mild.copy()
        cue = replace(cue, dark=False, held=None, hit=None, boom=None, drum=None, to_drop=None, run=0.0, climb=None,
                flash=False)
        out = self.render(cue, n,
                {**s, "focus": False, "lighting": "own", "strobe": False, "lasers": False,
                "bright": [0.0, 1.0], **TUNE, "white": 0.0,
                                   "intensity": float(np.interp(s["intensity"], (0, 0.1, 0.4, 1.0, 1.3),
                                       (0, 0.1, 0.2, 0.32, 0.4)))},
                                       art)
        if not s["panic"]:
            lum = out.max(1, keepdims=True)
            hue = np.where(lum < 1e-3, self.pal[0], out / np.maximum(lum, 1e-3))
            hue = hue + 0.42 * (1 - hue)                # pastel
            lo, hi = s["bright"]
            hi = lo + 0.85 * (hi - lo)                  # nooit de volle felheid
            if cue.section == "stil":
                out = hue * lum * hi if s.get("idle") in ("off", "dim") else hue * (lo + (hi - lo) * lum)
            else:                                       # zolang er muziek is, wordt geen enkele lamp zwart
                out = hue * (lo + (hi - lo) * (0.2 + 0.8 * lum))
        self.mild = self.mild + (1 - math.exp(-dt / 0.5)) * (out - self.mild)
        return self.brake.apply(self.mild, dt, *focus_pace(s["intensity"])).copy()

    def doing(self, cue):
        """In een paar woorden wat de show nu doet, voor op de pagina."""
        s, sec, gentle = getattr(self, "s", None), cue.section, self.heat < GENTLE
        if s is None or sec == "stil":
            return "Waiting for music"
        if s["panic"]:
            return "Plain light"
        if gentle:
            if self.to_k > 0.4:
                return "Dimming with the returning tone"
            if self.solo > 0.5:
                return "Following the drums"
            if 0 <= cue.t - self.bl_last < 2.2:
                return "Opening up with the melody"
            if sec == "build":
                return "Slowly growing brighter"
            if cue.t - self.sw_k < 1.2 and (self.zi > 0.52 or self.heat > 0.23 and cue.since_kick < 1):
                return "One light on every kick"
            if self.dw_k > 0.45:
                return "Drifting along with the music"
            return "Swelling with the music" if self.vi > 0.3 else "Soft glow, following the melody"
        if self.beam and self.laser.lead > 0.3 and not cue.dark:
            return ("Lasers lead the build-up, your lights follow" if sec == "build"
                    else "Lasers on every note, your lights follow")
        if cue.held is not None:
            return "False alarm, saving the lights for the real drop"
        if sec == "build":
            if cue.dark or cue.to_drop is not None and cue.to_drop < 60 / cue.bpm:
                return "Holding its breath"
            if cue.gap > 0.6 and cue.progress > 0.5 and not gentle:
                return "Holding its breath"
            return "Building up, faster and faster" if cue.flash else "Something is building up"
        if sec == "drop":
            return "Drop! White flashes on the beat" if self.white(cue, s) else "Drop! Colours at full speed"
        if sec == "break":
            if self.st_k > 0.4 or cue.run:
                return ("Colours rolling towards the drop" if cue.to_drop is not None
                        else "Colours rolling, the tension rises")
            return "Quiet part, soft glow"
        if cue.t - self.h_t < 0.6:
            return "Following every fast hit"
        return ("Following the voice" if self.vocal[1]
                else "Flashing on the strongest hits" if cue.t - self.last_t < 2 else "Waiting for the next hit")

    def ease(self, out, dt, cue, s, gentle):
        """Hoe geleidelijk een lamp aan- en uitgaat. Op nul springt ze van donker naar vol, zoals een echte strobe. Hoger loopt ze op en dooft
        ze uit: een korte flits wordt een golf, die toch haar volle hoogte haalt omdat de piek even wordt vastgehouden."""
        want = self.softly(cue, s)
        # scherp worden gaat vlug, zacht worden geleidelijk
        self.feather += (want - self.feather) * (1 - math.exp(-dt / (0.12 if want < self.feather else 1.2)))
        fade = self.feather
        if fade < 0.02 or gentle or len(self.soft) != len(out):
            self.peak = self.soft = out.max(1)
            self.tint = out / np.maximum(self.peak, 1e-6)[:, None]
            self.peak_t = np.full(len(out), cue.t)
            return out
        up, down = 0.03 + 0.25 * fade, (0.06 + 0.7 * fade) * (0.5 if cue.dark else 1)
        # enkel de helderheid loopt op en af; de kleur blijft zuiver, anders mengen twee kleuren tot bleek
        v = out.max(1)
        new = v >= self.peak - 0.02
        self.peak_t = np.where(new, cue.t, self.peak_t)
        low = v + (self.peak - v) * math.exp(-3 * dt / down)
        # zolang de flits overheerst, houdt de lamp de kleur van de flits
        self.tint = np.where((v > 0.5 * low)[:, None], out / np.maximum(v, 1e-6)[:, None], self.tint)
        self.peak = np.where(~new & (cue.t - self.peak_t < up), np.maximum(self.peak, v), np.maximum(low, v))
        self.soft = np.where(self.peak > self.soft, np.minimum(self.peak, self.soft + dt / up), self.peak)
        return self.tint * self.soft[:, None]

    feather, wild = 0.0, 0.0        # hoe zacht de flitsen nu zijn, en hoe ver de stand boven Default staat

    def softly(self, cue, s):
        """Hoe zacht een flits hoort te zijn, 0..1. Dat kiest het algoritme van moment tot moment: een harde drop en een roffel slaan in, een
        warme groove of een stuk op halve kracht golft. In elke stand onder Default is het licht sowieso zachter."""
        x = 0.6 * (1 - cue.heat) + 0.35 * (1 - cue.drive) - 0.12
        if cue.section == "drop":
            x *= float(np.clip((cue.since_drop - 6) / 12, 0, 0.6))
        elif cue.section == "build":
            x *= 1 - 0.9 * max(cue.progress, float(cue.flash))
        if cue.t - self.h_t < 0.6 or cue.riff > 0.5:            # snelle slagen moeten los van elkaar te zien blijven
            x *= 0.2
        x = float(np.clip(x, 0, 0.5)) * (1 - 0.7 * self.wild)
        x, own = max(x, 0.3 * float(np.clip((1 - s["intensity"]) / 0.3, 0, 1))), s["softness"]
        # de eigen schuif: in het midden kiest het algoritme alleen, links scherper, rechts zachter
        return x * 2 * own if own < 0.5 else x + (1 - x) * (2 * own - 1)

    @staticmethod
    def tuned_build(cue, k):
        """Zwakkere of sterkere opbouw. Op nul loopt het licht gewoon door tot de drop."""
        if k < 0.05:
            sec = ("groove" if cue.drive >= 0.5 else "break") if cue.section == "build" else cue.section
            return replace(cue, section=sec, run=0.0, climb=0.0, tension=0.0, flash=False, dark=False, to_drop=None,
                    progress=0.0)
        up = lambda v: min(1.0, v * k)
        return replace(cue, progress=up(cue.progress), run=up(cue.run),
                climb=up(cue.climb) if cue.climb is not None else None, tension=up(cue.tension),
                       flash=cue.flash and k > 0.35, to_drop=cue.to_drop if k >= 0.6 else None)

    @staticmethod
    def rate(cue, energy, drops=1.0):
        """Hoeveel flitsen per seconde de kamer op dit moment mag hebben: de muziek beslist, Energie bepaalt hoe ver het gaat."""
        peak = 3 + 3 * energy * (0.6 + 0.4 * cue.arc)  # de heetste drop van het nummer krijgt het meest
        if cue.section == "drop":
            return peak * min(1.25, 0.55 + 0.45 * drops)
        if cue.section == "build":
            return 2.5 + (peak - 2.5) * cue.progress
        return 3 + 2.5 * energy * (0.5 + 0.5 * cue.arc)

    # --- snelle slagen: roffels, fills en stabs ----------------------------
    def strike(self, cue, n, pal, s, room):
        """Volgt de muziek slag per slag. Komen de slagen sneller dan de kamer mag flitsen, dan springt het licht zonder gat
        van lamp naar lamp: je ziet elke slag, maar het geheel knippert niet."""
        name, age, w, gap, run = cue.hit
        t, r = cue.t, self.rng
        if run != self.run:
            self.run, self.run_i = run, 0
            self.run_move = r.choice(("random", "random", "loop", "terug", "spiegel", "overkant"))
            self.run_from, self.run_dir = r.randrange(n), r.choice((-1, 1))
        quiet = cue.section == "break" or cue.section in ("groove", "drop") and cue.drive < 0.3
        if cue.heat < 0.55:
            return None                 # in rustige genres is een snelle reeks slagen geen reden om te flitsen
        # op gehoor lijkt elk hard ritme wel een roffel: dan leiden de gewone flitsen
        limit = quiet or cue.song[:4] in ("", "live") and cue.section != "build"
        if limit and t - self.fill_t > 960 / cue.bpm:
            self.fill_t = t             # hoogstens vier tellen fill per zestien tellen
        if limit and t - self.fill_t > 240 / cue.bpm:
            return None  # een fill is leuk, maar een ritme dat blijft doorlopen maakt het licht te druk
        lit = t < self.h_end + 0.03
        step = (16 * (cue.beat // 4 - self.bar + 1) + cue.beat % 4 * 4 + int(cue.phase * 4 + 0.5)
                if self.bar is not None else -1)
        if name != self.h_name and age < 0.1 and 0 <= step < 48 and cue.section != "build" \
                and cue.drive > 0.5 and self.alone[step] > 0.5 and not self.vocal[step // 16]:
            return None                 # een losse stem of melodie boven een harde beat: de bas houdt de leiding
        if name != self.h_name and age < 0.1 and t - self.h_t > 0.05:
            self.h_name = name
            early = t - self.last_t < 0.95 / room
            hold = 0 < gap < 0.95 / room       # de volgende slag komt te snel om eerst donker te worden
            free = ([i for i in range(n) if t - self.h_used[i] > 0.95 / LAMP_HZ and i not in self.h_lamps] if n > 1
                    else [])
            if early and (not lit or not free):
                # te weinig lampen: het licht blijft gewoon staan
                self.h_end = max(self.h_end, t + gap) if lit and hold else self.h_end
            else:
                free = free or list(range(n))
                # nieuwe flits; binnen een ketting blijven aantal, kleur en felheid gelijk
                if not (early and lit):
                    near = self.pushing(cue) if cue.section == "build" else 0.0
                    self.h_k = many(n,
                            2 if n > 3 and (near > 0.6 and r.random() < 0.6 or w > 0.8 and r.random() < 0.3) else 1)
                    white = self.whiter(near) * s["white"] if cue.section == "build" else 0.0
                    c = pal[0] if cue.section == "build" else pal[(self.run_i // 4) % min(2, len(pal))]
                    self.h_col = ((c * (1 - white) + white) * (0.6 + 0.4 * max(w, near))
                            * (1 - white + white * self.power(s, near)))
                    self.last_t = t
                i = (self.run_from + self.run_dir * self.run_i) % n
                want = {"loop": i, "terug": abs((self.run_from + self.run_i) % max(1, 2 * n - 2) - (n - 1)),
                        "spiegel": (self.run_i // 2) % n if self.run_i % 2 else n - 1 - (self.run_i // 2) % n,
                        "overkant": (self.h_lamps[0] + n // 2 if self.h_lamps else i) % n}.get(self.run_move,
                            r.choice(free))
                order = sorted(free, key=lambda q: (abs(q - want), r.random()))
                self.h_lamps = order[:self.h_k]
                for q in self.h_lamps:
                    self.h_used[q] = t
                self.h_t, self.h_end = t, t + (gap + 0.03 if hold else min(0.14, 0.55 * gap) if gap else 0.14)
                self.run_i += 1
        x = max(0.0, t - self.h_end)
        if x > 60 / cue.bpm:          # al een tel niets meer te volgen: de gewone show neemt het over
            return None
        out = np.zeros((n, 3))
        if x < 0.2:
            out[[i for i in self.h_lamps if i < n]] = self.h_col * (np.exp(-x / 0.03) if x else 1.0)
        return out

    def boom(self, cue, n, pal, out):
        """Een zware klap midden in een rustig stuk: enkele lampen slaan fel aan en doven uit als de klank zelf. De rest zakt
        heel even en gloeit dan verder. In een rustige stijl is het een zachte aanzwelling in plaats van een klap."""
        key, age, w = cue.boom
        if key != self.boom_k:
            self.boom_k = key
            k = max(1, round(n / 3)) if n > 3 else 1
            free = [i for i in range(n) if i not in self.boom_l] or list(range(n))
            glow = out.max(1)       # op een lamp die al fel gloeit zie je de klap niet: neem de donkerste
            self.boom_l = sorted(free, key=lambda i: glow[i] + 0.25 * self.rng.random())[:k]
            self.boom_c = (self.boom_c + 1) % min(2, len(pal))
        soft = float(np.clip((0.5 - cue.club) / 0.3, 0, 1))
        on, stay = 0.18 * soft, 0.12 + 0.1 * soft
        x = (age / on if age < on
                else 1.0 if age < on + stay else float(np.exp(-(age - on - stay) / (0.3 + 0.3 * soft))))
        out = out * (1 - 0.55 * x * (1 - soft))
        c = pal[self.boom_c]
        lamps = [i for i in self.boom_l if i < n]
        out[lamps] = np.maximum(out[lamps],
                c / max(c.max(), 1e-3) * x * min(1.0, 0.65 + 0.35 * w) * (1 - 0.35 * soft))
        return out

    # --- gloed: rustig licht dat op de tel van lamp naar lamp vloeit -------
    def glowing(self, cue, busy):
        """Hoeveel gloed er past: vol als er niets flitst, en weg zodra de flitsen dicht op elkaar volgen."""
        want = 0.0 if busy else float(np.clip(1.25 - 1.2 * self.dense, 0, 1))
        # hoe rustiger het genre, hoe meer gloed er tussen de slagen blijft
        want = max(want, 0.5 * (1 - cue.heat))
        # even geen slag in een hard stuk: niet zwart blijven
        if not busy and cue.t - self.last_t > 0.8 and self.dense < 1.3:
            want = max(want, 0.6)
        c = self.s["contrast"]
        return want if c == 1 else want * (2 - c) if c > 1 else max(want, 0.6 * (1 - c))

    @staticmethod
    def softness(heat):
        """0 = dansmuziek, tot 1 = de rustigste genres."""
        return 0.4 + 0.6 * (1 - max(heat, 0) / GENTLE) if heat < GENTLE else 0.0

    def calm(self, cue, n, want):
        r, t = self.rng, cue.t
        dt = min(max(t - (self.g_t if self.g_t is not None else t), 0.0), 0.2)
        self.g_t = t
        self.lev += min(1.0, dt / 0.8) * (cue.level - self.lev)
        # deze regelaar geldt voor alle lampen samen: in zachtere genres mag je hem nooit zien springen
        slow = 1.5 * (1 - cue.heat)
        self.g += float(np.clip(want - self.g, -dt / (0.15 + slow), dt / (0.3 + slow)))
        busy = min(1.0, 0.6 * cue.pace + 0.4 * self.lev + 0.5 * cue.tension)
        beat = 60 / max(cue.bpm, 40)
        # het licht weet al waar het nummer naartoe gaat: het verzamelt zich voor een hoogtepunt en neemt op tijd gas
        # terug voor een rustig stuk
        self.le += (min(1.0, dt / 1.5)
                * ((max(cue.lean, 0.35 * cue.lean) if cue.section in ("groove", "break") else 0.0) - self.le))
        busy = min(1.0, max(0.0, busy + 0.15 * self.li + (0.22 if self.le > 0 else 0.12) * self.le))
        # rustig genre: alles trager en geleidelijker
        ease = ((1 + 1.3 * self.softness(cue.heat) * (1 - 0.3 * max(0.0, self.li))
                + 0.5 * max(0.0, -self.li)) / self.s["flow"])
        # tellen tussen twee zwellingen
        per = next(k
                for k in (1, 2, 4, 8,
                16) if k * beat >= (0.38 if busy > 0.7 else 0.45 if busy > 0.45 else 0.7) * (0.35 + 0.65 * ease))
        tick = cue.beat // per
        # ook mee met een nieuw akkoord
        now = tick != self.g_tick or cue.change > 0.6 and t - max(self.gt) > 0.3 * ease
        if now:
            self.g_tick = tick
            x = t - self.gt
            left = np.where(x < self.gup + self.ghold, self.gup + self.ghold - x, -(x - self.gup - self.ghold))
            # een lamp die nog lang zou blijven staan, is blijven hangen
            left = np.where((x < 0) | (left > 30), -99.0, left)
            old = [i for i in range(n) if i not in self.g_last] or list(range(n))
            # de lamp die het langst uit is of bijna klaar is
            i = min(old, key=lambda i: left[i] + r.uniform(0, 0.35))
            lights = self.glow_now(t)
            opts = ([c for c in self.scene.pal if np.abs(c - self.gc1[i] / max(self.gc1[i].max(), 1e-6)).max() > 0.1]
                    or list(self.scene.pal))
            lit = [self.gc1[j] / max(self.gc1[j].max(), 1e-6) for j in range(n) if j != i and left[j] > 0]
            used = [sum(np.abs(c - q).max() < 0.1 for q in lit) for c in opts]
            opts = [c for c, u in zip(opts, used) if u == min(used)]      # de kleur die nu het minst te zien is
            # zo brandt gemiddeld twee derde van de lampen
            life = max(1.0, 0.72 * n * per * beat)
            up = min((r.uniform(0.45, 0.65) if busy > 0.35 else r.uniform(0.9, 1.3)) * ease, 0.45 * life)
            self.gc0[i], self.gc1[i] = lights[i], r.choice(opts) * r.uniform(0.72, 1.0)
            self.gt[i], self.gup[i], self.gdown[i] = t, up, r.uniform(0.4, 0.6) * (1 if busy > 0.35 else 1.6) * ease
            self.ghold[i] = max(0.25, (life - up) * r.uniform(0.6, 1.25))
            self.g_last = (self.g_last + [i])[-max(1, n // 3):] if n > 1 else []
        deep = ((1 + 0.2 * self.le) * (0.72 + 0.28 * min(1.0, 1.3 * self.lev))
                * (1 if cue.look is None else 0.75 + 0.25 * cue.arc))
        return self.glow_now(t) * self.g * deep

    def stream(self, cue, n, glow):
        """Lange, rustige aanloop: het kleurverloop rolt als een golf door de lampen. Eerst traag, naar de drop toe sneller en
        voller, nooit als flits. Bij onbekende muziek telt hoe lang het al rustig is."""
        t, r = cue.t, self.rng
        dt = float(np.clip(t - self.st_t, 0, 0.1))
        self.st_t = t
        quiet = cue.section == "break" and not cue.run       # in de echte opbouw nemen de flitsen het over
        self.st_calm = self.st_calm + dt if quiet else 0.0
        c = cue.climb if cue.climb is not None else float(np.clip((self.st_calm - 7) / 35, 0, 0.7))
        # hoe langer het al rustig is en hoe meer er op een drop wijst, hoe meer het rolt
        if cue.climb is None and cue.omen is not None:
            c = min(c, 0.25 + cue.omen) if cue.omen < 0.45 else max(c, min(0.75, 0.9 * cue.omen))
        goal = float(np.clip(c / 0.15, 0, 1) * np.clip((cue.heat - GENTLE) / 0.1, 0, 1)) if quiet else 0.0
        self.st_k += float(np.clip(goal - self.st_k, -dt / 0.4, dt / 3))
        if self.st_k <= 0:
            return glow
        part = cue.beat // 32
        if part != self.st_part:            # elke acht maten kan de golf keren of breder worden
            self.st_part, self.st_dir, self.st_wide = part, r.choice((-1, 1)), r.choice((0.6, 0.8, 1.0))
        self.st_v += min(1.0, dt / 1.2) * (self.st_dir - self.st_v)
        self.st_w += min(1.0, dt / 2.5) * (self.st_wide - self.st_w)
        beats = 10 * (1 - c) + 4.5 * c        # zoveel tellen duurt een ronde
        self.st_p += self.st_v * dt * cue.bpm / 60 / beats * self.s["flow"]
        x = np.arange(n) / max(n, 1)
        wave = 0.5 + 0.5 * np.cos(2 * np.pi * (x * self.st_w - self.st_p))
        pal = self.pal[:3]
        m = len(pal)
        v = ((x * 0.7 - 0.8 * self.st_p) % 1) * m
        a, k = v.astype(int) % m, v % 1
        k = (k * k * (3 - 2 * k))[:, None]
        p, q = pal[a], pal[(a + 1) % m]
        p, q = p / np.maximum(p.max(1, keepdims=True), 1e-6), q / np.maximum(q.max(1, keepdims=True), 1e-6)
        mix, white = p * (1 - k) + q * k, p.min(1, keepdims=True) * (1 - k) + q.min(1, keepdims=True) * k
        low, top = mix.min(1, keepdims=True), mix.max(1, keepdims=True)
        # vloeiend van kleur naar kleur, en onderweg nooit bleek of zwakker
        mix = white + (1 - white) * (mix - low) / np.maximum(top - low, 1e-3)
        roll = mix / np.maximum(mix.max(1, keepdims=True), 1e-6) * ((0.16 + 0.84 * wave) * (0.7 + 0.3 * c))[:, None]
        k = 0.85 * self.st_k * min(1.0, self.s["builds"])
        # kleur en helderheid apart, zodat een kleurwissel in de gloed nooit als sprong te zien is
        mix = glow + k * (roll - glow)
        light = glow.max(1, keepdims=True) * (1 - k) + roll.max(1, keepdims=True) * k
        return mix / np.maximum(mix.max(1, keepdims=True), 1e-6) * light

    def sway(self, cue, n, pal, glow):
        """Rustig genre: hoe meer kracht de muziek heeft, hoe voller een lamp aanzwelt en hoe meer de rest wijkt. Het tempo van wisselen
        blijft rustig, ook in een refrein: geen sprong en geen opbouw zoals in dansmuziek. Alleen dansbare pop die zijn kracht het hele nummer
        volhoudt, gaat zacht mee op de tel. In een stil stuk zakt de gloed."""
        s, t, r, x, v, z = self.s, cue.t, self.rng, max(0.0, self.li), self.vi, self.zi * self.vi
        tame = float(np.clip((0.4 - s["intensity"]) / 0.3, 0, 1))        # de stand Calm: trager en zachter op de tel
        g = cue.edge * min(1.0, 1.6 * v)              # hoe harder er gespeeld wordt, hoe vlugger
        beat = 60 / max(cue.bpm, 40)
        # met weinig lampen krijgt elke lamp nog altijd de tijd om uit te doven
        rest = 1.7 / n
        per = next(k
                for k in (1, 2, 4, 8,
                16) if k
                * beat >= max(
                (1.05 + 0.5 * tame - 0.25 * x - 0.6 * z - 0.55 * g + 0.9 * (0.55 - self.pw)) / s["flow"],
                0.4, rest))
        tick = cue.beat // per
        go, self.sw_tick = tick != self.sw_tick, tick
        # stampende rock of pop: feller en korter, maar nog altijd geen flits
        brisk = float(np.clip((cue.heat - 0.22) / 0.26, 0, 1)) * min(1.0, s["beat"])
        # ook Calm ademt mee met een duidelijke beat
        zi = self.zi + (0.53 * tame if cue.zest > 0.4 and s["beat"] > 0.3 else 0.0)
        kick = (zi > 0.52 or brisk > 0.03) and v > 0.15 and cue.since_kick < 2.5 * beat
        rest = max(rest, (0.85 * tame) / 0.9)
        if kick:             # dansbaar of stampend nummer: elke echte kick licht een andere lamp op
            # ook in een zacht gemixt nummer moet je de kick zien
            v = max(v, 0.85 * self.zi, min(1.0, 0.55 + 0.4 * brisk))
            if zi > 0.52:
                # slagen tussen de tellen niet, tenzij er al even geen op de tel viel
                wait = (t - self.sw_k) / beat
                go = (cue.since_kick < 0.12 and t - self.sw_k > 0.9 * rest
                        and (wait > 0.6 and (cue.phase < 0.3 or cue.phase > 0.85) or wait > 1.4))
            else:
                # rap en rock: de kick valt waar ze wil, en dan volgt het licht
                go = cue.since_kick < 0.12 and t - self.sw_k > max(0.42, 0.9 * rest)
        if go:
            self.sw_k = t
            if v > 0.05 and cue.level > 0.12:
                free = [i for i in range(n) if i not in self.sw_last] or list(range(n))
                # stampen en klappen: op de tegentel twee lampen
                both = (2
                        if kick and n > 3 and (brisk > 0.5 or s["beat"] > 1.4 and not tame) and cue.beat % 2
                        and len(free) > 1
                        or not kick and n > 3 and self.pw > 0.72 and not tame
                        else 1)
                c = pal[r.randrange(len(pal))]
                for i in r.sample(free, min(len(free), many(n, both))):
                    self.sw_t[i], self.sw_c[i], self.sw_a[i] = t, c, r.uniform(0.85, 1.0) * (1
                            - 0.2 * z * (cue.beat % 2) * (1 - brisk))
                    self.sw_last = (self.sw_last + [i])[-max(1, n // 2):] if n > 1 else []
        a, up = t - self.sw_t, 0.24 - 0.11 * brisk + 0.2 * tame if kick else 0.5 - 0.12 * v - 0.16 * z - 0.16 * g
        # vloeiende muziek: langere golven, druk gespeelde muziek: kortere
        flow = 1.0 if kick else (1.2 - 0.5 * cue.busy) / s["flow"] ** 0.5
        up = up * flow
        rise, fall = np.clip(a / up, 0,
                1), np.clip(1
                - (a - up - 0.1) / ((1.4 - 0.35 * brisk) * beat if kick
                else (1.5 - 0.4 * x - 0.5 * z - 0.55 * g) * flow),
                0, 1)
        env = (np.where(a < up + 0.1, rise * rise * (3 - 2 * rise), fall * fall * (3 - 2 * fall)) * self.sw_a
                * ((0.96 - 0.3 * tame) * min(1.0, 0.5 + 0.5 * s["beat"]) if kick else min(1.0, 0.55 + 0.45 * v))
                * min(1.0, 4 * v)
                * (v > 0.02))
        deep = (0.58 * v + 0.3 * self.pw * cue.air * (1 - v) + (0.15 + 0.15 * brisk if kick else 0.1 * x + 0.12 * g)
                + 0.3 * max(0.0, -self.li))
        bed = glow * (1 - min(0.96, deep * (0.25 + 0.75 * s["contrast"])))
        k = env[:, None]
        self.sw_now = self.sw_c * k
        # stille stukken zacht, luide voluit
        light = np.minimum(1.0,
                np.maximum(bed.max(1, keepdims=True), k) * (1.1 - 0.68 * s["contrast"] ** 0.5 * (1 - self.pw)))
        mix = bed * (1 - k) + self.sw_c * k
        return mix / np.maximum(mix.max(1, keepdims=True), 1e-6) * light

    def drift(self, cue, n, pal, glow):
        """Zweverige muziek: het licht zweeft mee. Twee trage golven glijden door de kamer en vloeien in elkaar over, van kleur naar kleur en met
        genoeg donker ertussen. Hoe krachtiger de muziek, hoe hoger en vlugger de golven en hoe meer de zwellingen erbovenuit komen, maar
        nooit staat de hele kamer voluit."""
        dt = float(np.clip(cue.t - self.dw_t, 0, 0.1))
        self.dw_t = cue.t
        # stampende pop en rock houdt haar eigen puls
        hard = float(np.clip((cue.heat - 0.3) / 0.2, 0, 1))
        self.dw_k += min(1.0, dt / 3.0) * (cue.air * (1 - 0.7 * hard) - self.dw_k)
        p = min(1.0, self.pw / 0.8)
        # zweverig maar met kracht: vlugger, dieper en mee op de tel
        z = p * float(np.clip((cue.heat - 0.1) / 0.12, 0, 1))
        k = 0.9 * self.dw_k
        if k < 0.02:
            return glow
        # om de zestien maten mag de golf traag keren
        if cue.beat // 64 != self.dw_part:
            self.dw_part, self.dw_to = cue.beat // 64, self.rng.choice((-1, 1))
        self.dw_v += min(1.0, dt / 2.5) * (self.dw_to - self.dw_v)
        self.dw_p += self.dw_v * dt / (11 - 5 * p - 2 * z) * self.s["flow"]          # zoveel seconden duurt een ronde
        x, q = np.arange(n) / max(n, 1), self.dw_p
        one, two = (0.5 + 0.5 * np.cos(2 * np.pi * v) for v in (0.9 * x - q, 0.55 * x + 0.62 * q + 0.3))
        wave = (0.74 * one + 0.26 * two) ** (1.6 + 0.7 * z)
        # zacht op en neer op de tel, geen flits
        lift = 0.5 + 0.5 * math.cos(2 * math.pi * ((cue.beat % 2 + cue.phase) / 2 if cue.bpm > 118 else cue.phase))
        wave = np.minimum(1.0, wave * (1 + 0.25 * z)) * (1 - 0.42 * z * (1 - lift) * min(1.0, self.s["beat"]))
        v = ((0.5 * x - 0.35 * q) % 1) * len(pal)
        a, m = v.astype(int) % len(pal), (v % 1)[:, None]
        tint = fade(pal[a], pal[(a + 1) % len(pal)], m * m * (3 - 2 * m))
        tint = tint / np.maximum(tint.max(1, keepdims=True), 1e-6)
        light = 0.04 + 0.06 * p + (0.56 + 0.34 * p) * wave
        out = glow * (1 - k) + tint * (light * k)[:, None]
        return brightest(out, self.sw_now * min(1.0, 0.35 + 0.55 * p + 0.2 * z))

    def follow(self, cue, n, pal, glow, quiet):
        """Dansmuziek zonder beat: de lampen spelen de riff of melodie mee. Elke noot krijgt haar eigen lamp, gekozen op toon en plaats in de maat:
        komt de riff terug, dan komt het patroon terug. De gloed eronder wijkt, zodat je de noten ook echt ziet. Een noot zwelt vlug aan en
        dooft zacht uit: levendig, maar geen strobe."""
        t, r = cue.t, self.rng
        dt = float(np.clip(t - self.tn_p, 0, 0.1))
        self.tn_p = t
        goal = (cue.tune * float(np.clip((cue.heat - GENTLE) / 0.15, 0, 1))
                if quiet and not cue.dark and cue.gap < 0.5 else 0.0)
        self.tn_k += float(np.clip(goal * (1 - 0.35 * self.st_k) - self.tn_k, -dt / 0.4, dt / 1.2))
        if self.tn_k <= 0.02:
            return glow
        part = cue.beat // 64
        # na zestien maten een nieuwe verdeling, zodat het niet eindeloos hetzelfde blijft
        if part != self.tn_part:
            self.tn_part, self.tn_map = part, {}
        q, beat = cue.note, 60 / max(cue.bpm, 40)
        # een stil stuk zwelt zacht en volgt enkel de noten die eruit springen, een riff op volle kracht slaat aan
        hard = min(1.0, self.pw / 0.55)
        if (q and q[0] != self.tn_id and q[1] < 0.25 and self.tn_k > 0.15
                and t - self.tn_s > 0.16 + 0.3 * (1 - hard) * (1.4 - q[2])):
            self.tn_id = q[0]
            place = (int(q[3]), round((cue.beat % 8 + cue.phase - q[1] / beat) * 2) % 16)
            free = [i for i in range(n) if i not in self.tn_last] or list(range(n))
            i = self.tn_map.get(place)
            # nooit twee keer na elkaar dezelfde lamp
            if i is None or n > 1 and i == (self.tn_last or [None])[-1]:
                used = list(self.tn_map.values())
                i = min(free, key=lambda j: used.count(j) + 0.5 * r.random())
                self.tn_map[place] = i
            gap = min(1.2, t - self.tn_s) if self.tn_s > 0 else 0.5
            lamps = ([i]
                    + r.sample([j for j in free if j != i],
                    min(max(0, len(free) - 1), many(n, 1 + (q[2] > 0.85 and n > 4 and gap > 0.3)) - 1)))
            c = pal[int(q[3]) % len(pal)]
            for j in lamps:
                self.tn_t[j], self.tn_a[j], self.tn_c[j], self.tn_d[j] = t, 0.62 + 0.38 * q[2], c, float(
                        np.clip(1.5 * gap, 0.4, 1.3))
                self.tn_last = (self.tn_last + [j])[-max(1, n // 2):] if n > 1 else []
            self.tn_s = t
        x, up = t - self.tn_t, 0.07 + 0.13 * (1 - hard) + 0.05 * (1 - cue.heat)
        env = (np.where(x < up, np.clip(x / up, 0, 1), np.clip(1 - (x - up - 0.05) / self.tn_d, 0, 1) ** 1.6)
                * self.tn_a)
        return brightest(glow * (1 - (0.58 + 0.12 * hard) * self.tn_k * min(1.0, self.s["contrast"])),
                self.tn_c * (env * (0.62 + 0.38 * hard) * min(1.0, 2 * self.tn_k))[:, None])

    def glow_now(self, t):
        x = t - self.gt
        k = np.clip(x / self.gup, 0, 1)
        k = (k * k * (3 - 2 * k))[:, None]
        down = np.clip(1 - (x - self.gup - self.ghold) / self.gdown, 0, 1)[:, None]
        if self.heat < GENTLE:                 # dimmen, niet uitgaan
            down = 0.15 + 0.85 * down * down * (3 - 2 * down)
        return fade(self.gc0, self.gc1, k) * down

    def moments(self, cue, n, pal):
        """Bijzondere momenten in een rustig nummer. Zwelt een stem of melodie op, dan gloeien de helft van de lampen samen mee open, en bij een
        heel sterke aanzet allemaal: traag en net na elkaar, dus nooit een flits. Bij een korte drumsolo geeft elke slag een andere lamp een tik."""
        t, r = cue.t, self.rng
        dt = float(np.clip(t - self.mo_t, 0, 0.1))
        self.mo_t = t
        if self.s["intensity"] < 0.25 and cue.drum:           # de stand Calm krijgt geen tikken
            cue = replace(cue, drum=None)
        want = 1.0 if cue.drum and cue.drum[1] < 0.6 else 0.0
        self.solo += (want - self.solo) * min(1.0, dt / (0.12 if want else 0.6))
        self.top = max(self.top * math.exp(-dt / 0.6), cue.bloom)
        # gebeurt het vaak, dan is het niet meer bijzonder: dan moet het duidelijker zijn
        self.often *= math.exp(-dt / 25)
        voice = self.s["voice"]
        if (voice > 0.05 and cue.bloom > min(0.8, 0.35 + 0.2 * self.often) / max(0.6, voice)
                and t - self.bl_last > 2.8):
            # vlak na elkaar neemt de andere helft van de kamer het over
            lit = self.bl_order[:self.bl_n] if n > 1 else []
            self.bl_last, self.bl_n, self.often = t, 0, self.often + 1
            self.bl_order = sorted(r.sample(range(n), n), key=lambda i: i in lit)
            self.bl_c = [pal[r.randrange(len(pal))] for _ in range(n)]
        if t - self.bl_last < 0.9:                  # wordt het nog sterker, dan komen er lampen bij
            # de hele kamer samen is voor een zeldzaam moment: zwelt het telkens opnieuw aan, dan om de beurt een
            # helft
            for j in range(self.bl_n,
                    n if self.top > 0.8 and self.zi < 0.5 and self.often < 1.6 else max(1, (n + 1) // 2)):
                i = self.bl_order[j]
                self.bl_t[i], self.bl_a[i], self.bl_n = t + 0.09 * (j - self.bl_n), 0.6 + 0.4 * self.top, j + 1
        a = t - self.bl_t
        rise, fall = np.clip(a / 0.8, 0, 1), np.clip(1 - (a - 1.0) / 2.2, 0, 1)
        env = (np.where(a < 1.0, rise * rise * (3 - 2 * rise), fall * fall * (3 - 2 * fall)) * self.bl_a
                * (1 - 0.5 * self.zi)
                * min(1.0, 0.4 + 0.6 * voice))
        out = np.array(self.bl_c) * env[:, None]
        # een lamp krijgt nooit twee tikken vlak na elkaar
        ready = [i for i in range(n) if t - self.dr_t[i] > 0.4]
        if cue.drum and cue.drum[0] != self.dr_id and cue.drum[1] < 0.2 and ready:
            self.dr_id = cue.drum[0]
            free = [i for i in ready if i not in self.dr_last] or ready
            i, c = r.choice(free), pal[r.randrange(len(pal))]
            for i in [i] + r.sample([j for j in free if j != i], min(len(free), many(n, 1)) - 1):
                self.dr_t[i], self.dr_a[i], self.dr_c[i] = t, 0.7 + 0.3 * cue.drum[2], c
                self.dr_last = (self.dr_last + [i])[-max(1, n // 2):] if n > 1 else []
        b = t - self.dr_t
        tap = np.where(b < 0.06, np.clip(b / 0.06, 0, 1), np.clip(1 - (b - 0.18) / 0.5, 0, 1) ** 1.5) * self.dr_a
        return brightest(np.array(self.dr_c) * tap[:, None], out)

    def accent(self, cue, n, pal):
        """Rustige muziek: waar ze even op focust (een ander akkoord, een stem of toon die aanzwelt) wordt een lamp traag feller
        en dooft weer uit. Met meer spanning gaat dat sneller en sterker."""
        r, t = self.rng, cue.t
        if self.lv is None or t - self.lv[2] > 1:
            self.lv = [cue.level, cue.level, t]
        fast, slow, was = self.lv
        dt = max(0.0, t - was)
        fast, slow = fast + min(1, dt / 0.25) * (cue.level - fast), slow + min(1, dt / 4) * (cue.level - slow)
        self.lv = [fast, slow, t]
        swell = fast / (slow + 0.03) - 1
        power = float(np.clip(max((cue.change - 0.4) / 0.5, swell / 0.6), 0, 1))
        push = (max(cue.tension if cue.section in ("break", "build") else 0.0, cue.pace)
                * (1 - 0.8 * self.softness(cue.heat)))
        if power > 0.25 and t - self.ac_last > 1.8 - 1.2 * push and cue.section != "drop" and not cue.dark:
            self.ac_last = t
            free = [i for i in range(n) if t - self.ac_t[i] > self.ac_up[i] + self.ac_down[i]] or list(range(n))
            c = pal[r.randrange(min(2, len(pal)))]
            for i in r.sample(free, min(len(free), many(n, 1 + (n > 3 and power > 0.65)))):
                self.ac_t[i], self.ac_a[i], self.ac_c[i] = t, 0.8 + 0.2 * power, c
                c = pal[r.randrange(len(pal))] * 0.85   # een tweede lamp volgt in een eigen kleur
                self.ac_up[i], self.ac_down[i] = 0.7 - 0.5 * push, 2.6 - 1.7 * push
        x = t - self.ac_t
        up, down = np.clip(x / self.ac_up, 0, 1), np.clip(1 - (x - self.ac_up) / self.ac_down, 0, 1)
        env = np.where(x < self.ac_up, up * up * (3 - 2 * up), down * down)
        return self.ac_c * np.minimum(self.ac_a * env, 1)[:, None]

    # --- flitsen: de muziek kiest welke noten ------------------------------
    def new_scene(self, cue, pal):
        """Een nieuw deel van het nummer krijgt een nieuw beeld. Komt hetzelfde deel terug, dan meestal ook het beeld."""
        r, part = self.rng, (cue.look, (cue.beat // 4 - self.first) // 8 % 3)
        known = self.looks.get(part) if cue.look is not None else None
        if known is not None and r.random() < 0.8:
            self.scene = copy.copy(known)
            self.scene.duo = min(0.4, known.duo + 0.1)             # elke keer een stap verder
            self.scene.pal = np.array([pal[i % len(pal)] for i in range(len(known.pal))])
        else:
            self.scene = Scene(r, pal)
            self.looks[part] = self.scene
        self.scene_end = cue.beat // 4 + self.scene.bars
        self.scene_key = self.pal_key

    def pick(self, n, k, move):
        """Kiest k lampen, liefst niet dezelfde als daarnet."""
        r, last = self.rng, self.last
        if n == 1:
            return [0]
        if move == "buur":
            a = min(max(last + r.choice((-1, 1)), 0), n - 1)
            a = a if a != last else (last + 1 if last == 0 else last - 1)
        elif move == "overkant":
            half = [i for i in range(n) if (i < n / 2) != (last < n / 2)]
            a = r.choice(half)
        else:
            a = r.choice([i for i in range(n) if i != last])
        self.last = a
        out = [a]
        # veel lampen: een duidelijke vorm in plaats van losse stippen
        if k > 1 and n > 6 and move in ("buur", "spiegel", "overkant"):
            if move == "spiegel":
                near = sorted(range(n), key=lambda i: (min(abs(i - a), abs(n - 1 - i - a)), i))
            elif move == "buur":
                near = sorted(range(n), key=lambda i: (abs(i - a), i))
            else:
                near = sorted(range(n), key=lambda i: ((i < n / 2) != (a < n / 2), (i - a) % 2, abs(i - a)))
            return near[:k]
        if k > 1:
            if move == "spiegel" and n - 1 - a != a:
                out.append(n - 1 - a)
            rest = [i for i in range(n) if i not in out]
            r.shuffle(rest)
            out += rest[:k - len(out)]
        return out

    def read(self, cue, bar):
        """Leest de noten van de vorige, deze en de volgende maat: per 16e het deel van de score dat van de klank afhangt."""
        P = np.zeros((48, 4))
        plain = basic_pattern() * (0.35 + 0.65 * cue.drive)   # noten onbekend: zo hard als het nu klinkt
        for k in range(3):
            try:
                P[16 * k:16 * k + 16] = np.asarray(cue.pattern(bar + k - 1), float) if cue.pattern else plain
            except (IndexError, ValueError):
                pass  # voor het begin of na het einde klinkt er niets
        P = np.nan_to_num(P)
        som = P @ BAND
        near = np.maximum(np.r_[0, som[:-1]], np.r_[som[1:], 0])
        tel = (np.arange(48) % 4 == 0).astype(float)
        w = CHOOSE_W
        base = P @ w[:4] + w[4] * (som >= near) + w[8] * tel + CHOOSE_C
        self.alone, stut = voice_or_bass(P)
        self.vocal = [stut[max(0, 16 * k - 4):16 * k + 20].sum() >= 4 for k in range(3)]  # per maat: stem of bas
        return base, w[9] * som + w[10] * tel, som, np.array([self.rng.gauss(0, 0.25) for _ in range(48)])

    def scores(self, cue, s):
        """Hoe graag elke 16e een flits wil, gegeven hoe hard en luid het nu is. Boven nul flitst hij."""
        base, hard, _, luck = self.notes
        w = CHOOSE_W
        # een zacht stuk zonder harde beat krijgt een rem: daar beweegt de gloed, flitsen zijn voor echte klappen
        full = float(np.clip((self.lev - 0.6) / 0.2, 0, 1))
        drive = cue.drive
        z = base + hard * drive + (w[5] + HARDER) * drive + w[6] * self.lev + w[7] * cue.arc + luck
        # meer of minder nadruk op de tel zelf
        z = z + 0.9 * (s["beat"] - 1) * (np.arange(48) % 4 == 0) + 0.5 * self.wild
        # de bas leidt, tenzij de stem stottert
        z = z - np.where(np.repeat(self.vocal, 16), -0.4, 3.5) * self.alone * drive
        # rustig genre: alleen echte klappen
        soft = ((1 - (1 - s["genre"]) ** 0.5) * float(np.clip((0.4 - cue.club) / 0.4, 0, 1)) if s["genre"] < 1
                else float(np.clip((0.4 - cue.club) / 0.4, 0, 1)))
        if not cue.pulse or cue.section == "build" and not cue.flash:
            return np.full(48, -9.0)         # zonder hoorbare beat of zonder bewijs voor een opbouw: geen flitsen
        return self.sparse(z - 0.5 - 0.8 * (cue.section == "break") - 1.6 * (1 - s["energy"]) ** 1.5 - 5 * soft
                - 1.2 * (1 - full) * (1 - drive),
                cue)

    def sparse(self, z, cue):
        """Rustigere genres flitsen op minder slagen: per maat blijven alleen de sterkste over, liefst op de tel. Hoeveel dat er zijn hangt
        van het genre en de tijd af, niet van het tempo: een ballade die dubbel zo snel geteld wordt, mag niet dubbel zo druk worden."""
        if cue.heat > 0.95:
            return z
        out, step = np.full(48, -9.0), np.arange(16)
        # een loopje volg je noot voor noot
        side = np.where(step % 4 == 0, 0.0, np.where(step % 2 == 0, 1.2, 2.4)) * (1 - 0.8 * cue.riff)
        room = (1.2 * cue.riff * 240 / cue.bpm if cue.heat < GENTLE
                else (0.55 * min(1.0, cue.heat / 0.1) + 2.6 * cue.heat ** 2.2) * 240 / cue.bpm)
        for b in range(3):
            q = z[16 * b:16 * b + 16]
            keep = np.argsort(side - q)[:int(room + self.luck[b])]
            out[16 * b + keep] = q[keep]
        return out

    def flashes(self, cue, n, pal, s, room, busy, white=0.0):
        """Flitst op de gekozen noten. De tijd tot de volgende flits bepaalt de vorm: dicht op elkaar kort, ver uit elkaar lang."""
        r, t, beat = self.rng, cue.t, 60 / cue.bpm
        bar, step = cue.beat // 4, (cue.beat % 4) * 4 + int(cue.phase * 4)
        at = int(bar * 16 + step)
        if bar != self.bar:
            self.bar, self.notes = bar, self.read(cue, bar)
            self.luck = ((*self.luck[1:], self.rng.random()) if bar == self.bar0 + 1
                    else tuple(self.rng.random() for _ in range(3)))
            self.bar0 = bar
            if bar >= self.scene_end or self.scene_key != self.pal_key or bar < self.scene_end - 20:
                self.new_scene(cue, pal)
        if not isinstance(self.done, int) or at < self.done or at > self.done + 2:
            self.done = at - (cue.phase * 4 % 1 < 0.5)
        if at > self.done:
            self.done = at
            z = self.scores(cue, s)
            q = 16 + step
            on = z > 0
            self.dense = float(on[max(0, q - 8):q + 9].sum() / 4.25)
            # wit venster na de drop: eerst op elke tel, dan op halve en ten slotte op kwart tellen
            fast = (white > 0 and (self.alone[q] < 0.5 or self.vocal[1])
                    and step % (4 if white < 0.34 else 2 if white < 0.67 else 1) == 0)
            self.times = [x for x in self.times if t - x < 1]
            ok = not busy and t - self.last_t > 0.07 and len(self.times) < room
            if ok and (on[q] or fast):
                after = np.flatnonzero(on[q + 1:q + 17])
                gap = (after[0] + 1 if len(after) else 16) * beat / 4
                if white > 0:
                    gap = min(gap, beat / 2)
                flash_white = white > 0 and (not on[q] or r.random() < 0.85)
                hold, tail = ((0.12, 0.04) if flash_white
                        else (0.13, 0.09) if gap < 0.42 else (0.18, 0.17) if gap < 0.9 else (0.25, 0.32))
                hold = min(hold, 0.6 * gap)
                share = 0.33
                if flash_white:
                    duo = n > 3 and r.random() < (0.85 if white < 0.5 else 0.4)
                    # de eerste maten slaan het hardst in
                    k, amp = many(n, 1 + duo), self.power(s, 1 - 0.6 * white)
                else:
                    share = {"auto": 0.33, "1": 0.0, "25": 0.33, "50": 0.55, "100": 1.0}[s["size"]]
                    k = int(
                            np.clip(share * n + self.scene.duo - 2.2 * min(1 - cue.heat, 0.25) * (n > 3)
                            + r.gauss(0, 0.55 if n > 3 else 0.3) + (0.35 if z[q] > 2 else 0) + 0.5,
                            1, max(1, n - 1 if share < 1 else n)))
                    k = min(k, max(1, (n + 1) // 2)) if share < 0.5 else k
                    amp = 0.65 if z[q] < 0.6 and step % 4 and r.random() < 0.5 else 1.0
                rise = 0.02
                # zachter genre: de flits wordt een warme puls, tenzij er echt iets inslaat
                if not flash_white:
                    som = self.notes[2]
                    heavy = float(np.clip((som[q] / max(som[16:32].max(), 0.3) - 0.55) / 0.35, 0, 1))
                    # hoe dansbaarder, hoe meer klap de zwaarste slagen houden
                    soft = (1 - cue.heat) * (1 - 0.6 * heavy * min(1.0, cue.heat / 0.45))
                    amp, tail, rise = amp * (1 - 0.45 * soft), tail + 0.35 * soft, 0.02 + 0.16 * soft
                lamps = self.pick(n, k, self.scene.move)
                if self.wild and (self.mv_h.any() or self.motion.speed.max() > 25):
                    lamps = self.steer(lamps, n, t)
                if cue.heat < GENTLE:       # de donkerste lampen lichten zacht op, de rest verandert niet
                    amp, hold, tail, rise = 0.9, 0.9, 1.1, 0.7
                    light, rest = self.glow_now(t).max(1), t - self.gt
                    free = [i
                            for i in range(n) if t - self.ft[i] > 2.5
                            and (rest[i] > self.gup[i] + self.ghold[i] + self.gdown[i]
                            or self.gup[i] < rest[i] < self.gup[i] + self.ghold[i])]
                    # nooit een lamp die al aan het veranderen is
                    lamps = sorted(free, key=lambda i: light[i] + r.uniform(0, 0.25))[:many(n, 1)]
                if flash_white:
                    self.ft[self.fwhite] = -99
                still = [i for i in range(n) if t - self.ft[i] < self.fdur[i] + self.ftail[i] and i not in lamps]
                # de vorige lampen maken plaats: nooit de hele kamer tegelijk
                if cue.heat >= GENTLE and share < 1 and len(still) + k > max(1, (n + 1) // 2):
                    self.fdur[still] = np.minimum(self.fdur[still], t - self.ft[still])
                    self.ftail[still] = 0.04
                own = r.random() < self.scene.mix
                c = pal[0] if not len(self.scene.pal) else r.choice(self.scene.pal)
                for i in lamps:
                    col = np.ones(3) if flash_white else r.choice(self.scene.pal) if own else c
                    self.fcol[i], self.ft[i], self.fdur[i], self.ftail[i] = col * amp, t, hold, tail if s["strobe"] else max(
                            tail,
                            0.4)
                    self.fwhite[i], self.frise[i] = flash_white, rise
                if flash_white and not duo and n > 2 and s["size"] != "1" and r.random() < 0.75:
                    rest = [i for i in range(n) if i not in lamps and t - self.ft[i] > self.fdur[i]]
                    # een gekleurde lamp erbij: voller, maar niet witter
                    for i in r.sample(rest, min(len(rest), max(1, round(n / 6)))):
                        self.fcol[i], self.ft[i], self.fdur[i], self.ftail[i] = r.choice(self.scene.pal), t, min(
                                0.13,
                                0.7 * gap), 0.09
                        self.fwhite[i] = False
                self.last_t = t
                self.times.append(t)
        elif (not busy and not cue.pulse and cue.since_kick < 0.05 and cue.club > 0.3 and cue.drive > 0.5
                and t - self.last_t > 0.25):
            # onverwachte klap zonder beat
            self.fire(self.pick(n, many(n, 1), "random"), r.choice(self.scene.pal), t, 0.18, 0.17)
        return self.shine(t, s)

    def shine(self, t, s):
        """Het licht van de flitsen die nu bezig zijn."""
        x = t - self.ft
        env = np.clip(1 - (x - self.fdur) / self.ftail, 0, 1) * (x >= 0)
        env = env * np.where(self.frise > 0.03, np.clip(x / self.frise, 0, 1), 1)
        if not s["strobe"]:                     # zonder strobes zwelt een lamp aan in plaats van te flitsen
            env = env * np.clip(x / 0.12, 0, 1)
        return self.fcol * env[:, None]

    def open(self, cue, n, pal, s):
        """De klap op tel een van de drop: een of twee witte lampen, de andere vallen in kleur open en doven traag uit."""
        self.opened, self.ft[:] = True, -99
        self.scene.move = self.drop_move or self.scene.move
        # de eerste drop houdt nog iets achter
        a = self.pick(n, many(n, 1 if self.drops % 2 and s["drops"] < 1.5 or n < 4 else 2), "random")
        white = s["white"] > 0.05 and cue.big and cue.heat >= 0.7
        self.fire(a, np.ones(3) * self.power(s, 1) if white else self.scene.pal[0], cue.t, 0.16, 0.05)
        self.times.append(cue.t)
        self.after = (cue.t,
                np.array([self.scene.pal[i % len(self.scene.pal)] * (i not in a) for i in range(n)])
                * min(0.8, 0.3 * s["drops"]))
        self.bar, self.done = None, int(cue.beat * 4 + int(cue.phase * 4))

    def falling(self, cue, n):
        if self.after is None or len(self.after[1]) != n or cue.t - self.after[0] > 240 / cue.bpm:
            return np.zeros((n, 3))
        return self.after[1] * (1 - (cue.t - self.after[0]) * cue.bpm / 240) ** 2

    def white(self, cue, s):
        """Hoe ver het witte venster bij de drop gevorderd is (0..1], of 0 als er geen wit meer hoort. Duurt ongeveer vier seconden."""
        # een drop die niet hard blijft, was er geen
        if s["white"] < 0.05 or not cue.big or cue.heat < 0.7 or cue.drive < 0.3 and cue.since_drop > 0.6:
            return 0.0
        # drie tellen zonder kick: de drop is voorbij, dus het wit ook
        if cue.since_drop > 0.6 and cue.since_kick * cue.bpm > 180:
            return 0.0
        beats = max(4 if s["white"] * s["drops"] < 0.6 else 8,
                round((2.2 + 2.3 * s["energy"]) * min(1.0, 0.3 + 0.7 * s["white"]) * s["drops"] * cue.bpm / 60 / 4)
                * 4)
        x = cue.since_drop * cue.bpm / 60 / beats
        return max(0.02, x) if x < 1 else 0.0

    def fire(self, lamps, colour, t, dur, tail):
        for i in lamps:
            self.fcol[i], self.ft[i], self.fdur[i], self.ftail[i] = colour, t, dur, tail
            self.fwhite[i] = np.min(colour) > 0.9 * np.max(colour)
        self.last_t = t

    # --- opbouw en drop ----------------------------------------------------
    @staticmethod
    def whiter(q):
        """Hoeveel wit er in de opbouwflitsen zit: de opbouw begint in kleur en is halfweg wit."""
        return float(np.clip((q - 0.12) / 0.35, 0, 1))

    @staticmethod
    def power(s, q):
        """Helderheid van een witte flits. De instelling geldt gemiddeld: vroeg in een opbouw zachter, op de piek van de drop het felst."""
        return min(1.0, s.get("strobe_level", 1) * (0.75 + 0.85 * q))

    def knock(self, cue, n, pal, max_hz):
        """Een opbouw met een klap op elke tel vraagt geen strobes maar losse flitsen: telkens andere lampen, en naar de drop toe feller."""
        key = ("klap", cue.beat)
        if key == self.done or cue.phase > 0.5 or cue.t - self.last_t < 0.9 / max_hz:
            return
        self.done = key
        u = max(cue.run, cue.progress)
        self.ft[:] = -99
        self.fire(self.pick(n, many(n, 1 + (u > 0.5 and n > 3)), "random"),
                pal[cue.beat // 4 % len(pal)] * (0.6 + 0.4 * u), cue.t, 0.15, 0.12)

    def pushing(self, cue):
        """0..1: hoe ver het flitsende deel van de opbouw is. Een korte opbouw doorloopt zo toch alle stappen."""
        # op gehoor: niemand weet wanneer de drop valt, dus traag beginnen en versnellen
        if cue.to_drop is None:
            if not cue.flash:
                return cue.progress
            dt = cue.t - self.push_t
            if not 0 <= dt < 6:                # even twijfelen is geen nieuwe opbouw
                self.push_at, self.push_q, dt = cue.t, 0.0, 0.0
            self.push_t = cue.t
            run, near = (cue.t - self.push_at) * cue.bpm / 60, float(np.clip((cue.progress - 0.45) / 0.35, 0, 1))
            # de laatste versnelling valt aan het einde van een blok van 16 tellen; komt er dan geen drop, dan begint
            # ze opnieuw
            self.push_q = max(self.push_q - 0.4 * min(dt, 0.1),
                    0.2 + 0.45 * min(1.0, run / 20) + 0.35 * near * cue.swell ** 1.5)
            return self.push_q
        if not cue.flash:
            return cue.progress
        if self.push0 is None or not 0 <= cue.t - self.push_t < 1:
            self.push0 = max(cue.to_drop, 0.5)
        self.push_t = cue.t
        left = 1 - cue.to_drop / self.push0
        return float(np.clip(left if self.push0 * cue.bpm < 60 * 17 else max(cue.progress, left ** 2), 0, 1))

    def grade(self, cue):
        """Houdt bij hoe goed deze opbouw is tegenover een doorsnee opbouw, -1..1, en zegt of hij te zwak is om te flitsen. Volgt traag, want op
        gehoor verandert het oordeel onderweg. Enkel in dansmuziek: in rustige muziek zegt die maat niets."""
        dt, self.gd_t = cue.t - self.gd_t, cue.t
        g = (2 * cue.good - 1) * min(1.0, max(0.0, (cue.heat - 0.4) / 0.3))
        if cue.to_drop is not None:
            g = max(g, -0.5)                    # de drop komt er zeker: dan mag de opbouw hoogstens wat ingetogener
        self.gd = g if not 0 <= dt < 1 else self.gd + min(1.0, dt / 0.8) * (g - self.gd)
        self.faint = self.gd < (-0.55 if self.faint and 0 <= dt < 1 else -0.7)
        return self.faint

    def hush(self, cue, n, pal):
        """Na een valse top: alles uit, samen met de muziek. Daarna ademt er hoogstens een lamp per groep van zes heel zacht mee, zodat de echte
        drop de hele kamer nog kan doen openslaan. In echte stilte en in de laatste tellen voor de drop blijft het helemaal donker."""
        self.st_k, self.push0, self.done, self.fade, self.fade_t = 0.0, None, None, 0.0, cue.t
        self.ft[:] = -99
        out, left = np.zeros((n, 3)), 99.0 if cue.to_drop is None else cue.to_drop * cue.bpm / 60
        up = min(1.0, max(0.0, (cue.held - 1.5) / 3)) * min(1.0, max(0.0, (left - 1) / 2))
        if up <= 0 or cue.level < 0.1:
            return out
        x = cue.held / 8                        # elke twee maten neemt de volgende lamp het over
        for g in range(max(1, n // 6)):
            for k, w in ((int(x), 1 - max(0.0, x % 1 - 0.7) / 0.3), (int(x) + 1, max(0.0, x % 1 - 0.7) / 0.3)):
                i = (self.first + 3 * g + 5 * k) % n if n > 1 else 0
                out[i] = np.maximum(out[i],
                        pal[k % len(pal)] * w * up * (0.1 + 0.14 * min(1.0, cue.level + cue.bloom)))
        return out

    def build(self, cue, n, pal, s, calm, max_hz, strikes=None):
        """De spanning groeit mee met de muziek, in twee stappen. In de aanloop trekt de gloed zich even terug en komt dan lamp na
        lamp terug, feller en met een steeds snellere hartslag. In de opbouw zelf flitst het: van een keer per tel naar sneller,
        eerst in kleur en dan wit. Vlak voor de drop houdt het licht samen met de muziek de adem in."""
        p, t, r, x = cue.progress, cue.t, self.rng, cue.beat + cue.phase
        # de laatste tel is donker, tenzij de roffel doorloopt tot aan de drop: dan enkel een heel korte adem
        if cue.dark or (cue.to_drop is not None and cue.to_drop < (60 if strikes is None else 18) / cue.bpm):
            return np.zeros((n, 3)), True
        u = cue.run or p
        g = self.gd
        q = self.pushing(cue)
        if self.order is None or len(self.order) != n:
            self.order = r.sample(range(n), n)
        # het bed: lamp na lamp erbij, met een hartslag die dieper en sneller wordt
        bed, lit = np.zeros((n, 3)), max(1.0, n * (0.2 + 0.85 * u) * (1 + 0.2 * g))
        # van een slag per vier tellen naar een per twee, zonder sprong
        fast = min(1.0, max(0.0, (u - 0.3) / 0.1))
        white = 0.5 * u ** 3 * s["white"]
        size = ((0.33 + 0.65 * u if cue.run else 0.08 + 0.2 * p) if not cue.flash
                else max(0.12 + 0.26 * q, 0.6 - 2.4 * q))
        size *= 1 + 0.3 * g - 0.8 * max(0.0, -0.55 - g)       # een aanloop zonder flitsen blijft ook zacht
        turn = [pal[c % len(pal)] for c in (0, 1, 0, 2)]
        for j, i in enumerate(self.order):     # elke lamp een eigen kleur en slag: om de beurt, nooit allemaal gelijk
            # zacht op en neer, geen flits
            slow, quick = (0.5 + 0.5 * math.cos(2 * math.pi * (x / b + 0.5 * (j % 2))) for b in (4, 2))
            pulse = (1 - 0.4 * (1 - fast) * slow - 0.35 * fast * quick) * (1 - 0.12 * (j % 3))
            c = x / 8 + j / n                  # lamp na lamp schuift door naar de volgende kleur
            mix = min(1.0, max(0.0, (c % 1 - 0.8) / 0.2))
            tint = fade(turn[(j + int(c)) % 4], turn[(j + int(c) + 1) % 4], mix)
            bed[i] = (tint * (1 - white) + white) * float(np.clip(lit - j, 0, 1)) * size * pulse
        short = self.push0 is not None and self.push0 * cue.bpm < 60 * 17 and cue.to_drop is not None
        steps = ladder(cue.bpm / 60,
                max(max_hz, 3.5 + 2.5 * s["energy"] * q) if short or cue.to_drop is None else max_hz,
                1 if short else 0.5)
        rate = steps[min(int(q * (1 + 0.2 * g) * len(steps)), len(steps) - 1)]
        # op gehoor pas elke slag volgen als de drop echt dichtbij lijkt: eerst rustig opbouwen
        known = cue.to_drop is not None
        roll, sub = cue.step >= 2 and cue.flash, max(1, cue.step)
        if roll:                               # een roffel: strobes in precies hetzelfde tempo, zo vlug als het mag
            while sub > 1 and sub * cue.bpm / 60 > max(max_hz, 3.5 + 2.5 * s["energy"] * q) * 1.05:
                sub = sub / 2 if sub != 3 else 1
            rate, q = max(sub, 1), max(q, 0.35 if cue.step < 3 else 0.7)
        if (strikes is not None and not roll
                and (cue.dark
                or (known or q > 0.8 or 0 < 48 / cue.bpm / rate <= cue.hit[3])
                and (not short or 0 < cue.hit[3] <= 72 / cue.bpm / rate))):
            # de muziek speelt zelf een roffel: die volgen, met de rest wat donkerder
            self.done = None
            return brightest(strikes, bed * 0.45), True
        if not cue.flash and cue.step == 1 and cue.run + p > 0.05:
            self.knock(cue, n, pal, max_hz)
            # losse klappen: op elke klap een flits, terwijl de gloed eronder verder groeit
            pop = np.clip(1 - (t - self.ft - self.fdur) / np.maximum(self.ftail, 0.03), 0, 1)[:, None]
            bed = brightest(self.fcol * pop, bed * (0.8 - 0.25 * u))
        if not cue.flash:                      # de gewone gloed maakt plaats voor de aanloop
            if not cue.run:                    # niet zeker of er een drop komt: alleen zacht meegroeien
                self.fade, self.fade_t = 1.0, t
                return np.minimum(calm * (0.75 + 0.35 * min(1.0, p / 0.7)) + 0.5 * bed, 1), False
            self.fade, self.fade_t = float(np.clip(1 - 2.5 * u, 0, 1)), t
            return brightest(bed, calm * self.fade), False
        # de eerste flitsen zijn zacht en zwellen aan: hoe langer de opbouw, hoe geleidelijker
        gone = ((self.push0 - cue.to_drop if cue.to_drop is not None and self.push0 is not None else t - self.push_at)
                * cue.bpm / 60)
        full = (min(12.0, 0.6 * self.push0 * cue.bpm / 60) if cue.to_drop is not None and self.push0 is not None
                else 12.0)
        soft = 0.4 + 0.6 * float(np.clip(gone / max(full, 2.0), 0, 1))
        # de flitsen: zo snel als het moment vraagt; losse slagen in de muziek houden de versnelling niet tegen
        key = (rate, int(x * rate * 2 + 1e-6) // 2)
        if key != self.done:
            fresh = not isinstance(self.done, tuple) or key[1] != self.done[1] or key[0] == self.done[0]
            self.done = key
            if fresh and t - self.last_t > 0.9 / max(max_hz, rate * cue.bpm / 60):
                w = min(1.0, self.whiter(q) * (1 + 0.3 * g)) * s["white"]
                c = pal[0] * (1 - w) + w
                self.ft[:] = -99
                gap = 60 / cue.bpm / rate
                # naar de drop toe steeds vaker twee lampen tegelijk
                k = 2 if n > 3 and r.random() < 0.15 + 0.75 * q + 0.3 * g else 1
                k += n > 5 and k == 2 and r.random() < 1.5 * q * g       # en in een heel goede opbouw drie
                self.fire(self.pick(n, many(n, k), "random"),
                        c * soft * (0.7 + 0.3 * q) * (1 + 0.25 * g) * (1 - w + w * self.power(s, q)), t,
                        float(np.clip(0.42 * gap, 0.07, 0.15)), 0.03)
        on = (t - self.ft < self.fdur)[:, None]
        # de gloed wijkt geleidelijk voor de flitsen
        want, dt = float(np.clip(0.8 - 1.6 * max(u - 0.5, q), 0, 1)), t - self.fade_t
        self.fade = (min(want, 0.4) if not 0 <= dt < 0.5
                else self.fade + float(np.clip(want - self.fade, -dt / 0.5, dt / 0.8)))
        self.fade_t = t
        return np.where(on, brightest(self.fcol, bed), brightest(bed, calm * self.fade)), self.fade < 0.5
