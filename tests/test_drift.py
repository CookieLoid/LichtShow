"""Music that speeds up or slows down (drift.py), and drops that are not big (marks.py, library.py)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import analysis
import features
import library
import marks
from synth import techno
from tuning import SMALL


def stretched(rate):
    """The test song with another speed at every moment. Returns the sound features and the real beats (s)."""
    x, _ = techno(130)
    F = features.Extractor().feed(x)
    n = len(F)
    src = np.cumsum(rate(np.arange(n) / n))
    src = src[src < n - 1]
    i, a = src.astype(int), (src % 1)[:, None]
    beats = np.arange(0, n / 50 - 1, 60 / 130)
    return (F[i] * (1 - a) + F[i + 1] * a).astype(np.float32), np.interp(beats * 50, src, np.arange(len(src))) / 50


class Versnellen(unittest.TestCase):

    def hit(self, rate):
        F, real = stretched(rate)
        found = np.array(analysis.analyse_track(F)["beats"])
        # outside the break, where nothing hits on the beat
        real = np.r_[real[8:60], real[100:150]]
        return float((np.abs(found[None] - real[:, None]).min(1) < 0.07).mean())

    def test_vast_tempo_blijft_precies(self):
        self.assertGreater(self.hit(np.ones_like), 0.95)

    def test_versnelt_geleidelijk(self):
        self.assertGreater(self.hit(lambda t: 1 + 0.25 * t), 0.85)

    def test_vertraagt_geleidelijk(self):
        self.assertGreater(self.hit(lambda t: 1.15 - 0.25 * t), 0.85)

    def test_tempo_van_dit_moment(self):
        F, _ = stretched(lambda t: 1 + 0.25 * t)
        a = analysis.analyse_track(F)
        e = library.Entry(dict(id="x", title="", artist="", source="bestand", genre="Techno", analysis=a), "")
        e._F = F
        first, last = e.cue(8.0)["bpm"], e.cue(a["dur"] - 8)["bpm"]
        self.assertGreater(last, 1.12 * first)


class KleineDrop(unittest.TestCase):

    def test_geen_grote_belofte(self):
        x, _ = techno(130)
        F = features.Extractor().feed(x)
        a = analysis.analyse_track(F)
        self.assertTrue(a["drops"])
        for weight, big in ((1.0, True), (SMALL - 0.1, False)):
            e = library.Entry(dict(id="x", title="", artist="", source="bestand", genre="Techno", analysis=a), "")
            e._F, e.weights = F, [weight] * len(a["drops"])
            d = a["drops"][0]
            self.assertEqual(e.cue(d + 1)["section"] == "drop", big)
            before = [e.cue(d - q) for q in (0.3, 1, 2)]
            self.assertEqual(any(c["flash"] and c["section"] == "build" for c in before), big)
            self.assertEqual(any(c["to_drop"] is not None for c in before), big)


class HoeGroot(unittest.TestCase):

    def song(self, levels):
        """Five parts of 16 s: calm, drop, calm, drop, calm. `levels`: how loud both drops are; the bass always returns
        in full."""
        n = 16 * 50
        F = np.zeros((5 * n, 21), np.float32)
        for k, v in enumerate((0.35, levels[0], 0.35, levels[1], 0.35)):
            F[k * n:(k + 1) * n, 0] = v
            F[k * n:(k + 1) * n, 1] = 0.8 if k % 2 else 0.1
            F[k * n:(k + 1) * n:24, 5:9] = 1.0 if k % 2 else 0.2
        return F, dict(bpm=125.0, drops=[16.0, 48.0])

    def test_alleen_de_volste_drop_is_groot(self):
        """Bass that returns while the song stays far below its fullest is only the beat again."""
        small, big = marks.weights(*self.song((0.68, 1.0)))
        self.assertLess(small, SMALL)
        self.assertGreater(big, 0.8)

    def test_gelijke_drops_zijn_allebei_groot(self):
        self.assertGreater(min(marks.weights(*self.song((1.0, 0.95)))), 0.8)

    def test_beste_drop_telt_ook_als_iets_anders_voller_is(self):
        F, a = self.song((0.8, 0.8))
        F[64 * 50:, 0] = 1.0
        self.assertGreater(min(marks.weights(F, a)), SMALL)


if __name__ == "__main__":
    unittest.main()
