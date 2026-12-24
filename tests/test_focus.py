"""Focus: nooit flitsen, alles traag en zacht, en achteraf alles zoals het was. En de schakelaars van het podium."""
import asyncio
import json
import os
import sys
import tempfile
import unittest

import numpy as np
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app
from show import MODES, Brake, Cue, Show, focus_pace


def core(d):
    app.DATA = d
    app.core = app.Core()
    return app.core


def helder(o):
    return o.max(2)


class Grenzen(unittest.TestCase):
    """De zwaarste opbouw en drop van het demonummer in elke stand: hoe snel het licht hoogstens verandert, per lamp en voor de hele kamer."""

    @classmethod
    def setUpClass(cls):
        app.Demo.load()
        cls.song, cls.dur = app.Demo.song, app.Demo.dur
        cls.S = dict(app.DEFAULTS, running=True, focus=True, stage=app.STAGE)

    def speel(self, n=6, heat=1.0, van=0.0, tot=None, **kw):
        sh, o, delen = Show(5), [], []
        for i in range(int(van * 50), int((tot or self.dur) * 50)):
            c = Cue(t=100 + i / 50, **self.song.cue(i / 50 % self.dur))
            c.heat = heat
            o.append(sh.render(c, n, {**self.S, **kw}, None))
            delen.append(c.section)
            self.assertIsNone(sh.beam)
        o = np.array(o)
        self.assertTrue(np.isfinite(o).all() and o.min() >= 0 and o.max() <= 1)
        return o, np.array(delen)

    def binnen(self, o, stand, dt=0.02):
        lamp, kamer = focus_pace(stand)
        # elke lamp, elke kleur
        self.assertLessEqual(np.abs(np.diff(o, axis=0)).max(), lamp * dt + 1e-9)
        self.assertLessEqual(np.abs(np.diff(helder(o).mean(1))).max(), kamer * dt + 1e-9)              # de hele kamer

    def test_elke_stand(self):
        self.assertGreater((np.diff(helder(self.speel(focus=False, van=40, tot=55)[0]), axis=0) > 0.3).sum(), 20,
                "zonder Focus flitst dit nummer wel")
        beweging = []
        for stand in (0.0, *MODES.values()):
            o, delen = self.speel(van=36, tot=62, intensity=stand, genre=0.0, energy=1.0, strobe=True, lasers=True,
                    white=1.0, drops=2.0, builds=2.0, beat=2.0, flow=2.0, strobe_level=1.0)
            self.binnen(o, stand)
            u = helder(o)[250:]
            # een sprong van een kwart binnen een halve seconde bestaat niet
            for k in (5, 12, 25):
                self.assertLess(np.abs(u[k:] - u[:-k]).max(), 0.25)
            self.assertGreater(u.min(), 0.12, "geen enkele lamp wordt zwart, ook niet in de opbouw")
            self.assertLess(u.max(), 0.9, "nooit de volle felheid")
            p = o[250:].reshape(-1, 3)
            self.assertGreater((p.min(1) / p.max(1)).min(), 0.3, "pastel: nooit een harde volle kleur")
            self.assertFalse((p.min(1) > 0.75).any(), "geen witte klappen")
            beweging.append(np.abs(np.diff(u, axis=0)).mean() * 50)
        print("gemiddelde verandering per seconde bij 0, Calm, Soft, Default, High:", np.round(beweging, 3))
        self.assertGreater(beweging[-1], 1.5 * beweging[1], "een hogere stand beweegt meer")

    def test_elk_aantal_lampen_en_elk_genre(self):
        for n in (1, 2, 3, 10, 50):
            for heat in (0.1, 0.6, 1.0):
                self.binnen(self.speel(n, heat, van=40, tot=49, intensity=1.3)[0], 1.3)

    def test_helderheid_van_de_gebruiker(self):
        u = helder(self.speel(van=40, tot=50, intensity=1.3, bright=[0.0, 0.3])[0])
        self.assertLess(u.max(), 0.27)
        self.assertEqual(helder(self.speel(tot=5, bright=[0.0, 0.0])[0]).max(), 0)

    def test_fijnregeling_telt_niet_mee(self):
        """Wat onder Look fijn is afgesteld, staat op slot in Focus en verandert daar dus niets."""
        a, _ = self.speel(van=30, tot=45)
        b, _ = self.speel(van=30, tot=45, beat=2.0, flow=2.0, voice=2.0, contrast=2.0, builds=2.0, drops=2.0,
                genre=0.0, softness=0.0, white=1.0)
        self.assertTrue(np.array_equal(a, b))

    def test_overgangen(self):
        """Aanzetten midden in een drop, een lamp erbij of eraf, gewoon licht en stilte: nergens een schok."""
        sh, s, o = Show(3), dict(self.S), []
        for i in range(1500):
            c = Cue(t=i / 50, **self.song.cue(30 + i / 50))
            c.heat = 1.0
            if 900 <= i < 1100:
                c.section = "stil"
            if i == 1200:
                s["panic"] = True
            n = 5 if 600 <= i < 800 else 6
            uit = sh.render(c, n, {**s, "focus": i >= 300}, None)
            if i > 300:
                o.append(uit)
        for a, b in zip(o, o[1:]):
            if len(a) == len(b):
                self.assertLess(np.abs(a - b).max(), 0.011)
        self.assertGreater(min(q.max(1).mean() for q in o), 0.1)

    def test_valse_top(self):
        """Ook als de show zich inhoudt voor de echte drop, of een aanloop hoort, blijft Focus rustig en gaan de lampen niet uit."""
        sh, o = Show(5), []
        for i in range(1500):
            c = Cue(t=100 + i / 50, **self.song.cue(30 + i / 50))
            c.heat, k = 1.0, i // 150 % 3
            c.held, c.run, c.dark, c.flash = i % 150 / 25 if k == 1 else None, i % 150 / 150 if k == 0 else 0.0, k == 2, True
            c.section = "drop" if k == 2 and i % 150 > 50 else "build"
            o.append(sh.render(c, 6, {**self.S, "intensity": 1.3, "strobe": True, "lasers": True}, None))
            self.assertIsNone(sh.beam)
        self.binnen(np.array(o), 1.3)
        self.assertGreater(helder(np.array(o))[250:].min(), 0.12)

    def test_rem(self):
        """Ook met de ergst denkbare vraag: alle lampen elke tel van zwart naar wit."""
        for n in (1, 7):
            r, o = Brake(), []
            for i in range(500):
                o.append(r.apply(np.full((n, 3), float(i // 12 % 2)), 0.02, 0.4, 0.28).copy())
            o = np.array(o)
            self.assertLessEqual(np.abs(np.diff(helder(o).mean(1))).max(), 0.28 * 0.02 + 1e-9)
            self.assertLess(np.ptp(o[250:]), 0.15)
        self.assertEqual(r.apply(np.zeros((0, 3)), 0.02, 0.4, 0.28).shape, (0, 3))

    def test_buiten_focus_verandert_niets(self):
        """Dezelfde invoer geeft zonder Focus precies hetzelfde licht, of de nieuwe instellingen er nu bij zitten of niet."""
        kaal = {k: v for k, v in self.S.items() if k not in ("focus", "stage")}
        def loop(s):
            sh = Show(9)
            return [sh.render(Cue(t=i / 50, **self.song.cue(20 + i / 50)), 6, s, None) for i in range(600)]
        self.assertTrue(np.array_equal(loop(kaal), loop({**kaal, "focus": False, "stage": app.STAGE})))


class Instellingen(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.c = core(self.d.name)

    def tearDown(self):
        self.c.lib.close()
        self.d.cleanup()

    def zet(self, **v):
        self.c.command(dict(cmd="set", values=v), "ik")

    def opnieuw(self):
        self.c.lib.close()
        self.c = core(self.d.name)

    def test_alles_komt_terug(self):
        self.zet(intensity=1.3, energy=0.9, palette="custom", custom=["#112233"], bright=[0.2, 0.8], strobe=True,
                lasers=True, running=True, stage=dict(crowd=False))
        voor = json.loads(json.dumps(self.c.s))
        self.zet(focus=True)
        s = self.c.s
        self.assertEqual((s["focus"], s["intensity"], s["strobe"], s["lasers"]), (True, MODES["calm"], False, False))
        self.zet(intensity=1.0, palette="auto", bright=[0, 1])
        self.assertEqual((s["focus"], s["intensity"]), (True, 1.0))         # feller mag, Focus blijft aan
        self.zet(focus=True)                                                 # nog eens aan verandert niets
        self.assertEqual(s["intensity"], 1.0)
        self.opnieuw()                                                       # ook over een herstart heen
        self.assertTrue(self.c.s["focus"])
        self.zet(focus=False)
        self.assertEqual(self.c.s, voor)
        self.assertNotIn("before", self.c.cfg)

    def test_wie_al_lager_stond_blijft_lager(self):
        self.zet(intensity=0.05, strobe=False)
        self.zet(focus=True)
        self.assertEqual(self.c.s["intensity"], 0.05)
        self.zet(focus=False)
        self.assertFalse(self.c.s["strobe"])

    def test_vast(self):
        """Geen enkele opdracht zet flitsen, lasers of het podium aan zolang Focus aan staat."""
        c = self.c
        self.zet(running=True)
        c.command(dict(cmd="hold", kind="white"), "gsm")
        self.assertTrue(c.holds)
        self.zet(focus=True)
        self.assertFalse(c.holds, "een ingedrukte knop laat los")
        for m in (dict(cmd="set", values=dict(strobe=True, lasers=True, stage=dict(crowd=False))),
                dict(cmd="preset", name="Party"), dict(cmd="preset_nr", nr=1), dict(cmd="defaults"),
                  dict(cmd="hold", kind="white"), dict(cmd="hold", kind="color"), dict(cmd="toggle"),
                      dict(cmd="toggle"), dict(cmd="panic"), dict(cmd="set", values=dict(running=True))):
            c.command(m, "gsm")
            self.assertEqual((c.s["focus"], c.s["strobe"], c.s["lasers"], c.s["stage"]),
                    (True, False, False, app.STAGE), m)
            self.assertFalse(c.holds, m)
        app.Demo.load()
        d, u = app.Demo(), []
        d.t = 43.0                       # vlak voor de drop
        for _ in range(200):
            f = d.frames({**c.s, "intensity": 1.3})
            u += f[0]
            self.assertIsNone(f[3])
        self.assertLess(np.abs(np.diff(np.array(u), axis=0)).max(), 4)        # van de 255, ook het demonummer

    def test_stemming_bewaart_de_eigen_keuze(self):
        self.zet(strobe=True, lasers=True)
        self.zet(focus=True)
        self.c.command(dict(cmd="save_preset", name="Rustig"), "ik")
        p = self.c.cfg["presets"]["Rustig"]
        self.assertEqual((p["strobe"], p["lasers"], p["intensity"]), (True, True, MODES["calm"]))
        self.assertTrue(next(q for q in self.c.state()["presets"] if q["name"] == "Rustig")["on"])
        self.assertTrue(set(p) == set(app.LOOK))

    def test_echte_lampen_schrikken_nooit(self):
        """De laatste rem voor de lampen: starten, een lamp aan of uit, een fout en een andere vertraging."""
        c = self.c
        self.zet(running=True, focus=True, intensity=1.3)
        c.brake.last, o, r = np.zeros((6, 3)), [], np.random.default_rng(1)
        for i in range(600):
            o.append(c.braked(r.integers(0, 2, (6, 3)).astype(float) if i % 7 else np.zeros((6, 3)), i / 50))
        o = np.array(o)
        self.assertLessEqual(np.abs(np.diff(o, axis=0)).max(), focus_pace(1.3)[0] * 0.02 + 1e-9)
        self.zet(focus=False)
        x = r.random((6, 3))
        self.assertIs(c.braked(x, 13.0), x)                                   # buiten Focus onaangeroerd

    def test_oude_en_foute_instellingen(self):
        self.c.lib.close()
        p = self.c.path
        with open(p, encoding="utf8") as f:
            oud = json.load(f)
        def met(**kw):
            with open(p, "w", encoding="utf8") as f:
                json.dump({**oud, **kw}, f)
            self.c = core(self.d.name)
            self.c.lib.close()
            return self.c.s
        kaal = {k: v for k, v in oud["settings"].items() if k not in ("stage", "focus")}
        s = met(settings=kaal)
        self.assertEqual((s["stage"], s["focus"]), (app.STAGE, False))
        self.assertIsNot(s["stage"], app.STAGE)
        s = met(settings={**kaal, "stage": {"crowd": False, "wall": "nee", "motion": "wild", "onzin": True}})
        self.assertEqual(s["stage"], {**app.STAGE, "crowd": False})
        for fout in (None, 5, "x", {"intensity": "hoog", "running": True, "key": "x"}):
            s = met(settings={**kaal, "focus": True, "strobe": True, "running": False}, before=fout)
            self.assertEqual((s["focus"], s["strobe"], s["lasers"]), (True, False, False))
            self.c.command(dict(cmd="set", values=dict(focus=False)), "ik")
            self.assertEqual((s["focus"], s["running"]), (False, False))
            self.assertEqual(set(s), set(app.DEFAULTS))
        self.assertEqual(app.clean(dict(focus="ja", stage=[1])), {})
        self.assertEqual(app.clean(dict(focus=1, stage=dict(crowd=1, motion=[]))), {})
        self.assertEqual(app.clean(dict(stage=dict(crowd=False, motion="still"))),
                dict(stage=dict(crowd=False, motion="still")))

    def test_podium_deels_aanpassen(self):
        self.zet(stage=dict(crowd=False))
        self.zet(stage=dict(motion="gentle"))
        self.assertEqual(self.c.s["stage"], {**app.STAGE, "crowd": False, "motion": "gentle"})
        self.assertTrue(app.STAGE["crowd"])
        self.assertNotIn("stage", app.LOOK)


class Kopie(unittest.IsolatedAsyncioTestCase):
    async def test_reservekopie(self):
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            web = TestClient(TestServer(app.site()))
            await web.start_server()
            ik = {"Cookie": "ls=" + c.cfg["cookie"]}
            c.command(dict(cmd="set", values=dict(intensity=1.3, strobe=True)), "ik")
            c.command(dict(cmd="set", values=dict(focus=True)), "ik")
            k = (await (await web.get("/api/backup", headers=ik)).json())["settings"]
            self.assertEqual((k["focus"], k["intensity"], k["strobe"]), (True, 1.3, True))
            k["intensity"] = 0.7
            r = await web.post("/api/backup", json=dict(app="licht-show", settings=k), headers=ik)
            self.assertEqual((r.status, c.s["focus"], c.s["intensity"], c.s["strobe"]),
                    (200, True, MODES["calm"], False))
            c.command(dict(cmd="set", values=dict(focus=False)), "ik")
            self.assertEqual((c.s["intensity"], c.s["strobe"]), (0.7, True))
            await web.close()
            for t in list(c.tasks):
                t.cancel()
            c.lib.close()
            await asyncio.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
