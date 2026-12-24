"""Spotify on the PC: title and cover come from Windows, and the web API is left alone when it asks for that."""
import asyncio
import os
import sys
import tempfile
import time
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "server")]
import app
import library
import config
import features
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
        """Switching songs quickly: title, cover and position follow at once, without a single request to Spotify."""
        s = self.s
        for i, naam in enumerate(("Een", "Twee", "Drie", "Vier")):
            now = time.monotonic()
            s.local(song(naam, pos=float(i)), now)
            self.assertEqual((s.track["name"], s.track["lead"], s.playing, round(s.position(now))),
                    (naam, "De Band", True, i))
            self.assertIsNone(s.track["art"])
            s.set_art("w" + naam, naam.encode(), [(1, 0, 0)])
            self.assertTrue(s.track["art"].startswith("/api/cover?v="))
            s.exact("a" * 21 + str(i), float(i), True, now)  # the extension passes on the real id
            # only when title and id stay unchanged for a moment do they surely belong together
            s.exact("a" * 21 + str(i), float(i) + 1.3, True, now + 1.3)
            self.assertEqual(s.track["real"], "a" * 21 + str(i))
            asyncio.run(s.poll())
        self.assertEqual((self.vragen, s.shuffle, s.repeat, s.status), ([], True, "track", "gekoppeld"))
        s.set_art("wEen", b"oud", [(0, 1, 0)])  # a cover that arrives too late
        self.assertNotIn(s.tag, s.track["art"])
        s.local(song("Vier", playing=False), time.monotonic())
        self.assertFalse(s.playing)

    def test_blokkade(self):
        """If Spotify says "wait 40 seconds", no request at all is made in that time, whatever happens."""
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
        # past the end: do not stay stuck on the old song
        s.pos = 110.0
        asyncio.run(s.poll())
        self.assertIsNone(s.track)
        s.block = 0.0
        asyncio.run(s.poll())
        self.assertEqual(len(self.vragen), 2)

    def test_gsm_blijft_werken(self):
        """Spotify is paused on the PC and something plays on the phone: then the web API applies."""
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
        """After an update the song that is playing gets the new analysis first, even if it was recognised by ear."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            F = np.random.default_rng(1).random((60 * 50, features.NF)).astype(np.float32)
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
        """The page sometimes asks for the state before any light frame has been made."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            for k in ("groove", "break", "build", "drop", "stil"):
                c.cue.section = k
                c.state()

    def test_geleerd_nummer_terugvinden(self):
        """A song learned earlier through the web API is recognised through Windows; Spotify's own analysis stays
        off."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            F = np.random.default_rng(1).random((200 * 50, features.NF)).astype(np.float32)
            c.lib.add("spotify:" + "k" * 22, "Een", "De Band", "spotify", F, heard=library.HEARD)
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


    def test_verkeerd_id_na_snel_doorschakelen(self):
        """Skipping quickly: a title gets the id of the previous song. The analysis of that other song is never used,
        and as soon as title and id stand still, the id is put right."""
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            F = np.random.default_rng(1).random((149 * 50, features.NF)).astype(np.float32)
            a, b, new = "a" * 22, "b" * 22, "c" * 22
            c.lib.add("spotify:" + b, "Hazelnoten", "Een Ander", "spotify", F, heard=library.HEARD)
            now = time.monotonic()
            c.sp.exact(a, 1.0, True, now - 20)
            c.sp.local(song("Eerste"), now - 19)
            c.sp.exact(a, 3.0, True, now - 17)
            self.assertEqual(c.sp.track["real"], a)
            c.sp.exact(b, 0.0, True, now - 10)  # the id of the song that was skipped at once ...
            c.sp.local(song("De Krijger", dur=310.0), now - 9.5)  # ... and the title of the one after it
            self.assertNotEqual(c.sp.track["id"], b, "another title and length: this is not that song")
            self.assertIsNone(c.entry())
            c.sp.track.update(id=b, real=b)  # even if the id does get stuck
            self.assertIsNone(c.entry(), "never the build-ups of another song")
            for k in (9.0, 7.0, 5.0):
                c.sp.exact(new, 1.0, True, now - k)
                c.sp.here_t = now - k
            self.assertEqual((c.sp.track["real"], c.sp.track["id"]), (new, new))
            # the skipped song itself still finds its own analysis
            c.sp.local(song("Hazelnoten", artist="Een Ander", dur=149.0), now)
            self.assertEqual(c.entry().meta["title"], "Hazelnoten")

    def test_hoort_bij(self):
        def e(title, dur):
            return library.Entry(dict(id="x", title=title, artist="", source="spotify", analysis=dict(dur=dur, club=0.5)), None)
        yes = (("Een lied", "Een lied (Radio Edit)", 200, 230), ("Een lied", "Lied een", 200, 201),
                ("\u041f\u0435\u0441\u043d\u044f", "Pesnya", 200, 200))
        for t, name, x, y in yes:
            self.assertTrue(library.belongs(e(t, x), name, y), (t, name))
        for t, name, x, y in (("Hazelnoten", "De Krijger", 149, 310), ("De Noot", "De Krijger", 149, 310),
                ("Hazelnoten", "De Krijger", 200, 200),
                ("\u591c\u306b", "\u99c6\u3051", 200, 260)):
            self.assertFalse(library.belongs(e(t, x), name, y), (t, name))


if __name__ == "__main__":
    unittest.main()
