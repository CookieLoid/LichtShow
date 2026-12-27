"""Following music live: tempo, beat, build-ups and drops of a song nobody knows yet."""
import numpy as np

import ahead
import bounce
import brain
import klap
import steps
import surge
import tease
import tones
from features import Extractor, FPS, LONG, NF, smooth
from hits import Ear
from journey import Trail
from maths import clamp, percentile
from rhythm import BINS, FAST, HEAVY, MEM, NUDGE, PHASE, SLOW, TURN, click, club_score, comb, lock, tempo, twice, vote
from structure import HIT, LOW, bass_gate, heavy, middle, pace_of, punch, tonal_change


def speaker_delay(pc, mic, now, secs):
    """How many seconds the microphone comes after the PC audio, and how sure that is (1 = as good as any other
    place)."""
    m = int(secs * FPS)
    t = now - 0.3 - np.arange(m)[::-1] / FPS
    top = int(1.7 * FPS)
    tot = np.zeros(top)
    def get(lv, c):
        i = (t - lv.time_of(lv.count - len(lv.F))) * FPS
        x = np.interp(i, np.arange(len(lv.F)), lv.F[:, c], left=0, right=0)
        x = x - smooth(x, FPS)
        x = np.minimum(x, percentile(x, 99))
        return x / (x.std() + 1e-6) * (x.std() > 1e-4)
    for c in range(5, 9):  # four bands together: a bar sometimes resembles the previous one, but rarely in all bands
        a, b = get(pc, c), get(mic, c)
        size = 1 << int(np.ceil(np.log2(2 * m)))
        x = np.fft.irfft(np.conj(np.fft.rfft(a, size)) * np.fft.rfft(b, size), size)[:top]
        tot += np.maximum(x / (m - np.arange(top)), -0.2)
    i = int(tot.argmax())
    rest = np.where(np.abs(np.arange(top) - i) > 5, tot, 0).max()
    d = float(i)
    if 0 < i < top - 1:
        l, q, r = tot[i - 1:i + 2]
        d += clamp(0.5 * (l - r) / (l - 2 * q + r - 1e-9), -0.5, 0.5)
    return d / FPS, float(tot[i] / max(rest, 0.02)) if tot[i] > 0.25 else 0.0


# A firm onset per group: three quarters of what is normal in 80 songs of all sorts of genres. Without such a fixed
# measure every tick in a quiet start looks like a hit, because there has been nothing louder yet.
FIRM = np.array([0.36, 0.34, 0.36, 0.44])
# from how many seconds the tempo is searched, how many measurements must agree and how clear they must be
EARLY, AGREE, CLEAR, FIRMLY, STAY = 3, 3, 0.3, 0.45, 4


class Live:
    """Realtime state of an audio source."""
    KEEP = 45 * FPS

    def __init__(self):
        self.ex = Extractor()
        self.F = np.zeros((0, NF), np.float32)
        self.count = 0  # total number of frames
        self.base = None  # monotonic time of frame 0
        self.last_rx = 0.0
        # how long it has already been hard in this song; without a hard part there is no measure for "busy" yet
        self.seen = 0
        self.top_n = 0
        self.top = FIRM  # strongest onsets of this song
        self.period = 24.0
        self.slides = []  # how far the last seconds differ from the tempo, see _sliding
        self.clar = 0.0
        self.beat0 = 0.0
        self.beat_no = 0
        self.club, self.section, self.sec_t = 0.0, "groove", 0.0
        # audible beat? Voices, games and notifications do not have one
        self.pulse, self.pulse_t, self.pulse_n = False, 0.0, 0
        self.bref, self.hot = 1e-6, 0
        # style of the song (slow) and how hard it is going now (fast)
        self.style, self.drive, self.soft_t = 0.0, 0.0, 0.0
        self.floor = 0.0  # if the user picks 'Club', drops are always searched for
        self.ear = Ear()  # fast hits and drum rolls
        self.tones = tones.Ear()  # the notes of riff or melody
        self.ahead = ahead.Ahead()  # and where the song is going in the next half minute
        self.brain = brain.Brain()  # what will probably come, learned from whole songs
        # how hard according to the fixed rule, and the judgement of rule and brain together
        self.raw = 0.0
        self.raw_n = 0
        self.on = False
        self.off_n = 0
        self.climb = tease.Climb()  # a steady climb of noise or filter, even without more hits being added
        self.roll = steps.Roll()  # how many hits fall per beat, and whether that speeds up
        self.surge = surge.Surge()  # calm or everything at once, for music without a steady kick such as dubstep
        self.sniff = bounce.Sniff()
        self.trail = Trail()  # the course of the song so far
        # beat on which it last became hard again: a block of 8 and 16 beats starts there
        self.hard0 = None
        self.big = True  # did the last drop have a real build-up?
        self.gone = None  # since when the bass has been gone within such a break
        self.soft, self.calm_t = False, None  # break without the bass falling away, such as an intro
        self.low_since = None
        self.tension, self.calm0 = 0.0, None  # tension since the bass fell away
        self.last_kick, self.last_drop = -9.0, -99.0
        self.intro = True  # this song has not been hard yet
        # latest separate measurements of the tempo, whether they agree, and the number for on the page
        self.tries, self.sure, self.shown = [], False, None
        self.sure_t = -99.0  # when the tempo was last certain
        self.firm = 0  # how many measurements in a row were very clear
        self.beat_t = -99.0  # when there was last clearly a beat in it
        # frame on which this song started: evidence for a build-up only comes from the song itself
        self.born = 0
        self.booms = []
        # last single heavy hit (time, weight); how heavy a kick is here
        self.boom, self.low, self.hit = None, LOW, HIT
        self.kicks = []  # times of the kicks in the last 4 s
        self.high0 = 0.0
        self.loud_n, self.loud = -1, 0.0
        self.pace, self.vref = 0.0, 1e-6  # busyness apart from the kick; loudest volume of this song
        self.hard_t = None  # since when it has been going hard without a break
        self.back = None  # where to go back to if a drop turns out not to be one
        self.trial, self.fail_t = None, -99.0  # drop that still has to be confirmed; last false drop
        self.beaten = 0.0  # how much of the last seconds there was hard pounding, 0..1
        # since when it has not been hard, how long that lasted last time, and whether a softer beat is running
        # anyway
        self.mild_t, self.rest, self.mid = None, 0.0, 0.0
        self.pending = 0.0
        self.heavy = 1.0  # how energetic it sounds, according to the ear for genres
        # does the music count twice as fast as the grid? And what the count then shifts by
        self.fast = False
        self.fast_n = 0
        self.proof = 0
        self.extra = 0
        self.shift = 0  # how many times in a row the beat seems to lie somewhere else
        # evidence for where the beat lies compared to the grid: over a long time and over a few seconds
        self.where, self.near = np.zeros(BINS), np.zeros(BINS)

    def time_of(self, idx):
        return (self.base or 0) + idx / FPS

    def push(self, x, now):
        """Adds audio; returns (first frame index, new rows)."""
        self.last_rx = now
        if self.base is not None:
            gap = now - self.time_of(self.count)
            if gap > 0.3:  # source went silent (WASAPI sends nothing during silence)
                k = int(min(gap, 10) * FPS)
                self._add(np.zeros((k, NF), np.float32))
                if gap > 10:
                    self.base += gap - 10
        rows = self.ex.feed(x)
        first = self.count
        if len(rows):
            self._add(rows)
            b = now - self.count / FPS
            self.base = b if self.base is None else min(b, self.base + len(rows) / FPS * 0.002)
            for i in range(len(rows)):
                self._frame(first + i, len(self.F) - len(rows) + i)
        return first, rows

    def fresh(self, since=0.0, new=False):
        """A new song started, `since` seconds ago (new), or there was seeking: then the tempo stays valid. The style
        and how loud everything sounds remain, but a calm intro is not a break of the previous song: it starts
        from zero and is only a build-up if it rises by itself."""
        self.born = max(0, self.count - int(since * FPS))
        # how hard the previous song was still going says nothing about this start
        self.intro, self.hard_t = True, None
        if new:  # the tempo of the previous song says nothing about this song
            self.clar = 0.0
            self.pending = 0
            self.shift = 0
            self.tries = []
            self.sure = False
            self.shown = None
            self.firm = 0
            if self.fast:
                self.extra += self.count_at(self.time_of(self.count))[0] // 16 * 16 // 2
            self.fast, self.fast_n, self.proof = False, 0, 0
            self.ahead.reset(self.beat_no)
        self.brain.reset()
        self.climb.reset()
        self.roll.reset()
        self.surge.reset()
        self.sniff.reset()
        self.trial, self.hard0, self.tension, self.calm0, self.gone = None, None, 0.0, None, None
        if self.section in ("break", "build"):
            self.section, self.soft, self.low_since = "break", True, self.time_of(self.born)

    def _add(self, rows):
        self.F = np.concatenate([self.F, rows])[-self.KEEP:]
        self.count += len(rows)

    def _frame(self, idx, k):
        F, t = self.F, self.time_of(idx)
        if k < 2 * FPS:
            return
        w = F[max(0, k - 4 * FPS):k + 1, 5]
        if F[k, 5] > max(0.5 * percentile(w, 98), 2.5 * w.mean(), 0.02) and t - self.last_kick > 0.12:
            self.last_kick = t
            self.kicks = [q for q in self.kicks if t - q < 4] + [t]
        up = self.tension if self.section in ("break", "build") else 0
        self.tones.frame(F[:k + 1], idx)
        self.ear.frame(F[:k + 1], t, self.period,
                0.35 + 0.65 * up if self.section == "build" else 0.4 if up > 0.2 else 0)
        if (k > 60 and F[k - 2, 5] + F[k - 2, 6] >= F[k - 5:k + 1, 5:7].sum(1).max()
                and (self.boom is None or t - self.boom[0] > 1.5 * self.period / FPS)):
            w = heavy(F[:k + 1], k - 2, self.low, self.hit, 3)
            if w and (len(self.booms) < 4 or t - self.booms[-4] > 16 * self.period / FPS):
                self.boom = (t - 2 / FPS, min(w, 1.3))
                self.booms = self.booms[-7:] + [t]
        if idx % 25 == 0:
            r = F[max(0, k - 30 * FPS):k + 1:2]
            self.low = max(float(percentile(np.maximum(r[:, 1], r[:, 2]), 92)), self.low * 0.997, LOW)
            self.hit = max(float(percentile(r[:, 5] + r[:, 6], 98)), self.hit * 0.997, HIT)
            self._retempo(k, idx)
        if idx % 25 == 24 and self.brain.x is not None:
            self.ahead.step(F[k - 24:k + 1], self.period, self.brain.x, (self.drive, self.club, self.heavy),
                    self.raw, self.brain.out["hard"], (idx + 1 - self.beat0, self.beat_no))
        if idx % 5 == 0:
            self._pace(k)
            was = self.section
            self.roll.hear(F[:k + 1], *self.beat(t), self.period)
            self.surge.step(F[k - 4:k + 1])
            self.sniff.step(F[:k + 1], self.surge.n)
            self._sections(k, t)
            if was in ("break", "build") and self.section in ("drop", "groove"):
                self.hard0 = self.beat(t)[0]
            self.trail.step(F[:k + 1], self.beat(t)[0] // 4, self.period,
                    self.trial["was"]["section"] if self.trial else self.section)

    def expects(self, t):
        """(in how many seconds the next big moment is expected, how sure 0..1), or (None, 0.0)."""
        soon = self.ahead.left()
        if soon is None:
            return None, 0.0
        left = self.time_of(self.count // 25 * 25) + soon[0] - t
        return (left, clamp((soon[1] - 0.35) / 0.4, 0, 1)) if left > 0 else (None, 0.0)

    def _pace(self, k):
        w, ref = self.F[max(0, k - 2 * FPS):k + 1], self.F[max(0, k - 30 * FPS):k + 1:3]
        d = np.minimum(w[:, 6:9] / (np.maximum(percentile(ref[:, 6:9], 97, axis=0), FIRM[1:]) + 0.05), 1).sum(1)
        rate = ((d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:]) & (d[1:-1] > 0.6)).sum() * FPS / len(w)
        self.vref = max(float(percentile(ref[:, 0], 95)), self.vref * 0.9994, 1e-6)
        self.pace += 0.12 * (float(pace_of(rate, w[:, 0].mean() / self.vref)) - self.pace)

    def _own(self, k, sec):
        """The last `sec` seconds, but never anything from before this song started."""
        return self.F[max(0, k - sec * FPS, min(self.born - self.count + len(self.F), k)):k + 1]

    def _agree(self, p, c):
        """The tempo may be shown once a few measurements in a row say the same."""
        self.tries = self.tries[-9:] + [p if c > CLEAR else 0]
        self.firm = self.firm + 1 if c > FIRMLY else 0
        if not self.sure:  # a clear pulse: a few measurements are enough; a vague one must hold longer
            q = self.tries[-(AGREE if self.firm >= AGREE else 2 * AGREE):]
            self.sure = (len(q) >= AGREE and (self.firm >= AGREE or len(q) == 2 * AGREE) and min(q) > 0
                    and max(q) / min(q) < 1.025)
        elif len(self.tries) == 10 and sum(abs(v / self.period - 1) < 0.03 for v in self.tries) < STAY:
            # something else for five seconds: that was chance
            self.sure, self.tries = False, []

    def bpm(self):
        """The tempo for on the page, or None while it is not certain. Does not jump between two numbers that are
        almost equal."""
        b, t = 60 * FPS / self.period * (1 + self.fast), self.time_of(self.count)
        if self.sure and t - max(self.pulse_t, self.beat_t) <= 9:  # talking has a rhythm too, but no beat
            self.sure_t = t
            if self.shown is None or abs(b - self.shown) > 0.7:
                self.shown = round(b)
        elif t - self.sure_t > 6:  # doubting for a moment in the middle of a song leaves the number in place
            self.shown = None
        return self.shown

    def _retempo(self, k, idx):
        S = self._own(k, 8)
        if len(S) < EARLY * FPS:
            return
        p, c, slow = tempo(S, self.period if self.clar > 0.2 else None)
        self._agree(p, c)
        if self.section in ("break", "build") and c < 0.4:
            return  # keep the beat grid running during a break
        if abs(p / self.period - 1) > 0.04 and self.clar > 0.2 and self.pending < 5:
            self.pending += 1  # only change tempo when it persists
            p = self.period
        elif abs(p / self.period - 1) > 0.04 and self.clar > 0.2 and self._related(p, k):
            p = self.period
        else:
            self.pending = 0
        s0 = idx - (len(S) - 1)
        slide = self._sliding(p, c)
        firm = PHASE is not None and self.clar > 0.2 and abs(p / self.period - 1) < 0.025 and not slide
        if firm:  # the tempo is fixed: only fine-tune from now, with everything there has been to hear
            p = self._fine(k, p)
            last = self._aim(S, self.beat0 - s0, p)
        else:
            self.where[:], self.near[:] = 0, 0
            if slide:  # eight seconds back it was still another tempo: only listen to what sounds now
                S, s0 = S[-5 * FPS:], idx - min(len(S), 5 * FPS) + 1
            p, last = lock(S, p, self.beat0 - s0 if self.clar > 0.2 else None)
        last += s0
        p = self.period + 0.4 * (p - self.period) if abs(p / self.period - 1) < 0.02 and not slide else p
        self.period, self.clar = p, 0.7 * self.clar + 0.3 * c
        self._double(S, p, c)
        now = self.time_of(idx)
        self.pulse_n = self.pulse_n + 1 if self.club > 0.35 else 0
        # depends on brightness, busyness and tempo; talking sometimes resembles it very briefly
        if self.pulse and self.club > 0.15 or self.pulse_n > 3:
            self.pulse, self.pulse_t = True, now
        elif now - self.pulse_t > 3:
            self.pulse = False
            # no beat for a long time: the tempo has to prove itself again
            if now - max(self.pulse_t, self.beat_t) > 9:
                self.sure, self.tries = False, []
        n = round((last - self.beat0) / p)
        err = last - (self.beat0 + n * p)
        if abs(err) <= 0.2 * p:
            self.beat0, self.shift = self.beat0 + n * p + 0.4 * err, 0
        elif self.clar < 0.2 or self.shift >= 3:
            self.beat0, self.shift = last, 0
        else:  # only jump when it persists for two seconds
            self.beat0, self.shift = self.beat0 + n * p, self.shift + 1
        self.beat_no += n
        # shorter is too little to hear a style from
        if self.section not in ("break", "build") and len(S) >= 4 * FPS:
            loud = np.sqrt((S[:, 0] ** 2).mean()) > 1e-3
            s = club_score(S, p, c, slow) if loud else 0.0
            if s > 0.35:
                self.beat_t = now
            self.club += 0.2 * (s - self.club)
            self.style = max(self.club, 0.985 * self.style)

    def _sliding(self, p, c):
        """Does the music speed up or slow down? Then the last seconds keep pointing the same way, time after time, and
        what was heard longer ago no longer says anything about the tempo."""
        x = p / self.period - 1
        self.slides = (self.slides + [x])[-5:] if c > 0.25 and abs(x) < 0.05 else []
        same = len(self.slides) > 3 and abs(sum(np.sign(self.slides))) >= len(self.slides) - 1
        return same and abs(float(np.median(self.slides))) > 0.004

    def _aim(self, S, b0, p):
        """Adds up where the beat most often seems to lie. Only when that is clearly somewhere else does the grid
        shift: a fill or an off-beat bass does not confuse it that way."""
        q = p / 2 if p > SLOW else p
        last = b0 + np.floor((len(S) - 1 - b0) / q) * q
        z = np.maximum(vote(S, last, q), -6) / 6
        self.where, self.near = MEM * self.where + z, 0.88 * self.near + z
        b = int(self.where.argmax())
        if self.where[b] - max(self.where[0], self.where[1], self.where[-1]) > TURN:
            step = (b if b <= BINS // 2 else b - BINS) * q / BINS
            self.where, self.near = np.roll(self.where, -b), np.roll(self.near, -b)
            self.beat0 += step
            last += step
        # and finer than one step
        w = np.exp(3 * (self.near[[-2, -1, 0, 1, 2]] - self.near[[-2, -1, 0, 1, 2]].max()))
        return last + NUDGE * float((w * np.arange(-2, 3)).sum() / w.sum()) * q / BINS

    def _fine(self, k, p):
        """The precise period from the last 40 seconds: eight seconds is too short, certainly with breakbeats."""
        S = self._own(k, 40)
        if len(S) < 14 * FPS:
            return p
        on = smooth(click(S), 3)
        on, best = on - smooth(on, FPS), (-1.0, p)
        for q in self.period * np.linspace(0.985, 1.015, 31):
            best = max(best, (float(comb(on, q, 24)[1].max()), float(q)))
        return best[1]

    def _related(self, p, k):
        """Syncopated parts look like 3/4 or 2/3 of the tempo. Such a jump only counts when the last 20 s think so
        too."""
        if (min(abs(p / self.period / r - 1) for r in (3 / 4, 4 / 3, 2 / 3, 3 / 2)) > 0.04
                or len(self._own(k, LONG)) < 14 * FPS or not LONG):
            return False
        return abs(tempo(self._own(k, LONG))[0] / p - 1) > 0.04

    def _drive(self, k, t):
        """On at once with hard beats; off as soon as it has been calm for 0.6 s."""
        F = self.F
        self.bref = max(float(percentile(F[max(0, k - 30 * FPS):k + 1:3, 1], 95)), self.bref * 0.9994, 1e-6)
        if F[max(0, k - FPS):k + 1, 0].max() < 8e-4:
            self.bref = 1e-6
        gl = float(bass_gate(percentile(F[k - 49:k + 1, 1], 88) / self.bref))
        gk = float(bass_gate(percentile(F[k - 24:k + 1, 1], 80) / self.bref))
        ref = percentile(F[max(0, k - 30 * FPS):k + 1:3, 0], 90) + 1e-6
        lang = float(punch(F[k - 59:k + 1, 5:9], F[k - 59:k + 1, 0].mean() / ref)) * gl
        kort = float(punch(F[k - 24:k + 1, 5:9], F[k - 24:k + 1, 0].mean() / ref)) * gk
        self.hot = self.hot + 1 if kort > 0.8 else 0
        if lang > 0.6 or self.hot >= 3:
            self.raw, self.soft_t = max(lang, kort, 0.6), t
        elif lang > 0.35 and self.raw > 0.5:
            self.soft_t, self.raw = t, max(lang, 0.6)
        elif t - self.soft_t > 0.6:
            self.raw = min(lang, 0.3)
        self._weigh(k)
        # an intro is not softer than anything yet
        now = (float(middle(F[max(0, k - 99):k + 1], min(k, 99), 99, (self.bref, ref))[0])
                if self.drive < 0.5 and not self.intro else 0.0)
        self.mid += (0.08 if now > self.mid else 0.04 if self.drive < 0.5 else 0.3) * (now - self.mid)
        self.seen += self.drive > 0.6
        if F[max(0, k - FPS):k + 1, 0].max() < 8e-4:  # silence: the next song starts fresh
            self.top, self.seen = FIRM, 0
            self.style *= 0.9

    def _weigh(self, k):
        """The fixed rule hears a beat fastest, the brain knows better whether it also stays hard. Together they
        halve the mistakes."""
        y = self.brain.step(self.F[:k + 1], self.count - len(self.F) + k + 1 - self.born, self.period, self.clar,
                self.raw)
        if y is None:
            self.drive = self.raw
            return
        p = y["hard"]
        self.raw_n = self.raw_n + 1 if self.raw >= 0.5 else 0
        if self.on:
            self.off_n = self.off_n + 1 if p < 0.3 or self.raw < 0.5 and p < 0.5 else 0
            self.on = self.off_n < 2
        else:
            # if it keeps pounding, the rule wins
            self.on, self.off_n = p > 0.65 or self.raw_n and p > max(0.1, 0.5 - 0.05 * self.raw_n), 0
        self.drive = max(self.raw, 0.6) if self.on else min(self.raw, 0.3)

    def _tension(self, k, t):
        """Tension in a break: grows with time and especially when volume, onsets and high tones increase."""
        F = self.F
        w, ref = F[max(0, k - FPS):k + 1], F[max(0, k - 30 * FPS):k + 1:3]
        on = np.minimum(w[:, 6:9] / (percentile(ref[:, 6:9], 97, axis=0) + 0.05), 1).sum(1).mean()
        x = np.array([w[:, 0].mean() / (percentile(ref[:, 0], 90) + 1e-6), on,
                w[:, 3:5].sum() / FPS / (percentile(ref[:, 3:5].sum(1), 90) + 1e-6)])
        self.calm0 = x if self.calm0 is None else np.minimum(self.calm0, x)
        rise = float(np.clip((x - self.calm0) / np.array([0.5, 0.5, 0.6]), 0, 1) @ np.array([0.3, 0.4, 0.3]))
        beats = (t - self.low_since) * FPS / self.period
        goal = min(1.0, 0.35 * min(beats / 32, 1) + 0.9 * rise)
        self.tension += (0.12 if goal > self.tension else 0.02) * (goal - self.tension)

    def _swap(self, t):
        """Calm or build-up? A build-up only counts while a drop really seems to be coming."""
        rise = self.brain.build or self.climb.run > 0 or self.climb.held is not None
        if self.section == "break" and rise:
            self.section, self.sec_t = "build", t
        elif self.section == "build" and not rise:
            self.section, self.sec_t = "break", t
        if t - self.calm_t > 20:  # calm for a long time: this is probably just a calm song
            self.style = max(self.style * 0.994, min(self.style, 0.35))

    def _jump(self, k, factor):
        """Does the volume jump up now compared to the few seconds before?"""
        v = self.F[:k + 1, 0]
        return v[-15:].mean() > factor * v[-3 * FPS:-FPS // 2].mean()

    def _kicking(self, k, t):
        """Does the kick just keep going, as hard as in the rest of the song?"""
        f = self.F[:k + 1, 1]  # the bass volume: a snare roll does give ticks, but no bass
        return (self.drive > 0.5 and sum(t - q < 4 for q in self.kicks) >= 0.6 * 4 * FPS / self.period
                and percentile(f[-4 * FPS:], 95) > 0.7 * percentile(f, 95))

    def _hit(self, k, t, at, big, dur, soft):
        """The bass or the volume jumps up: probably the drop. When in doubt, listen a bit longer first."""
        o = self.brain.omen()
        # the brain heard the build-up even though the measured tension stayed low
        big = big or dur > 3 and (o[4] > 0.4 or o[5] > 0.6)
        was = {q: getattr(self, q)
                for q in ("section", "low_since", "tension", "calm0", "calm_t", "soft", "gone", "high0", "big",
                "last_drop", "style", "hard0", "sec_t")}
        self.trial = dict(t=t, n=0, stage=0, at=at, big=big, was=was,
                arg=(max(self.bref, 1e-6), dur, self.tension, soft))
        if self._chance(0, k, k) >= klap.SHOW:
            self._drop()

    def _chance(self, stage, k, k0):
        hint = np.r_[self.brain.omen(), self.raw, self.brain.parts, self.time_of(self.count) - self.fail_t < 4,
                self.intro]
        return klap.chance(stage, hint, self.F[:k + 1], k, k0, *self.trial["arg"], punch)

    def _just_begins(self):
        """End of the intro, and only the beat starts: nothing announced a drop within eight seconds, and the volume
        does not leap up either. The same idea as structure.just_begins, for a song that is still unknown."""
        v = self.F[-int(8 * self.period) - 15:, 0]
        # in seconds: during an intro the tempo is often not certain yet
        return (self.intro and self.count - self.born < 36 * FPS and len(v) > 60
                and self.brain.omen()[2] < 0.3 and v[-15:].mean() < 2.5 * v[:-15].mean())

    def _drop(self, q=None):
        q = self.trial or q
        if self._just_begins():
            self.section, self.low_since, self.big, self.trial, self.back = "groove", None, False, None, None
            self.calm_t = self.time_of(self.count)
            return
        self.section, self.low_since, self.big, self.last_drop, self.style = "drop", None, q["big"], q["at"], max(
                self.style,
                0.85)
        self.back = q["was"] if q["was"]["section"] in ("break", "build") else None

    def _confirm(self, k, t):
        """Checks 0.3 and 0.6 s after the hit whether it really was a drop. True while that is not certain yet."""
        q = self.trial
        q["n"] += 5
        if q["n"] < klap.WAIT[q["stage"] + 1]:
            return True
        q["stage"] += 1
        p = self._chance(q["stage"], k, k - q["n"])
        if p < klap.DROP[q["stage"] - 1]:  # false: back to the build-up or the break as if nothing happened
            self.trial, self.fail_t = None, t
            for a, v in q["was"].items():
                setattr(self, a, v)
            # not a big drop, but after such a calm the return of the beat may still be a hit
            if q["stage"] == 2 and self.on and q["arg"][1] > 8 * self.period / FPS:
                q["big"] = False
                self._drop(q)
                self.calm_t = t
                return False
            if q["stage"] == 2 and self.on:  # not a drop, but it is hard again: just carry on with the groove
                self.section, self.low_since, self.calm_t, self.big = "groove", None, t, False
            return True
        if self.section != "drop" and p > 0.5:
            self._drop()
        if q["stage"] < 2:
            return True
        if self.section != "drop":
            self._drop()
        self.trial, self.calm_t = None, t
        return False

    def _sections(self, k, t):
        self._drive(k, t)
        self.climb.step(self._own(k, 30), self.period / FPS, self.drive < 0.5 and self.section != "drop")
        if not self.flash:
            self.climb.lit = 0.0  # nothing flashed yet, so there is nothing to hold back after the peak
        self.hard_t = (self.hard_t or t) if self.drive >= 0.6 else None
        if self.hard_t and self.on and self.brain.out and self.brain.out["hard"] > 0.7:
            # it is pounding: do not first collect half a minute of evidence that this is a club song
            self.style = max(self.style, 0.5)
        if self.drive < 0.45:
            self.mild_t = self.mild_t or t
        elif self.drive >= 0.6 and self.mild_t is not None:
            self.rest, self.mild_t = t - self.mild_t, None  # this is how long it was not hard before this began
        self.beaten += 0.07 * ((self.drive >= 0.6) - self.beaten)
        if self.trial and self._confirm(k, t):
            return
        if self.section == "drop" and self.back and not self.trial:
            if t - self.last_drop > 5:
                self.back = None
            elif self.drive < 0.3 and self.mild_t and t - self.mild_t > 0.8 and not self._kicking(k, t):
                # the beat falls away again at once: a spike in the middle of the build-up, not a drop. So that
                # build-up just continues
                for a, v in self.back.items():
                    setattr(self, a, v)
                self.back, self.fail_t = None, t
        if self.hard_t and t - self.hard_t > 3:
            self.intro = False
        if self.drive > 0.4 or self.calm_t is None:
            self.calm_t = t  # last time it was hard
        b = self.F[:k + 1, 1]
        sm = b[max(0, len(b) - FPS):].mean()
        ref = percentile(smooth(b, FPS)[::10], 85) + 1e-6
        hi = self.F[max(0, k - FPS):k + 1][:, [3, 4, 7, 8]].sum(1).mean()
        if len(b) < 6 * FPS or max(self.style, self.floor) < 0.3:
            self.section, self.low_since = "groove", None
            return
        if self.section in ("break", "build") and self.beaten > 0.7 and t - self.last_kick < 0.7 and self.drive > 0.5:
            # no clear drop, but the beat has been back for two seconds: do not stay stuck in the build-up
            self.section, self.low_since, self.calm_t, self.big, self.trial = "groove", None, t, False, None
        if self.section in ("break", "build"):
            self._tension(k, t)
            # if the bass still falls away in a break, it is an ordinary break: the drop comes with the bass back
            if self.soft:
                self.gone = (self.gone or t) if sm < 0.4 * ref and not self._kicking(k, t) else None
                if self.gone and t - self.gone > 3:
                    self.soft, self.low_since, self.gone = False, self.gone, None
            dur = t - self.low_since
            if self.soft and self.hard_t and self.drive > 0.6:
                # calm intro over: a drop if the volume clearly jumps up, otherwise just the groove taken broadly:
                # klap.py judges whether it really is the drop
                hit = self._jump(k, 1.1) or dur > 6 and self.tension > 0.3
                if t - self.fail_t < 4 and (t - self.hard_t < 1.2 or t - self.last_kick > 0.7):
                    return  # just heard a single hit: first see whether it stays hard
                if hit and not 0 < t - self.fail_t < 4:  # just rejected and hard anyway: then it is just the groove
                    return self._hit(k, t, max(self.last_kick, t - 0.6), self.tension > 0.4, dur, True)
                self.section, self.low_since, self.calm_t, self.big = "groove", None, t, self.tension > 0.4
            elif self.soft and dur <= 60:
                self._swap(t)
            elif (self.hard_t and t - self.hard_t > 0.6 and dur > 3 and t - self.fail_t >= 4
                    and t - self.last_kick < 0.7):
                # hard, but without a clear bass hit
                return self._hit(k, t, self.hard_t, dur > 3 and self.tension > 0.25, dur, False)
            elif self.hard_t and t - self.hard_t > (1.2 if t - self.fail_t < 4 else 2) and t - self.last_kick < 0.7:
                self.section, self.low_since = "groove", None  # no clear drop, but it really is hard
            elif b[-10:].mean() > 0.6 * ref and t - self.last_kick < 0.25:
                # also after a short silence of one bar the drop falls, if the volume then clearly jumps up
                if dur > 3 or dur > 1.2 and self._jump(k, 1.5):
                    return self._hit(k, t, self.last_kick, dur > 3 and self.tension > 0.25, dur, False)
                self.section, self.low_since = "groove", None
            elif dur > 10 and self._kicking(k, t):
                self.section, self.low_since = "groove", None  # the kick just keeps going: no break or build-up
            elif dur > 40 and not self.climb.on and self.climb.held is None:
                self.section, self.low_since = "groove", None
                self.club *= 0.5
            else:
                self._swap(t)
                self.high0 = min(self.high0, hi)
        elif (self.section == "groove" and self.hard_t and t - self.hard_t < 0.8 and self.rest > 4 * self.period / FPS
                and self._jump(k, 1.12)):
            # the kick kept going softly, so it was not called calm, but now it suddenly hits much harder
            dur, self.rest = self.rest, 0.0
            self.low_since, self.tension, self.calm0 = None, max(self.brain.omen()[5], 0.3), None
            return self._hit(k, t, max(self.last_kick, t - 0.6), self.brain.omen()[4] > 0.4, dur, True)
        elif (self.section == "groove"
                and (self.brain.flash and self.brain.p[0] > 0.46 or self.climb.flash and not self.intro)
                and self.drive < 0.4 and t - self.calm_t > 0.8):
            # something is clearly coming, even though the kick keeps going
            self.section, self.sec_t, self.high0, self.soft, self.low_since = "build", t, hi, True, self.calm_t
            self.tension, self.calm0 = 0.0, None
        elif sm < 0.4 * ref and not (self._kicking(k, t)):
            self.low_since = self.low_since or t
            if t - self.low_since > 1.0:
                self.section, self.sec_t, self.high0, self.soft = "break", t, hi, False
                self.tension, self.calm0 = 0.0, None
        elif (self.section == "groove" and t - self.calm_t > (1.6 if self.brain.sure_calm() else 4)
                and not self._kicking(k, t)):
            # no hard beat for a few seconds: an intro is also a break that is going somewhere
            self.section, self.sec_t, self.high0, self.soft, self.low_since = "break", t, hi, True, self.calm_t
            self.tension, self.calm0 = 0.0, None
        else:
            self.low_since = None
            if self.section == "drop" and t - self.last_drop > 16 * self.period / FPS:
                self.section = "groove"

    def pattern(self, bar):
        """Expected strength per 16th note (16, 4) in bar `bar`, from the same places in the previous eight bars."""
        F, n, per = self.F, len(self.F), self.period / 4
        s0 = self.beat0 - self.beat_no * self.period - (self.count - n)  # frame of slot 0
        hist = 8 * 16
        first = bar * 16 - hist
        c = np.round(s0 + np.arange(first, first + hist) * per).astype(int)
        ok = (c >= 2) & (c < n - 2)
        c = np.clip(c, 2, max(n - 3, 2))
        self.top = np.maximum(np.maximum(percentile(F[-hist * int(per + 1):, 5:9], 97, axis=0),
                0.9994 ** (self.count - self.top_n) * self.top),
                FIRM)
        self.top_n = self.count
        X = np.max([F[c + d, 5:9] for d in (-1, 0, 1, 2)], 0) / (self.top + 0.05)
        w = (ok * np.repeat(0.75 ** np.arange(7, -1, -1), 16)).reshape(8, 16, 1)
        X = np.minimum(X, 1.2).reshape(8, 16, 4)
        same = (X * w).sum(0) / (w.sum(0) + 1e-6)  # same place in the bar
        beat = same.reshape(4, 4, 4).mean(0)  # same place in the beat
        return 0.8 * same + 0.2 * np.tile(beat, (4, 1))

    @property
    def flash(self):
        """May the light flash in this build-up? Not after a false peak, until the real drop."""
        # in an intro a bit more quickly sounds like a climb: then only the glow grows
        sure = self.climb.flash and not self.intro
        return (self.brain.flash or sure) and self.climb.held is None

    @property
    def step(self):
        """Hits per beat in this build-up, for separate flashes or strobes in that same tempo. 0: choose yourself.
        The drum roll does not tell whether it is a build-up: hits often speed up in the middle of a beat too
        (measured: just as often with no drop after it)."""
        if (self.section != "build" or self.style <= 0.5 or self.climb.held is not None
                or max(self.brain.near, self.brain.p[0]) < 0.25):
            return 0
        s = self.roll.step if self.roll.step < 2 or self.roll.up >= 2 else 0
        return s // 2 if self.fast else s  # with very fast music the lamps count double

    def change(self):
        return tonal_change(self.F)

    def beat(self, t):
        """(beat number, phase 0..1) at time t; may lie in the future."""
        x = (t - self.time_of(self.beat0)) / (self.period / FPS)
        return self.beat_no + int(np.floor(x)), float(x % 1)

    def count_at(self, t):
        """(beat number, phase, bpm) the way the lamps count: with very fast music on every kick."""
        b, ph = self.beat(t)
        if self.fast:
            b, ph = 2 * b + (ph >= 0.5), ph * 2 % 1
        return b + self.extra, ph, 60 * FPS / self.period * (1 + self.fast)

    def _double(self, S, p, c):
        """Count double or not. Only when it persists, and the count always moves forward."""
        # live, the judgement about the sound is still cautious
        if 60 * FPS / p > FAST or self.heavy < HEAVY - (0.15 if self.fast else 0.1):
            on, self.fast_n = False, 0
        elif c < 0.3 or len(S) < 5 * FPS:
            return
        else:
            v = twice(S, p)
            step = ((0 if self.drive < 0.5 else 1 if v >= 1 else 0.4 if v > 0.75 else 0 if v > 0.4 else -1)
                    if not self.fast else (-1 if v < 0.4 else 1 if v > 0.75 else 0))
            self.fast_n = max(0, self.fast_n + step) if not self.fast else min(0, self.fast_n + step)
            self.proof += self.fast and v > 0.75
            # once proven, it stays that way in a calmer part
            on = (self.fast_n >= (3 if self.heavy > HEAVY + 0.1 else 8) if not self.fast
                    else self.fast_n > (-60 if self.proof > 8 else -8))
        if on != self.fast:
            t = self.time_of(self.count)
            old = self.count_at(t)[0]
            self.fast, self.fast_n, self.proof, self.shown = on, 0, 0, None
            new = self.count_at(t)[0]
            self.extra += -(-(old - new) // 16) * 16

    def swell(self, t):
        """Expectation for unknown music, 0..1: grows towards the end of every block of 8 beats, and most towards
        that of 16. In dance music about 60% of drops fall on such a boundary. It is never certain, so the light
        does not go dark for it."""
        if self.hard0 is None:
            return 0.5
        b, ph = self.beat(t)
        x = (b + ph - self.hard0 + 1) % 16
        return (x % 8) / 8 * (1.0 if x >= 8 else 0.75)

    def silent(self, now):
        return now - self.last_rx > 1.5 or len(self.F) < 10 or self.F[-FPS:, 0].max() < 8e-4

    def level(self):
        f = self.F[:, 0]
        if self.count // 5 != self.loud_n:  # how loud the song sounds changes slowly
            self.loud_n, self.loud = self.count // 5, float(percentile(f[-20 * FPS:], 95))
        return clamp(f[-10:].mean() / (max(self.loud, 0.8 * self.vref) + 1e-9), 0, 1)
