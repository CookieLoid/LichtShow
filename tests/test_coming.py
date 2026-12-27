"""On which beat the next big moment comes (coming.py), and how the app announces it (ahead.py)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import ahead
import coming

BEAT = 0.5


def song(parts, seed=1):
    """`parts`: [(beats, how full 0..1)], 120 beats per minute."""
    r, out = np.random.default_rng(seed), []
    for beats, full in parts:
        n = int(beats * BEAT * 50)
        F = 0.02 * r.random((n, 21)).astype(np.float32)
        F[:, 0] += 0.1 + 0.6 * full
        F[:, 1:5] += 0.05 + 0.7 * full
        hit = np.arange(n) % 25 < 3
        F[hit, 5:9] += 0.15 + 1.2 * full
        F[:, 9 + int(4 * full)] += 0.5  # another chord in every kind of part
        out.append(F)
    return np.concatenate(out)


def hear(F):
    c = coming.Coming()
    for i in range(0, len(F) - 24, 25):
        c.add(F[i:i + 25])
        yield (i + 25) / 50, c


FLAT = np.r_[np.full(15, 0.8 / 15), 0.2]  # the network has no idea when, only that something probably comes


class Moments(unittest.TestCase):
    F = song([(32, 0.1), (32, 0.9)] * 4)

    def test_finds_every_moment_exactly(self):
        for _, c in hear(self.F):
            pass
        self.assertEqual([round(t / 10, 1) for t, _ in c.up], [16.0, 48.0, 80.0, 112.0])
        self.assertTrue(all(abs(t / 10 - w) < 0.3 for (t, _), w in zip(c.down, (32, 64, 96))))

    def test_steady_music_has_none(self):
        for _, c in hear(song([(300, 0.6)])):
            pass
        self.assertFalse(c.up + c.down)

    def test_same_beat_as_before(self):
        """The network only says 'within half a minute'; the song itself shows on which beat."""
        for t, c in hear(self.F):
            if t == 100:
                break
        p = c.odds(FLAT, 0.0, BEAT, 200)
        print("points at %.1f s, right is 12.0 s; the chance there: %.2f" % (p.argmax() / 10, p[115:126].sum()))
        self.assertAlmostEqual(p.argmax() / 10, 12.0, delta=0.15)
        self.assertGreater(p[115:126].sum(), 4 * 0.8 * 1.1 / 30, "well above chance")
        self.assertAlmostEqual(p.sum(), 0.8, delta=0.02)

    def test_without_a_tempo_it_follows_the_network(self):
        p = coming.Coming().odds(FLAT, 0.0, 0.0, 0)
        self.assertEqual(len(p), coming.AHEAD)
        self.assertLess(p.max() - p.min(), 1e-6)

    def test_long_set_forgets_the_oldest(self):
        c, F = coming.Coming(), song([(32, 0.1), (32, 0.9)])
        for i in range(0, 25 * 1500, 25):
            k = i % (len(F) - 24) // 25 * 25
            c.add(F[k:k + 25])
        self.assertLessEqual(c.n, len(c.raw))
        self.assertTrue(all(len(d) <= c.n for d in c.far))
        for t, _ in c.up[-5:]:
            self.assertGreater(c.force[t:t + 40, 0].mean(), 2 * c.force[t - 20:t - 2, 0].mean())
        self.assertTrue(np.isfinite(c.odds(FLAT, 0.1, BEAT, 7)).all())

    def test_silence(self):
        for _, c in hear(np.zeros((60 * 50, 21), np.float32)):
            self.assertTrue(np.isfinite(c.odds(FLAT, 0.1, BEAT, 7)).all() and np.isfinite(c.now()))


class Announce(unittest.TestCase):
    """The network is certain here; what is tested is what ahead.py makes of it."""

    def run_to(self, when, wobble=0.0, gone=None):
        a, r, out = ahead.Ahead(), np.random.default_rng(0), []
        for i in range(2 * when):
            left, a.old = when - i / 2, i
            p = np.full(16, 1e-3)
            if left < 30 and (gone is None or i / 2 < gone):
                p[int(min(29.9, max(0, left + wobble * r.normal())) // 2)] = 1
            else:
                p[15] = 1
            a.aim(np.log(np.r_[p, np.zeros(15)])[None] if 0 else np.r_[np.log(p), np.zeros(15)][None], 0.0, 0.0, 0)
            out.append((i / 2, a.left()))
        return out

    def test_counts_down_to_the_moment(self):
        seen = [(t + q[0], q[1]) for t, q in self.run_to(40, 1.0) if q and t > 20]
        self.assertGreater(len(seen), 30)
        self.assertLess(np.abs([w - 40 for w, _ in seen]).max(), 3)

    def test_disappears_when_the_chance_is_gone(self):
        out = self.run_to(40, gone=25)
        self.assertTrue(any(q for t, q in out if t < 25))
        self.assertFalse(any(q for t, q in out if t > 32))


if __name__ == "__main__":
    unittest.main()
