"""The notes of a riff: found, with the right pitch, also while they play; and every note its own lamp in a pattern
that returns. And after a change the app does not recognise the previous song again."""
import asyncio
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import features
import rhythm
import app
import config
import genre
import library
import tones
from show import Show
from tuning import Cue

SET = {**config.DEFAULTS, "running": True}
RIFF = [(0, 0), (0.5, 3), (1.0, 7), (1.5, 5), (2.0, 0), (2.5, 3), (3.0, 10), (3.5, 7)]  # beat in the bar, tone


def riff(maten=8):
    """A riff at 120 bpm without drums: every note strikes and dies away."""
    F = np.zeros((maten * 100, features.NF), np.float32)
    F[:, 0], at = 0.05, []
    for m in range(maten):
        for tel, toon in RIFF:
            i = int(m * 100 + tel * 25) + 10
            k = np.exp(-np.arange(min(24, len(F) - i)) / 8)
            at.append((i, toon))
            F[i:i + len(k), 2] = np.maximum(F[i:i + len(k), 2], 0.7 * k)
            F[i:i + len(k), 3] = np.maximum(F[i:i + len(k), 3], 0.5 * k)
            F[i:i + len(k), 9:21] *= 0.2
            F[i:i + len(k), 9 + toon] = k
            F[i, 6:8] = 0.6
    return F, at


class Noten(unittest.TestCase):
    def test_elke_noot(self):
        F, at = riff()
        N = tones.notes(F)
        raak = [any(abs(q[0] - i) <= 4 and int(q[2]) == t for q in N) for i, t in at]
        self.assertGreater(np.mean(raak), 0.9)
        self.assertLess(len(N), 1.15 * len(at))
        self.assertGreater(np.median(tones.clear(N, len(F))), 0.8)

    def test_doorlopende_klank(self):
        """A long tone or silence has no notes to follow."""
        F = np.zeros((1000, features.NF), np.float32)
        self.assertEqual(tones.clear(tones.notes(F), len(F)).max(), 0)
        F[:, :5], F[:, 9] = 0.4, 1.0
        self.assertLess(tones.clear(tones.notes(F), len(F))[20:].max(), 0.1)
        self.assertEqual(len(tones.notes(F[:20])), 0)

    def test_terwijl_het_speelt(self):
        F, at = riff()
        ear, vast = tones.Ear(), []
        for i in range(len(F)):
            ear.frame(F[:i + 1], i)
            if ear.last and (not vast or vast[-1][0] != ear.last[0]):
                vast.append(ear.last)
                self.assertLess(ear.at(i)[0][1], 0.12)  # known within a tenth of a second
        later = [(i, t) for i, t in at if i > 120]
        self.assertGreater(np.mean([any(abs(q[0] - i) <= 4 for q in vast) for i, t in later]), 0.85)
        self.assertGreater(ear.at(len(F) - 1)[1], 0.8)


class Volgen(unittest.TestCase):
    def speel(self, tune, n=6, power=0.8):
        F, at = riff()
        N = tones.notes(F)
        C = np.full(len(F) // 5 + 1, tune)
        sh, O = Show(3), []
        for i in range(len(F)):
            t = i / 50
            note, c = tones.at(N, C, t)
            O.append(
                    sh.render(Cue(t=100 + t, section="break", drive=0.0, club=1.0, heat=1.0, bpm=120,
                    beat=int(t * 2), phase=t * 2 % 1, level=0.5, power=power, note=note, tune=c, pulse=False,
                    song="x"),
                               n, SET, [(1, 0, 0), (0, 0, 1), (0, 1, 0)]).max(1))
        return np.array(O), at

    def test_patroon_komt_terug(self):
        """Every note lights up, never all lamps together, and the same two bars give the same pattern."""
        O, at = self.speel(1.0)
        wie = []
        for i, _ in at[24:]:
            d = O[min(i + 8, len(O) - 1)] - O[i - 1]
            wie.append(int(d.argmax()))
            self.assertLess((d > 0.15).sum(), 4)
        maten = np.array(wie[:len(wie) // 8 * 8]).reshape(-1, 8)
        self.assertGreater(np.mean(maten[2:] == maten[:-2]), 0.6)
        self.assertGreater(len(set(wie)), 3)

    def test_zonder_noten_rustig(self):
        """If there is nothing to follow, a calm part stays as calm as ever; with a riff it moves clearly more."""
        druk = [np.abs(np.diff(self.speel(t)[0][300:], axis=0)).sum() for t in (0.0, 1.0)]
        self.assertGreater(druk[1], 1.8 * druk[0])

    def test_elk_aantal_lampen(self):
        for n in (1, 2, 3, 12, 40):
            O, _ = self.speel(1.0, n)
            self.assertTrue(np.isfinite(O).all())
            self.assertGreater(np.ptp(O[300:], axis=0).max(), 0.2)


class Wissel(unittest.TestCase):
    def test_vorig_nummer_blijft_weg(self):
        """If Spotify has just moved to another song, the old one is still in the by-ear memory: the app must not
        recognise it again."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c, gezocht = app.Core(), []
            lv = c.live["pc"]
            nu = app.time.monotonic()
            lv.F, lv.count, lv.base = np.full((1500, features.NF), 0.3, np.float32), 1500, nu - 30
            lv.silent = lambda now: False
            c.source, c.search = lambda now: "pc", lambda L, bpm: gezocht.append(len(L))
            c.sp.track, c.sp.playing, c.sp.pos, c.sp.pos_t, c.sp.seen = dict(id="n" * 22, name="Nieuw", artist="b",
                    dur=200.0, art=None), True, 1.0, nu, (c.sp.seen or 0) + 1

            async def speel(tijd):
                m = asyncio.create_task(c.matcher())
                await asyncio.sleep(tijd)
                m.cancel()
            asyncio.run(speel(3.3))
            self.assertEqual(gezocht, [])
            self.assertIsNone(c.lock)
            c.turn = asyncio.Event()  # belongs to the loop above
            c.new_t -= 20  # a while later it is allowed again
            asyncio.run(speel(1.8))
            self.assertTrue(gezocht)



class StilEinde(unittest.TestCase):
    def test_lampen_springen_niet_op(self):
        """If a song fades out while Spotify is still running, it stays dark and the genre stays what it was."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c, nu = app.Core(), app.time.monotonic()
            c.sp.track, c.sp.playing = dict(id="n" * 22, name="Rustig", artist="b", dur=200.0, art=None), True
            c.source = lambda now: None
            c.felt, c.heard = (0.1, ["hip hop"]), nu - 2
            cue = c.make_cue(nu)
            self.assertLess(cue.level, 0.1)
            self.assertEqual((cue.bare, cue.gap), (1.0, 1.0))
            self.assertEqual(c.feel(), (0.1, ["hip hop"]))
            for heat in (0.1, 0.9):
                sh, out = Show(3), []
                for i in range(400):
                    q = dict(vars(cue), t=nu + i / 50, heat=heat, beat=i // 25, phase=i % 25 / 25)
                    if i < 200:
                        q.update(level=0.6, bare=0.0, gap=0.0, drive=0.6, club=heat, power=0.7)
                    out.append(sh.render(Cue(**q), 6, dict(config.DEFAULTS), None).max())
                self.assertLess(max(out[320:]), 0.5 * max(out[:200]))
            c.heard = nu - 500  # never heard: then calmly moving light remains
            self.assertGreater(c.make_cue(nu).level, 0.5)
            self.assertNotEqual(c.feel(), (0.1, ["hip hop"]))


class Tempo(unittest.TestCase):
    def beat(self, kick, bpm=174):
        """Kick on the beats of `kick` (in a bar of four at this tempo)."""
        F, per = np.zeros((4000, features.NF), np.float32), 3000 / bpm
        for k in range(int(4000 / per) - 1):
            F[int(k * per), 5] = 1.0 if k % 4 in kick else 0.05
        return F, np.arange(int(4000 / per) - 1) * per, per

    def test_rustige_beat_telt_half(self):
        self.assertTrue(rhythm.halved(*self.beat((0,))))  # kick on 1, snare on 3: you tap along at 87
        self.assertFalse(rhythm.halved(*self.beat((0, 2))))  # punk: really 174
        self.assertFalse(rhythm.halved(*self.beat((0, 1, 2, 3))))
        self.assertFalse(rhythm.halved(*self.beat((0,), 120)))  # an ordinary tempo stays as it is
        self.assertFalse(rhythm.halved(np.zeros((500, features.NF), np.float32), np.arange(20) * 17.0, 17.0))

    def test_getoond_tempo(self):
        self.assertEqual([library.tempo(dict(bpm=100, **q)) for q in ({}, dict(fast=True), dict(half=True))],
                [100, 200, 50])


class Brom(unittest.TestCase):
    def test_zonder_beat_geen_techno(self):
        like = np.eye(len(genre.KINDS))[0]
        self.assertLess(genre.ceiling(0.0, like), 0.5)  # nothing to hear but a dark tone
        self.assertGreater(genre.ceiling(0.3, like), 1.0)  # a real beat, also a broken one


if __name__ == "__main__":
    unittest.main()
