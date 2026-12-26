"""All artists of a song, and links that share nothing but what you look up."""
import asyncio
import os
import re
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "server")]
import app
import credits
import names
import spotify

STATIC = os.path.join(os.path.dirname(app.__file__), "static")
names_of = lambda who: [p["name"] for p in who]


class Artiesten(unittest.TestCase):
    def test_een_groep_blijft_een_groep(self):
        for naam in ("Earth, Wind & Fire", "Simon & Garfunkel", "Tyler, The Creator", "AC/DC"):
            self.assertEqual(names_of(credits.of(dict(artist=naam, lead=naam))), [naam])
        self.assertEqual(names_of(credits.more("Earth, Wind & Fire", "Earth, Wind & Fire feat. The Emotions")),
                ["Earth, Wind & Fire", "The Emotions"])
        self.assertEqual(names_of(credits.more("Billy", "Billy, Lil Nas X & Florence and the Machine")),
                ["Billy", "Lil Nas X", "Florence and the Machine"])

    def test_alle_artiesten_erbij(self):
        for vol in ("Skrillex, Fred again.. & Flowdan", "Skrillex; Fred again..; Flowdan",
                "Skrillex feat. Fred again.. x Flowdan", "Skrillex (feat. Fred again.. & Flowdan)"):
            self.assertEqual(names_of(credits.of(dict(artist="Skrillex", lead="Skrillex"), vol)),
                    ["Skrillex", "Fred again..", "Flowdan"], vol)
        # somebody else, or a name that only starts the same
        for vol in ("Skrillexx & Co", "De Band", ""):
            self.assertEqual(names_of(credits.of(dict(artist="Skrillex", lead="Skrillex"), vol)), ["Skrillex"], vol)

    def test_spotify_weet_het_zeker(self):
        who = credits.spotify([dict(name="Tyler, The Creator", id="a" * 22), dict(name="B", id="../x"), dict(id="z")])
        self.assertEqual(who, [dict(name="Tyler, The Creator", id="a" * 22), dict(name="B", id=None)])
        self.assertEqual(credits.of(dict(artist="x", people=who), "x & y"), who)

    def test_de_winkel_noemt_iedereen(self):
        d = dict(results=[dict(artistName="Skrillex, Fred again.. & Flowdan", trackName="Rumble")])
        self.assertEqual(names.Names.pick_credit("Skrillex", "Rumble", d)[0][0], "Skrillex, Fred again.. & Flowdan")
        self.assertEqual(names.Names.pick_credit("Skrillex", "Bangarang", d), [])


class EenVraag(unittest.TestCase):
    def test_een_keer_per_nummer(self):
        """On the PC Spotify is asked once per song who is on it, not every two seconds, and never without account."""
        vragen = []

        class Antwoord:
            status, headers = 200, {}

            async def json(self, **k):
                return dict(item=dict(name="Rumble", id="r" * 22, artists=[dict(name="Skrillex", id="s" * 22),
                        dict(name="Flowdan", id="f" * 22)]))

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                pass

        class Sessie:
            def __init__(self, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                pass

            def get(self, url, **k):
                vragen.append(url)
                return Antwoord()
        oud, spotify.aiohttp.ClientSession = spotify.aiohttp.ClientSession, Sessie
        try:
            for account in ("r", None):
                s = spotify.Spotify(dict(client_id="c", refresh=account), lambda: None)
                s.token, s.exp = "t", time.monotonic() + 999
                s.local(dict(id="w", title="Rumble", artist="Skrillex", dur=200.0, playing=True), time.monotonic())
                asyncio.run(s.poll())
                self.assertEqual(len(vragen), 0 if account else 1)
                s.track_t -= 5
                for _ in range(5):
                    asyncio.run(s.poll())
                self.assertEqual(len(vragen), 1)
                if account:
                    self.assertEqual((names_of(s.track["people"]), credits.song(s.track)),
                            (["Skrillex", "Flowdan"], "r" * 22))
        finally:
            spotify.aiohttp.ClientSession = oud


class Prive(unittest.TestCase):
    def test_ontkoppelen_wist_de_sleutels(self):
        bewaard, cfg = [], dict(client_id="c", refresh="r", scope="x")
        s = spotify.Spotify(cfg, lambda: bewaard.append(dict(cfg)))
        s.token = "t"
        s.forget()
        self.assertFalse(s.token or s.can_control or s.linked(time.monotonic()) or any(bewaard[-1].values()))

    def test_links_verklappen_niets(self):
        js = open(os.path.join(STATIC, "links.js"), encoding="utf8").read()
        self.assertIn('referrerPolicy: "no-referrer"', js)
        self.assertIn('rel: "noopener noreferrer"', js)
        self.assertNotRegex(js, r"[?&](si|utm_\w+|ref|context)=")

    def test_de_pagina_laadt_niets_van_buiten(self):
        """No script, style, font or picture from elsewhere, and the browser is told to refuse it too."""
        for f in os.listdir(STATIC):
            if f.endswith((".js", ".html", ".css")):
                tekst = open(os.path.join(STATIC, f), encoding="utf8").read()
                self.assertNotRegex(tekst, r"""(?:src=|@import|url\(|import\(|fetch\()\s*["'`]?(?:https?:)?//""", f)
        class Vraag:
            host = "x:8443"
        csp = asyncio.run(app.index(Vraag())).headers["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertEqual(re.findall(r"\w+://\S+?(?=[; ])", csp), ["ws://x:8443", "wss://x:8443"])


if __name__ == "__main__":
    unittest.main()
