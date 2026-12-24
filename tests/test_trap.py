"""The stairs in a build-up, a returning tone, spots that each go their own way, and the style of a stage."""
import dataclasses
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

SRV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server")
sys.path.insert(0, SRV)
import features
import band
import genre
import stages
import steps
import toll
from library import HEARD, Library
from motion import Motion
from show import Show
from tuning import Cue

BPM = 125
BEAT = 60 / BPM * features.FPS


def klappen(plan):
    """Features with (beats, hits per beat) one after another, with some noise under them."""
    n = sum(b for b, _ in plan)
    F = np.random.default_rng(1).random((int(n * BEAT) + 30, features.NF)).astype(np.float32) * 0.05
    F[:, 0] = 0.4
    at = 0
    for beats, sub in plan:
        for i in range(beats * sub):
            k = int(round((at + i / sub) * BEAT))
            F[k, 5:7] = 1.0
            F[k + 1:k + 4, 5:7] = np.array([[0.8], [0.6], [0.5]])  # a real hit rings on for a moment
        at += beats
    return F, np.arange(n) * BEAT / features.FPS


class Trap(unittest.TestCase):
    def test_telt_slagen(self):
        F, b = klappen(((16, 1), (16, 2), (8, 4)))
        L = steps.ladder(F, b)
        self.assertEqual([int(np.median(L[a:e])) for a, e in ((2, 14), (18, 30), (34, 39))], [1, 2, 4])

    def test_waar_de_opbouw_begint(self):
        F, b = klappen(((16, 1), (16, 2), (8, 4), (1, 1)))
        L, stil = steps.ladder(F, b), np.zeros(400)
        roffel, begin = steps.plan(L, b, b[40], 0.0, stil)
        self.assertLess(begin, roffel)
        self.assertLess(roffel, b[33])
        self.assertIsNone(steps.plan(np.full(64, 2), np.arange(64) * 0.48, 30.0, 0.0, stil),
                "drums die gewoon doorlopen zijn geen opbouw")

    def test_op_gehoor(self):
        def hoor(plan):
            F, _ = klappen(plan)
            r, up = steps.Roll(), []
            for i in range(300, len(F), 5):
                x = i / BEAT
                r.hear(F[:i + 1], int(x), x % 1, BEAT)
                up.append((x, r.up))
            return np.array(up)
        U = hoor(((24, 1), (16, 2), (8, 4)))
        self.assertEqual(U[U[:, 0] < 24, 1].max(), 0)
        self.assertGreater(U[U[:, 0] > 30, 1].min(), 0, "binnen enkele tellen gehoord")
        self.assertEqual(hoor(((64, 2),))[60:, 1].max(), 0, "een ritme dat gewoon doorloopt is geen roffel")

    def show(self, step, flash, secs=6, hz=8.0):
        s, sh, out = dict(energy=1.0, white=1.0, bright=[0, 1]), Show(seed=2), []
        import app
        import config
        s = {**config.DEFAULTS, "running": True, "intensity": 1.0, "strobe": True}
        s = app.effective(s) if hasattr(app, "effective") else s
        for i in range(secs * 50):
            x = i / 50 * BPM / 60
            c = Cue(t=100 + i / 50, song="a", section="build", beat=int(x), phase=x % 1, bpm=BPM, progress=0.5,
                    run=0.5, to_drop=12 - i / 50, flash=flash, step=step, heat=1.0, club=1.0, drive=0.3)
            out.append(sh.render(c, 6, s, [(1, 0.2, 0.1), (0.1, 0.3, 1)], None))
        return np.array(out).max(2)

    def test_losse_klappen_geven_losse_flitsen(self):
        X = self.show(1, False)
        op = np.diff(X, axis=0) > 0.2
        self.assertGreater(op.any(1).sum(), 5)
        self.assertLessEqual(op.sum(1).max(), 3, "nooit alle lampen tegelijk")


class Toon(unittest.TestCase):
    def nummer(self, tijden, kick=False):
        F = np.random.default_rng(0).random((50 * 60, features.NF)).astype(np.float32) * 0.04
        for t in tijden:
            a = int(t * 50)
            F[a:a + 150, 1] += np.linspace(0.8, 0.5, 150)
            F[a:a + 150, 12] += 0.8
        if kick:
            F[::25, 5] = 1.0
        return F

    def test_terugkerende_toon(self):
        S = toll.song(self.nummer(range(5, 55, 8)))
        self.assertGreater(S[70:78].mean(), 0.9)
        self.assertLess(S[105:125].mean(), 0.1, "tussen twee tonen komt het licht terug")

    def test_andere_dingen_niet(self):
        self.assertEqual(toll.song(self.nummer((20,))).sum(), 0, "een enkele zware noot")
        self.assertEqual(toll.song(self.nummer(range(5, 55, 8), kick=True)).sum(), 0, "met een kick erdoor")
        self.assertEqual(toll.song(self.nummer(())).sum(), 0)


class Spots(unittest.TestCase):
    def test_energie_uiteen_zweven_samen(self):
        m, c = Motion(8), Cue(t=0.0)
        los = m.apart(dataclasses.replace(c, heat=1.0, drive=1.0, power=1.0, air=0.0))
        zweef = m.apart(dataclasses.replace(c, heat=0.3, drive=0.2, power=0.5, air=1.0))
        self.assertGreater(los, 0.8)
        self.assertLess(zweef, 0.15)

    def test_eigen_beweging_verschilt(self):
        m = Motion(8)
        m.key, m.k = ("groove", 0), BPM / 60
        P = np.array([m.own(x) for x in np.arange(0, 32, 0.25)])[:, 0]
        C = np.corrcoef(P.T)[np.triu_indices(8, 1)]
        self.assertLess(np.abs(C).mean(), 0.7, "de spots doen niet allemaal hetzelfde")


class Wissel(unittest.TestCase):
    def test_id_van_een_ander_nummer_telt_niet(self):
        """When clicking through quickly, Spotify's title and id get mixed up; a title without Latin letters must
        still be recognised."""
        with tempfile.TemporaryDirectory() as d:
            L = Library(d)
            F = klappen(((96, 1),))[0]
            for i, naam in (("a" * 22, "Where You Are"), ("b" * 22, "\u591c\u306b\u99c6\u3051\u308b")):
                L.add("spotify:" + i, naam, "Iemand", "spotify", F, None, heard=HEARD)
            self.assertEqual(L.alias("Where You Are", "Iemand", 0, "a" * 22), "a" * 22)
            self.assertEqual(L.alias("\u591c\u306b\u99c6\u3051\u308b", "Iemand", 0, "b" * 22), "b" * 22)
            duur = L.items["spotify:" + "a" * 22].a["dur"]
            self.assertEqual(L.alias("Where You Are", "Iemand", duur, "b" * 22), "a" * 22,
                    "de titel wint van een id dat bij een ander nummer hoort")
            L.close()

    def test_nog_te_weinig_gehoord(self):
        """An unknown song gets no genre at first: the page then shows that it is still listening."""
        with open(os.path.join(SRV, "static", "app.js"), encoding="utf8") as f:
            self.assertIn("Still listening", f.read())
        with open(os.path.join(SRV, "static", "words.js"), encoding="utf8") as f:
            self.assertIn('["Still listening",', f.read())


class Dansversie(unittest.TestCase):
    """A dance version in a folder with rap or pop must flash; an ordinary rap or pop song must not."""

    def test_drops_van_dansmuziek_winnen_van_de_map(self):
        X = np.zeros((12, len(genre.M["m"])))
        hard = lambda X: np.array([0.4] * 6 + [0.9] * 6)
        with mock.patch.object(genre, "sound", hard):
            e, g = genre.remade(0.53, ["rap"], X, 2.2, 2)
            self.assertAlmostEqual(e, 0.81)
            self.assertEqual(g, ["rap", "dance"])
            self.assertGreaterEqual(genre.heat(e, 0.8, g), 0.55, "hier mag het licht flitsen")
            for z, drops in ((0.6, 3), (2.2, 0), (-1.0, 4)):
                self.assertEqual(genre.remade(0.53, ["rap"], X, z, drops), (0.53, ["rap"]))
            self.assertEqual(genre.remade(0.95, ["hardstyle"], X, 3.0, 2), (0.95, ["hardstyle"]), "nooit zachter")
            self.assertEqual(genre.remade(0.8, ["house"], X, 3.0, 2)[1], ["house"])
        self.assertLess(genre.heat(0.53, 0.8, ["rap"]), 0.5)


class Podium(unittest.TestCase):
    def wie(self, energie, klinkt, z, namen=(), vorig="band"):
        b = band.Band()
        b.act = dict(kind=vorig, kit=[])
        for t in range(12):
            b.step(float(t), "nummer", list(namen), energie, (z, 1.0, 0.2, 30, None), None, klinkt)
        return b.act["kind"]

    def test_harde_dansmuziek_krijgt_een_dj(self):
        for z in (-3.4, -2.0, -1.2, 0.5):  # also with lots of singing, and also after a song with a band
            self.assertEqual(self.wie(0.92, "hard dance", z), "dj", z)
        self.assertEqual(self.wie(0.9, "rock", -1.0, ["metalcore"], "dj"), "band")
        self.assertEqual(self.wie(0.6, "pop", -1.5, (), "dj"), "band")

    def test_vorig_nummer_telt_niet(self):
        for z in (-0.5, -0.2, 0.1, 0.4):
            self.assertEqual(self.wie(0.68, "pop", z, (), "band"), self.wie(0.68, "pop", z, (), "dj"), z)


class Brand(unittest.TestCase):
    """The secret: after a few hours of show one stage makes way for another."""

    def test_bestand(self):
        d = dict(name="A", items=[dict(type="cliff", x=.5, y=.5, w=.2, h=.2)])
        na = dict(d, name="B", after=dict(hours=1, stage=d))
        uit = stages.tidy(dict(d, after=dict(hours=3, stage=na)))
        self.assertEqual((uit["after"]["hours"], uit["after"]["stage"]["name"]), (3, "B"))
        self.assertNotIn("after", uit["after"]["stage"], "een keer branden volstaat")
        self.assertNotIn("after", stages.tidy(d))
        for fout in (3, dict(hours="x", stage=d), dict(hours=2),
                dict(hours=2, stage=dict(d, items=[dict(type="bom")]))):
            with self.assertRaises(stages.StageError):
                stages.tidy(dict(d, after=fout))

    def test_klok(self):
        import app
        import config
        c = mock.Mock(age=0.0, age_t=100.0, loud_t=100.0, s=dict(running=True), cue=mock.Mock(section="groove"))
        c.fate = lambda: 5.0
        def loop(van, n, luid=True):
            for i in range(n):
                c.cue.section = "groove" if luid else "stil"
                if luid:
                    c.loud_t = van + i * .5
                app.Core.aging(c, van + i * .5)
        loop(100, 9)
        self.assertAlmostEqual(c.age, 4.0)
        loop(104.5, 20, False)
        self.assertAlmostEqual(c.age, 4.0, msg="stilte telt niet mee")
        loop(114.5, 3)
        voor = c.age
        loop(116, 10, False)
        self.assertAlmostEqual(c.age, voor + 5, msg="een brand die begon, brandt door")
        app.Core.aging(c, 116 + 3700)
        self.assertEqual(c.age, 0.0, "een nieuwe avond begint opnieuw")
        c.age, c.s = 9.0, dict(running=False)
        app.Core.aging(c, 4000.0)
        self.assertEqual(c.age, 0.0)


class Stijl(unittest.TestCase):
    def test_zelfde_stijlen_als_de_pagina(self):
        with open(os.path.join(SRV, "static", "style.js"), encoding="utf8") as f:
            js = f.read()
        blok = js[js.index("STYLES = {"):]
        for s in stages.STYLES:
            self.assertRegex(blok, r"\b%s: \{" % s)

    def test_controle(self):
        D = dict(name="x", items=[dict(type="passage", x=0.5, y=0.5, w=0.1, h=0.1)])
        goed = stages.tidy({**D, "style": "festival", "heart": dict(x=0.5, y=0.4)})
        self.assertEqual((goed["style"], goed["heart"]), ("festival", dict(x=0.5, y=0.4)))
        for fout in (dict(style="<b>"), dict(heart="midden"), dict(heart=dict(x="1", y=2))):
            try:
                D2 = stages.tidy({**D, **fout})
            except stages.StageError:
                continue
            self.assertFalse({"style", "heart"} & set(D2), fout)


if __name__ == "__main__":
    unittest.main()
