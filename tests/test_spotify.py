"""Spotify op de pc: titel en hoes komen van Windows, en de web-API wordt met rust gelaten als ze daarom vraagt."""
import asyncio
import io
import os
import sys
import tempfile
import time
import unittest

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "server")]
import app
import spotify


def song(title="Een", artist="De Band, Gast", **k):
    return {**dict(id="w" + title, title=title, artist=artist, album="Plaat", pos=10.0, dur=200.0, playing=True,
            shuffle=True, repeat="track"), **k}


class Antwoord:
    def __init__(self, status, d=None, headers=None):
        self.status, self.d, self.headers = status, d, headers or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self):
        return self.d


class Lokaal(unittest.TestCase):
    def setUp(self):
        self.s, self.vragen, self.antwoord = spotify.Spotify(dict(refresh="r", client_id="c"),
                lambda: None), [], Antwoord(204)
        self.s.exp = time.monotonic() + 999
        test = self

        class Sessie:
            def __init__(self, **k): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            def get(self, url, **k):
                test.vragen.append(url)
                return test.antwoord
            def request(self, *a, **k):
                test.vragen.append(a[1])
                return test.antwoord
        self.oud, spotify.aiohttp.ClientSession = spotify.aiohttp.ClientSession, Sessie

    def tearDown(self):
        spotify.aiohttp.ClientSession = self.oud

    def test_windows_is_genoeg(self):
        """Snel van nummer wisselen: titel, hoes en stand volgen meteen, zonder een enkele vraag aan Spotify."""
        s = self.s
        for i, naam in enumerate(("Een", "Twee", "Drie", "Vier")):
            now = time.monotonic()
            s.local(song(naam, pos=float(i)), now)
            self.assertEqual((s.track["name"], s.track["lead"], s.playing, round(s.position(now))),
                    (naam, "De Band", True, i))
            self.assertIsNone(s.track["art"])
            s.set_art("w" + naam, naam.encode(), [(1, 0, 0)])
            self.assertTrue(s.track["art"].startswith("/api/cover?v="))
            s.exact("a" * 21 + str(i), float(i), True, now)          # de extensie geeft het echte id door
            # pas als titel en id even stilstaan, horen ze zeker samen
            s.exact("a" * 21 + str(i), float(i) + 1.3, True, now + 1.3)
            self.assertEqual(s.track["real"], "a" * 21 + str(i))
            asyncio.run(s.poll())
        self.assertEqual((self.vragen, s.shuffle, s.repeat, s.status), ([], True, "track", "gekoppeld"))
        s.set_art("wEen", b"oud", [(0, 1, 0)])                        # een hoes die te laat komt
        self.assertNotIn(s.tag, s.track["art"])
        s.local(song("Vier", playing=False), time.monotonic())
        self.assertFalse(s.playing)

    def test_blokkade(self):
        """Zegt Spotify "wacht 40 seconden", dan komt er in die tijd geen enkele vraag meer, wat er ook gebeurt."""
        s, self.antwoord = self.s, Antwoord(429, headers={"Retry-After": "40"})
        s.track, s.playing, s.pos, s.pos_t = dict(id="oud", name="Oud", artist="x", dur=100.0,
                art=None), True, 50.0, time.monotonic()
        asyncio.run(s.poll())
        self.assertEqual(len(self.vragen), 1)
        for i in range(20):
            s.exact("b" * 21 + str(i % 10), 1.0, True, time.monotonic() + 5 * i)
            asyncio.run(s.poll())
        with self.assertRaises(RuntimeError):
            s.cfg["scope"] = "user-modify-playback-state"
            asyncio.run(s.control("next"))
        self.assertEqual(len(self.vragen), 1)
        self.assertEqual(s.track["name"], "Oud")
        # voorbij het einde: niet blijven hangen op het oude nummer
        s.pos = 110.0
        asyncio.run(s.poll())
        self.assertIsNone(s.track)
        s.block = 0.0
        asyncio.run(s.poll())
        self.assertEqual(len(self.vragen), 2)

    def test_gsm_blijft_werken(self):
        """Op de pc staat Spotify op pauze en op de gsm speelt er iets: dan geldt de web-API."""
        s = self.s
        s.local(song("Een"), time.monotonic())
        s.local(song("Een", playing=False), time.monotonic())
        self.antwoord = Antwoord(200,
                dict(is_playing=True, progress_ms=5000,
                item=dict(type="track", id="g" * 22, uri="u", name="Gsm", duration_ms=180000,
                                                                                        artists=[dict(name="Ander")],
                                                                                            album=dict(name="A",
                                                                                            images=[]))))
        asyncio.run(s.poll())
        self.assertEqual((s.track["name"], s.track["id"], s.playing), ("Gsm", "g" * 22, True))
        s.local(song("Een", playing=False), time.monotonic())
        self.assertEqual(s.track["name"], "Gsm")

    def test_rommel(self):
        for m in ({}, dict(title=5), dict(title="x", pos="a", dur=float("nan"), playing=1),
                dict(title="y", artist=None, repeat=[1], id=None)):
            self.s.local(m, time.monotonic())


class InDeApp(unittest.TestCase):
    def test_spelend_nummer_krijgt_de_nieuwe_analyse(self):
        """Na een update krijgt het nummer dat speelt de nieuwe analyse het eerst, ook als het op gehoor herkend is."""
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            F = np.random.default_rng(1).random((60 * 50, app.A.NF)).astype(np.float32)
            c.lib.add("file:x.mp3:1:1", "Een", "De Band", "bestand", F)
            was = c.lib.items["file:x.mp3:1:1"]
            was.meta["rev"] = "oud"
            c.lock = (was, time.monotonic(), "geluid")

            async def speel():
                t = asyncio.create_task(c.matcher())
                for _ in range(80):
                    await asyncio.sleep(0.1)
                    if c.lib.items["file:x.mp3:1:1"] is not was:
                        break
                t.cancel()
            asyncio.run(speel())
            self.assertEqual(c.lib.items["file:x.mp3:1:1"].meta["rev"], app.REV)

    def test_stand_voor_het_eerste_beeld(self):
        """De pagina vraagt de stand soms op nog voor er een lichtbeeld gemaakt is."""
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            for k in ("groove", "break", "build", "drop", "stil"):
                c.cue.section = k
                c.state()

    def test_geleerd_nummer_terugvinden(self):
        """Een nummer dat vroeger via de web-API geleerd is, wordt via Windows herkend; Spotify's eigen analyse blijft uit."""
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            F = np.random.default_rng(1).random((200 * 50, app.A.NF)).astype(np.float32)
            c.lib.add("spotify:" + "k" * 22, "Een", "De Band", "spotify", F, heard=app.HEARD)
            c.command(dict(cmd="song", **song()), 1)
            self.assertEqual(c.sp.track["id"], "k" * 22)
            self.assertEqual(c.entry().meta["title"], "Een")
            c.command(dict(cmd="song", **song("Nieuw")), 1)
            self.assertTrue(c.sp.track["id"].startswith("pc"))
            c.plans.items[c.sp.track["id"]] = object()
            self.assertIsNone(c.entry())
            c.s["spotify_data"] = True
            self.assertIsNotNone(c.entry())
            st = c.state()
            self.assertEqual((st["track"]["name"], st["spotify"]["pc"], st["playing"]), ("Nieuw", True, True))


if __name__ == "__main__":
    unittest.main()
