import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import moments
from show import Cue, Show

S = dict(palette="auto", custom=[], saturation=1, bright=[0.02, 1], strobe=True, white=1.0, strobe_level=0.4,
        energy=0.9, panic=False, size="auto")


def calm(sec=20):
    F = np.zeros((sec * 50, 21), np.float32)
    F[:, 0], F[:, 2], F[:, 3], F[:, 4] = 0.05, 0.12, 0.14, 0.06
    return F


def play(n=6, sec=8, **at):
    sh, out = Show(1), []
    for i in range(sec * 50):
        t = i / 50
        out.append(
                sh.render(Cue(t=t, heat=0.1, club=0.3, drive=0.1, force=0.1, section="break", bpm=100,
                beat=int(t / 0.6), phase=t / 0.6 % 1, **{k: f(t) for k, f in at.items()}),
                n, S).max(
                1))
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
        self.assertEqual((genre.edge(["hard rock"]), genre.edge(["folk"]), genre.edge(["rap"]), genre.edge([])),
                (1.0, 0.0, 0.0, 0.0))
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


class Zweven(unittest.TestCase):
    def pad(self, tikken=False):
        """Lange, in elkaar vloeiende tonen; met `tikken` erbij scherpe aanslagen en een hihat."""
        i = np.arange(2000)
        F = np.zeros((2000, 21), np.float32)
        F[:, 0], F[:, 2], F[:, 3], F[:, 6] = 0.2, 0.3 + 0.03 * np.sin(i / 40), 0.2 + 0.02 * np.sin(i / 55), 0.1
        if tikken:
            F[:, 2:4] *= np.exp(-(i % 12) / 4)[:, None]
            F[::12, 8] = F[1::12, 8] = 0.6
        return F

    def test_herkent_lange_tonen(self):
        self.assertGreater(moments.airy(self.pad())[-1], 0.8)
        self.assertLess(moments.airy(self.pad(True)).max(), 0.1)
        self.assertEqual(moments.airy(np.zeros((2000, 21), np.float32)).max(), 0)        # stilte zweeft niet
        self.assertEqual(moments.airy(np.zeros((3, 21), np.float32)).max(), 0)

    def licht(self, air, n=6, heat=0.15, power=0.6):
        sh, out = Show(3), []
        s = dict(S, bright=[0.0, 1.0])
        for i in range(3000):
            t = i / 50
            out.append(
                    sh.render(Cue(t=100 + t, song="x", beat=int(t * 1.5), phase=t * 1.5 % 1, bpm=90, heat=heat,
                    level=0.6, power=power, force=0.4, drive=0.2, club=0.2, air=air),
                                 n, s, [(1, .2, .1), (.1, .3, 1), (.8, .1, 1)], None).max(1))
        return np.array(out)[750:], sh

    def test_golf_door_de_kamer(self):
        for n in (1, 2, 6, 12):
            out, sh = self.licht(1.0, n)
            self.assertTrue(np.isfinite(out).all())
            self.assertGreater(np.ptp(out, 0).min(), 0.25)                    # elke lamp doet mee
            self.assertLess(np.abs(np.diff(out, axis=0)).max(), 0.06)         # en nooit met een sprong
            if n > 2:
                self.assertLess((out > 0.7).all(1).mean(), 0.01)              # nooit de hele kamer voluit
                self.assertGreater(np.ptp(out, 1).mean(), 0.2)                # genoeg donker ertussen
        self.assertEqual(sh.doing(Cue(t=0, heat=0.15)), "Drifting along with the music")

    def test_krachtiger_is_voller(self):
        self.assertGreater(self.licht(1.0, power=0.9)[0].mean(), 1.2 * self.licht(1.0, power=0.1)[0].mean())

    def test_dansmuziek_zweeft_niet(self):
        self.assertTrue(np.array_equal(self.licht(1.0, heat=0.9)[0], self.licht(0.0, heat=0.9)[0]))

    def test_hele_kamer_is_zeldzaam(self):
        """Zwelt een stem telkens opnieuw aan, dan gaat enkel de eerste keer de hele kamer open; daarna neemt telkens een andere helft het over."""
        sh, s, sets = Show(3), dict(S, bright=[0.0, 1.0]), []
        for i in range(1000):
            t = i / 50
            sh.render(Cue(t=100 + t, song="x", beat=int(t * 1.5), phase=t * 1.5 % 1, bpm=90, heat=0.1, level=0.4,
                    power=0.4, bloom=1.0 if 5 <= t and t % 5 < 1 else 0.0),
                    6, s, [(1, .2, .1), (.1, .3, 1)], None)
            if t > 5 and abs(t % 5 - 1.5) < 0.01:
                sets.append(frozenset(sh.bl_order[:sh.bl_n]))
        self.assertEqual([len(q) for q in sets], [6, 3, 3])
        self.assertFalse(sets[1] & sets[2])


if __name__ == "__main__":
    unittest.main()
