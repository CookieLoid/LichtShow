"""Welk genre is dit, en hoe energiek hoort de show dan te zijn?

Twee bronnen vullen elkaar aan. Een naam (de map van een eigen bestand) zegt veel, maar is er niet altijd.
De klank is er wel altijd: hoe het ritme in elkaar zit, hoe de kick zich verhoudt tot de rest, hoe dicht alles op elkaar zit. Dat is
geleerd uit eigen genremappen en getest op genres die er niet bij zaten. De uitkomst is een energie van 0 (filmmuziek) tot 1 (hardcore)."""
import os
import re
import unicodedata

import numpy as np

import analysis as A

# energie per genre; het langste woord dat past telt, meerdere genres worden gemiddeld
LEVELS = {
    1.0: "hardcore; gabber; frenchcore; speedcore; terrorcore; uptempo; happy hardcore; hardstyle; rawstyle; euphoric hardstyle; jumpstyle; hard techno; "
         "industrial techno; industrial; schranz; hypertechno; hard bass; hardbass; hardtek; tekno; breakcore; crossbreed; neurofunk; jump up; rave; hard dance; makina; donk",
    0.95: "tech trance; hard trance; hard house; psytrance; psy trance; goa; goa trance; big room; big room house; riddim; brostep; drum and bass; dnb; "
          "drumstep; ebm; deathcore; grindcore; electro house; tearout; halftime",
    0.88: "dubstep; acid; acid techno; peak time techno; bass house; jungle; edm; melbourne bounce; eurodance; drift phonk; future rave; hard dance pop; "
          "death metal; black metal; thrash metal; metalcore; djent; festival trap; hardcore punk; dance mania",
    0.82: "techno; detroit techno; tech house; trance; uplifting trance; vocal trance",
    0.8: "house; future house; slap house; euro house; bassline; breakbeat; breaks; big beat; acid house; jackin house; electro; nu metal; metal; heavy metal; power metal; industrial metal; "
         "industrial rock; hyperpop; phonk; baile funk; funk carioca; gqom; hands up; italo dance; uk hardcore; speed garage; ghetto house; footwork; juke; electroclash; bounce",
    0.72: "dance; progressive house; disco house; funky house; french house; latin house; chicago house; nu disco; stutter house; diva house; hip house; garage house; minimal techno; minimal; melodic techno; "
          "progressive trance; moombahton; uk garage; 2 step; liquid funk; liquid drum and bass; punk; punk rock; pop punk; hard rock; apres ski; soca; bhangra; crunk; trap edm; future bass; club; party",
    0.62: "carnaval; carnival; fasching; karneval; melodic house; afro house; deep house; electro swing; garage; reggaeton; disco; italo disco; hi nrg; dance pop; k pop; bubblegum pop; europop; grunge; garage rock; ska; "
          "ska punk; merengue; samba; forro; grime; drill; dancehall; electronic; electro pop dance; balkan; balkan beats; turbo folk; schlager; schlagerparty; polka; emo; perreo; bass music; mashup; remixes",
    0.52: "trap; rap; hip hop; hiphop; gangsta rap; boom bap; east coast hip hop; west coast rap; southern hip hop; pop rap; rock; alternative rock; rock and roll; rockabilly; indie dance; indie rock; "
          "post punk; new wave; funk; electropop; synth pop; synthpop; latin pop; latin; salsa; cumbia; amapiano; afrobeats; afro pop; afrobeat; j pop; j rock; c pop; mandopop; teen pop; boy band; girl group; synthwave; "
          "retrowave; darkwave; chiptune; glitch hop; tropical house; arabic pop; bollywood; desi pop; organic house; progressive metal; gothic metal; stoner rock; southern rock; surf rock; glam rock; power pop",
    0.42: "pop; pop rock; art pop; french pop; belgian pop; nederpop; dutch pop; german pop; italian pop; spanish pop; scandipop; swedish pop; uk pop; britpop; classic rock; alternative; alternative pop; indie; indie pop; indietronica; "
          "progressive rock; psychedelic rock; psychedelic; math rock; blues rock; motown; swing; big band; electronica; idm; trip hop; r and b; rnb; contemporary r and b; pop r and b; urban contemporary; "
          "reggae; dub techno; dub; country pop; country rock; folk metal; doom metal; celtic punk; levenslied; volksmuziek; oldies; sixties; seventies; eighties; nineties; adult standards; mariachi; tango; bachata; kizomba; zouk; rai; klezmer",
    0.3: "soul; neo soul; quiet storm; soft rock; soft pop; dream pop; bedroom pop; chamber pop; baroque pop; shoegaze; folk rock; indie folk; country; americana; bluegrass; irish folk; celtic; world; world music; "
         "gospel; blues; fusion; jazz fusion; nu jazz; acid jazz; bebop; cloud rap; lo fi hip hop; jazz rap; chillwave; downtempo; chanson; variete francaise; kleinkunst; flamenco; musical; musicals; show tunes; children; kinderliedjes; disney; christmas; kerst; trailer; epic",
    0.15: "folk; singer songwriter; acoustic; akoestisch; ballad; ballads; slow; slows; love songs; jazz; smooth jazz; vocal jazz; cool jazz; bossa nova; fado; lofi; lo fi; chillout; chill out; chill; lounge; easy listening; "
          "a cappella; post rock; slowcore; soundtrack; soundtracks; film score; filmmuziek; score; ost; cinematic; orchestral; orchestra; epic orchestral; video game music; game; anime score; movie tunes; trip ambient",
    0.03: "ambient; dark ambient; drone; new age; classical; klassiek; klassieke muziek; neoclassical; modern classical; baroque; opera; choral; choir; piano; string quartet; chamber music; requiem; gregorian; meditation; yoga; "
          "sleep; slaap; relax; relaxation; healing; nature sounds; white noise; rain; asmr; lullaby; spoken word; podcast; audiobook; comedy; hoorspel",
}
# mappen met van alles door elkaar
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
    """(energie, gewicht, gevonden genres) volgens de namen, of None als er geen enkel bekend genre in staat."""
    hits = [m for n in names if n for m in _WORDS.findall(norm(n))]
    if not hits:
        return None
    return float(np.mean([KNOWN[h][0] for h in hits])), max(KNOWN[h][1] for h in hits), list(dict.fromkeys(hits))


# --- klank -----------------------------------------------------------------
WIN = 10 * A.FPS


def loops(F, per):
    """Hoe precies herhaalt de muziek zich na een en twee maten, voor slagen, klank en toon? Een drumcomputer speelt elke maat hetzelfde, een band nooit helemaal."""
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
    """Klank van een stuk van ongeveer tien seconden, los van volume en titel."""
    F = np.asarray(F, np.float32)
    n, lv, fl, ch, r = len(F), F[:, 1:5], F[:, 5:9], F[:, 9:21], F[:, 0] + 1e-5
    per, clear = A.tempo(F)[:2]
    top = np.percentile(fl, 97, axis=0) + 0.05

    def peaks(x, t):
        return float(((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:]) & (x[1:-1] > t)).sum() / (n / A.FPS))

    def on(x, at):
        c = np.clip(at.astype(int), 1, n - 2)
        return np.max([x[c - 1], x[c], x[c + 1]], 0)
    k, mid = fl[:, 0], fl[:, 1] + fl[:, 2]
    # kick op elke tel: vier op de vloer is overal even sterk, met weinig ertussen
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
    a = [60 * A.FPS / per, clear, best / top[0], lv[:, 0].mean() / tot, lv[:, 1].mean() / tot, lv[:, 3].mean() / tot,
         peaks(k, 0.35 * top[0]), peaks(mid, 0.35 * (top[1] + top[2])), peaks(fl[:, 3], 0.35 * top[3]),
         np.log(s + 1e-4).std(), (s < 0.35 * np.percentile(s, 90)).mean(), hit.std() / (hit.mean() + 1e-6),
             between / (best + 1e-6),
         cn.max(1).mean(), np.abs(np.diff(cn[::25], axis=0)).sum(1).mean(),
         np.percentile(lv[:, 0], 20) / (np.percentile(lv[:, 0], 90) + 1e-3), (peak > 0.4 * top[0]).mean(),
             abs(m[0] + m[2] - m[1] - m[3]) / (m.sum() + 1e-6)]
    # ritmepatroon van een halve maat in zestienden, uitgelijnd op de sterkste kick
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
    """Energie 0..1 per rij kenmerken: lijkt dit stuk op harde dansmuziek, op pop of op filmmuziek?"""
    Z = np.clip((np.atleast_2d(X) - M["m"]) / M["s"], -4, 4)
    d = ((Z ** 2).sum(1)[:, None] + (M["X"] ** 2).sum(1) - 2 * Z @ M["X"].T) / Z.shape[1]
    e = np.clip(np.exp(-float(M["g"]) * d) @ M["a"] + float(M["b"]), 0, 1)
    dance = np.clip((e - 0.7) / 0.1, 0, 1)      # pas bij dansmuziek is de vraag: clubmuziek of echt hard?
    return e + dance * (0.8 + 0.1 * np.clip((hardness(Z) - 0.42) / 0.16, 0, 1.3) - e)


def hardness(Z):
    """Klinkt dansmuziek als techno en house (laag) of als hardstyle, hardcore en industrial (hoog)? Het zwaarst telt of bas en midden samen
    bewegen, dan hoe vol de bas blijft en hoe toonvast het is. Het tempo telt maar een beetje mee: snel is nog niet hard."""
    return 1 / (1 + np.exp(-(Z @ M["h"] + float(M["hb"]))))


def weight(drive):
    """Harde stukken zeggen veel meer over een genre dan een rustige intro."""
    return 0.03 + np.asarray(drive, float) ** 2


def kinds(X):
    """Per rij kenmerken: hoe sterk het op elk genre lijkt."""
    Z = np.clip((np.atleast_2d(X) - M["m"]) / M["s"], -4, 4)
    d = ((Z ** 2).sum(1)[:, None] + (M["X"] ** 2).sum(1) - 2 * Z @ M["X"].T) / Z.shape[1]
    return np.exp(-float(M["g"]) * d) @ M["k"] + M["kb"]


def label(score, e):
    """Het genre waar de klank op lijkt; twijfelt het model, dan alleen hoe energiek het is."""
    if score is None:
        return words(e)
    o = np.argsort(-score)
    if o[0] > 6 and e > 0.7 or o[0] < 6 and e < 0.6:        # het genre past niet bij hoe energiek het klinkt
        return words(e)
    return KINDS[o[0]] if score[o[0]] > 0.3 and score[o[0]] - score[o[1]] > 0.08 else words(e)


def parts(F, drive):
    """Klankkenmerken van een heel nummer in stukken van tien seconden, met hun gewicht. `drive` is hoe hard het is, tien keer per seconde."""
    F, X, w = np.asarray(F, np.float32), [], []
    for i in range(0, max(1, len(F) - WIN + 1), max(WIN, (len(F) - WIN) // 24 or WIN)):
        f = F[i:i + WIN]
        if len(f) >= 0.8 * WIN and f.any(1).mean() > 0.6:
            X.append(traits(f))
            w.append(float(weight(np.mean(drive[i // 5:(i + WIN) // 5] if len(drive) > i // 5 else 0))))
    return np.array(X), np.array(w)


def ceiling(vim, like):
    """Meer energie dan dit verdient een nummer niet dat nergens stampt: galmende gitaren of brede synths klinken vaak even vol als dansmuziek.
    Klinkt het duidelijk als een hard genre, dan geldt dat niet: een beat van drum & bass valt nu eenmaal nooit gelijk op de tel."""
    hard = float(np.clip((max(like[:6]) - 0.25) / 0.3, 0, 1)) if like is not None else 0.0
    # zonder kick, noten of slagen is ook een donkere brom geen techno
    return 0.45 + 1.1 * vim + 0.6 * hard * min(1.0, vim / 0.12)


def song(F, drive, *names, done=None, vim=1.0):
    """(energie, genres, klinkt als) van een heel nummer. `done`: de uitkomst van parts(), als die er al is, `vim`: hoe levendig het is."""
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
    """Een dansversie van een pop- of rapnummer klinkt gemiddeld als pop, door de zang en de rustige stukken, en staat vaak ook in zo'n map. Maar
    haar drops zijn wel echt dansmuziek. `z`: hoe zeker het gehoor dat zelf vindt (zie band.dance), `drops`: hoeveel drops er zijn. Dan telt hoe
    hard de harde stukken klinken, tot gewone clubmuziek, en komt er dance bij de genres. Geeft (energie, genres)."""
    w = float(np.clip((z - 0.85) / 0.6, 0, 1)) if drops and len(X) else 0.0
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
# van ambient tot hardstyle: zegt niets over de energie
VAGUE = {norm(n) for n in ("electronic", "electronica", "dance", "alternative", "soundtrack")}


def exact(name):
    """Hoe precies een genrenaam is: progressive rock zegt meer dan rock."""
    n = norm(name)
    return 0.35 if n in BROAD else 0.7 if n in FAMILY else 1.0


GUITAR = re.compile(r"metal|rock|punk|grunge|emo|rap|hip hop|drill|trap|core")


def fits(name, e):
    """Kan dit genre bij de klank horen? Dans, pop en rustig hoort de app uit elkaar; gitaren en rap nog niet, dus daar is ze soepeler."""
    level = named(name)[0]
    if GUITAR.search(norm(name)) and level < 0.95:
        return e > 0.3 or level < 0.6
    return norm(name) in BROAD or abs(level - e) < 0.3


def tagged(e, tags, most=0.3):
    """Mengt de klank met genres uit een databank, met hun aantal stemmen. Geeft (energie, genres). `most`: hoe zwaar de naam hoogstens telt;
    wat de app zelf hoort blijft de baas."""
    known = [(n, c, named(n)) for n, c in tags]
    known = [(n, c, k[0]) for n, c, k in known if k and k[1] > 0.3]
    sure = [(c, v) for n, c, v in known if norm(n) not in VAGUE]
    votes = sum(c for c, _ in sure)
    if votes:
        w = most * votes / (votes + 1.5)
        e = (1 - w) * e + w * sum(c * v for c, v in sure) / votes
    return e, [n for n, _, _ in known]


GUITARS = re.compile(
        r"\b(rock|rockabilly|metal|punk|grunge|emo|screamo|djent|post hardcore|metalcore|deathcore|mathcore|grindcore)\b")


def guitars(names):
    """Gitaarmuziek, van pop rock tot metal? Die mag vlug en krachtig zijn, maar niet stroben. Staat er ook een echt dansgenre bij, zoals bij
    een hardstyle-remix van een rocknummer, dan wint de dans."""
    N = [norm(n) for n in names]
    dance = any(n not in BROAD and not GUITARS.search(n) and (named(n) or (0,))[0] >= 0.6 for n in N)
    return not dance and any(GUITARS.search(n) for n in N)


CLUB = 0.74   # gewone clubmuziek: wit en strobe-opbouw blijven, maar met minder slagen en minder lampen dan hardstyle


def heat(e, vim=0.0, names=()):
    """Hoe voluit de show gaat, 0..1: harde dansmuziek helemaal, gewone pop zacht op de tel, filmmuziek enkel gloed.
    Buiten de dansmuziek telt vooral hoe levendig het nummer zelf is (`vim`): een stampend rocknummer krijgt veel meer dan een ballad
    uit hetzelfde genre. Het blijft altijd onder de grens waar er echt geflitst wordt."""
    x = float(np.clip((e - 0.6) / 0.22, 0, 1))       # dansbare pop ongeveer half
    # pop en rock houden een zachte puls
    h = 0.12 * float(np.clip((e - 0.3) / 0.15, 0, 1)) + 0.88 * x * x * (3 - 2 * x)
    # house en techno een trap lager; pas hardstyle en harder gaat voluit
    h = min(h, CLUB + (1 - CLUB) * float(np.clip((e - 0.81) / 0.08, 0, 1)))
    h = max(h, 0.47 * vim * float(np.clip((e - 0.1) / 0.2, 0, 1)))
    return min(h, 0.48) if guitars(names) else h


def level(h, vim, groove=0.0):
    """Hoe energiek een nummer voelt in de show, 0..1, voor op de pagina. In nummers zonder flitsen zegt `h` te weinig: daar telt ook hoe
    levendig de lampen aanzwellen en of er een lamp per kick oplicht."""
    return float(max(h, min(0.6, 0.62 * vim + 0.12 * groove) if vim > 0.12 else 0.0)) if h < 0.5 else float(h)


def riff(F, hop=5):
    """Speelt er een kort, afgebeten loopje met stilte tussen de noten? 0..1, tien keer per seconde. Doorlopende muziek geeft 0."""
    F = np.asarray(F, np.float32)
    n = len(F)
    if n < 2 * A.FPS:
        return np.zeros(max(1, n // hop))
    r, m = F[:, 0], F[:, 6] + F[:, 7]
    top, loud = np.percentile(m, 98) + 0.05, np.percentile(r, 95) + 1e-5
    hit = np.r_[0, (m[1:-1] > m[:-2]) & (m[1:-1] >= m[2:]) & (m[1:-1] > 0.45 * top), 0]
    at, v = np.arange(0, n - 2 * A.FPS + 1, A.FPS // 2), []
    for i in at:
        q, h = r[i:i + 2 * A.FPS], hit[i:i + 2 * A.FPS].sum() / 2
        dip, peak = np.percentile(q, 15), np.percentile(q, 97)
        v.append(np.clip((0.42 - dip / (peak + 1e-6)) / 0.15, 0, 1) * np.clip((h - 2.2) / 1.2, 0, 1)
                * np.clip((peak / loud - 0.45) / 0.2, 0, 1))
    # een loopje duurt even: losse uitschieters tellen niet
    v = np.convolve(np.pad(v, 2, "edge"), np.ones(5) / 5, "valid")
    return np.interp(np.arange(0, n, hop), at + A.FPS, v)


def words(e):
    return "hard dance" if e > 0.85 else "dance" if e > 0.68 else "pop" if e > 0.42 else "calm music"


def power(F, drive):
    """Hoeveel kracht de muziek op elk moment heeft, 0..1, tien keer per seconde: slagen, volume, drukte en hoe scherp de aanslagen zijn."""
    F, d = np.asarray(F, np.float32), np.asarray(drive, float)
    if len(F) < 2 * A.FPS:
        return np.zeros(len(d))
    db = 20 * np.log10(A.smooth(F[:, 0], 100) / (np.percentile(F[:, 0], 90) + 1e-6) + 1e-3)[::5]
    at, sharp = A.attacks(F), A.smooth(F[:, 5:9].sum(1), 200)[::5]
    n = min(len(d), len(db), len(at), len(sharp))
    x = 0.45 * d[:n] + 0.35 * np.clip((db[:n] + 9) / 8, 0, 1) + 0.2 * np.clip(at[:n] / 7, 0, 1)
    return A.smooth(x * (0.35 + 0.65 * np.clip((sharp[:n] - 0.24) / 0.14, 0, 1)), 25)


DANCEABLE = re.compile(
        r"\b(disco|funk|dance|hi nrg|house|boogie|salsa|samba|merengue|reggaeton|motown|swing|soca|latin pop|eurodance)\b")


INWARD = re.compile(
        r"\b(dark pop|alternative pop|alt pop|art pop|bedroom pop|dream pop|chamber pop|indie|ballad|singer songwriter|trip hop|downtempo|chill|ambient|neo soul|quiet storm|soundtrack)\b")


def groovy(names, groove):
    """Hier maakt het genre verschil tussen nummers die op dezelfde manier lopen: disco met een vaste kick is om te dansen, donkere of
    dromerige pop met net zo'n kick niet. Een duwtje werkt alleen als er ook echt al wat puls te horen is."""
    N = [norm(n) for n in names]
    if any(DANCEABLE.search(n) for n in N):
        return min(1.0, groove + 0.35 * min(1.0, groove / 0.25))
    return 0.55 * groove if any(INWARD.search(n) for n in N) else groove


def edge(names):
    """Stevige gitaarmuziek (hard rock, punk, grunge, metal), 0..1. Die is op klank nog moeilijk van zachte rock te onderscheiden, dus hier
    telt de naam; hoeveel de lampen er echt mee doen, hangt af van de kracht die op dat moment te horen is."""
    v = [named(n)[0]
            for n in names if named(n) and GUITAR.search(norm(n))
            and not re.search(r"rap|hip hop|drill|trap", norm(n))]
    return float(np.clip((max(v) - 0.5) / 0.2, 0, 1)) if v else 0.0


def lively(names, vim):
    """Hoe levendig, met wat het genre daarover zegt: dromerige of ingetogen pop blijft zachter, dansbare en stevige muziek mag meer."""
    N = [norm(n) for n in names]
    if any(DANCEABLE.search(n) for n in N):
        return min(1.0, vim + 0.12 * min(1.0, vim / 0.4))
    return 0.55 * vim if any(INWARD.search(n) for n in N) else max(vim, 0.7 * edge(names) * min(1.0, vim / 0.25))


def nature(x, P, F=None):
    """Het karakter van een nummer, los van zijn genre: twee popnummers kunnen heel anders lopen. `x` zijn de gemiddelde klankkenmerken,
    `P` de kracht doorheen het nummer. Geeft (groove, druk, levendig), elk 0..1:
    groove: valt de kick even sterk op elke tel en houdt het nummer zijn kracht vol, zoals dansbare pop en disco? Een krachtig refrein is niet genoeg.
    druk: veel korte noten (1) of lange, vloeiende klanken (0).
    levendig: stampt het? Een vaste kick, kracht, veel noten en harde slagen tellen samen, dus een nummer kan er op meer dan een manier komen."""
    P = np.asarray(P, float)
    P = P[P > 0.12]
    if x is None or len(P) < 4:
        return 0.0, 0.4, 0.0
    even = np.clip((0.75 - x[11]) / 0.42, 0, 1) * np.clip((x[2] - 0.6) / 0.26, 0, 1)
    busy = float(np.clip((x[7] - 3.0) / 3.0, 0, 1))
    # een vaste maar spaarzame puls nodigt minder uit om te dansen
    full = 0.2 + 0.8 * min(1.0, busy / 0.28)
    m = np.median(P)
    # een echt strakke kick volstaat: oudere disco is zachter en opener gemixt
    tight = np.clip((0.26 - x[11]) / 0.09, 0, 1) * np.clip((m - 0.3) / 0.15, 0, 1)
    groove = float(even * max(full * np.clip((m - 0.42) / 0.36, 0, 1), 0.9 * tight))
    slam = 0.5
    if F is not None and len(F):
        # harde losse slagen, of een dichte muur van klank zoals in garagerock: allebei energie
        f = np.asarray(F)[:, 5:9]
        slam = float(max(np.clip((np.percentile(f, 95, axis=0).sum() - 1.0) / 0.7, 0, 1),
                np.clip((np.median(f.sum(1)) - 0.17) / 0.1, 0, 1)))
    vim = (0.33 * even * max(0.3 + 0.7 * busy, 0.9 * tight) + 0.24 * np.clip((m - 0.4) / 0.45, 0, 1) + 0.15 * busy
            + 0.28 * slam)
    # een vaste kick in een stampend nummer moet je zien
    return max(groove, float(even * np.clip((vim - 0.45) / 0.25, 0, 1))), busy, float(vim)


def course(P, now=None):
    """Weegt de energie van het moment af tegen die van het hele nummer: -1 = duidelijk rustiger dan de rest, 0 = volg het nummer,
    1 = duidelijk krachtiger. Hoe meer de stukken van elkaar verschillen, hoe zwaarder het moment telt."""
    P = np.asarray(P, float)
    x = P if now is None else np.asarray(now, float)
    live = P[P > 0.12]                      # stilte voor en na het nummer zegt niets
    if len(live) < 10:
        return np.zeros_like(x)
    lo, mid, hi = np.percentile(live, [12, 45, 88])
    trust = float(np.clip((hi - lo - 0.14) / 0.22, 0, 1))
    up, down = (x - mid) / max(hi - mid, 0.12), (x - mid) / max(mid - lo, 0.12)
    return trust * np.clip(np.where(x > mid, up, down), -1, 1)


START = 0.62     # zo begint een onbekend nummer: als pop, tot de klank iets anders zegt
_q = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quick.npz")
Q = {k: v.astype(np.float64) for k, v in np.load(_q).items()} if os.path.exists(_q) else None


def brief(F):
    """Klank van een kort stuk (twee tot vijf seconden), zonder tempo."""
    F = np.asarray(F, np.float32)
    lv, fl, ch, r, n = F[:, 1:5], F[:, 5:9], F[:, 9:21], F[:, 0] + 1e-4, len(F)
    tot = lv.sum(1) + 1e-4
    q, f = np.percentile(lv, [10, 50, 90], axis=0), np.percentile(fl, [50, 80, 95], axis=0)
    C = np.corrcoef(np.r_[lv.T, r[None]] + 1e-5 * np.random.default_rng(0).random((5, n)))[np.triu_indices(5, 1)]
    pk = ((fl[1:-1] > fl[:-2]) & (fl[1:-1] >= fl[2:]) & (fl[1:-1] > 0.4 * (f[2] + 0.05))).sum(0) / (n / A.FPS)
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
    """De energie 0..1 van een nummer, geschat uit een tot drie seconden. Geleerd uit honderden nummers van elk genre: een enkele seconde beat
    onderscheidt techno al vrij goed van pop, een rustig stuk zegt veel minder."""
    if Q is None or len(F) < 50:
        return START
    h = np.clip((np.r_[brief(F), len(F) / A.FPS, min(1, F[:, 0].mean() / 0.3)] - Q["m"]) / Q["s"], -4, 4)
    for i in (1, 2):
        h = np.einsum("...i,...ij->...j", h, Q[f"w{i}"]) + Q[f"b{i}"]
        h = np.maximum(h, 0.1 * h)
    return float((1 / (1 + np.exp(-np.clip(np.einsum("ni,nij->nj", h, Q["w3"]) + Q["b3"], -30, 30)))).mean())


def presence(f):
    """0..1: zit er al echt volume of een echte slag in? Zachte synthtonen klinken voor het snelle oordeel soms als dansmuziek."""
    return float(np.clip(max((f[:, 0].mean() - 0.03) / 0.06, (np.percentile(f[:, 5:9].max(1), 95) - 0.45) / 0.3), 0,
            1))


class Ear:
    """Schat het genre van muziek die nog niemand kent, terwijl ze speelt. Zodra er een beat inslaat, beslist een snel oordeel over dat stuk
    alleen: een kalme intro zegt weinig en telt dan amper mee. Het preciezere oordeel over tien seconden neemt dat geleidelijk over.
    `now` is de energie voor de lampen."""

    def __init__(self):
        self.e, self.n, self.born, self.sum, self.riff, self.like, self.what = 0.85, 0.0, None, 0.0, 0.0, None, ""
        self.now, self.votes, self.past, self.lift, self.at, self.sure = 0.85, [0.0, 0.0], [], 0.0, 0, 1.0
        self.hot, self.voted = 0, 0             # hoe lang het nu al hard gaat, en wanneer er het laatst geoordeeld is
        self.mean, self.nature = None, (0.0, 0.4, 0.0)

    def known(self, e):
        """Er speelt een bekend nummer: wat hierna komt, begint daarmee."""
        self.e = self.now = e
        self.born = None

    def step(self, lv):
        """Het laatste stuk van dit nummer erbij, hoe vaak je dit ook roept. Oude stukken tellen na een minuut nog half."""
        F, born, count = lv.F, lv.born, lv.count
        if born != self.born:
            # het vorige nummer zegt niet dat dit ook hard is: begin hoogstens als gewone clubmuziek
            self.e = min(self.e, 0.8)
            self.votes, self.past, self.lift, self.at, self.hot, self.voted = [0.0, 0.0], [], 0.0, born, 0, count
            self.mean, self.nature = None, (0.0, 0.4, 0.0)
            self.born, self.n, self.sum, self.like, self.what = born, 0.03, 0.03 * self.e, None, ""
        k = min(WIN, count - born, len(F))
        new, self.voted = count - self.voted, count
        self.hot = self.hot + new if lv.drive >= 0.5 else 0
        # genoeg preciezer bewijs? Dan is dit niet meer nodig
        if k >= 50 and self.n < 2.0 and F[-50:, 0].max() > 0.02:
            f = F[-int(np.clip(self.hot + 15, 50, min(k, 150))):]
            w = new / 25 * (min(1.0, self.hot / 25) if self.hot else 0.04 * presence(f))
            self.votes = [0.98 * self.votes[0] + w, 0.98 * self.votes[1] + w * quick(f)]
        if M is None or k < 0.6 * WIN:
            self.riff = 0.0
            return self.guess()
        if self.at != born and count - self.at < 1.4 * A.FPS:
            return self.guess()
        self.at = count
        f = F[-k:].copy()
        self.riff = float(riff(f)[-12])
        d = float(A.drive_curve(f).mean())
        # een kale intro klinkt al snel als harde muziek: pas echte slagen tellen zwaar
        w = (0.015 + d ** 3) * 0.2
        self.past = (self.past + [float(power(f, A.drive_curve(f))[-30:].mean())])[-160:]
        if len(self.past) >= 14:            # na een twintigtal seconden is er genoeg om mee te vergelijken
            self.lift = float(course(self.past, self.past[-1])) * min(1.0, len(self.past) / 30)
        x = traits(f)
        self.n, self.sum = self.n * 0.983 + w, self.sum * 0.983 + w * float(sound(x)[0])
        self.like = w * kinds(x)[0] + (0 if self.like is None else 0.983 * self.like)
        self.mean = w * x if self.mean is None else 0.983 * self.mean + w * x
        a, b, v = nature(self.mean / (self.n - 0.03 * 0.983 ** len(self.past)), self.past,
                F[-min(count - born, len(F)):])
        # het karakter wordt duidelijker naarmate er meer gehoord is
        self.nature = (a * min(1.0, len(self.past) / 8), b, v * min(1.0, len(self.past) / 6))
        self.e = self.sum / self.n
        # nog geen hard stuk gehoord: dan telt hoe weinig er stampt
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
