"""What makes a song special (marks.py), and what the light does with it (accents.py)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import marks
from show import Show
from tuning import Cue

S = dict(palette="auto", custom=[], saturation=1, bright=[0.02, 1], strobe=True, white=1.0, strobe_level=0.6,
        energy=0.8, panic=False, size="auto", intensity=1.0)


def music(sec=120, bpm=120, full=((0, 120),), holes=()):
    """A beat of `bpm` in the parts `full`, soft in between, with `holes` in which everything drops out."""
    n, per = sec * 50, 60 / bpm
    F = np.zeros((n, 21), np.float32)
    t = np.arange(n) / 50
    on = np.zeros(n, bool)
    for a, b in full:
        on |= (t >= a) & (t < b)
    kick = (t / per) % 1 < 0.12
    F[:, 0] = np.where(on, 0.5, 0.12)
    F[:, 1:5] = np.where(on, 0.5, 0.08)[:, None]
    F[:, 5:9] = (np.where(on, 0.8, 0.05) * kick)[:, None]
    for a, b in holes:
        F[(t >= a) & (t < b)] *= 0.02
    return F, dict(bpm=bpm, drops=[], kicks=[k * per for k in range(int(sec / per)) if on[int(k * per * 50)]])


def play(heat=0.95, section="groove", drive=0.7, sec=6, n=6, **at):
    sh, out = Show(1), []
    for i in range(sec * 50):
        t = i / 50
        out.append(sh.render(Cue(t=t, song="x", heat=heat, club=heat, drive=drive, section=section, bpm=120,
                beat=int(t * 2), phase=t * 2 % 1, level=0.5, **{k: f(t) for k, f in at.items()}), n, S).max(1))
    return np.array(out)


def once(kind, at, odds, dur=0.0):
    return lambda t: (at, kind, t - at, 0.8, odds, dur) if 0 <= t - at < dur + 4 else None


class Known(unittest.TestCase):
    def test_entry_and_gap_are_found_exactly(self):
        F, a = music(full=((40, 80), (100, 120)), holes=((60, 61.5),))
        self.assertTrue(any(abs(t - 40) < 0.15 for t, _ in marks.entries(F, marks.strong(F))))
        g = marks.gaps(F, 0.5)
        self.assertEqual([round(q[0]) for q in g], [60])
        self.assertAlmostEqual(g[0][2], 1.5, delta=0.3)

    def test_steady_music_has_nothing_special(self):
        F, a = music()
        self.assertEqual(marks.song(F, a, [], [], [], [], np.zeros(1200)), [])

    def test_rare_is_more_special_than_common(self):
        for k in marks.KINDS:
            self.assertGreater(marks.special(k, 0.7, 1), marks.special(k, 0.7, 12) + 0.15)
            self.assertGreater(marks.special(k, 0.95, 3), marks.special(k, 0.2, 3))
            self.assertTrue(0 <= marks.special(k, 0.0, 99) <= marks.special(k, 1.0, 1) <= 1)

    def test_one_big_fill_among_small_ones_stands_out(self):
        F, a = music()
        run = lambda t0, w, r: [(t0 + 0.1 * i, w, 0.1, r) for i in range(8)]
        hits = sum((run(8.0 * r + 4, 0.95 if r == 6 else 0.6, r) for r in range(1, 13)), [])
        M = [m for m in marks.song(F, a, [], hits, [], [], np.zeros(1200)) if m.kind == "fill"]
        self.assertEqual(len(M), 12)
        best = max(M, key=lambda m: m.odds)
        self.assertEqual(round(best.t), 52)
        self.assertGreater(best.odds, 0.2 + np.median([m.odds for m in M]))

    def test_weak_drop_counts_less(self):
        F, a = music(full=((30, 60), (90, 118)))
        soft = (np.arange(len(F)) / 50 >= 30) & (np.arange(len(F)) / 50 < 60)
        F[soft] *= 0.45
        weak, strong = marks.weights(F, dict(a, drops=[30.0, 90.0]))
        self.assertLess(weak, 0.5)
        self.assertGreater(strong, 0.9)


class ByEar(unittest.TestCase):
    def hear(self, blocks, fills):
        """`fills`: on which beats of the block of 32 a roll comes."""
        ear, out = marks.Ear(), []
        for i in range(blocks * 32 * 25):  # half a second per beat
            t, beat = i / 50, i / 25
            now = any(f <= beat % 32 < f + 2 for f in fills)
            out.append((beat, *ear.hear(t, beat, 0.5, "groove", 0.8, 0.6, 0.0, 0.0, 0.8 if now else 0.0)))
        return out

    def test_habit_is_expected(self):
        o = self.hear(6, (30,))
        before = max(d for b, _, d in o if 160 <= b < 190 and 28.5 < b % 32 < 30)
        middle = max(d for b, _, d in o if 160 <= b < 190 and 4 < b % 32 < 10)
        print("a fill is due: %.2f, halfway the block: %.2f" % (before, middle))
        self.assertGreater(before, 0.6)
        self.assertLess(middle, 0.1)

    def test_nothing_is_expected_in_a_new_song(self):
        self.assertEqual(max(d for _, _, d in self.hear(1, (30,))), 0.0)


class Light(unittest.TestCase):
    def test_special_entry_opens_the_room(self):
        plain, own = play(), play(mark=once("entry", 3.0, 0.95))
        a, b = plain[150:175].mean(), own[150:175].mean()
        print("light at an entry: %.2f, without: %.2f" % (b, a))
        self.assertGreater(b, 1.3 * a)
        self.assertLess((own[150:175] > 0.5).all(1).mean(), 0.01, "never the whole room: that belongs to the drop")

    def test_ordinary_moment_changes_nothing(self):
        self.assertTrue(np.allclose(play(), play(mark=once("entry", 3.0, 0.3))))

    def test_holds_back_right_before(self):
        due = lambda t: 0.9 if 2 <= t < 3 else 0.0
        self.assertLess(play(due=due)[115:150].mean(), 0.9 * play()[115:150].mean())

    def test_calm_music_never_flashes(self):
        for kind in marks.KINDS:
            o = play(heat=0.1, drive=0.2, mark=once(kind, 3.0, 1.0, 1.0), due=lambda t: 0.9 if t < 3 else 0.0)
            self.assertLess(np.abs(o[4:] - o[:-4]).max(), 0.3, kind)

    def test_mode_calm_ignores_it(self):
        soft = {**S, "intensity": 0.1}
        a, b = Show(1), Show(1)
        for i in range(300):
            t = i / 50
            c = dict(t=t, song="x", heat=0.95, club=0.95, drive=0.7, section="groove", bpm=120, beat=int(t * 2),
                    phase=t * 2 % 1)
            x, y = a.render(Cue(**c), 6, soft), b.render(Cue(**c, mark=once("entry", 3.0, 1.0)(t)), 6, soft)
            self.assertTrue(np.allclose(x, y))

    def test_louder_part_gives_more_light(self):
        quiet, full = (play(drive=0.5, power=lambda t, p=p: p, sec=10)[250:].mean() for p in (0.2, 0.9))
        print("quiet part %.2f, full part %.2f" % (quiet, full))
        self.assertGreater(full, 1.3 * quiet)


if __name__ == "__main__":
    unittest.main()
