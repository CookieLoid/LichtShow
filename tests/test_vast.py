"""Bugs that once stopped the lamps or made something vanish silently, and must not come back."""
import os
import sys
import tempfile
import threading
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import analysis
import features
import app
import config
import library
from lamps import Brake
from show import Show
from tuning import Cue


class Getallen(unittest.TestCase):
    def test_kapotte_getallen_vallen_weg(self):
        nan, inf, groot = float("nan"), float("inf"), 10 ** 400
        for q in ([nan, 1], [0, inf], [groot, 1], [True, 1], ["a", 1]):
            self.assertNotIn("bright", app.clean({"bright": q}))
        for q in (nan, inf, groot, True, "1"):
            self.assertNotIn("energy", app.clean({"energy": q}))
        self.assertEqual(app.clean({"bright": [0.9, 0.2], "energy": 5}), {"bright": [0.2, 0.9], "energy": 1.0})


class Rem(unittest.TestCase):
    def test_een_lamp_meer_of_minder(self):
        b = Brake()
        for _ in range(500):
            b.apply(np.full((6, 3), 0.5), 0.02, 0.4, 0.3)
        for n in (7, 1, 50, 6):
            self.assertGreater(b.apply(np.full((n, 3), 0.5), 0.02, 0.4, 0.3).min(), 0.45)

    def test_begin_in_het_donker(self):
        self.assertLess(Brake().apply(np.ones((6, 3)), 0.02, 0.4, 0.3).max(), 0.02)
        self.assertEqual(Brake().apply(np.zeros((0, 3)), 0.02, 0.4, 0.3).shape, (0, 3))


class TweeLampen(unittest.TestCase):
    def test_nooit_samen_op_in_een_opbouw(self):
        s = {**config.DEFAULTS, "running": True, "intensity": 1.3}
        for zaad in range(4):
            sh, uit = Show(zaad), []
            for i in range(50 * 16):
                t, p = i / 50, i / 800
                uit.append(
                        sh.render(Cue(t=100 + t, song="x", section="build", beat=int(t * 2.5), phase=t * 2.5 % 1,
                        bpm=150, progress=p, run=p, to_drop=17 - t, flash=p > 0.2, heat=1.0, club=1.0, level=0.6),
                        2, s).max(
                        1))
            op = np.diff(np.array(uit), axis=0)
            self.assertEqual(int((op.min(1) > 0.35).sum()), 0)
            self.assertGreater(int((op.max(1) > 0.35).sum()), 10)  # it really does flash


class TegelijkKlaarmaken(unittest.TestCase):
    def test_twee_draden_een_nummer(self):
        """The light follows a song while the re-analysis is also preparing it: that gave an error in the light loop.
        """
        import library
        from synth import techno
        F = features.Extractor().feed(techno(128, seed=4)[0]).astype(np.float32)
        a = analysis.analyse_track(F)
        for _ in range(4):
            e, fout = library.Entry(dict(id="x", title="x", artist="", source="bestand", analysis=a, rev="",
                    genre="techno"),
                    ""), []
            e._F = F

            def volg():
                try:
                    for k in range(40):
                        e.cue(k / 2)
                except Exception as x:
                    fout.append(repr(x))
            T = [threading.Thread(target=volg) for _ in range(4)]
            [t.start() for t in T]
            [t.join() for t in T]
            self.assertEqual(fout, [])


class TrageSpeaker(unittest.TestCase):
    def test_podium_wacht_mee(self):
        """Even with the longest delay the page gets the part of the song, the lasers and the movement of the spots.
        """
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c, now = app.Core(), time.monotonic()
            for ms in (0, 600, 1500):
                c.s["delay_ms"], c.queue, c.frames = ms, [1] if ms else [], [[0] * 18]
                c.scenes.clear()
                c.scenes.extend((now - (99 - i) / 50, [i], [i], [i]) for i in range(100))
                m = c.message(0)
                self.assertTrue(m["fx"] and m["lz"] and m["mv"], ms)
                self.assertAlmostEqual(99 - m["fx"][0], ms / 20, delta=6)

    def test_elk_laserbeeld_precies_een_keer(self):
        """The page gets every picture once: twice or not at all looks as if the lasers have a lower frame rate."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c, got, lamps = app.Core(), [], 0
            c.s["delay_ms"] = 0
            real, t0 = time.monotonic, time.monotonic()
            try:
                for i in range(200):
                    now = t0 + i / 50
                    time.monotonic = lambda now=now: now
                    c.scenes.append((now, [i], [i], [i]))
                    c.drawn += 1
                    c.frames = [*c.frames[-3:], [i] * 18]
                    if i % 7 in (1, 3, 6):  # messages never come perfectly evenly
                        m = c.message(0)
                        got += [q[0] for q in m.get("lz", [])]
                        lamps += len(m["lamps"])
            finally:
                time.monotonic = real
            self.assertEqual(got, list(range(got[0], got[-1] + 1)))
            self.assertGreater(len(got), 180)
            self.assertAlmostEqual(lamps, 200, delta=6)


class NieuweNummers(unittest.TestCase):
    def test_half_gekopieerd_moet_wachten(self):
        """A song that is still being copied into the music folder is left alone until it is complete."""
        with tempfile.TemporaryDirectory() as d:
            music = os.path.join(d, "music")
            os.makedirs(music)
            with open(os.path.join(music, "new.mp3"), "wb") as f:
                f.write(b"x" * 1000)
            L, seen = library.Library(os.path.join(d, "tracks"), music), []
            L.work = lambda f, p, *a: seen.append(p)
            L.scan(60)
            self.assertEqual(seen, [])
            L.scan()
            self.assertEqual(len(seen), 1)


if __name__ == "__main__":
    unittest.main()
