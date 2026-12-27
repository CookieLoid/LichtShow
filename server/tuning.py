"""The numbers that shape the show, and the Cue: everything the show is told about this moment of the music."""
from dataclasses import dataclass

import numpy as np


# The four modes are positions on one and the same bar. Each mode allows less than the next: Calm glows and breathes
# with the rhythm, Soft clearly swells on the beat but never flashes, Normal flashes without strobes and without
# white, Hard does everything the music asks.
MODES = {"calm": 0.1, "soft": 0.4, "default": 1.0, "high": 1.3}  # fixed positions on the Intensity bar
# Controls of the show. At these values the algorithm does what it thinks is best itself.
TUNE = dict(intensity=1.0, softness=0.5, white=1.0, beat=1.0, flow=1.0, builds=1.0, drops=1.0, contrast=1.0,
        voice=1.0, genre=1.0)


def allowed(heat, intensity, genre=1.0):
    """How full-on the show may be: what suits the song, limited by the chosen mode. `genre` 0: every song gets the
    same full show."""
    heat = heat + (1 - genre) * (1 - heat)
    # High: dance music goes one step higher, calm music gets livelier but still does not flash
    if intensity >= 1:
        x = min(1.0, (intensity - 1) / 0.3)
        return min(1.0, heat + 0.2 * x) if heat >= GENTLE else min(GENTLE - 0.01, heat * (1 + 0.3 * x)) if x else heat
    at = (0.0, 0.1, 0.4, 0.7, 1.0)
    top = float(np.interp(intensity, at, (0.02, 0.12, 0.46, 0.64, 1.0)))
    return min(heat * float(np.interp(intensity, at, (0.3, 0.5, 0.85, 0.95, 1.0))), top * (0.9 + 0.1 * heat))


@dataclass
class Cue:
    t: float = 0.0  # time (s), always keeps running
    club: float = 0.0  # 0 = ambient, 1 = nightclub
    section: str = "groove"     # groove, break, build, drop, stil
    beat: int = 0
    phase: float = 0.0
    bpm: float = 120.0
    level: float = 0.5
    since_kick: float = 9.0
    since_drop: float = 99.0
    to_drop: float | None = None  # only known for songs analysed in advance
    progress: float = 0.0  # 0..1 within the build-up
    # 0..1 how far a long, calm run-up to the drop is; None = unknown, then the show estimates it itself
    climb: float | None = None
    run: float = 0.0  # 0..1 how far the run-up to the drop has progressed, also before anything flashes
    # hits per beat in a build-up: 1 = separate hits, 2 or more = a roll, 0 = neither
    step: int = 0
    flash: bool = True  # enough evidence for a build-up to flash?
    tension: float = 0.0  # tension in the whole song: already grows in a break before the real build-up
    arc: float = 1.0  # the big energy arc of the song, over about four bars
    # after a false peak: for how many beats the show has been holding back for the real drop
    held: float | None = None
    # where it is heading in the coming half minute, -1 (calmer) .. 1 (a climax); closer to 0 for a guess
    lean: float = 0.0
    power: float = 0.7  # how powerful this moment is between the quietest and the loudest of the song, 0..1
    # how good the current build-up is: 0 = a weak run-up, 0.5 = average, 1 = a very big one (see vibe.py)
    good: float = 0.5
    omen: float | None = None  # by ear: how close a drop seems, 0..1
    dark: bool = False  # the music holds its breath, just before the drop
    high: float = 0.0  # high tones (hihats), 0..1
    pulse: bool = True  # is there really a beat to hear?
    drive: float = 1.0  # how hard the beats hit now, 0..1 (club is the style of the song)
    pace: float = 0.0  # how busy the music is apart from the kick: between calm and full throttle
    change: float = 0.0  # how strongly melody or chord just changed, 0..1
    # was there a real build-up before the drop? After a short silence the flashes stay coloured
    big: bool = True
    # fast hit that must be followed: (name, age, weight, time to the next, series)
    hit: tuple | None = None
    boom: tuple | None = None  # single heavy hit in a calm part: (which, age, weight)
    heat: float = 1.0  # how full-on the show may be, by genre: 1 = hard dance music, 0 = film music
    # energy of this part compared with the rest of the song, -1..1 and already weighted; 0 = follow the whole song
    lift: float = 0.0
    force: float = 0.0  # how much power the music has now, 0..1
    zest: float = 0.0  # character: a steady danceable pulse that keeps up its power, 0..1
    busy: float = 0.4           # karakter: vloeiend (0) of veel korte noten (1)
    vim: float = 0.0  # character: how lively the song as a whole is, 0..1
    # solid guitar music: the light may change faster, but still without flashing
    edge: float = 0.0
    wall: float = 0.0  # how full the mids and highs sound, 0..1
    mid: float = 0.0  # a softer beat runs through, 0..1
    # is a heavy, long tone that keeps coming back sounding now? Then the light gives way, 0 or 1
    toll: float = 0.0
    air: float = 0.0  # how dreamy it sounds: long tones and reverb that blend into each other, 0..1
    bare: float = 0.0  # bass and kick have just dropped out and a voice or melody remains, 0..1
    gap: float = 0.0  # everything drops out for a moment, as often just before a drop, 0..1
    # by ear: how far we are in the block of 16 beats, because most drops fall on such a boundary
    swell: float = 0.0
    bloom: float = 0.0  # a voice or melody is swelling now, 0..1
    drum: tuple | None = None  # last hit of a short drum solo: (which, age, weight)
    riff: float = 0.0  # short, clipped lick: in calmer genres it may stand out for a moment
    # last note of riff or melody: (which, age, weight, pitch 0..11, height 0..1)
    note: tuple | None = None
    tune: float = 0.0  # how clearly there are notes to follow, 0..1
    bounce: float = 0.0  # how much this music bounces, as dubstep does, 0..1 (see bounce.py)
    wub: float = 0.0  # how open the growling bass is right now, 0..1
    # dubstep: calm (0), in between (1) or full (2), and seconds since its last drop (see surge.py)
    course: int | None = None
    fell: float = 99.0
    doubt: bool = False  # it is not certain yet that this really is the first drop
    falls: float | None = None  # and seconds until the next one, if the song is known
    # what makes this song special now: (when, kind, age, strength, how special 0..1, how long); see marks.py
    mark: tuple | None = None
    due: float = 0.0  # how special the moment is that comes within two beats, 0..1
    weight: float = 1.0  # how much of the full power of the song this drop brings, 0..1
    song: str = ""  # which song: the story of the lamps starts again for each song
    part: str = ""              # intro, calm, build, drop, groove, outro
    look: int | None = None  # parts with the same number sound the same and get the same look
    nth: int = 0  # how often this part has already come back
    inpart: int = 0  # bars since the start of this part
    left: float | None = None  # beats until the next part, if known
    then: str | None = None  # what that next part is
    pattern: object = None  # function: bar -> (16, 4) strength of kick, low, snare/voice and hihat per 16th note


def basic_pattern():
    """Ordinary 4/4 bar, as long as no notes are known yet."""
    p = np.zeros((16, 4))
    p[::4, 0], p[2::4, 3], p[4::8, 2] = 1, 0.7, 0.8
    return p


def voice_or_bass(P):
    """Does the light follow the voice or the bass here? P: (steps, 4), notes per 16th of a few bars.

    Gives per step (alone, stutter): how strongly something sounds without kick or bass under it, and whether that is
    part of a stutter: at least four of the same hits shortly after each other, with air in between. Only a stutter is
    worth letting go of the bass for."""
    m, b = P[:, 2], np.maximum(P[:, 0], P[:, 1])  # a hihat is not a voice
    # a kick with a click in it is still a kick
    alone = np.clip((m - b - 0.1) / 0.3, 0, 1) * np.clip((0.6 - b) / 0.2, 0, 1) * (m > 0.4)
    # mids and highs together on the beat
    snare = (np.arange(len(P)) % 4 == 0) & (np.minimum(P[:, 2], P[:, 3]) > 0.45)
    stut = np.zeros(len(P), bool)
    for gap in (1, 2, 3):
        for i in range(len(P) - 3 * gap):
            k = i + gap * np.arange(4)
            air = m[k[:-1] + 1] if gap > 1 else np.zeros(1)
            if m[k].min() > 0.6 and np.ptp(m[k]) < 0.35 and air.max() < 0.6 * m[k].min() and alone[k].mean() > 0.4:
                stut[k] = True
    return alone * ~snare, stut


# Which 16th notes deserve a flash. Learned from the flashes of a good light show on three recordings, each time
# tested on the recording left out. Kick, low, mid, high, local peak, hard (drive), loud, energy arc, on the beat,
# hard x attack, hard x beat
CHOOSE_W = np.array([1.67, 0.9, 1.21, 0.87, 0.23, 0.75, 1.03, 0.71, 0.98, -2.63, 2.94])
CHOOSE_C = -5.04
BAND = np.array([0.25, 0.2, 0.4, 0.15])
SMALL = 0.5  # a drop below this weight brings the beat back, but is no reason for strobes
GENTLE = 0.5  # below this energy nothing flashes any more: pop, rock, calm music
CALM_LAG = 0.4  # calm genres: how smoothly each lamp moves (s); short spikes disappear completely this way
HARDER = 1.8  # hard parts may go all out, calm ones stay calm


class Scene:
    """What this part of the song looks like: colours and movement. What flashes is decided by the music."""

    def __init__(self, rng, pal):
        self.bars = rng.choice((8, 8, 16))
        self.move = rng.choices(("random", "buur", "overkant", "spiegel"), (6, 1, 1.5, 1))[0]
        self.duo = rng.uniform(-0.15, 0.25)  # groups slightly smaller or larger than average
        k = min(len(pal), rng.choice((2, 2, 3)))
        self.pal = np.array([pal[0]] + rng.sample([c for c in pal[1:]], k - 1))
        self.mix = rng.uniform(0.0, 0.5)  # how often the lamps of a flash each get their own colour
