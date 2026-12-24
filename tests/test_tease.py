"""Fake climaxes, long climbs of noise only and a hard start after a calm intro. All with home-made features, no real
songs."""
import os
import sys
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
import analysis
import features
import structure
import tease
from library import Entry
from show import Show
from tuning import Cue

PER = 60 / 150
HIT = np.array([0.6, 1, 0.7, 0.5, 0.3, 0.2], np.float32)  # this is what an attack looks like, per 1/50 s
SET = dict(palette="custom", custom=["#ff2060", "#7a00ff", "#1030ff"], saturation=1, bright=[0, 1], strobe=True,
        white=1.0,
           strobe_level=0.7, energy=1.0, size="auto", panic=False)


def beat(n, vol=0.8, kick=0.8, seed=1):
    """n beats with a kick on every beat and a hi-hat in between."""
    r, m = np.random.default_rng(seed), int(round(n * PER * features.FPS))
    F = np.zeros((m, features.NF), np.float32)
    F[:, 0], F[:, 2:5] = vol, 0.3 * vol
    F[:, 5:9] = 0.02 * r.random((m, 4))
    for q in range(n):
        i = int(q * PER * features.FPS)
        F[i:i + 14, 1] = vol * np.exp(-np.arange(14) / 12)[:len(F) - i]
        F[i:i + 6, 5:7] += HIT[:, None] * [kick, 0.5 * kick]
        for j in (i, i + 10):
            F[j:j + 6, 7:9] += HIT[:, None] * [0.3, 0.6]
    return F


def calm(n, vol=0.3, air=0.05, seed=2):
    """n beats without bass and without increasing hits. `air`: a number, or (from, to) for a climb of noise."""
    r, m = np.random.default_rng(seed), int(round(n * PER * features.FPS))
    F = np.zeros((m, features.NF), np.float32)
    F[:, 0], F[:, 2], F[:, 3] = vol, 0.1, 0.1
    F[:, 4] = np.linspace(*air, m) if isinstance(air, tuple) else air
    F[:, 5:9] = 0.02 * r.random((m, 4))
    F[::20, 7] = 0.3  # always the same number of hits: only the noise gives away the climb
    return F


def known(F):
    a = analysis.analyse_track(F)
    e = Entry(dict(id="x", title="", artist="", source="bestand", genre="techno", analysis=a), None)
    e._F = F
    # this is about the fake peak, not about the genre of this synthetic sound
    e.energy, e.genres, e.like = 0.85, ["techno"], "techno"
    return e.ready()


def play(e, t0, t1, n=6):
    """(sections, light per lamp) of a known song, at 50 frames per second."""
    show, S, L = Show(3), [], []
    for i in range(int(t0 * 50), int(t1 * 50)):
        c = Cue(t=i / 50, heat=0.95, **e.cue(i / 50))
        S.append(c)
        L.append(show.render(c, n, dict(SET)).max(1))
    return S, np.array(L)


def flashes(L):
    return int((np.diff(L, axis=0) > 0.2).sum())


def listen(F, new=None, n=6):
    """The same by ear, along the path the app itself takes. `new`: second at which a new song starts."""
    import tempfile
    import app
    import config
    config.DATA = tempfile.mkdtemp()
    core = app.Core()
    lv = core.live["pc"]
    lv.ex, show, S, L = type("R", (), {"feed": lambda self, x: x})(), Show(3), [], []
    for i in range(len(F)):
        if new and i == int(new * 50):
            lv.fresh(new=True)
        t = 1000 + (i + 1) / 50
        lv.push(F[i:i + 1], t)
        c = core.live_cue(lv, t, t)
        c.heat = 0.95
        S.append(c)
        L.append(show.render(c, n, dict(SET)).max(1))
    return S, np.array(L)


class Bekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 64 beats hard, 16 calm, 48 beats of noise opening up, 24 almost nothing, then the drop
        cls.F = np.concatenate([beat(64), calm(16), calm(48, air=(0.05, 0.6)), calm(24, 0.12), beat(96)])
        cls.top, cls.drop = 128 * PER, 152 * PER
        cls.e = known(cls.F)

    def test_klim_en_echte_drop(self):
        self.assertEqual(len(self.e.teases), 1)
        q = self.e.teases[0]
        self.assertAlmostEqual(q["top"], self.top, delta=3 * PER)
        self.assertAlmostEqual(q["d"], self.drop, delta=PER)
        self.assertGreater(q["top"] - q["s"], 24 * PER)

    def test_licht_bouwt_mee_dooft_en_slaat_open(self):
        S, L = play(self.e, self.top - 40 * PER, self.drop + 8 * PER)
        at = lambda b: int((b + 40) * PER * 50)  # beats relative to the fake peak
        self.assertTrue(all(c.section == "build" for c in S[at(-24):at(-1)]))
        vroeg, laat = flashes(L[at(-20):at(-10)]), flashes(L[at(-10):at(0)])
        self.assertGreater(laat, vroeg)  # faster and faster
        self.assertGreater(laat, 8)
        stil = L[at(4):at(18)]
        self.assertLess(stil.mean(), 0.06)
        self.assertEqual(flashes(stil), 0)
        self.assertGreater(L[at(24):at(30)].mean(), 3 * stil.mean())
        self.assertGreater(flashes(L[at(24):at(32)]), 15)

    def test_nep_ziet_er_nooit_uit_als_een_drop(self):
        for c in (Cue(**self.e.cue(self.top + b * PER)) for b in np.arange(-8, 22, 0.5)):
            self.assertNotEqual(c.section, "drop")
            self.assertGreater(c.since_drop, 20 * PER)
        self.assertTrue(all(self.e.cue(self.top + b * PER)["boom"] is None for b in range(4, 18)))

    def test_twee_keer_op_het_verkeerde_been(self):
        F = np.concatenate([beat(64), calm(8), calm(32, air=(0.05, 0.5)), calm(12, 0.1), calm(32, air=(0.05, 0.6)),
                calm(16, 0.1), beat(96)])
        e = known(F)
        self.assertEqual(len(e.teases), 2)
        for q, b in zip(e.teases, (104, 148)):
            self.assertAlmostEqual(q["top"], b * PER, delta=4 * PER)
            self.assertEqual(e.cue(q["top"] - 6 * PER)["section"], "build")
            self.assertGreater(e.cue(q["top"] - 6 * PER)["run"], 0.5)
            self.assertIsNotNone(e.cue(q["top"] + 5 * PER)["held"])

    def test_slot_van_het_nummer_is_geen_climax(self):
        F = np.concatenate([beat(128), calm(8), calm(32, air=(0.05, 0.6)), calm(32, 0.05)])
        self.assertEqual(known(F).teases, [])


class HardeStart(unittest.TestCase):
    def test_kalme_intro_dan_volle_kracht(self):
        """First calm, then a beat at half power, and only then everything: that is where the drop falls, even though
        the bass was not gone for long before."""
        F = np.concatenate([calm(120, 0.3), beat(32, 0.4, 0.8), beat(160, 0.9, 0.8)])
        d = analysis.analyse_track(F)["drops"]
        self.assertTrue(any(abs(q - 152 * PER) < 0.45 for q in d), d)
        al = np.arange(len(F) // 5) > 480  # even if the soft part is already called hard, the jump counts
        self.assertAlmostEqual(structure.first_power(F, al, PER)[0], 152 * PER, delta=0.05)

    def test_gewone_beat_die_wat_luider_wordt(self):
        F = np.concatenate([beat(160, 0.7), beat(160, 0.8)])
        self.assertEqual(analysis.analyse_track(F)["drops"], [])

    def test_dichte_mix_blijft_hard(self):
        """Equally loud and as much bass, but the single hits stick out less: not calm."""
        F = beat(256)
        i = slice(int(100 * PER * 50), int(120 * PER * 50))
        # a wall of sound: the median of the attacks rises along
        F[i, 5:9] = np.maximum(F[i, 5:9], 0.45)
        x = structure.drive_curve(F)
        w = slice(int(103 * PER * 10), int(117 * PER * 10))
        self.assertLess(x[w].mean(), 0.5)
        self.assertGreaterEqual(structure.settle(F, dict(bpm=150, drops=[]), x)[w].min(), 0.5)


class OpGehoor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.F = np.concatenate([beat(96), calm(16), calm(48, air=(0.05, 0.6)), calm(24, 0.1), beat(32)])
        cls.S, cls.L = listen(cls.F)

    def at(self, b):
        return int(b * PER * 50)

    def test_klim_zonder_extra_slagen_is_te_zien(self):
        S, L = self.S, self.L
        begin = next(i for i in range(self.at(112), self.at(160)) if S[i].run > 0)
        self.assertLess(begin, self.at(146))
        self.assertTrue(all(c.section == "build" for c in S[begin + 10:self.at(159)]))
        flits = next(i for i in range(begin, self.at(160)) if S[i].flash and S[i].section == "build")
        half = (flits + self.at(160)) // 2
        self.assertGreater(flashes(L[half:self.at(160)]), flashes(L[flits:half]))

    def test_donker_tot_de_bas_terugkomt(self):
        S, L = self.S, self.L
        self.assertTrue(all(c.held is not None for c in S[self.at(164):self.at(183)]))
        self.assertLess(L[self.at(165):self.at(183)].mean(), 0.06)
        self.assertEqual(flashes(L[self.at(165):self.at(183)]), 0)
        self.assertIn("drop", [c.section for c in S[self.at(184):self.at(187)]])
        self.assertIsNone(S[self.at(187)].held)
        self.assertGreater(L[self.at(186):self.at(192)].mean(), 0.1)

    def test_nooit_langer_dan_acht_maten(self):
        F = np.concatenate([beat(96), calm(16), calm(48, air=(0.05, 0.6)), calm(64, 0.1)])
        S, _ = listen(F)
        n = sum(c.held is not None for c in S) / 50 / PER
        self.assertGreater(n, 20)
        self.assertLess(n, 34)

    def test_luide_muziek_blijft_licht(self):
        """The climb stops, but the music simply stays as loud: then there is nothing to go dark for."""
        F = np.concatenate([beat(96), calm(16), calm(48, air=(0.05, 0.6)), calm(32, 0.3)])
        S, _ = listen(F)
        self.assertFalse(any(c.held is not None for c in S))

    def test_kalme_intro_na_een_hard_nummer(self):
        """Separate, soft notes with some bass under them. An intro is not a softer version of anything yet, even if
        the previous song was hard: no flashes until it really hits."""
        intro, r, i = calm(80, 0.45, 0.1), np.random.default_rng(7), 0
        intro[:, 1] = 0.4
        while i < len(intro) - 8:
            intro[i:i + 6, 6:8] += HIT[:, None] * r.uniform(0.2, 0.42, 2)
            intro[i:i + 6, 5] += HIT * r.uniform(0.1, 0.25)
            i += int(r.integers(6, 22))
        F = np.concatenate([beat(96), intro, beat(48)])
        S, L = listen(F, new=96 * PER)
        rust = slice(self.at(100), self.at(174))
        self.assertLess(max(c.mid for c in S[rust]), 0.05)
        self.assertLess(flashes(L[rust]), 4)
        self.assertGreater(flashes(L[self.at(178):self.at(200)]), 20)


if __name__ == "__main__":
    unittest.main()
