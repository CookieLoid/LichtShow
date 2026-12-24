"""Videos and music other than Spotify: title, waveform and no standstill in a long break."""
import io
import os
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "server"), os.path.join(ROOT, "agent")]
import app
import config
import media
from spotify import art_palette
from video import choose


def msg(**k):
    return {**dict(cmd="media", id="v1", title="Set", artist="DJ", pos=60.0, dur=3000.0, playing=True, pause=True,
            seek=True), **k}


class Video(unittest.TestCase):
    def core(self, d):
        config.DATA = d
        c = app.Core()
        c.cfg["spotify"]["refresh"] = "x"
        c.command(dict(cmd="agent", state="ok", app="chrome", dev="x"), 1)
        return c

    def test_lange_break(self):
        """After minutes of music a 100 s break is allowed, but talking after a short tune goes silent quickly."""
        for muziek, video, wacht, wil in ((200, True, 100, False), (200, True, 190, True), (5, True, 40, True),
                (200, False, 50, False), (200, False, 70, True)):
            with tempfile.TemporaryDirectory() as d:
                c = self.core(d)
                now0 = app.time.monotonic()
                klok, echt = [now0], app.time.monotonic
                app.time.monotonic = lambda: klok[0]
                try:
                    lv = c.live["pc"]
                    lv.silent = lambda now: False
                    lv.push(np.random.default_rng(0).normal(size=22050 * 2).astype(np.float32) * 0.1, now0)
                    for i in range(int((muziek + wacht) * 10)):
                        klok[0] = now0 + i / 10
                        if i % 10 == 0:
                            c.command(msg() if video else dict(cmd="media"), 1)
                        lv.pulse = i < muziek * 10
                        cue = c.make_cue(klok[0])
                    self.assertEqual(cue.section == "stil", wil, (muziek, video, wacht))
                finally:
                    app.time.monotonic = echt

    def test_tonen(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.core(d)
            self.assertIsNone(c.state()["track"])
            c.command(msg(), 1)
            st = c.state()
            self.assertEqual((st["track"]["name"], st["track"]["artist"], st["playing"], round(st["pos"])),
                    ("Set", "DJ", True, 60))
            self.assertFalse(st["control"])  # without the PC program no buttons
            c.command(msg(playing=False), 1)
            self.assertEqual((c.state()["track"]["name"], c.state()["playing"]), ("Set", False))
            c.sp.playing = True  # Spotify takes priority
            self.assertIsNone(c.state()["video"])
            c.sp.playing = False
            c.command(msg(playing=False), 1)
            self.assertIsNone(c.state()["video"])  # a paused video does not push itself forward
            c.command(dict(cmd="media"), 1)
            self.assertIsNone(c.state()["track"])

    def test_rommel(self):
        """Nonsense from outside must not break anything."""
        m = media.Media()
        for x in ({"id": 3}, {"id": "a", "dur": "x", "pos": float("nan"), "title": None},
                {"id": "b" * 999, "dur": -5, "pos": 1e30}):
            m.update(x, 1.0)
        self.assertEqual((len(m.cur["id"]), m.cur["dur"], m.cur["pos"]), (40, 0.0, 0.0))
        m.audio(1.0, np.ones((5, 21), np.float32), 50, -99.0)
        for raw in (b"", b"geen beeld", b"<svg/>"):
            with self.assertRaises((ValueError, OSError)):
                m.set_art("a", raw, art_palette)

    def test_golf(self):
        m = media.Media()
        m.update(msg(id="v", pos=100.0, dur=360.0), 10.0)
        F = np.zeros((500, 21), np.float32)
        F[:, 0] = 0.5
        m.audio(10.0, F, 50, 5.0)
        w = m.wave()
        self.assertEqual([i for i, b in enumerate(w["bins"]) if b], list(range(100, 110)))
        self.assertEqual(w["drops"], [95.0])
        m.update(msg(id="ander", dur=360.0), 20.0)
        self.assertFalse(any(m.wave()["bins"]))

    def test_beeld(self):
        im = Image.new("RGBA", (300, 300))
        im.paste((250, 30, 40, 255), (0, 60, 300, 240))  # transparent bars at top and bottom
        b = io.BytesIO()
        im.save(b, "PNG")
        m = media.Media()
        m.update(msg(), 1.0)
        m.set_art("v1", b.getvalue(), art_palette)
        self.assertEqual(Image.open(io.BytesIO(m.art)).size, (300, 180))
        self.assertTrue(m.track()["art"] and m.colours())
        m.update(msg(id="v2"), 2.0)  # do not show the previous video's image with the next one
        self.assertIsNone(m.track()["art"])

    def test_kiezen(self):
        ff, s = "308046B0AF4A39CB", [("Chrome", True), ("308046B0AF4A39CB", False), ("Spotify.exe", True)]
        self.assertEqual([choose(s, a, l)
                for a, l in (("chrome", None), ("firefox", None), ("spotify", None), ("", "Chrome"), ("", None),
                ("mix", None), ("game", None))],
                         [0, 1, None, 0, None, 0, None])
        self.assertIsNone(choose([("Chrome", True), (ff, True)], "mix", None))


class Samples(unittest.TestCase):
    def test_samples(self):
        """Loops from a sample pack do not count in recognition, real songs do."""
        from library import is_sample
        f = lambda pad, titel, bron="bestand": is_sample(dict(id=f"file:{pad}:1:2", title=titel, source=bron))
        self.assertTrue(f("Soundtracks/Cymatics - Alchemy/x.wav", "Shogun"))
        self.assertTrue(f("a/b.wav", "Shogun - 128 BPM C Min Sweep"))
        for pad, titel in (("Hardstyle/Heroine.mp3", "Heroine (Pat B Remix)"), ("Techno/150 BPM.mp3", "150 BPM"),
                ("Rock/One Shot At Glory Days.mp3", "Sample And Hold"), ("Pop/Loops.mp3", "Loops")):
            self.assertEqual(f(pad, titel), False, titel)
        self.assertFalse(f("x", "Song 128 BPM C Min", "spotify"))


class NooitBevriezen(unittest.TestCase):
    def test_tel_voor_het_begin(self):
        """The first beat is just before the start of the sound: that gave an invalid number and frozen lamps."""
        import numpy as np
        import journey
        F = np.random.default_rng(1).random((3000, 21)).astype(np.float32)
        t = np.arange(-0.6, 60, 1.5)
        j = journey.Journey(F, t, np.arange(len(t)), [30.0], [(24.0, 30.0)], [(0.0, 24.0)])
        self.assertTrue(np.isfinite(j.heat).all())
        for pos in np.arange(0, 60, 0.5):
            self.assertTrue(np.isfinite(j.at(pos, 0.375).get("arc", 0)))

    def test_vangnet(self):
        """If the calculation goes wrong anyway, the lamps keep following the music."""
        import asyncio
        import math
        import numpy as np
        from tuning import Cue
        for fout in ("nan", "crash"):
            with tempfile.TemporaryDirectory() as d:
                config.DATA = d
                c = app.Core()
                c.s["running"], c.s["genre"], stuur = True, 0.0, []
                c.hue.send = lambda x: stuur.append(np.array(x))

                def kapot(now):
                    if fout == "crash":
                        raise ValueError("kapot")
                    return Cue(t=now, arc=math.nan)
                x = iter(range(10 ** 6))
                c.make_cue = kapot
                c.sound_cue = lambda now: (lambda i: Cue(t=now, club=1.0, beat=i // 20, phase=i % 20 / 20, bpm=150))(
                        next(x))

                async def even():
                    taak = asyncio.create_task(c.lights())
                    await asyncio.sleep(1.5)
                    taak.cancel()
                asyncio.run(even())
                self.assertGreater(len(stuur), 30)
                self.assertTrue(np.isfinite(np.array(stuur)).all())
                self.assertGreater(np.abs(np.diff(np.array(stuur), axis=0)).max(), 0.2, "de lampen staan stil")


class Tussenstand(unittest.TestCase):
    """Calm music must not strobe, and music without a kick that keeps going must not stay almost dark."""

    def test_luider_is_nog_geen_opbouw(self):
        import analysis
        import features
        import hearing
        import structure
        per, d = 0.375, 34.0
        raw = np.r_[np.zeros(50), np.full(170, 0.45), np.full(30, 0.15), np.linspace(0.4, 0.85, 90)]
        rustig, druk = np.full(340, 2.5), np.full(340, 9.0)
        k, first = structure.real_build(raw, rustig, d, 338, 80, per)
        self.assertLessEqual(k, 32)
        self.assertGreater(first, 27)
        # fast hits that push on: a long build-up after all
        self.assertEqual(structure.real_build(raw, druk, d, 338, 80, per)[0], 80)

    def speel(self, **kw):
        from show import Show
        from tuning import Cue
        s = dict(palette="auto", custom=[], saturation=1.0, panic=False, energy=1.0, size="auto", strobe=True,
                 white=1.0, strobe_level=0.7, bright=[0, 1.0])
        show, out = Show(1), []
        for i in range(1000):
            t = i / 50
            c = dict(t=t, club=1.0, drive=0.0, section="break", beat=int(t * 2.5), phase=t * 2.5 % 1, bpm=150,
                    level=0.5, flash=False)
            c.update({k: v(t) if callable(v) else v for k, v in kw.items()})
            out.append(show.render(Cue(**c), 6, s).max(1))
        return np.array(out)

    def test_drukke_muziek_zonder_kick(self):
        stil, druk = self.speel(), self.speel(pace=1.0)
        self.assertGreater(stil[250:].mean(), 0.3)  # very calm music also has enough light
        self.assertGreater(druk[250:].mean(), 0.3)
        beweging = lambda x: np.abs(np.diff(x[250:], axis=0)).mean()
        self.assertGreater(beweging(druk), 1.2 * beweging(stil))  # and it is livelier when the music is busier
        self.assertLess(np.abs(np.diff(druk, axis=0)).max(), 0.35)  # swell, not flash

    def test_zwelt_op_een_accent(self):
        x = self.speel(change=lambda t: 0.9 if t % 5 < 0.1 else 0.0)
        self.assertGreater(x[250:].max(), 0.4)
        self.assertLess(np.diff(x, axis=0).max(), 0.06)

    def test_opbouw_flitst_pas_als_het_mag(self):
        x = self.speel(section="build", progress=lambda t: t / 20, tension=lambda t: t / 20, flash=lambda t: t > 14)
        stap = np.diff(x, axis=0)
        self.assertLess(stap[:690].max(), 0.35)
        self.assertGreater(stap[720:].max(), 0.3)
        self.assertGreater(x[500:690].mean(), 1.3 * x[50:250].mean())  # and meanwhile the light does grow


class LangeOpbouw(unittest.TestCase):
    def test_bas_loopt_door(self):
        """A long build-up without drums, with the bass playing on: the drop after it belongs to it (as in Gimme
        Bass)."""
        import numpy as np
        import analysis as A
        r = np.random.default_rng(5)
        n, per = 160 * 50, 20                         # 150 bpm
        F = np.zeros((n, 21), np.float32)
        F[:, 5:9] = 0.01 * r.random((n, 4))
        hard = np.zeros(n, bool)
        hard[:50 * 50] = hard[130 * 50:] = True
        F[hard, 0], F[hard, 1:5] = 0.5, (0.65, 0.35, 0.3, 0.3)
        F[50 * 50:85 * 50, 0], F[50 * 50:85 * 50, 1:5] = 0.08, (0.4, 0.1, 0.1, 0.08)
        F[85 * 50:130 * 50, 0], F[85 * 50:130 * 50, 1:5] = 0.3, (0.4, 0.25, 0.6, 0.5)
        for i in range(0, n, per // 2):
            if hard[i]:
                F[i:i + 2, 5:9] += (0.8, 0.5, 0.5, 0.4) if i % per == 0 else (0.05, 0.3, 0.3, 0.6)
        a = analysis.analyse_track(F)
        self.assertTrue(any(abs(d - 130) < 0.6 for d in a["drops"]), a["drops"])
        b = [b for b, d in structure.flow(F, a, structure.drive_curve(F))[1] if abs(d - 130) < 0.6][0]
        self.assertTrue(78 < b < 95, b)


class Rustig(unittest.TestCase):
    def test_geen_flitsen_zonder_bewijs(self):
        """A calm part that swells briefly lets the light grow softly at most, it does not flash."""
        import random
        import numpy as np
        from show import Show
        from tuning import Cue
        s = dict(config.DEFAULTS, strobe=True, white=1.0, strobe_level=1.0, energy=1.0)
        top = {}
        for flash in (False, True):
            show, hi = Show(), 0
            show.rng = random.Random(1)
            show.reset(6)
            for i in range(500):
                x = i / 50 * 120 / 60
                out = show.build(Cue(t=i / 50, section="build", beat=int(x), phase=x % 1, bpm=120, progress=0.6,
                        flash=flash),
                                 6, [np.array([1.0, 0, 0]), np.array([0, 0, 1.0])], s, np.zeros((6, 3)), 8)[0]
                hi = max(hi, float(out.max()))
            top[flash] = hi
        self.assertLess(top[False], 0.35)
        self.assertGreater(top[True], 0.6)

    def test_bewijs(self):
        """A roll that gets faster and louder sounds like a build-up, the calm part before it does not."""
        import analysis as A
        from synth import SR, techno
        x, drop = techno(130)
        lv, rust, op = hearing.Live(), [], []
        for i in range(0, int(drop * SR) - 441, 441):
            t = (i + 441) / SR
            lv.push(x[i:i + 441], 100 + t)
            if lv.brain.out and t > drop - 32 * 60 / 130 + 2:  # the groove before it still counts for two seconds
                (rust if t < drop - 16 * 60 / 130 else op).append((lv.brain.out["rise"], lv.brain.flash))
        self.assertFalse(any(f for _, f in rust))
        self.assertGreater(max(p for p, _ in op), max(p for p, _ in rust) + 0.15)


class Klap(unittest.TestCase):
    def speel(self, echt):
        """20 s beat, 12 s calm, then a hit that keeps going (drop) or just stands alone."""
        import analysis as A
        r = np.random.default_rng(1)
        F = np.zeros((44 * 50, features.NF), np.float32)
        F[:, 0], F[:, 3], F[:, 4] = 0.25, 0.25, 0.2
        F[:, 5:9] = r.random((len(F), 4)) * 0.04
        def beat(a, b):
            for i in range(a, b, 20):
                F[i:i + 3, 5:9] = (0.9, 0.5, 0.4, 0.4)
                F[i:i + 12, 1] = 0.8
            F[a:b, 0], F[a:b, 1] = 0.7, np.maximum(F[a:b, 1], 0.5)
        beat(0, 1000)
        beat(1600, 2200 if echt else 1612)
        lv = hearing.Live()
        lv.ex, lv.floor = type("R", (), {"feed": lambda s, x: x})(), 0.75
        out = []
        for i in range(0, len(F), 5):
            lv.push(F[i:i + 5], 100 + (i + 5) / 50)
            out.append(lv.section)
        return out

    def test_drop(self):
        out = self.speel(True)
        self.assertNotIn("drop", out[210:320])
        self.assertIn("drop", out[320:328])
        self.assertTrue(all(s == "drop" for s in out[328:350]))

    def test_losse_klap(self):
        """A single hit in a calm part may look like a drop briefly at most; after that the calm part carries on."""
        out = self.speel(False)
        self.assertLessEqual(out.count("drop"), 7)
        self.assertTrue(set(out[330:400]) <= {"break", "build"}, out[320:400:5])



class Aanloop(unittest.TestCase):
    """A long, calm run-up to a drop: the colour gradient rolls more and more actively through the lamps, without
    flashing."""

    def speel(self, climb, n=6, heat=0.8, duur=40):
        import numpy as np
        from show import Show
        from tuning import Cue
        s = dict(palette="custom", custom=["#ff2060", "#7a00ff", "#1030ff"], saturation=1, bright=[0, 1],
                strobe=True, white=1.0,
                 strobe_level=0.7, energy=0.9, size="auto", panic=False)
        show, L = Show(2), []
        for i in range(duur * 50):
            t = i / 50
            L.append(
                    show.render(Cue(t=t, club=1, section="break", beat=int(t * 2.17), phase=t * 2.17 % 1, bpm=130,
                    level=0.6, drive=0.0,
                                     flash=False, climb=climb(t / duur) if climb else None, heat=heat), n, s))
        L = np.array(L)
        m = L.max(2)
        kleur = L / np.maximum(m[..., None], 1e-3)
        half = len(L) // 2
        d = [np.abs(m[a + 50:b] - m[a:b - 50]).mean() + np.abs(kleur[a + 50:b] - kleur[a:b - 50]).max(2).mean()
                for a, b in ((250, half), (half, len(L)))]
        samen = ((m[10:] - m[:-10] > 0.15).sum(1) >= n).sum() if n > 2 else 0
        return d[0], d[1], (m[6:] - m[:-6]).max(), samen

    def test_groeit_naar_de_drop_zonder_flits(self):
        a, b, sprong, samen = self.speel(lambda x: x)
        self.assertGreater(b, a * 1.15)
        self.assertLess(sprong, 0.4)
        self.assertEqual(samen, 0)
        self.assertGreater(b, 1.2 * self.speel(lambda x: 0.0)[1])

    def test_onbekende_muziek_en_elk_aantal_lampen(self):
        self.assertGreater(self.speel(None)[1], 1.1 * self.speel(lambda x: 0.0)[1])
        for n in (1, 2, 3, 11):
            self.assertLess(self.speel(lambda x: x, n=n, duur=15)[2], 0.45)

    def test_aanloop_zoeken(self):
        import numpy as np
        from library import climbs
        d = np.r_[np.ones(600), np.zeros(700), np.ones(300), np.zeros(40), np.ones(400)]
        c = climbs(d, [130.0, 164.0], 60 / 130)
        self.assertEqual(len(c), 1)  # a short break does not count
        self.assertAlmostEqual(c[0][0], 60, delta=3)
        self.assertEqual(c[0][1], 130.0)


if __name__ == "__main__":
    unittest.main()
