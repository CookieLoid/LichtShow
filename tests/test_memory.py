"""The server stays small: what is no longer needed goes, and nothing about the light changes because of it."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import features
import library
import memory
from synth import techno


def plain(v):
    return v(8).tolist() if callable(v) else np.asarray(v).tolist()  # `pattern` gives the notes of one bar


def same(a, b):
    return json.dumps(a, default=plain) == json.dumps(b, default=plain)


class Zuinig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        x, _ = techno(130, seed=4)
        cls.F = features.Extractor().feed(x)
        cls.a, seen = library.analyse(cls.F, "Techno")
        cls.L = library.Library(cls.tmp.name)
        cls.L.add("file:t:1:1", "Test", "Synth", "bestand", cls.F, cls.a, seen=seen, genre="Techno")

    @classmethod
    def tearDownClass(cls):
        cls.L.close()
        cls.tmp.cleanup()

    def cues(self, e):
        return [e.cue(t / 7) for t in range(0, int(7 * self.a["dur"]), 3)]

    def test_licht_blijft_gelijk(self):
        """Packed, loaded from disk again, or forgotten in between: every moment of the song comes out the same."""
        loose = library.Entry(dict(id="file:t:1:1", title="Test", artist="Synth", source="bestand", genre="Techno",
                analysis=json.loads(json.dumps(self.a))), next(iter(self.L.items.values())).path)
        want = self.cues(loose)
        for L in (self.L, library.Library(self.tmp.name)):
            e = L.items["file:t:1:1"]
            self.assertNotIsInstance(e.a["beats"], list)
            self.assertTrue(same(self.cues(e), want))
            e.used = -library.RECENT
            e.forget()
            self.assertIsNone(e.drive)
            self.assertTrue(same(self.cues(e), want))

    def test_bestanden_blijven_niet_hangen(self):
        """A mapped file keeps counting as memory of the app on Linux, so a song is simply read."""
        e = library.Library(self.tmp.name).items["file:t:1:1"]
        self.assertNotIsInstance(e.F, np.memmap)
        self.assertTrue((e.F == np.load(e.path)).all())
        e.ready()
        self.assertIsNone(e._F)  # calculated, but the sound itself is not kept
        self.assertIsNotNone(e.keep(True)._F)

    def test_wat_speelt_blijft(self):
        """A song that plays, or was just needed, keeps everything."""
        e = library.Library(self.tmp.name).items["file:t:1:1"].keep(True)
        e.used = -library.RECENT
        e.forget()
        self.assertIsNotNone(e.drive)
        e.keep(False).ready()
        e.forget()
        self.assertIsNotNone(e.drive)

    def test_proces_stopt_en_start_weer(self):
        """The separate process goes away when it has nothing to do, and comes back when there is work."""
        L = self.L
        self.assertEqual(L.work(abs, -3), 3)
        L.tidy()
        self.assertIsNotNone(L.pool)  # just worked: maybe there is more
        L.worked -= library.IDLE + 1
        L.running = 1
        L.tidy()
        self.assertIsNotNone(L.pool)
        L.running = 0
        L.tidy()
        self.assertIsNone(L.pool)
        self.assertEqual(L.work(abs, -4), 4)

    def test_inpakken(self):
        a = dict(x=[0.1 * i for i in range(99)], n=[1] * 99, big=[999] * 99, mix=[1, 2.0] * 50, short=[1.0], t="t")
        b = memory.pack(a)
        for k, v in a.items():
            self.assertEqual(list(b[k]), list(v))
        self.assertEqual([type(b[k]) is list for k in ("x", "n", "big", "mix", "short")], [False, False, True, True,
                True])


if __name__ == "__main__":
    unittest.main()
