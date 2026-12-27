import colorsys
import os
import sys
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
import analysis
import features
import hearing
import structure
from tuning import TUNE
from show import Show
from tuning import Cue
from synth import SR, ambient, room, techno

SET = dict(palette="auto", custom=[], saturation=1.0, panic=False,
           strobe=True, white=1.0, energy=0.8, size="auto", bright=[0.05, 1.0])


def feats(x):
    return features.Extractor().feed(x)


def run_live(x, probe=None):
    lv, chunk = hearing.Live(), 441
    for i in range(0, len(x) - chunk, chunk):
        now = 100 + (i + chunk) / SR
        lv.push(x[i:i + chunk], now)
        if probe:
            probe(lv, now - 100)
    return lv


class Analyse(unittest.TestCase):
    def test_techno_offline(self):
        for bpm in (124, 130, 140):
            x, drop = techno(bpm)
            r = analysis.analyse_track(feats(x))
            print(f"offline {bpm}: bpm={r['bpm']:.2f} club={r['club']:.2f} drops={r['drops']} echt={drop:.2f}")
            self.assertAlmostEqual(r["bpm"], bpm, delta=0.5)
            self.assertGreater(r["club"], 0.6)
            self.assertEqual(len(r["drops"]), 1)
            self.assertAlmostEqual(r["drops"][0], drop, delta=0.06)

    def test_ambient_offline(self):
        r = analysis.analyse_track(feats(ambient()))
        print("ambient club", r["club"])
        self.assertLess(r["club"], 0.2)
        self.assertEqual(r["drops"], [])

    def test_tempo_snel_op_de_pagina(self):
        """A new song: the old tempo disappears at once and the new one is there within 6 seconds, without a wrong
        number first. Seeking keeps it."""
        F = [features.Extractor().feed(techno(b)[0]) for b in (128, 150)]
        lv, uit = hearing.Live(), []
        lv.ex = type("R", (), {"feed": lambda self, x: x})()
        X = np.concatenate([F[0][500:1500], F[1][500:1250]])
        for i in range(0, len(X), 5):
            lv.push(X[i:i + 5], 100 + (i + 5) / features.FPS)
            if i == 1000:
                self.assertEqual(lv.bpm(), 128)
                lv.fresh()
                self.assertEqual(lv.bpm(), 128)
                lv.fresh(new=True)
                self.assertIsNone(lv.bpm())
            if i > 1000:
                uit.append(((i - 1000) / features.FPS, lv.bpm()))
        self.assertLess(next(t for t, b in uit if b), 6)
        self.assertEqual({b for _, b in uit if b}, {150})

    def test_heel_snel(self):
        """Hardcore at 200 bpm is not called 100: an equally heavy kick also hits between the beats. A bass line in
        eighth notes at 100 bpm does not count double."""
        def maak(bpm, kick, bas, sec=60):
            F, p = np.zeros((sec * features.FPS, features.NF), np.float32), 3000 / bpm
            rng = np.random.default_rng(3)
            F[:, 0], F[:, 1:9] = 0.12, 0.01 * rng.random((len(F), 8))
            for q, zwaar, stap in ((kick, 1.0, 1.0), (bas, 0.25, 0.5)):
                for t in np.arange(0, len(F) - 12, p * stap) if q else ():
                    i = int(t)
                    F[i:i + 10, 1] += zwaar * 0.4 * np.exp(-np.arange(10) / 4)
                    F[i, 5:7] += zwaar
            return F
        for F, snel, wil in ((maak(200, 1, 0), True, 200), (maak(100, 1, 1), False, 100),
                (maak(150, 1, 0), False, 150)):
            a = analysis.analyse_track(F)
            self.assertEqual((a["fast"], round(a["bpm"] * (1 + a["fast"]))), (snel, wil))
            lv = hearing.Live()
            lv.ex = type("R", (), dict(feed=lambda self, x: x))()
            last, n = None, 0
            for i in range(0, 30 * features.FPS, 5):
                lv.push(F[i:i + 5], 1000 + (i + 5) / features.FPS)
                b, ph, bpm = lv.count_at(1000 + (i + 5) / features.FPS)
                if i > 20 * features.FPS:
                    n += b - last
                last = b
            self.assertEqual((lv.fast, round(bpm)), (snel, wil))
            # this many beats pass in the last ten seconds
            self.assertAlmostEqual(n, 10 * wil / 60, delta=2)

    def test_praten_heeft_geen_tempo(self):
        deel = []
        for seed in range(4):
            r, lv, uit = np.random.default_rng(seed), hearing.Live(), []
            x, i = np.zeros(features.SR * 20, np.float32), 0
            while i < len(x) - features.SR:  # separate syllables, each a different length
                n = int(features.SR * r.uniform(0.08, 0.3))
                x[i:i + n] = (0.2 * np.hanning(n)
                        * np.sin(2 * np.pi * r.uniform(110, 260) * np.arange(n) / features.SR)
                        + 0.02 * r.standard_normal(n))
                i += n + int(features.SR * r.uniform(0.02, 0.5))
            run_live(x, lambda lv, t: uit.append(lv.bpm() is not None))
            deel.append(np.mean(uit))
        self.assertLess(np.mean(deel), 0.25)

    def test_live(self):
        for naam, f in (("pc", lambda x: x), ("mic", room)):
            x, drop = techno(130)
            seen, errs = [], []

            def probe(lv, t):
                if not seen and t > drop - 2 and lv.section in ("drop", "groove") and lv.drive >= 0.6:
                    # the brain does not always recognise synthetic music as a drop, but the light does go fully on
                    seen.append((t, lv.last_drop - 100))
                if 12 < t < 28:
                    ph = lv.beat(t + 100)[1]
                    want = (t / (60 / 130)) % 1
                    errs.append(((ph - want + 0.5) % 1 - 0.5) * 60 / 130)
            lv = run_live(f(x), probe)
            print(f"live {naam}: bpm={3000 / lv.period:.2f} club={lv.club:.2f} drop gezien={seen} echt={drop:.2f} "
                  f"beatfout mediaan={np.median(errs) * 1000:.0f}ms p95={np.percentile(np.abs(errs), 95) * 1000:.0f}ms")
            self.assertAlmostEqual(3000 / lv.period, 130, delta=1)
            self.assertGreater(lv.club, 0.55)
            self.assertTrue(seen)
            # synthetic music through a room looks like nothing the brain knows, so it may be later there;
            # testhulp/lat_kamer.py measures real songs
            self.assertLess(abs(seen[0][0] - drop), 1.6 if naam == "pc" else 4.5)
            self.assertLess(np.percentile(np.abs(errs), 95), 0.07)

    def test_geen_beat_in_praten(self):
        """Speech-like sound (separate bursts of noise and tones) must not give a beat; techno must."""
        rng, x = np.random.default_rng(3), np.zeros(SR * 40, np.float32)
        i = 0
        while i < len(x) - SR:
            n = int(SR * rng.uniform(0.06, 0.3))
            t = np.arange(n) / SR
            x[i:i + n] = (0.2 * np.hanning(n)
                    * (np.sin(2 * np.pi * rng.uniform(110, 240) * t) + 0.5 * rng.normal(size=n)))
            i += n + int(SR * rng.uniform(0.02, 0.5))
        lv = run_live(x)
        print("praten: beat", lv.pulse, "helderheid", round(lv.clar, 2), "club", round(lv.club, 2))
        self.assertFalse(lv.pulse)
        self.assertTrue(run_live(techno(130)[0][:SR * 30]).pulse)

    def test_speakervertraging(self):
        """PC sound versus the same music through a speaker in the room: echo, noise and little bass."""
        x, rng = techno(130)[0][SR * 5:SR * 25], np.random.default_rng(1)
        for d in (0.0, 0.18, 0.43, 0.97):
            y = np.concatenate([np.zeros(int(d * SR)), x])[:len(x)]
            y = (0.3
                    * (y + 0.4 * np.concatenate([np.zeros(900), y])[:len(x)]
                    - 0.6 * np.convolve(y, np.ones(120) / 120, "same")))
            y = (y + 0.01 * rng.standard_normal(len(y))).astype(np.float32)
            m, sure = hearing.speaker_delay(run_live(x), run_live(y), 100 + len(x) / SR, 18)
            print("speaker", d, "gemeten", round(m, 3), "zekerheid", round(sure, 2))
            if sure > 1.12:  # when in doubt the app sets nothing
                self.assertLess(abs(m - d), 0.04)

    def test_drive(self):
        """A calm part in the middle of techno turns calm at once, and the beat after it is hard again at once (live
        and in advance)."""
        x = techno(130)[0][:SR * 60].copy()
        t = np.arange(SR * 12) / SR
        x[SR * 14:SR * 26] = 0.12 * np.sin(2 * np.pi * 220 * t) * (1 + 0.2 * np.sin(2 * np.pi * 0.3 * t))
        x[SR * 26:SR * 40] = techno(130)[0][:SR * 14]
        d, live = structure.drive_curve(feats(x)), []
        run_live(x, lambda lv, tt: live.append((tt, lv.drive)))
        live = np.array(live)
        at = lambda a, b: np.median(live[(live[:, 0] > a) & (live[:, 0] < b), 1])
        print("drive vooraf",
                [round(float(np.median(d[a * 10:b * 10])), 2) for a, b in ((8, 13), (16, 25), (28, 38))],
              "live", [round(at(*q), 2) for q in ((8, 13), (16, 25), (28, 38))])
        self.assertGreater(np.median(d[80:130]), 0.55)
        self.assertLess(np.median(d[160:250]), 0.35)
        self.assertGreater(np.median(d[280:380]), 0.55)
        self.assertGreater(at(8, 13), 0.55)
        self.assertLess(at(16, 25), 0.35)
        self.assertGreater(at(27.5, 38), 0.55)

    def test_live_ambient(self):
        self.assertLess(run_live(ambient()).club, 0.2)

    def test_align(self):
        x, _ = techno(130, seed=2)
        S = feats(x)
        other = feats(techno(130, seed=9)[0])
        for start in (10.0, 31.0, 55.0):
            y = room(x)[int(start * SR):int((start + 10) * SR)]
            L = feats(y)[20:]
            k, sc, second = analysis.align(L, S)
            ko, so, _ = analysis.align(L, other)
            print(
                    f"align {start}: fout={(k / 50 - start - 0.4) * 1000:.0f}ms score={sc:.2f} tweede={second:.2f} ander={so:.2f}")
            self.assertAlmostEqual(k / 50, start + 0.4, delta=0.05)
            self.assertGreater(sc, so + 0.1)


class Tel(unittest.TestCase):
    """The beat lies on the click of the kick, equally tight over the whole song."""

    @staticmethod
    def kick(bpm, laat, sec=60, start=0.31, seed=2):
        """Features of a song whose bass swells `laat` seconds after the click of the kick, as in hardstyle."""
        r, n = np.random.default_rng(seed), sec * 50
        F = np.zeros((n, 21), np.float32)
        F[:, 0], F[:, 1:5], F[:, 5:9] = 0.5, 0.4, 0.02 * r.random((n, 4))
        tel = np.arange(start, sec - 1, 60 / bpm)
        for t in tel:
            for b, kracht, d in ((2, 0.8, 0), (1, 0.5, 0), (3, 0.5, 0), (0, 0.7, laat)):
                x = (t + d) * 50
                k = int(x)
                F[k, 5 + b] += kracht * (1 - x % 1)
                F[k + 1, 5 + b] += kracht * (x % 1)
            k = int((t + 30 / bpm) * 50)
            F[k, 8] += 0.4
        return F, tel

    def test_tel_op_de_klik(self):
        for bpm, laat in ((128, 0.0), (150, 0.05), (174, 0.0), (155, 0.06)):
            F, tel = self.kick(bpm, laat)
            a = analysis.analyse_track(F)
            b = np.array(a["beats"])
            b = b[(b > 5) & (b < 55)]
            af = np.array([b[np.abs(b - t).argmin()] - t for t in tel if 6 < t < 54])
            print("tel", bpm, "bas", laat, "s later: afwijking", af.mean().round(3), "spreiding", af.std().round(3))
            self.assertAlmostEqual(a["bpm"], bpm, delta=0.5)
            self.assertLess(abs(af).max(), 0.045)


    def test_stille_tik_is_geen_klap(self):
        """By ear: in a silent start there has been nothing louder yet, but a soft tick must not count as a hard hit.
        """
        class Door:
            def feed(self, r):
                return r
        top = {}
        for naam, k in (("stil", 0.2), ("hard", 1.0)):
            F, _ = self.kick(150, 0.0, sec=30)
            F[:, 0] *= k
            F[:, 5:9] *= k
            lv = hearing.Live()
            lv.ex = Door()
            for i in range(0, len(F), 5):
                lv.push(F[i:i + 5], 1000 + (i + 5) / 50)
            now = 1000 + len(F) / 50
            top[naam] = lv.pattern(lv.beat(now)[0] // 4).max()
        print("sterkste slag stil %.2f, hard %.2f" % (top["stil"], top["hard"]))
        self.assertLess(top["stil"], 0.55)
        self.assertGreater(top["hard"], 0.8)


class ZwareKlap(unittest.TestCase):
    """A single heavy kick in the middle of a calm part must be visible, without the calm part starting to flicker."""

    def muziek(self):
        import features
        rng = np.random.default_rng(3)
        F = np.zeros((3000, features.NF), np.float32)
        F[:, 0], F[:, 3:5], F[:, 9:] = 0.05, 0.3, 0.3
        F[:, 1:3] = 0.1
        F[:, 5:9] = 0.05 + 0.05 * rng.random((3000, 4))
        for i in range(0, 1000, 20):  # first a hard part
            F[i, 5:7] = 0.5
            F[i:i + 12, 1:3] = 0.8
        for i in (1500, 1800, 2100, 2400):  # and then a heavy hit every six seconds
            F[i, 5:7] = 0.6
            F[i:i + 15, 1:3] = 0.8
        F[1650, 5:7], F[1650:1665, 1:3] = 0.3, 0.3  # an ordinary little sound
        return F, np.r_[np.ones(200), np.zeros(400)]

    def test_gevonden(self):
        import structure
        import hearing
        F, drive = self.muziek()
        self.assertEqual([round(t) for t, _ in structure.booms(F, drive, 0.4)], [30, 36, 42, 48])
        live, got = hearing.Live(), []
        live.base = 0.0
        for i in range(len(F)):
            live._add(F[i:i + 1])
            live._frame(i, len(live.F) - 1)
            if i > 1100 and live.boom and live.boom[0] not in got:
                got.append(live.boom[0])
        self.assertEqual([round(t) for t in got if t > 22], [30, 36, 42, 48])

    def test_ritme_is_geen_losse_klap(self):
        import structure
        F, drive = self.muziek()
        for i in range(1100, 3000, 70):  # every 1.4 s: that is a rhythm
            F[i, 5:7] = 0.6
            F[i:i + 10, 1:3] = 0.8
        t = [t for t, _ in structure.booms(F, drive, 0.4)]
        self.assertTrue(all(b - a > 6.3 for a, b in zip(t, t[4:])))

    def test_lampen(self):
        from show import Show
        from tuning import Cue
        for stand, n, hoogstens in ((1.0, 6, 2), (1.0, 3, 1), (1.0, 10, 3), (0.1, 6, 0)):
            sh, felst, vorige = Show(1), [], None
            for i in range(400):
                t = i / 50
                b = divmod(t, 0.4)
                boom = (1, t - 4.0, 1.0) if 4 <= t < 6 else None
                o = sh.render(Cue(t=t, club=0.9, section="break", drive=0.1, beat=int(b[0]), phase=b[1] / 0.4,
                        bpm=150, boom=boom, since_kick=9),
                        n, dict(SET, intensity=stand)).max(
                        1)
                if vorige is not None and 4 <= t < 4.06:
                    felst.append((o - vorige > 0.25).sum())
                    vorige = np.minimum(vorige, o)
                elif t < 4:
                    vorige = o
            self.assertLessEqual(max(felst), hoogstens)
            self.assertEqual(max(felst) > 0, hoogstens > 0, (stand, n))


class EigenKleur(unittest.TestCase):
    def test_hoes_zonder_groen(self):
        """A small dark green corner on a blue-red cover must not give bright green lamps."""
        import io
        from PIL import Image
        from spotify import art_palette
        im = Image.new("RGB", (96, 96), (40, 40, 44))
        im.paste((30, 100, 165), (0, 0, 96, 40)); im.paste((150, 30, 35), (0, 40, 96, 70)); im.paste((34, 66, 44),
                (0, 70, 24, 96))
        b = io.BytesIO(); im.save(b, "PNG")
        tint = sorted(round(colorsys.rgb_to_hsv(*c)[0] * 360) % 360 for c in art_palette(b.getvalue()))
        self.assertEqual(len(tint), 2, tint)
        self.assertAlmostEqual(tint[0], 209, delta=6); self.assertGreater(tint[1], 350)
        b = io.BytesIO(); Image.new("RGB", (50, 50), (20, 20, 20)).save(b, "PNG")
        self.assertEqual(len(art_palette(b.getvalue())), 2)

    def test_na_stilte_beweegt_elke_lamp(self):
        """After a silence between two songs no lamp may stay stuck on the colour from before."""
        art = [(0, 0.56, 1), (1, 0, 0.04)]
        for n in (1, 3, 6, 10):
            for seed in range(4):
                sh, L = Show(seed), []
                for i in range(50 * 25):
                    t, stil = 100 + i / 50, i < 150
                    c = Cue(t=t, bpm=160, beat=int(t * 160 / 60), phase=t * 160 / 60 % 1,
                            section="stil" if stil else "break",
                                 club=1.0, drive=0.1, level=0.0 if stil else 0.5)
                    L.append(np.array(sh.render(c, n, {**SET, "palette": "art"}, None if i < 175 else art)))
                L = np.array(L)[150 + 50 * 8:]
                self.assertGreater(np.abs(np.diff(L, axis=0)).sum((0, 2)).min(), 1.0, (n, seed))

    def test_aanloop_niet_eenvormig(self):
        """In the run-up to a drop every lamp has its own colour and hit."""
        sh, same = Show(3), 0
        for i in range(600):
            t = i / 50
            c = Cue(t=t, bpm=150, beat=int(t * 2.5), phase=t * 2.5 % 1, section="break", club=1.0, drive=0.2,
                    level=0.4, run=0.05 + 0.9 * i / 600)
            L = np.array(sh.render(c, 6, SET)); on = L[L.max(1) > 0.06]
            same += max([int((np.abs(on - q).max(1) < 0.02).sum()) for q in on], default=0) >= 3
        self.assertLess(same / 600, 0.1)


class Overgang(unittest.TestCase):
    """Hard and calm alternate on the real hits."""

    def nummer(self):
        """8 s soft, 16 s hard kick, 12 s calm with a single kick after 1.6 s, 8 s hard. All at 150 bpm."""
        F = np.zeros((44 * 50, 21), np.float32)
        t = np.arange(len(F)) / 50
        F[:, 0], F[:, 3], F[:, 4] = 0.25, 0.35, 0.3
        hard = (t >= 8) & (t < 24) | (t >= 36)
        F[t < 8, 0] = 0.08
        F[hard, 0], F[hard, 1], F[hard, 2] = 0.55, 0.8, 0.3
        for k in np.arange(8, 44, 0.4):
            if hard[min(int(k * 50 + 1), len(t) - 1)]:
                F[int(round(k * 50)), 5:7] = 0.6
        i = int(25.6 * 50)
        F[i:i + 12, 1], F[i:i + 12, 0], F[i, 5:7] = 0.75, 0.5, 0.6
        return F

    def test_wissels_op_de_slag(self):
        import structure
        F = self.nummer()
        ruw = np.full(440, 0.0)
        # as the coarse measurement sees it: too wide
        ruw[:20], ruw[75:246], ruw[251:264], ruw[354:] = 0.9, 0.9, 0.9, 0.9
        on = structure.edges(F, ruw, 0.4) >= 0.5
        wissels = np.flatnonzero(on[1:] != on[:-1]) + 1
        self.assertEqual(len(wissels), 3, wissels)
        for w, echt in zip(wissels, (80, 240, 360)):
            self.assertAlmostEqual(w, echt, delta=2)


class NieuwNummer(unittest.TestCase):
    def test_intro_is_geen_break_van_het_vorige(self):
        """After a hard song a calm intro starts: nothing should flash there."""
        import features
        import hearing
        rng = np.random.default_rng(5)
        F = np.zeros((2600, features.NF), np.float32)
        F[:, 0], F[:, 3:5] = 0.2, 0.3
        F[:, 5:9] = 0.1 * rng.random((2600, 4))
        for i in range(0, 1300, 20):
            F[i, 5:9], F[i:i + 12, 1:3] = 0.6, 0.8
        i = 1300
        while i < 2590:  # singing: attacks without bass, unevenly spaced
            F[i, 7:9] = rng.uniform(0.25, 0.5)
            i += int(rng.integers(8, 34))
        live = hearing.Live()
        live.base = 0.0
        flits = 0
        for i in range(len(F)):
            if i == 1350:
                live.fresh(1.0)
                self.assertTrue(live.intro)
            live._add(F[i:i + 1])
            live._frame(i, len(live.F) - 1)
            flits += i > 1350 and live.section == "build" and live.brain.flash
        self.assertEqual(flits, 0)


class Opbouwduur(unittest.TestCase):
    def test_intro_flitst_pas_als_het_oploopt(self):
        """Busy singing in an intro is not a build-up: then it flashes at most during the last eight beats."""
        import structure
        vlak, op = np.full(400, 7.5), np.r_[np.full(200, 5.0), np.linspace(5, 11, 200)]
        self.assertAlmostEqual(structure.intro_flash(np.full(400, 0.5), vlak, 40.0, 30.0, 0.4), 36.8)
        # ramps up: at most sixteen beats
        self.assertAlmostEqual(structure.intro_flash(np.full(400, 0.5), op, 40.0, 30.0, 0.4), 33.6)
        self.assertAlmostEqual(structure.intro_flash(np.linspace(0.2, 0.9, 400), vlak, 40.0, 30.0, 0.4), 33.6)
        # a long, slow swell that only gets strong at the end
        traag = np.r_[np.zeros(100), np.linspace(0, 1, 300) ** 4]
        self.assertGreater(structure.intro_flash(traag, vlak, 40.0, 12.0, 0.4), 35.5)
        self.assertAlmostEqual(structure.intro_flash(np.full(400, 0.5), vlak, 40.0, 38.0, 0.4), 38.0)

    def test_niet_gehoord_is_geen_rust(self):
        """A learned song can have a gap. That must never look like a rise."""
        import features
        import structure
        F = np.ones((3000, features.NF), np.float32)
        F[:400] = 0
        F[1500:1700] = 0
        lijn = np.where(F.any(1)[::5], 0.5, 0.0)
        x, = structure.bridge(F, features.smooth(lijn, 20))
        np.testing.assert_allclose(x, 0.5, atol=0.03)
        G = np.ones((3000, features.NF), np.float32)
        G[1000:1020] = 0  # a short real silence stays a silence
        np.testing.assert_allclose(structure.bridge(G, lijn)[0], lijn, atol=1e-6)

    def test_geleidelijk(self):
        """A small difference in how busy the music is must never make the difference between flashing briefly and
        very long."""
        import structure
        rng = np.random.default_rng(1)
        n, per, d = 1200, 0.4, 100.0
        raw = 0.5 + 0.02 * rng.standard_normal(n)
        duur = []
        for druk in np.arange(4.5, 10.1, 0.1):
            k, first = structure.real_build(raw, np.full(n, druk), d, int(d * 10), 128, per)
            duur.append((d - first) / per)
        duur = np.array(duur)
        self.assertLessEqual(duur[0], 8.1)
        self.assertGreater(duur[-1], 100)
        self.assertTrue((duur[1:] <= 1.35 * duur[:-1] + 4).all(), duur.round())


class Kiezer(unittest.TestCase):
    """The music decides which notes flash: hard hits do, a calm part does not."""

    def tel(self, drive, kracht, level, **kw):
        sh, fl, last = Show(4), 0, -9
        P = np.zeros((16, 4))
        P[::4, 0], P[4::8, 2], P[2::4, 3] = kracht, kracht, 0.6 * kracht
        for i in range(1500):
            b = i / 50 * 2.5
            c = dict(t=i / 50, club=0.95, section="groove", drive=drive, level=level, beat=int(b), phase=b % 1,
                    bpm=150, since_kick=b % 1 / 2.5, pattern=lambda bar: P)
            sh.render(Cue(**{**c, **{k: v(i / 50) if callable(v) else v for k, v in kw.items()}}), 6,
                    {**SET, "energy": 1.0})
            fl, last = fl + (sh.last_t != last), sh.last_t
        return fl / 30

    def test_hard_en_rustig(self):
        hard, zacht = self.tel(1.0, 1.0, 0.9), self.tel(0.0, 0.5, 0.35)
        print("flitsen/s hard %.1f, rustig %.2f" % (hard, zacht))
        self.assertGreater(hard, 1.2)
        self.assertLess(zacht, 0.1)

    def test_valse_drop(self):
        """If it stays soft after a 'drop', the white strobes stop at once."""
        vals = self.tel(0.0, 0.4, 0.35, section="drop", since_drop=lambda t: t)
        echt = self.tel(1.0, 1.0, 0.9, section="drop", since_drop=lambda t: t)
        self.assertLess(vals, 0.2)
        self.assertGreater(echt, 1.8)

    def test_ambient_flitst_nooit(self):
        """In the Ambient style the light only swells at most, also on a hard drop, a build-up, a fast hit or a roll.
        """
        for seed in range(4):
            sh, prev = Show(seed), None
            for i in range(3000):
                t = i / 50
                b, sec = t * 2.5, ("groove", "break", "build", "drop")[i // 250 % 4]
                o = sh.render(Cue(t=t, club=1.0, section=sec, since_drop=i % 250 / 50, progress=i % 250 / 250,
                        level=0.9, beat=int(b), phase=b % 1, bpm=150,
                                  change=0.9 if i % 170 < 4 else 0.0, hit=(i // 8, i % 8 / 50, 0.9, 0.16, i // 250)),
                                      6,
                              {**SET, "intensity": 0.1, "energy": 1.0}).max(1)
                if prev is not None and i > 5:
                    self.assertLess((o - prev).max(), 0.2, (sec, t))
                prev = o

    def test_drop_is_vol(self):
        """The first seconds after the drop are not darker than the groove after it, with at most two white lamps at
        once."""
        licht = []
        for seed in range(6):
            sh, drop, groove = Show(seed), [], []
            for i in range(900):
                t = i / 50
                b = t * 2.5
                o = sh.render(Cue(t=t, club=0.95, section="drop" if t < 9 else "groove", since_drop=t,
                        since_kick=b % 1 / 2.5, level=0.9, beat=int(b), phase=b % 1, bpm=150),
                              6, {**SET, "energy": 1.0, "strobe_level": 0.7, "bright": [0, 1]})
                self.assertLessEqual(((o.min(1) > 0.9 * o.max(1)) & (o.max(1) > 0.5)).sum(), 2)
                # a strobe is a few lamps in the dark: what counts is how bright the brightest one gets
                (drop if 0.2 < t < 4.5 else groove if t > 9 else []).append(o.max())
            licht.append((np.mean(drop), np.mean(groove)))
        d, g = np.mean(licht, 0)
        print("licht vlak na de drop %.2f, groove %.2f" % (d, g))
        self.assertGreater(d, 0.7 * g)

    def test_zonder_bewijs_geen_donker(self):
        """A build-up the app is not sure about does not make the light darker."""
        sh, o = Show(2), []
        for i in range(1500):
            b, p = i / 50 * 2.5, i / 1500
            o.append(
                    sh.render(Cue(t=i / 50, club=0.95, section="build", drive=0.0, level=0.5, beat=int(b),
                    phase=b % 1, bpm=150, progress=p, flash=False),
                               6, SET).max(1).mean())
        self.assertGreater(np.mean(o[1000:1450]), np.mean(o[150:450]))


class Licht(unittest.TestCase):
    def test_op_de_beat(self):
        """In a hard groove almost every bright flash falls on the beat, with different lamps each time."""
        sh, prev, hits, who = Show(4), None, [], []
        for i in range(60 * 50):
            b = i / 50 * 150 / 60
            o = sh.render(Cue(t=i / 50, club=0.95, beat=int(b), phase=b % 1, bpm=150, since_drop=99), 6, SET).max(1)
            if prev is not None:
                new = np.flatnonzero(o - prev > 0.5)
                if len(new):
                    hits.append(min(b % 1, 1 - b % 1))
                    who.append(tuple(new))
            prev = o
        print("op de tel", np.mean(np.array(hits) < 0.12), "flitsen/s", len(hits) / 60, "lampgroepen", len(set(who)))
        self.assertGreater(np.mean(np.array(hits) < 0.12), 0.9)
        self.assertGreater(len(hits) / 60, 1.1)
        self.assertGreater(len(set(who)), 8)

    def test_elk_aantal_lampen(self):
        """Works with 1 to 20 lamps and makes a different show each time."""
        shows = []
        for n in (1, 2, 3, 5, 6, 10, 20, 6, 6):
            sh, o = Show(), []
            for sec in ("groove", "break", "build", "drop", "stil"):
                for i in range(300):
                    b = i / 20
                    o.append(
                            sh.render(Cue(t=len(o) / 50, club=0.95, section=sec, beat=int(b), phase=b % 1, bpm=150,
                            since_drop=i / 50,
                                           progress=i / 300, drive=1.0 if i < 200 else 0.0,
                                               change=float(i % 40 == 0)),
                                               n, SET))
            o = np.array(o)
            self.assertEqual(o.shape, (1500, n, 3))
            self.assertTrue(np.isfinite(o).all() and o.min() >= 0 and o.max() <= 1)
            self.assertTrue((o.max((0, 2)) > 0.3).all())
            shows.append(o)
        self.assertGreater(np.abs(shows[-1] - shows[-2]).mean(), 0.02)

    def cues(self, **kw):
        for i in range(500):
            t = i / 50
            b = t * 130 / 60
            yield Cue(t=t, club=0.9, beat=int(b), phase=b % 1, bpm=130, since_kick=(b % 1) * 60 / 130,
                      high=0.9 if (b % 0.5) < 0.1 else 0, **{k: (v(t) if callable(v) else v) for k, v in kw.items()})

    def flashes(self, L):
        """Most common number of jumps >0.3 in a 1 s window, per lamp."""
        worst = 0
        for ch in L.T:
            ups, low, hi = [], ch[0], False
            for i, v in enumerate(ch):
                if not hi and v - low > 0.3:
                    ups.append(i)
                    hi = True
                if hi and v < 0.2:
                    hi, low = False, v
                low = min(low, v)
            for u in ups:
                worst = max(worst, sum(u <= q < u + 50 for q in ups))
        return worst

    def test_strobe_limit(self):
        """Whatever the music does: a lamp never flashes more often than the fixed limit, not even on a
        lightning-fast roll."""
        for energie, gap in ((0.0, 0), (1.0, 0), (1.0, 0.08)):
            for sec in ("groove", "build", "drop"):
                sh, out = Show(), []
                for c in self.cues(section=sec, since_drop=lambda t: t, progress=lambda t: t / 10):
                    c.hit = (int(c.t / gap), c.t % gap, 0.9, gap, 1) if gap else None
                    out.append(sh.render(c, 6, {**SET, "energy": energie}).max(1))
                w = self.flashes(np.array(out))
                print("flitsen/s per lamp", energie, gap, sec, w)
                self.assertLessEqual(w, 5)

    def test_strobe_versnelt_op_de_beat(self):
        """In the white window after the drop (one or two bars) the flashes speed up on the beat, and then it is over."""
        for bpm in (128, 150, 174):
            sh, bps, stuk, last, s = Show(), bpm / 60, [0, 0, 0], -9, {**TUNE, **SET, "energy": 1.0}
            cue = lambda t: Cue(t=t, club=0.95, section="drop", since_drop=t, since_kick=t * bps % 1 / bps,
                    beat=int(t * bps), phase=t * bps % 1, bpm=bpm)
            duur = sh.window(cue(0), s) / bps
            self.assertTrue(1.3 < duur < 3.8, duur)
            self.assertEqual(sh.white(cue(duur + 0.02), s), 0)
            for i in range(int(duur * 50)):
                t = i / 50
                sh.render(cue(t), 6, s)
                if sh.last_t != last:
                    stuk[min(2, int(3 * t / duur))] += 1
                last = sh.last_t
            print("flitsen per derde van het witte venster", bpm, stuk)
            self.assertEqual(stuk, sorted(stuk))
            self.assertGreater(stuk[2], 1.4 * stuk[0])

    def test_drop_zonder_wit(self):
        """With white switched off a drop keeps its strobes: just as many, but in colour."""
        cues = [Cue(t=i / 50, club=0.95, section="drop", since_drop=i / 50, since_kick=i / 20 % 1 / 2.5, beat=i // 20,
                phase=i / 20 % 1, bpm=150) for i in range(200)]
        for seed in range(3):
            wel, niet = (self.speel(cues, seed, white=w) for w in (1.0, 0.0))
            self.assertGreaterEqual(len(niet[1]), 0.85 * len(wel[1]))
            self.assertTrue(wel[2].any())
            self.assertFalse(niet[2].any())

    def test_strobe_lamp_per_lamp(self):
        """A white flash uses one or two lamps, and two more and more often towards the drop. Coloured flashes use at
        most half of the lamps."""
        for naam, kw in (("drop", dict(section="drop")), ("opbouw", dict(section="build")),
                ("knop", dict(section="groove"))):
            sh, tel, volg, vorig, mee = Show(3), [], [], np.ones(6), np.zeros(6, bool)
            for i in range(1700 if naam == "drop" else 300):  # at the drop: twice, with a calm part in between
                b, k = i / 50 * 2.5, dict(kw)
                if naam == "drop" and 400 <= i < 1400:
                    k = dict(section="break", drive=0.0)
                c = Cue(t=i / 50, club=0.95, beat=int(b), phase=b % 1, bpm=150,
                        since_drop=(i - 1400 if i >= 1400 else i) / 50, since_kick=b % 1 / 2.5,
                        progress=min(1, 0.4 + i / 500), **k)
                o = sh.render(c, 6, {**SET, "energy": 1.0}, hold="white" if naam == "knop" else None)
                on, wit = o.max(1) > 0.31, o.min(1) > 0.6
                if naam == "opbouw":  # under the flashes the soft glow is still fading: count only what lights up
                    on, vorig = o.max(1) - vorig > 0.25, o.max(1)
                # the glow from before fades out in 0.15 s
                # and after the strobes the moving picture takes over, softly and on more lamps
                if k["section"] != "break" and not (naam == "drop" and not 0.2 < c.since_drop < 3):
                    tel.append(on.sum())
                    self.assertLessEqual(wit.sum(), 1 if naam == "knop" else 2)
                if on.sum() == 1 and (not volg or volg[-1] != on.argmax()):
                    volg.append(int(on.argmax()))
                if on.sum() < 4:
                    mee |= on
            print(naam, "meeste lampen tegelijk", max(tel), "volgorde", volg[:14])
            if naam == "drop":  # when switching, two groups overlap for a blink at most
                print("  meer dan de helft van de lampen: %.1f%% van de tijd" % (100 * np.mean(np.array(tel) > 3)))
                self.assertLess(np.mean(np.array(tel) > 3), 0.03)
            else:  # the build-up goes mostly lamp by lamp, towards the end more often with two
                self.assertLessEqual(max(tel), 2 if naam == "opbouw" else 1)
                if naam == "opbouw":
                    self.assertGreater((np.array(tel) == 1).sum(), (np.array(tel) == 2).sum())
            # every lamp gets a turn; a build-up only strobes at the end, so there most of them
            self.assertGreaterEqual(mee.sum(), 4 if naam == "opbouw" else 6)

    def speel(self, cues, seed=3, **kw):
        """Runs the show over a series and returns (light per frame, times of the flashes, white per frame)."""
        sh, lum, fl, wit, last = Show(seed), [], [], [], -9.0
        for c in cues:
            o = sh.render(c, 6, {**SET, "energy": 1.0, "white": 1.0, **kw})
            if sh.last_t != last and sh.last_t > 0:
                fl.append(c.t)
            last = sh.last_t
            lum.append(o.max(1).mean())
            wit.append(bool(((o.min(1) > 0.7 * o.max(1)) & (o.max(1) > 0.3)).any()))
        return np.array(lum), np.array(fl), np.array(wit)

    def aanloop(self):
        """A calm part, then a 12 s run-up to a drop at 20 s, with the last 8 beats as a real build-up."""
        bps, eind = 2.5, 20.0
        for i in range(int(eind * 50)):
            t = i / 50
            b, run, bouw = t * bps, max(0.0, (t - 8) / 8.8), t >= eind - 8 / bps
            yield Cue(t=t, club=0.95, section="build" if bouw else "break", drive=0.3 if 11 < t < 12 else 0.0,
                    pace=0.8, level=0.5, beat=int(b), phase=b % 1, bpm=150,
                      run=min(1.0, run), flash=bouw, to_drop=eind - t if bouw else None,
                          progress=max(0.0, 1 - (eind - t) * bps / 8), tension=0.2, since_kick=5.0)

    def test_aanloop_is_zichtbaar(self):
        """Before the build-up nothing flickers, the light grows clearly, and then the flashes speed up until the
        drop."""
        for seed in range(4):
            lum, fl, wit = self.speel(self.aanloop(), seed)
            self.assertFalse(((fl > 1) & (fl < 16.7)).any(), fl)
            m = lambda a, b: lum[int(a * 50):int(b * 50)].mean()
            self.assertGreater(m(15.5, 16.7), 1.8 * m(11, 12.2))
            self.assertGreater(m(13.5, 14.7), 1.15 * m(11, 12.2))
            a, b = ((fl > 16.7) & (fl < 18.2)).sum(), ((fl >= 18.2) & (fl < 19.7)).sum()
            self.assertGreater(b, a)
            self.assertGreaterEqual(b, 5)

    def test_opbouw_begint_in_kleur(self):
        """The start of a breakdown gets no white; the flashes only turn white in the second half of the build-up."""
        lum, fl, wit = self.speel(self.aanloop())
        self.assertFalse(wit[int(16.8 * 50):int(17.8 * 50)].any())
        self.assertTrue(wit[int(18.4 * 50):int(19.7 * 50)].any())

    def test_wit_stopt_zonder_kick(self):
        """If the kick drops away shortly after the drop, the white stops at once."""
        def cues(weg):
            for i in range(250):
                t, b = i / 50, i / 50 * 2.5
                k = b % 1 / 2.5 if t < 1.6 or not weg else t - 1.6
                yield Cue(t=t, club=0.95, section="drop", since_drop=t, since_kick=k, beat=int(b), phase=b % 1,
                        bpm=150)
        self.assertTrue(self.speel(cues(False))[2][120:160].any())
        self.assertFalse(self.speel(cues(True))[2][150:200].any())

    def test_stem_of_bas(self):
        """Over a hard beat the light follows the bass and not a single voice. Only a stuttering voice takes over."""
        from tuning import voice_or_bass
        bas, los, stot = np.zeros((16, 4)), np.zeros((16, 4)), np.zeros((16, 4))
        for p in (bas, los, stot):
            p[[0, 4, 8], 0], p[[0, 4, 8], 1] = 1, 0.8
        los[[6, 11], 2], stot[8:, 0], stot[8:, 1] = 0.9, 0, 0
        stot[[8, 10, 12, 14], 2] = 0.95
        for p, stem in ((los, False), (stot, True)):
            alleen, stotter = voice_or_bass(np.concatenate([p] * 3))
            self.assertEqual(bool(stotter.any()), stem)
        def cues(p):
            for i in range(1500):
                b = i / 50 * 2.5
                yield Cue(t=i / 50, club=0.95, drive=0.9, level=0.8, section="groove", since_kick=b % 1 / 2.5,
                        beat=int(b), phase=b % 1, bpm=150, pattern=lambda bar: p)
        def op(p, stappen):
            fl = self.speel(cues(p))[1]
            s = np.floor(fl * 10 + 0.01).astype(int) % 16
            return np.isin(s, stappen).sum()
        self.assertLess(op(los, [6, 11]), 0.12 * op(los, [0, 4, 8]))
        self.assertGreater(op(stot, [10, 12, 14]), 12)

    def test_contrast(self):
        """Calm = lots of soft light without flashes. Hard = flashes with dark in between. The build-up speeds up
        from one to the other."""
        # as the by-ear analysis passes it on: the expectation grows towards the end of each block of 16 beats
        def blok(x):
            x = (x - 2700 / 50 * 2.5) % 16
            return (x % 8) / 8 * (1.0 if x >= 8 else 0.75)
        sh, o, fl, last = Show(5), [], [], -99
        for i in range(3600):
            sec = "groove" if i < 900 else "break" if i < 1900 else "build" if i < 2700 else "drop"
            o.append(
                    sh.render(Cue(t=i / 50, club=0.95, section=sec, drive=0.0 if sec == "break" else 1.0,
                    beat=int(i / 50 * 2.5), phase=i / 50 * 2.5 % 1,
                                   bpm=150, progress=(i - 1900) / 800,
                                       since_drop=(i - 2700) / 50 if i >= 2700 else 99, tension=0.0,
                                       swell=blok(i / 50 * 2.5)),
                                       6,
                               {**SET, "strobe_level": 0.4}).max(1))
            fl.append(sh.last_t != last)
            last = sh.last_t
        o, fl = np.array(o), np.array(fl)
        print("licht rust %.2f, groove %.2f | flitsen rust %d, begin opbouw %d, eind opbouw %d" % (
            o[1100:1900].mean(), o[200:900].mean(), fl[1000:1900].sum(), fl[1900:2300].sum(), fl[2300:2700].sum()))
        self.assertEqual(fl[1000:1900].sum(), 0)
        self.assertLess(np.diff(o[1000:1900], axis=0).max(), 0.08)
        self.assertGreater(o[1100:1900].mean(), 0.35)
        self.assertLess(o[200:900].mean(), 0.35)
        self.assertGreater(((o[200:900] > 0.3).sum(1) == 0).mean(), 0.15)  # between the flashes it is equally dark
        self.assertGreater(fl[2300:2700].sum(), 1.3 * fl[1900:2300].sum())

    def test_wisselt_vlot(self):
        """Hard and calm, build-up and drop may change at any moment, also in the middle of a bar."""
        r = np.random.default_rng(1)
        for seed in range(6):
            sh, sec, drive, sd = Show(seed), "groove", 1.0, 0.0
            for i in range(3000):
                if r.random() < 0.05:
                    sec, drive, sd = r.choice(["groove", "break", "build", "drop", "stil"]), r.random(), r.choice(
                            [0.0, 3.0, 9.0])
                b = i / 50 * 2.5
                o = sh.render(Cue(t=i / 50, club=0.95, section=sec, drive=drive, beat=int(b), phase=b % 1, bpm=150,
                        since_drop=sd + i % 200 / 50,
                                  progress=r.random()), 6, {**SET, "strobe": r.random() < 0.95})
                self.assertTrue(np.isfinite(o).all() and o.min() >= 0 and o.max() <= 1)

    def test_stil_staat_stil(self):
        """Without music the lamps do not move, not even in the Club style."""
        sh = Show()
        o = np.array([sh.render(Cue(t=i / 50, section="stil"), 6, {**SET, "genre": 0.0}) for i in range(1500)])
        self.assertEqual(np.ptp(o[500:], axis=0).max(), 0)
        sh = Show()
        o = np.array(
                [sh.render(Cue(t=i / 50, club=0.0, beat=i // 25, phase=i / 25 % 1, pulse=False), 6,
                {**SET, "genre": 0.0}).max(
                1)
                      for i in range(500)])
        self.assertLess(np.abs(np.diff(o, axis=0)).max(), 0.06)

    def test_felheid(self):
        """The brightness slider limits every white strobe, and every strobe from the button. Towards the drop a
        flash gets brighter, up to 1.6 times."""
        for hold in (None, "white", "color"):
            sh = Show()
            o = np.array([sh.render(Cue(t=i / 50, club=0.95, section="drop", since_drop=i / 50 % 5, beat=int(i / 20),
                                        phase=i / 20 % 1, bpm=150), 6, {**SET, "energy": 1.0, "strobe_level": 0.4},
                                            hold=hold)
                          for i in range(200)])
            # coloured flashes may go full
            wit = o.max(2)[o.min(2) > 0.9 * o.max(2)].max() if hold is None else o.max()
            self.assertLessEqual(wit, 0.401 if hold else 0.641)
            self.assertGreater(wit, 0.3 if hold else 0.45)

    def test_patronen(self):
        """Lamps do not all flash together and every lamp is also off for a while."""
        for sec in ("groove", "drop"):
            sh = Show()
            o = np.array([sh.render(Cue(t=i / 50, club=0.95, section=sec, since_drop=i / 50, beat=int(i / 50 * 2.5),
                                        phase=i / 50 * 2.5 % 1, bpm=150), 6, {**SET, "energy": 1.0}).max(1)
                          for i in range(4000)])
            on = o > 0.3
            lit = on.sum(1)
            rust = max(max((len(r) for r in "".join("0" if v else "1" for v in ch).split("0")), default=0) / 50
                    for ch in on.T)
            print(sec, "gemiddeld aan", lit.mean().round(1), "alle zes", (lit == 6).mean().round(3), "langste rust",
                    rust, "s",
                  "per lamp", on.mean(0).round(2))
            self.assertLess((lit == 6).mean(), 0.08)  # now and then the picture opens up to all of them
            self.assertGreater(on.mean(0).min(), 0.05)
            self.assertGreater(rust, 2)

    def test_panic_and_strobe_off(self):
        sh = Show()
        o = [sh.render(c, 4, {**SET, "panic": True}, hold="white") for c in self.cues(section="drop", since_drop=0.1)]
        self.assertEqual(np.ptp(np.array(o), axis=0).max(), 0)
        sh = Show()
        o = np.array([sh.render(c, 6, {**SET, "strobe": False}).max(1)
                      for c in self.cues(section="drop", since_drop=lambda t: t)])
        self.assertLessEqual(self.flashes(o), 4)

    def test_ambient_is_smooth(self):
        sh = Show()
        o = np.array([sh.render(Cue(t=i / 50, club=0.05, level=0.5), 5, SET) for i in range(3000)])
        # swell in at least a quarter of a second, never flash
        self.assertLess(np.abs(np.diff(o, axis=0)).max(), 0.08)

    def test_blackout_before_drop(self):
        sh = Show()
        for td in (3.0, 0.2):
            o = sh.render(Cue(t=5 - td, club=0.9, section="build", to_drop=td, progress=0.9, phase=0.0, bpm=130), 4,
                    SET)
            (self.assertGreater if td > 1 else self.assertLess)(o.max(), 0.1)


if __name__ == "__main__":
    unittest.main()
