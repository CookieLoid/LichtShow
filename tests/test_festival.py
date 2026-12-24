"""The Festival light style: a colour world per song, groups that form a picture, and everything saved for the drop.
"""
import colorsys
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app
import config
import festival
from show import Show
from tuning import Cue

HOES = [(0.1, 0.3, 1.0), (1.0, 0.45, 0.05), (0.1, 0.8, 1.0)]  # blue, orange, cyan


def speel(delen, n=6, heat=0.95, bpm=128, song="a", art=HOES, sh=None, t0=100.0, beat0=0, **s):
    """Plays parts (name, beats) and returns per frame the light, the part and the beat within it."""
    sh, S, out, wat, x = sh or Show(3), dict(config.DEFAULTS, running=True, lighting="festival", **s), [], [], 0.0
    dt, start = 1 / 50, 0.0
    for naam, tellen in delen:
        while x < start + tellen:
            t, hard = t0 + x * 60 / bpm, naam in ("groove", "drop")
            c = Cue(t=t, song=song, club=1.0, section=naam, beat=beat0 + int(x), phase=x % 1, bpm=bpm, heat=heat,
                    drive=0.9 if hard else 0.1, level=0.9 if hard else 0.3,
                    since_kick=(x % 1) * 60 / bpm if hard else 5.0,
                        since_drop=(x - start) * 60 / bpm if naam == "drop" else 99.0, pulse=hard,
                        power=0.9 if hard else 0.3,
                    progress=(x - start) / tellen if naam == "build" else 0.0,
                        to_drop=(start + tellen - x) * 60 / bpm if naam == "build" else None)
            out.append(sh.render(c, n, S, art).copy())
            wat.append((naam, x - start))
            x += dt * bpm / 60
        start += tellen
    return np.array(out), wat, sh


def deel(out, wat, naam, van=0, tot=1e9):
    return out[[w == naam and van <= x < tot for w, x in wat]]


def tinten(o):
    c = o.reshape(-1, 3)
    c = c[(c.max(1) > 0.2) & (c.max(1) - c.min(1) > 0.4 * c.max(1))]
    return np.array([colorsys.rgb_to_hsv(*q)[0] for q in c[::7]])


class Kleur(unittest.TestCase):
    def test_een_kleurwereld_per_nummer(self):
        """Outside the drop everything is family of the main colour; the cover's opposite colour belongs to the drop.
        """
        out, wat, sh = speel([("break", 32), ("groove", 96), ("build", 16), ("drop", 32), ("groove", 32)])
        for naam in ("break", "groove"):
            h = tinten(deel(out, wat, naam, 2))
            self.assertLess(np.abs((h - 0.62 + 0.5) % 1 - 0.5).max(), 0.16, naam)
        h = tinten(deel(out, wat, "drop", 8))
        self.assertGreater((np.abs(h - 0.08) < 0.05).mean(), 0.1)  # in the drop orange is on the outside
        self.assertGreater((np.abs(h - 0.62) < 0.1).mean(), 0.1)

    def test_nieuw_nummer_nieuwe_kleur_zonder_sprong(self):
        out, wat, sh = speel([("break", 32)])
        na, _, _ = speel([("break", 64)], song="b", art=[(1.0, 0.1, 0.1), (1.0, 0.5, 0.1)], sh=sh,
                t0=100 + 32 * 60 / 128, beat0=32)
        self.assertLess(np.abs(np.diff(np.concatenate([out, na]).max(2), axis=0)).max(), 0.15)
        h = tinten(na[-400:])
        self.assertTrue(((h < 0.12) | (h > 0.88)).all())

    def test_lange_set_zonder_titels(self):
        """In a DJ set the title stays the same: after two drops and three minutes a new calm part gets another
        world, and not sooner."""
        stuk = [("break", 32), ("groove", 64), ("build", 16), ("drop", 64), ("groove", 32)]
        _, _, sh = speel(stuk + stuk[:4])
        self.assertEqual(sh.fest.step, 0)
        _, _, sh = speel(stuk * 3 + stuk[:1])
        self.assertEqual(sh.fest.step, 1)

    def test_buurkleur_nooit_groen(self):
        for h in np.linspace(0, 1, 49):
            if 0.2 < h < 0.45:
                continue  # the cover itself is green
            q = colorsys.rgb_to_hsv(*festival.beside(colorsys.hsv_to_rgb(h, 1, 1)))[0]
            self.assertFalse(0.21 < q < 0.44, h)


class Beeld(unittest.TestCase):
    def test_gespaard_voor_de_drop(self):
        out, wat, _ = speel([("break", 64), ("groove", 64), ("build", 16), ("drop", 32)])
        licht = [deel(out, wat, q, 4).max(2) for q in ("break", "groove", "drop")]
        self.assertLess(licht[0].mean(), 0.75 * licht[1].mean())
        self.assertGreater(np.percentile(licht[2], 97), 0.85)
        self.assertLess(licht[0].max(), 0.75)

    def test_nooit_alles_in_een_klap(self):
        """The big hit at the end of a phrase also rolls from the middle outwards."""
        for heat in (0.6, 0.8, 0.98):
            for n in (3, 4, 6, 10):
                out, _, _ = speel([("groove", 64), ("build", 16), ("drop", 64), ("groove", 64)], n=n, heat=heat)
                v = out.max(2)
                self.assertLessEqual((((v[2:] - v[:-2]) > 0.3).sum(1) >= n).sum(), 1, (heat, n))

    def test_elke_lamp_leeft(self):
        for naam in ("break", "groove"):
            out, wat, _ = speel([(naam, 128)])
            self.assertGreater(np.ptp(deel(out, wat, naam, 8).max(2), axis=0).min(), 0.1, naam)

    def test_groepen(self):
        """In hard music lamps hit together in groups: there are always lamps doing exactly the same, and never all
        of them."""
        out, wat, _ = speel([("groove", 128)])
        v = deel(out, wat, "groove", 8).max(2)
        gelijk = np.array([len(np.unique(np.round(q, 2))) for q in v])
        self.assertLess(np.median(gelijk), 5)
        self.assertGreater((gelijk > 1).mean(), 0.9)

    def test_rustige_muziek_flitst_niet(self):
        for heat in (0.05, 0.2, 0.45):
            out, _, _ = speel([("groove", 96), ("break", 32), ("build", 16), ("drop", 32)], heat=heat, bpm=100)
            self.assertLess(np.abs(np.diff(out.max(2), axis=0)).max(), 0.12, heat)
            c = out.reshape(-1, 3)
            c = c[c.max(1) > 0.3]
            self.assertLess((c.min(1) > 0.6 * c.max(1)).mean(), 0.01)  # and no white

    def test_elk_aantal_lampen(self):
        for n in (1, 2, 3, 5, 6, 12, 30):
            out, wat, _ = speel([("break", 16), ("groove", 40), ("build", 8), ("drop", 40)], n=n)
            self.assertTrue(np.isfinite(out).all() and out.min() >= 0 and out.max() <= 1, n)
            self.assertGreater(deel(out, wat, "drop").max(2).max(0).min(), 0.3, n)

    def test_stilte_blijft_donker(self):
        """If the music holds its breath before the drop, everything goes out, in this style too."""
        S, sh = dict(config.DEFAULTS, running=True, lighting="festival"), Show(3)
        for i in range(500):
            c = Cue(t=i / 50, club=1.0, section="build", beat=int(i / 25), phase=i / 25 % 1, heat=0.95,
                    progress=min(1.0, i / 450), dark=i > 450)
            o = sh.render(c, 6, S, HOES)
        self.assertLess(o.max(), 0.02)


class Keuze(unittest.TestCase):
    def test_instelling(self):
        self.assertEqual(app.LOOK["lighting"], "own")
        self.assertEqual(app.clean(dict(lighting="festival")), dict(lighting="festival"))
        self.assertEqual(app.clean(dict(lighting="iets")), {})

    def test_vrij_blijft_wat_het_was(self):
        """The own style notices nothing of this layer."""
        a, _, _ = speel([("groove", 32), ("build", 8), ("drop", 16)])
        S = dict(config.DEFAULTS, running=True)
        self.assertEqual(S["lighting"], "own")
        sh, uit = Show(3), []
        for i in range(400):
            c = Cue(t=100 + i / 50, club=1.0, beat=int(i / 25), phase=i / 25 % 1, heat=0.95)
            uit.append(sh.render(c, 6, S, HOES))
        self.assertIsNone(sh.fest.new)

    def test_focus_gaat_voor(self):
        S, sh = dict(config.DEFAULTS, running=True, lighting="festival", focus=True, intensity=0.1), Show(3)
        for i in range(200):
            sh.render(Cue(t=i / 50, club=1.0, beat=int(i / 25), phase=i / 25 % 1, heat=0.95), 6, S, HOES)
        self.assertIsNone(sh.fest.new)


if __name__ == "__main__":
    unittest.main()
