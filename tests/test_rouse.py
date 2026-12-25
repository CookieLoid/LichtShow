"""Calm parts of dance music that wake up before the build-up, and lasers at Default."""
import os
import sys
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
from config import DEFAULTS, clean
from show import Show
from tuning import Cue

PAL = [(1, .2, .1), (.1, .3, 1), (.8, .1, 1)]


def play(section="break", secs=24, n=6, settings=None, **extra):
    """The lamps for a while in one part of a song, 25 frames per second, without the first eight seconds."""
    sh, s, out, beams = Show(3), dict(DEFAULTS, running=True, **(settings or {})), [], []
    for i in range(secs * 25):
        t, b = i / 25, i / 25 * 128 / 60
        c = Cue(t=100 + t, song="x", bpm=128.0, beat=int(b), phase=b % 1, section=section, club=0.9, level=0.5,
                gap=0.0, **{"heat": 0.95, **extra})
        out.append(sh.render(c, n, s, PAL, None).max(1))
        beams.append(sh.beam)
    return np.array(out)[200:], beams[200:]


def pulses(o):
    """How often per second a lamp clearly swells, and the largest share of lamps that does so at once."""
    up = o[5:] - o[:-5] > 0.22
    new = up[1:] & ~up[:-1]
    return new.sum() / (len(o) / 25), up.mean(1).max()


class Wakker(unittest.TestCase):
    def test_voller_stuk_krijgt_een_puls_op_de_beat(self):
        rest, wake = (pulses(play(pace=p, power=q)[0]) for p, q in ((0.9, 0.08), (0.9, 0.42)))
        print("pulsen/s rustig %.1f wakker %.1f, samen hooguit %.2f" % (rest[0], wake[0], wake[1]))
        self.assertGreater(wake[0], rest[0] + 1)
        self.assertLessEqual(wake[1], 0.67, "never the whole room at once")

    def test_stil_en_zachte_genres_blijven_rustig(self):
        """A quiet part, a slow one and calm genres look exactly as they did."""
        for k in (dict(pace=0.3, power=0.5), dict(pace=0.9, power=0.1), dict(pace=0.9, power=0.5, heat=0.1)):
            sh = Show(3)
            for i in range(250):
                sh.render(Cue(t=100 + i / 25, song="x", bpm=128.0, beat=i // 12, section="break", club=0.9, level=0.5,
                        gap=0.0, **{"heat": 0.95, **k}), 6, dict(DEFAULTS, running=True), PAL, None)
            self.assertLess(sh.rouse_level, 0.02, k)

    def test_elk_aantal_lampen(self):
        for n in (1, 2, 3, 10, 50):
            o, _ = play(n=n, secs=12, pace=0.9, power=0.5)
            self.assertTrue(np.isfinite(o).all() and o.max() <= 1 and o.std() > 0.02, n)


class Adem(unittest.TestCase):
    def test_rustige_muziek_ademt(self):
        """Slow rock and ambient swell like breathing: full of light, but without a lamp that jumps up or drops."""
        k = dict(section="groove", pace=0.7, power=0.4, since_kick=0.1, zest=0.5)
        slow, lively = play(heat=0.12, **k)[0], play(heat=0.42, **k)[0]
        jump = [np.abs(o[8:] - o[:-8]).max() for o in (slow, lively)]  # in a third of a second
        print("sprong rustig %.2f levendig %.2f, licht %.2f %.2f" % (*jump, slow.mean(), lively.mean()))
        self.assertLess(jump[0], 0.2)
        self.assertGreater(jump[1], jump[0] + 0.1, "lively pop keeps its own pace")
        self.assertGreater(slow.mean(), 0.15, "it does not go out")
        self.assertGreater(np.ptp(slow, 0).min(), 0.1, "every lamp keeps moving")


class LasersBijDefault(unittest.TestCase):
    def aan(self, **s):
        return any(play("build", 30, settings=s, progress=0.6, tension=0.9, drive=0.3, power=0.5, pace=0.9)[1])

    def test_schakelaar(self):
        self.assertFalse(DEFAULTS["lasers_default"], "off unless you ask for it")
        self.assertTrue(self.aan(intensity=1.3))
        self.assertFalse(self.aan(intensity=1.0))
        self.assertTrue(self.aan(intensity=1.0, lasers_default=True))
        self.assertFalse(self.aan(intensity=0.4, lasers_default=True), "never at Soft")
        self.assertFalse(self.aan(intensity=1.0, lasers_default=True, lasers=False))
        self.assertFalse(self.aan(intensity=1.0, lasers_default=True, strobe=False))
        self.assertEqual(clean(dict(lasers_default=True)), dict(lasers_default=True))


if __name__ == "__main__":
    unittest.main()
