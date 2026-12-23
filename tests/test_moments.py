import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import moments
from show import Cue, Show

S = dict(palette="auto", custom=[], saturation=1, bright=[0.02, 1], strobe=True, white=1.0, strobe_level=0.4, energy=0.9, panic=False, size="auto")


def calm(sec=20):
    F = np.zeros((sec * 50, 21), np.float32)
    F[:, 0], F[:, 2], F[:, 3], F[:, 4] = 0.05, 0.12, 0.14, 0.06
    return F


def play(n=6, sec=8, **at):
    sh, out = Show(1), []
    for i in range(sec * 50):
        t = i / 50
        out.append(sh.render(Cue(t=t, heat=0.1, club=0.3, drive=0.1, force=0.1, section="break", bpm=100, beat=int(t / 0.6), phase=t / 0.6 % 1, **{k: f(t) for k, f in at.items()}), n, S).max(1))
    return np.array(out)


class Moments(unittest.TestCase):
    def test_zwellende_stem(self):
        F = calm()
        self.assertEqual(moments.bloom(F).max(), 0)
        F[600:680, 3] = 0.4
        b = moments.bloom(F)
        self.assertGreater(b[600:680].max(), 0.6)
        self.assertEqual(b[:600].max(), 0)
        F[600:680, 1] = 0.6                         # met een beat eronder is het gewoon de muziek
        self.assertLess(moments.bloom(F)[620:680].max(), 0.3)

    def test_lange_toon(self):
        F = calm()
        F[:, 5:9] = 0.02
        F[::12, 5:9] = 0.5                          # getokkel
        self.assertLess(moments.held(F)[200:].max(), 0.2)
        F[600:680, 5:9] = 0.0                       # de toon blijft, het getokkel valt weg
        F[600:680, 3] = 0.18
        self.assertGreater(moments.held(F)[600:680].max(), 0.6)

    def test_hardrock_is_vlugger_maar_flitst_niet(self):
        import genre
        self.assertEqual((genre.edge(["hard rock"]), genre.edge(["folk"]), genre.edge(["rap"]), genre.edge([])), (1.0, 0.0, 0.0, 0.0))
        F = calm()
        self.assertEqual(moments.wall(F).max(), 0)
        F[:, 3:5] = 0.7
        self.assertEqual(moments.wall(F)[-1], 1)
        rust, rock = (play(sec=16, edge=lambda t: e, wall=lambda t: 1.0) for e in (0.0, 1.0))
        self.assertGreater(np.abs(np.diff(rock, axis=0)).sum(), 1.6 * np.abs(np.diff(rust, axis=0)).sum())
        self.assertLess(np.diff(rock, axis=0).max(), 0.12)

    def test_drumsolo_maar_geen_vaste_beat(self):
        F = calm(40)
        self.assertEqual(moments.drums(F), [])
        for i in (800, 815, 830, 845):
            F[i, 5:7], F[i:i + 8, 1:3] = 0.6, 0.6
        self.assertGreaterEqual(len(moments.drums(F)), 3)
        G = calm(60)
        for i in range(200, 3000, 25):
            G[i, 5:7], G[i:i + 8, 1:3] = 0.6, 0.6
        self.assertEqual([i for i, w in moments.drums(G) if i > 1000], [])

    def test_helft_of_alle_lampen_gaan_zacht_open(self):
        for kracht, laag, hoog in ((0.5, 2, 4), (1.0, 5, 6)):
            L = play(bloom=lambda t: kracht if 5 < t < 6 else 0.0)
            rust, open_ = L[230:250].mean(0), L[250:380].max(0)
            self.assertTrue(laag <= (open_ - rust > 0.2).sum() <= hoog, (kracht, open_ - rust))
            self.assertLess(np.diff(L[250:380], axis=0).max(), 0.06)          # nooit een flits

    def test_drumsolo_tikt_lamp_per_lamp(self):
        def drum(t):
            k = int((t - 5) / 0.25)
            return (k, (t - 5) % 0.25, 0.9) if 5 <= t < 6.5 else None
        stil, L = play(), play(drum=drum)
        self.assertGreater((L[250:340].max(0) - L[250:340].min(0) > 0.3).sum(), 3)
        bereik = lambda X: (X[250:340].max(0) - X[250:340].min(0)).mean()
        self.assertGreater(bereik(L), 2 * bereik(stil))
        self.assertGreater(L[250:340].max(), 0.75)
        self.assertLessEqual(max((np.diff(L[i:i + 6], axis=0).sum(0) > 0.2).sum() for i in range(250, 335)), 2)


if __name__ == "__main__":
    unittest.main()
