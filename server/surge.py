"""The course of dubstep and its relatives: melodic and calm, then everything at once, and calm again.

Ordinary dance music gives itself away by its kick. Here there often is none: the verse already has bass and drums, the
build-up is almost as loud as the drop, and in the drop the bass stutters. What does tell the parts apart is how full it
sounds, volume and high tones together, compared with the fullest this song has been. And before every drop the bass is
taken away, by a hole or a filter, after which everything returns at once. Measured on ten songs with 25 drops."""
import os

import numpy as np

from features import FPS, smooth
from maths import clamp, percentile
from tuning import GENTLE

CALM, MID, FULL = 0, 1, 2
HEAT = (0.4, 0.62, 0.92)  # how full out the show goes in each of those parts (see genre.heat)
REST = 20 * FPS  # a stuttering bass is not a new drop every time
FIRST = 18 * FPS  # before this it is still the intro
SURE = 25  # frames after the hit at which it is checked whether it stays loud
# at a drop: how far the bass was gone over 1.5 and over 6 seconds (dB), how much the bass and the volume jump, how much
# fuller it is than the eight seconds before, and how close to the fullest of the song
GONE, LONG_GONE, KICK, JUMP, GROW, NEAR = -7.2, -3.6, 13.0, 4.5, 1.4, -0.6
SETTING_IN = 3.2  # this much fuller than what came before it is not a drop but the start of the beat
TOPS = 2.2, 2.7, 7.0  # near, grow and kick at which it is a drop anyway
BRIGHT, WALL = -12.8, -7.0  # how bright, or how much bass, it must be to count as full at all (dB)
SOON = 12 * FPS  # a much harder hit counts again from here on
OPEN, SHUT = 0.82, 0.45  # sounds this full by itself: then it is a full part, or no longer one
THIN = 0.5  # and this thin: a melodic intro, even if nothing louder has come by yet
NEVER = 99.0  # seconds since the last drop if this song has not had one yet
DEEP = 0.7  # how much further the bass must be gone in the middle of a drop


def db(x, floor=1e-4):
    return 20 * np.log10(x + floor)


def fullness(m):
    return float(db(m[0]) + 0.2 * db(m[2], 0.03))


def low(m):
    return float(db(m[1], 1e-2))


_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "surge.npz")
M = {k: v.astype(np.float64) for k, v in np.load(_f).items()} if os.path.exists(_f) else None
WIDE = 2 * FPS  # this much sound is enough to hear how full it is
HUSH = None


def texture(f):
    """What a full part sounds like, in two seconds of features. The volume itself is left out: the player decides
    about that."""
    r = f[:, 0] + 1e-4
    r, lv, fl, ch = r / np.sqrt((r * r).mean()), f[:, 1:5], f[:, 5:9], f[:, 9:21]
    mix = np.c_[lv, r].T + 1e-4 * np.random.default_rng(0).random((5, len(f)))
    return np.concatenate([percentile(lv, [15, 50, 90], axis=0).ravel(), lv.mean(0), fl.mean(0),
            percentile(fl, [60, 95], axis=0).ravel(), np.log(percentile(r, [5, 25, 50, 95])),
            db(lv.mean(0), 0.02) / 20,
            [ch.mean(), ch.max(0).max(), (ch.max(1) / (ch.sum(1) + 1e-4)).mean()],
            np.corrcoef(mix)[np.triu_indices(5, 1)]])


def sounds_full(f):
    """How full this is compared with the fullest part this song will ever have, about 0..1, without having heard the
    rest. Learned from three hundred songs, tested on songs that were not among them."""
    if M is None or len(f) < WIDE:
        return 0.5
    f = np.asarray(f[-WIDE:], np.float64)
    if f.any():
        return _full(f)
    global HUSH
    HUSH = _full(f) if HUSH is None else HUSH  # silence always gives the same answer
    return HUSH


def _full(f):
    x = np.clip((texture(f) - M["m"]) / M["s"], -4, 4)
    return float(x @ M["v"][:-1] + M["v"][-1])


class Surge:
    KEEP = 26 * FPS

    def __init__(self):
        self.reset()

    def reset(self):
        self.n = 0
        self.X = np.zeros((0, 3))  # volume, bass and highs of the last seconds
        self.F = np.zeros((0, 21))  # and everything there is to know about the last two
        self.near = []  # how full it sounded by itself, five times a second
        self.top, self.bass = -99.0, 0.05  # the fullest, and the most bass, this song has been
        self.part, self.at = CALM, -9999
        self.full = None  # how full this part is
        self.trial = None  # a hit that still has to prove itself: (frame, the state before it)
        self.drop = -9999  # frame of the last real drop
        self.failed = -9999  # and of the last hit that turned out to be nothing
        self.most = -99.0  # how full the drops of this song are
        self.peak = False  # has this song had a real drop?

    def _mean(self, a, b=0):
        """Average of the frames between `a` and `b` ago."""
        n = len(self.X)
        return self.X[max(0, n - a):max(1, n - b)].mean(0)

    def step(self, rows):
        """Add the newest rows of features. Returns True at the moment a drop is seen."""
        self.X = np.concatenate([self.X, np.asarray(rows, float)[:, [0, 1, 4]]])[-self.KEEP:]
        self.F = np.concatenate([self.F, np.asarray(rows, float)])[-WIDE:]
        self.n += len(rows)
        if self.n >= WIDE and self.n // 10 != (self.n - len(rows)) // 10:
            self.near = (self.near + [sounds_full(self.F)])[-10:]
        if self.n < 2 * FPS:
            return False
        self.bass = max(self.bass * (1 - 5e-5 * len(rows)), self._mean(25)[1])
        hit = False
        if self.trial:
            self._prove()
        elif (self.n - self.drop > REST / 3 and self.n - self.failed > 2.5 * FPS
                and self._returns(self.n - self.drop > REST or self.part == CALM)):
            real = self.peak or self._first()
            self.trial = self.n, (self.part, self.at, self.full, self.drop, self.peak)
            part = FULL if real else MID if self._bright() or self.n > FIRST else self.part
            self.part, self.at, self.full, hit = part, self.n, None, real
            if real:
                self.drop, self.peak = self.n, True
        if not self.trial:
            self._listen()
            self._follow()
            if self.n > 3 * FPS:
                self.top = max(self.top - 4e-4 * len(rows), fullness(self._mean(4 * FPS)))
        return hit

    def _returns(self, rested):
        """Does everything come back at this very moment, after the bass was taken away? Not
        `rested`: the previous drop was only just now, so then it has to be a much harder hit."""
        now, k = self._mean(8), np.ones(8) / 8
        w = self.X[-85:-8]
        if now[1] < 0.3 * self.bass:
            return False
        kick = db(now[1], 1e-3) - db(np.convolve(w[:, 1], k, "valid").min(), 1e-3)
        jump = db(now[0]) - db(np.convolve(w[:, 0], k, "valid").min())
        grow, near = fullness(now) - fullness(self._mean(410, 25)), fullness(now) - self.top
        if not rested and not (self.n - self.drop > SOON and kick > 30 and jump > 7.8):
            return False
        if near > TOPS[0] and grow > TOPS[1] and jump > JUMP and kick > TOPS[2]:
            return True  # fuller than this song has ever been: then the bass need not have been gone completely
        deep = DEEP if self.part == FULL else 0.0  # in the middle of a drop the bass stutters all the time
        most = low((0, self.bass))
        return (low(self._mean(85, 10)) - most < GONE - deep and low(self._mean(310, 10)) - most < LONG_GONE - deep
                and kick > KICK and jump > JUMP and grow > GROW and near > NEAR)

    def _bright(self):
        """A melodic verse is loud too, but it has neither the bright highs nor the wall of bass of the real thing."""
        return self.peak or self._heavy(self._mean(25))

    @staticmethod
    def _heavy(m):
        return db(m[2], 1e-3) > BRIGHT or db(m[1], 1e-3) > WALL

    def _first(self):
        """The first drop of a song, or merely the beat setting in after a soft start? Before a drop there has already
        been something nearly as full: the build-up."""
        v = self.X[-25 * FPS:-10]
        v = v[len(v) % (2 * FPS):].reshape(-1, 2 * FPS, 3).mean(1)
        return (self.n > FIRST and self._bright()
                and fullness(self._mean(8)) - percentile([fullness(q) for q in v], 65) < SETTING_IN)

    def _prove(self):
        """Half a second later: does it stay loud? A single hit takes everything back."""
        at, was = self.trial
        k, first = self.n - at, self.peak and not was[4]
        if k < (3 * SURE if first else SURE):  # the first drop decides about the whole song, so listen a bit longer
            return
        self.trial = None
        m = self._mean(k + 6)
        if fullness(m) < self.top - 1.6 or m[1] < 0.25 * self.bass or first and not self._heavy(m):
            self.part, self.at, self.full, self.drop, self.peak = was
            self.failed = self.n

    def _follow(self):
        """Without a hit the parts change gradually: is the full part over, or did it get full after all?"""
        k = self.n - self.at
        m = self._mean(int(2.5 * FPS))
        G = fullness(m)
        if k < 4 * FPS:
            return
        if self.part != CALM:
            if self.full is None or k < 10 * FPS:
                self.full = max(self.full or -99.0, fullness(self._mean(min(k, 8 * FPS))))
            lost = self.full - G
            if lost > 4.5 or lost > 2.5 and m[1] < 0.2 * self.bass:
                self.part = CALM
            elif self.part == FULL and lost > 2.0:
                self.part = MID
            elif self.peak and self.part == FULL:
                self.most = max(self.most - 0.002, self.full)
            elif self.peak and G > self.most - 1.0:
                self.part = FULL  # as full as the drops of this song, so it is one of those parts
        elif (self.n > 5 * FPS and G > self.top - 3 and self._bright() and m[1] > 0.3 * self.bass
                and np.mean(self.near[-5:] or 1) > THIN):
            self.part, self.at, self.full = MID, self.n, None

    def _listen(self):
        """Not every song has a build-up and a hole before its first full part. It is also full if it simply sounds
        that way for a moment; there is no need to wait for something to compare it with."""
        if len(self.near) < 5 or self.n - self.at < WIDE:
            return
        near = float(np.mean(self.near[-5:]))
        if self.part != FULL and near > OPEN and fullness(self._mean(FPS)) > self.top - 2.5:
            self.part, self.at, self.full = FULL, self.n, None
            if not self.peak:
                self.peak, self.most = True, fullness(self._mean(WIDE))
        elif self.part == FULL and near < SHUT and self.n - self.drop > 6 * FPS:
            self.part, self.at, self.full = MID, self.n, None
        elif self.part == MID and not self.peak and near < THIN:
            self.part, self.at, self.full = CALM, self.n, None

    def doubt(self):
        """Is this the first drop, not very bright, and not proven yet? Then the white strobes wait a moment."""
        return bool(self.trial and self.peak and not self.trial[1][4] and db(self._mean(25)[2], 1e-3) < BRIGHT + 2.5)

    def since(self):
        """Seconds since the last drop, NEVER if there has been none yet."""
        return min((self.n - self.drop) / FPS, NEVER - 1) if self.drop >= 0 else NEVER


def struck(F, t, back=40):
    """The moment (s) just before `t` at which volume and bass jump up the most."""
    n = int(t * FPS)
    most = [float(F[max(0, n - back):n + 5, k].max(initial=0)) + 1e-6 for k in (0, 1)]
    rise = lambda i: sum((F[i:i + 5, k].mean() - F[i - 5:i, k].mean()) / most[k] for k in (0, 1))
    return max(range(max(5, n - back), max(6, min(n + 1, len(F) - 5))), key=rise, default=n) / FPS


def course(F, step=5):
    """The same for a whole song: (part ten times per second, times of the drops in seconds)."""
    s, parts, drops = Surge(), [], []
    for i in range(0, len(F) - step + 1, step):
        if s.step(F[i:i + step]):
            drops.append(s.drop / FPS)
        elif drops and s.drop < drops[-1] * FPS - 1:  # taken back
            drops.pop()
        parts.append(s.part)
    parts = np.array(parts, int)
    for j, d in enumerate(drops):  # by ear a hit is noticed just after it falls; here the exact moment is known
        drops[j] = struck(F, d)
        parts[int(drops[j] * FPS / step):int(d * FPS / step) + 1] = FULL
    return hindsight(F, parts, step), drops


def hindsight(F, parts, step=5):
    """Now that the whole song is known: what is as full as its fullest parts is full, from the very first moment."""
    if len(F) < 20 * FPS:
        return parts
    G = 20 * np.log10(smooth(F[:, 0], WIDE) + 1e-4) + 4 * np.log10(smooth(F[:, 4], WIDE) + 0.03)
    G = G[::step][:len(parts)] - percentile(G, 93)
    G = np.pad(G, (0, len(parts) - len(G)), "edge")
    parts = np.where(G > -1.8, FULL, np.where((G < -5) & (parts == FULL), MID, parts))
    for i in np.flatnonzero(np.diff(parts)) + 1:  # a bar that is a bit thinner does not break up a full part
        k = i + 2 * FPS // step
        if parts[i] == MID and parts[i - 1] == FULL and (parts[i:k] == FULL).any():
            parts[i:i + int(np.argmax(parts[i:k] == FULL))] = FULL
    return parts


def steer(cue, heat):
    """Lets the show of a song that bounces (see bounce.py) follow this course. Changes the cue, and returns how full
    out the show goes and how much that may rise in one frame. Other music stays exactly as it was."""
    if cue.bounce < 0.3 or cue.course is None or cue.section == "stil":
        return heat, 0.01
    beat = 60 / clamp(cue.bpm, 60, 200)
    if cue.fell < 16 * beat and cue.course != CALM:
        cue.section, cue.since_drop, cue.big = "drop", cue.fell, True
        cue.to_drop, cue.held, cue.dark, cue.run, cue.climb = None, None, False, 0.0, None
        cue.drive = max(cue.drive, 0.8)
    elif cue.falls is not None and cue.falls < 16 * beat:  # known song: the build-up before a drop that is coming
        cue.section, cue.to_drop, cue.held = "build", cue.falls, None
        cue.progress = clamp(1 - cue.falls / (16 * beat), 0, 1)
        cue.flash = cue.falls < 8 * beat
    elif cue.section == "drop" and cue.fell < NEVER and cue.course != CALM:
        cue.section = "groove"  # this song has shown what its drops are: another hit is part of it
    elif cue.course == FULL and cue.section == "break":
        cue.section, cue.drive = "groove", max(cue.drive, 0.7)
    elif cue.course == CALM and cue.section in ("groove", "drop"):
        cue.section, cue.drive = "break", min(cue.drive, 0.3)
    want = HEAT[cue.course]
    if cue.doubt:
        want = clamp(heat, 0.55, 0.68)
    elif cue.course == FULL:
        # a loud part before the first drop gets going, but the drop itself must still be able to top it
        want = max(heat, want - (0.1 if cue.bounce < 0.75 else 0.0) - (0.14 if cue.fell >= NEVER else 0.0))
    elif cue.course == MID and cue.section == "break":
        want = GENTLE - 0.03  # a melodic part flows; between calm and flashing it would only stand still
    elif cue.course == MID:
        want = clamp(heat, 0.55, want)
    else:
        want = min(heat, want)
    if cue.section == "build" and cue.flash and (cue.course != CALM or cue.falls is not None):
        want = max(want, 0.74)  # from here on a build-up flashes faster and faster
    return want, 0.15 if cue.section == "drop" else 0.02
