"""Wie er op het podium staat: de dj, een band, een orkest of iemand alleen."""
import collections
import glob
import json
import os
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
import analysis as A
import app
import band
import genre
from synth import techno

SONGS = os.environ.get("SONGS") or os.path.join(HERE, "..", "..", "..")          # map met volg2, gen en kalm: kenmerken van echte nummers, die niet bij de app zitten
EDM = {"Hardcore", "Hardstyle", "House", "Industrial", "Techno", "Drum & Bass", "Dubstep", "Trance"}
PLAYED = {"Pop", "Wedding", "White Girl Music", "Foute muziek", "Oldies"}


def play(b, F, key="x", names=(), t0=0.0, sec=60):
    """Speelt muziek die niemand kent en geeft elke halve seconde wie er staat."""
    return [b.step(t0 + c / A.FPS, key, list(names), live=(F[max(0, c - 2250):c], c, 0))["kind"] for c in range(25, min(len(F), int(sec * A.FPS)) + 1, 25)]


def flips(H, was="dj"):
    return sum(a != b for a, b in zip([was, *H], H))


def calm(sec, full=0.06, seed=1):
    """Aangehouden klanken zonder een enkele slag."""
    r = np.random.default_rng(seed)
    F = np.zeros((int(sec * A.FPS), A.NF), np.float32)
    F[:, 0], F[:, 1:5], F[:, 5:9], F[:, 9:21] = 0.2, [0.1, 0.25, 0.15, 0.08], full + 0.01 * r.random((len(F), 4)), 0.2 * r.random(12)
    return F


class Namen(unittest.TestCase):
    def who(self, *names):
        return band.Band().step(0, "x", list(names))

    def test_wie_bij_welk_genre(self):
        for n in ("techno", "Hardstyle", "Drum & Bass", "deep house", "afro house", "psytrance", "EDM", "dubstep", "uk garage", "hard techno/industrial", "electronic", "hip hop", "Hip-Hop/Rap", "reggaeton"):
            self.assertEqual(self.who(n)["kind"], "dj", n)
        for n in ("rock", "nu metal", "industrial metal", "hardcore punk", "punk", "indie rock", "country", "jazz", "acid jazz", "soul", "Funk", "reggae", "salsa", "belgian pop", "dance pop", "synth-pop", "folk", "blues", "r&b", "Wedding"):
            self.assertEqual(self.who(n)["kind"], "band", n)
        for n in ("classical", "Film Score", "modern classical", "opera", "Soundtracks"):
            self.assertEqual(self.who(n)["kind"], "orchestra", n)
        for n in ("singer-songwriter", "acoustic", "piano"):
            self.assertEqual(self.who(n)["kind"], "solo", n)

    def test_bezetting(self):
        kit = lambda *n: self.who(*n)["kit"]
        self.assertEqual(kit("hard rock").count("electric"), 2)
        for n, has in (("disco", "brass"), ("salsa", "percussion"), ("folk", "accordion"), ("jazz", "upright"), ("synth-pop", "synth"), ("country", "acoustic"), ("hip hop", "vocals"), ("schlager", "accordion"), ("bluegrass", "violin")):
            self.assertIn(has, kit(n), n)
        self.assertEqual(kit("techno"), [])

    def test_elke_naam_geeft_iets_dat_getekend_kan_worden(self):
        with open(os.path.join(HERE, "..", "server", "static", "act.js"), encoding="utf8") as f:
            js = f.read()
        for n in genre.KNOWN:
            a = self.who(n)
            self.assertIn(a["kind"], band.KINDS, n)
            self.assertLess(len(json.dumps(a)), 130, n)
            for k in a["kit"]:
                self.assertIn(f"{k}:", js.split("const WIDE")[1].split("\n")[0], n)
            if a["kind"] == "band":
                self.assertGreaterEqual(len(a["kit"]), 3, n)

    def test_onbekend_laat_de_dj_staan(self):
        for n in ("MISC", "", "FX's", "Hans Zimmer"):
            self.assertEqual(self.who(n), band.DJ, n)

    def test_precies_wint_van_vaag(self):
        self.assertEqual(self.who("techno", "pop")["kind"], "dj")
        self.assertEqual(self.who("progressive rock", "electronic")["kind"], "band")


class Verloop(unittest.TestCase):
    def test_techno_houdt_de_dj(self):
        F = A.Extractor().feed(techno(130, seed=3)[0])
        self.assertEqual(set(play(band.Band(), F)), {"dj"})
        self.assertEqual(band.Band().step(0, "x", [], 0.85, band.whole(F))["kind"], "dj")

    def test_nieuw_nummer_wisselt_meteen(self):
        b, F = band.Band(), calm(60)
        for i, (n, who) in enumerate((("rock", "band"), ("techno", "dj"), ("classical", "orchestra"), ("Hardstyle", "dj"), ("jazz", "band"))):
            self.assertEqual(b.step(i, i, [n], live=(F[:50], 50, 0))["kind"], who)

    def test_zelfde_nummer_blijft_staan(self):
        """Namen die een voor een binnenkomen en elkaar tegenspreken: hoogstens enkele wissels, en dezelfde bezetting zolang er niets nieuws is."""
        b, H = band.Band(), []
        for i in range(120):
            H.append(b.step(i / 2, "x", [["rock"], ["techno"], ["classical"], ["house"]][i // 8 % 4])["kind"])
        self.assertLessEqual(flips(H), 4)
        b = band.Band()
        self.assertEqual(len({json.dumps(b.step(i / 2, "x", ["rock"], live=(calm(40)[:25 * i + 25], 25 * i + 25, 0))["kit"]) for i in range(20)}), 1)

    def test_zonder_drums(self):
        """Aangehouden strijkers zonder een slag zijn een orkest; een popnummer zonder drums is een zanger aan de piano."""
        self.assertEqual(band.Band().step(0, "x", ["Soundtracks"], 0.1, (0.0, 0.0, 0.26, 20))["kind"], "orchestra")
        self.assertEqual(band.Band().step(0, "x", ["Soundtracks"], 0.5, (-1.5, 1.0, 0.26, 20))["kind"], "band")        # filmmuziek met drums
        self.assertEqual(band.Band().step(0, "x", ["pop"], 0.2, (-1.5, 0.0, 0.17, 20)), dict(kind="solo", kit=["vocals", "piano"]))

    def test_stilte_en_vreemde_invoer(self):
        for F in (np.zeros((900, A.NF), np.float32), np.ones((900, A.NF), np.float32), np.zeros((0, A.NF), np.float32)):
            self.assertIn(play(band.Band(), F)[-1:] or ["dj"], (["dj"], ["band"]))
            self.assertEqual(len(band.whole(F)), 4)
        self.assertEqual(set(play(band.Band(), np.zeros((900, A.NF), np.float32))), {"dj"})


class Pagina(unittest.TestCase):
    def test_alleen_als_er_iets_verandert(self):
        with tempfile.TemporaryDirectory() as d:
            old, app.DATA = app.DATA, d
            try:
                c = app.Core()
                self.assertEqual(c.message(1)["act"], band.DJ)
                self.assertNotIn("act", c.message(2))
                c.band.step(0, "x", ["jazz"])
                self.assertEqual(c.message(3)["act"]["kind"], "band")
                self.assertNotIn("act", c.message(8))
                c.shown = None                          # er komt een pagina bij
                self.assertIn("act", c.message(9))
                c.lib.close()
            finally:
                app.DATA = old


@unittest.skipUnless(glob.glob(os.path.join(SONGS, "volg2", "*.npy")), "geen kenmerken van echte nummers")
class Nummers(unittest.TestCase):
    """Echte nummers per genremap. Let op: het model is met deze nummers geleerd; eerlijke cijfers komen uit een proef waarbij het elk nummer niet kende."""

    @classmethod
    def setUpClass(cls):
        cls.songs = [(os.path.basename(p).split("__")[0], np.load(p, mmap_mode="r")) for p in sorted(glob.glob(os.path.join(SONGS, "volg2", "*.npy")))]
        cls.songs += [(os.path.basename(p).split("__")[0], np.load(p)[0]) for p in sorted(glob.glob(os.path.join(SONGS, "gen", "*.npy")))[::2]]

    def wrong(self, who):
        """Aandeel dansnummers zonder dj, en aandeel andere nummers met een dj."""
        W = [(g in EDM, k == "dj") for g, k in who if g in EDM or g in PLAYED]
        return [np.mean([dj != edm for edm, dj in W if edm == x]) for x in (True, False)]

    def test_bekend_nummer(self):
        R = [(g, band.whole(F)) for g, F in self.songs]
        met = self.wrong([(g, band.Band().step(0, "x", [g] if genre.named(g) else [], None, r)["kind"]) for g, r in R])
        zonder = self.wrong([(g, band.Band().step(0, "x", [], None, r)["kind"]) for g, r in R])
        print("\nbekend, met genremap: dans zonder dj %.1f%%, ander met dj %.1f%% | zonder naam: %.1f%% en %.1f%%" % tuple(100 * x for x in met + zonder))
        self.assertLess(met[0], 0.03)
        self.assertLess(met[1], 0.2)
        self.assertLess(max(zonder), 0.25)

    def test_op_gehoor(self):
        L = [(g, play(band.Band(), np.asarray(F[:3000], np.float32))) for g, F in self.songs[::4]]
        for s in (5, 10, 30, 60):
            print("op gehoor na %2d s: dans zonder dj %.0f%%, ander met dj %.0f%%" % (s, *(100 * x for x in self.wrong([(g, h[min(len(h), 2 * s) - 1]) for g, h in L]))))
        n = [flips(h) for _, h in L]
        print("wissels per minuut: gemiddeld %.2f, meest %d" % (np.mean(n), max(n)), dict(collections.Counter(n)))
        self.assertLessEqual(max(n), 3)
        self.assertLess(np.mean(n), 1.3)
        self.assertLess(max(self.wrong([(g, h[-1]) for g, h in L])), 0.35)


if __name__ == "__main__":
    unittest.main()
