"""The hard layer of the show: which lamp flashes when, how long and in which colour. Part of Show (see show.py)."""
import copy

import numpy as np

from lamps import LAMP_HZ, many
from maths import clamp
from tuning import BAND, CHOOSE_C, CHOOSE_W, GENTLE, HARDER, Scene, basic_pattern, voice_or_bass


class Flashes:
    """The hard layer of the show: which lamp flashes when, how long and in which colour."""

    def steer(self, lamps, n, t):
        """Mode High: a flash from the music goes to the lamp whose spot just whooshed past or turned, and otherwise
        to that of the spot moving fastest. Just as many flashes, but you see them move. The first one leads: it
        has an afterglow, the others stay a bit softer."""
        want = (2 * self.pulse_due + np.minimum(1, self.motion.speed[self.spot_of] / 90)
                + np.array([0.15 * self.rng.random() for _ in range(n)]))
        free = sorted((i for i in range(n) if i not in lamps and t - self.flash_at[i] > 0.3), key=lambda i: -want[i])
        out = [free.pop(0) if free and want[free[0]] > want[i] + 0.15 and self.rng.random() < self.wild else i
                for i in lamps]
        if out:
            first = max(out, key=lambda i: want[i])
            if want[first] > 0.45:
                self.lead_at[first] = t
        self.pulse_due[out] = 0
        return out

    # --- fast hits: rolls, fills and stabs ----------------------------
    def strike(self, cue, n, pal, s, room):
        """Follows the music hit by hit. If the hits come faster than the room may flash, the light jumps without a
        gap from lamp to lamp: you see every hit, but the whole does not blink."""
        name, age, w, gap, run = cue.hit
        t, r = cue.t, self.rng
        if run != self.run:
            self.run, self.run_count = run, 0
            self.run_move = r.choice(("random", "random", "loop", "terug", "spiegel", "overkant"))
            self.run_from, self.run_dir = r.randrange(n), r.choice((-1, 1))
        quiet = cue.section == "break" or cue.section in ("groove", "drop") and cue.drive < 0.3
        if cue.heat < 0.55:
            return None  # in calm genres a fast series of hits is no reason to flash
        # by ear every hard rhythm seems like a roll: then the ordinary flashes lead
        limit = quiet or (cue.song[:4] in ("", "live") and cue.section != "build" and not self.rare(cue, "fill"))
        if limit and t - self.fill_t > (2880 - 1920 * self.hard) / cue.bpm:
            self.fill_t = t  # at most four beats of fill per sixteen beats, in softer music per 48
        if limit and t - self.fill_t > 240 / cue.bpm:
            return None  # a fill is fun, but a rhythm that keeps going makes the light too busy
        lit = t < self.hit_end + 0.03
        step = (16 * (cue.beat // 4 - self.bar + 1) + cue.beat % 4 * 4 + int(cue.phase * 4 + 0.5)
                if self.bar is not None else -1)
        if name != self.hit_name and age < 0.1 and 0 <= step < 48 and cue.section != "build" \
                and cue.drive > 0.5 and self.alone[step] > 0.5 and not self.vocal[step // 16]:
            return None  # a lone voice or melody over a hard beat: the bass keeps the lead
        if name != self.hit_name and age < 0.1 and t - self.hit_at > 0.05:
            self.hit_name = name
            early = t - self.last_t < 0.95 / room
            hold = 0 < gap < 0.95 / room  # the next hit comes too soon to go dark first
            free = ([i
                    for i in range(n) if t - self.hit_used[i] > 0.95 / LAMP_HZ and i not in self.hit_lamps] if n > 1
                    else [])
            if early and (not lit or not free):
                # too few lamps: the light just stays on
                self.hit_end = max(self.hit_end, t + gap) if lit and hold else self.hit_end
            else:
                free = free or list(range(n))
                # new flash; within a chain the count, colour and brightness stay the same
                if not (early and lit):
                    near = self.pushing(cue) if cue.section == "build" else 0.0
                    rare = self.rare(cue, "fill")  # a fill this song has only once gets more lamps
                    self.hit_count = many(n, 2 if n > 3 and (near > 0.6 and r.random() < 0.6
                            or w > 0.8 and r.random() < 0.3 or r.random() < rare - 0.2) else 1)
                    white = self.whiter(near) * s["white"] if cue.section == "build" else 0.0
                    c = pal[0] if cue.section == "build" else pal[(self.run_count // 4) % min(2, len(pal))]
                    self.hit_colour = ((c * (1 - white) + white) * (0.6 + 0.4 * max(w, near))
                            * (1 - white + white * self.power(s, near)))
                    self.last_t = t
                i = (self.run_from + self.run_dir * self.run_count) % n
                want = {"loop": i, "terug": abs((self.run_from + self.run_count) % max(1, 2 * n - 2) - (n - 1)),
                        "spiegel": (self.run_count // 2) % n if self.run_count % 2
                            else n - 1 - (self.run_count // 2) % n,
                        "overkant": (self.hit_lamps[0] + n // 2 if self.hit_lamps else i) % n}.get(self.run_move,
                            r.choice(free))
                order = sorted(free, key=lambda q: (abs(q - want), r.random()))
                self.hit_lamps = order[:self.hit_count]
                for q in self.hit_lamps:
                    self.hit_used[q] = t
                self.hit_at, self.hit_end = t, t + (gap + 0.03 if hold else min(0.14, 0.55 * gap) if gap else 0.14)
                self.run_count += 1
        x = max(0.0, t - self.hit_end)
        if x > 60 / cue.bpm:  # nothing to follow for a whole beat already: the ordinary show takes over
            return None
        out = np.zeros((n, 3))
        if x < 0.2:
            out[[i for i in self.hit_lamps if i < n]] = self.hit_colour * (np.exp(-x / 0.03) if x else 1.0)
        return out

    def worth(self, cue):
        """Is a fast hit worth lighting up for here? In a part that holds back only a hit that stands out is."""
        return (cue.section == "build" or self.rare(cue, "fill")
                or cue.hit[2] > 0.95 - 0.9 * self.strength + 0.4 * (1 - self.hard))

    def boom(self, cue, n, pal, out):
        """A heavy hit in the middle of a calm part: a few lamps hit brightly and fade out like the sound itself. The
        rest dips very briefly and then glows on. In a calm style it is a soft swell instead of a hit."""
        key, age, w = cue.boom
        if key != self.boom_k:
            self.boom_k = key
            k = max(1, round(n / 3)) if n > 3 else 1
            free = [i for i in range(n) if i not in self.boom_l] or list(range(n))
            glow = out.max(1)  # on a lamp that already glows brightly you do not see the hit: take the darkest
            self.boom_l = sorted(free, key=lambda i: glow[i] + 0.25 * self.rng.random())[:k]
            self.boom_c = (self.boom_c + 1) % min(2, len(pal))
        soft = clamp((0.5 - cue.club) / 0.3, 0, 1)
        on, stay = 0.18 * soft, 0.12 + 0.1 * soft
        x = (age / on if age < on
                else 1.0 if age < on + stay else float(np.exp(-(age - on - stay) / (0.3 + 0.3 * soft))))
        out = out * (1 - 0.55 * x * (1 - soft))
        c = pal[self.boom_c]
        lamps = [i for i in self.boom_l if i < n]
        out[lamps] = np.maximum(out[lamps],
                c / max(c.max(), 1e-3) * x * min(1.0, 0.65 + 0.35 * w) * (1 - 0.35 * soft))
        return out

    def accent(self, cue, n, pal):
        """Calm music: where it focuses for a moment (another chord, a voice or tone that swells) a lamp slowly gets
        brighter and fades again. With more tension this goes faster and stronger."""
        r, t = self.rng, cue.t
        if self.level_watch is None or t - self.level_watch[2] > 1:
            self.level_watch = [cue.level, cue.level, t]
        fast, slow, was = self.level_watch
        dt = max(0.0, t - was)
        fast, slow = fast + min(1, dt / 0.25) * (cue.level - fast), slow + min(1, dt / 4) * (cue.level - slow)
        self.level_watch = [fast, slow, t]
        swell = fast / (slow + 0.03) - 1
        power = clamp(max((cue.change - 0.4) / 0.5, swell / 0.6), 0, 1)
        push = (max(cue.tension if cue.section in ("break", "build") else 0.0, cue.pace)
                * (1 - 0.8 * self.softness(cue.heat)))
        if power > 0.25 and t - self.accent_last > 1.8 - 1.2 * push and cue.section != "drop" and not cue.dark:
            self.accent_last = t
            free = ([i for i in range(n) if t - self.accent_at[i] > self.accent_rise[i] + self.accent_fall[i]]
                    or list(range(n)))
            c = pal[r.randrange(min(2, len(pal)))]
            for i in r.sample(free, min(len(free), many(n, 1 + (n > 3 and power > 0.65)))):
                self.accent_at[i], self.accent_power[i], self.accent_colour[i] = t, 0.8 + 0.2 * power, c
                c = pal[r.randrange(len(pal))] * 0.85  # a second lamp follows in its own colour
                self.accent_rise[i], self.accent_fall[i] = 0.7 - 0.5 * push, 2.6 - 1.7 * push
        x = t - self.accent_at
        up, down = np.clip(x / self.accent_rise, 0, 1), np.clip(1 - (x - self.accent_rise) / self.accent_fall, 0, 1)
        env = np.where(x < self.accent_rise, up * up * (3 - 2 * up), down * down)
        return self.accent_colour * np.minimum(self.accent_power * env, 1)[:, None]

    # --- flashes: the music picks which notes ------------------------------
    def new_scene(self, cue, pal):
        """A new part of the song gets a new look. If the same part returns, usually the look does too."""
        r, part = self.rng, (cue.look, (cue.beat // 4 - self.first) // 8 % 3)
        known = self.looks.get(part) if cue.look is not None else None
        if known is not None and r.random() < 0.8:
            self.scene = copy.copy(known)
            self.scene.duo = min(0.4, known.duo + 0.1)  # one step further each time
            self.scene.pal = np.array([pal[i % len(pal)] for i in range(len(known.pal))])
        else:
            self.scene = Scene(r, pal)
            self.looks[part] = self.scene
        self.scene_end = cue.beat // 4 + self.scene.bars
        self.scene_key = self.pal_key

    def pick(self, n, k, move):
        """Picks k lamps, preferably not the same as just before."""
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
        # many lamps: a clear shape instead of separate dots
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
        """Reads the notes of the previous, this and the next bar: per 16th the part of the score that depends on the
        sound."""
        P = np.zeros((48, 4))
        plain = basic_pattern() * (0.35 + 0.65 * cue.drive)  # notes unknown: as hard as it sounds now
        for k in range(3):
            try:
                P[16 * k:16 * k + 16] = np.asarray(cue.pattern(bar + k - 1), float) if cue.pattern else plain
            except (IndexError, ValueError):
                pass  # nothing sounds before the start or after the end
        P = np.nan_to_num(P)
        som = P @ BAND
        near = np.maximum(np.r_[0, som[:-1]], np.r_[som[1:], 0])
        tel = (np.arange(48) % 4 == 0).astype(float)
        w = CHOOSE_W
        base = P @ w[:4] + w[4] * (som >= near) + w[8] * tel + CHOOSE_C
        self.alone, stut = voice_or_bass(P)
        self.vocal = [stut[max(0, 16 * k - 4):16 * k + 20].sum() >= 4 for k in range(3)]  # per bar: voice or bass
        return base, w[9] * som + w[10] * tel, som, np.array([self.rng.gauss(0, 0.25) for _ in range(48)])

    def scores(self, cue, s):
        """How much each 16th wants a flash, given how hard and loud it is now. Above zero it flashes."""
        base, hard, _, luck = self.notes
        w = CHOOSE_W
        # a soft part without a hard beat gets a brake: there the glow moves, flashes are for real hits
        full = clamp((self.loudness - 0.6) / 0.2, 0, 1)
        drive = cue.drive
        z = base + hard * drive + (w[5] + HARDER) * drive + w[6] * self.loudness + w[7] * cue.arc + luck
        # more or less emphasis on the beat itself
        z = z + 0.9 * (s["beat"] - 1) * (np.arange(48) % 4 == 0) + 0.5 * self.wild
        # the bass leads, unless the voice stutters
        z = z - np.where(np.repeat(self.vocal, 16), -0.4, 3.5) * self.alone * drive
        # calm genre: only real hits
        soft = ((1 - (1 - s["genre"]) ** 0.5) * clamp((0.4 - cue.club) / 0.4, 0, 1) if s["genre"] < 1
                else clamp((0.4 - cue.club) / 0.4, 0, 1))
        if not cue.pulse or cue.section == "build" and not cue.flash:
            return np.full(48, -9.0)  # without an audible beat or without evidence for a build-up: no flashes
        return self.sparse(z - 0.5 - 0.8 * (cue.section == "break") - 1.6 * (1 - s["energy"]) ** 1.5 - 5 * soft
                - 1.2 * (1 - full) * (1 - drive),
                cue)

    def sparse(self, z, cue):
        """Calmer genres flash on fewer hits: per bar only the strongest remain, preferably on the beat. How many
        depends on the genre and the time, not on the tempo: a ballad counted twice as fast must not get twice as
        busy."""
        out, step = np.full(48, -9.0), np.arange(16)
        # you follow a lick note by note
        side = np.where(step % 4 == 0, 0.0, np.where(step % 2 == 0, 1.2, 2.4)) * (1 - 0.8 * cue.riff)
        room = (1.2 * cue.riff * 240 / cue.bpm if cue.heat < GENTLE
                else (0.55 * min(1.0, cue.heat / 0.1) + 2.6 * cue.heat ** 2.2) * 240 / cue.bpm)
        # hard music hits often, but every hit is chosen: more at full power, and hardly any where the song holds back
        if cue.heat > 0.7:
            full = clamp((self.strength - 0.4) / 0.35, 0, 1)
            most = 0.3 + full * (0.4 + 1.9 * self.hard * cue.drive + (0.4 + 0.6 * self.hard) * (cue.section == "drop"))
            most += 1.5 * self.hard * any(self.vocal)  # a voice that stutters is what everyone hears then
            room = min(room, most * (0.5 + 0.5 * self.s["energy"] / 0.5 if self.s["energy"] < 0.5 else 1)
                    * 240 / cue.bpm / 1.7)
        for b in range(3):
            q = z[16 * b:16 * b + 16]
            keep = np.argsort(side - q)[:int(room + self.luck[b])]
            out[16 * b + keep] = q[keep]
        return out

    def flashes(self, cue, n, pal, s, room, busy, white=0.0):
        """Flashes on the chosen notes. The time to the next flash sets the shape: close together short, far apart
        long."""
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
            # strobe window after the drop: first on every beat, then on half and finally on quarter beats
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
                # the setting `white`: which part of these strobes is white, the others take a colour of the scene
                # and toward the end of the window more and more of them, so the white flows over into the show
                share = s["white"] * clamp(1.7 - 1.3 * white, 0.4, 1)
                pure = flash_white and (share >= 1 or r.random() < share)
                hold, tail = ((0.12, 0.04) if flash_white
                        else (0.13, 0.09) if gap < 0.42 else (0.18, 0.17) if gap < 0.9 else (0.25, 0.32))
                hold = min(hold, 0.6 * gap)
                share = 0.33
                if flash_white:
                    duo = n > 3 and r.random() < (0.85 if white < 0.5 else 0.4)
                    # the first bars hit hardest
                    k, amp = many(n, 1 + duo), self.power(s, 1 - 0.6 * white) if pure else 1.0
                else:
                    share = {"auto": 0.33, "1": 0.0, "25": 0.33, "50": 0.55, "100": 1.0}[s["size"]]
                    k = int(
                            np.clip(share * n + self.scene.duo - 2.2 * min(1 - cue.heat, 0.25) * (n > 3)
                            + r.gauss(0, 0.55 if n > 3 else 0.3) + (0.35 if z[q] > 2 else 0) + 0.5,
                            1, max(1, n - 1 if share < 1 else n)))
                    k = min(k, max(1, (n + 1) // 2)) if share < 0.5 else k
                    amp = 0.65 if z[q] < 0.6 and step % 4 and r.random() < 0.5 else 1.0
                rise = 0.02
                # softer genre: the flash becomes a warm pulse, unless something really hits
                if not flash_white:
                    som = self.notes[2]
                    heavy = clamp((som[q] / max(som[16:32].max(), 0.3) - 0.55) / 0.35, 0, 1)
                    # the more danceable, the more punch the heaviest hits keep
                    soft = (1 - cue.heat) * (1 - 0.6 * heavy * min(1.0, cue.heat / 0.45))
                    amp, tail, rise = amp * (1 - 0.45 * soft), tail + 0.35 * soft, 0.02 + 0.16 * soft
                lamps = self.pick(n, k, self.scene.move)
                if self.wild and (self.pulse_due.any() or self.motion.speed.max() > 25):
                    lamps = self.steer(lamps, n, t)
                if cue.heat < GENTLE:  # the darkest lamps light up softly, the rest does not change
                    amp, hold, tail, rise = 0.9, 0.9, 1.1, 0.7
                    light, rest = self.glow_now(t).max(1), t - self.glow_at
                    free = [i
                            for i in range(n) if t - self.flash_at[i] > 2.5
                            and (rest[i] > self.glow_rise[i] + self.glow_hold[i] + self.glow_fall[i]
                            or self.glow_rise[i] < rest[i] < self.glow_rise[i] + self.glow_hold[i])]
                    # never a lamp that is already changing
                    lamps = sorted(free, key=lambda i: light[i] + r.uniform(0, 0.25))[:many(n, 1)]
                if flash_white:
                    self.flash_at[self.flash_is_white] = -99
                still = [i
                        for i in range(n) if t - self.flash_at[i] < self.flash_hold[i] + self.flash_tail[i]
                        and i not in lamps]
                # the previous lamps make way: never the whole room at once
                if cue.heat >= GENTLE and share < 1 and len(still) + k > max(1, (n + 1) // 2):
                    self.flash_hold[still] = np.minimum(self.flash_hold[still], t - self.flash_at[still])
                    self.flash_tail[still] = 0.04
                own = r.random() < self.scene.mix
                c = pal[0] if not len(self.scene.pal) else r.choice(self.scene.pal)
                for i in lamps:
                    col = np.ones(3) if pure else r.choice(self.scene.pal) if own else c
                    self.flash_colour[i], self.flash_at[i], self.flash_hold[i] = col * amp, t, hold
                    self.flash_tail[i] = tail if s["strobe"] else max(tail, 0.4)
                    self.flash_is_white[i], self.flash_rise[i] = flash_white, rise
                if flash_white and not duo and n > 2 and s["size"] != "1" and r.random() < 0.75:
                    rest = [i for i in range(n) if i not in lamps and t - self.flash_at[i] > self.flash_hold[i]]
                    # one coloured lamp extra: fuller, but not whiter
                    for i in r.sample(rest, min(len(rest), max(1, round(n / 6)))):
                        self.flash_colour[i], self.flash_at[i], self.flash_hold[i], self.flash_tail[i] = r.choice(
                                self.scene.pal), t, min(
                                0.13,
                                0.7 * gap), 0.09
                        self.flash_is_white[i] = False
                self.last_t = t
                self.times.append(t)
        elif (not busy and not cue.pulse and cue.since_kick < 0.05 and cue.club > 0.3 and cue.drive > 0.5
                and t - self.last_t > 0.25):
            # unexpected hit without a beat
            self.fire(self.pick(n, many(n, 1), "random"), r.choice(self.scene.pal), t, 0.18, 0.17)
        return self.shine(t, s)

    def shine(self, t, s):
        """The light of the flashes that are going on now."""
        x = t - self.flash_at
        env = np.clip(1 - (x - self.flash_hold) / self.flash_tail, 0, 1) * (x >= 0)
        env = env * np.where(self.flash_rise > 0.03, np.clip(x / self.flash_rise, 0, 1), 1)
        if not s["strobe"]:  # without strobes a lamp swells instead of flashing
            env = env * np.clip(x / 0.12, 0, 1)
        return self.flash_colour * env[:, None]

    def fire(self, lamps, colour, t, dur, tail):
        for i in lamps:
            self.flash_colour[i], self.flash_at[i], self.flash_hold[i], self.flash_tail[i] = colour, t, dur, tail
            self.flash_is_white[i] = np.min(colour) > 0.9 * np.max(colour)
        self.last_t = t
