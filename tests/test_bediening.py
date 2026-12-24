import asyncio
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app


class Bediening(unittest.TestCase):
    def test_automatisch_instellen(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c, real, metingen = app.Core(), app.A.speaker_delay, iter([(0.30, 1.0), (0.52, 1.5), (0.83, 1.4),
                    (0.84, 1.4)])
            for v in c.live.values():
                v.silent = lambda n: False
            app.A.speaker_delay = lambda *a: next(metingen)
            try:
                c.command(dict(cmd="calibrate"), 1)
                t = c.calib["t0"]
                for i in range(12):
                    c.calibrate(t + i)
            finally:
                app.A.speaker_delay = real
            self.assertEqual((c.calib["state"], c.s["delay_ms"]), ("klaar", 840))
            c.live["pc"].silent = lambda n: True
            c.command(dict(cmd="calibrate"), 1)
            c.calibrate(c.calib["t0"] + 3)
            self.assertIn("PC", c.calib["text"])
            c.calibrate(c.calib["t0"] + 61)
            self.assertEqual((c.calib["state"], c.s["delay_ms"]), ("mislukt", 840))

    def test_speakervertraging(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.command(dict(cmd="set", values={"delay_ms": 800}), 1)
            self.assertEqual(c.s["delay_ms"], 800)
            f = lambda i: np.full((6, 3), i / 1000)
            o = [c.delayed(f(i), 100 + i * 0.02) for i in range(200)]
            self.assertEqual(o[30].max(), 0)
            self.assertTrue(all(39 <= i - round(o[i].max() * 1000) <= 41 for i in range(60, 200)))
            self.assertEqual(c.delayed(f(500), 104, direct=True).max(), 0.5)  # knoppen en noodstop meteen
            c.live["gsm"].silent = lambda n: False
            c.s["source"] = "gsm"
            self.assertEqual(c.delayed(f(600), 105).max(), 0.6)

    def test_panic_then_start(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.command(dict(cmd="toggle"), 1)
            c.command(dict(cmd="hold", kind="white"), 1)
            self.assertTrue(c.holds)
            c.command(dict(cmd="panic"), 1)
            self.assertEqual((c.s["running"], c.s["panic"], c.holds), (False, True, {}))
            c.command(dict(cmd="hold", kind="white"), 1)
            self.assertFalse(c.holds)
            c.command(dict(cmd="toggle"), 1)
            self.assertEqual((c.s["running"], c.s["panic"]), (True, False))

    def test_pauze(self):
        """Spotify op pauze: praten of gamegeluid laat de show stilstaan, echte muziek niet."""
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.cfg["spotify"]["refresh"] = "x"
            lv = c.live["pc"]
            lv.silent = lambda now: False
            lv.push(np.random.default_rng(0).normal(size=22050 * 2).astype(np.float32) * 0.1, 100.0)
            tr = dict(id="1", name="a", artist="b", dur=100, art=None)
            for speelt, beat, track, wil in ((False, False, None, "stil"), (False, True, None, "groove"),
                    (False, True, tr, "groove"), (True, False, tr, "groove")):
                c.pulse_t = -99.0
                c.sp.playing, lv.pulse, c.sp.track = speelt, beat, track
                self.assertEqual(c.make_cue(100.0).section, wil, (speelt, beat))
            c.sp.playing, lv.pulse = False, True  # YouTube: een rustig stuk mag, daarna stil
            c.make_cue(100.0)
            lv.pulse = False
            self.assertEqual([c.make_cue(t).section for t in (110.0, 125.0)], ["groove", "stil"])

    def test_alleen_spotify_leren(self):
        """Uit Chrome of een onbekend programma mag nooit een Spotify-nummer geleerd worden."""
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            now = app.time.monotonic()
            self.assertFalse(c.from_spotify("pc", now))
            c.command(dict(cmd="agent", state="ok", app="", dev="Voicemeeter Input"), 1)
            self.assertFalse(c.from_spotify("pc", now))
            c.command(dict(cmd="agent", state="ok", app="spotify", dev="VAIO3"), 1)
            self.assertTrue(c.from_spotify("pc", now))
            self.assertFalse(c.from_spotify("pc", now + 60))  # pc-programma gestopt
            c.wrong = True
            self.assertFalse(c.from_spotify("pc", now))

    def test_exacte_positie(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.sp.track = dict(id="a" * 22, name="a", artist="b", dur=100.0, art=None)
            c.command(dict(cmd="spice", id="a" * 22, pos=12.5, playing=True), 1)
            self.assertTrue(c.sp.playing)
            self.assertAlmostEqual(c.sp.position(app.time.monotonic()), 12.5, delta=0.1)
            self.assertFalse(c.sp.wake.is_set())
            c.command(dict(cmd="spice", id="a" * 22, pos=5000, playing=True), 1)
            self.assertAlmostEqual(c.sp.pos, 12.5)
            c.command(dict(cmd="spice", id="b" * 22, pos=1, playing=True), 1)  # nieuw nummer: meteen navragen
            self.assertTrue(c.sp.wake.is_set())
            self.assertAlmostEqual(c.sp.pos, 12.5)

    def test_plan_van_spotify(self):
        """Een onbekend nummer volgt Spotify's analyse op de exacte stand, zonder dat er geluid binnenkomt."""
        from test_koppeling import spotify_analyse
        a, drops = spotify_analyse()
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.cfg["spotify"]["refresh"] = "x"
            c.s["spotify_data"] = True
            c.plans.add("a" * 22, a)
            c.plans.items = {}  # zoals na een herstart: enkel nog op schijf
            c.sp.track = dict(id="a" * 22, name="Papi", artist="b", dur=a["dur"], art=None)

            async def speel():
                m = asyncio.create_task(c.matcher())
                for _ in range(100):            # eerst de analyse laden: hoelang dat duurt hangt van de pc af
                    if "a" * 22 in c.plans.items:
                        break
                    await asyncio.sleep(0.1)
                c.command(dict(cmd="spice", id="a" * 22, pos=drops[0] - 1.8, playing=True), 1)
                await asyncio.sleep(1.7)
                voor = c.make_cue(app.time.monotonic())
                await asyncio.sleep(0.4)
                na = c.make_cue(app.time.monotonic())
                c.command(dict(cmd="spice", id="a" * 22, pos=drops[0] + 0.4, playing=False), 1)
                stil = c.make_cue(app.time.monotonic())
                m.cancel()
                return voor, na, stil
            voor, na, stil = asyncio.run(speel())
            self.assertEqual((voor.section, na.section, stil.section), ("build", "drop", "stil"))
            self.assertLess(na.since_drop, 0.6)
            self.assertEqual(c.known, None)
            self.assertTrue(c.wave()["full"])

    def test_eigen_gehoor_leidt(self):
        """Hoort de app het nummer, dan volgt het licht haar eigen analyse. Wat Spotify zelf weet, is alleen reserve."""
        from test_koppeling import spotify_analyse
        a, drops = spotify_analyse()
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.cfg["spotify"]["refresh"] = "x"
            c.s["spotify_data"] = True
            c.plans.add("a" * 22, a)
            ent = c.plans.items["a" * 22].keep(True)
            now = app.time.monotonic()
            c.sp.track, c.sp.playing = dict(id="a" * 22, name="x", artist="b", dur=a["dur"], art=None), True
            c.last_ent, c.lock = ent, (ent, now - drops[0] - 1, "klok")
            self.assertEqual(c.make_cue(now).section, "drop")          # niets te horen: Spotify's plan
            self.assertEqual(c.wave()["drops"], ent.a["drops"])
            c.source, c.from_spotify = lambda now: "pc", lambda src, now: True
            c.live_cue = lambda lv, t, now: app.Cue(t=now, section="break", song="gehoor")
            self.assertEqual(c.make_cue(now).song, "gehoor")
            self.assertIsNone(c.known)
            # de pagina toont geen drops die het licht niet volgt
            self.assertEqual(c.wave()["drops"], [])

    def test_spoelen(self):
        """Na spoelen volgt het licht meteen de nieuwe plek, ook als het nummer eerst op geluid gevolgd werd."""
        import numpy as np
        from test_koppeling import spotify_analyse
        a, drops = spotify_analyse()
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.cfg["spotify"]["refresh"] = "x"
            c.s["spotify_data"] = True
            c.plans.add("a" * 22, a)
            ent = c.plans.items["a" * 22].keep(True)
            ent.meta = {**ent.meta, "source": "spotify"}      # gedraagt zich als een geleerd nummer
            now = app.time.monotonic()
            c.sp.track, c.sp.playing = dict(id="a" * 22, name="x", artist="b", dur=a["dur"], art=None), True
            c.entry = lambda: ent
            c.learn.track, c.learn.offs = c.sp.track, [40.0 - now] * 7
            c.learn.rows = [(now - 9 + i, np.zeros((50, app.A.NF), np.float32)) for i in range(9)]
            c.last_ent, c.lock = ent, (ent, now - 40.0, "geluid")
            c.sp.pos, c.sp.pos_t = 40.2, now
            c.make_cue(now)
            self.assertEqual(c.lock[2], "geluid")              # een klein verschil is geen spoelen
            c.sp.pos = drops[0] + 1.0
            q = c.make_cue(now)
            self.assertEqual((c.lock[2], q.section), ("klok", "drop"))
            self.assertAlmostEqual(q.since_drop, 1.0, delta=0.3)
            self.assertTrue(all(t < now - 2 for t, _ in c.learn.rows))
            c.learn.audio(now, np.zeros((50, app.A.NF), np.float32))
            self.assertTrue(all(t < now - 2 for t, _ in c.learn.rows))  # nog geen nieuwe stand: niets leren
            c.learn.spotify(c.sp.track, c.sp.pos, now)
            c.learn.audio(now, np.zeros((50, app.A.NF), np.float32))
            self.assertEqual(len(c.learn.rows), 1)

    def test_terugspoelen_onbekend_nummer(self):
        """Terug naar de zangintro van een nummer dat de app nog niet kent: dat is geen break na de drop."""
        import analysis as A
        rng = np.random.default_rng(5)
        F = np.zeros((2600, A.NF), np.float32)
        F[:, 0], F[:, 3:5] = 0.2, 0.3
        F[:, 5:9] = 0.1 * rng.random((2600, 4))
        for i in range(0, 1300, 20):
            F[i, 5:9], F[i:i + 12, 1:3] = 0.6, 0.8
        i = 1300
        while i < 2590:                                  # een stem: ongelijke aanslagen zonder bas
            F[i, 7:9] = rng.uniform(0.25, 0.5)
            i += int(rng.integers(8, 34))

        class Rijen:
            def feed(self, r):
                return r
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.sp.track, c.sp.playing = dict(id="q", name="x", artist="b", dur=120.0, art=None), True
            lv = c.live["pc"]
            lv.ex, lv.silent, lied = Rijen(), lambda n: False, lv.trail.song
            flits = 0
            for i in range(len(F)):
                t = 1000 + (i + 1) / 50
                if i % 150 == 0 or i == 1300:       # een meting van Spotify; bij 1300 is er teruggespoeld
                    c.sp.pos, c.sp.pos_t = (30 + i / 50 if i < 1300 else (i - 1300) / 50) + 0.3 * rng.random(), t
                lv.push(F[i:i + 1], t)
                q = c.make_cue(t)
                if i == 1299:
                    self.assertFalse(lv.intro)
                    self.assertEqual(lv.trail.song, lied)
                if i == 1301:
                    self.assertTrue(lv.intro)
                    self.assertEqual(lv.trail.song, lied + 1)
                flits += i > 1350 and q.section == "build" and q.flash
            self.assertEqual(flits, 0)
            c.sp.playing = False                    # pauzeren en iets later hervatten is geen spoelen
            c.make_cue(t + 1)
            c.sp.pos, c.sp.pos_t, c.sp.playing = c.sp.pos + 3, t + 9, True
            self.assertFalse(c.moved(t + 9))
            c.sp.pos += 30
            self.assertTrue(c.moved(t + 9.1))

    def test_al_gehoord_na_terugspoelen(self):
        """Wie halverwege terugspoelt, krijgt voor het stuk dat al gehoord is meteen de geplande show."""
        from test_koppeling import techno
        import analysis as A
        x, drop = techno(130, seed=4)
        F = A.Extractor().feed(x)
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.lib.work = lambda fn, *a: fn(*a)
            tr = dict(id="q", name="Nieuw", artist="b", dur=len(F) / 50, art=None)
            now = app.time.monotonic()
            t0, n = now - 70, 60 * 50               # 60 van de 75 s gehoord, dan terug naar 5 s
            c.sp.track, c.sp.playing = tr, True
            for i in range(0, n, 50):
                if i % 150 == 0:
                    c.learn.spotify(tr, i / 50, t0 + i / 50)
                c.learn.audio(t0 + i / 50, F[i:i + 50])
            self.assertIsNone(c.entry())
            c.sp.pos, c.sp.pos_t = 5.0, now
            for q in range(3):
                c.learn.spotify(tr, 5.0 + 0.01 * q, now + 0.01 * q)
            asyncio.run(c.heard_before(now))
            e = c.entry()
            self.assertIsNotNone(e)
            self.assertEqual(e.meta["source"], "gehoord")
            self.assertAlmostEqual(e.until, 60, delta=2)
            self.assertAlmostEqual(e.a["drops"][0], drop, delta=0.15)
            c.sp.pos, c.sp.pos_t = drop + 0.3, now
            c.jumped(now)
            q = c.make_cue(now)
            self.assertEqual((q.section, c.known), ("drop", "Nieuw"))
            w = c.wave()
            self.assertFalse(w["full"])
            self.assertTrue(w["drops"])
            c.sp.pos = 59.5                         # hierna is het weer onbekend terrein
            self.assertIsNone(c.entry())

    def test_uitgangen(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.command(dict(cmd="agent", state="ok", app="firefox", dev="JBL",
                    outs=[dict(name="JBL", apps=["firefox"]), "onzin", dict(name="x" * 500, apps=None)]),
                    1)
            a = c.state()["agent"]
            self.assertEqual([len(o["name"]) for o in a["outs"]], [3, 120])
            c.command(dict(cmd="agent", state="ok", outs="fout"), 1)
            self.assertEqual(c.state()["agent"]["outs"], [])
            c.command(dict(cmd="set", values=dict(device="JBL")), 1)
            self.assertEqual(c.s["device"], "JBL")
            c.command(dict(cmd="set", values=dict(device=5)), 1)
            self.assertEqual(c.s["device"], "JBL")

    def test_wit_bij_oude_instellingen(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.cfg.update(versie=2, hue={"user": "u"})
            del c.cfg["setup"]
            c.cfg["settings"] = dict(strobe=True, strobe_white=False, mode="club", energy=0.6, strobe_level=0.4)
            c.cfg["presets"] = {"Chill": dict(mode="ambient", strobe=False, energy=0.3),
                    "Gamen": dict(mode="auto", strobe=False),
                    "Eigen": dict(mode="auto", strobe=True, strobe_white=True)}
            c.save()
            c = app.Core()
            # Club: voluit voor elk genre
            self.assertEqual((c.s["intensity"], c.s["genre"], c.s["white"], c.s["energy"]), (1.0, 0.0, 0.0, 0.6))
            P = c.cfg["presets"]
            self.assertEqual([P[k]["intensity"] for k in ("Chill", "Gaming", "Eigen")], [0.1, 0.4, 1.0])
            self.assertTrue(P["Gaming"]["strobe"] and "mode" not in c.s and "strobe_white" not in c.s)
            # wie al gekoppeld is, krijgt geen uitleg voor beginners
            self.assertTrue(c.cfg["setup"])
            c.s["white"] = 0.5
            c.save()
            self.assertEqual(app.Core().s["white"], 0.5)       # daarna blijft je eigen keuze staan

    def test_golf_en_speler(self):
        import asyncio
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            self.assertEqual(c.wave(), {"id": None})
            c.sp.track, c.sp.playing = dict(id="1", name="a", artist="b", dur=100.0, art=None), True
            self.assertEqual(c.wave()["bins"], [])
            for i in range(40):  # 40 s geluisterd van 100 s
                if i % 3 == 0:
                    c.learn.spotify(c.sp.track, float(i), 1000.0 + i)
                c.learn.audio(1000.0 + i, np.ones((50, app.A.NF), np.float32))
            w = c.wave()
            self.assertFalse(w["full"])
            self.assertAlmostEqual(sum(b is not None for b in w["bins"]) / len(w["bins"]), 0.4, delta=0.03)
            with self.assertRaisesRegex(RuntimeError, "Reconnect"):  # oude koppeling zonder toestemming
                asyncio.run(c.sp.control("next"))
            for a, v in (("wis", None), ("seek", "x"), ("seek", -1), ("repeat", "altijd"), ("shuffle", 1)):
                with self.assertRaisesRegex(RuntimeError, "Unknown"):
                    asyncio.run(c.sp.control(a, v))

    def test_invalid_settings(self):
        self.assertEqual(
                app.clean(dict(max_hz=99, saturation=9, energy="x", mode="y", bright=[2, -1], custom=["rood"],
                key="z")),
                         dict(saturation=1, bright=[0, 1]))


if __name__ == "__main__":
    unittest.main()
