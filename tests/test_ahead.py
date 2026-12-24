"""Thirty seconds ahead: the network, the memory of the song and what the lamps do with it."""
import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import ahead
import hearing
from show import Show
from tuning import Cue


def song(parts, seed=1):
    """parts: (seconds, strength) one after another, with a 120 bpm beat as soon as it is hard."""
    r, out = np.random.default_rng(seed), []
    for sec, v in parts:
        F = np.abs(r.normal(0, 0.02, (sec * 50, 21))).astype(np.float32)
        F[:, 0] += 0.2 + 0.7 * v
        F[:, 1:5] += 0.1 + 0.6 * v
        F[::25, 5] += v
        out.append(F)
    return np.concatenate(out)


class R:
    def feed(self, r):
        return r


def listen(F, every=50):
    lv = hearing.Live()
    lv.ex = R()
    for i in range(0, len(F), 5):
        lv.push(F[i:i + 5], (i + 5) / 50)
        if i % every == 0:
            yield i / 50, lv


class Vooruit(unittest.TestCase):
    F = song([(24, 0.15), (24, 0.95), (24, 0.15), (16, 0.95)])

    def test_finite_and_same_every_time(self):
        a, b = ([dict(lv.ahead.out) for _, lv in listen(self.F, 250) if lv.ahead.out] for _ in range(2))
        self.assertGreater(len(a), 8)
        self.assertEqual(a, b)
        self.assertTrue(all(np.isfinite(v) and -0.001 <= v <= 1.001 for o in a for v in o.values()))

    def test_ranges(self):
        for _, lv in listen(self.F, 100):
            self.assertTrue(-1 <= lv.ahead.lean() <= 1)
            self.assertTrue(0 <= lv.ahead.power() <= 1)
            self.assertTrue(lv.ahead.omen() is None or 0 <= lv.ahead.omen() <= 1)

    def test_schets_voor_de_balk(self):
        """What the playback bar shows in grey: every two seconds a height and a doubt within the limits, and a drop
        that is never in the past."""
        self.assertIsNone(ahead.Ahead().sketch())
        seen = 0
        for _, lv in listen(self.F, 100):
            q = lv.ahead.sketch()
            if q is None:
                continue
            seen += 1
            self.assertEqual((len(q["level"]), len(q["doubt"])), (ahead.PIECES, ahead.PIECES))
            self.assertTrue(all(isinstance(v, int) and 0 <= v <= 130 for v in q["level"]))
            self.assertTrue(all(isinstance(v, int) and 0 <= v <= 100 for v in q["doubt"]))
            self.assertTrue(q["drop"] is None or 0 <= q["drop"] <= 31)
            self.assertTrue(0 <= q["sure"] <= 1)
        self.assertGreater(seen, 20)

    def test_verloop_klopt_beter_dan_stilstaan(self):
        """A song that repeats itself: the expected course is less far off than 'it stays as it is now', and where it
        doubts, it is further off."""
        F = song([(24, 0.15), (24, 0.95)] * 4)
        vol = F[:, 0]
        fout, stil = [], []
        for t, lv in listen(F, 100):
            q, n = lv.ahead.sketch(), int(t * 50)
            if q is None or t < 100 or n + 1500 > len(F):
                continue
            top = lv.ahead.loud
            echt = vol[n:n + 1500].reshape(15, 100).mean(1) / top
            fout.append(np.abs(np.array(q["level"]) / 100 - echt).mean())
            stil.append(np.abs(vol[n - 100:n].mean() / top - echt).mean())
        self.assertGreater(len(fout), 20)
        self.assertLess(np.mean(fout), 0.8 * np.mean(stil))

    def test_aangekondigd_moment_blijft_staan(self):
        """An expected drop counts down to its own moment. It does not keep moving further away, and in a song that
        repeats itself it usually really comes."""
        F = song([(24, 0.15), (24, 0.95)] * 5)
        merken, nu = [], None
        for t, lv in listen(F, 25):
            a = lv.ahead
            if a.goal is not None:
                g = t + (a.goal - a.old) / 2
                nu = [g, g, t] if nu is None else [nu[0], g, t]
            elif nu:
                merken.append(nu)
                nu = None
        self.assertTrue(merken)
        self.assertLess(np.mean([abs(b - a) for a, b, _ in merken]), 3.0)
        self.assertGreater(np.mean([g - t <= 1 for _, g, t in merken]), 0.7)
        echt = np.arange(24, 240, 48)
        self.assertGreaterEqual(sum(np.abs(echt - g).min() <= 3 for _, g, _ in merken), 2, merken)

    def test_lange_set_onthoudt_de_juiste_wendingen(self):
        """After ten minutes the forecaster forgets the oldest part; the remembered turns shift along."""
        a = ahead.Ahead()
        r = np.random.default_rng(1)
        for i in range(ahead.LONGEST + 400):
            hard = (i // 60) % 2
            a.add(np.full((25, 16), 0.15 + 0.7 * hard, np.float32) + r.random((25, 16)).astype(np.float32) * 0.02,
                    hard, hard)
            self.assertEqual(a.turns.n, a.n)
        self.assertTrue(a.turns.at)
        for t in a.turns.at:
            self.assertGreater(a.mean(t + 2, t + 10)[0], a.mean(t - 10, t - 2)[0] + 0.3)

    def test_new_song_forgets(self):
        for _, lv in listen(self.F):
            pass
        lv.ahead.reset()
        self.assertEqual(lv.ahead.n, 0)
        self.assertFalse(lv.ahead.out)

    def test_silence_does_not_break_it(self):
        for _, lv in listen(np.zeros((30 * 50, 21), np.float32)):
            self.assertTrue(np.isfinite(lv.ahead.lean()) and np.isfinite(lv.ahead.power()))

    def test_quick_enough(self):
        took, step = [], ahead.Ahead.step

        def timed(*a):
            t = time.perf_counter()
            r = step(*a)
            took.append(time.perf_counter() - t)
            return r
        ahead.Ahead.step = timed
        try:
            for _ in listen(self.F[:3000]):
                pass
        finally:
            ahead.Ahead.step = step
        self.assertGreater(len(took), 50)
        self.assertLess(np.median(took), 0.03)

    def test_power_of_a_known_song(self):
        e = np.r_[np.full(300, 0.2), np.full(300, 0.8)]
        p = ahead.power(e)
        self.assertLess(p[100], 0.2)
        self.assertGreater(p[500], 0.8)
        # everything equally hard: just full on
        self.assertAlmostEqual(float(ahead.power(np.full(400, 0.5))[9]), 0.7, 2)


class Kracht(unittest.TestCase):
    S = dict(palette="auto", custom=[], saturation=1.0, panic=False, mode="auto", energy=1.0, size="auto",
            strobe=True, strobe_white=True, strobe_level=0.7, bright=[0.05, 1.0])

    def lamps(self, power, n=6, heat=0.1):
        sh, out = Show(1), []
        for i in range(1000):
            t = i / 50
            c = Cue(t=t, song="x", section="groove", beat=int(t * 1.6), phase=(t * 1.6) % 1, bpm=96, level=0.6,
                    force=0.5, power=power(t), heat=heat)
            out.append(sh.render(c, n, self.S).max(1))
        return np.array(out)[200:]

    def test_quiet_part_is_softer(self):
        self.assertLess(self.lamps(lambda t: 0.05).mean(), 0.85 * self.lamps(lambda t: 1.0).mean())

    def test_never_a_jump(self):
        for n in (1, 2, 6, 24):
            o = self.lamps(lambda t: float(t % 8 > 4), n)
            self.assertLess(np.abs(np.diff(o, axis=0)).max(), 0.2)


if __name__ == "__main__":
    unittest.main()
