"""Dubstep: melodic, then everything at once, and calm again. Other music notices nothing."""
import os
import sys
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
import surge
from tuning import Cue, GENTLE

VERSE, BUILD, HOLE, DROP = (0.05, 0.25, 0.12), (0.1, 0.05, 0.5), (0.01, 0.002, 0.05), (0.12, 0.8, 0.6)
#        seconds of each part: verse, build-up, hole, drop, verse, build-up, hole, drop
SONG = [(30, VERSE), (14, BUILD), (1, HOLE), (24, DROP), (24, VERSE), (14, BUILD), (1, HOLE), (24, DROP)]


def music(parts, wobble=0.0):
    F, rng = [], np.random.default_rng(1)
    for secs, (loud, bass, high) in parts:
        n = int(secs * 50)
        x = np.zeros((n, 21), np.float32)
        x[:, 0], x[:, 1], x[:, 4] = loud, bass, high
        if wobble and bass > 0.5:
            x[:, 1] *= 1 - wobble * (0.5 + 0.5 * np.sin(np.arange(n) / 50 * 2 * np.pi * 3))
        F.append(x * rng.uniform(0.95, 1.05, (n, 1)))
    return np.concatenate(F)


class Verloop(unittest.TestCase):
    def test_vindt_drops_en_rust(self):
        for wobble in (0.0, 0.8):
            parts, drops = surge.course(music(SONG, wobble))
            self.assertEqual(len(drops), 2, drops)
            for d, real in zip(drops, (45, 108)):
                self.assertLess(abs(d - real), 0.1)
            self.assertTrue((parts[480:660] == surge.FULL).all(), "stays full during the drop")
            self.assertLess(parts[750:900].max(), surge.FULL, "calms down in the verse")

    def test_beat_die_invalt_is_geen_drop(self):
        _, drops = surge.course(music([(30, (0.01, 0.02, 0.05)), (1, HOLE), (30, (0.06, 0.5, 0.2))]))
        self.assertEqual(drops, [])

    def test_stilte_en_vreemde_invoer(self):
        for F in (np.zeros((3000, 21)), np.zeros((3, 21)), np.zeros((0, 21))):
            self.assertEqual(surge.course(F)[1], [])


class VolOpZichzelf(unittest.TestCase):
    def test_vol_zonder_aanloop(self):
        """A song that is simply loud from some moment on goes full out within a few seconds, without any build-up."""
        s, near = surge.Surge(), []
        old, surge.sounds_full = surge.sounds_full, lambda f: 1.0 if f[:, 0].mean() > 0.1 else 0.2
        try:
            for row in range(0, 1500, 5):
                s.step(music([(0.1, VERSE if row < 750 else DROP)]))
                near.append(s.part)
        finally:
            surge.sounds_full = old
        self.assertLess(max(near[60:148]), surge.FULL)
        self.assertEqual(set(near[150 + 35:]), {surge.FULL})

    def test_het_model_hoort_het_verschil(self):
        self.assertGreater(surge.sounds_full(music([(2, DROP)])), surge.sounds_full(music([(2, VERSE)])) + 0.1)
        self.assertEqual(surge.sounds_full(np.zeros((10, 21))), 0.5)
        self.assertTrue(np.isfinite(surge.sounds_full(np.zeros((100, 21)))))

    def test_achteraf_klopt_het_vanaf_het_begin(self):
        parts, _ = surge.course(music([(20, VERSE), (30, DROP), (20, VERSE)]))
        self.assertTrue((parts[215:485] == surge.FULL).all())
        self.assertLess(parts[520:680].max(), surge.FULL)


class Sturen(unittest.TestCase):
    def test_eerste_drop_kan_er_nog_boven(self):
        """A loud verse already flashes, but leaves room for the first drop."""
        want = [surge.steer(Cue(bounce=1.0, course=surge.FULL, fell=q, section="groove", bpm=140), 0.5)[0]
                for q in (surge.NEVER, surge.NEVER - 1, 2.0)]
        self.assertGreaterEqual(want[0], 0.7)
        self.assertGreater(want[1], want[0] + 0.1)
        self.assertEqual(want[1], want[2])

    def test_andere_muziek_merkt_niets(self):
        c = Cue(section="groove", course=surge.CALM, fell=1.0, bounce=0.0)
        self.assertEqual(surge.steer(c, 0.8), (0.8, 0.01))
        self.assertEqual(c.section, "groove")

    def test_drop_gaat_meteen_open_en_couplet_blijft_zacht(self):
        c = Cue(section="break", course=surge.FULL, fell=0.1, bounce=1.0, bpm=140)
        heat, up = surge.steer(c, 0.1)
        self.assertEqual(c.section, "drop")
        self.assertGreater(heat, 0.8)
        self.assertGreaterEqual(up, 0.1)
        c = Cue(section="groove", course=surge.CALM, fell=30.0, bounce=1.0, bpm=140)
        self.assertLess(surge.steer(c, 0.9)[0], GENTLE)
        self.assertEqual(c.section, "break")

    def test_gekend_nummer_bouwt_op_naar_de_drop(self):
        c = Cue(section="break", course=surge.MID, fell=60.0, falls=2.0, bounce=1.0, bpm=140)
        surge.steer(c, 0.5)
        self.assertEqual((c.section, c.to_drop, c.flash), ("build", 2.0, True))


if __name__ == "__main__":
    unittest.main()
