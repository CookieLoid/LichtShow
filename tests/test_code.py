"""Guards what someone who changes the code can easily forget."""
import glob
import os
import sys
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "server"), os.path.dirname(os.path.abspath(__file__))]
import analysis
import features
import library
from synth import techno

KNOWN = dict(rev='45afc8c962ad', bpm=130.0, drops=[44.32], builds=[36.94, 44.32], breaks=[29.32, 36.94])


class Code(unittest.TestCase):
    def test_analysis_and_its_number_belong_together(self):
        """Other results for the same song? Raise REV in library.py, so stored songs are analysed again, and put the new
        results here."""
        x, _ = techno()
        a = analysis.analyse_track(features.Extractor().feed(x))
        self.assertEqual(library.REV, KNOWN["rev"])
        self.assertAlmostEqual(a["bpm"], KNOWN["bpm"], delta=0.1)
        for part in ("drops", "builds", "breaks"):
            np.testing.assert_allclose(np.ravel(a[part]), KNOWN[part], atol=0.15, err_msg=part)

    def test_lines_stay_readable(self):
        for f in glob.glob(os.path.join(ROOT, "server", "*.py")) + glob.glob(os.path.join(ROOT, "agent", "*.py")):
            with open(f, encoding="utf8") as h:
                for i, line in enumerate(h, 1):
                    self.assertLessEqual(len(line.rstrip()), 120, f"{os.path.basename(f)}:{i}")


if __name__ == "__main__":
    unittest.main()
