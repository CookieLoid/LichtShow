"""Fast hits, tempo and meters."""
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", "server"), os.path.dirname(__file__)]
import analysis
import features
import hearing
import hits
import journey
import meters
import plans
from library import Library
from show import Show
from tuning import Cue
from synth import techno
from test_analysis import SET, feats

PER = 0.375  # 160 bpm


def drums(extra=(), bars=20):
    """Kick on every beat and a continuous hi-hat, with extra hits in mid and high."""
    F = np.zeros((int(bars * 4 * PER * 50) + 50, features.NF), np.float32)
    F[:, 0] = 0.3
    for q in range(bars * 16):
        k = int(round(q * PER / 4 * 50))
        F[k, 8] = 0.6
        if q % 4 == 0:
            F[k, 5] = 1.0
    for t in extra:
        F[int(round(t * 50)), 7:9] = 1.0
    return F


class Hits(unittest.TestCase):
    ROLL = [16 * 4 * PER + PER / 4 * q for q in (0, 4, 8, 14, 18, 22, 26, 27, 28, 30)]

    def test_roffel_wel_hihat_niet(self):
        self.assertEqual(hits.rolls(drums(), PER, [], []), [])
        a = 16 * 4 * PER
        H = [h[0] for h in hits.rolls(drums(self.ROLL), PER, [(a, a + 8 * PER)], [a + 8 * PER])]
        self.assertGreaterEqual(sum(any(abs(h - t) < 0.03 for h in H) for t in self.ROLL), 9)

    def test_op_gehoor(self):
        F, e, seen = drums(self.ROLL), hits.Ear(), set()
        for i in range(200, len(F)):
            t = i / 50
            e.frame(F[:i + 1], t, PER * 50, 0.9 if t > 16 * 4 * PER else 0)
            q = e.at(t)
            if q:
                self.assertGreater(t, 16 * 4 * PER)
                seen.add(q[0])
        self.assertGreaterEqual(len(seen), 7)

    def test_licht_volgt_zonder_te_knipperen(self):
        """On a roll of ten hits per second the light jumps to another lamp each time, but the room as a whole stays
        the same."""
        sh, o = Show(1), []
        for i in range(200):
            t = i / 50
            o.append(
                    sh.render(Cue(t=t, club=0.95, section="build", beat=int(t / PER), phase=t / PER % 1, bpm=160,
                    progress=0.9, to_drop=5 - t, song="lied",
                                   hit=(int(t / 0.1), t % 0.1, 0.9, 0.1, 1)), 6, {**SET, "energy": 1.0}).max(1))
        o = np.array(o)[60:]  # after the build-up has swelled
        who = o.argmax(1)
        self.assertGreater((np.diff(who) != 0).sum() / 2.8, 6)
        self.assertLess(np.ptp(o.max(1)), 0.25)


class Verloop(unittest.TestCase):
    def test_zelfde_muziek_zelfde_aanblik(self):
        """A song with the same groove twice: recognised, and the lamps get the same colours back."""
        r = np.random.default_rng(1)
        a, b, c = (np.abs(r.normal(0.3, 0.2, features.NF)) for _ in range(3))
        a[:9], c[:9], b[:9] = 0.8, 0.8, 0.1
        a[3:5], c[7:9] = 0.1, 0.05
        F = (np.concatenate([np.tile(v, (16 * 100, 1)) for v in (b, a, b, c, b, a)]).astype(np.float32)
                + r.normal(0, 0.01, (9600, features.NF)).astype(np.float32))
        s = 16 * 2.0
        J = journey.Journey(F, np.arange(96) * 2.0, np.arange(96), [s, 3 * s, 5 * s], [],
                [(0, s), (2 * s, 3 * s), (4 * s, 5 * s)])
        L = [J.at(s * k + 9, 0.5) for k in range(6)]
        self.assertEqual(L[1]["look"], L[5]["look"])
        self.assertNotEqual(L[1]["look"], L[3]["look"])
        self.assertEqual((L[1]["nth"], L[5]["nth"]), (0, 1))
        self.assertGreater(L[1]["arc"], L[2]["arc"] + 0.4)
        sh, seen = Show(2), {}
        for k, x in enumerate(L):
            for i in range(5):
                sh.render(Cue(t=k * 32 + i / 50, club=0.95, beat=k * 64 + 16, song="x", **{**x, "inpart": 4}), 6, SET)
            seen[k] = sh.pal_step
        self.assertEqual(seen[1], seen[5])
        self.assertNotEqual(seen[1], seen[3])

    def test_drop_toont_de_slagen(self):
        """If the music in a drop follows its own hits, those are also really visible."""
        sh, o = Show(1), []
        for i in range(500):
            t = i / 50
            o.append(
                    sh.render(Cue(t=t, club=0.95, section="drop", since_drop=3 + t, beat=int(t / PER),
                    phase=t / PER % 1, bpm=160,
                                   hit=(int(t / 0.2), t % 0.2, 0.9, 0.2, 1)), 6, {**SET, "energy": 1.0}).max(1))
        up = (np.diff(np.array(o), axis=0) > 0.2).any(1)
        self.assertGreater(up.sum(), 22)

    def test_zwelt_naar_blokgrens(self):
        lv = hearing.Live()
        lv.base, lv.period, lv.beat0, lv.beat_no, lv.hard0 = 0, 25, 0, 0, 1
        self.assertGreater(lv.swell(7.9), 0.9)
        self.assertLess(lv.swell(8.1), 0.1)


class Rest(unittest.TestCase):
    def test_half_tempo(self):
        """Spotify sometimes counts at half speed; the app measures the tempo itself."""
        x, _ = techno(150)
        bpm, sure = plans.own_tempo(feats(x))
        self.assertAlmostEqual(bpm, 150, delta=1)
        b = np.arange(0, 60, 0.8)
        nb, bars, f = plans.set_tempo(b, b[::4], bpm)
        self.assertEqual((f, len(nb)), (2.0, 2 * len(b) - 1))
        self.assertEqual(plans.set_tempo(nb, bars, 150)[2], 1.0)

    def test_meters(self):
        """The kick jumps out on the hit and falls back; a held bass does not. Every tone is in its own bar of the
        meter."""
        t = np.arange(22050 * 8) / 22050
        ph = t % 0.5
        x = 0.5 * np.sin(2 * np.pi * 60 * t) * np.exp(-ph / 0.05) + 0.2 * np.sin(2 * np.pi * 130 * t)
        m, out = meters.Meters(), []
        for i in range(0, len(x), 441):
            m.feed(x[i:i + 441])
            out.append(m.read())
        kick, B = np.array([k for _, k in out])[150:], np.array([b for b, _ in out])[150:]
        self.assertGreater(np.ptp(kick), 70)
        bas = int(np.argmin(abs(meters.MID - 130)))
        self.assertGreater(B[:, bas].min(), 50)
        self.assertLess(B[:, 30:].max(), 12)
        self.assertEqual(meters.Meters().read(), ([0] * meters.N, 0))
        b, k = meters.from_features(np.tile(np.linspace(0.1, 0.9, 21), (100, 1)))
        self.assertTrue(len(b) == meters.N and max(b) > 50 and 0 <= k <= 100)

    def test_nieuwe_versie_op_oude_nummers(self):
        """A new version of the algorithm is applied automatically to what is already saved, without losing data."""
        with tempfile.TemporaryDirectory() as d:
            L, F = Library(d), feats(techno(130)[0])
            a = dict(analysis.analyse_track(F), bpm=87.0)
            L.add("spotify:x", "T", "A", "spotify", F, a, heard=2)
            L.items["spotify:x"].meta["rev"] = "oud"
            L.scan()
            e = L.items["spotify:x"]
            self.assertAlmostEqual(e.a["bpm"], 130, delta=1)
            self.assertEqual((e.meta["heard"], e.meta["title"]), (2, "T"))


if __name__ == "__main__":
    unittest.main()
