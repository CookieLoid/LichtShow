"""Pictures for the lyrics: if a waterfall, rain or a starry sky occurs in the song, the LED screen on the page may
show it briefly.

This runs entirely on this server, with a word list in five languages; no AI service or key is needed. The title
always counts. The lyrics themselves are only looked up if the user turns that on (LRCLIB, an open database; only
title, album, artist and duration are sent out). Nothing of the lyrics is stored or shown: only at which second which
picture belongs."""
import asyncio
import functools
import json
import os
import re
import unicodedata

import aiohttp

import genre
from names import clean

URL = "https://lrclib.net/api/"

# picture: (words that say enough on their own, words that only count if they come back or are in the title). A * is
# any continuation. From top to bottom: if two pictures are in one line, the upper one wins.
WORDS = {
    "rocket": ("rocket* spaceship* astronaut* raket* rakete* ruimteschip* raumschiff* fusee* cohete*", ""),
    "volcano": ("volcano* lava vulkaan* vulkan* volcan* erupt*", ""),
    "wolf": ("wolf wolves wolven wolfe loup loups lobo lobos howl howling", ""),
    "lion": ("lion lions lioness leeuw leeuwen lowe lowen", ""),
    "wings": ("wings vleugels flugel ailes", "angel angels engel engelen engeln ange anges angeles"),
    "crown": ("crown crowns kroon krone couronne",
        "king kings queen queens koning koningin konig konigin roi reine rey reina"),
    "disco": ("disco discotheque* discotheek discoteca* mirrorball discobal discokugel",
        "dancefloor dance-floor dansvloer tanzflache"),
    "ghost": ("ghost ghosts haunted geist geister spook fantome fantomes fantasma*", ""),
    "skull": (
        "skull skulls skeleton* devil* demon demons duivel* teufel* diable* diablo* doodshoofd totenkopf calavera*",
        ""),
    "train": ("train trains trein treinen zug railway railroad tren trenes", ""),
    "plane": ("airplane* aeroplane* vliegtuig* flugzeug* avion avions aviones jet-plane", "plane planes airport"),
    "boat": ("boat boats sailboat* sailor* sailing bateau bateaux schiff schiffe barco barcos zeilboot",
        "ship ships schip boot boten"),
    "robot": ("robot* cyborg* android androids", "machine machines"),
    "balloons": ("balloon* ballon ballons ballonnen luftballon* globos", ""),
    "forest": ("forest* jungle* bos bossen woud wald walder dschungel foret forets bosque selva",
        "tree trees woods bomen baum baume arbre"),
    "desert": ("desert deserts sahara woestijn* wuste desierto oasis pyramid*", "sand"),
    "party": ("confetti birthday verjaardag geburtstag anniversaire cumpleanos",
        "party feest feestje fiesta fete celebrate celebration"),
    "hands": (
        "hands-up hands-in-the-air handen-in-de-lucht handjes-in-de-lucht hande-hoch hande-zum-himmel mains-en-lair "
        "manos-arriba",
        "hands handen handjes hande mains manos"),
    "lips": ("lips lippen levres labios lipstick",
        "kiss kisses kissing kus kussen kuss kusse bisou bisous beso besos"),
    "phone": ("telephone telefoon telefon telefono", "phone calling ring-ring"),
    "music": ("guitar* gitaar* gitarre* guitare* guitarra* violin* viool melody melodie melodia",
        "music muziek musik musique musica song songs chanson cancion"),
    "waterfall": ("waterfall* waterval* wasserfall* cascade cascades cascada*", ""),
    "fireworks": ("firework* vuurwerk feuerwerk* artifice", "sparks"),
    "lightning": (
        "lightning thunder* storm storms stormy bliksem* onweer donder blitz blitze gewitter donner orage* tonnerre "
        "foudre relampago* tormenta* rayo rayos",
        ""),
    "rainbow": ("rainbow* regenboog regenbogen arc-en-ciel arcoiris", ""),
    "butterflies": ("butterfl* vlinder* schmetterling* papillon* mariposa*", ""),
    "diamonds": ("diamond* diamant* diamante*", "jewel* juwel* crystal*"),
    "money": ("money cash dollar* euros geld argent dinero millionaire* make-it-rain", "bills rich"),
    "planets": (
        "galaxy galaxies universe planet planets planete* planeta* cosmic cosmos heelal universum weltall "
        "outer-space milky-way",
        "space gravity orbit"),
    "clock": (
        "clock clocks tick-tock tik-tok midnight klok klokken uhr horloge reloj middernacht mitternacht minuit "
        "medianoche",
        ""),
    "bubbles": ("bubble* champagne bubbels zeepbel* seifenblase* bulles burbujas", ""),
    "glass": ("shatter* broken-glass scherven gebroken-glas scherben",
        "glass mirror mirrors spiegel spiegels miroir"),
    "snow": ("snow snowflake* snowing blizzard sneeuw* schnee schneeflocke* neige nieve",
        "winter ice frozen hiver invierno"),
    "petals": (
        "flower flowers petal* blossom* bloem bloemen blume blumen fleur fleurs flores tulp* tulip* rosen rozen",
        "rose roses roos rosa garden bloom*"),
    "birds": ("bird birds eagle* seagull* swallows vogel vogels vogel* oiseau* pajaro* feather*",
        "fly flying vliegen fliegen voler volar"),
    "city": ("city cities skyline downtown skyscraper* stad steden stadt ville ciudad new-york manhattan",
        "streets street-lights town"),
    "road": ("highway* freeway road roads autobahn snelweg autoroute carretera", "drive driving street"),
    "mountains": ("mountain* bergen gebirge montagne* montana* hilltop", "hills valley berge"),
    "stars": ("stars starlight starry sterren sterne etoiles estrellas shooting-star falling-star",
        "star ster stern etoile estrella"),
    "moon": ("moon moonlight maan maanlicht mond mondlicht mondschein lune luna", ""),
    "ocean": (
        "ocean* sea seas beach beaches zee oceaan ozean* meer strand wellen golven vagues plage oceano* playa olas "
        "island",
        "waves wave water mer mar river swim"),
    "sun": ("sunshine sunlight sunrise sunset zonneschijn zonlicht zonsondergang sonnenschein soleil",
        "sun zon sonne sol summer zomer sommer"),
    "fire": ("flame flames burning vlam vlammen flammen feuer vuur incendie fuego llamas inferno wildfire",
        "fire burn feu heat"),
    "rain": ("rain raining raindrops rainy regen regent regnet pluie lluvia",
        "tears tranen tranen larmes lagrimas puddle*"),
    "eyes": ("", "eyes ogen augen yeux ojos"),
    "heart": ("heartbeat heartbeats hartslag herzschlag",
        "heart hearts hart hartje harten herz herzen coeur corazon"),
    "clouds": ("clouds wolken nuages nubes", "sky skies cloud hemel lucht himmel ciel cielo heaven"),
}
NOT = "ice-cream cloud-nine rainbow-six"  # fixed expressions that mean something else
# seconds between two pictures, between twice the same one, and how long one stays
LEAST, AGAIN, LONG = 14.0, 25.0, 9.0


def plain(text):
    """Lower case without accents; hyphens and punctuation become a space."""
    t = unicodedata.normalize("NFKD", text.lower().replace("œ", "oe").replace("'", "").replace("’", ""))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def build(words):
    parts = [r"\s".join(re.escape(p) for p in plain(w.rstrip("*")).split()) + (r"\w*" if w.endswith("*") else "")
            for w in words.split()]
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b") if parts else None


FIND = {k: (build(a), build(b)) for k, (a, b) in WORDS.items()}
SKIP = build(NOT)


def hits(line):
    """All pictures in a line: [(picture, strong?, where in the line 0..1)], the most striking first."""
    t = SKIP.sub(" ", plain(line))
    out = []
    for name, two in FIND.items():
        for strong, rx in zip((True, False), two):
            m = rx.search(t) if rx else None
            if m:
                out.append((name, strong, m.start() / max(len(t), 1)))
                break
    return sorted(out, key=lambda x: not x[1])


@functools.lru_cache(512)
def title(text):
    """The picture that goes with the title, or ""."""
    h = hits(clean(text))
    return h[0][0] if h else ""


def cues(synced, name=""):
    """[[second, picture], ...] from lyrics with timestamps. Single words that occur in every song (heart, eyes,
    fire) only count when they really belong to this song: they are in the title or come back."""
    lines = []
    for row in synced.splitlines():
        m = re.match(r"\s*((?:\[\d+:\d+(?:[.:]\d+)?\]\s*)+)(.*)", row)
        if m:
            for a, b in re.findall(r"\[(\d+):(\d+(?:[.:]\d+)?)\]", m.group(1)):
                lines.append((int(a) * 60 + float(b.replace(":", ".")), m.group(2)))
    lines.sort()
    found = [(t, min(lines[i + 1][0] if i + 1 < len(lines) else t + 4, t + 8) - t, hits(x))
            for i, (t, x) in enumerate(lines)]
    own, count = title(name), {}
    for _, _, h in found:
        for k, _, _ in h:
            count[k] = count.get(k, 0) + 1
    out = []
    for t, dur, h in found:
        good = [q for q in h if q[1] or q[0] == own or count[q[0]] >= 3]
        if not good:
            continue
        k, _, at = min(good, key=lambda q: (q[0] != own, not q[1]))
        t = max(0.0, t + 0.85 * at * dur - 0.4)  # on the word itself, with a breath to fade in
        if out and t - out[-1][0] < LEAST or any(p == k and t - s < AGAIN for s, p in out):
            continue
        out.append([round(t, 1), k])
    return out


class Lyrics:
    def __init__(self, path):
        self.path = path
        self.songs = {}
        self.wait = {}
        self.rest = 0.0
        try:
            with open(path, encoding="utf8") as f:
                self.songs = {str(k): [[float(t), str(p)] for t, p in v if p in WORDS]
                        for k, v in json.load(f).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    @staticmethod
    def key(artist, name):
        return genre.norm(artist or "") + "|" + genre.norm(clean(name or ""))

    def at(self, artist, name, pos, cue, online):
        """The picture for this moment, or "". Without timestamps the title shows its picture shortly after the start
        and after every drop."""
        own = self.songs.get(self.key(artist, name)) if online else None
        if own:
            return (next((p for t, p in reversed(own) if t <= pos), "") if any(t <= pos < t + LONG for t, _ in own)
                    else "")
        if 10 < pos < 10 + LONG or cue.section == "drop" and 3 < cue.since_drop < 3 + LONG:
            return title(name or "")
        return ""

    @staticmethod
    def pick(dur, rows):
        """The timed lyrics whose duration fits this song."""
        ok = [r
                for r in rows if isinstance(r, dict) and r.get("syncedLyrics")
                and abs(float(r.get("duration") or 0) - dur) <= 3]
        return min(ok, key=lambda r: abs(float(r["duration"]) - dur))["syncedLyrics"] if ok else ""

    async def look(self, artist, name, dur, now):
        k = self.key(artist, name)
        n = self.wait.get(k, (0, 0))[1]
        if (not artist or not name or not dur or k in self.songs or now < max(self.rest, self.wait.get(k, (0, 0))[0])
                or n > 4):
            return
        self.wait[k] = (now + 20 * 3 ** n, n + 1)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15),
                headers={"User-Agent": "light-show/1.0"}) as s:
            text = None
            for path, ask in (("get", dict(track_name=clean(name), artist_name=artist, duration=str(round(dur)))),
                    ("search", dict(track_name=clean(name), artist_name=artist))):
                async with s.get(URL + path, params=ask) as r:
                    if r.status == 429:
                        after = r.headers.get("Retry-After", "")
                        self.rest = now + (min(3600, int(after)) if after.isdigit() else 60)
                        return
                    if r.status == 404:
                        text = ""
                        continue
                    if r.status != 200:
                        return
                    d = await r.json(content_type=None)
                    text = self.pick(dur, d if isinstance(d, list) else [d])
                if text:
                    break
        if text is None:
            return
        self.songs[k] = cues(text, name)  # only time and picture; the lyrics themselves disappear here
        self.wait.pop(k, None)
        await asyncio.to_thread(self.save)

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(dict(list(self.songs.items())[-6000:]), f)
        os.replace(tmp, self.path)
