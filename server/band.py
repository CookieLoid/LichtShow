"""Who is on the stage: the dj, a band, an orchestra, or one or two people with a guitar or a piano? And with which
instruments?

The genre name says the most. With no name the sound decides: does it sound like dance music or like played music, and
are there hits in it? Of the instruments only drums, bass and long held sounds can be reliably heard (telling a piano
and a synth apart worked in only 30 out of 100 cases on 171 separate recordings); the rest is the usual line-up of the
genre, which adjusts to what is heard by ear. If the app is not sure, the dj stays."""
import json
import os
import re

import numpy as np

import features
import genre
import moments
from maths import clamp

DJ, STEP = dict(kind="dj", kit=[]), int(2.5 * features.FPS)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "band.json")) as f:
    M, S, W, B = (np.array(v) for v in json.load(f))

# (who, how surely the name says so, line-up) per group of genres; the first group that fits counts. Below 2: the
# sound may still turn it around.
ROCK = "vocals electric bass drums electric"
POP = "vocals electric bass drums keys"
ELECTRO = "vocals synth electric bass drums"
GROUPS = [(who, sure, kit.split(), re.compile(r"\b(" + "|".join(words.split("; ")) + r")\b"))
        for who, sure, kit, words in (
    ("dj", 4, "vocals",
        "rap; hip hop; hiphop; hip hop rap; boom bap; crunk; grime; drill; trap; dancehall; reggaeton; perreo; "
        "baile funk; funk carioca"),
    ("band", 4, ROCK,
        "hardcore punk; metalcore; deathcore; post hardcore; grindcore; djent; [a-z]* ?metal; industrial rock"),
    ("dj", 4, "",
        "hardcore; gabber; frenchcore; speedcore; terrorcore; uptempo; hardstyle; rawstyle; jumpstyle; industrial; "
        "schranz; hypertechno; hard bass; hardbass; hardtek; tekno; breakcore; crossbreed; neurofunk; jump up; "
     "rave; hard dance; makina; donk; [a-z]* ?techno; [a-z]* ?trance; goa; big room; riddim; brostep; drum and bass; "
     "dnb; drumstep; ebm; tearout; halftime; dubstep; acid(?! jazz); [a-z]* ?house; jungle; edm; melbourne bounce; "
     "eurodance; future rave; festival trap; dance mania; bassline; breakbeat; breaks; big beat; phonk; gqom; "
     "hands up; italo dance; speed garage; uk garage; footwork; juke; electroclash; bounce; stutter; moombahton; "
     "2 step; "
     "liquid funk; future bass; bass music; glitch hop; amapiano; hi nrg; remixes; mashup; club; dub techno; "
     "minimal"),
    ("band", 2.5, ELECTRO,
        "synth ?pop; electropop; electro pop; electro pop dance; new wave; indietronica; hyperpop; k pop; dance pop; "
        "europop; indie dance; bubblegum pop"),
    ("dj", 2, "",
        "electronic; electronica; dance; idm; chillwave; downtempo; ambient; electro; party; feest; retrowave; "
        "synthwave; darkwave; chiptune; trip hop; lounge; chillout; chill out; chill; lofi; lo fi"),
    ("orchestra", 4, "",
        "classical; klassiek; klassieke muziek; neoclassical; modern classical; baroque; opera; requiem; "
        "string quartet; chamber music; film score; filmmuziek; score; cinematic; orchestral; orchestra; "
        "anime score; symphony"),
    ("orchestra", 1.5, "", "soundtracks?; ost; movie tunes; video game music; choral; choir; gregorian"),
    ("solo", 3, "piano", "piano"),
    ("solo", 3, "vocals acoustic", "singer songwriter; acoustic; akoestisch; ballads?; slows?; love songs; lullaby"),
    ("band", 4, "vocals vocals vocals", "a cappella"),
    ("band", 4, "vocals piano upright drums brass sax",
        "swing; big band; adult standards; vocal jazz; easy listening"),
    ("band", 4, "piano upright drums sax", "[a-z]* ?jazz; bebop; fusion"),
    ("band", 4, "vocals acoustic violin bass drums",
        "country; country pop; country rock; bluegrass; americana; celtic punk; folk rock; indie folk; folk metal"),
    ("band", 4, "vocals acoustic violin accordion percussion",
        "folk; celtic; irish folk; klezmer; world; world music; rai; kleinkunst"),
    ("band", 4, "vocals acoustic percussion upright", "flamenco; bossa nova; fado; mariachi"),
    ("band", 4, "vocals accordion violin piano upright", "tango; chanson; variete francaise; musicals?; show tunes"),
    ("band", 4, "vocals bass drums brass percussion keys",
        "salsa; samba; merengue; cumbia; bachata; latin; latin pop; soca; forro; zouk; kizomba; afrobeats?; "
        "afro pop"),
    ("band", 4, "vocals electric bass drums brass keys percussion", "reggae; ska; ska punk; dub"),
    ("band", 4, "vocals electric bass drums brass keys percussion",
        "funk; soul; motown; neo soul; quiet storm; gospel; acid jazz; nu jazz; boogie"),
    ("band", 2.5, "vocals electric bass drums brass keys percussion", "disco; italo disco; nu disco"),
    ("band", 4, "vocals electric bass drums keys", "blues"),
    ("band", 1.2, "vocals accordion bass drums brass keys",
        "carnaval; carnival; karneval; fasching; apres ski; schlager; schlagerparty; polka; balkan; balkan beats; "
        "turbo folk; levenslied; volksmuziek"),
    ("band", 4, ROCK,
        "[a-z]* ?rock; rock and roll; rockabilly; metal; punk; pop punk; post punk; grunge; emo; shoegaze; britpop; "
        "slowcore"),
    ("band", 3, POP,
        "bollywood; desi pop; r and b; rnb; pop r and b; contemporary r and b; urban contemporary; nederpop; indie; "
        "alternative; indie pop; oldies; sixties; seventies; eighties; nineties"),
    ("band", 1.5, POP,
        "[a-z]* ?pop; boy band; girl group; variety; disney; christmas; kerst; children; kinderliedjes; wedding; "
        "trouw; bruiloft; foute; foute muziek; guilty pleasures; girl music"))]
KINDS = ("dj", "band", "orchestra", "solo")
# this is what listening by ear calls music that is played by a dj
DANCE = ("hardcore", "hardstyle", "industrial techno", "techno", "drum & bass", "dubstep", "house", "hard dance",
        "dance")


def named(names):
    """What the genre names say: (dj versus played in log odds, who plays then, line-up), the more precise one first.
    Without names (0, "", [])."""
    best, lean, tot = None, 0.0, 0.0
    for i, n in enumerate(names):
        s = genre.norm(n)
        hit = next((g for g in GROUPS if g[3].search(s)), None)
        if hit:
            who, sure, kit, _ = hit
            w = genre.exact(n) / (1 + i)
            lean, tot = lean + w * (sure if who == "dj" else -sure), tot + w
            if best is None or sure * w > 1.3 * best[0]:
                best = (sure * w, who, kit, sure)
    if best is None:
        return 0.0, "", []
    lean /= tot
    _, who, kit, sure = best
    if (who == "dj") != (lean > 0):  # the names contradict each other: then no line-up that does not fit
        who, kit = ("dj", []) if lean > 0 else ("band", POP.split())
    return lean, who, list(kit)


def dance(f):
    """Does this piece of a few seconds sound like dance music (above zero) or like played music (below zero)?
    Learned from 580 songs."""
    x = genre.brief(f)
    return clamp(np.clip((x - M) / S, -4, 4) @ W + B, -4, 4) if len(x) == len(M) else 0.0


def beaten(f):
    """0..1: are there drums in this piece? And how full does it sound between the note attacks: a string section
    holds on, a piano dies away."""
    on = f[f[:, 0] > 0.02, 5:9] if len(f) else f
    if len(on) < features.FPS:
        return 0.0, 0.2
    snare, hat = np.percentile(on[:, 2], 97), np.percentile(on[:, 3], 97)
    return clamp(max((snare - 0.27) / 0.08, (hat - 0.36) / 0.12), 0, 1), float(np.median(on.sum(1)))


def colour(F):
    """How much bass is in it, how much the sounds hold on (synths, strings) and how bright it sounds."""
    F = F[F[:, 0] > 0.02]
    if len(F) < 5 * features.FPS:
        return None
    mid = float((F[:, 2] + F[:, 3]).mean()) + 0.02
    return float(F[:, 1].mean()) / mid, float(np.mean(moments.airy(F, len(F)))), float(
            F[:, 3].mean() / (F[:, 2].mean() + 0.02))


def suit(kit, sound, firm):
    """The usual line-up of a genre, adjusted to what really sounds. `firm`: the genre fixes the guitars, as with
    rock."""
    if not sound:
        return kit
    low, held, bright = sound
    swap = {}
    if "synth" not in kit and held > 0.42:
        swap["keys"] = "synth"  # long held pads: a synth
    elif held < 0.12 and bright < 1.05:
        swap["keys"] = "piano"  # separate notes that die away
    if not firm and bright < 0.8 and "acoustic" not in kit:
        swap["electric"] = "acoustic"  # warm and soft: no electric guitar
    out = [swap.get(k, k) for k in kit]
    if low < 0.27 and len(out) > 3:
        out = [k for k in out if k not in ("bass", "upright")]
    return out


def whole(F):
    """The same for a song that is completely known: (dance, drums, full, number of pieces, tone colour)."""
    F = np.asarray(F[:9000], np.float32)
    P = [F[i:i + STEP] for i in range(0, len(F) - STEP + 1, 2 * STEP)]
    P = [p for p in P if p[:, 0].mean() > 0.02]
    if not P:
        return 0.0, 0.0, 0.2, 0, None
    drums, full = beaten(F)
    return float(np.mean([dance(p) for p in P])), drums, full, len(P), colour(F)


class Band:
    """Follows what is playing and says who belongs on the stage. A first verdict comes after a few seconds; after
    that the opposite must become clearer and clearer before anyone leaves the stage."""

    def __init__(self):
        self.act = DJ
        self.key = None
        self.t0 = 0.0
        self.moved = 0.0
        self.last = 0.0
        self.settled = False  # has there been a real verdict on this song yet?
        self.names = self.told = None  # the genre names now, and the ones the line-up was chosen with
        self.fresh()

    def fresh(self):
        self.sum, self.n, self.at, self.seen, self.tint = 0.0, 0.0, None, np.zeros((0, features.NF), np.float32), None

    def listen(self, F, count, born):
        """Add the last seconds of music nobody knows yet."""
        if self.at is None:
            self.at = max(born, count - STEP)
        new = min(count - self.at, len(F))
        if new < features.FPS or count - born < 1.5 * features.FPS:
            return
        self.at = count
        f = F[-int(min(STEP, count - born, len(F))):]
        self.seen = np.concatenate([self.seen, F[-new:]])[-30 * features.FPS:]
        if f[:, 0].mean() > 0.02:  # silence says nothing
            self.sum, self.n = self.sum + min(new / STEP, 1) * dance(f), self.n + min(new / STEP, 1)

    def step(self, now, key, names, energy=None, song=None, live=None, heard=None):
        """`key` recognizes the song, `names` the genre names, `song` the result of whole() of a known song with its
        `energy`, `live` = (F, count, born) of what can be heard, `heard` = which genre the sound resembles.
        Returns who is playing."""
        if key != self.key:
            self.key, self.t0, self.moved, self.settled = key, now, 0.0, False
            self.fresh()
        # an hour-long mix is also just one song: old changes fade
        self.moved, self.last = self.moved * 0.5 ** (max(0.0, now - self.last) / 60), now
        lean, who, kit = named(names)
        self.names = (key, *names)
        self.sound = None
        if song and song[3]:
            z, drums, full, n, sound = (*song, None)[:5]
            x = 2.2 * z + (clamp((energy - 0.67) / 0.06, -3, 3) if energy is not None else 0)
            sure = 1.0
        else:
            if live and len(live[0]):
                self.listen(*live)
            n, x = self.n, 2.2 * self.sum / (self.n + 1)
            drums, full = beaten(self.seen)
            # once is enough: after about fifteen seconds the line-up adjusts
            if n >= 6 and self.tint is None:
                self.tint = colour(self.seen)
            sound = self.tint
            # only after about fifteen seconds is it clear that there really are no drums
            sure = min(1.0, n / 6)
            if who == "band":
                drums = 1.0  # a long intro of a pop song is not a ballad yet
        if not n and not lean:  # nothing heard yet and no name
            if now - self.t0 > 12:
                self.set(DJ)
            return self.act
        # lots of vocals or an old riff in it: it stays dance music if everything else sounds like it
        if heard in DANCE:
            x += (3.0 if (energy or 0) >= 0.8 else 1.5) * sure
            if (energy or 0) >= 0.85:
                x = max(x, 1.3)
        x = clamp(x, -3.4, 3.4)  # a clear genre name always beats listening by ear
        score = lean + x + (0.6 * 3 / (3 + n) if not lean else 0)
        # every change within a song makes the next one harder
        hard = 1 + 0.5 * min(1.0, max(0.0, now - self.t0) / 30) + self.moved
        was = self.act["kind"] == "dj"
        # who stood there for the previous song says nothing about this song
        if sure >= 1 and not self.settled:
            self.settled, was = True, score > (0 if lean else -0.3)
        dj = True if score > 0.5 * hard else False if score < -0.6 * hard else was
        # it stays in doubt: then the dj should be there
        if now - self.t0 > 8 and not self.moved and not lean and abs(score) < 0.3:
            dj = True
        if dj:
            self.set(dict(kind="dj", kit=kit if who == "dj" else []))
        else:
            act = self.cast(who, kit, lean, score, drums, full, sure, heard)
            if act["kind"] == "band":
                act["kit"] = suit(act["kit"], sound,
                        act["kit"][:2] == ROCK.split()[:2] and act["kit"].count("electric") > 1)
            # now it has really been heard what is playing: the line-up may adjust to it once
            self.sound = bool(sound)
            self.set(act, drums)
        return self.act

    def cast(self, who, kit, lean, score, drums, full, sure, heard=None):
        """No dj: then who? Only whether there are drums can really be heard."""
        bare = (drums < 0.35 and sure >= 1 and (lean or score < -1)
                or drums < 0.6 and self.act["kind"] in ("orchestra", "solo"))
        # film music can also be a pop song: then you hear drums
        if who == "orchestra" and (lean < -3 or bare or sure < 1 and drums < 0.8):
            return dict(kind="orchestra", kit=[])
        if who == "solo":
            return (dict(kind="solo", kit=kit) if drums < 0.8
                    else dict(kind="band",
                    kit=["vocals", "acoustic", "bass", "drums", "keys"] if "acoustic" in kit
                    else ["piano", "upright", "drums"]))
        # it sounds like pop or rock: then a piece without drums is not an orchestra yet
        if bare and not who and heard not in (None, "calm music"):
            return dict(kind="band", kit=POP.split())
        if bare:
            if not who or who == "orchestra":
                return dict(kind="orchestra", kit=[]) if full > 0.215 else dict(kind="solo", kit=["piano"])
            left = [k for k in kit if k not in ("drums", "percussion")]
            return dict(kind="solo", kit=["vocals", "piano"]) if kit == POP.split() else dict(kind="band", kit=left)
        return dict(kind="band", kit=kit if who == "band" else (ELECTRO if score > -1.2 else POP).split())

    def set(self, act, drums=0.0):
        if act["kind"] != self.act["kind"]:
            # enough walking back and forth
            if self.moved > (1.9 if "dj" in (act["kind"], self.act["kind"]) or drums > 0.8 else 0.85):
                return
            self.moved += 1
        elif (self.names, self.sound) == self.told or self.names == (self.told or (None,))[0] and not self.sound:
            # the same people do not switch instruments in the middle of a song
            return
        self.act, self.told = act, (self.names, self.sound)
