"""Dubstep: the light bounces with the bass and springs back; other music notices nothing."""
import os
import sys
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
from bounce import bouncy, sniff, wub
from config import DEFAULTS
from show import Show
from tuning import Cue

PAL = [(1, .2, .1), (.1, .3, 1), (.8, .1, 1)]


def play(growl, n=6, bounce=1.0, section="groove", secs=8, heat=0.9, **settings):
    sh, s, out = Show(3), dict(DEFAULTS, running=True, **settings), []
    for i in range(secs * 50):
        t = i / 50
        b = t * 140 / 60
        out.append(sh.render(Cue(t=100 + t, song="x", bpm=140.0, beat=int(b), phase=b % 1, section=section, club=0.9,
                gap=0.0, level=0.8, power=0.9, since_drop=20.0 + t, heat=heat, bounce=bounce, wub=growl(t)),
                n, s, PAL, None).max(1))
    return np.array(out), sh


def stroke(t):
    """A short stroke of the bass every two seconds."""
    return 1.0 if t % 2 < 0.12 else 0.0


class OpGehoor(unittest.TestCase):
    def test_naam_gaat_voor(self):
        """What it sounds like only counts when no name says that it is something else."""
        self.assertEqual(bouncy([], None, True), 1.0)
        self.assertEqual(bouncy(["electronic"], None, True), 1.0)
        for name in ("hardstyle", "Pop", "Hip-Hop", "Drum & Bass", "Industrial"):
            self.assertEqual(bouncy([name], None, True), 0.0, name)
        self.assertEqual(bouncy(["Pop", "Dubstep"], None, True), 1.0)
        self.assertEqual(bouncy(["electronic"], None, False), 0.0)

    def test_stil_en_kort_is_geen_dubstep(self):
        for F in (np.zeros((0, 21)), np.zeros((100, 21)), np.zeros((3000, 21))):
            self.assertFalse(bool(sniff(F)))


class Veren(unittest.TestCase):
    def test_slaat_door_en_kaatst_terug(self):
        o, _ = play(stroke)
        at, sides = np.linspace(-1, 1, 6), []
        for k in (2, 3):  # after a stroke the light is on one side, half a beat later on the other
            q = o[100 * k:100 * k + 60]
            z = (q * at).sum(1) / (q.sum(1) + 1e-6)
            first = np.sign(z[4])
            sides.append(first)
            self.assertGreater(abs(z[4]), 0.2)
            self.assertLess((z[10:24] * first).min(), -0.1, "no rebound")
        self.assertNotEqual(*sides, "the next stroke goes the other way")

    def test_licht_volgt_de_grom(self):
        growl = lambda t: 0.5 + 0.5 * np.sin(2 * np.pi * 3.5 * t)
        o, _ = play(growl)
        x = np.array([growl(i / 50) for i in range(len(o))])[100:]
        L = o.mean(1)[100:]
        r = max(np.corrcoef(x[:len(x) - d], L[d:])[0, 1] for d in range(1, 5))
        print("volgt de grom: %.2f" % r)
        self.assertGreater(r, 0.6)

    def test_een_lamp_flikkert_nooit(self):
        """However fast the bass growls: one lamp swells at most about four times per second, also at High."""
        for hz in (4, 7, 10):
            for stand in (1.0, 1.3):
                o, _ = play(lambda t: 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * hz * t)), intensity=stand)
                for x in o.T:
                    at, low, high, up = [], x[0], x[0], False
                    for i, v in enumerate(x):
                        if up:
                            high = max(high, v)
                            if high - v >= 0.2:
                                up, low = False, v
                        else:
                            low = min(low, v)
                            if v - low >= 0.2:
                                up, high = True, v
                                at.append(i / 50)
                    at = np.array(at)
                    most = max((((at >= t) & (at < t + 1)).sum() for t in at), default=0)
                    self.assertLessEqual(most, 5, (hz, stand))
                    self.assertLessEqual(len(at) / 8, 4.0, (hz, stand))

    def test_andere_muziek_en_rustige_stand_merken_niets(self):
        for k in (dict(bounce=0.0), dict(section="break"), dict(heat=0.1), dict(strobe=False)):
            self.assertLess(play(stroke, secs=3, **k)[1].bounce_level, 0.02, k)

    def test_elk_aantal_lampen(self):
        for n in (1, 2, 3, 10, 50):
            o, _ = play(stroke, n=n, secs=4)
            self.assertTrue(np.isfinite(o).all() and o.max() <= 1 and o.max() > 0.4, n)
        self.assertFalse((play(stroke)[0].min(1) > 0.6).any(), "never everything at once")

    def test_herkennen(self):
        self.assertEqual([bouncy(["Dubstep"]), bouncy([], "dubstep"), bouncy(["future bass"]), bouncy(["techno"])],
                [1.0, 1.0, 0.5, 0.0])
        F = np.zeros((300, 21), np.float32)
        F[:, 1:3] = (0.5 + 0.5 * np.sin(np.arange(300) / 3))[:, None]
        w = [wub(F, i) for i in range(150, 300)]
        self.assertTrue(min(w) < 0.1 and max(w) > 0.9)
        self.assertEqual(wub(F, 3), 0.0)


if __name__ == "__main__":
    unittest.main()
