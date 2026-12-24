"""Which genre is this, and how energetic should the show be?

Two sources complement each other. A name (the folder of your own file) says a lot, but is not always there. The sound
is always there: how the rhythm is built, how the kick compares to the rest, how densely everything is packed. This
was learned from our own genre folders and tested on genres that were not among them. The result is an energy from 0
(film music) to 1 (hardcore)."""
import os
import re
import unicodedata

import numpy as np

import features
import rhythm
import structure
from maths import clamp

# energy per genre; the longest word that fits counts, several genres are averaged
LEVELS = {
    1.0: "hardcore; gabber; frenchcore; speedcore; terrorcore; uptempo; happy hardcore; hardstyle; rawstyle; "
         "euphoric hardstyle; jumpstyle; hard techno; "
         "industrial techno; industrial; schranz; hypertechno; hard bass; hardbass; hardtek; tekno; breakcore; "
         "crossbreed; neurofunk; jump up; rave; hard dance; makina; donk",
    0.95: "tech trance; hard trance; hard house; psytrance; psy trance; goa; goa trance; big room; big room house; "
          "riddim; brostep; drum and bass; dnb; "
          "drumstep; ebm; deathcore; grindcore; electro house; tearout; halftime",
    0.88: "dubstep; acid; acid techno; peak time techno; bass house; jungle; edm; melbourne bounce; eurodance; "
          "drift phonk; future rave; hard dance pop; "
          "death metal; black metal; thrash metal; metalcore; djent; festival trap; hardcore punk; dance mania",
    0.82: "techno; detroit techno; tech house; trance; uplifting trance; vocal trance",
    0.8: "house; future house; slap house; euro house; bassline; breakbeat; breaks; big beat; acid house; "
         "jackin house; electro; nu metal; metal; heavy metal; power metal; industrial metal; "
         "industrial rock; hyperpop; phonk; baile funk; funk carioca; gqom; hands up; italo dance; uk hardcore; "
         "speed garage; ghetto house; footwork; juke; electroclash; bounce",
    0.72: "dance; progressive house; disco house; funky house; french house; latin house; chicago house; nu disco; "
          "stutter house; diva house; hip house; garage house; minimal techno; minimal; melodic techno; "
          "progressive trance; moombahton; uk garage; 2 step; liquid funk; liquid drum and bass; punk; punk rock; "
          "pop punk; hard rock; apres ski; soca; bhangra; crunk; trap edm; future bass; club; party",
    0.62: "carnaval; carnival; fasching; karneval; melodic house; afro house; deep house; electro swing; garage; "
          "reggaeton; disco; italo disco; hi nrg; dance pop; k pop; bubblegum pop; europop; grunge; garage rock; "
          "ska; "
          "ska punk; merengue; samba; forro; grime; drill; dancehall; electronic; electro pop dance; balkan; "
          "balkan beats; turbo folk; schlager; schlagerparty; polka; emo; perreo; bass music; mashup; remixes",
    0.52: "trap; rap; hip hop; hiphop; gangsta rap; boom bap; east coast hip hop; west coast rap; southern hip hop; "
          "pop rap; rock; alternative rock; rock and roll; rockabilly; indie dance; indie rock; "
          "post punk; new wave; funk; electropop; synth pop; synthpop; latin pop; latin; salsa; cumbia; amapiano; "
          "afrobeats; afro pop; afrobeat; j pop; j rock; c pop; mandopop; teen pop; boy band; girl group; synthwave; "
          "retrowave; darkwave; chiptune; glitch hop; tropical house; arabic pop; bollywood; desi pop; "
          "organic house; progressive metal; gothic metal; stoner rock; southern rock; surf rock; glam rock; "
          "power pop",
    0.42: "pop; pop rock; art pop; french pop; belgian pop; nederpop; dutch pop; german pop; italian pop; "
          "spanish pop; scandipop; swedish pop; uk pop; britpop; classic rock; alternative; alternative pop; indie; "
          "indie pop; indietronica; "
          "progressive rock; psychedelic rock; psychedelic; math rock; blues rock; motown; swing; big band; "
          "electronica; idm; trip hop; r and b; rnb; contemporary r and b; pop r and b; urban contemporary; "
          "reggae; dub techno; dub; country pop; country rock; folk metal; doom metal; celtic punk; levenslied; "
          "volksmuziek; oldies; sixties; seventies; eighties; nineties; adult standards; mariachi; tango; bachata; "
          "kizomba; zouk; rai; klezmer",
    0.3: "soul; neo soul; quiet storm; soft rock; soft pop; dream pop; bedroom pop; chamber pop; baroque pop; "
         "shoegaze; folk rock; indie folk; country; americana; bluegrass; irish folk; celtic; world; world music; "
         "gospel; blues; fusion; jazz fusion; nu jazz; acid jazz; bebop; cloud rap; lo fi hip hop; jazz rap; "
         "chillwave; downtempo; chanson; variete francaise; kleinkunst; flamenco; musical; musicals; show tunes; "
         "children; kinderliedjes; disney; christmas; kerst; trailer; epic",
    0.15: "folk; singer songwriter; acoustic; akoestisch; ballad; ballads; slow; slows; love songs; jazz; "
          "smooth jazz; vocal jazz; cool jazz; bossa nova; fado; lofi; lo fi; chillout; chill out; chill; lounge; "
          "easy listening; "
          "a cappella; post rock; slowcore; soundtrack; soundtracks; film score; filmmuziek; score; ost; cinematic; "
          "orchestral; orchestra; epic orchestral; video game music; game; anime score; movie tunes; trip ambient",
    0.03: "ambient; dark ambient; drone; new age; classical; klassiek; klassieke muziek; neoclassical; "
          "modern classical; baroque; opera; choral; choir; piano; string quartet; chamber music; requiem; "
          "gregorian; meditation; yoga; "
          "sleep; slaap; relax; relaxation; healing; nature sounds; white noise; rain; asmr; lullaby; spoken word; "
          "podcast; audiobook; comedy; hoorspel",
}
# folders with all sorts of things mixed together
LOOSE = {"foute muziek": 0.55, "foute": 0.55, "guilty pleasures": 0.55, "wedding": 0.4, "trouw": 0.4,
        "bruiloft": 0.4, "girl music": 0.45, "remixes": 0.65, "party": 0.65, "feest": 0.65}


def norm(name):
    s = unicodedata.normalize("NFKD", str(name).lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"\s*(&|\bn\b|\+)\s*", " and ", re.sub(r"'n'|\bn\b'?", "n", s))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


KNOWN = {norm(w): e for e, words in LEVELS.items() for w in words.split(";")}
KNOWN = {k: (v, 0.6) for k, v in KNOWN.items() if k} | {norm(k): (v, 0.2) for k, v in LOOSE.items()}
_WORDS = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(KNOWN, key=len, reverse=True)) + r")\b")


def named(*names):
    """(energy, weight, genres found) according to the names, or None if there is not a single known genre in them."""
    hits = [m for n in names if n for m in _WORDS.findall(norm(n))]
    if not hits:
        return None
    return float(np.mean([KNOWN[h][0] for h in hits])), max(KNOWN[h][1] for h in hits), list(dict.fromkeys(hits))


# --- sound -----------------------------------------------------------------
WIN = 10 * features.FPS


def loops(F, per):
    """How exactly does the music repeat after one and two bars, for hits, sound and pitch? A drum machine plays
    every bar the same, a band never quite."""
    out = []
    for Z in (F[:, 5:9], F[:, 1:5], F[:, 9:21]):
        Z = Z - Z.mean(0)
        S = np.r_[0, np.cumsum((Z ** 2).sum(1))]
        for b in (4, 8):
            gaps = [g for g in range(int(b * per) - 2, int(b * per) + 4) if 20 < g < len(Z) - 60]
            out.append(
                    max((float((Z[g:] * Z[:-g]).sum() / (np.sqrt((S[-1] - S[g]) * S[len(Z) - g]) + 1e-6))
                    for g in gaps),
                    default=-1.0))
    return out


def traits(F):
    """Sound of a piece of about ten seconds, independent of volume and title."""
    F = np.asarray(F, np.float32)
    n, lv, fl, ch, r = len(F), F[:, 1:5], F[:, 5:9], F[:, 9:21], F[:, 0] + 1e-5
    per, clear = rhythm.tempo(F)[:2]
    top = np.percentile(fl, 97, axis=0) + 0.05

    def peaks(x, t):
        return float(((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:]) & (x[1:-1] > t)).sum() / (n / features.FPS))

    def on(x, at):
        c = np.clip(at.astype(int), 1, n - 2)
        return np.max([x[c - 1], x[c], x[c + 1]], 0)
    k, mid = fl[:, 0], fl[:, 1] + fl[:, 2]
    # kick on every beat: four on the floor is equally strong everywhere, with little in between
    t, best, hit, shift = np.arange(0, n - per - 2, per), 0.0, np.zeros(1), 0
    for o in range(int(per)):
        v = on(k, t + o)
        if v.mean() > best:
            best, hit, shift = float(v.mean()), v, o
    between = float(on(k, t + shift + per / 2).mean())
    m = on(mid, t + shift)
    m = m[:len(m) // 4 * 4].reshape(-1, 4).mean(0) if len(m) > 7 else np.ones(4)
    s = np.array([r[i:i + 50].mean() for i in range(0, n - 49, 50)])
    peak = np.array([k[i:i + 100].max() for i in range(0, n - 99, 50)])
    tot, cn = lv.mean(0).sum() + 1e-6, ch / (ch.sum(1, keepdims=True) + 1e-6)
    a = [60 * features.FPS / per, clear, best / top[0], lv[:, 0].mean() / tot, lv[:, 1].mean() / tot,
            lv[:, 3].mean() / tot,
         peaks(k, 0.35 * top[0]), peaks(mid, 0.35 * (top[1] + top[2])), peaks(fl[:, 3], 0.35 * top[3]),
         np.log(s + 1e-4).std(), (s < 0.35 * np.percentile(s, 90)).mean(), hit.std() / (hit.mean() + 1e-6),
             between / (best + 1e-6),
         cn.max(1).mean(), np.abs(np.diff(cn[::25], axis=0)).sum(1).mean(),
         np.percentile(lv[:, 0], 20) / (np.percentile(lv[:, 0], 90) + 1e-3), (peak > 0.4 * top[0]).mean(),
             abs(m[0] + m[2] - m[1] - m[3]) / (m.sum() + 1e-6)]
    # rhythm pattern of half a bar in sixteenths, aligned on the strongest kick
    q = per / 4
    c = np.clip(np.round(np.arange(0, int((n - 4) / q) // 8 * 8) * q).astype(int), 1, n - 3)
    best, V, first = -1.0, np.zeros((8, 4)), 0
    for o in range(int(np.ceil(q))):
        v = (np.max([fl[c + o - 1], fl[np.minimum(c + o, n - 1)], fl[np.minimum(c + o + 1, n - 1)]],
                0) / top).reshape(
                -1,
                8, 4).mean(
                0)
        sums = [v[j::4, 0].sum() for j in range(4)]
        if max(sums) > best:
            best, V, first = max(sums), v, int(np.argmax(sums))
    V = np.roll(V, -first, 0)
    V = V if V[0, :2].sum() >= V[4, :2].sum() else np.roll(V, -4, 0)
    R = np.log(np.percentile(r, [10, 30, 50, 95]))
    mix = np.r_[lv.T, r[None]] + 1e-6 * np.random.default_rng(0).random((5, n))
    slow = np.array([lv[i:i + 100].mean(0) for i in range(0, n - 99, 100)]).std(0)
    return np.nan_to_num(np.concatenate([a, V.ravel(), np.percentile(lv, [10, 50, 90], axis=0).ravel(), R[:3] - R[3],
                                         np.corrcoef(mix)[np.triu_indices(5, 1)], slow, fl.mean(0) / top,
                                             (fl > 0.5 * top).mean(0), loops(F, per)])).astype(
                                             np.float64)


KINDS = ["hardcore", "hardstyle", "industrial techno", "techno", "drum & bass", "dubstep", "house", "pop",
        "party music", "calm music", "rock"]
_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "genre.npz")
M = {k: v.astype(np.float64) for k, v in np.load(_f).items()} if os.path.exists(_f) else None


def sound(X):
    """Energy 0..1 per row of features: does this piece resemble hard dance music, pop or film music?"""
    Z = np.clip((np.atleast_2d(X) - M["m"]) / M["s"], -4, 4)
    d = ((Z ** 2).sum(1)[:, None] + (M["X"] ** 2).sum(1) - 2 * Z @ M["X"].T) / Z.shape[1]
    e = np.clip(np.exp(-float(M["g"]) * d) @ M["a"] + float(M["b"]), 0, 1)
    dance = np.clip((e - 0.7) / 0.1, 0, 1)  # only for dance music is the question: club music or really hard?
    return e + dance * (0.8 + 0.1 * np.clip((hardness(Z) - 0.42) / 0.16, 0, 1.3) - e)


def hardness(Z):
    """Does dance music sound like techno and house (low) or like hardstyle, hardcore and industrial (high)? What
    weighs most is whether bass and mids move together, then how full the bass stays and how steady in pitch it
    is. Tempo counts only a little: fast is not yet hard."""
    return 1 / (1 + np.exp(-(Z @ M["h"] + float(M["hb"]))))


def weight(drive):
    """Hard parts say much more about a genre than a calm intro."""
    return 0.03 + np.asarray(drive, float) ** 2


def kinds(X):
    """Per row of features: how strongly it resembles each genre."""
    Z = np.clip((np.atleast_2d(X) - M["m"]) / M["s"], -4, 4)
    d = ((Z ** 2).sum(1)[:, None] + (M["X"] ** 2).sum(1) - 2 * Z @ M["X"].T) / Z.shape[1]
    return np.exp(-float(M["g"]) * d) @ M["k"] + M["kb"]


def label(score, e):
    """The genre the sound resembles; if the model is in doubt, only how energetic it is."""
    if score is None:
        return words(e)
    o = np.argsort(-score)
    if o[0] > 6 and e > 0.7 or o[0] < 6 and e < 0.6:  # the genre does not fit how energetic it sounds
        return words(e)
    return KINDS[o[0]] if score[o[0]] > 0.3 and score[o[0]] - score[o[1]] > 0.08 else words(e)


def parts(F, drive):
    """Sound features of a whole song in pieces of ten seconds, with their weight. `drive` is how hard it is, ten
    times per second."""
    F, X, w = np.asarray(F, np.float32), [], []
    for i in range(0, max(1, len(F) - WIN + 1), max(WIN, (len(F) - WIN) // 24 or WIN)):
        f = F[i:i + WIN]
        if len(f) >= 0.8 * WIN and f.any(1).mean() > 0.6:
            X.append(traits(f))
            w.append(float(weight(np.mean(drive[i // 5:(i + WIN) // 5] if len(drive) > i // 5 else 0))))
    return np.array(X), np.array(w)


def ceiling(vim, like):
    """A song that stomps nowhere does not deserve more energy than this: echoing guitars or wide synths often sound
    as full as dance music. If it clearly sounds like a hard genre, this does not apply: a drum & bass beat just
    never falls evenly on the beat."""
    hard = clamp((max(like[:6]) - 0.25) / 0.3, 0, 1) if like is not None else 0.0
    # without kick, notes or hits even a dark drone is not techno
    return 0.45 + 1.1 * vim + 0.6 * hard * min(1.0, vim / 0.12)


def song(F, drive, *names, done=None, vim=1.0):
    """(energy, genres, sounds like) of a whole song. `done`: the result of parts(), if it already exists, `vim`: how
    lively it is."""
    X, w = done or parts(F, drive)
    if not len(X) or not M:
        e, like = None, None
    else:
        e, like = float(np.average(sound(X), weights=w)), np.average(kinds(X), axis=0, weights=w)
        e = min(e, ceiling(vim, like))
    e, found = blend(e, *names)
    return e, found, label(like, e)


def blend(e, *names):
    k = named(*names)
    if e is None:
        return (k[0], k[2]) if k else (0.85, [])
    return ((1 - k[1]) * e + k[1] * k[0], k[2]) if k else (e, [])


def remade(e, found, X, z, drops):
    """A dance version of a pop or rap song sounds like pop on average, because of the vocals and calm parts, and is
    often in such a folder too. But its drops really are dance music. `z`: how sure listening by ear is of that
    itself (see band.dance), `drops`: how many drops there are. Then what counts is how hard the hard parts sound,
    up to ordinary club music, and dance is added to the genres. Returns (energy, genres)."""
    w = clamp((z - 0.85) / 0.6, 0, 1) if drops and len(X) else 0.0
    if e is None or not w:
        return e, found
    e = max(e, (1 - w) * e + w * min(float(np.percentile(sound(X), 90)), 0.81))
    return e, found + ["dance"] if found and w > 0.4 and named(*found)[0] < 0.6 else found


BROAD = {norm(n)
        for n in ("rock", "pop", "electronic", "electronica", "dance", "alternative", "indie", "edm", "club",
        "party", "world", "soundtrack", "urban contemporary")}
FAMILY = {norm(n)
        for n in ("techno", "house", "metal", "hip hop", "rap", "hip hop rap", "trance", "punk", "folk", "jazz",
        "r and b", "alternative rock", "indie rock", "pop rock")}
# ranges from ambient to hardstyle: says nothing about the energy
VAGUE = {norm(n) for n in ("electronic", "electronica", "dance", "alternative", "soundtrack")}


def exact(name):
    """How precise a genre name is: progressive rock says more than rock."""
    n = norm(name)
    return 0.35 if n in BROAD else 0.7 if n in FAMILY else 1.0


GUITAR = re.compile(r"metal|rock|punk|grunge|emo|rap|hip hop|drill|trap|core")


def fits(name, e):
    """Can this genre go with the sound? The app can tell dance, pop and calm apart; not yet guitars and rap, so
    there it is more lenient."""
    level = named(name)[0]
    if GUITAR.search(norm(name)) and level < 0.95:
        return e > 0.3 or level < 0.6
    return norm(name) in BROAD or abs(level - e) < 0.3


def tagged(e, tags, most=0.3):
    """Mixes the sound with genres from a database, with their number of votes. Returns (energy, genres). `most`: how
    much the name counts at most; what the app hears itself stays in charge."""
    known = [(n, c, named(n)) for n, c in tags]
    known = [(n, c, k[0]) for n, c, k in known if k and k[1] > 0.3]
    sure = [(c, v) for n, c, v in known if norm(n) not in VAGUE]
    votes = sum(c for c, _ in sure)
    if votes:
        w = most * votes / (votes + 1.5)
        e = (1 - w) * e + w * sum(c * v for c, v in sure) / votes
    return e, [n for n, _, _ in known]


GUITARS = re.compile(
        r"\b(rock|rockabilly|metal|punk|grunge|emo|screamo|djent|post hardcore|metalcore|deathcore|mathcore|"
        r"grindcore)\b")


def guitars(names):
    """Guitar music, from pop rock to metal? It may be fast and powerful, but not strobe. If a real dance genre is
    listed too, as with a hardstyle remix of a rock song, dance wins."""
    N = [norm(n) for n in names]
    dance = any(n not in BROAD and not GUITARS.search(n) and (named(n) or (0,))[0] >= 0.6 for n in N)
    return not dance and any(GUITARS.search(n) for n in N)


CLUB = 0.74  # ordinary club music: white and strobe build-up stay, but with fewer hits and fewer lamps than hardstyle


def heat(e, vim=0.0, names=()):
    """How full out the show goes, 0..1: hard dance music completely, ordinary pop softly on the beat, film music
    only glow. Outside dance music what counts most is how lively the song itself is (`vim`): a stomping rock song
    gets much more than a ballad from the same genre. It always stays below the limit where there is real
    flashing."""
    x = clamp((e - 0.6) / 0.22, 0, 1)  # danceable pop about half
    # pop and rock keep a soft pulse
    h = 0.12 * clamp((e - 0.3) / 0.15, 0, 1) + 0.88 * x * x * (3 - 2 * x)
    # house and techno one step lower; only hardstyle and harder goes full out
    h = min(h, CLUB + (1 - CLUB) * clamp((e - 0.81) / 0.08, 0, 1))
    h = max(h, 0.47 * vim * clamp((e - 0.1) / 0.2, 0, 1))
    return min(h, 0.48) if guitars(names) else h


def level(h, vim, groove=0.0):
    """How energetic a song feels in the show, 0..1, for on the page. In songs without flashes `h` says too little:
    there it also counts how lively the lamps swell and whether a lamp lights up per kick."""
    return float(max(h, min(0.6, 0.62 * vim + 0.12 * groove) if vim > 0.12 else 0.0)) if h < 0.5 else float(h)


def riff(F, hop=5):
    """Is a short, clipped riff with silence between the notes playing? 0..1, ten times per second. Continuous music
    gives 0."""
    F = np.asarray(F, np.float32)
    n = len(F)
    if n < 2 * features.FPS:
        return np.zeros(max(1, n // hop))
    r, m = F[:, 0], F[:, 6] + F[:, 7]
    top, loud = np.percentile(m, 98) + 0.05, np.percentile(r, 95) + 1e-5
    hit = np.r_[0, (m[1:-1] > m[:-2]) & (m[1:-1] >= m[2:]) & (m[1:-1] > 0.45 * top), 0]
    at, v = np.arange(0, n - 2 * features.FPS + 1, features.FPS // 2), []
    for i in at:
        q, h = r[i:i + 2 * features.FPS], hit[i:i + 2 * features.FPS].sum() / 2
        dip, peak = np.percentile(q, 15), np.percentile(q, 97)
        v.append(np.clip((0.42 - dip / (peak + 1e-6)) / 0.15, 0, 1) * np.clip((h - 2.2) / 1.2, 0, 1)
                * np.clip((peak / loud - 0.45) / 0.2, 0, 1))
    # a riff lasts a while: single outliers do not count
    v = np.convolve(np.pad(v, 2, "edge"), np.ones(5) / 5, "valid")
    return np.interp(np.arange(0, n, hop), at + features.FPS, v)


def words(e):
    return "hard dance" if e > 0.85 else "dance" if e > 0.68 else "pop" if e > 0.42 else "calm music"


def power(F, drive):
    """How much power the music has at each moment, 0..1, ten times per second: hits, volume, busyness and how sharp
    the attacks are."""
    F, d = np.asarray(F, np.float32), np.asarray(drive, float)
    if len(F) < 2 * features.FPS:
        return np.zeros(len(d))
    db = 20 * np.log10(features.smooth(F[:, 0], 100) / (np.percentile(F[:, 0], 90) + 1e-6) + 1e-3)[::5]
    at, sharp = structure.attacks(F), features.smooth(F[:, 5:9].sum(1), 200)[::5]
    n = min(len(d), len(db), len(at), len(sharp))
    x = 0.45 * d[:n] + 0.35 * np.clip((db[:n] + 9) / 8, 0, 1) + 0.2 * np.clip(at[:n] / 7, 0, 1)
    return features.smooth(x * (0.35 + 0.65 * np.clip((sharp[:n] - 0.24) / 0.14, 0, 1)), 25)


DANCEABLE = re.compile(
        r"\b(disco|funk|dance|hi nrg|house|boogie|salsa|samba|merengue|reggaeton|motown|swing|soca|latin pop|"
        r"eurodance)\b")


INWARD = re.compile(
        r"\b(dark pop|alternative pop|alt pop|art pop|bedroom pop|dream pop|chamber pop|indie|ballad|"
        r"singer songwriter|trip hop|downtempo|chill|ambient|neo soul|quiet storm|soundtrack)\b")


def groovy(names, groove):
    """Here the genre makes a difference between songs that run the same way: disco with a steady kick is for
    dancing, dark or dreamy pop with just such a kick is not. A nudge only works if there is already some pulse to
    be heard."""
    N = [norm(n) for n in names]
    if any(DANCEABLE.search(n) for n in N):
        return min(1.0, groove + 0.35 * min(1.0, groove / 0.25))
    return 0.55 * groove if any(INWARD.search(n) for n in N) else groove


def edge(names):
    """Heavy guitar music (hard rock, punk, grunge, metal), 0..1. By sound it is still hard to tell apart from soft
    rock, so here the name counts; how much the lamps really join in depends on the power heard at that moment."""
    v = [named(n)[0]
            for n in names if named(n) and GUITAR.search(norm(n))
            and not re.search(r"rap|hip hop|drill|trap", norm(n))]
    return clamp((max(v) - 0.5) / 0.2, 0, 1) if v else 0.0


def lively(names, vim):
    """How lively, with what the genre says about it: dreamy or restrained pop stays softer, danceable and heavy
    music may do more."""
    N = [norm(n) for n in names]
    if any(DANCEABLE.search(n) for n in N):
        return min(1.0, vim + 0.12 * min(1.0, vim / 0.4))
    return 0.55 * vim if any(INWARD.search(n) for n in N) else max(vim, 0.7 * edge(names) * min(1.0, vim / 0.25))


def nature(x, P, F=None):
    """The character of a song, apart from its genre: two pop songs can run very differently. `x` are the average
    sound features, `P` the power throughout the song. Returns (groove, density, lively), each 0..1: groove: does
    the kick fall equally strong on every beat and does the song keep up its power, like danceable pop and disco?
    A powerful chorus is not enough. density: many short notes (1) or long, flowing sounds (0). lively: does it
    stomp? A steady kick, power, many notes and hard hits add up together, so a song can get there in more than
    one way."""
    P = np.asarray(P, float)
    P = P[P > 0.12]
    if x is None or len(P) < 4:
        return 0.0, 0.4, 0.0
    even = np.clip((0.75 - x[11]) / 0.42, 0, 1) * np.clip((x[2] - 0.6) / 0.26, 0, 1)
    busy = clamp((x[7] - 3.0) / 3.0, 0, 1)
    # a steady but sparse pulse invites less to dance
    full = 0.2 + 0.8 * min(1.0, busy / 0.28)
    m = np.median(P)
    # a really tight kick is enough: older disco is mixed softer and more open
    tight = np.clip((0.26 - x[11]) / 0.09, 0, 1) * np.clip((m - 0.3) / 0.15, 0, 1)
    groove = float(even * max(full * np.clip((m - 0.42) / 0.36, 0, 1), 0.9 * tight))
    slam = 0.5
    if F is not None and len(F):
        # hard separate hits, or a dense wall of sound as in garage rock: both are energy
        f = np.asarray(F)[:, 5:9]
        slam = float(max(np.clip((np.percentile(f, 95, axis=0).sum() - 1.0) / 0.7, 0, 1),
                np.clip((np.median(f.sum(1)) - 0.17) / 0.1, 0, 1)))
    vim = (0.33 * even * max(0.3 + 0.7 * busy, 0.9 * tight) + 0.24 * np.clip((m - 0.4) / 0.45, 0, 1) + 0.15 * busy
            + 0.28 * slam)
    # a steady kick in a stomping song must be visible
    return max(groove, float(even * np.clip((vim - 0.45) / 0.25, 0, 1))), busy, float(vim)


def course(P, now=None):
    """Weighs the energy of the moment against that of the whole song: -1 = clearly calmer than the rest, 0 = follow
    the song, 1 = clearly more powerful. The more the parts differ from each other, the more the moment counts."""
    P = np.asarray(P, float)
    x = P if now is None else np.asarray(now, float)
    live = P[P > 0.12]  # silence before and after the song says nothing
    if len(live) < 10:
        return np.zeros_like(x)
    lo, mid, hi = np.percentile(live, [12, 45, 88])
    trust = clamp((hi - lo - 0.14) / 0.22, 0, 1)
    up, down = (x - mid) / max(hi - mid, 0.12), (x - mid) / max(mid - lo, 0.12)
    return trust * np.clip(np.where(x > mid, up, down), -1, 1)


START = 0.62  # this is how an unknown song starts: as pop, until the sound says otherwise
_q = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quick.npz")
Q = {k: v.astype(np.float64) for k, v in np.load(_q).items()} if os.path.exists(_q) else None


def brief(F):
    """Sound of a short piece (two to five seconds), without tempo."""
    F = np.asarray(F, np.float32)
    lv, fl, ch, r, n = F[:, 1:5], F[:, 5:9], F[:, 9:21], F[:, 0] + 1e-4, len(F)
    tot = lv.sum(1) + 1e-4
    q, f = np.percentile(lv, [10, 50, 90], axis=0), np.percentile(fl, [50, 80, 95], axis=0)
    C = np.corrcoef(np.r_[lv.T, r[None]] + 1e-5 * np.random.default_rng(0).random((5, n)))[np.triu_indices(5, 1)]
    pk = ((fl[1:-1] > fl[:-2]) & (fl[1:-1] >= fl[2:]) & (fl[1:-1] > 0.4 * (f[2] + 0.05))).sum(0) / (n / features.FPS)
    cn, R, au, k = ch / (ch.sum(1, keepdims=True) + 1e-5), np.log(np.percentile(r, [10, 50, 90])), [], fl - fl.mean(0)
    for b in range(4):
        x = k[:, b]
        ac = [(x[g:] * x[:-g]).sum() / ((x * x).sum() + 1e-6) for g in range(14, 38)]
        au += [max(ac), float(np.argmax(ac)) / 24]
    return np.nan_to_num(
            np.concatenate([q.ravel(), f.ravel(), (lv / tot[:, None]).mean(0), C, pk,
            [cn.max(1).mean(), np.abs(cn[10:] - cn[:-10]).sum(1).mean(),
                                         R[0] - R[2], R[1] - R[2], tot.std() / tot.mean()], au, lv.std(0)])).astype(
                                             np.float64)


def quick(F):
    """The energy 0..1 of a song, estimated from one to three seconds. Learned from hundreds of songs of every genre:
    a single second of beat already tells techno from pop fairly well, a calm part says much less."""
    if Q is None or len(F) < 50:
        return START
    h = np.clip((np.r_[brief(F), len(F) / features.FPS, min(1, F[:, 0].mean() / 0.3)] - Q["m"]) / Q["s"], -4, 4)
    for i in (1, 2):
        h = np.einsum("...i,...ij->...j", h, Q[f"w{i}"]) + Q[f"b{i}"]
        h = np.maximum(h, 0.1 * h)
    return float((1 / (1 + np.exp(-np.clip(np.einsum("ni,nij->nj", h, Q["w3"]) + Q["b3"], -30, 30)))).mean())


def presence(f):
    """0..1: is there already real volume or a real hit in it? To the quick verdict, soft synth notes sometimes sound
    like dance music."""
    return clamp(max((f[:, 0].mean() - 0.03) / 0.06, (np.percentile(f[:, 5:9].max(1), 95) - 0.45) / 0.3), 0,
            1)


class Ear:
    """Estimates the genre of music nobody knows yet, while it plays. As soon as a beat kicks in, a quick verdict on
    that piece alone decides: a calm intro says little and then hardly counts. The more precise verdict over ten
    seconds gradually takes over. `now` is the energy for the lamps."""

    def __init__(self):
        self.e = 0.85
        self.n = 0.0
        self.born = None
        self.sum = 0.0
        self.riff = 0.0
        self.like = None
        self.what = ''
        self.now = 0.85
        self.votes = [0.0, 0.0]
        self.past = []
        self.lift = 0.0
        self.at = 0
        self.sure = 1.0
        self.hot, self.voted = 0, 0  # how long it has been going hard now, and when the last verdict was
        self.mean, self.nature = None, (0.0, 0.4, 0.0)

    def known(self, e):
        """A known song is playing: what comes after this starts from it."""
        self.e = self.now = e
        self.born = None

    def step(self, lv):
        """Add the last piece of this song, however often you call this. Old pieces count half after a minute."""
        F, born, count = lv.F, lv.born, lv.count
        if born != self.born:
            # the previous song does not mean this one is hard too: start at most as ordinary club music
            self.e = min(self.e, 0.8)
            self.votes, self.past, self.lift, self.at, self.hot, self.voted = [0.0, 0.0], [], 0.0, born, 0, count
            self.mean, self.nature = None, (0.0, 0.4, 0.0)
            self.born, self.n, self.sum, self.like, self.what = born, 0.03, 0.03 * self.e, None, ""
        k = min(WIN, count - born, len(F))
        new, self.voted = count - self.voted, count
        self.hot = self.hot + new if lv.drive >= 0.5 else 0
        # enough more precise evidence? Then this is no longer needed
        if k >= 50 and self.n < 2.0 and F[-50:, 0].max() > 0.02:
            f = F[-int(np.clip(self.hot + 15, 50, min(k, 150))):]
            w = new / 25 * (min(1.0, self.hot / 25) if self.hot else 0.04 * presence(f))
            self.votes = [0.98 * self.votes[0] + w, 0.98 * self.votes[1] + w * quick(f)]
        if M is None or k < 0.6 * WIN:
            self.riff = 0.0
            return self.guess()
        if self.at != born and count - self.at < 1.4 * features.FPS:
            return self.guess()
        self.at = count
        f = F[-k:].copy()
        self.riff = float(riff(f)[-12])
        d = float(structure.drive_curve(f).mean())
        # a bare intro easily sounds like hard music: only real hits weigh heavily
        w = (0.015 + d ** 3) * 0.2
        self.past = (self.past + [float(power(f, structure.drive_curve(f))[-30:].mean())])[-160:]
        if len(self.past) >= 14:  # after about twenty seconds there is enough to compare with
            self.lift = float(course(self.past, self.past[-1])) * min(1.0, len(self.past) / 30)
        x = traits(f)
        self.n, self.sum = self.n * 0.983 + w, self.sum * 0.983 + w * float(sound(x)[0])
        self.like = w * kinds(x)[0] + (0 if self.like is None else 0.983 * self.like)
        self.mean = w * x if self.mean is None else 0.983 * self.mean + w * x
        a, b, v = nature(self.mean / (self.n - 0.03 * 0.983 ** len(self.past)), self.past,
                F[-min(count - born, len(F)):])
        # the character gets clearer as more has been heard
        self.nature = (a * min(1.0, len(self.past) / 8), b, v * min(1.0, len(self.past) / 6))
        self.e = self.sum / self.n
        # no hard part heard yet: then what counts is how little stomps
        if len(self.past) >= 6 and lv.seen < 40:
            self.e = min(self.e, ceiling(v, self.like / max(self.n, 1e-6)))
        self.what = label(self.like / max(self.n, 1e-6), self.e)
        return self.guess()

    def guess(self):
        seen = max(0.0, self.n - 0.03)
        sure = seen / (seen + 0.6)
        first = (0.7 * START + self.votes[1]) / (0.7 + self.votes[0])
        self.now, self.sure = sure * self.e + (1 - sure) * first, sure
        return self.now
