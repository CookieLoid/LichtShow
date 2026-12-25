"""Own stages: checking files from someone else, saving them, and the backup."""
import asyncio
import json
import os
import re
import sys
import tempfile
import unittest

from aiohttp.test_utils import TestClient, TestServer

SRV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server")
sys.path.insert(0, SRV)
import app
import config
import stages
from stages import StageError, Stages, tidy


def bron(naam):
    with open(os.path.join(SRV, "static", naam), encoding="utf8") as f:
        return f.read()


def ingebouwd():
    """The app's own stages, from stages.js: after the equals sign is plain JSON."""
    js, uit = bron("stages.js"), {}
    for naam in ("STAGES", "PARTS"):
        uit[naam] = json.JSONDecoder().raw_decode(js,
                js.index(f"export const {naam} = ") + len(f"export const {naam} = "))[0]
    return {**uit["STAGES"], "club in delen": uit["PARTS"]}


def podium(*items, **kw):
    return dict(name="Test", items=list(items) or [deel()], **kw)


def deel(type="gem", **kw):
    return dict(dict(type=type, x=0.5, y=0.4, w=0.1, h=0.2), **kw)


class Controle(unittest.TestCase):
    def fout(self, d, woord=None):
        with self.assertRaises(StageError) as e:
            tidy(d)
        if woord:
            self.assertIn(woord, str(e.exception))

    def test_podia_van_de_app(self):
        """What ships with the app passes the check unchanged, so a stage you build from it does too."""
        alle = ingebouwd()
        self.assertGreaterEqual(len(alle), 4)
        for naam, d in alle.items():
            uit = tidy(d)
            for a, b in zip(d["items"], uit["items"]):
                a = {k: v for k, v in a.items() if v is not False and not (k == "turn" and v == 0)}
                self.assertEqual({**a, "turn": a.get("turn", 0) % 360}, {**b, "turn": b.get("turn", 0) % 360}, naam)
            self.assertEqual(tidy(json.loads(json.dumps(uit))), uit)  # checking again changes nothing
            lampen = sum(1 + q.get("pair", False) for q in uit["items"] if q["type"] == "spot" or q.get("lamp"))
            self.assertGreaterEqual(lampen, 6, naam)

    def test_zelfde_onderdelen_als_de_pagina(self):
        js = bron("decor.js")
        js = js[js.index("export const KINDS"):]
        soorten = {m[1]: m[2]
                for m in re.finditer(r"^  (\w+): (?:kind|glow|lamp)?\(?(.*?)(?=^  \w+: |^\};)", js, re.M | re.S)}
        self.assertEqual(set(soorten), set(stages.KINDS))
        for k, tekst in soorten.items():
            m = re.search(r"count: \[(\d+), \d+, (\d+)\]", tekst)
            self.assertEqual((int(m[1]), int(m[2])) if m else None, stages.KINDS[k], k)

    def test_diepte_en_minder_lasers(self):
        s = stages.tidy(podium(deel("pine", far=-0.5), deel("hills", far=1), deel(), lasers=3))
        self.assertEqual([o.get("far") for o in s["items"]], [-0.5, 1, None])
        self.assertEqual(s["lasers"], 3)
        self.assertNotIn("lasers", stages.tidy(podium(deel())))
        for fout in (dict(far="ver"), dict(far=float("nan"))):
            with self.assertRaises(stages.StageError):
                stages.tidy(podium(deel(**fout)))
        bos = ingebouwd()["forest"]
        self.assertLessEqual(bos["lasers"], 3)

    def test_getallen(self):
        o = tidy(podium(deel(x=99, y=-99, w=50, h=0, turn=725, layer=9)))["items"][0]
        self.assertEqual((o["x"], o["y"], o["w"], o["h"], o["turn"], o["layer"]), (1.5, -0.5, 1.5, 0.005, 5, 2))
        self.assertEqual(tidy(podium(deel("book", count=9999)))["items"][0]["count"], stages.KINDS["book"][1])
        for v in (float("nan"), float("inf"), -float("inf"), 10**400, True, "1", None, [1], {}):
            for k in ("x", "w", "turn", "layer"):
                self.fout(podium(deel(**{k: v})))
            self.fout(podium(floor=v))
            self.fout(podium(band=dict(x=v, y=.5, w=.5, h=.5)))
        d = tidy(podium(floor=0.6, back=0.93))
        self.assertLess(d["back"], d["floor"])

    def test_lasers_op_hun_eigen_plaats(self):
        """Five lasers may each be somewhere else; anything unreadable is dropped and the row simply stays straight.
        """
        five = [[-0.5, 0], [-0.1, 0.1], [0, 5], [0.1, -0.1], [0.5, 0]]
        d = stages.tidy(dict(items=[], low=dict(x=0.5, y=0.6, w=0.7, spread=five),
                high=dict(x=0.5, y=0.2, w=0.7, stand=True)))
        self.assertEqual(d["low"]["spread"][2], [0, 1])  # within the limits
        self.assertEqual(d["low"]["spread"][1], [-0.1, 0.1])
        self.assertNotIn("stand", d["low"])
        self.assertTrue(d["high"]["stand"])
        self.assertEqual(stages.tidy(d), d)
        for wrong in (five[:4], "abcde", [[0, 0]] * 4 + [[0]], None):
            self.assertNotIn("spread",
                    stages.tidy(dict(items=[], low=dict(x=0.5, y=0.6, w=0.7, spread=wrong)))["low"])

    def test_camera_van_bovenaf(self):
        """A stage can be seen from above; the LED block that belongs to it carries every show it names."""
        q = tidy(dict(podium(deel("ledblock")), above=True))
        self.assertIs(q["above"], True)
        self.assertNotIn("above", tidy(dict(podium(deel("ledblock")), above="yes")))
        js = open(os.path.join(os.path.dirname(stages.__file__), "static", "block.js"), encoding="utf8").read()
        plan = set(re.findall(r'"(\w+)"', js[js.index("export const PLAN"):js.index("export class Block")])) - {"dark"}
        self.assertEqual(plan, set(re.findall(r"^  (\w+)\(g, b", js, re.M)))

    def test_alleen_wat_de_app_kent(self):
        d = tidy(podium(deel(onclick="alert(1)", src="http://kwaad.example/x.png", html="<b>"), script="x", rev=5,
                __proto__={}))
        self.assertEqual(set(d), {"name", "author", "ground", "floor", "back", "items"})
        self.assertEqual(set(d["items"][0]), {"type", "x", "y", "w", "h"})
        for kind in ("img", "script", "__proto__", "constructor", "", "Gem"):
            self.fout(podium(deel(kind)), "does not know")
        for kind in (None, 5, ["gem"], {}):
            self.fout(podium(deel(kind)))
        for c in ("red", "url(x)", "#12", "#1234567", "#12345g", "#123456\n", 5, ["#123456"]):
            self.fout(podium(deel(color=c)))
        for k in ("flip", "pair", "lamp"):
            self.fout(podium(deel(**{k: "ja"})))
        self.fout(podium(deel(move="spin")))
        self.fout(podium(deel(move=["turn"])))
        self.assertNotIn("lamp", tidy(podium(deel("tower", lamp=True)))["items"][0])  # a tower is not a lamp
        self.assertEqual(tidy(podium(ground={"a": 1}))["ground"], "gloss")

    def test_namen(self):
        for naam, goed in (("  Mijn \x00 <img src=x onerror=alert(1)> podium\n",
                "Mijn img src=x onerror=alert(1) podium"),
                ("Zie https://kwaad.example/a nu", "Zie nu"), ("javascript:alert(1)", "My stage"),
                           ("\u202eomgekeerd", "omgekeerd"), ("a" * 500, "a" * 40), ("", "My stage"),
                               (None, "My stage"), ({"a": 1}, "My stage"), ("Bühne 舞台 été", "Bühne 舞台 été"),
                               ("\ud800x", "x")):
            d = tidy({**podium(), "name": naam})
            self.assertEqual(d["name"], goed)
            json.dumps(d, ensure_ascii=False).encode()

    def test_hoeveel(self):
        self.assertEqual(len(tidy(podium(*[deel("rock")] * stages.ITEMS))["items"]), stages.ITEMS)
        self.assertEqual(tidy(dict(items=[]))["items"], [])
        self.fout(podium(*[deel("rock")] * (stages.ITEMS + 1)), "parts at most")
        self.fout(podium(*[deel("spot", pair=True)] * (stages.SPOTS // 2 + 1)), "spots at most")
        self.fout(podium(*[deel(lamp=True, pair=True)] * (stages.PLACES // 2 + 1)), "places for lights at most")
        self.fout(podium(*[deel(move="sway", pair=True)] * (stages.MOVERS // 2 + 1)), "moving parts at most")

    def test_bestand(self):
        d = tidy(podium())
        self.assertEqual(tidy(dict(app="licht-show-stage", v=1, stage=d)), d)
        self.fout(dict(app="licht-show-stage", v=2, stage=d), "newer version")
        for x in (None, 5, "tekst", [], {}, dict(app="licht-show-stage"), dict(items="x"), dict(items={}),
                dict(app="licht-show", settings={}), podium(None), podium([]), podium(band=5)):
            self.fout(x)
        for ruw in (b"", b"{", b"\xff\xfe\x00", b"[" * 50000, b"GIF89a", b'{"items":[' + b"9" * 5000 + b"]}"):
            with self.assertRaises(StageError):
                stages.read(ruw)
        with self.assertRaises(StageError) as e:
            stages.read(b" " * (stages.SIZE + 1))
        self.assertIn("too large", str(e.exception))
        vol = json.dumps(dict(app="licht-show-stage", v=1,
                stage=podium(
                *[deel("chandelier", x=0.1234, y=0.1234, w=0.1234, h=0.1234, turn=-123.4, flip=True, color="#ffffff",
                layer=2, count=12)]
                * stages.ITEMS)))
        self.assertLess(len(vol), stages.SIZE)  # the largest stage fits easily in a file

    def test_teksten_zijn_vertaald(self):
        woorden = bron("words.js")
        with open(os.path.join(SRV, "stages.py"), encoding="utf8") as f:
            py = f.read()
        for f, s in re.findall(r'(?:StageError\(|DAMAGED = )(f?)"([^"]+)"', py):
            self.assertIn('["' + (re.sub(r"\{\w+\}", "{0}", s) if f else s) + '"', woorden)


class Bewaren(unittest.TestCase):
    def test_bewaren(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "stages.json")
            s = Stages(p)
            ids = [s.put({**podium(), "name": f"Nummer {i}"}) for i in range(stages.MAX)]
            self.assertEqual(len(set(ids)), stages.MAX)
            with self.assertRaisesRegex(StageError, "places are taken"):
                s.put(podium())
            with self.assertRaises(StageError):
                s.put(podium(), "s0123456789")
            rev = s.rev
            self.assertEqual(s.put({**podium(), "name": "Anders"}, ids[3]), ids[3])  # replacing is always allowed
            self.assertNotEqual(s.rev, rev)
            self.assertEqual(Stages(p).all, s.all)
            s.remove(ids[0])
            s.remove("bestaat niet")
            self.assertEqual(len(Stages(p).all), stages.MAX - 1)
            with open(p, "w") as f:
                f.write("{kapot")
            self.assertEqual(Stages(p).all, {})
            with open(p, "w") as f:
                json.dump({ids[1]: podium(), ids[2]: 5, "../x": podium(), "s1": podium()}, f)
            self.assertEqual(list(Stages(p).all), [ids[1]])

    def test_op_slot(self):
        """A locked stage cannot be removed until it is unlocked again; the lock does not travel with a file."""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "stages.json")
            s = Stages(p)
            i = s.put({**podium(), "keep": True})
            self.assertNotIn("keep", s.all[i])
            s.put({**podium(), "keep": True}, i)
            with self.assertRaisesRegex(StageError, "locked"):
                s.remove(i)
            self.assertTrue(Stages(p).all[i]["keep"])
            s.put(podium(), i)
            s.remove(i)
            self.assertEqual(Stages(p).all, {})

    def test_keuze(self):
        self.assertEqual(app.clean(dict(stage=dict(set="moonflower"))), dict(stage=dict(set="moonflower")))
        for x in (None, 5, "", "../x", "a" * 21, "<b>", ["club"], "Club"):
            self.assertEqual(app.clean(dict(stage=dict(set=x))), {})

    def test_demo_met_lasers(self):
        """Every frame of the demo song has its own laser frame; the page relies on that."""
        demo = app.Demo()
        S = dict(config.DEFAULTS, running=True, intensity=1.3, strobe=True, lasers=True)
        demo.t, gezien = 38.0, 0
        for _ in range(500):
            beelden, _, _, laser = demo.frames(S)
            for q in laser or ():
                self.assertEqual(len(laser), len(beelden))
                self.assertTrue(q is None or isinstance(q, list) and len(q) == 53)
                gezien += q is not None
        self.assertGreater(gezien, 0)


class Webadressen(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.map = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        config.DATA = self.map.name
        app.core = self.c = app.Core()
        self.web = TestClient(TestServer(app.site()))
        await self.web.start_server()
        self.ik = {"Cookie": "ls=" + self.c.cfg["cookie"]}

    async def asyncTearDown(self):
        await self.web.close()
        for t in list(self.c.tasks):
            t.cancel()
        self.c.lib.close()
        await asyncio.sleep(0.05)
        self.map.cleanup()

    async def post(self, p, d, **kw):
        r = await self.web.post(p, headers={**self.ik, **kw.pop("kop", {})},
                **(dict(data=d) if isinstance(d, bytes) else dict(json=d)), **kw)
        return r.status, (await r.json() if r.content_type == "application/json" else await r.text())

    async def test_toegang(self):
        self.assertEqual((await self.web.get("/api/stages")).status, 401)
        for p in ("/api/stages", "/api/stages/remove"):
            self.assertEqual((await self.web.post(p, json=podium())).status, 401)
            self.assertEqual((await self.post(p, podium(), kop={"Origin": "https://kwaad.example"}))[0], 403)
        self.assertEqual(self.c.stages.all, {})

    async def test_rondje(self):
        st, r = await self.post("/api/stages", dict(app="licht-show-stage", v=1, stage=podium(name2="x")))
        self.assertEqual(st, 200)
        id = r["id"]
        self.assertEqual(self.c.state()["stages"], r["rev"])
        d = await (await self.web.get("/api/stages", headers=self.ik)).json()
        self.assertEqual((list(d["stages"]), d["max"], d["stages"][id]), ([id], stages.MAX, r["stage"]))
        st, r = await self.post("/api/stages?id=" + id, {**podium(deel("rock")), "name": "Nieuw"})
        self.assertEqual((st, r["id"], self.c.stages.all[id]["name"]), (200, id, "Nieuw"))
        self.c.command(dict(cmd="set", values=dict(stage=dict(set=id, crowd=False))), "ik")
        self.assertEqual(self.c.s["stage"]["set"], id)
        self.assertEqual((await self.post("/api/stages/remove", dict(id=id)))[0], 200)
        # the chosen stage is gone: back to the club, the switches stay
        self.assertEqual((self.c.stages.all, self.c.s["stage"]), ({}, {**config.STAGE, "crowd": False}))

    async def test_kapotte_bestanden(self):
        for d in (b"", b"{", b"\x00\x01", b"[" * 40000, b"[]", b"null",
                b'{"items":[{"type":"gem","x":NaN,"y":0,"w":1,"h":1}]}',
                b'{"items":[{"type":"gem","x":1e999,"y":0,"w":1,"h":1}]}', b" " * 70000, b"9" * 50000):
            st, r = await self.post("/api/stages", d)
            self.assertEqual(st, 400, d[:20])
            self.assertTrue(r["error"])
        for d in (b"", b"[]", b"5", b'{"id":[1]}', b'{"id":{}}', b"{"):
            self.assertIn((await self.post("/api/stages/remove", d))[0], (200, 400), d)
        self.assertEqual((await self.post("/api/backup", b"{"))[0], 400)
        self.assertEqual((await self.post("/api/backup", b" " * (1 << 22)))[0], 400)
        self.assertEqual(self.c.stages.all, {})

    async def test_reservekopie(self):
        groot = podium(
                *[deel("chandelier", x=i / 200, turn=i, color="#abcdef", count=12) for i in range(stages.ITEMS)])
        ids = [self.c.stages.put({**groot, "name": f"Podium {i}"}) for i in range(stages.MAX)]
        self.c.command(dict(cmd="set", values=dict(stage=dict(set=ids[4]))), "ik")
        kopie, alles = await (await self.web.get("/api/backup", headers=self.ik)).json(), dict(self.c.stages.all)
        self.assertEqual(kopie["stages"], alles)
        for id in ids:
            self.c.stages.remove(id)
        self.c.command(dict(cmd="set", values=dict(stage=dict(set="club"))), "ik")
        kopie["stages"]["kwaad"] = podium()
        self.assertEqual((await self.post("/api/backup", kopie))[0], 200)
        self.assertEqual((self.c.stages.all, self.c.s["stage"]["set"]), (alles, ids[4]))
        # an old copy without stages leaves them in place
        self.assertEqual((await self.post("/api/backup", {k: v for k, v in kopie.items() if k != "stages"}))[0], 200)
        self.assertEqual(self.c.stages.all, alles)


if __name__ == "__main__":
    unittest.main()
