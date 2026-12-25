"""Quicker sums must give exactly the same answer, otherwise the light would change."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import features
import maths
import surge


class Vlug(unittest.TestCase):
    def test_percentile_is_numpys(self):
        r = np.random.default_rng(3)
        for _ in range(3000):
            shape = (int(r.choice([1, 2, 3, 12, 50, 133, 500])), 3, 2)[:r.integers(1, 4)]
            a = np.round(r.random(shape), int(r.integers(1, 9))).astype(r.choice(["f4", "f8"]))
            q = [int(v) for v in r.integers(0, 101, 3)]
            q = q if r.random() < 0.4 else q[0]
            axis = None if r.random() < 0.3 else int(r.integers(0, len(shape)))
            x, y = maths.percentile(a, q, axis=axis), np.percentile(a, q, axis=axis)
            self.assertEqual((x.dtype, x.shape), (y.dtype, y.shape))
            self.assertTrue(np.array_equal(x, y), (shape, q, axis))

    def test_silence_leaves_no_trace(self):
        noise = np.random.default_rng(4).normal(0, 0.1, 22050)
        e = features.Extractor()
        e.feed(noise)
        ref = e.ref
        rows = e.feed(np.zeros(22050 * 4))
        self.assertFalse(rows[5:].any())  # after the last bit of noise in the window
        self.assertLess(e.ref, ref)  # the volume control does go on
        self.assertTrue(e.feed(noise)[5:].any())

    def test_silence_is_judged_once(self):
        f = np.zeros((surge.WIDE, features.NF))
        self.assertEqual(surge.sounds_full(f), surge._full(f))


if __name__ == "__main__":
    unittest.main()
