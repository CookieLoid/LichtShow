"""The calm layer of the show: lamps that glow, swell and drift along with the music. Part of Show (see show.py)."""
import math
from dataclasses import replace

import numpy as np

from lamps import brightest, fade, many
from maths import clamp
from tuning import GENTLE


class Glow:
    """The calm layer of the show: lamps that glow, swell and drift along with the music."""

    def veil(self, cue, n, out, gentle, dt):
        """If the instruments drop out, the room dims: one lamp breathes softly with the voice, the rest almost goes
        out. When the band returns, then in calm music the lamps come back on shortly after each other. In dance
        music only a real gap counts, so rolls and strobes carry on; there it goes dark quickly and the drop hits
        in a dark room."""
        want = (0.0 if cue.section == "stil" or cue.held is not None
                else cue.bare if gentle
                else cue.gap
                if cue.section == "groove" or cue.section == "build" and cue.progress > 0.5
                or cue.section == "drop" and cue.since_drop > 1
                else 0.0)
        # after a real rest the first notes already bring it back
        if gentle and self.before and self.hollow > 0.5 and self.lowest < 0.5 * self.before[1]:
            want *= 1 - clamp((self.heard_level / max(self.before[1], 0.1) - 0.4) / 0.25, 0, 1)
        if want > 0.3 and self.veiled.max() < 0.05:
            self.veil_turn = int(np.argmax(out.max(1)))
        late = (np.arange(n) * 5 + self.veil_turn) % n / max(n, 1)
        tau = np.where(want > self.veiled, 0.3 if gentle else 0.08,
                (0.1 + 0.3 * late) * (1 - 0.6 * self.unhurried(cue.heat)) if gentle
                else 0.03)
        if gentle:  # mode Calm: softer, also when the band returns
            tau = tau * (1 + 1.5 * clamp((0.4 - self.s["intensity"]) / 0.3, 0, 1))
        self.veiled = self.veiled + (want - self.veiled) * (1 - np.exp(-dt / tau))
        if self.veiled.max() < 0.01:
            return out
        down = np.full(n, 0.88 if gentle else 0.94)
        if gentle:  # in slow rock or film music a rest is part of the playing: the room only leans back a little,
            # and grows darker only if it stays quiet
            down -= 0.46 * max(self.unhurried(cue.heat), 0.6 * self.hollow) * clamp(1 - (self.rest - 1.2) / 1.5, 0, 1)
        if gentle or n == 1:
            down[self.veil_turn % n] = min(down[self.veil_turn % n], 0.55 - 0.25 * cue.bloom)
        return out * (1 - down * self.veiled)[:, None]

    def softly(self, cue, s):
        """How soft a flash should be, 0..1. The algorithm picks this from moment to moment: a hard drop and a roll
        hit sharply, a warm groove or a part at half power waves. In every mode below Default the light is softer
        anyway."""
        x = 0.6 * (1 - cue.heat) + 0.35 * (1 - cue.drive) - 0.12
        if cue.section == "drop":
            x *= clamp((cue.since_drop - 6) / 12, 0, 0.6)
        elif cue.section == "build":
            x *= 1 - 0.9 * max(cue.progress, float(cue.flash))
        if cue.t - self.hit_at < 0.6 or cue.riff > 0.5:  # fast hits must remain visible as separate
            x *= 0.2
        x = clamp(x, 0, 0.5) * (1 - 0.7 * self.wild)
        x, own = max(x, 0.3 * clamp((1 - s["intensity"]) / 0.3, 0, 1)), s["softness"]
        # the own slider: in the middle the algorithm chooses alone, left sharper, right softer
        return x * 2 * own if own < 0.5 else x + (1 - x) * (2 * own - 1)

    # --- glow: calm light that flows from lamp to lamp on the beat -------
    def glowing(self, cue, busy):
        """How much glow fits: full when nothing flashes, and gone as soon as the flashes follow closely."""
        want = 0.0 if busy else clamp(1.25 - 1.2 * self.dense, 0, 1)
        # the calmer the genre, the more glow stays between the hits
        want = max(want, 0.5 * (1 - cue.heat))
        # no hit for a moment in a hard part: do not stay black
        if not busy and cue.t - self.last_t > 0.8 and self.dense < 1.3:
            want = max(want, 0.6)
        c = self.s["contrast"]
        return want if c == 1 else want * (2 - c) if c > 1 else max(want, 0.6 * (1 - c))

    @staticmethod
    def softness(heat):
        """0 = dance music, up to 1 = the calmest genres."""
        return 0.4 + 0.6 * (1 - max(heat, 0) / GENTLE) if heat < GENTLE else 0.0

    @staticmethod
    def unhurried(heat):
        """0..1: how much time every swell gets. Slow rock, ambient and film music may be full and warm, but their
        light rises and falls like breathing. Lively pop and rock keep their own pace."""
        return clamp((0.3 - heat) / 0.14, 0, 1)

    def remember(self, cue, dt):
        """A rest in calm music is not a new, quiet part. The light keeps the strength of the music before it for a
        few seconds, so it is back at once when the band goes on instead of having to build up again."""
        self.heard_level = cue.level
        if cue.section == "stil" or self.before is not None and self.before[0] != cue.song:
            self.before, self.rest = None, 9.0
            return cue
        still = cue.gap > 0.3 or cue.level < 0.2  # a voice alone is no rest
        if not still:
            if self.rest > 0.4:
                self.back = 0.0
            self.rest, self.hollow, self.lowest, self.back = 0.0, 0.0, 1.0, self.back + dt
            # measured over a few seconds, so for a while the rest itself still counts in it
            hold = clamp(1 - (self.back - 3) / 2, 0, 1) if self.before else 0.0
            if hold > 0:
                cue = replace(cue, power=max(cue.power, hold * self.before[2]),
                        lift=max(cue.lift, cue.lift + hold * (self.before[3] - cue.lift)))
            now = cue.level, cue.power, cue.lift
            # these are averages, so they already sink just before a rest: remember a rise soon and a fall late
            self.before = cue.song, *(now if self.before is None
                    else (a + min(1.0, dt / (1.5 if b > a else 6)) * (b - a) for a, b in zip(self.before[1:], now)))
            return cue
        self.rest += dt
        self.hollow, self.lowest = max(self.hollow, cue.gap), min(self.lowest, cue.level)
        k = clamp(1 - (self.rest - 4) / 3, 0, 1)
        if self.before is None or k <= 0:
            return cue
        level, power, lift = self.before[1:]
        return replace(cue, level=max(cue.level, k * level), power=max(cue.power, k * power),
                lift=cue.lift + k * (lift - cue.lift))

    def mellow(self, cue, out):
        """Unhurried music is warm, not glaring: above two thirds the light rises only a little further. Only a
        voice or tone that really swells may shine at full."""
        slow = self.unhurried(cue.heat) * (1 - clamp((self.top - 0.3) / 0.4, 0, 1))
        slow *= (1 - 0.5 * self.solo) * (1 - 0.25 * clamp(self.lifted, 0, 1))
        if slow <= 0:
            return out
        light = out.max(1, keepdims=True)
        return out * (1 - 0.68 * slow * np.maximum(light - 0.62, 0) / np.maximum(light, 1e-6))

    def pace(self, cue):
        """The same, for this moment: a drum solo or a part with clearly more power may stand out."""
        return self.unhurried(cue.heat) * (1 - min(1.0, 2 * self.solo)) * (1 - 0.6 * clamp(self.lifted, 0, 1))

    def breathe(self, cue, out, dt):
        """In unhurried music no lamp rises or falls faster than a breath, whichever layer moves it."""
        slow = self.pace(cue)
        if slow <= 0 or self.prev is None or len(self.prev) != len(out):
            return out
        was, now = self.prev.max(1), out.max(1)
        # from this many parts of full brightness per second (lively) to this few (unhurried)
        up, down = 0.45 * (6 / 0.45) ** (1 - slow), 0.36 * (6 / 0.36) ** (1 - slow)
        light = np.clip(now, was - down * dt, was + up * dt)
        hue = np.where(now[:, None] > 1e-3, out, self.prev)
        return hue / np.maximum(hue.max(1, keepdims=True), 1e-6) * light[:, None]

    def calm(self, cue, n, want):
        r, t = self.rng, cue.t
        dt = min(max(t - (self.glow_share_t if self.glow_share_t is not None else t), 0.0), 0.2)
        self.glow_share_t = t
        self.loudness += min(1.0, dt / 0.8) * (cue.level - self.loudness)
        # this control applies to all lamps together: in softer genres you must never see it jump
        slow = 1.5 * (1 - cue.heat)
        self.glow_share += clamp(want - self.glow_share, -dt / (0.15 + slow), dt / (0.3 + slow))
        busy = min(1.0, 0.6 * cue.pace + 0.4 * self.loudness + 0.5 * cue.tension)
        beat = 60 / max(cue.bpm, 40)
        # the light already knows where the song is heading: it gathers for a climax and eases off in time for a calm
        # part
        self.leaning += (min(1.0, dt / 1.5)
                * ((max(cue.lean, 0.35 * cue.lean) if cue.section in ("groove", "break") else 0.0) - self.leaning))
        busy = min(1.0, max(0.0, busy + 0.15 * self.lifted + (0.22 if self.leaning > 0 else 0.12) * self.leaning))
        # calm genre: everything slower and more gradual
        ease = ((1 + 1.3 * self.softness(cue.heat) * (1 - 0.3 * max(0.0, self.lifted))
                + 0.5 * max(0.0, -self.lifted)) / self.s["flow"])
        # beats between two swells
        per = next(k
                for k in (1, 2, 4, 8,
                16) if k * beat >= (0.38 if busy > 0.7 else 0.45 if busy > 0.45 else 0.7) * (0.35 + 0.65 * ease))
        tick = cue.beat // per
        # also move with a new chord
        now = tick != self.glow_tick or cue.change > 0.6 and t - max(self.glow_at) > 0.3 * ease
        if now:
            self.glow_tick = tick
            x = t - self.glow_at
            left = np.where(x < self.glow_rise + self.glow_hold, self.glow_rise + self.glow_hold - x,
                    -(x - self.glow_rise - self.glow_hold))
            # a lamp that would stay on for a long time yet has got stuck
            left = np.where((x < 0) | (left > 30), -99.0, left)
            old = [i for i in range(n) if i not in self.glow_last] or list(range(n))
            # the lamp that has been off longest or is almost done
            i = min(old, key=lambda i: left[i] + r.uniform(0, 0.35))
            lights = self.glow_now(t)
            opts = ([c
                    for c in self.scene.pal if np.abs(c
                    - self.glow_to[i] / max(self.glow_to[i].max(), 1e-6)).max() > 0.1]
                    or list(self.scene.pal))
            lit = [self.glow_to[j] / max(self.glow_to[j].max(), 1e-6) for j in range(n) if j != i and left[j] > 0]
            used = [sum(np.abs(c - q).max() < 0.1 for q in lit) for c in opts]
            opts = [c for c, u in zip(opts, used) if u == min(used)]  # the colour that is least visible now
            # this way on average two thirds of the lamps are lit
            life = max(1.0, 0.72 * n * per * beat)
            up = min((r.uniform(0.45, 0.65) if busy > 0.35 else r.uniform(0.9, 1.3)) * ease, 0.45 * life)
            self.glow_from[i], self.glow_to[i] = lights[i], r.choice(opts) * r.uniform(0.72, 1.0)
            self.glow_at[i], self.glow_rise[i], self.glow_fall[i] = t, up, r.uniform(0.4, 0.6) * (1 if busy > 0.35
                    else 1.6) * ease
            self.glow_hold[i] = max(0.25, (life - up) * r.uniform(0.6, 1.25))
            self.glow_last = (self.glow_last + [i])[-max(1, n // 3):] if n > 1 else []
        deep = ((1 + 0.2 * self.leaning) * (0.72 + 0.28 * min(1.0, 1.3 * self.loudness))
                * (1 if cue.look is None else 0.75 + 0.25 * cue.arc))
        return self.glow_now(t) * self.glow_share * deep

    def stream(self, cue, n, glow):
        """Long, calm run-up: the colour gradient rolls like a wave through the lamps. Slow at first, faster and
        fuller toward the drop, never as a flash. With unknown music it counts how long it has been calm."""
        t, r = cue.t, self.rng
        dt = clamp(t - self.stream_t, 0, 0.1)
        self.stream_t = t
        quiet = cue.section == "break" and not cue.run  # in the real build-up the flashes take over
        self.stream_calm = self.stream_calm + dt if quiet else 0.0
        c = cue.climb if cue.climb is not None else clamp((self.stream_calm - 7) / 35, 0, 0.7)
        # the longer it has been calm and the more points to a drop, the more it rolls
        if cue.climb is None and cue.omen is not None:
            c = min(c, 0.25 + cue.omen) if cue.omen < 0.45 else max(c, min(0.75, 0.9 * cue.omen))
        goal = float(np.clip(c / 0.15, 0, 1) * np.clip((cue.heat - GENTLE) / 0.1, 0, 1)) if quiet else 0.0
        self.stream_level += clamp(goal - self.stream_level, -dt / 0.4, dt / 3)
        if self.stream_level <= 0:
            return glow
        part = cue.beat // 32
        if part != self.stream_part:  # every eight bars the wave can reverse or get wider
            self.stream_part, self.stream_way, self.stream_wide = part, r.choice((-1, 1)), r.choice((0.6, 0.8, 1.0))
        self.stream_speed += min(1.0, dt / 1.2) * (self.stream_way - self.stream_speed)
        self.stream_width += min(1.0, dt / 2.5) * (self.stream_wide - self.stream_width)
        beats = 10 * (1 - c) + 4.5 * c  # one round takes this many beats
        self.stream_place += self.stream_speed * dt * cue.bpm / 60 / beats * self.s["flow"]
        x = np.arange(n) / max(n, 1)
        wave = 0.5 + 0.5 * np.cos(2 * np.pi * (x * self.stream_width - self.stream_place))
        pal = self.pal[:3]
        m = len(pal)
        v = ((x * 0.7 - 0.8 * self.stream_place) % 1) * m
        a, k = v.astype(int) % m, v % 1
        k = (k * k * (3 - 2 * k))[:, None]
        p, q = pal[a], pal[(a + 1) % m]
        p, q = p / np.maximum(p.max(1, keepdims=True), 1e-6), q / np.maximum(q.max(1, keepdims=True), 1e-6)
        mix, white = p * (1 - k) + q * k, p.min(1, keepdims=True) * (1 - k) + q.min(1, keepdims=True) * k
        low, top = mix.min(1, keepdims=True), mix.max(1, keepdims=True)
        # smoothly from colour to colour, and never pale or weaker on the way
        mix = white + (1 - white) * (mix - low) / np.maximum(top - low, 1e-3)
        roll = mix / np.maximum(mix.max(1, keepdims=True), 1e-6) * ((0.16 + 0.84 * wave) * (0.7 + 0.3 * c))[:, None]
        k = 0.85 * self.stream_level * min(1.0, self.s["builds"])
        # colour and brightness separately, so a colour change in the glow never shows as a jump
        mix = glow + k * (roll - glow)
        light = glow.max(1, keepdims=True) * (1 - k) + roll.max(1, keepdims=True) * k
        return mix / np.maximum(mix.max(1, keepdims=True), 1e-6) * light

    def sway(self, cue, n, pal, glow):
        """Calm genre: the more power the music has, the fuller a lamp swells and the more the rest gives way. The
        pace of changing stays calm, also in a chorus: no jump and no build-up like in dance music. Only danceable
        pop that keeps up its power the whole song moves softly with the beat. In a quiet part the glow drops."""
        s, t, r, x, v, z = self.s, cue.t, self.rng, max(0.0, self.lifted), self.lively, self.zesty * self.lively
        tame = clamp((0.4 - s["intensity"]) / 0.3, 0, 1)  # mode Calm: slower and softer on the beat
        g = cue.edge * min(1.0, 1.6 * v)  # the harder the playing, the faster
        beat = 60 / max(cue.bpm, 40)
        # with few lamps each lamp still gets time to fade out
        rest = 1.7 / n
        slow = self.pace(cue)
        per = next(k
                for k in (1, 2, 4, 8,
                16) if k
                * beat >= max(
                (1.05 + 0.5 * tame - 0.25 * x - 0.6 * z - 0.55 * g + 0.9 * (0.55 - self.strength)) * (1 + 0.7 * slow)
                / s["flow"],
                0.4, rest))
        tick = cue.beat // per
        go, self.swell_tick = tick != self.swell_tick, tick
        # stomping rock or pop: brighter and shorter, but still no flash
        brisk = clamp((cue.heat - 0.22) / 0.26, 0, 1) * min(1.0, s["beat"])
        # Calm also breathes with a clear beat
        zi = self.zesty + (0.53 * tame if cue.zest > 0.4 and s["beat"] > 0.3 else 0.0)
        kick = (zi > 0.52 or brisk > 0.03) and v > 0.15 and cue.since_kick < 2.5 * beat
        rest = max(rest, (0.85 * tame) / 0.9)
        if kick:  # danceable or stomping song: every real kick lights another lamp
            # you must see the kick even in a softly mixed song
            v = max(v, 0.85 * self.zesty, min(1.0, 0.55 + 0.4 * brisk))
            if zi > 0.52:
                # not hits between the beats, unless none fell on the beat for a while
                wait = (t - self.swell_last) / beat
                go = (cue.since_kick < 0.12 and t - self.swell_last > 0.9 * rest
                        and (wait > 0.6 and (cue.phase < 0.3 or cue.phase > 0.85) or wait > 1.4))
            else:
                # rap and rock: the kick falls where it likes, and the light follows
                go = cue.since_kick < 0.12 and t - self.swell_last > max(0.42, 0.9 * rest)
        if go:
            self.swell_last = t
            if v > 0.05 and cue.level > 0.12:
                free = [i for i in range(n) if i not in self.swell_lamps] or list(range(n))
                # stomps and claps: two lamps on the backbeat
                both = (2
                        if kick and n > 3 and (brisk > 0.5 or s["beat"] > 1.4 and not tame) and cue.beat % 2
                        and len(free) > 1
                        or not kick and n > 3 and self.strength > 0.72 and not tame
                        else 1)
                c = pal[r.randrange(len(pal))]
                for i in r.sample(free, min(len(free), many(n, both))):
                    self.swell_at[i], self.swell_colour[i], self.swell_power[i] = t, c, r.uniform(0.85, 1.0) * (1
                            - 0.2 * z * (cue.beat % 2) * (1 - brisk))
                    self.swell_lamps = (self.swell_lamps + [i])[-max(1, n // 2):] if n > 1 else []
        a, up = t - self.swell_at, 0.24 - 0.11 * brisk + 0.2 * tame if kick else 0.5 - 0.12 * v - 0.16 * z - 0.16 * g
        # flowing music: longer waves, busily played music: shorter ones
        flow = 1.0 if kick else (1.2 - 0.5 * cue.busy) / s["flow"] ** 0.5
        flow *= 1 + (0.8 if kick else 1.6) * slow
        up = up * flow
        rise, fall = np.clip(a / up, 0,
                1), np.clip(1
                - (a - up - 0.1) / ((1.4 - 0.35 * brisk) * beat * (1 + slow) if kick
                else (1.5 - 0.4 * x - 0.5 * z - 0.55 * g) * flow),
                0, 1)
        env = (np.where(a < up + 0.1, rise * rise * (3 - 2 * rise), fall * fall * (3 - 2 * fall)) * self.swell_power
                * ((0.96 - 0.3 * tame) * min(1.0, 0.5 + 0.5 * s["beat"]) if kick else min(1.0, 0.55 + 0.45 * v))
                * min(1.0, 4 * v)
                * (v > 0.02))
        deep = (0.58 * v + 0.3 * self.strength * cue.air * (1 - v)
                + (0.15 + 0.15 * brisk if kick else 0.1 * x + 0.12 * g)
                + 0.3 * max(0.0, -self.lifted))
        bed = glow * (1 - min(0.96, deep * (0.25 + 0.75 * s["contrast"])))
        k = env[:, None]
        self.swell_now = self.swell_colour * k
        # quiet parts soft, loud ones at full
        light = np.minimum(1.0,
                np.maximum(bed.max(1, keepdims=True), k) * (1.1 - 0.68 * s["contrast"] ** 0.5 * (1 - self.strength)))
        mix = bed * (1 - k) + self.swell_colour * k
        return mix / np.maximum(mix.max(1, keepdims=True), 1e-6) * light

    def drift(self, cue, n, pal, glow):
        """Dreamy music: the light floats along. Two slow waves glide through the room and blend into each other,
        from colour to colour and with enough dark in between. The more powerful the music, the higher and faster
        the waves and the more the swells rise above them, but the whole room is never at full."""
        dt = clamp(cue.t - self.drift_t, 0, 0.1)
        self.drift_t = cue.t
        # stomping pop and rock keeps its own pulse
        hard = clamp((cue.heat - 0.3) / 0.2, 0, 1)
        self.drift_level += min(1.0, dt / 3.0) * (cue.air * (1 - 0.7 * hard) - self.drift_level)
        p = min(1.0, self.strength / 0.8)
        # dreamy but with power: faster, deeper and moving with the beat
        z = p * clamp((cue.heat - 0.1) / 0.12, 0, 1)
        k = 0.9 * self.drift_level
        if k < 0.02:
            return glow
        # every sixteen bars the wave may slowly reverse
        if cue.beat // 64 != self.drift_part:
            self.drift_part, self.drift_way = cue.beat // 64, self.rng.choice((-1, 1))
        self.drift_speed += min(1.0, dt / 2.5) * (self.drift_way - self.drift_speed)
        # one round takes this many seconds
        self.drift_place += self.drift_speed * dt / (11 - 5 * p - 2 * z) * self.s["flow"]
        x, q = np.arange(n) / max(n, 1), self.drift_place
        one, two = (0.5 + 0.5 * np.cos(2 * np.pi * v) for v in (0.9 * x - q, 0.55 * x + 0.62 * q + 0.3))
        wave = (0.74 * one + 0.26 * two) ** (1.6 + 0.7 * z)
        # softly up and down on the beat, no flash
        lift = 0.5 + 0.5 * math.cos(2 * math.pi * ((cue.beat % 2 + cue.phase) / 2 if cue.bpm > 118 else cue.phase))
        wave = np.minimum(1.0, wave * (1 + 0.25 * z)) * (1 - 0.42 * z * (1 - lift) * min(1.0, self.s["beat"]))
        v = ((0.5 * x - 0.35 * q) % 1) * len(pal)
        a, m = v.astype(int) % len(pal), (v % 1)[:, None]
        tint = fade(pal[a], pal[(a + 1) % len(pal)], m * m * (3 - 2 * m))
        tint = tint / np.maximum(tint.max(1, keepdims=True), 1e-6)
        light = 0.04 + 0.06 * p + (0.56 + 0.34 * p) * wave
        out = glow * (1 - k) + tint * (light * k)[:, None]
        return brightest(out, self.swell_now * min(1.0, 0.35 + 0.55 * p + 0.2 * z))

    def follow(self, cue, n, pal, glow, quiet):
        """Dance music without a beat: the lamps play along with the riff or melody. Each note gets its own lamp,
        chosen by pitch and place in the bar: if the riff returns, the pattern returns. The glow underneath gives
        way, so you really see the notes. A note swells quickly and fades out softly: lively, but no strobe."""
        t, r = cue.t, self.rng
        dt = clamp(t - self.note_t, 0, 0.1)
        self.note_t = t
        goal = (cue.tune * clamp((cue.heat - GENTLE) / 0.15, 0, 1)
                if quiet and not cue.dark and cue.gap < 0.5 else 0.0)
        self.note_level += clamp(goal * (1 - 0.35 * self.stream_level) - self.note_level, -dt / 0.4, dt / 1.2)
        if self.note_level <= 0.02:
            return glow
        part = cue.beat // 64
        # a new layout after sixteen bars, so it does not stay the same forever
        if part != self.note_part:
            self.note_part, self.note_lamp = part, {}
        q, beat = cue.note, 60 / max(cue.bpm, 40)
        # a quiet part swells softly and follows only the notes that stand out, a riff at full power hits
        hard = min(1.0, self.strength / 0.55)
        if (q and q[0] != self.note_id and q[1] < 0.25 and self.note_level > 0.15
                and t - self.note_last > 0.16 + 0.3 * (1 - hard) * (1.4 - q[2])):
            self.note_id = q[0]
            place = (int(q[3]), round((cue.beat % 8 + cue.phase - q[1] / beat) * 2) % 16)
            free = [i for i in range(n) if i not in self.note_lamps] or list(range(n))
            i = self.note_lamp.get(place)
            # never the same lamp twice in a row
            if i is None or n > 1 and i == (self.note_lamps or [None])[-1]:
                used = list(self.note_lamp.values())
                i = min(free, key=lambda j: used.count(j) + 0.5 * r.random())
                self.note_lamp[place] = i
            gap = min(1.2, t - self.note_last) if self.note_last > 0 else 0.5
            lamps = ([i]
                    + r.sample([j for j in free if j != i],
                    min(max(0, len(free) - 1), many(n, 1 + (q[2] > 0.85 and n > 4 and gap > 0.3)) - 1)))
            c = pal[int(q[3]) % len(pal)]
            for j in lamps:
                self.note_at[j], self.note_power[j], self.note_colour[j] = t, 0.62 + 0.38 * q[2], c
                self.note_fall[j] = clamp(1.5 * gap, 0.4, 1.3)
                self.note_lamps = (self.note_lamps + [j])[-max(1, n // 2):] if n > 1 else []
            self.note_last = t
        x, up = t - self.note_at, 0.07 + 0.13 * (1 - hard) + 0.05 * (1 - cue.heat)
        env = (np.where(x < up, np.clip(x / up, 0, 1), np.clip(1 - (x - up - 0.05) / self.note_fall, 0, 1) ** 1.6)
                * self.note_power)
        return brightest(glow * (1 - (0.58 + 0.12 * hard) * self.note_level * min(1.0, self.s["contrast"])),
                self.note_colour * (env * (0.62 + 0.38 * hard) * min(1.0, 2 * self.note_level))[:, None])

    def rouse(self, cue, n, pal, glow):
        """Dance music without a full beat can still wake up: the intro grows fuller, or a riff starts to push well
        before the build-up. Then one colour per beat travels through the lamps over a lower glow. It swells and
        fades, so it is never a strobe, and a truly quiet part keeps its calm glow."""
        t, r = cue.t, self.rng
        dt = clamp(t - self.rouse_t, 0, 0.1)
        self.rouse_t = t
        waiting = cue.section == "break" or cue.section == "build" and not cue.flash
        goal = 0.0
        if waiting and not cue.dark and cue.gap < 0.5:
            goal = (clamp((cue.pace - 0.5) / 0.35, 0, 1) * clamp((cue.power - 0.17) / 0.14, 0, 1)
                    * clamp((cue.heat - GENTLE) / 0.15, 0, 1))
        # it takes a moment before a part counts as awake: a single fill is not enough
        self.rouse_level += clamp(goal - self.rouse_level, -dt / 2.5, dt / 2.5)
        level = self.rouse_level * min(1.0, self.s["beat"])
        if level <= 0.02:
            return glow
        if cue.beat != self.rouse_beat:
            self.rouse_beat = cue.beat
            free = [i for i in range(n) if i not in self.rouse_last] or list(range(n))
            # lamps that are coming up anyway take the beat, so the room never jumps on as a whole; the first beat of
            # the bar is a little wider
            rise = glow.max(1) - self.rouse_was
            lamps = sorted(free, key=lambda i: -rise[i] + 0.02 * r.random())[
                    :min(len(free), many(n, 1 + (n > 3 and cue.beat % 4 == 0)))]
            for i in lamps:  # a new colour, on the way up
                self.rouse_at[i], self.rouse_colour[i] = t, pal[(cue.beat // 4 + i) % len(pal)]
            self.rouse_last = (self.rouse_last + lamps)[-max(1, n // 2):] if n > 1 else []
        self.rouse_was += min(1.0, dt / 0.2) * (glow.max(1) - self.rouse_was)
        x, fall = t - self.rouse_at, 1.5 * 60 / max(cue.bpm, 60)
        env = np.where(x < 0.1, np.clip(x / 0.1, 0, 1), np.clip(1 - (x - 0.1) / fall, 0, 1) ** 1.5)
        return brightest(glow * (1 - 0.6 * level * min(1.0, self.s["contrast"])),
                self.rouse_colour * (env * level * (0.7 + 0.3 * min(1.0, 1.6 * cue.power)))[:, None])

    def glow_now(self, t):
        x = t - self.glow_at
        k = np.clip(x / self.glow_rise, 0, 1)
        k = (k * k * (3 - 2 * k))[:, None]
        down = np.clip(1 - (x - self.glow_rise - self.glow_hold) / self.glow_fall, 0, 1)[:, None]
        if self.heat < GENTLE:  # dim, do not go out
            down = 0.15 + 0.85 * down * down * (3 - 2 * down)
        return fade(self.glow_from, self.glow_to, k) * down

    def moments(self, cue, n, pal):
        """Special moments in a calm song. If a voice or melody swells, half of the lamps glow open together, and
        with a very strong onset all of them: slowly and just after each other, so never a flash. In a short drum
        solo each hit gives another lamp a tap."""
        t, r = cue.t, self.rng
        dt = clamp(t - self.moment_t, 0, 0.1)
        self.moment_t = t
        if self.s["intensity"] < 0.25 and cue.drum:  # mode Calm gets no taps
            cue = replace(cue, drum=None)
        want = 1.0 if cue.drum and cue.drum[1] < 0.6 else 0.0
        self.solo += (want - self.solo) * min(1.0, dt / (0.12 if want else 0.6))
        self.top = max(self.top * math.exp(-dt / 0.6), cue.bloom)
        # if it happens often, it is no longer special: then it has to be clearer
        self.often *= math.exp(-dt / 25)
        voice = self.s["voice"]
        if (voice > 0.05 and cue.bloom > min(0.8, 0.35 + 0.2 * self.often) / max(0.6, voice)
                and t - self.bloom_last > 2.8):
            # shortly after each other the other half of the room takes over
            lit = self.bloom_order[:self.bloom_count] if n > 1 else []
            self.bloom_last, self.bloom_count, self.often = t, 0, self.often + 1
            self.bloom_order = sorted(r.sample(range(n), n), key=lambda i: i in lit)
            self.bloom_colour = [pal[r.randrange(len(pal))] for _ in range(n)]
        if t - self.bloom_last < 0.9:  # if it gets even stronger, lamps are added
            # the whole room together is for a rare moment: if it swells again and again, then one half at a time
            for j in range(self.bloom_count,
                    n if self.top > 0.8 and self.zesty < 0.5 and self.often < 1.6 else max(1, (n + 1) // 2)):
                i = self.bloom_order[j]
                self.bloom_at[i], self.bloom_power[i], self.bloom_count = t + 0.09 * (j
                        - self.bloom_count), 0.6 + 0.4 * self.top, j + 1
        a = t - self.bloom_at
        rise, fall = np.clip(a / 0.8, 0, 1), np.clip(1 - (a - 1.0) / 2.2, 0, 1)
        env = (np.where(a < 1.0, rise * rise * (3 - 2 * rise), fall * fall * (3 - 2 * fall)) * self.bloom_power
                * (1 - 0.5 * self.zesty)
                * min(1.0, 0.4 + 0.6 * voice))
        out = np.array(self.bloom_colour) * env[:, None]
        # a lamp never gets two taps shortly after each other
        ready = [i for i in range(n) if t - self.drum_at[i] > 0.4]
        if cue.drum and cue.drum[0] != self.drum_id and cue.drum[1] < 0.2 and ready:
            self.drum_id = cue.drum[0]
            free = [i for i in ready if i not in self.drum_last] or ready
            i, c = r.choice(free), pal[r.randrange(len(pal))]
            for i in [i] + r.sample([j for j in free if j != i], min(len(free), many(n, 1)) - 1):
                self.drum_at[i], self.drum_power[i], self.drum_colour[i] = t, 0.7 + 0.3 * cue.drum[2], c
                self.drum_last = (self.drum_last + [i])[-max(1, n // 2):] if n > 1 else []
        b = t - self.drum_at
        tap = (np.where(b < 0.06, np.clip(b / 0.06, 0, 1), np.clip(1 - (b - 0.18) / 0.5, 0, 1) ** 1.5)
                * self.drum_power)
        return brightest(np.array(self.drum_colour) * tap[:, None], out)
