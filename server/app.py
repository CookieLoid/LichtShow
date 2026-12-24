"""Lichtshow-server: audio binnen, analyse, lichtshow uit, bedieningspagina."""
import asyncio
import collections
import hashlib
import json
import math
import os
import re
import secrets
import ssl
import subprocess
import sys
import time
import traceback
from urllib.parse import urlparse

import numpy as np
import aiohttp
from aiohttp import WSMsgType, web

import analysis as A
import band
import genre
import meters
import moments
from lyrics import Lyrics
from names import Names
from journey import Trail
from hue import Hue, HueError
from media import Media, cover
from plans import Plans
from library import EXT, HEARD, REV, Entry, Heard, Learner, Library, is_sample, wave, same
from show import MODES, TUNE, Brake, Cue, Show, focus_pace
from spotify import Spotify, art_palette, song_key
import stages

DATA = os.environ.get("DATA_DIR", "/data")
MUSIC = os.environ.get("MUSIC_DIR", "/music")
PORT = int(os.environ.get("PORT", "8443"))
SIM = os.environ.get("SIMULATE", "") == "1"  # geen lampen, alleen het voorbeeld op de pagina
HERE = os.path.dirname(os.path.abspath(__file__))

VERSION = "0.1"
# Verandert er iets aan de pagina, dan herlaadt een pagina die nog openstaat zichzelf zodra ze weer verbonden is.
BUILD = hashlib.sha256(
        b"".join(open(os.path.join(HERE, "static", f), "rb").read()
        for f in sorted(os.listdir(os.path.join(HERE, "static"))))).hexdigest()[:12]

# Hoe de show eruitziet; hier bestaat ook een opgeslagen stemming uit. De regelaars uit TUNE staan in show.py
# uitgelegd.
LOOK = dict(TUNE, energy=0.7, size="auto", strobe=True, lasers=True, strobe_level=0.6, bright=[0.05, 1.0],
        palette="art",
            custom=["#ff0040", "#00c8ff", "#7a00ff"], saturation=1.0, lighting="own")
# Wat er op het podium van de pagina staat. Dit verandert niets aan de echte lampen, dus het hoort niet bij een
# stemming.
# set: welk podium, van de app of een eigen (zie stages.py)
STAGE = dict(crowd=True, performers=True, lasers=True, wall=True, smoke=True, decor=True, moving=True, motion="full",
        set="club")
MOTION = ("still", "gentle", "full")
LOCKED = dict(strobe=False, lasers=False)       # wat Focus vastzet, wat een pagina of sneltoets ook vraagt
DEFAULTS = dict(LOOK, stage=STAGE, focus=False, running=False, panic=False, source="auto", latency_ms=60, delay_ms=0,
        remember=True, lookup=False, lyrics=False, spotify_data=False, device="",
                advanced=False, autostart=False, stop_after=0, idle="glow", debug=False, lang="en")
PRESETS = {
    "Party": dict(LOOK, intensity=MODES["high"], energy=0.8),
    "Nightclub": dict(LOOK, genre=0.0, energy=1.0, strobe_level=0.75, palette="auto"),
    "Dinner": dict(LOOK, intensity=MODES["calm"], bright=[0.1, 0.6]),
    "Gaming": dict(LOOK, intensity=MODES["soft"], size="25", bright=[0.15, 0.7]),
}


PALETTES = 12                   # zoveel eigen kleurenreeksen kun je bewaren


def palettes(d):
    """Enkel geldige kleurenreeksen, met een naam van hoogstens 30 tekens en nooit meer dan PALETTES."""
    out = {}
    for name, c in (d.items() if isinstance(d, dict) else ()):
        name, c = str(name).strip()[:30], clean(dict(custom=c)).get("custom")
        if name and c and (name in out or len(out) < PALETTES):
            out[name] = c
    return out


def modern(d):
    """Zet instellingen van voor versie 0.1 om: stijl en witte strobes werden plaatsen op een balk."""
    d = dict(d)
    mode, white = d.pop("mode", None), d.pop("strobe_white", None)
    if mode == "club":
        d.setdefault("genre", 0.0)
    if mode == "ambient":
        d.setdefault("intensity", MODES["calm"])
    elif mode and d.get("strobe") is False:
        d.setdefault("intensity", MODES["soft"])
        d["strobe"] = True
    if white is False:
        d.setdefault("white", 0.0)
    # een flits groeit nu naar de drop toe: met de oude waarde zie je het begin van een opbouw niet
    if d.get("strobe_level", 1) < 0.5:
        d["strobe_level"] = 0.5
    return d


def number(v):
    """Een echt, eindig getal, of None. NaN, oneindig en absurd grote getallen zouden elke lamp stilleggen."""
    try:
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    except OverflowError:
        return None


def clean(d):
    """Laat alleen geldige instellingen door."""
    out = {}
    num = dict(intensity=(0, 1.3), softness=(0, 1), white=(0, 1), genre=(0, 1), beat=(0, 2), flow=(0.4, 2),
            builds=(0, 2), drops=(0, 2), contrast=(0, 2), voice=(0, 2),
               energy=(0, 1), strobe_level=(0.1, 1), saturation=(0, 1), latency_ms=(-500, 1000), delay_ms=(0, 1500),
                   stop_after=(0, 240))
    opt = dict(lighting=("own", "festival"), size=("auto", "1", "25", "50", "100"),
            palette=("auto", "art", "custom"), source=("auto", "pc", "gsm"), idle=("glow", "dim", "off"),
            lang=("en", "nl", "fr", "de"))
    for k, v in d.items():
        if k in num and number(v) is not None:
            out[k] = min(max(number(v), num[k][0]), num[k][1])
        elif k in opt and v in opt[k]:
            out[k] = v
        elif (k in ("strobe", "running", "panic", "remember", "lookup", "spotify_data", "advanced", "autostart",
                "debug", "lasers", "lyrics", "focus")
                and isinstance(v, bool)):
            out[k] = v
        elif k == "stage" and isinstance(v, dict):
            q = {a: b
                    for a, b in v.items() if a in STAGE
                    and (b in MOTION if a == "motion"
                    else isinstance(b, str) and re.fullmatch(r"[a-z0-9]{2,20}", b) is not None if a == "set"
                    else isinstance(b, bool))}
            if q:
                out[k] = q
        elif k == "device" and isinstance(v, str) and len(v) <= 120:
            out[k] = v
        elif k == "bright" and isinstance(v, list) and len(v) == 2 and all(number(q) is not None for q in v):
            lo, hi = sorted(min(max(float(q), 0), 1) for q in v)
            out[k] = [lo, hi]
        elif k == "custom" and isinstance(v, list) and 1 <= len(v) <= 6:
            if all(isinstance(c, str) and len(c) == 7 and c[0] == "#"
                   and all(h in "0123456789abcdefABCDEF" for h in c[1:]) for c in v):
                out[k] = v
    return out


HUSH = 60                   # zo lang na het laatste geluid geldt stilte als deel van het nummer
PARTS = {"break": 0, "build": 1, "groove": 2, "drop": 3, "stil": 4}


def scene(cue, picture="", extra=None):
    """Wat het podium op de pagina naast de lampen nodig heeft: welk deel, hoe ver de opbouw is, de plaats in de maat, hoe lang de drop
    geleden is, hoe voluit de show mag, het tempo, of het een grote drop was, het beeld dat bij de tekst van dit moment hoort, en hoe luid het nu is
    tegenover de luide stukken van het nummer (zo weet het orkest wie er meespeelt), en wat de andere lampen op het podium doen (fixtures.py)."""
    return [PARTS.get(cue.section, 2), round(100 * min(1.0, max(cue.progress, cue.run))),
            round(cue.beat + cue.phase, 2), round(min(cue.since_drop, 99.0), 2),
            round(100 * cue.heat), round(cue.bpm), int(cue.big), picture,
                round(100 * min(1.0, max(0.0, float(cue.level)))), extra]


class Demo:
    """Speelt een zelfgemaakt nummer van een minuut af op zes denkbeeldige lampen, met de show en de instellingen van dit moment."""

    song = None

    @classmethod
    def load(cls):
        """Rekent het demonummer een keer uit. Dat duurt even, dus niet in de lus van de lampen."""
        F = np.load(os.path.join(HERE, "demo.npz"))["F"].astype(np.float32)
        e = Entry(dict(id="demo", title="Demo", artist="", source="bestand", genre="techno",
                analysis=A.analyse_track(F)),
                None)
        e._F = F
        cls.song, cls.dur = e.ready(), len(F) / A.FPS

    def __init__(self):
        if self.song is None:
            self.load()
        self.show, self.t = Show(5), 0.0

    def frames(self, s):
        """De volgende twee beelden, en wat de show daar doet."""
        out, lasers = [], []
        for _ in range(2):
            self.t += 1 / A.FPS
            cue = Cue(t=self.t, **self.song.cue(self.t % self.dur))
            cue.heat = 0.95
            out.append(
                    (np.clip(self.show.render(cue, 6, dict(s, panic=False), None), 0, 1) * 255).astype(int).tolist())
            lasers.append(self.show.beam)
        self.aim = self.show.motion.aim
        return out, self.show.doing(cue), scene(cue, extra=self.show.extra.now), lasers if any(lasers) else None


class Examples:
    """Dezelfde muziek op hetzelfde moment, in elk van de vier standen: het echte algoritme, zodat je op de knoppen ziet wat het verschil is.
    Speelt er niets, dan gebruiken ze het demonummer."""

    def __init__(self):
        self.shows, self.t, self.out = [Show(7, rig=False) for _ in MODES], 0.0, collections.deque(maxlen=60)

    def step(self, cue, n, s, art, now, like):
        self.t += 0.04
        if cue.section == "stil":
            if Demo.song is None:
                return
            cue, art = Cue(t=self.t, **Demo.song.cue(self.t % Demo.dur)), None
            cue.heat = 0.95
        elif s["running"]:
            # dezelfde kleuren als de echte lampen, dan zie je enkel het verschil in intensiteit
            for w in self.shows:
                w.song, w.pals, w.pal0, w.pal_step, w.pal_key = like.song, dict(
                        like.pals), like.pal0, like.pal_step, like.pal_key
        s = dict(s, panic=False)
        self.out.append((now,
                [(np.clip(w.render(cue, n, dict(s, intensity=v), art), 0, 1) * 255).astype(int).tolist()
                for w, v in zip(self.shows, MODES.values())]))

    def at(self, late):
        return next((q for t, q in reversed(self.out) if t <= late), None)


class Core:
    def __init__(self):
        os.makedirs(DATA, exist_ok=True)
        self.path = os.path.join(DATA, "config.json")
        try:
            with open(self.path, encoding="utf8") as f:
                c = json.load(f)
        except FileNotFoundError:
            c = {}
        self.cfg = c
        c.setdefault("key", secrets.token_hex(6))
        c.setdefault("cookie", secrets.token_urlsafe(32))
        c.setdefault("presets", PRESETS)
        c["palettes"] = palettes(c.get("palettes"))
        c.setdefault("hue", {})
        c.setdefault("spotify", {})
        if c.get("versie", 1) < 3:              # eenmalig: instellingen van voor versie 0.1 omzetten
            c["presets"] = {k: {**LOOK, **modern(v)} for k, v in c["presets"].items()}
            c["settings"] = modern(c.get("settings", {}))
            c["versie"] = 3
        # wie al een bridge gekoppeld heeft, krijgt geen uitleg voor beginners
        c.setdefault("setup", bool(c["hue"].get("user")))
        # eenmalig: de eigen namen van de app in het Engels
        old = {"Feest": "Party", "Nachtclub": "Nightclub", "Gamen": "Gaming"}
        if any(k in c["presets"] and v not in c["presets"] for k, v in old.items()):
            c["presets"] = {old[k] if k in old and old[k] not in c["presets"] else k: v
                    for k, v in c["presets"].items()}
        self.s = c["settings"] = {**DEFAULTS, **clean(c.get("settings", {})), "panic": False}
        self.s["stage"] = {**STAGE, **self.s["stage"]}
        # ook na een herstart blijft alles vast, en blijft gekend wat er terug moet komen
        if self.s["focus"]:
            c["before"] = {**{q: self.s[q] for q in LOOK}, **self.only_look(c.get("before"))}
            self.s.update(LOCKED)
        else:
            c.pop("before", None)
        self.save()
        self.hue = Hue(c["hue"], self.save)
        self.sp = Spotify(c["spotify"], self.save)
        self.sp.find = lambda *q: self.lib.alias(*q)
        self.lib = Library(os.path.join(DATA, "tracks"), c.get("music") or MUSIC)
        self.stages = stages.Stages(os.path.join(DATA, "stages.json"))
        self.plans = Plans(os.path.join(DATA, "plans"))  # Spotify's eigen analyse, via Spicetify
        self.learn = Learner()
        self.live = {"pc": A.Live(), "gsm": A.Live()}
        self.bars = {"pc": meters.Meters(), "gsm": meters.Meters()}
        self.show, self.lock = Show(), None
        self.brake, self.brake_t = Brake(), 0.0         # Focus: de laatste rem, vlak voor de echte lampen
        self.colours, self.cue, self.known = np.zeros((6, 3)), Cue(), None
        self.frames = []                    # de laatste beelden, voor het podium op de pagina
        # en wat er verder op dat podium gebeurt, even laat als de lampen
        self.scenes = collections.deque(maxlen=100)
        self.demos, self.demo = set(), None  # pagina's die het demonummer willen zien
        # pagina's die de vier standen tonen
        self.viewers, self.examples, self.trial, self.odd = set(), Examples(), Examples(), False
        # wanneer er laatst geluid was terwijl Spotify speelt; sinds wanneer de server draait
        self.heard_t, self.t0 = time.monotonic(), time.time()
        self.loud_t = time.monotonic()
        self.age = self.age_t = 0.0             # hoeveel seconden muziek deze show al duurt
        # zelf gestopt? dan start de show niet vanzelf opnieuw in hetzelfde nummer
        self.by_hand, self.quiet_t = False, time.monotonic()
        # na een fout: tot wanneer alleen het gehoor telt; welke fouten al gemeld zijn
        self.by_ear, self.told = 0.0, set()
        self.calib = None       # lopende of laatste meting van de speakervertraging
        self.queue = []         # berekend licht dat nog op een trage speaker wacht
        self.holds, self.clients, self.tasks = {}, set(), set()
        self.heat = 0.74
        self.sp_seen, self.learn_src, self.pairing, self.trail_id = 0, None, None, None
        self.last_ent, self.other, self.good, self.again = None, set(), (None, 0), 0.0
        self.lock_t = -99.0  # wanneer het huidige nummer begon
        self.watch = {}
        self.ears = {k: genre.Ear() for k in self.live}     # genre van muziek die nog niemand kent
        self.names = Names(os.path.join(DATA, "genres.json"))
        # wie er op het podium staat, en wat de pagina daarvan al weet
        self.band, self.shown = band.Band(), None
        self.lyrics = Lyrics(os.path.join(DATA, "lyrics.json"))
        self.spot = None     # (nummer, positie, moment, speelt) van de vorige keer, om spoelen te merken
        self.part, self.part_t = None, -99.0  # wat er al gehoord is van een nummer dat nog niet helemaal gekend is
        self.jump_t = -99.0  # wanneer er het laatst gespoeld werd, of een ander nummer begon
        self.new_t = -99.0   # wanneer Spotify het laatst naar een ander nummer ging
        self.agent = {}         # wat het pc-programma beluistert
        self.fail, self.wrong, self.mine = 0, False, (None, 0, None, None)
        # titel, artiest en id die nu spelen, en een seintje als dat verandert
        self.on, self.turn = None, asyncio.Event()
        self.taught = -99.0  # laatste keer dat een plan bijleerde
        self.pulse_t = -99.0    # laatste keer een echte beat
        self.beat_key, self.beat_s, self.beat_at = None, 0.0, None  # hoelang wat er nu speelt al een beat had
        self.media, self.agent_ws = Media(), None  # video of andere speler op de pc
        self.heard = -99.0  # wanneer er het laatst geluid was
        self.felt = None    # het laatste oordeel over genre en energie

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(self.cfg, f, indent=1)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def spawn(self, coro):
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    def tell(self, where, e):
        """Reports a fault in the log, each kind once."""
        if (where, repr(e)) not in self.told:
            self.told.add((where, repr(e)))
            traceback.print_exception(e)
            print("Fault in", where, "| song:", self.known, flush=True)

    async def keep(self, loop):
        """A background loop never stays down: after a fault it starts again a second later."""
        while True:
            try:
                return await loop()
            except asyncio.CancelledError as e:
                # a page that drops out can cancel what it shares; only stopping the app may end the loop
                if asyncio.current_task().cancelling():
                    raise
                self.tell(loop.__name__, e)
            except Exception as e:
                self.tell(loop.__name__, e)
            await asyncio.sleep(1)

    def source(self, now):
        """Naam van de actieve audiobron, of None. De gekozen bron gaat voor, de andere springt in."""
        order = ("gsm", "pc") if self.s["source"] == "gsm" else ("pc", "gsm")
        return next((k for k in order if not self.live[k].silent(now)), None)

    def audio(self, kind, x, now):
        lv = self.live[kind]
        lv.floor = 0.75 if self.s["genre"] < 0.3 else 0.0
        first, rows = lv.push(x, now)
        self.bars[kind].feed(x)
        if kind == "pc" and self.media.shown(now, self.sp.playing):
            self.media.audio(lv.time_of(first), rows, A.FPS, lv.last_drop)
        if kind == self.source(now) and self.sp.playing and self.s["remember"] and self.from_spotify(kind, now):
            if self.learn_src != kind:  # nooit twee bronnen in een stuk mengen
                self.learn_src = kind
                self.learn.cut()
            self.learn.audio(lv.time_of(first), rows)

    def from_spotify(self, kind, now):
        """Is dit zeker het geluid van Spotify? Alleen dan mag de app er een Spotify-nummer uit leren."""
        if self.wrong:
            return False
        return (kind == "gsm"
                or self.agent.get("app") == "spotify" and self.agent.get("state") == "ok"
                and now - self.agent["t"] < 30)

    def entry(self):
        """Analyse van het nummer dat Spotify speelt: je eigen bestand met dezelfde titel en lengte, of wat er eerder geleerd is.
        Je eigen bestand is volledig, zuiver en weet zijn genre. Alleen als het een andere versie blijkt, telt wat er geleerd is."""
        t = self.sp.track
        if not t:
            return None
        if self.mine[:2] != (t["id"], self.lib.gen) or self.mine[3] != (t["name"], t["artist"]):
            self.mine = (t["id"], self.lib.gen, self.lib.own(t["name"], t["artist"], t["dur"]),
                    (t["name"], t["artist"]))
        e, own = self.lib.items.get("spotify:" + t["id"]), self.mine[2]
        if e:
            return own if own and t["id"] not in self.other and not e.meta.get("anders") else e
        # de analyse van Spotify zelf, enkel als je dat wilt
        plan = self.plans.items.get(t.get("real") or t["id"]) if self.s["spotify_data"] else None
        if self.part and self.part.tid == t["id"] and self.sp.position(time.monotonic()) < self.part.until - 2:
            plan = self.part                # dit stuk is al eens gehoord
        if t["id"] in self.other:
            return plan
        return own or plan

    def fits(self, sc):
        """Het geluid past bij je eigen bestand. Een paar keer duidelijk raak: dan is het dezelfde versie, en stoort later hooguit ander geluid."""
        tid = self.sp.track["id"]
        self.good = (tid, (self.good[1] if self.good[0] == tid else 0) + (sc > 0.5))
        if self.good[1] >= 4:
            self.other.discard(tid)

    async def heard_before(self, now):
        """Teruggespoeld in een nummer dat nog niet helemaal gekend is: gebruik wat er al van gehoord is."""
        t, pos = self.sp.track, self.sp.position(now)
        if not self.s["remember"] or self.learn.track is None or self.learn.track["id"] != t["id"] or now - self.part_t < 4 \
                or self.part and self.part.tid == t["id"] and pos < self.part.until - 2:
            return
        self.part_t = now
        v = await asyncio.to_thread(self.learn.ahead, pos)
        if v and v[1] > 0.3 and v[2] - pos > 15:
            a = await asyncio.to_thread(self.lib.work, A.analyse_track, v[0])
            e = await asyncio.to_thread(Heard(t, v[0], a, v[2]).keep, True)
            if self.sp.track and self.sp.track["id"] == t["id"]:
                self.part = e

    def clock(self):
        """(entry, tijdstip van 0:00, 'klok') volgens Spotify; de mediaan dempt de schommelingen.
        None als er van dit nummer nog geen analyse is, bijvoorbeeld omdat Spotify net naar een ander nummer ging."""
        ent = self.entry()
        if ent is None:
            return None
        o = (self.learn.offs[-7:]
                if self.learn.track and self.sp.track and self.learn.track["id"] == self.sp.track["id"] else [])
        nul = self.sp.pos_t - self.sp.pos
        mid = -float(np.median(o)) if o else nul
        # net gespoeld: de oude metingen tellen niet meer
        return ent, (nul if abs(mid - nul) > 1.5 else mid), "klok"

    def jumped(self, now):
        """Er is gespoeld: volg meteen de nieuwe plek. Het geluid van daarvoor zegt niets meer over waar we nu zijn."""
        self.jump_t = now
        self.lock = self.clock()
        self.learn.jumped(now)
        for lv in self.live.values():
            if self.sp.position(now) < 10:      # van voor af aan: ook het verhaal begint opnieuw
                lv.trail = Trail(lv.trail.song + 1)
            lv.fresh()

    def moved(self, now):
        """Is er in het nummer gespoeld? Geldt ook voor een nummer dat de app nog niet kent."""
        t, on, pos, old = self.sp.track, self.sp.playing, self.sp.position(now), self.spot
        same = bool(t and old and old[0] == t["id"])
        # op pauze: onthoud waar het stopte
        self.spot = (t and t["id"], pos if on or not same else old[1], now, on)
        if not same or not on:
            return False
        # pauzeren en hervatten komt soms seconden later binnen
        return abs(pos - old[1] - (now - old[2]) * old[3]) > (2 if old[3] else 8)

    # --- nummerherkenning -------------------------------------------------
    async def matcher(self):
        """Houdt bij welk bekend nummer speelt en op welke positie."""
        miss = 0
        while True:
            try:
                # een ander nummer: niet wachten op de volgende ronde
                await asyncio.wait_for(self.turn.wait(), 1.5)
            except TimeoutError:
                pass
            self.turn.clear()
            try:
                now = time.monotonic()
                if self.sp.seen != self.sp_seen or (self.learn.track and not self.sp.track):
                    self.sp_seen = self.sp.seen
                    tid = self.sp.track and song_key(self.sp.track["name"], self.sp.track["artist"])
                    if tid and tid != self.trail_id:  # een nieuw nummer begint aan een nieuw verhaal
                        self.trail_id = tid
                        self.jump_t = self.new_t = now       # wat er net nog klonk, was het vorige nummer
                        for lv in self.live.values():
                            lv.trail = Trail(lv.trail.song + 1)
                            lv.fresh(min(max(self.sp.position(now), 0), 10), new=True)
                    tr = self.sp.track if self.sp.playing else None
                    old = self.lib.items.get("spotify:" + tr["id"]) if tr else None
                    done = self.learn.spotify(tr, self.sp.pos, self.sp.pos_t, old and old.F)
                    if done and self.s["remember"]:
                        t, F = done
                        # ook een andere versie heeft hetzelfde genre
                        own = self.lib.own(t["name"], t["artist"], t["dur"])
                        diff = bool(own) and not await asyncio.to_thread(same, F, own.F)
                        (self.other.add if diff else self.other.discard)(t["id"])
                        await asyncio.to_thread(self.lib.add, "spotify:" + t["id"], t["name"], t["artist"],
                                "spotify", F, heard=HEARD,
                                                anders=diff, genre=own.meta.get("genre", "") if own else "")
                src = self.source(now)
                pid = self.sp.track and self.s["spotify_data"] and (self.sp.track.get("real") or self.sp.track["id"])
                if pid and pid not in self.plans.items:
                    await asyncio.to_thread(self.plans.load, pid)
                if self.sp.playing and self.sp.track:
                    known = self.entry()
                    if known is None or known.meta["source"] == "plan":
                        await self.heard_before(now)
                ent = self.entry() if self.sp.playing else None
                if ent and ent.meta["source"] != "plan" and ent.meta.get("rev") != REV and ent is not self.last_ent:
                    ent = await asyncio.to_thread(self.lib.renew, ent)  # het nummer dat speelt krijgt voorrang
                if ent is not self.last_ent:
                    self.last_ent, self.fail, self.wrong = ent, 0, False
                    self.lock_t = self.jump_t = now
                    self.lock = None
                    if ent:  # meteen beginnen met de analyse op voorhand; het geluid stelt straks alleen fijn bij
                        if ent._F is None:
                            await asyncio.to_thread(ent.keep, True)
                        self.lock = self.clock()
                # het nummer dat speelt, krijgt een nieuwe analyse het eerst, ook als het op gehoor herkend is
                if self.lock and self.lock[0].meta["source"] != "plan":
                    was = self.lock[0]
                    now_e = self.lib.items.get(was.meta["id"])
                    if now_e and now_e.meta.get("rev") != REV:
                        now_e = await asyncio.to_thread(self.lib.renew, now_e)
                    if now_e and now_e is not was:
                        if now_e._F is None:
                            await asyncio.to_thread(now_e.keep, True)
                        if self.lock and self.lock[0] is was:
                            self.lock = (now_e, *self.lock[1:])
                        if self.last_ent is was:
                            self.last_ent = ent = now_e
                playing = self.lock and self.lock[0]
                for e in list(self.lib.items.values()):
                    if e._F is not None and e is not ent and e is not playing:
                        e.keep(False)
                if ent and ent._F is None:
                    await asyncio.to_thread(ent.keep, True)
                if ent and ent.meta["source"] == "plan":  # exacte stand uit Spotify zelf
                    self.lock, self.fail, self.wrong = self.clock(), 0, False
                    if (src and self.from_spotify(src, now) and now - self.taught > 4 and self.learn.track
                            and (self.learn.track.get("real") or self.learn.track["id"]) == ent.tid):
                        self.taught = now  # wat al te horen was, leert het plan wat er nog komt
                        v = self.learn.view()
                        new = v and await asyncio.to_thread(ent.teach, *v)
                        if new and self.sp.track and (self.sp.track.get("real") or self.sp.track["id"]) == new.tid:
                            self.plans.put(new.tid, new)
                            self.last_ent, self.lock = new, (new, *self.lock[1:])
                    continue
                if src is None:
                    # geen geluid: enkel op de klok van Spotify
                    # viel het geluid net weg, dan is er wellicht gepauzeerd: wacht op bericht van Spotify
                    self.lock = self.clock() if ent and now - self.heard > 2 else None
                    continue
                lv = self.live[src]
                span = min(10.0, now - (self.jump_t if ent else self.new_t) - 0.5)
                if span < 6 and not ent:
                    # te kort na een wissel: anders herkent de app het nummer van daarnet opnieuw
                    self.lock = None
                    continue
                if span < 6 and self.lock and self.lock[2] == "klok" and not lv.silent(now):
                    self.lock = self.clock()     # nog te weinig gehoord sinds het spoelen om te vergelijken
                    continue
                L = lv.F[-int(max(span, 6) * A.FPS):].copy()
                t0 = lv.time_of(lv.count - len(L))
                if lv.silent(now) or len(L) < 6 * A.FPS:
                    self.lock = None
                    continue
                own = (self.mine[2] if self.sp.playing and self.sp.track and self.mine[0] == self.sp.track["id"]
                        else None)
                if own and ent is not own and self.mine[0] in self.other and now - self.again > 4:
                    self.again = now             # toch niet te snel geoordeeld? Dan komt je eigen bestand terug
                    self.fits(
                            (await asyncio.to_thread(A.align, L, own.F, self.sp.position(t0) * A.FPS - 200,
                            self.sp.position(t0) * A.FPS + 200))[1])
                if self.lock and self.lock[2] == "geluid" and (not ent or self.lock[0] is ent):
                    e, off, _ = self.lock
                    c = (t0 - off) * A.FPS
                    k, sc, _ = await asyncio.to_thread(A.align, L, e.F, c - 15, c + 16)
                    if e is own:
                        self.fits(sc)
                    if sc > 0.35:
                        self.lock, miss = (e, off + 0.5 * (t0 - k / A.FPS - off), "geluid"), 0
                        continue
                    miss += 1
                    if miss < 3 and t0 - off < e.a["dur"] - 8:
                        continue
                    self.lock = None
                miss = 0
                if ent:
                    c = self.sp.position(t0) * A.FPS
                    k, sc, _ = await asyncio.to_thread(A.align, L, ent.F, c - 200, c + 200)
                    if ent is own:
                        self.fits(sc)
                    if sc > 0.42:
                        self.lock, self.fail, self.wrong = (ent, t0 - k / A.FPS, "geluid"), 0, False
                        continue
                    self.fail += 1
                    sure = src == "pc" and self.agent.get("app") == "spotify" and now - self.agent["t"] < 30
                    if sure and ent.meta["source"] == "bestand" and self.fail >= 8 \
                            and not (self.good[0] == self.sp.track["id"] and self.good[1] >= 4):
                        old = self.lib.items.get("spotify:" + self.sp.track["id"])
                        if old and not old.meta.get("anders") and await asyncio.to_thread(same, old.F, ent.F):
                            # wat eerder geleerd is, bewijst dat het dezelfde versie is
                            self.good = (self.sp.track["id"], 4)
                            continue
                        # je eigen bestand is een andere versie: live volgen en opnieuw leren
                        self.other.add(self.sp.track["id"])
                        self.lock, self.wrong = None, False
                        continue
                    self.wrong = self.fail >= 4  # 6 s lang iets anders dan wat Spotify speelt
                    self.lock = self.clock()     # de analyse op voorhand gaat voor, op de klok van Spotify
                    continue
                best = await asyncio.to_thread(self.search, L, 60 * A.FPS / lv.period)
                self.lock = (best[0], t0 - best[1] / A.FPS, "geluid") if best else None
            except Exception as e:  # de show moet blijven draaien
                print("Recognition:", type(e).__name__, e)

    def search(self, L, bpm):
        """Zoekt het fragment bij nummers met hetzelfde tempo; alleen een duidelijke winnaar telt."""
        res = []
        near = [e
                for e in self.lib.items.values() if not is_sample(e.meta)
                and any(abs(bpm * m / e.a["bpm"] - 1) < 0.015 for m in (0.5, 1, 2))]
        for e in near[:150]:
            time.sleep(0.001)  # laat de lichtlus voorgaan
            k, sc, second = A.align(L, e.F)
            res += [(sc, k, e), (second, -1, e)]
        res.sort(key=lambda r: -r[0])
        if res and res[0][0] > 0.55 and res[0][1] >= 0 and res[0][0] - res[1][0] > 0.08:
            return res[0][2].keep(True), res[0][1]
        return None

    # --- lichtlus ---------------------------------------------------------
    def make_cue(self, now):
        t = now + self.s["latency_ms"] / 1000
        src = self.source(now)
        n = self.sp.track and (self.sp.track["id"], self.sp.track["name"], self.sp.track["artist"])
        # een ander nummer: laat het vorige meteen los, ook als er snel wordt doorgeklikt
        if n != self.on:
            if self.on and n and n[1:] != self.on[1:]:
                self.lock = None
            self.on = n
            self.turn.set()
        if self.moved(
                now) or self.lock and self.lock[2] == "geluid" and self.lock[0] is self.last_ent and self.sp.playing and self.sp.track and now - self.sp.pos_t < 20 \
                and abs(now - self.lock[1] - self.sp.position(now)) > 2:
            self.jumped(now)
        lock = self.lock
        if src:
            self.heard = now
        paused = src == "pc" and self.sp.linked(now) and not self.sp.playing
        if not src and lock and lock[2] == "geluid":
            lock = None  # muziek gestopt
        elif lock and lock[2] == "klok" and not self.sp.playing:
            lock = None
        if lock and lock[0].meta["source"] == "plan" and src and self.from_spotify(src, now):
            # de app hoort de muziek: dan leidt haar eigen analyse. Wat Spotify zelf weet, is alleen reserve
            lock = None
        if lock:
            pos = t - lock[1]
            if 0 <= pos <= lock[0].a["dur"] + 1:
                self.known = lock[0].meta["title"] or (self.sp.track or {}).get("name") or "?"
                c = Cue(t=now, **lock[0].cue(pos))
                # nooit gehoord: de drop is een schatting
                if lock[0].meta["source"] == "plan" and lock[0].sure is None:
                    c.to_drop, c.dark = None, False
                return c
        self.known = None
        lv = self.live.get(src)
        # daarnet hoorden we het nog: dit is stilte in het nummer zelf, of het einde
        if lv is None and self.sp.playing and now - self.heard < HUSH:
            return Cue(t=now, club=0.0, drive=0.0, pulse=False, level=0.05, power=0.0, bare=1.0, gap=1.0)
        if lv is None and self.sp.playing:  # muziek die we niet horen en niet kennen: rustig bewegend licht
            return Cue(t=now, club=0.0, drive=0.0, pulse=False, level=0.6)
        if lv is not None:
            self.count_beat(lv, now)
        # Spotify op pauze: muziek uit bv. YouTube telt mee, praten of gamegeluid niet. Hoe langer er al muziek was,
        # hoe langer een rustig stuk mag duren: een break in een dj-set is geen stilte.
        if lv is None or (paused and now - self.pulse_t > self.patience(now)):
            self.beat_s = 0.0
            return Cue(t=now, section="stil", level=0.4)
        return self.live_cue(lv, t, now)

    def count_beat(self, lv, now):
        m = self.media.cur if self.media.shown(now, self.sp.playing) else None
        key = (self.agent.get("app") or "", m["id"] if m else "")
        if key[0] and key != self.beat_key:  # ander programma of andere video: opnieuw beginnen
            self.beat_key, self.beat_s = key, 0.0
            lv.fresh(new=True)
        if lv.pulse:
            self.pulse_t = now
            self.beat_s += min(max(now - self.beat_at, 0), 0.2) if self.beat_at is not None else 0
        self.beat_at = now

    def patience(self, now):
        """Hoeveel seconden zonder beat nog bij de muziek horen: 20, en meer naarmate er al langer een beat was."""
        video = self.media.shown(now, self.sp.playing) and self.media.cur["playing"]
        return min(20 + self.beat_s, 180 if video else 60)

    async def genre_loop(self):
        """Luistert mee welk genre er speelt, los van de lampen zodat die nooit haperen."""
        while True:
            await asyncio.sleep(0.5)
            try:
                src = self.source(time.monotonic())
                e = self.sounding()
                if src and e:
                    self.ears[src].known(e.energy)      # wat hierna komt, begint met wat er nu speelt
                elif src:
                    await asyncio.to_thread(self.ears[src].step, self.live[src])
                    self.live[src].heavy = self.ears[src].now
                if src or e:
                    await asyncio.to_thread(self.perform, time.monotonic(), src, e)
            except Exception as e:
                print("Genre:", type(e).__name__, e)

    def perform(self, now, src, e):
        """Beslist wie er op het podium staat. Een bekend nummer is in een keer beoordeeld, de rest terwijl het speelt."""
        md, t, lv = self.media.shown(now,
                self.sp.playing), self.sp.track if self.sp.playing else None, self.live.get(src)
        self.band.step(now, t["id"] if t else self.media.cur["id"] if md else (src, lv and lv.born), self.feel()[1],
                e and e.energy, e and e.played, (lv.F, lv.count, lv.born) if lv else None,
                       (e.like if e else self.ears[src].what if src else None) or None)

    def sounding(self):
        """Het bekende nummer dat nu speelt, als de klank daarvan echt gehoord of gelezen is."""
        if self.wrong:              # het geluid past niet bij de titel: dan wint wat de app hoort
            return None
        e = self.lock[0] if self.known and self.lock else None
        return e if e and e.energy is not None and e.meta.get("source") != "plan" else None

    def feel(self):
        """(energie, genres) van wat er nu speelt."""
        now = time.monotonic()
        e, src = self.sounding(), self.source(now)
        if not e and not src and self.felt and now - self.heard < HUSH:
            return self.felt                # het nummer valt even stil of sterft uit: dan blijft het wat het was
        energy = e.energy if e else self.ears[src].now if src else 0.85
        t = self.sp.track if self.sp.playing else None
        tags = (self.names.of(t.get("lead"), t.get("album"), t.get("name"),
                energy if e or src and self.ears[src].sure > 0.4 else None)
                if t and self.s["lookup"] and not self.wrong else [])
        # eigen bestand: de map zegt al hoe energiek het is, de databank hooguit preciezer wat het is
        if e and e.genres:
            level = genre.named(*e.genres)[0]
            near = [n
                    for n, _ in tags if genre.exact(n) == 1 and abs(genre.named(n)[0] - level) < 0.13
                    and genre.norm(n) not in map(genre.norm, e.genres)]
            self.felt = energy, near[:1] + e.genres
        else:
            self.felt = genre.tagged(energy, tags)
        return self.felt

    def picture(self, now):
        """Het beeld dat het ledscherm nu mag tonen, omdat het nummer erover zingt; meestal ""."""
        if self.media.shown(now, self.sp.playing):
            return (self.lyrics.at("", self.media.cur.get("name", ""), self.media.at(now), self.cue, False)
                    if self.media.cur["playing"] else "")
        t = self.sp.track
        if not t or not self.sp.playing or self.wrong:
            return ""
        return self.lyrics.at(t.get("lead"), t.get("name"), self.sp.position(now), self.cue, self.s["lyrics"])

    async def names_loop(self):
        """Zoekt het genre van nummer, artiest en album op, en de beelden bij de tekst, elk enkel als dat aanstaat."""
        while True:
            await asyncio.sleep(1)
            t = self.sp.track
            if self.s["lookup"] and self.sp.playing and t and t.get("lead"):
                try:
                    await self.names.look(t["lead"], time.monotonic(), t.get("album", ""), t.get("name", ""))
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError) as e:
                    print("Genre lookup:", type(e).__name__)
            if self.s["lyrics"] and self.sp.playing and t and t.get("lead"):
                try:
                    await self.lyrics.look(t["lead"], t.get("name", ""), t.get("album", ""), t.get("dur") or 0,
                            time.monotonic())
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError) as e:
                    print("Lyrics lookup:", type(e).__name__)

    def live_cue(self, lv, t, now):
        """Toestand op gehoor alleen."""
        beat, ph, bpm = lv.count_at(t)
        # bijzondere momenten: een zwellende stem, een muur van gitaren, een drumslag
        mo = self.watch.setdefault(id(lv), moments.Watch())
        if len(lv.F):
            mo.step(lv.F, lv.count, lv.born or 0)
        f = lv.F[-3:, 8].max() / mo.high
        ear = next((o for k, o in self.ears.items() if self.live[k] is lv), None)
        climb, d = lv.climb if lv.section in ("break", "build") else None, mo.hit
        held = climb and climb.held          # na een valse top houdt alles zich in tot de bas terugkomt
        drum = (d[0], (lv.count - d[0]) / A.FPS, d[1]) if d and lv.count - d[0] < 50 else None
        kaal, gat = moments.gone(lv.F, len(lv.F), moments.span_of(bpm)) if len(lv.F) else (0.0, 0.0)
        note, tune = lv.tones.at((t - lv.time_of(0)) * A.FPS)
        return Cue(t=now, step=lv.step, note=note, tune=tune, air=mo.air, toll=mo.toll, bare=kaal, gap=gat,
                lean=lv.ahead.lean(), power=lv.ahead.power(),
                good=lv.ahead.feel.good if lv.section == "build" or climb and climb.run else 0.5,
                omen=lv.ahead.omen(), mid=lv.mid, swell=lv.swell(t), wall=mo.wall, bloom=mo.voice, drum=drum,
                lift=ear.lift if ear else 0.0, force=ear.past[-1] if ear and ear.past else 0.0,
                zest=ear.nature[0] if ear else 0.0, busy=ear.nature[1] if ear else 0.4,
                vim=ear.nature[2] if ear else 0.0, riff=ear.riff if ear else 0.0, club=lv.style, drive=lv.drive,
                section=lv.section, held=held, run=climb.run if climb else 0.0, beat=beat, phase=ph, bpm=bpm,
                   level=lv.level(), since_kick=now - lv.last_kick, since_drop=now - lv.last_drop,
                   progress=max(min(1.0, 0.85 * lv.brain.near + 0.2 * lv.tension * lv.swell(t)), 0.75 * climb.run)
                       if lv.section == "build" and held is None else 0,
                       tension=lv.tension if lv.section in ("break", "build") else 0,
                   **lv.trail.at(), dark=lv.section == "build" and lv.level() < 0.12, flash=lv.flash,
                       pace=lv.pace * (1 if lv.seen > 40 else 0.3), high=float(np.clip(f, 0, 1)), pulse=lv.pulse,
                   change=lv.change(), pattern=lv.pattern, big=lv.big, hit=lv.ear.at(t) if held is None else None,
                   boom=(lv.boom[0], t - lv.boom[0], lv.boom[1])
                       if lv.boom and held is None and 0 <= t - lv.boom[0] < 2 else None)

    def delayed(self, out, now, direct=False):
        """Houdt het licht even vast voor een bluetooth-speaker. Een microfoon hoort die speaker zelf, dus daar niet."""
        d = self.s["delay_ms"] / 1000
        if direct or not d or self.source(now) == "gsm":
            self.queue = []
            return out
        self.queue.append((now, out))
        while len(self.queue) > 1 and self.queue[1][0] <= now - d:
            self.queue.pop(0)
        old = self.queue[0]
        return old[1] if old[0] <= now - d and len(old[1]) == len(out) else np.zeros_like(out)

    def calibrate(self, now):
        """Vergelijkt pc en microfoon tot twee metingen na elkaar hetzelfde zeggen."""
        c = self.calib
        if not c or c["state"] != "bezig":
            return
        pc, mic = (not self.live[k].silent(now) for k in ("pc", "gsm"))
        dur = now - c["t0"]
        if not (pc and mic):
            c["text"] = "Waiting for " + ("the microphone" if pc else "sound from your PC")
            c["since"] = now
        elif now - c["since"] >= 7:
            c["text"] = "Comparing the speaker with your PC"
            d, sure = A.speaker_delay(self.live["pc"], self.live["gsm"], now, min(now - c["since"] - 0.5, 30))
            if sure > 1.12 and c["last"] is not None and abs(d - c["last"]) < 0.03:
                ms = 0 if d < 0.04 else int(round(d * 100) * 10)
                self.s["delay_ms"] = min(ms, 1500)
                self.save()
                c.update(state="klaar", text=f"Set to {self.s['delay_ms']} ms")
                return
            c["last"] = d if sure > 1.12 else None
        else:
            c["text"] = "Listening"
        if dur > 60:
            c.update(state="mislukt",
                    text="No clear measurement. Turn the music up, hold your phone closer to the speaker or pick another song.")

    async def calib_loop(self):
        while True:
            try:
                self.calibrate(time.monotonic())
            except Exception as e:
                print("Measuring the delay:", type(e).__name__, e)
            await asyncio.sleep(1)

    async def lights(self):
        nxt = time.monotonic()
        while True:
            now = time.monotonic()
            try:
                n = len(self.lamps())
                self.cue = self.sound_cue(now) if now < self.by_ear else self.make_cue(now)
                e, names = self.feel()
                self.cue.vim = genre.lively(names, self.cue.vim)
                want = genre.heat(e, self.cue.vim, names)
                # een nieuw oordeel over het genre schuift in, zonder schok
                self.heat += float(np.clip(want - self.heat, -0.01, 0.01))
                self.cue.heat = self.heat
                self.cue.zest = genre.groovy(names, self.cue.zest)
                self.cue.edge = genre.edge(names)
                bad = [k for k, v in vars(self.cue).items() if isinstance(v, float) and not np.isfinite(v)]
                if bad:
                    raise ValueError("not a number: " + ", ".join(bad))
                hold = None if self.s["focus"] else next(iter(self.holds.values()), None)
                self.auto(now)
                if self.s["running"] or self.s["panic"]:
                    out = self.render(now, n, hold)
                    self.colours = self.braked(self.delayed(out, now, direct=self.s["panic"] or bool(hold)), now)
                    self.hue.send(self.colours)
                else:
                    self.colours, self.queue = np.zeros((n, 3)), []
                    # de lampen luisteren niet meer: een nieuwe start komt rustig op vanuit het donker
                    if not self.hue.proc:
                        self.brake.last = self.colours
            except Exception as e:
                self.rescue(e, now, n)
            on = self.s["running"] and not self.s["panic"]
            self.scenes.append((now,
                    scene(self.cue, self.picture(now), self.show.extra.now if on and not self.s["focus"] else None),
                    self.show.beam if on else None, self.show.motion.aim if on and self.moving() else None))
            self.odd = not self.odd
            if self.viewers and self.odd:
                try:
                    self.examples.step(self.cue, min(6, max(1, sum(q["on"] for q in self.lamps()))), self.s,
                            self.media.colours() if self.media.shown(now, self.sp.playing) else self.sp.palette, now,
                            self.show)
                except Exception as e:            # een voorbeeld mag de echte lampen nooit storen
                    self.examples = Examples()
                    if repr(e) not in self.told:
                        self.told.add(repr(e))
                        traceback.print_exception(e)
            self.frames = [*self.frames[-1:], (np.clip(self.colours, 0, 1) * 255).astype(int).tolist()]
            nxt = max(nxt + 0.02, now)
            await asyncio.sleep(max(0, nxt - time.monotonic()))

    def aging(self, now):
        """Telt hoelang de show al bezig is. Een podium kan na een paar uur iets in petto hebben (zie blaze.js); wat begonnen is, loopt door in stilte.
        Een nieuwe avond begint opnieuw: na het stoppen van de show, of na een uur zonder muziek."""
        dt, self.age_t = min(max(now - self.age_t, 0), 1), now
        if not self.s["running"] or now - self.loud_t > 3600:
            self.age = 0.0
        elif self.cue.section != "stil" or 0 <= self.age - self.fate() < 90:
            self.age += dt

    def fate(self):
        d = self.stages.all.get(self.s["stage"]["set"]) or {}
        return d["after"]["hours"] * 3600 if "after" in d else math.inf

    def auto(self, now):
        """Start de show vanzelf als er muziek speelt, en stopt ze na lange stilte. Wie zelf stopt, blijft de baas tot de muziek ophoudt."""
        self.aging(now)
        if self.cue.section != "stil":
            if (self.s["autostart"] and not self.s["running"] and not self.s["panic"] and not self.by_hand
                    and now - self.quiet_t > 1.5):
                self.s["running"] = True
                self.save()
            self.loud_t = now
            return
        if now - self.loud_t > 8:
            self.by_hand, self.quiet_t = False, now
        if self.s["stop_after"] and self.s["running"] and now - self.loud_t > 60 * self.s["stop_after"]:
            self.s["running"] = False
            self.save()

    def render(self, now, n, hold=None):
        L = self.lamps()
        on = [i for i, q in enumerate(L) if q["on"]] if n == len(L) else list(range(n))
        out = self.show.render(self.cue, len(on), self.s,
                self.media.colours() if self.media.shown(now, self.sp.playing) else self.sp.palette, hold)
        if not np.isfinite(out).all():
            raise ValueError("light is not a number")
        full = np.zeros((n, 3))         # een lamp die uit staat, blijft donker; de show verdeelt zich over de andere
        full[on] = out
        return full

    def moving(self):
        """Draaien de spots op het podium? Niet in Focus, niet als Motion op stil staat, en niet als de spots vast hangen."""
        return not self.s["focus"] and self.s["stage"]["moving"] and self.s["stage"]["motion"] != "still"

    def braked(self, out, now):
        """In Focus kan niets de echte lampen laten schrikken: ook geen lamp die erbij komt, een fout, een start of een andere vertraging.
        Buiten Focus gaat het licht hier ongewijzigd door."""
        dt, self.brake_t = float(np.clip(now - self.brake_t, 0, 0.04)), now
        if self.s["focus"]:
            return self.brake.apply(out, dt, *focus_pace(self.s["intensity"])).copy()
        self.brake.last = np.array(out, float)
        return out

    @staticmethod
    def only_look(d):
        return {k: v for k, v in clean(d if isinstance(d, dict) else {}).items() if k in LOOK}

    def look(self):
        """Hoe de show eruitziet. In Focus telt voor wat vaststaat de eigen keuze van ervoor, zodat een stemming die niet kwijtraakt."""
        s = {q: self.s[q] for q in LOOK}
        return {**s, **{q: self.cfg["before"][q] for q in LOCKED}} if self.s["focus"] else s

    def take(self, v):
        """Neemt nagekeken instellingen over; wat Focus vastzet, blijft vast."""
        if "stage" in v:
            v["stage"] = {**self.s["stage"], **v["stage"]}
        if self.s["focus"]:
            v = {**{q: x for q, x in v.items() if q != "stage"}, **LOCKED}
        self.s.update(v)

    def focus(self, on):
        """Zet Focus aan of uit. Aan onthoudt hoe alles stond, uit zet precies dat terug."""
        if on == self.s["focus"]:
            return
        if on:
            self.cfg["before"] = {q: self.s[q] for q in LOOK}
            self.holds.clear()
            self.s.update(LOCKED, focus=True, intensity=min(self.s["intensity"], MODES["calm"]))
        else:
            self.s.update(self.only_look(self.cfg.pop("before", None)), focus=False)

    def whole(self):
        """De instellingen voor een reservekopie: met Focus aan staat erin wat er na Focus terug moet komen."""
        return {**self.s, **(self.cfg["before"] if self.s["focus"] else {})}

    def lamps(self):
        """Elke lamp van de gekozen zone, van links naar rechts: id, naam en of ze meedoet."""
        off = set(self.cfg["hue"].get("off", []))
        L = self.hue.lamps or [{"id": f"voorbeeld{i}", "name": f"Light {i + 1}"} for i in range(6)]
        return [dict(q, on=q["id"] not in off) for q in L]

    def sound_cue(self, now):
        """Zonder analyse vooraf: enkel wat er nu te horen is."""
        src = self.source(now)
        return (self.live_cue(self.live[src], now + self.s["latency_ms"] / 1000, now) if src
                else Cue(t=now, section="stil", level=0.4))

    def rescue(self, e, now, n):
        """Een fout mag de lampen nooit laten bevriezen: begin met een schone show en volg 10 s lang alleen het gehoor."""
        if str(e) not in self.told:
            self.told.add(str(e))
            traceback.print_exception(e)
            print("Light loop:", type(e).__name__, e, "| song:", self.known, flush=True)
        self.by_ear, self.show = now + 10, Show()
        try:
            self.cue = self.sound_cue(now)
            if self.s["running"] or self.s["panic"]:
                self.colours = self.braked(self.delayed(self.render(now, n), now), now)
                self.hue.send(self.colours)
        except Exception:
            self.colours, self.by_ear = np.zeros((n, 3)), 0.0

    async def hue_loop(self):
        while True:
            try:
                want = (self.s["running"] or self.s["panic"]) and not SIM
                if want:
                    await self.hue.start()
                    await self.hue.check()
                elif self.hue.proc:
                    await self.hue.stop()
            except Exception as e:
                self.hue.status = f"error: {type(e).__name__}"
                print("Hue:", type(e).__name__, e)
            await asyncio.sleep(0.5)

    def state(self):
        now, c, sp = time.monotonic(), self.cue, self.sp
        src = self.source(now)
        md = self.media if self.media.shown(now, sp.playing) else None
        if src or not sp.playing:
            self.heard_t = now
        look = self.look()
        return dict(
            video=md and dict(app=self.agent.get("app") or "", seek=md.cur["seek"] and md.cur["dur"] > 0),
            settings=self.s, version=VERSION, setup=self.cfg["setup"],
                doing=self.show.doing(self.cue) if self.s["running"] else "", beat=bool(c.pulse),
                age=round(self.age, 1),
            presets=[dict(name=k, intensity=v.get("intensity", 1), palette=v.get("palette"),
                on=all(look[q] == v[q] for q in LOOK if q in v))
                for k, v in self.cfg["presets"].items()],
            palettes=[dict(name=k, colors=v) for k, v in self.cfg["palettes"].items()], palettes_max=PALETTES,
                stages=self.stages.rev,
            colours=(np.clip(self.show.scene.pal[:6], 0, 1) * 255).astype(int).tolist()
                if hasattr(self.show, "scene") else [],
                rising=bool(c.run),
            music=dict(path=self.lib.music or "", ok=bool(self.lib.music) and os.path.isdir(self.lib.music)),
            track=md.track() if md
                else sp.track and {k: sp.track[k] for k in ("id", "name", "artist", "art", "dur")},
                playing=md.cur["playing"] if md else sp.playing,
            pos=round(md.at(now), 2) if md else round(max(0.0, sp.position(now)), 2) if sp.track else None,
                shuffle=sp.shuffle, repeat=sp.repeat,
            control=md.cur["pause"] and self.agent_ws is not None if md
                else self.agent_ws is not None if sp.at_pc(now) else sp.can_control,
            agent={k: self.agent.get(k) for k in ("state", "app", "dev", "outs")}
                if self.agent and now - self.agent["t"] < 30 else None,
            wrong=self.wrong, level=round(float(c.level), 2),
            known=self.known, plan=bool(self.lock and self.lock[0].meta["source"] == "plan"),
                origin=self.lock[0].meta["source"] if self.lock and self.known else None,
                sync=self.lock[2] if self.lock and self.known else None,
            learning=round(self.learn.cover(), 2) if sp.playing and self.learn.rows else None,
            silent=now - self.heard_t > 12, feather=round(self.show.feather, 2), heat=round(float(self.heat), 2),
                pairing=self.pairing["code"] if self.pairing and not self.pairing["ok"] else None,
            source=src, connected={k: now - v.last_rx < 1.5 for k, v in self.live.items()},
            section=c.section, club=round(c.club * (0.1 + 0.9 * c.drive), 2), style=round(c.club, 2),
                bpm=round(c.bpm),
            # None zolang het niet zeker is
            tempo=round(c.bpm * (0.5 if self.lock[0].a.get("half") else 1)) if self.known and self.lock
                else self.live[src].bpm() if src else None,
            # enkel bij wat nog niet helemaal gekend is
            ahead=self.live[src].ahead.sketch()
                if src and (md.cur["playing"] if md else sp.playing)
                and (not self.known or self.lock and self.lock[0].meta["source"] == "gehoord")
                else None,
            to_drop=c.to_drop and round(c.to_drop, 1), genre=self.genre_text(),
            hue=dict(status="simulatie" if SIM else self.hue.status, ip=self.cfg["hue"].get("ip"),
                paired=bool(self.cfg["hue"].get("user")),
                     areas=[{k: a[k] for k in ("id", "name", "n")} for a in self.hue.areas],
                         area=self.cfg["hue"].get("area"), lamps=self.lamps()),
            spotify=dict(status=sp.status, client_id=self.cfg["spotify"].get("client_id", ""),
                         linked=bool(self.cfg["spotify"].get("refresh")), pc=sp.at_pc(now)),
            calib=self.calib and {q: self.calib[q] for q in ("state", "text")},
            library=dict(count=len(self.lib.items), busy=self.lib.busy))

    def genre_text(self):
        """Genre, hoe energiek de show het nummer aanpakt, en of er een dansbare beat in zit."""
        e, names = self.feel()
        k, src = self.sounding(), self.source(time.monotonic())
        like = k.like if k else self.ears[src].what if src else ""
        groove, _, vim = k.nature if k else self.ears[src].nature if src else (0.0, 0.0, 0.0)
        vim, groove = genre.lively(names, vim), genre.groovy(names, groove)
        h = genre.heat(e, vim, names)
        ear = self.ears[src] if src and not k else None
        # nog te weinig gehoord: zeg dat dan ook, en gok niet
        if ear and ear.sure < 0.5 and len(ear.past) < 4 and not any(genre.exact(n) == 1 for n in names):
            return dict(name="", wait=True, energy=round(float(h), 2), groove=0.0, level=-1)
        return dict(name=", ".join(names[:2]) if names else "sounds like " + (like or genre.words(e)),
                energy=round(float(h), 2), groove=round(groove, 2),
                    level=round(genre.level(h, vim, groove), 2))

    def meters(self):
        """Het spectrum van dit moment en hoe hard de kick net insloeg, allebei 0..100, voor de pagina."""
        now = time.monotonic()
        src = self.source(now)
        if self.cue.section == "stil":
            return [0] * meters.N, 0
        if src:
            return self.bars[src].read()
        # bekend nummer zonder geluid
        if self.lock and self.lock[2] == "klok" and self.lock[0] and self.lock[0]._F is not None:
            i = int((now - self.lock[1]) * A.FPS)
            return meters.from_features(self.lock[0]._F[max(0, i - 400):max(0, i)])
        return [0] * meters.N, 0

    def wave(self):
        """Golfvorm van het nummer dat speelt, met opbouw en drops. Een onbekend nummer groeit terwijl je luistert."""
        if self.media.shown(time.monotonic(), self.sp.playing):
            return self.media.wave()
        t = self.sp.track
        e = self.entry()
        if not t:
            return {"id": None}
        if e and e.meta["source"] == "gehoord":
            F, have = self.learn.view() or (e.F, np.asarray(e.F).any(1))
            return dict(id=t["id"], full=False, bins=wave(F, have), dur=t["dur"],
                    drops=[d for d in e.a["drops"] if d < e.until],
                        builds=[b for b in e.ready().flow[1] if b[1] < e.until], breaks=[])
        if e:
            if e.wave is None:
                e.wave = wave(np.asarray(e.F, np.float32))
            a = e.a
            lead = self.known is not None or e.meta["source"] != "plan"  # toon alleen drops die het licht ook volgt
            return dict(id=t["id"], full=True, bins=e.wave, dur=a["dur"], drops=a["drops"] if lead else [],
                    builds=e.ready().flow[1] if lead else [], breaks=a["breaks"])
        v = self.learn.view() if self.learn.track and self.learn.track["id"] == t["id"] else None
        return dict(id=t["id"], full=False, bins=wave(*v) if v else [], dur=t["dur"], drops=[], builds=[], breaks=[])

    def course(self, e):
        """Hoe een nummer uit de bibliotheek verloopt, zoals het algoritme het ziet."""
        if e.wave is None:
            e.wave = wave(np.asarray(e.F, np.float32))
        a = e.a
        return dict(id=e.meta["id"], full=True, bins=e.wave, dur=a["dur"], drops=a["drops"],
                builds=Entry(e.meta, e.path).ready().flow[1], breaks=a["breaks"])

    def message(self, i):
        bars, kick = self.meters()
        late = time.monotonic() - (self.s["delay_ms"] / 1000 if self.queue else 0)
        # de hele lijst: met een trage speaker ligt dit tot 1,5 s terug
        then = [q for q in self.scenes if q[0] <= late][-2:]
        # de laatste twee beelden: zo toont de pagina elke flits
        m = {"lamps": self.frames, "sp": bars, "k": kick, "fx": then[-1][1] if then else None}
        if any(q[2] for q in then):         # twee laserbeelden, zoals van de lampen
            m["lz"] = [q[2] for q in then]
        if then and then[-1][3]:                # waar elke spot nu naartoe wijst; zonder dit hangen ze stil
            m["mv"] = then[-1][3]
        if self.viewers:
            m["modes"] = self.examples.at(late)
        if self.demos:
            m["demo"], m["demo_txt"], m["demo_fx"], m["demo_lz"] = self.demo.frames(self.s)
            m["demo_mv"] = self.demo.aim
            if self.viewers:                    # de vier standen op hetzelfde moment van het demonummer
                d = self.demo
                q = Cue(t=d.t, **d.song.cue(d.t % d.dur))
                q.heat = 0.95
                self.trial.step(q, 6, dict(self.s, running=True), None, d.t, d.show)
                m["demo_modes"] = self.trial.out[-1][1]
        if i % 8 == 0:
            try:
                m["state"] = self.state()
            except Exception as e:          # the stage and the meters go on without it
                self.tell("state", e)
        if self.band.act != self.shown:         # klein, en enkel als er iets verandert of er een pagina bij komt
            m["act"] = self.shown = self.band.act
        return m

    async def broadcast(self):
        i = 0
        while True:
            await asyncio.sleep(1 / 25)
            i += 1
            if not self.clients:
                continue
            try:
                txt = json.dumps(self.message(i))
            except Exception as e:          # one bad moment costs one message, not the whole page
                self.tell("broadcast", e)
                continue
            for ws in list(self.clients):
                try:
                    await asyncio.wait_for(ws.send_str(txt), 0.5)
                except (Exception, asyncio.CancelledError):
                    self.clients.discard(ws)
                    if asyncio.current_task().cancelling():
                        raise

    # --- opdrachten van de pagina en het pc-programma ---------------------
    def command(self, m, who):
        k = m.get("cmd")
        if k == "set" and isinstance(m.get("values"), dict):
            v = clean(m["values"])
            if v.get("running"):
                self.s["panic"] = False
            if "running" in v:
                self.by_hand = not v["running"]
            if "focus" in v:
                self.focus(v.pop("focus"))
            self.take(v)
        elif k == "burn" and self.s["running"]:
            # wie het geheim kent, hoeft niet te wachten; en kan het ook terugdraaien
            self.age = self.fate() if self.age < self.fate() < math.inf else 0.0
        elif k == "preset" and m.get("name") in self.cfg["presets"]:
            self.take(self.only_look(self.cfg["presets"][m["name"]]))
            self.s.update(running=True, panic=False)
        elif k == "preset_nr" and isinstance(m.get("nr"), int) and 0 <= m["nr"] < len(self.cfg["presets"]):
            return self.command(dict(cmd="preset", name=list(self.cfg["presets"])[m["nr"]]), who)
        elif k == "save_preset" and isinstance(m.get("name"), str) and m["name"].strip():
            if len(self.cfg["presets"]) < 30:
                self.cfg["presets"][m["name"].strip()[:30]] = self.look()
        elif k == "save_palette" and isinstance(m.get("name"), str):
            # de eigen kleuren van nu bewaren; dezelfde naam vervangt de oude
            self.cfg["palettes"] = palettes({**self.cfg["palettes"], m["name"]: list(self.s["custom"])})
        elif k == "del_palette":
            self.cfg["palettes"].pop(m.get("name"), None)
        elif k == "lamp" and isinstance(m.get("on"), bool):
            L, off = {q["id"] for q in self.lamps()}, set(self.cfg["hue"].get("off", []))
            pick = L if m.get("id") == "all" else L & {str(m.get("id"))}
            self.cfg["hue"]["off"] = sorted(off - pick if m["on"] else off | pick)
        elif k == "del_preset":
            self.cfg["presets"].pop(m.get("name"), None)
        elif k == "hold":
            if (m.get("kind") in ("white", "color") and self.s["running"] and not self.s["panic"]
                    and not self.s["focus"]):
                self.holds[who] = m["kind"]
            else:
                self.holds.pop(who, None)
            return
        elif k == "spice":
            if isinstance(m.get("id"), str) and isinstance(m.get("pos"), (int, float)):
                self.sp.exact(m["id"], float(m["pos"]), m.get("playing") is True, time.monotonic())
            return
        elif k == "agent":
            outs = [dict(name=str(o.get("name"))[:120], apps=[str(a)[:40] for a in list(o.get("apps") or [])[:8]])
                    for o in (m.get("outs") if isinstance(m.get("outs"), list) else [])[:32] if isinstance(o, dict)]
            self.agent = dict(t=time.monotonic(), outs=outs,
                    **{q: str(m.get(q) or "")[:120] for q in ("state", "app", "dev")})
            return
        elif k == "song":
            self.sp.local(m, time.monotonic())
            return
        elif k == "media":
            self.media.update(m, time.monotonic())
            return
        elif k == "calibrate":
            now = time.monotonic()
            self.calib = dict(state="bezig", text="Listening", t0=now, since=now, last=None)
            return
        elif k == "toggle":
            self.by_hand = self.s["running"]
            self.s.update(running=not self.s["running"], panic=False)
        elif k == "defaults":
            # het algoritme weer zoals het bedoeld is; kleuren en helderheid blijven
            self.take({q: v
                    for q,
                    v in LOOK.items() if q not in ("palette", "custom", "bright", "saturation", "intensity",
                    "lighting")})
        elif k == "setup" and isinstance(m.get("done"), bool):
            self.cfg["setup"] = m["done"]
        elif k == "demo":                           # een zelfgemaakt nummer op de Look-pagina, zonder de echte lampen
            if m.get("on") is True and len(self.demos) < 20:
                self.demo = self.demo or Demo()
                self.demos.add(who)
            else:
                self.demos.discard(who)
            return
        elif k == "modes":                          # een pagina die de vier standen toont
            if m.get("on") is True and len(self.viewers) < 20:
                self.viewers.add(who)
            else:
                self.viewers.discard(who)
            return
        elif k == "panic":
            self.holds.clear()
            self.by_hand = True
            self.s.update(panic=True, running=False)  # Start hervat de show
        else:
            return
        self.save()


core: Core = None
routes = web.RouteTableDef()
OPEN = ("/", "/login", "/spotify/callback", "/pair")


@web.middleware
async def guard(req, handler):
    origin = req.headers.get("Origin")
    if origin and urlparse(origin).netloc != req.host:
        raise web.HTTPForbidden(text="Wrong origin")
    if req.path not in OPEN and not req.path.startswith("/static/"):  # static bevat geen gegevens
        cookie = req.cookies.get("ls", "")
        bearer = req.headers.get("Authorization", "").removeprefix("Bearer ")
        if not (secrets.compare_digest(cookie.encode(), core.cfg["cookie"].encode())
                or secrets.compare_digest(bearer.encode(), core.cfg["key"].encode())):
            raise web.HTTPUnauthorized(text="Not signed in")
    try:
        r = await handler(req)
    except (HueError, RuntimeError) as e:
        return web.json_response({"error": str(e)}, status=400)
    except (OSError, asyncio.TimeoutError) as e:
        return web.json_response({"error": f"No connection ({type(e).__name__})"}, status=502)
    return r


@routes.get("/api/hello")
async def hello(req):
    """Zo weet de pagina of ze aangemeld is."""
    return web.json_response({"version": VERSION, "build": BUILD})


@routes.get("/")
async def index(req):
    return web.FileResponse(os.path.join(HERE, "static", "index.html"), headers={
        "Cache-Control": "no-cache", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})


@routes.post("/login")
async def login(req):
    await asyncio.sleep(0.5)  # remt raden af
    d = await req.json()
    if not secrets.compare_digest(str(d.get("key", "")).strip().encode(), core.cfg["key"].encode()):
        raise web.HTTPUnauthorized(text="Wrong code")
    r = web.json_response({})
    r.set_cookie("ls", core.cfg["cookie"], max_age=31536000, httponly=True, samesite="Lax", secure=req.secure)
    return r


@routes.post("/pair")
async def pair_ask(req):
    """Het pc-programma vraagt toegang; de gebruiker keurt dat goed op de pagina, met dezelfde code op beide schermen."""
    await asyncio.sleep(0.3)
    p, d = core.pairing, await req.json()
    if p and time.monotonic() - p["t"] > 300:
        p = core.pairing = None
    if d.get("id"):
        if not p or not secrets.compare_digest(p["id"].encode(), str(d["id"]).encode()):
            return web.json_response({"state": "weg"})
        if not p["ok"]:
            return web.json_response({"state": "wacht"})
        core.pairing = None
        return web.json_response({"state": "ok", "key": core.cfg["key"]})
    if p:
        raise RuntimeError("There already is a request; allow or deny it on the page")
    core.pairing = dict(id=secrets.token_urlsafe(24), code=f"{secrets.randbelow(9000) + 1000}", ok=False,
            t=time.monotonic())
    return web.json_response({"id": core.pairing["id"], "code": core.pairing["code"]})


@routes.post("/api/pair")
async def pair_answer(req):
    if core.pairing:
        if (await req.json()).get("ok") is True:
            core.pairing["ok"] = True
        else:
            core.pairing = None
    return web.json_response({})


@routes.get("/ws")
async def ws_ui(req):
    """Bediening en audio over een verbinding: tekst = opdracht, binair = PCM s16le mono 22050 Hz."""
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 18)
    await ws.prepare(req)
    kind = "pc" if req.query.get("bron") == "pc" else "gsm"
    who = id(ws)
    if req.query.get("stil") != "1":
        core.clients.add(ws)
        core.shown = None
    try:
        async for m in ws:
            if m.type == WSMsgType.BINARY and len(m.data) % 2 == 0:
                x = np.frombuffer(m.data, "<i2").astype(np.float32) / 32768
                core.audio(kind, x, time.monotonic())
            elif m.type == WSMsgType.TEXT:
                try:
                    d = json.loads(m.data)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    core.command(d, who)
                    if d.get("cmd") == "agent" and kind == "pc":
                        core.agent_ws = ws
                    if d.get("cmd") == "agent":  # Spotify weet zelf het best of het speelt; Windows loopt wat achter
                        await ws.send_json({"device": core.s["device"],
                                "spotify": core.sp.playing if core.sp.linked(time.monotonic()) else None})
    finally:
        core.clients.discard(ws)
        if core.agent_ws is ws:
            core.agent_ws = None
        core.holds.pop(who, None)  # een losgevallen gsm mag niet blijven stroben
        core.demos.discard(who)
        core.viewers.discard(who)
    return ws


@routes.get("/api/hue/discover")
async def hue_discover(req):
    return web.json_response(await Hue.discover())


@routes.post("/api/hue/pair")
async def hue_pair(req):
    import ipaddress
    try:
        ip = ipaddress.ip_address(str((await req.json()).get("ip", "")).strip())
    except ValueError:
        raise RuntimeError("That is not a valid IP address")
    if not ip.is_private:
        raise RuntimeError("The Hue Bridge must be on your own network")
    await core.hue.stop()
    await core.hue.pair(str(ip))
    return web.json_response({})


@routes.post("/api/hue/area")
async def hue_area(req):
    await core.hue.switch((await req.json()).get("id"))
    return web.json_response({})


def redirect_uri(req):
    return f"{'https' if req.secure else 'http'}://{req.host}/spotify/callback"


@routes.post("/api/spotify/login")
async def sp_login(req):
    cid = str((await req.json()).get("client_id", "")).strip()
    if len(cid) != 32 or not cid.isalnum():
        raise RuntimeError("A Client ID has 32 letters and digits")
    core.cfg["spotify"]["client_id"] = cid
    core.save()
    return web.json_response({"url": core.sp.login_url(redirect_uri(req))})


@routes.get("/spotify/callback")
async def sp_callback(req):
    if "code" in req.query:
        await core.sp.callback(req.query.get("state", ""), req.query["code"])
    raise web.HTTPFound("/")


@routes.get("/api/wave")
async def wave_get(req):
    return web.json_response(await asyncio.to_thread(core.wave))


@routes.post("/api/cover")
async def cover_add(req):
    """Beeld bij wat er op de pc speelt, bv. van een YouTube-video."""
    raw = bytearray()
    async for part in req.content.iter_chunked(1 << 16):
        raw += part
        if len(raw) > 1 << 21:
            raise web.HTTPRequestEntityTooLarge(1 << 21, len(raw))
    try:
        mid = req.query.get("id", "")[:40]
        if core.sp.here and core.sp.here["id"] == mid:
            jpeg = await asyncio.to_thread(cover, bytes(raw))
            core.sp.set_art(mid, jpeg, await asyncio.to_thread(art_palette, jpeg))
        else:
            await asyncio.to_thread(core.media.set_art, mid, bytes(raw), art_palette)
    except (ValueError, OSError, SyntaxError):
        raise RuntimeError("This picture can't be used")
    return web.json_response({})


@routes.get("/api/cover")
async def cover_get(req):
    art = core.sp.art if req.query.get("v") == core.sp.tag else core.media.art
    if not art:
        raise web.HTTPNotFound
    return web.Response(body=art, content_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@routes.post("/api/plan")
async def plan_add(req):
    """Analyse van Spotify, doorgegeven door het pc-programma."""
    raw = bytearray()
    async for part in req.content.iter_chunked(1 << 16):
        raw += part
        if len(raw) > 1 << 22:
            raise web.HTTPRequestEntityTooLarge(1 << 22, len(raw))
    try:
        j = json.loads(raw)
        if core.s["spotify_data"]:
            await asyncio.to_thread(core.plans.add, j["id"], j["a"], core.s["remember"])
    except (ValueError, KeyError, TypeError, IndexError):
        raise RuntimeError("This analysis can't be used")
    return web.json_response({})


@routes.post("/api/player")
async def player(req):
    j = await req.json()
    act, val = str(j.get("action")), j.get("value")
    if core.media.shown(time.monotonic(), core.sp.playing):  # een video in de browser: Windows bedient die
        if act not in ("play", "pause", "seek") or act == "seek" and not isinstance(val, (int, float)):
            raise RuntimeError("That button only works for Spotify")
        if core.agent_ws is None:
            raise RuntimeError("The PC program is not running")
        await core.agent_ws.send_json(
                {"media": {"action": act, "value": float(val) if act == "seek" else None,
                "id": core.media.cur["id"]}})
        return web.json_response({})
    # Spotify op je pc: Windows bedient die, zonder web-API
    if act != "song" and core.sp.at_pc(time.monotonic()) and core.agent_ws is not None:
        num = isinstance(val, (int, float)) and not isinstance(val, bool) and 0 <= val < 36000
        if not (act in ("play", "pause", "next", "previous") or act == "seek" and num
                or act == "shuffle" and isinstance(val, bool)
                or act == "repeat" and val in ("off", "context", "track")):
            raise RuntimeError("Unknown button")
        await core.agent_ws.send_json({"song": {"action": act, "value": val}})
        return web.json_response({})
    await core.sp.control(act, val)
    return web.json_response({})


@routes.get("/api/library")
async def lib_list(req):
    L = core.lib.listing()
    if core.s["lookup"]:                    # preciezere genres, als die opgezocht zijn
        for t in L:
            t["tags"] = [n for n, _ in core.names.of(t["artist"].split(",")[0].strip(), "", t["title"])[:2]]
    return web.json_response(L)


@routes.get("/api/library/song")
async def lib_song(req):
    """Verloop van een nummer: golfvorm, opbouwen, drops en rustige stukken."""
    e = core.lib.items.get(req.query.get("id", ""))
    if e is None:
        raise web.HTTPNotFound
    return web.json_response(await asyncio.to_thread(core.course, e))


@routes.post("/api/library/scan")
async def lib_scan(req):
    if not core.lib.music or not os.path.isdir(core.lib.music):
        raise RuntimeError("Choose a music folder first")
    core.spawn(asyncio.to_thread(core.lib.scan))
    return web.json_response({})


@routes.get("/api/folders")
async def folders(req):
    """Mappen op de server, om de muziekmap te kiezen. Toont enkel namen van mappen en hoeveel muziek erin zit."""
    return web.json_response(await asyncio.to_thread(browse, req.query.get("path") or core.lib.music or MUSIC))


@routes.post("/api/music")
async def music_set(req):
    path = os.path.normpath(str((await req.json()).get("path", "")).strip())
    if not os.path.isabs(path) or not await asyncio.to_thread(os.path.isdir, path):
        raise RuntimeError("That folder does not exist on the server")
    core.cfg["music"] = core.lib.music = path
    core.save()
    core.spawn(asyncio.to_thread(core.lib.scan))
    return web.json_response({})


@routes.get("/api/access")
async def access(req):
    """De toegangscode, om er nog een toestel bij te zetten. Alleen voor wie al aangemeld is."""
    return web.json_response({"code": core.cfg["key"]}, headers={"Cache-Control": "no-store"})


def the_keys():
    """Wat je nodig hebt voor een volledige kopie: de koppelingen met Hue en Spotify, de toegangscode en de muziekmap."""
    return dict(hue=core.cfg["hue"], spotify=core.cfg["spotify"], key=core.cfg["key"],
            music=core.cfg.get("music") or "")


@routes.post("/api/export")
async def export(req):
    """keys: een volledige kopie, met de sleutels erbij. looks: enkel stemmingen en kleuren, om te delen."""
    what = (await req.json()).get("what")
    if what not in ("keys", "looks"):
        raise RuntimeError("Unknown export")
    d = dict(app="licht-show", version=VERSION, settings={}, presets=core.cfg["presets"],
            palettes=core.cfg["palettes"])
    if what == "keys":
        d.update(settings={k: v for k, v in core.whole().items() if k not in ("running", "panic")},
                stages=core.stages.all, keys=the_keys())
    return web.json_response(d, headers={"Cache-Control": "no-store"})


async def take_keys(d):
    """Zet de koppelingen uit een volledige kopie terug. Alles wordt nagekeken; klopt er iets niet, dan verandert er niets."""
    import ipaddress
    text = lambda v, rule: isinstance(v, str) and re.fullmatch(rule, v)
    h, p = d.get("hue"), d.get("spotify")
    h, p = h if isinstance(h, dict) and h.get("user") else None, p if isinstance(p,
            dict) and p.get("refresh") else None
    try:
        ok = not h or (ipaddress.ip_address(str(h.get("ip"))).is_private and text(h["user"], r"[\w-]{8,100}")
                and text(h.get("clientkey"), r"[0-9A-Fa-f]{32}")
                       and text(h.get("cert"), r"[0-9a-f]{64}") and text(h.get("app_id"), r"[\w-]{8,100}"))
    except ValueError:
        ok = False
    if not ok or p and not (text(p.get("client_id"), r"[0-9A-Za-z]{32}") and text(p["refresh"], r"[\w.-]{20,1000}")):
        raise RuntimeError("The keys in this file are damaged")
    if text(d.get("key"), r"[\w-]{8,64}"):
        core.cfg["key"] = d["key"]
    if isinstance(d.get("music"), str) and d["music"] and os.path.isdir(d["music"]):
        core.cfg["music"] = core.lib.music = d["music"]
    now = core.cfg["spotify"]
    # Spotify vernieuwt deze sleutel: een werkende koppeling is altijd nieuwer dan de kopie
    if p and not (now.get("refresh") and now.get("client_id") == p["client_id"]):
        now.clear()
        now.update(client_id=p["client_id"], refresh=p["refresh"], scope=str(p.get("scope", "")))
        core.sp.token, core.sp.exp = None, 0
        core.sp.wake.set()
    if h:
        await core.hue.stop()
        core.cfg["hue"].clear()
        core.cfg["hue"].update({k: h[k] for k in ("ip", "user", "clientkey", "cert", "app_id")},
                area=str(h.get("area") or ""),
                               off=[str(q) for q in h["off"]][:200] if isinstance(h.get("off"), list) else [])
        core.hue.areas, core.hue.channels, core.hue.status, core.cfg["setup"] = [], [], "klaar", True
        core.save()
        try:
            await core.hue.load()
        except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError):
            # de bridge is er nu niet: de show probeert het later zelf opnieuw
            pass


async def body(req, most):
    """De inhoud van een verzoek dat groter mag zijn dan de rest, maar nooit groter dan most bytes."""
    raw = b""
    async for part in req.content.iter_chunked(1 << 16):
        raw += part
        if len(raw) > most:
            raise RuntimeError("This file is too large")
    return raw


@routes.get("/api/stages")
async def stages_get(req):
    """De eigen podia. De pagina haalt ze op zodra stages in de toestand verandert."""
    return web.json_response(dict(rev=core.stages.rev, max=stages.MAX, stages=core.stages.all),
            headers={"Cache-Control": "no-store"})


@routes.post("/api/stages")
async def stages_put(req):
    """Bewaart een podium uit de bouwer of uit een bestand van iemand anders, na controle. ?id= vervangt een bestaand podium."""
    id = core.stages.put(stages.read(await body(req, stages.SIZE)), req.query.get("id"))
    return web.json_response(dict(id=id, rev=core.stages.rev, stage=core.stages.all[id]))


@routes.post("/api/stages/remove")
async def stages_remove(req):
    d = stages.read(await body(req, 1000))
    id = d.get("id") if isinstance(d, dict) and isinstance(d.get("id"), str) else ""
    core.stages.remove(id)
    if core.s["stage"]["set"] == id:            # het podium dat er stond is weg: terug naar de club
        core.s["stage"] = {**core.s["stage"], "set": "club"}
        core.save()
    return web.json_response(dict(rev=core.stages.rev))


@routes.get("/api/backup")
async def backup(req):
    """Instellingen en stemmingen, zonder sleutels of koppelingen."""
    d = dict(app="licht-show", version=VERSION,
            settings={k: v for k, v in core.whole().items() if k not in ("running", "panic", "device")},
            presets=core.cfg["presets"], palettes=core.cfg["palettes"], stages=core.stages.all)
    return web.json_response(d, headers={"Content-Disposition": 'attachment; filename="licht-show-settings.json"'})


@routes.post("/api/backup")
async def restore(req):
    try:
        # met twintig eigen podia erin past het niet meer in de gewone grens
        d = json.loads(await body(req, 1 << 21))
    except (ValueError, RecursionError):
        d = None
    if not isinstance(d, dict) or d.get("app") != "licht-show" or not isinstance(d.get("settings"), dict):
        raise RuntimeError("This is not a settings file of this app")
    if isinstance(d.get("keys"), dict):
        await take_keys(d["keys"])
    v = {k: v for k, v in clean(d["settings"]).items() if k not in ("running", "panic")}
    on = v.pop("focus", core.s["focus"])
    core.focus(False)
    core.take(v)
    core.focus(on)
    for name, p in list((d.get("presets") if isinstance(d.get("presets"), dict) else {}).items())[:30]:
        if isinstance(p, dict) and str(name).strip():
            core.cfg["presets"][str(name).strip()[:30]] = {**LOOK, **{k: v for k, v in clean(p).items() if k in LOOK}}
    core.cfg["palettes"] = palettes({**core.cfg["palettes"], **palettes(d.get("palettes"))})
    lost = (len(d["stages"]) if isinstance(d.get("stages"), dict) else 0) - core.stages.merge(d.get("stages"))
    core.save()
    return web.json_response(dict(lost=lost))        # zoveel eigen podia pasten er niet meer bij, of waren stuk


def weight(path):
    """Hoeveel plaats een map inneemt, in bytes."""
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path)
            for f in fs if os.path.exists(os.path.join(r, f)))


def stored():
    """Hoeveel plaats alles inneemt, in bytes: de analyses van eigen bestanden, wat al luisterend geleerd is, en de hele datamap."""
    out = dict(files=0, heard=0)
    for e in list(core.lib.items.values()):
        k = {"bestand": "files", "spotify": "heard"}.get(e.meta["source"])
        for f in (e.path, e.path[:-4] + ".json") if k and e.path else ():
            out[k] += os.path.getsize(f) if os.path.exists(f) else 0
    return dict(out, all=weight(DATA))


@routes.get("/api/about")
async def about(req):
    """Technische gegevens voor onderaan de instellingen. Geen sleutels."""
    n = collections.Counter(e.meta["source"] for e in core.lib.items.values())
    return web.json_response(dict(version=VERSION, analysis=REV, python=sys.version.split()[0], port=PORT,
            bridge=core.cfg["hue"].get("ip"), uptime=int(time.time() - core.t0),
                                  data=DATA, size=await asyncio.to_thread(stored), files=n["bestand"],
                                      heard=n["spotify"], genres=len(core.names.tags), lyrics=len(core.lyrics.songs)))


@routes.post("/api/clear")
async def clear(req):
    """Wist opgeslagen analyses. Eigen bestanden worden meteen opnieuw geanalyseerd; wat je beluisterde, leert de app opnieuw als je het speelt."""
    what = (await req.json()).get("what")
    if what in ("files", "heard"):
        await asyncio.to_thread(core.lib.clear, "bestand" if what == "files" else "spotify")
        if what == "files":
            async def again():
                while core.lib.busy:            # een lopende ronde eerst laten uitlopen
                    await asyncio.sleep(1)
                await asyncio.to_thread(core.lib.scan)
            core.spawn(again())
    else:
        raise RuntimeError("Unknown button")
    return web.json_response({})


@routes.post("/api/library/remove")
async def lib_remove(req):
    core.lib.remove(str((await req.json()).get("id")))
    return web.json_response({})


HIDDEN = {"proc", "sys", "dev", "etc", "usr", "bin", "sbin", "lib", "lib64", "boot", "run", "app", "tmp", "var",
        "root", "opt", "srv",
          "Windows", "Program Files", "Program Files (x86)", "ProgramData", "$Recycle.Bin",
              "System Volume Information"}


def browse(path):
    path = os.path.normpath(path)
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    top, out, songs = os.path.dirname(path) == path, [], 0
    try:
        for q in sorted(os.scandir(path), key=lambda q: q.name.lower()):
            if q.name.startswith(".") or top and q.name in HIDDEN:
                continue
            if q.is_dir():
                out.append(q.name)
            elif q.name.lower().endswith(EXT):
                songs += 1
    except OSError:
        raise RuntimeError("The server may not open that folder")
    return dict(path=path, parent=None if top else os.path.dirname(path), folders=out[:500], songs=songs)


def home_made(crt, key):
    """The same certificate as openssl makes, for computers without openssl (Windows)."""
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import rsa
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name, now = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "lichtshow")]), datetime.datetime.now(
            datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(
            x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650))
         .add_extension(x509.SubjectAlternativeName([x509.DNSName("lichtshow.local")]), False).sign(k,
             hashes.SHA256()))
    with open(key, "wb") as f:
        f.write(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.TraditionalOpenSSL, ser.NoEncryption()))
    with open(crt, "wb") as f:
        f.write(c.public_bytes(ser.Encoding.PEM))


def certificate():
    crt, key = os.path.join(DATA, "cert.pem"), os.path.join(DATA, "key.pem")
    if not os.path.exists(crt):
        if os.name == "nt":
            home_made(crt, key)
        else:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650", "-subj",
                            "/CN=lichtshow", "-addext", "subjectAltName=DNS:lichtshow.local", "-keyout", key, "-out",
                                crt],
                           check=True, capture_output=True)
        os.chmod(key, 0o600)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(crt, key)
    return c


async def local(app):
    """Everything on one PC (start-windows.ps1): the page over plain http that only this PC can reach, so the browser doesn't warn, and
    https for the sound program, or for phones on the same network when PHONE=1."""
    run = web.AppRunner(app, access_log=None, shutdown_timeout=3)
    await run.setup()
    await web.TCPSite(run, "0.0.0.0" if os.environ.get("PHONE") == "1" else "127.0.0.1", PORT,
            ssl_context=certificate()).start()
    await web.TCPSite(run, "127.0.0.1", PORT + 1).start()
    with open(os.path.join(DATA, "cert.pem"), encoding="utf8") as f:
        cert = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest()
    # the sound program on this same PC needs no pairing
    with open(os.path.join(DATA, "pc.json"), "w", encoding="utf8") as f:
        json.dump(dict(server=f"127.0.0.1:{PORT}", key=core.cfg["key"], cert=cert), f)
    try:
        await asyncio.Event().wait()
    finally:
        await run.cleanup()


async def on_start(app):
    for loop in (core.lights, core.genre_loop, core.names_loop, core.calib_loop, core.hue_loop, core.matcher,
            core.broadcast, core.sp.run):
        core.spawn(core.keep(loop))
    core.spawn(asyncio.to_thread(core.lib.scan))
    core.spawn(asyncio.to_thread(Demo.load))
    if core.cfg["hue"].get("user") and not SIM:
        async def first():
            try:
                await core.hue.load()
            except Exception as e:
                core.hue.status = f"can't reach the bridge ({type(e).__name__})"
        core.spawn(first())


async def on_stop(app):
    for t in list(core.tasks):
        t.cancel()
    await core.hue.stop()
    core.lib.close()


def site():
    """De webserver zelf, nog zonder iets dat op de achtergrond draait."""
    app = web.Application(middlewares=[guard], client_max_size=1 << 16)
    app.add_routes(routes)
    app.router.add_static("/static", os.path.join(HERE, "static"))

    async def fresh(req, resp):             # na een update nooit nieuwe en oude bestanden door elkaar
        if req.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-cache"
    app.on_response_prepare.append(fresh)
    return app


def main():
    global core
    core = Core()
    app = site()
    app.on_startup.append(on_start)
    app.on_shutdown.append(on_stop)
    if os.environ.get("LOCAL") == "1":
        try:
            asyncio.run(local(app))
        except KeyboardInterrupt:
            pass
        return
    http = os.environ.get("PLAIN_HTTP") == "1"  # alleen om lokaal te testen
    print(f"Access code: {core.cfg['key']}", flush=True)
    web.run_app(app, host="127.0.0.1" if http else "0.0.0.0", port=PORT, ssl_context=None if http else certificate(),
                access_log=None, shutdown_timeout=3)


if __name__ == "__main__":
    main()
