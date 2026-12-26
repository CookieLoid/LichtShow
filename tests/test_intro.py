"""The end of an intro, where only the beat starts, is not a drop. With a leap in volume or a build-up it is one."""
import os
import sys
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
import hearing
import structure
from features import FPS, NF

PER, START = 0.5, 16.0  # 120 bpm, and an intro of 32 beats


def song(before, rise=False):
    """A minute of features: an intro this loud, then a groove at full volume. rise: ever more hits and high tones."""
    n, i = 60 * FPS, int(START * FPS)
    F = np.full((n, NF), 0.02, np.float32)
    F[:, 0] = np.where(np.arange(n) < i, before, 1.0)
    F[i:, 1] = 1.0
    F[i::25, 5:9] = 1.0
    F[:i:25, 7:9] = 0.4
    if rise:
        up = np.linspace(0, 1, i // 2)
        F[i // 2:i, 3:5] = up[:, None]
        F[i // 2:i:3, 6:9] = up[::3, None]
    return F


class Intro(unittest.TestCase):
    def known(self, F, start=START):
        return structure.just_begins(F, start, PER, np.zeros(len(F) // 5))

    def test_known_song(self):
        self.assertTrue(self.known(song(0.6)), "only the beat starts")
        self.assertFalse(self.known(song(0.2)), "the volume leaps up")
        self.assertFalse(self.known(song(0.6, rise=True)), "a real build-up")

    def test_tense_all_along(self):
        """Techno often starts full of hits: that is no build-up, unless the volume doubles."""
        for before, begins in ((0.6, True), (0.4, False)):
            F = song(before)
            F[:int(START * FPS):6, 6:9] = 1.0
            F[:int(START * FPS), 3:5] = 0.5
            self.assertGreater(structure.tension_parts(F)[20:150].mean(), 0.42)
            self.assertEqual(self.known(F), begins, before)

    def test_only_at_the_start(self):
        self.assertFalse(structure.just_begins(song(0.6), START, 0.2, np.zeros(600)), "80 beats: no intro any more")
        self.assertFalse(structure.just_begins(song(0.6), START, PER, np.ones(600)), "it was already going hard")

    def heard(self, F, omen):
        lv = hearing.Live()
        lv.F, lv.count, lv.base, lv.period = F[:int(START * FPS) + 15], int(START * FPS) + 15, 0.0, PER * FPS
        lv.brain.omen = lambda: np.full(7, omen)
        lv._drop(dict(big=True, at=START, was=dict(section="break")))
        return lv.section

    def test_first_listen(self):
        self.assertEqual(self.heard(song(0.6), 0.1), "groove")
        self.assertEqual(self.heard(song(0.2), 0.1), "drop")
        self.assertEqual(self.heard(song(0.6), 0.6), "drop")


if __name__ == "__main__":
    unittest.main()
