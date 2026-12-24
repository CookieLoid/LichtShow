"""The other lamps on the stage: each kind does what it is meant for, and only then."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app
import config
import preview
from fixtures import FASTEST, NAMES, Fixtures
from show import Show
from tuning import Cue

BAR, LICHT, KANTEL, PER_TEL, FLITS, WIE, BLIND, TRAAG, BOL, FONKEL = range(10)
NUMMER = [("break", 32), ("groove", 64), ("build", 32), ("drop", 64), ("break", 32)]


def speel(delen=NUMMER, heat=0.95, bpm=128, donker=0, **s):
    f, S, uit, start = Fixtures(1), dict(config.DEFAULTS, **s), [], 0
    for naam, tellen in delen:
        for i in range(int(tellen * 60 / bpm * 50)):
            x = i / 50 * bpm / 60
            hard = naam in ("groove", "drop")
            c = Cue(t=(start + x) * 60 / bpm, section=naam, beat=int(start + x), phase=(start + x) % 1, bpm=bpm,
                    heat=heat, drive=0.9 if hard else 0.1, power=0.9 if hard else 0.3,
                    since_drop=x * 60 / bpm if naam == "drop" else 99.0,
                        progress=x / tellen if naam == "build" else 0.0, dark=naam == "build" and x > tellen - donker)
            uit.append((naam, x, f.step(c, S)))
        start += tellen
    return uit


def deel(uit, naam, k, van=0, tot=1e9):
    return [r[k] for d, x, r in uit if d == naam and van <= x < tot]


class Taak(unittest.TestCase):
    def test_blinder_kort_en_zeldzaam(self):
        """Open when the drop hits and at the end of a long phrase; otherwise closed. Never longer than a few beats.
        """
        uit = speel()
        self.assertGreater(max(deel(uit, "drop", BLIND, 0, 0.5)), 90)
        self.assertGreater(max(deel(uit, "drop", BLIND, 31, 32)), 60)
        self.assertLess(max(deel(uit, "drop", BLIND, 8, 30)), 5)
        for naam in ("groove", "build"):
            self.assertEqual(max(deel(uit, naam, BLIND)), 0, naam)
        self.assertLess(sum(r[BLIND] > 20 for _, _, r in uit) / len(uit), 0.05)

    def test_blinder_in_pop_warm_en_traag(self):
        uit = speel([("break", 32), ("groove", 64)], heat=0.4, bpm=110)
        v = deel(uit, "groove", BLIND)
        self.assertGreater(max(v), 30)
        self.assertLess(max(b - a for a, b in zip(v, v[1:])), 6)
        # in heel zachte muziek blijft hij dicht
        self.assertEqual(max(r[BLIND] for _, _, r in speel(heat=0.1)), 0)

    def test_stroboscoop_hoort_bij_spanning(self):
        uit = speel()
        self.assertEqual(max(deel(uit, "break", FLITS)), 0)
        self.assertEqual(max(deel(uit, "build", FLITS, 0, 15)), 0)
        tempo = deel(uit, "build", PER_TEL, 16.5)
        self.assertEqual(sorted(set(tempo)), [1, 2, 4])
        self.assertEqual(tempo, sorted(tempo))  # the build-up only speeds up
        self.assertGreater(min(deel(uit, "drop", FLITS, 0, 3.9)), 60)
        self.assertEqual(max(deel(uit, "drop", FLITS, 5, 13.9)), 0)
        self.assertLess(sum(r[FLITS] > 0 for _, _, r in uit) / len(uit), 0.2)

    def test_nooit_te_snel(self):
        for bpm in (90, 128, 150, 175, 210):
            self.assertLessEqual(max(r[PER_TEL] for _, _, r in speel(bpm=bpm)) * bpm / 60, FASTEST, bpm)

    def test_flitsen_uit(self):
        """Without flash light and in calm music nothing flashes, not even the globes."""
        for kw in (dict(strobe=False), dict(heat=0.45), dict(heat=0.1)):
            uit = speel(**kw)
            self.assertEqual(max(max(r[FLITS], r[FONKEL]) for _, _, r in uit), 0, kw)
            v = [r[BLIND] for _, _, r in uit]
            self.assertLess(max(b - a for a, b in zip(v, v[1:])), 8, kw)

    def test_bollen_zijn_sfeer(self):
        uit = speel()
        rust, bouw, drop = max(deel(uit, "break", BOL, 8)), deel(uit, "build", BOL)[-1], deel(uit, "drop", BOL, 8)[-1]
        self.assertGreater(rust, 1.5 * drop)
        self.assertLess(bouw, 0.5 * rust)
        self.assertGreater(max(deel(uit, "drop", FONKEL, 1, 8)), 90)
        self.assertEqual(max(deel(uit, "break", FONKEL, 8, 30)), 0)

    def test_ledbar_beweegt_mee(self):
        uit = speel()
        gem = lambda q: sum(q) / len(q)
        self.assertLess(gem(deel(uit, "break", LICHT, 8)), 0.7 * gem(deel(uit, "groove", LICHT, 8)))
        self.assertGreater(gem(deel(uit, "drop", LICHT, 2)), gem(deel(uit, "groove", LICHT, 8)))
        self.assertEqual({NAMES[k] for k in deel(uit, "build", BAR)}, {"rise"})
        # in the build-up upwards and closed, in the drop over the audience
        self.assertGreater(gem(deel(uit, "drop", KANTEL, 4)), 2 * deel(uit, "build", KANTEL)[-1])
        self.assertGreater(len(set(deel(uit, "groove", BAR))), 2)  # not the same for a long stretch

    def test_koppen_die_hun_eigen_weg_gaan(self):
        """Now and then each head of a LED bar moves separately, but mostly they move together, and never in calm
        parts or a build-up."""
        solo, alles = 0, 0
        for z in range(30):
            f = Fixtures(z)
            for i in range(0, 64 * 4):
                for deel_, fel in (("groove", 0.9), ("drop", 0.9)):
                    r = f.step(Cue(t=i * 0.5 + z * 1000, club=1.0, section=deel_, heat=fel, drive=0.9, beat=i,
                            bpm=120),
                            dict(config.DEFAULTS, running=True))
                    solo += NAMES[r[0]] == "solo"
                    alles += 1
        self.assertTrue(0.03 < solo / alles < 0.3, solo / alles)
        for deel_, fel in (("break", 0.9), ("build", 0.9), ("groove", 0.3)):
            f = Fixtures(1)
            namen = {NAMES[f.step(Cue(t=i * 0.5, club=1.0, section=deel_, heat=fel, drive=0.9, beat=i, bpm=120),
                    dict(config.DEFAULTS, running=True))[0]]
                    for i in range(400)}
            self.assertNotIn("solo", namen, deel_)

    def test_adem_voor_de_drop(self):
        uit = speel(donker=2)
        for d, x, r in uit:
            if d == "build" and x > 30.2:
                self.assertEqual((r[LICHT], r[FLITS], r[BLIND], r[BOL], r[FONKEL]), (0, 0, 0, 0, 0))


class Doorsturen(unittest.TestCase):
    def test_bij_het_podium(self):
        sh = Show(2)
        sh.render(Cue(t=1, club=1.0), 6, dict(config.DEFAULTS, running=True))
        self.assertEqual(len(sh.extra.now), 10)
        self.assertEqual(preview.scene(Cue(), extra=sh.extra.now)[9], sh.extra.now)
        self.assertIsNone(preview.scene(Cue())[9])


if __name__ == "__main__":
    unittest.main()
