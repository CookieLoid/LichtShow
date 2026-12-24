"""How energetic a moment is, how good a build-up is, and what the lamps do with that."""
import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import ahead
import analysis
import library
import vibe
from show import Show
from tuning import Cue

PER = 60 / 130 * 50  # frames per beat
SET = dict(palette="auto", custom=[], saturation=1.0, panic=False, mode="auto", energy=1.0, size="auto", strobe=True,
        strobe_white=True, strobe_level=0.7, bright=[0.05, 1.0])


def part(sec, vol, bass, high, kick, noise, seed=1, end=None):
    """A piece of music; `end`: (volume, high, noise) that it grows towards."""
    n = int(sec * 50)
    r, x = np.random.default_rng(seed), np.linspace(0, 1, n)
    go = lambda a, b: a + (b - a) * x
    v, h, z = (go(a, b) for a, b in zip((vol, high, noise), end or (vol, high, noise)))
    F = np.abs(r.normal(0, 0.01, (n, 21))).astype(np.float32)
    F[:, 0] += v
    F[:, 1] += bass
    F[:, 2] += 0.3 * v
    F[:, 3] += 0.3 * v + 0.3 * h
    F[:, 4] += h
    beat = (np.arange(n) % PER) < 3
    F[beat, 5] += kick
    F[beat, 7] += 0.5 * kick
    F[:, 9:21] += (0.02 + z)[:, None]
    F[:, 9] += 1 - 0.9 * z
    return F


def track(end=None):
    """Hard, calm, a sixteen-second build-up and then the drop. `end`: how that build-up grows; None: it just stays
    calm."""
    return np.concatenate([part(30, 0.8, 0.8, 0.4, 2.0, 0.5), part(20, 0.3, 0.05, 0.1, 0, 0.1, 2),
            part(16, 0.3, 0.05, 0.1, 0.4, 0.1, 3, end), part(20, 0.9, 0.9, 0.5, 2.5, 0.6, 4)])


GREAT = (0.7, 0.9, 0.9)


class Maten(unittest.TestCase):
    def test_heard_live_is_the_same_as_afterwards(self):
        F, f = track(GREAT)[:3000], vibe.Feel()
        for i in range(25, 3001, 25):
            f.step(F[max(0, i - 100):i], PER)
        np.testing.assert_allclose(f.H[4:], vibe.rows(F)[4:], atol=1e-4)

    def test_only_the_past_counts(self):
        F = track(GREAT)
        G = F.copy()
        G[2000:] = 0
        np.testing.assert_array_equal(vibe.rows(F)[:80], vibe.rows(G)[:80])

    def test_silence_and_short_songs(self):
        for F in (np.zeros((0, 21)), np.zeros((10, 21)), np.zeros((30, 21)), np.zeros((3000, 21)),
                np.ones((3000, 21))):
            H = vibe.rows(F)
            self.assertEqual(H.shape, (len(F) // 25, 5))
            self.assertTrue(np.isfinite(H).all())
            if len(H):
                Z = vibe.place(H)
                self.assertTrue(np.isfinite(Z).all() and np.isfinite(vibe.wall(H, Z, H[:, 0].max())).all())
                self.assertTrue(0 <= vibe.rate(Z, len(F) / 50, PER / 50) <= 1)

    def test_a_great_build_up_beats_a_flat_one(self):
        good = [vibe.rate(vibe.place(vibe.rows(track(e))), 65.5, PER / 50) for e in (None, (0.45, 0.35, 0.3), GREAT)]
        self.assertLess(good[0], good[1])
        self.assertLess(good[1], good[2])
        self.assertLess(good[0], 0.5)
        self.assertGreater(good[2], 0.6)

    def test_by_ear_it_agrees(self):
        out = []
        for e in (None, GREAT):
            F, f = track(e), vibe.Feel()
            for i in range(25, 65 * 50, 25):
                f.step(F[max(0, i - 100):i], PER)
            out.append(f.good)
        self.assertLess(out[0] + 0.25, out[1])

    def test_wall_of_sound(self):
        """Distorted guitars without separate hits are power too; a silent part and single kicks are not a wall."""
        F = np.concatenate([part(20, 0.3, 0.1, 0.1, 0, 0.1), part(20, 0.9, 0.5, 0.5, 0, 0.9, 2),
                part(20, 0.9, 0.9, 0.5, 3, 0.9, 3)])
        H = vibe.rows(F)
        w = vibe.wall(H, vibe.place(H), H[:, 0].max())
        self.assertLess(w[10:38].max(), 0.2)
        self.assertGreater(w[45:78].min(), 0.6)
        self.assertLess(w[85:118].max(), 0.2)
        force, n = np.zeros(600), 600
        e, o = ahead.course(F, force, n, w), ahead.course(F, force, n)
        self.assertGreater(e[300], o[300] + 0.2)  # the chorus full of guitars counts fully
        self.assertAlmostEqual(e[100], o[100], 1)  # and the calm part stays what it was

    def test_fast_enough(self):
        F, f = track(GREAT), vibe.Feel()
        f.H = np.tile(vibe.rows(F), (8, 1))[:1200]
        t = time.perf_counter()
        for _ in range(50):
            f.step(F[-100:], PER)
        self.assertLess((time.perf_counter() - t) / 50, 0.02)
        self.assertLessEqual(len(f.H), 1200)  # listening for a whole evening does not cost more and more


class Bekend(unittest.TestCase):
    def test_every_build_up_gets_a_grade(self):
        F = track(GREAT)
        a = analysis.analyse_track(F)
        a["drops"], a["club"] = [66.0], 0.9
        e = library.Entry(dict(id="x", title="x", artist="", source="bestand", analysis=a, rev="", genre="techno"),
                "")
        e._F = F
        e.ready()
        self.assertEqual(len(e.good), len(e.flow[1]))
        c = e.cue(64.0)
        self.assertEqual(c["section"], "build")
        self.assertGreater(c["good"], 0.6)
        self.assertEqual(e.cue(10.0)["good"], 0.5)  # outside a build-up: normal

    def test_a_plan_without_sound_stays_average(self):
        F = track()
        e = library.Entry(dict(id="x", title="x", artist="", source="plan", analysis=analysis.analyse_track(F),
                rev="",
                genre="techno"),
                "")
        e._F = F
        e.ready()
        self.assertTrue(all(g == 0.5 for g in e.good))


class Lampen(unittest.TestCase):
    def lamps(self, good, n=6, heat=1.0, known=True, seed=1):
        sh, out = Show(seed), []
        for i in range(400):
            t = i / 25
            b, p = t * 130 / 60, t / 16
            out.append(
                    sh.render(Cue(t=100 + t, song="x", club=0.95, section="build", beat=int(b), phase=b % 1, bpm=130,
                    level=0.6, progress=p, run=min(1.0, 2 * p), flash=p > 0.5,
                                     to_drop=16.2 - t if known else None, heat=heat, good=good), n, SET).max(1))
        return np.array(out)

    def flashes(self, o):
        return int((np.diff(o, axis=0) > 0.2).sum())

    def test_better_build_up_looks_bigger(self):
        for known in (True, False):
            o = [np.mean([self.lamps(g, known=known, seed=s).mean() for s in range(3)]) for g in (0.1, 0.5, 0.95)]
            self.assertLess(o[1] * 1.03, o[2])
            f = [sum(self.flashes(self.lamps(g, known=known, seed=s)) for s in range(3)) for g in (0.1, 0.5, 0.95)]
            self.assertLess(f[0], f[1])
            if known:
                # if the drop is sure to come, every build-up flashes, even a weak one
                self.assertGreater(f[0], 5)
            else:
                self.assertLess(f[0], 0.1 * f[1] + 1)  # by ear a weak one stays a soft swell
            self.assertLess(f[1], f[2])

    def test_count_from_numpy(self):
        """The beat may be a numpy number: going from a groove straight into a build-up, drawing got stuck on that."""
        for off in np.arange(0, 2, 0.13):
            sh = Show(1)
            for i in range(40):
                t = float(off) + i / 50
                groove = i < 12
                sh.render(Cue(t=t, song="x", club=0.95, drive=0.9, level=0.8,
                        section="groove" if groove else "build", beat=np.int64(t * 2), phase=t * 2 % 1, bpm=120,
                        progress=0.8, run=0.0 if groove else 1.0, heat=1.0),
                        6, SET)

    def test_weak_one_still_grows(self):
        o = self.lamps(0.05, known=False)
        self.assertGreater(o[275:350].mean(), 1.3 * o[25:100].mean())

    def test_calm_music_never_flashes(self):
        for heat in (0.0, 0.6):
            for n in (1, 6, 24):
                self.assertEqual(self.flashes(self.lamps(1.0, n, heat)[25:]), 0)

    def test_grade_is_only_for_dance_music(self):
        np.testing.assert_array_equal(self.lamps(0.05, heat=0.3), self.lamps(1.0, heat=0.3))

    def test_never_all_lamps_together(self):
        for n in (3, 6, 12, 50):
            o = self.lamps(1.0, n)[250:]
            up = (np.diff(o, axis=0) > 0.3).sum(1)
            self.assertGreater(up.max(), 0)
            self.assertLessEqual(up.max(), n / 2 + 0.5)

    def test_wavering_grade_does_not_flicker(self):
        """By ear the verdict changes along the way: around the limit the flashing must not keep switching on and
        off."""
        sh, on = Show(1), []
        sh.reset(6)
        for i in range(500):
            sh.grade(Cue(t=i / 50, good=0.15 + 0.03 * np.sin(i / 7)))
            on.append(sh.faint)
        self.assertLessEqual(int(np.abs(np.diff(on[1:])).sum()), 1)


if __name__ == "__main__":
    unittest.main()
