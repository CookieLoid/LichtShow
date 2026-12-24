"""Wat er in versie 0.1 bijkwam: de vier standen, elk aantal lampen, vanzelf starten, de muziekmap, de lijst met nummers en de reservekopie."""
import asyncio
import json
import os
import re
import sys
import tempfile
import unittest

import numpy as np
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app
import genre
import library
import moments
from show import GENTLE, MODES, TUNE, Cue, Show, allowed, many


def core(d):
    app.DATA = d
    app.core = app.Core()
    return app.core


class Standen(unittest.TestCase):
    """Het ingebouwde demonummer, met een rustig stuk, een opbouw en een drop."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            cls.S = dict(core(d).s, running=True, panic=False)
        cls.demo = app.Demo()

    def speel(self, n=6, heat=0.95, van=0.0, tot=None, **kw):
        """(licht per lamp, kleuren, deel, wat de show zegt te doen) per beeld van 20 ms."""
        sh, o, delen, zin = Show(5), [], [], []
        for i in range(int(van * 50), int((tot or self.demo.dur) * 50)):
            c = Cue(t=i / 50, **self.demo.song.cue(i / 50 % self.demo.dur))
            c.heat = heat
            o.append(sh.render(c, n, {**self.S, **kw}, None))
            delen.append(c.section)
            zin.append(sh.doing(c))
        o = np.array(o)
        self.assertTrue(np.isfinite(o).all() and o.min() >= 0 and o.max() <= 1)
        return o.max(2), o, np.array(delen), zin

    @staticmethod
    def sprong(u, k=3):
        return (u[k:] - u[:-k]).max()

    def test_vier_standen(self):
        """Calm gloeit, Soft zwelt aan zonder schok, Default geeft de volle show en High doet daar nog iets bovenop."""
        r = {}
        for naam, v in MODES.items():
            u, o, delen, zin = self.speel(intensity=v)
            wit = ((o.min(2) > 0.55) & (delen == "drop")[:, None]).any(1).sum()
            r[naam] = (self.sprong(u),
                    (np.diff((u[3:] - u[:-3] > 0.45).astype(int), axis=0) == 1).sum() / self.demo.dur, wit)
            self.assertTrue(all(isinstance(z, str) and z for z in zin))
            if naam in ("calm", "soft"):
                self.assertFalse(any("lash" in z or "Drop!" in z for z in zin))
        print("grootste stap, sprongen per seconde, witte beelden in de drop:",
                {k: tuple(np.round(v, 2)) for k, v in r.items()})
        self.assertLess(r["calm"][0], 0.15)
        self.assertLess(r["soft"][0], 0.45)
        self.assertEqual(r["soft"][1], 0)
        self.assertGreater(r["default"][1], 1.5)
        self.assertGreater(r["default"][2], 10)
        self.assertGreater(r["high"][1], 1.1 * r["default"][1])

    def test_balk_loopt_op(self):
        """Elke stap naar rechts op de balk geeft meer, of minstens evenveel, en nooit meer dan bij het nummer past."""
        for heat in (0.12, 0.4, 0.62, 0.95):
            v = [allowed(heat, x) for x in np.linspace(0, 1, 21)]
            self.assertTrue(all(b >= a - 1e-9 for a, b in zip(v, v[1:])))
            self.assertAlmostEqual(v[-1], heat)
            top = allowed(heat, 1.3)
            self.assertGreaterEqual(top, heat)
            self.assertEqual(top < GENTLE, heat < GENTLE)           # ook High laat rustige muziek nooit flitsen
        self.assertEqual(allowed(0.12, 1.0, genre=0.0), 1.0)        # genre uit: elk nummer de volle show

    def test_zachtheid(self):
        """Het algoritme kiest zelf hoe zacht een flits is: een harde drop slaat in, dezelfde muziek op halve kracht golft."""
        s = {**self.S, "intensity": 1.0}
        def zacht(heat, **kw):
            sh = Show(5); sh.reset(6)
            return sh.softly(Cue(t=100.0, heat=heat, **kw), {**TUNE, **s})
        self.assertEqual(zacht(1.0, section="drop", since_drop=1.0, drive=1.0), 0)
        self.assertEqual(zacht(1.0, section="groove", since_drop=60.0, drive=1.0), 0)
        self.assertGreater(zacht(0.6, section="groove", since_drop=60.0, drive=0.6), 0.15)
        self.assertLess(zacht(0.6, section="build", progress=1.0, flash=True, drive=0.6), 0.05)
        schok = lambda u: ((u[1:] - u[:-1]) > 0.6).sum() * 50 / len(u)
        hard, warm = (schok(self.speel(tot=20, heat=h)[0]) for h in (0.95, 0.55))
        print("scherpe sprongen per seconde, volle techno en warme groove:", round(float(hard), 2),
                round(float(warm), 2))
        self.assertGreater(hard, 1)
        self.assertLess(warm, 0.5 * hard)

    def test_strobes_uit(self):
        """Wie flitsen uitzet, krijgt er geen enkele, ook niet in de drop."""
        u = self.speel(strobe=False)[0]
        self.assertLess(self.sprong(u), 0.5)

    def test_elk_aantal_lampen(self):
        """Van een tot twintig lampen: elke lamp doet mee, en behalve bij de eerste seconde flitst nooit meer dan de helft samen."""
        for n in (1, 2, 3, 4, 6, 10, 20):
            u = self.speel(n)[0]
            self.assertTrue((u.max(0) > 0.4).all(), n)
            samen = (u[52:] - u[50:-2] > 0.3).sum(1)
            if n > 3:
                self.assertLessEqual(samen.max(), n // 2, n)
        self.assertEqual([many(n, 2) for n in (2, 6, 12, 20)], [2, 2, 4, 7])
        self.assertTrue(all(many(n, k) <= n // 2 for n in range(7, 40) for k in (1, 2, 3)))

    def test_podium(self):
        """Wat de pagina over de muziek krijgt, is altijd kort en leesbaar."""
        for i in range(0, int(self.demo.dur * 50), 25):
            c = Cue(t=i / 50, **self.demo.song.cue(i / 50))
            f = app.scene(c)
            self.assertEqual(len(f), 10)
            self.assertIn(f[0], range(5))
            self.assertTrue(0 <= f[1] <= 100 and 0 <= f[4] <= 100 and 0 <= f[8] <= 100)
            self.assertLess(len(json.dumps(f)), 60)
        beelden, doet, sc, _ = app.Demo().frames(self.S)
        self.assertEqual(np.array(beelden).shape, (2, 6, 3))
        self.assertTrue(doet and len(sc) == 10 and len(sc[9]) == 10 and len(json.dumps(sc)) < 110)


class Vanzelf(unittest.TestCase):
    def test_starten_en_stoppen(self):
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            c.s["autostart"], c.s["running"], c.s["stop_after"] = True, False, 2
            stil, spel = Cue(section="stil"), Cue(section="groove")
            c.quiet_t = c.loud_t = 0.0
            c.cue = spel
            c.auto(1.0)
            self.assertFalse(c.s["running"])        # een kort geluidje telt nog niet
            c.auto(2.0)
            self.assertTrue(c.s["running"])
            c.s["running"], c.by_hand = False, True     # zelf gestopt in hetzelfde nummer
            for t in (3.0, 10.0, 60.0):
                c.auto(t)
            self.assertFalse(c.s["running"])
            c.cue = stil                            # de muziek houdt op: daarna mag het weer vanzelf
            c.auto(70.0)
            c.cue = spel
            c.auto(75.0)
            self.assertTrue(c.s["running"])
            c.cue = stil
            c.auto(75.0 + 119)
            self.assertTrue(c.s["running"])
            c.auto(75.0 + 121)                      # twee minuten stil
            self.assertFalse(c.s["running"])
            c.lib.close()

    def test_paniek_blijft_de_baas(self):
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            c.s["autostart"], c.s["running"], c.s["panic"], c.cue, c.quiet_t = True, False, True, Cue(
                    section="groove"), 0.0
            c.auto(10.0)
            self.assertFalse(c.s["running"])
            c.lib.close()


class Muziek(unittest.TestCase):
    def test_genre_uit_de_map(self):
        g = library.folder_genre
        self.assertEqual(g("Techno/lied.mp3"), "Techno")
        self.assertEqual(g("Mijn muziek/Hardstyle/album/lied.mp3"), "Hardstyle")
        # een map zonder genre: dan het label in het bestand
        self.assertEqual(g("Kevin/lied.mp3", "House"), "House")
        self.assertEqual(g("lied.mp3", "Techno"), "Techno")
        self.assertEqual(g("lied.mp3"), "")
        self.assertEqual(g("Kevin\\lied.mp3"), "Kevin")

    def test_remix_aan_de_titel(self):
        """Spotify schrijft "Titel - X Remix", je bestand heet "Titel (X Remix)": dat is hetzelfde nummer, vanaf de eerste seconde."""
        class Item:
            def __init__(self, title, artist, dur, name):
                self.meta, self.a = dict(source="bestand", title=title, artist=artist,
                        id="bestand:" + name), dict(dur=dur)
        L = library.Library.__new__(library.Library)
        L.items = {i: Item(*q) for i, q in enumerate([
            ("Woops (Dimitri Vegas & Junkie Kid Remix)", "Bountyhunter", 159, "Techno/a.flac"),
                ("Woops", "Bountyhunter", 159.4, "Techno/b.flac"),
                ("Heroine", "Dutch Disorder", 143, "Hardcore/Dutch Disorder - Heroine (Pat B Remix).mp3"),
            ("Feel So Close", "Calvin Harris", 206, "House/c.mp3")])}
        t = lambda *q: (lambda e: e and e.meta["id"][8:])(L.own(*q))
        self.assertEqual(t("Woops - Dimitri Vegas & Junkie Kid Remix", "Dj Bountyhunter", 159.2), "Techno/a.flac")
        self.assertEqual(t("Woops", "Dj Bountyhunter", 159), "Techno/b.flac", "het gewone nummer is niet de remix")
        self.assertEqual(t("Heroine - Pat B Remix", "Dutch Disorder", 143.5),
                "Hardcore/Dutch Disorder - Heroine (Pat B Remix).mp3")
        self.assertEqual(t("Feel So Close - Radio Edit", "Calvin Harris", 206), "House/c.mp3")
        self.assertIsNone(t("Woops - Iemand Anders Remix", "Dj Bountyhunter", 159),
                "een andere remix is een ander nummer")
        self.assertIsNone(t("Woops - Dimitri Vegas & Junkie Kid Remix", "Dj Bountyhunter", 170))

    def test_mappen_bekijken(self):
        with tempfile.TemporaryDirectory() as d:
            for m in ("Techno", "pop", ".verborgen"):
                os.mkdir(os.path.join(d, m))
            for f in ("a.mp3", "b.FLAC", "foto.jpg"):
                open(os.path.join(d, f), "w").close()
            r = app.browse(d)
            self.assertEqual((r["folders"], r["songs"]), (["pop", "Techno"], 2))
            self.assertEqual(os.path.normpath(r["parent"]), os.path.dirname(os.path.normpath(d)))
            # verdwenen map: de eerste die er wel is
            self.assertEqual(app.browse(os.path.join(d, "weg", "nog verder"))["path"], os.path.normpath(d))

    def test_karakter(self):
        """De lijst toont een hard nummer als energiek en een stille synth als rustig."""
        F = app.Demo().song._F
        a, hard = library.analyse(F, "Techno")
        r = np.random.default_rng(1)
        stil = np.zeros((4000, F.shape[1]), np.float32)
        stil[:, 0], stil[:, 2:4] = 0.05, 0.2 + 0.05 * np.sin(np.arange(4000) / 200)[:, None]
        stil[:, 5:9] = 0.004 * r.random((4000, 4))
        _, zacht = library.analyse(stil, "")
        print("karakter hard", hard, "| zacht", zacht)
        self.assertGreater(hard["level"], 0.6)
        self.assertGreater(hard["builds"], 0)
        self.assertLess(zacht["level"], 0.25)
        self.assertEqual(zacht["builds"], 0)

    def test_woord_voor_energie(self):
        """Een stampend rocknummer zonder flitsen heet niet 'Gentle', een ballad wel."""
        self.assertGreater(genre.level(genre.heat(0.62, 0.85), 0.85, 1.0), 0.42)
        self.assertLess(genre.level(genre.heat(0.49, 0.05), 0.05, 0.0), 0.25)


class Zuinig(unittest.TestCase):
    def test_zelfde_drumslagen(self):
        """Tijdens het spelen rekent de app enkel waar er iets gebeurt. De drumslagen blijven precies dezelfde als bij alles narekenen."""
        r, n = np.random.default_rng(2), 2600
        F = np.zeros((n, 21), np.float32)
        F[:, 0], F[:, 1:5], F[:, 5:9] = 0.2, 0.1, 0.02 * r.random((n, 4))
        for i in np.r_[700:900:14, 1500:1800:19]:       # twee korte drumsolo's
            F[i, 5:7] += 0.7
            F[i:i + 10, 1:3] += 0.5
        w, slagen = moments.Watch(), 0
        for i in range(1, n):
            w.step(F[max(0, i - 2250):i], i, 0)
            G = F[max(0, i - 1100):i]
            h = moments.drums(G) if len(G) > moments.WARM else []
            wil = (i - len(G) + h[-1][0], round(h[-1][1], 4)) if h and len(G) - h[-1][0] < 50 else None
            heeft = (w.hit[0], round(w.hit[1], 4)) if w.hit and i - w.hit[0] < 50 else None
            self.assertEqual(heeft, wil)
            slagen += wil is not None
        self.assertGreater(slagen, 200)


class Lampen(unittest.TestCase):
    def test_strip_met_meer_stukken(self):
        """Een ledstrip heeft meer kanalen maar is een lamp: een tik zet ze helemaal uit, en de rest speelt verder."""
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            c.hue.lamps = [dict(id="a", name="Spot"), *[dict(id="s", name="Strip")] * 4, dict(id="b", name="Bol")]
            c.s["running"], c.cue = True, Cue(t=5.0, section="groove", club=0.9, bpm=128, since_kick=0.0)
            c.command(dict(cmd="lamp", id="s", on=False), 1)
            self.assertEqual([q["on"] for q in c.lamps()], [True, False, False, False, False, True])
            licht = np.zeros(6)
            for i in range(200):
                c.cue.t, c.cue.beat, c.cue.phase = 5 + i / 50, i // 23, i % 23 / 23
                licht = np.maximum(licht, c.render(c.cue.t, 6).max(1))
            self.assertEqual(licht[1:5].max(), 0)
            self.assertGreater(min(licht[0], licht[5]), 0.2)
            c.lib.close()


class Pagina(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.d = tempfile.TemporaryDirectory()
        c = self.c = core(self.d.name)
        c.cfg["hue"].update(user="geheim-1", clientkey="geheim-2", ip="192.0.2.1", cert="00")
        c.cfg["spotify"].update(refresh="geheim-3", client_id="geheim-4")
        self.web = TestClient(TestServer(app.site()))
        await self.web.start_server()
        self.ik = {"Cookie": "ls=" + c.cfg["cookie"]}

    async def asyncTearDown(self):
        await self.web.close()
        for t in list(self.c.tasks):
            t.cancel()
        self.c.lib.close()
        await asyncio.sleep(0.05)
        self.d.cleanup()

    async def get(self, path, **kw):
        r = await self.web.get(path, headers=self.ik, **kw)
        return r.status, await r.json()

    async def test_alleen_aangemeld(self):
        for p in ("/api/hello", "/api/about", "/api/library", "/api/library/song", "/api/folders", "/api/access",
                "/api/backup", "/api/wave"):
            self.assertEqual((await self.web.get(p)).status, 401, p)
        for p in ("/api/music", "/api/clear", "/api/export"):
            self.assertEqual((await self.web.post(p, json=dict(path="/", what="heard"))).status, 401)
        r = await self.web.post("/api/music", json=dict(path="/"),
                headers={**self.ik, "Origin": "https://elders.example"})
        self.assertEqual(r.status, 403)
        self.assertEqual((await self.get("/api/hello"))[1]["version"], app.VERSION)

    async def test_bestanden_nooit_verouderd(self):
        for f in ("app.js", "scene.js", "stage.js", "style.css"):
            r = await self.web.get("/static/" + f)
            self.assertEqual((r.status, r.headers["Cache-Control"]), (200, "no-cache"), f)

    async def test_reservekopie_zonder_sleutels(self):
        c = self.c
        c.s["intensity"] = 0.4
        c.cfg["presets"]["Zolder"] = {**app.LOOK, "intensity": 0.2}
        st, d = await self.get("/api/backup")
        t = json.dumps(d)
        self.assertEqual(st, 200)
        self.assertFalse(any(q in t for q in ("geheim", c.cfg["key"], c.cfg["cookie"], "192.0.2.1")))
        c.s["intensity"], c.s["running"] = 1.0, False
        del c.cfg["presets"]["Zolder"]
        d["settings"].update(strobe_level=99, running=True, onzin=1, bright=[3, -1])
        r = await self.web.post("/api/backup", json=d, headers=self.ik)
        self.assertEqual(r.status, 200)
        self.assertEqual((c.s["intensity"], c.s["strobe_level"], c.s["running"], c.s["bright"]),
                (0.4, 1.0, False, [0, 1]))
        self.assertNotIn("onzin", c.s)
        self.assertEqual(c.cfg["presets"]["Zolder"]["intensity"], 0.2)
        for fout in ({}, {"app": "iets anders", "settings": {}}, {"app": "licht-show", "settings": 5}):
            self.assertEqual((await self.web.post("/api/backup", json=fout, headers=self.ik)).status, 400)

    async def test_muziekmap_kiezen(self):
        m = os.path.join(self.d.name, "muziek")
        os.makedirs(os.path.join(m, "Techno"))
        st, r = await self.get("/api/folders", params=dict(path=m))
        self.assertEqual((st, r["folders"], r["songs"]), (200, ["Techno"], 0))
        for fout in ("muziek", os.path.join(m, "bestaat niet"), ""):
            self.assertEqual((await self.web.post("/api/music", json=dict(path=fout), headers=self.ik)).status, 400)
        self.assertEqual((await self.web.post("/api/music", json=dict(path=m), headers=self.ik)).status, 200)
        self.assertEqual(os.path.normpath(self.c.lib.music), os.path.normpath(m))
        with open(self.c.path, encoding="utf8") as f:
            self.assertEqual(os.path.normpath(json.load(f)["music"]), os.path.normpath(m))      # ook na een herstart

    async def test_lijst_en_verloop(self):
        F = app.Demo().song._F
        self.c.lib.add("bestand:1", "Demo", "Iemand", "bestand", F, None)
        st, L = await self.get("/api/library")
        self.assertEqual((st, len(L), L[0]["title"]), (200, 1, "Demo"))
        self.assertTrue(all(q in L[0] for q in ("level", "groove", "bpm", "drops", "builds", "dur")))
        st, w = await self.get("/api/library/song", params=dict(id="bestand:1"))
        self.assertEqual(st, 200)
        self.assertGreater(len(w["drops"]), 0)
        self.assertEqual((await self.web.get("/api/library/song", params=dict(id="weg"), headers=self.ik)).status,
                404)

    async def test_volledige_kopie(self):
        """Export heeft nooit sleutels, tenzij je erom vraagt; een volledige kopie zet alles terug en een beschadigde verandert niets."""
        c = self.c
        for p in ("/api/export", "/api/backup"):
            self.assertEqual((await self.web.post(p, json=dict(what="keys"))).status, 401)
        hue = dict(ip="127.0.0.1", user="u" * 40, clientkey="AB" * 16, cert="0f" * 32, app_id="a" * 36, area="zone",
                off=["lamp1"])
        sp = dict(client_id="c" * 32, refresh="r" * 60, scope="user-modify-playback-state")
        c.cfg["hue"].clear(), c.cfg["hue"].update(hue), c.cfg["spotify"].clear(), c.cfg["spotify"].update(sp)
        code = c.cfg["key"]
        st, gewoon = await self.get("/api/backup")
        kijk = await self.web.post("/api/export", json=dict(what="looks"), headers=self.ik)
        for d in (gewoon, await kijk.json()):
            self.assertFalse(
                    any(q in json.dumps(d)
                    for q in (code, c.cfg["cookie"], hue["user"], hue["clientkey"], sp["refresh"])))
        r = await self.web.post("/api/export", json=dict(what="keys"), headers=self.ik)
        vol = await r.json()
        self.assertEqual((r.headers["Cache-Control"], vol["keys"]["hue"], vol["keys"]["spotify"],
                vol["keys"]["key"]),
                ("no-store", hue, sp, code))
        self.assertNotIn(c.cfg["cookie"], json.dumps(vol))
        self.assertEqual((await self.web.post("/api/export", json=dict(what="alles"), headers=self.ik)).status, 400)
        c.cfg["hue"].clear(), c.cfg["spotify"].clear()                        # een nieuwe server
        c.cfg["key"] = "andere-code"
        for waar, wat in (("ip", "8.8.8.8"), ("clientkey", "kort"), ("user", "a b\r\nc"), ("cert", None)):
            fout = json.loads(json.dumps(vol))
            fout["keys"]["hue"][waar] = wat
            self.assertEqual((await self.web.post("/api/backup", json=fout, headers=self.ik)).status, 400)
            self.assertEqual((c.cfg["hue"], c.cfg["spotify"], c.cfg["key"]), ({}, {}, "andere-code"))
        self.assertEqual((await self.web.post("/api/backup", json=vol, headers=self.ik)).status, 200)
        self.assertEqual((c.cfg["hue"], c.cfg["spotify"], c.cfg["key"]), (hue, sp, code))
        self.assertIs(c.hue.cfg, c.cfg["hue"])
        # een werkende koppeling wordt niet vervangen door een oudere sleutel
        c.cfg["spotify"]["refresh"] = "nieuwer" * 5
        self.assertEqual((await self.web.post("/api/backup", json=vol, headers=self.ik)).status, 200)
        self.assertEqual(c.cfg["spotify"]["refresh"], "nieuwer" * 5)

    async def test_eigen_kleuren_bewaren(self):
        """Eigen kleuren krijgen een naam, blijven bewaard, gaan mee in de reservekopie en er zijn er nooit meer dan twaalf."""
        c = self.c
        c.command(dict(cmd="set", values=dict(custom=["#ff0040", "#00ff80"], palette="custom")), "ik")
        c.command(dict(cmd="save_palette", name="  Zonsondergang  "), "ik")
        self.assertEqual(c.state()["palettes"], [dict(name="Zonsondergang", colors=["#ff0040", "#00ff80"])])
        c.command(dict(cmd="set", values=dict(custom=["#123456"])), "ik")
        # later wijzigen raakt het bewaarde niet
        self.assertEqual(c.cfg["palettes"]["Zonsondergang"], ["#ff0040", "#00ff80"])
        c.command(dict(cmd="save_palette", name="Zonsondergang"), "ik")
        self.assertEqual(c.cfg["palettes"], {"Zonsondergang": ["#123456"]})                   # dezelfde naam vervangt
        for name in ("", "   ", None, 5):
            c.command(dict(cmd="save_palette", name=name), "ik")
        for i in range(20):
            c.command(dict(cmd="save_palette", name=f"Reeks {i}"), "ik")
        self.assertEqual(len(c.cfg["palettes"]), app.PALETTES)
        st, d = await self.get("/api/backup")
        c.command(dict(cmd="del_palette", name="Zonsondergang"), "ik")
        self.assertNotIn("Zonsondergang", c.cfg["palettes"])
        d["palettes"]["Fout"] = ["geen kleur"]
        self.assertEqual((await self.web.post("/api/backup", json=d, headers=self.ik)).status, 200)
        self.assertEqual(c.cfg["palettes"]["Zonsondergang"], ["#123456"])
        self.assertNotIn("Fout", c.cfg["palettes"])
        with open(c.path, encoding="utf8") as f:
            self.assertEqual(json.load(f)["palettes"], c.cfg["palettes"])

    async def test_analyses_wissen(self):
        """Wissen raakt enkel de gekozen soort, en de technische gegevens verklappen geen sleutels."""
        c, F = self.c, app.Demo().song._F
        a = app.Demo.song.a
        c.lib.add("file:a.mp3:1:1", "Eigen", "", "bestand", F, a)
        c.lib.add("spotify:" + "x" * 22, "Geleerd", "", "spotify", F, a, heard=library.HEARD)
        c.names.tags["iemand"] = [("techno", 3)]
        st, d = await self.get("/api/about")
        self.assertEqual((st, d["files"], d["heard"], d["genres"], d["version"]), (200, 1, 1, 1, app.VERSION))
        self.assertGreater(min(d["size"]["files"], d["size"]["heard"]), 1000)
        self.assertGreaterEqual(d["size"]["all"], d["size"]["files"] + d["size"]["heard"])
        self.assertFalse(any(q in json.dumps(d) for q in ("geheim", c.cfg["key"], c.cfg["cookie"])))
        for what, rest in (("heard", {"bestand"}), ("files", set())):
            r = await self.web.post("/api/clear", json=dict(what=what), headers=self.ik)
            self.assertEqual(r.status, 200)
            self.assertEqual({e.meta["source"] for e in c.lib.items.values()}, rest)
        self.assertIn("iemand", c.names.tags)            # opgezochte genres blijven altijd bewaard
        self.assertFalse([f for f in os.listdir(c.lib.dir) if f.endswith((".json", ".npy"))])
        for what in ("alles", "genres", "lyrics"):
            self.assertEqual((await self.web.post("/api/clear", json=dict(what=what), headers=self.ik)).status, 400)


class Blijft(unittest.IsolatedAsyncioTestCase):
    """The page must keep getting its data, whatever goes wrong in between."""

    async def run_with(self, client=None, broken=None):
        with tempfile.TemporaryDirectory() as d:
            c, got = core(d), []

            class Good:
                async def send_str(self, txt):
                    got.append(json.loads(txt))
            if broken:
                old, n = getattr(c, broken), [0]

                def once(*a):
                    n[0] += 1
                    if n[0] < 3:
                        raise ValueError("test fault")
                    return old(*a)
                setattr(c, broken, once)
            if client:
                c.clients.add(client)
            c.clients.add(Good())
            t = asyncio.create_task(c.keep(c.broadcast))
            await asyncio.sleep(1.6)
            alive = not t.done()
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
            self.assertTrue(alive)
            self.assertTrue(t.done(), "stopping the app must still end the loop")
            return got

    async def test_a_page_that_drops_out(self):
        class Gone:
            async def send_str(self, txt):
                raise asyncio.CancelledError
        self.assertGreater(len(await self.run_with(Gone())), 10)

    async def test_spotify_moves_on_to_an_unknown_song(self):
        """While the app was still working on the previous song. This once left the page empty."""
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            c.sp.track = dict(id="x" * 22, name="Unknown", artist="Nobody", dur=200.0, art=None)
            c.sp.playing, c.sp.pos, c.sp.pos_t = True, 5.0, asyncio.get_running_loop().time()
            c.lock = c.clock()
            self.assertIsNone(c.lock)
            c.jumped(c.sp.pos_t)
            self.assertIsNone(c.lock)
            c.make_cue(c.sp.pos_t)
            self.assertFalse(c.state()["plan"])

    async def test_a_fault_in_the_status(self):
        got = await self.run_with(broken="state")
        self.assertGreater(len(got), 10)
        self.assertTrue(any("state" in m for m in got))

    async def test_a_fault_in_the_meters(self):
        self.assertGreater(len(await self.run_with(broken="meters")), 10)


class Zachtheid(unittest.TestCase):
    def test_eigen_schuif(self):
        """In het midden kiest het algoritme alleen; links worden flitsen scherper, rechts zachter, ook in een drop."""
        from show import TUNE
        sh = Show()
        sh.reset(6)
        for q in (Cue(t=9, section="groove", heat=0.4, drive=0.5),
                Cue(t=9, section="drop", since_drop=1, heat=0.95, drive=1.0)):
            auto, scherp, half, zacht = (sh.softly(q, {**TUNE, "softness": v}) for v in (0.5, 0, 0.75, 1))
            self.assertEqual((scherp, zacht), (0, 1))
            self.assertTrue(auto < half < 1, (auto, half))
        self.assertGreater(sh.softly(Cue(t=9, section="groove", heat=0.4, drive=0.5), TUNE), 0.1)


class Voorbeelden(unittest.TestCase):
    def test_vier_standen_op_dezelfde_muziek(self):
        """De knoppen tonen het echte algoritme: Calm beweegt het minst, High het meest, en zonder muziek speelt het demonummer."""
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            demo, S = app.Demo(), dict(c.s, running=True)
            for muziek in (True, False):
                E, L = app.Examples(), []
                for i in range(40 * 25):
                    cue = Cue(t=i / 25, **demo.song.cue(i / 25)) if muziek else Cue(t=i / 25, section="stil")
                    if muziek:
                        cue.heat = 0.95
                    E.step(cue, 6, S, None, i / 25, c.show)
                    L.append(E.out[-1][1])
                L = np.array(L, float).max(3) / 255
                self.assertEqual(L.shape[1:], (4, 6))
                m, h = np.abs(np.diff(L, axis=0)).sum((0, 2)), (np.diff(L, axis=0) > 0.4).sum((0, 2))
                print("beweging en flitsen per stand:", m.round(), h)
                self.assertTrue(m[0] < 0.6 * m[1] and m[1] < m[2] and h[1] == 0 and 1.15 * h[2] < h[3], (m, h))
            self.assertIsNone(E.at(-1))
            c.lib.close()

    def test_stilte_tussen_nummers(self):
        """Een korte stilte tussen twee nummers is geen fout: de melding komt pas als het echt blijft duren."""
        with tempfile.TemporaryDirectory() as d:
            c = core(d)
            c.sp.playing = True
            self.assertFalse(c.state()["silent"])
            c.heard_t -= 8
            self.assertFalse(c.state()["silent"])
            c.heard_t -= 8
            self.assertTrue(c.state()["silent"])
            c.lib.close()

    def test_instellingen(self):
        self.assertEqual(app.clean(dict(lang="nl", debug=True, intensity=9, fade=0.5)),
                dict(lang="nl", debug=True, intensity=1.3))
        self.assertEqual(app.clean(dict(lang="xx", debug="ja")), {})

    def test_vertalingen(self):
        """Elke tekst bestaat in vier talen, met dezelfde plaatshouders, en geen enkele staat er dubbel in."""
        with open(os.path.join(app.HERE, "static", "words.js"), encoding="utf8") as f:
            s = f.read()
        s = re.sub(r"^\s*//.*$", "", s[s.index("["):s.rindex("]") + 1], flags=re.M)
        W = json.loads(re.sub(r",(\s*)\]$", r"\1]", s))
        self.assertGreater(len(W), 400)
        self.assertEqual(len({w[0] for w in W}), len(W))
        for w in W:
            self.assertEqual(len(w), 4, w)
            self.assertTrue(all(x.strip() for x in w), w)
            self.assertEqual(len({tuple(sorted(re.findall(r"\{\d\}", x))) for x in w}), 1, w)


if __name__ == "__main__":
    unittest.main()
