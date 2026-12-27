"""The moving picture on the lamps, and the dark around a strobe (picture.py)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from picture import FIGURES, SAY
from show import Show
from tuning import Cue

S = dict(palette="auto", custom=[], saturation=1, bright=[0, 1], strobe=True, white=1.0, strobe_level=0.8,
        energy=0.8, panic=False, size="auto", intensity=1.3, lighting="own", lasers=True)


def play(sec=20, **q):
    show, out, bpm = Show(3), [], 140
    for i in range(sec * 50):
        t = i / 50
        x = t * bpm / 60
        c = dict(t=100 + t, beat=int(x), phase=x % 1, bpm=bpm, pulse=True, section="groove", drive=0.9, heat=1.0,
                club=0.9, level=0.8, power=0.8, song="a", weight=1.0)
        c.update({k: v(t) if callable(v) else v for k, v in q.items()})
        out.append(show.render(Cue(**c), 6, S))
    return np.array(out).max(2), show


class Beeld(unittest.TestCase):

    def test_elke_figuur_beweegt_en_past(self):
        show = Show(1)
        show.reset(6)
        for name in {k for f in FIGURES.values() for k in f}:
            self.assertIn(name, SAY)
            for n in (1, 2, 3, 6, 10):
                v = np.array([show.figure(name, n, x / 25, 0.8) for x in range(800)])
                self.assertEqual(v.shape, (800, n))
                self.assertTrue(np.isfinite(v).all() and v.min() >= 0, name)
                self.assertGreater(np.ptp(v, axis=0).min(), 0.3, name)

    def test_strobe_met_weinig_lampen_en_de_rest_donker(self):
        L, _ = play(4, section="drop", big=True, since_drop=lambda t: t, since_kick=0.1)
        peak = L[10:75]
        self.assertLessEqual(int((peak > 0.15).sum(1).max()), 2)
        self.assertGreater(float((peak.max(1) < 0.1).mean()), 0.15)
        self.assertGreater(float(peak.max()), 0.6)

    def test_ingehouden_stuk_flitst_amper(self):
        jumps = lambda L: float((np.diff(L, axis=0) > 0.25).sum()) / (len(L) / 50)
        full, held = jumps(play(power=0.85)[0]), jumps(play(power=0.35, drive=0.5)[0])
        self.assertLess(held, 0.5 * full)

    def test_strobes_op_het_podium_werken_ook_met_lasers(self):
        show, c = Show(1), Cue(t=100, section="drop", since_drop=0.5, bpm=140, heat=1.0, drive=0.9, weight=1.0)
        self.assertGreater(show.extra.step(c, S, 0, 1.0)[4], 70)


class GeenGetril(unittest.TestCase):

    def run_steady(self, levels, free=False):
        sh = Show(1)
        sh.picture_reset(1)
        return np.array([sh.steady(np.full((1, 3), v), 5 + i / 50, 0.02, np.array([free])).max()
                for i, v in enumerate(levels)])

    def test_getril_verdwijnt(self):
        """Eight times per second up and down is no picture, but a fault you see."""
        out = self.run_steady([0.5 + 0.12 * (i // 3 % 2) for i in range(100)])
        self.assertLess(np.abs(np.diff(out[25:])).sum(), 0.5 * 0.12 * 25)

    def test_de_beat_blijft(self):
        """A hit on every beat at 150 bpm comes through in full, and at once."""
        out = self.run_steady([0.95 * np.exp(-(i % 20) / 6) for i in range(200)])
        self.assertTrue((out[20::20] > 0.9).all())

    def test_strobe_blijft_strobe(self):
        x = [0.95 * (i // 3 % 2) for i in range(60)]
        np.testing.assert_allclose(self.run_steady(x, True), x)

    def test_laag_komt_en_gaat_geleidelijk(self):
        """Music that hovers around the limit switches the picture on and off: the glow may not jump with it."""
        sh = Show(1)
        sh.picture_reset(4)
        sh.image = lambda cue, n, pal, room: np.full((n, 3), 0.9 * room)
        cue, was = type("C", (), {})(), None
        for i in range(300):
            cue.t = 5 + i / 50
            now = sh.paint(cue, 4, None, np.full((4, 3), 0.4), i // 15 % 2 == 0, 1.0 if i // 7 % 2 else 0.35).max()
            if was is not None:
                self.assertLess(abs(now - was), 0.1)
            was = now


if __name__ == "__main__":
    unittest.main()
