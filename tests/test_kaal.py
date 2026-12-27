"""If the instruments drop away, the room dims; in dance music only in a real gap, so that rolls and strobes remain.
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import features
import config
import moments
from show import Show
from tuning import Cue

SET = {**config.DEFAULTS, "running": True, "intensity": 1.3}


def klank(kaal, roffel=False, stem=True):
    """30 s at 120 bpm; in the `kaal` parts (s) bass and kick are gone and a voice (and possibly a roll) remains."""
    F = np.zeros((30 * 50, features.NF), np.float32)
    for i in range(len(F)):
        t, tel = i / 50, i % 25
        weg = any(a <= t < b for a, b in kaal)
        F[i, :5] = (0.18 if stem else 0.03, 0.03, 0.3, 0.3, 0.1) if weg else (0.3, 0.4, 0.3, 0.2, 0.15)
        if not weg:
            F[i, 5], F[i, 8] = 1.0 * (tel == 0), 0.8 * (tel in (0, 12))
            F[i, 6] = 0.9 * (i % 50 == 25)
        elif roffel:
            F[i, 6], F[i, 8] = 0.9 * (i % 6 == 0), 0.8 * (i % 6 == 0)
    return F


class Horen(unittest.TestCase):
    def test_enkel_zang(self):
        kaal, gat = moments.bare(klank([(15, 18)]), 120)
        self.assertGreater(kaal[153:176].min(), 0.8)
        self.assertGreater(gat[153:176].min(), 0.8)
        self.assertEqual(kaal[60:145].max(), 0)
        self.assertLess(kaal[185:].max(), 0.1)

    def test_roffel_is_geen_gat(self):
        kaal, gat = moments.bare(klank([(15, 18)], roffel=True), 120)
        self.assertGreater(kaal[153:176].min(), 0.8)
        self.assertLess(gat.max(), 0.1)

    def test_gewone_beat_en_korte_rust(self):
        for bpm in (70, 120, 170):
            self.assertLess(moments.bare(klank([]), bpm)[0].max(), 0.1)
        self.assertLess(moments.bare(klank([(15, 15.8)]), 120)[0].max(), 0.1)

    def test_lang_kaal_wordt_gewoon(self):
        self.assertLess(moments.gone(klank([(8, 30)]), 30 * 50, 26)[0], 0.1)

    def test_op_gehoor_binnen_een_tel(self):
        F = klank([(15, 18)])
        first = next(i for i in range(15 * 50, len(F)) if moments.gone(F[:i], i, moments.span_of(120))[0] > 0.5)
        self.assertLess(first / 50 - 15, 0.75)


class Lampen(unittest.TestCase):
    def lamps(self, heat, n=6, section="groove", kaal=(10, 13), **k):
        sh, out = Show(2), []
        for i in range(50 * 18):
            t = i / 50
            b, on = t * 2, float(kaal[0] <= t < kaal[1])
            out.append(
                    sh.render(Cue(t=t, song="x", section=section, beat=int(b), phase=b % 1, bpm=120, heat=heat,
                    club=heat, level=0.6, power=0.7, force=0.5, drive=0.6, since_kick=b % 1 / 2, bare=on, gap=on,
                    **k),
                    n, SET).max(
                    1))
        return np.array(out)

    def test_rustig_nummer_dimt_en_een_lamp_ademt_mee(self):
        for n in (1, 2, 6, 24):
            o = self.lamps(0.3, n)
            self.assertLess(o[550:640].mean(), 0.55 * o[300:490].mean(), n)
            self.assertGreater(o[550:640].max(), 0.05)
            self.assertGreater(o[720:].mean(), 0.7 * o[300:490].mean())

    def test_de_band_komt_terug_zonder_sprong_van_iedereen(self):
        o = self.lamps(0.3)[640:720]
        self.assertLess(((o[5:] - o[:-5]) > 0.25).sum(1).max(), 5)

    def test_dansmuziek_wordt_donker_in_het_gat(self):
        o = self.lamps(1.0, section="build", progress=0.9, flash=True, run=1.0)
        self.assertLess(o[520:640].mean(), 0.15 * o[300:490].mean())
        self.assertGreater(o[660:].max(1).mean(), 0.6 * o[300:490].max(1).mean())


if __name__ == "__main__":
    unittest.main()
