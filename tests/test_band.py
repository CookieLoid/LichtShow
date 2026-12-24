"""Who is on the stage: the DJ, a band, an orchestra or someone alone."""
import collections
import glob
import json
import os
import re
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
import features
import app
import config
import band
import genre
from synth import techno

# folder with volg2, gen and kalm: features of real songs, which do not come with the app
SONGS = os.environ.get("SONGS") or os.path.join(HERE, "..", "..", "..")
EDM = {"Hardcore", "Hardstyle", "House", "Industrial", "Techno", "Drum & Bass", "Dubstep", "Trance"}
PLAYED = {"Pop", "Wedding", "White Girl Music", "Foute muziek", "Oldies"}


def play(b, F, key="x", names=(), t0=0.0, sec=60):
    """Plays music nobody knows and returns every half second who is there."""
    return [b.step(t0 + c / features.FPS, key, list(names), live=(F[max(0, c - 2250):c], c, 0))["kind"]
            for c in range(25, min(len(F), int(sec * features.FPS)) + 1, 25)]


def flips(H, was="dj"):
    return sum(a != b for a, b in zip([was, *H], H))


def calm(sec, full=0.06, seed=1):
    """Held sounds without a single hit."""
    r = np.random.default_rng(seed)
    F = np.zeros((int(sec * features.FPS), features.NF), np.float32)
    F[:, 0], F[:, 1:5], F[:, 5:9], F[:, 9:21] = 0.2, [0.1, 0.25, 0.15,
            0.08], full + 0.01 * r.random((len(F), 4)), 0.2 * r.random(12)
    return F


class Namen(unittest.TestCase):
    def who(self, *names):
        return band.Band().step(0, "x", list(names))

    def test_wie_bij_welk_genre(self):
        for n in ("techno", "Hardstyle", "Drum & Bass", "deep house", "afro house", "psytrance", "EDM", "dubstep",
                "uk garage", "hard techno/industrial", "electronic", "hip hop", "Hip-Hop/Rap", "reggaeton"):
            self.assertEqual(self.who(n)["kind"], "dj", n)
        for n in ("rock", "nu metal", "industrial metal", "hardcore punk", "punk", "indie rock", "country", "jazz",
                "acid jazz", "soul", "Funk", "reggae", "salsa", "belgian pop", "dance pop", "synth-pop", "folk",
                "blues", "r&b", "Wedding"):
            self.assertEqual(self.who(n)["kind"], "band", n)
        for n in ("classical", "Film Score", "modern classical", "opera", "Soundtracks"):
            self.assertEqual(self.who(n)["kind"], "orchestra", n)
        for n in ("singer-songwriter", "acoustic", "piano"):
            self.assertEqual(self.who(n)["kind"], "solo", n)

    def test_bezetting(self):
        kit = lambda *n: self.who(*n)["kit"]
        self.assertEqual(kit("hard rock").count("electric"), 2)
        for n, has in (("disco", "brass"), ("salsa", "percussion"), ("folk", "accordion"), ("jazz", "upright"),
                ("synth-pop", "synth"), ("country", "acoustic"), ("hip hop", "vocals"), ("schlager", "accordion"),
                ("bluegrass", "violin")):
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
                self.assertIn(f"{k}:", js.split("const WIDE")[1].split("};")[0], n)
            if a["kind"] == "band":
                self.assertGreaterEqual(len(a["kit"]), 3, n)

    def test_onbekend_laat_de_dj_staan(self):
        for n in ("MISC", "", "FX's", "Hans Zimmer"):
            self.assertEqual(self.who(n), band.DJ, n)

    def test_precies_wint_van_vaag(self):
        self.assertEqual(self.who("techno", "pop")["kind"], "dj")
        self.assertEqual(self.who("progressive rock", "electronic")["kind"], "band")


class Orkest(unittest.TestCase):
    """The line-up in orchestra.js: a full symphony orchestra if there is room, and on a narrow stage whatever fits.
    """
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "..", "server", "static", "orchestra.js"), encoding="utf8") as f:
            cls.js = f.read()
        # the layout of the file does not matter
        deel = lambda a, b: re.sub(r"\s+", " ", cls.js.split(a)[1].split(b)[0])
        cls.seat = {k: (int(w), float(n))
                for k, w, n in re.findall(r"(\w+): \[(\d+), ([\d.]+)\]", deel("const SEAT = {", "};"))}
        rijen = re.split(r"(?:^|,) (\d): ", deel("const ROWS = {", "\n};"))[1:]
        cls.rows = {int(n): [[(t, int(a), int(b), int(last or 0))
                for t, a, b, last in re.findall(r'\["(\w+)", (\d+), (\d+)(?:, (\d))?\]', r)]
                             for r in re.split(r"(?<=\]\]), (?=\[\[)", t)] for n, t in zip(rijen[::2], rijen[1::2])}
        cls.deep = {int(n): [tuple(map(float, q)) for q in re.findall(r"\[(-?\d+), ([\d.]+)\]", t)]
                for n, t in re.findall(r"(\d): \[((?:\[-?\d+, [\d.]+\](?:, )?)+)\]", deel("const DEEP = {", "BOW"))}

    def test_elk_instrument_bestaat(self):
        self.assertEqual(sorted(self.rows), [2, 3, 4, 5])
        kan = (set(re.findall(r"^  (\w\w)(?:\(o, P|: \()", self.js.split("const PLAY = {")[1], re.M)) | set(
                re.findall(r"^  (\w\w): \[\"", self.js, re.M)) | {
                "gg",
                "gap"})
        for n, R in self.rows.items():
            self.assertEqual(len(R), n)
            self.assertEqual(len(self.deep[n]), n)
            for t, a, b, _ in sum(R, []):
                self.assertIn(t, self.seat)
                self.assertLessEqual(a, b)
                self.assertTrue(t in kan or f"{t}: (o, P" in self.js or f"{t}: (...q" in self.js, t)

    def test_volledig(self):
        wie = {t for t, *_ in sum(self.rows[5], [])}
        self.assertLessEqual({"v1", "v2", "va", "vc", "db", "fl", "ob", "cl", "bn", "hn", "tp", "tb", "tu", "tm",
                "bd", "cy", "sn", "xy", "hp", "pf", "ch"},
                wie)
        self.assertGreaterEqual(sum(b for t, a, b, _ in sum(self.rows[5], []) if t != "gap"), 60)

    def test_past_op_het_smalste_podium(self):
        for n, R in self.rows.items():
            for (y, k), L in zip(self.deep[n], R):
                room = 2 * (330 / 2 - 12) / k
                self.assertLessEqual(sum(self.seat[t][0] for t, _, _, last in L if not last), room, (n, L))
                self.assertLess(-y + 5 + 103 * k, 128, (n, y))  # nobody sticks out above their place

    def test_zacht_is_klein_en_luid_is_iedereen(self):
        speelt = lambda f: {t for t, (_, need) in self.seat.items() if 0 < need < 2 and f > need}
        self.assertLessEqual(speelt(0.12), {"v1", "vc"})
        self.assertFalse(speelt(0.5) & {"tp", "tb", "tu", "ch"})
        self.assertEqual(len(speelt(0.85)), 14)

    def test_het_publiek_zit_stil(self):
        with open(os.path.join(HERE, "..", "server", "static", "scene.js"), encoding="utf8") as f:
            zaal = f.read().split("  crowd(g, w, h, s, hall = false) {")[1]
        for naam in ("const amp =", "const hands ="):
            self.assertIn("* room", zaal.split(naam)[1].split(";")[0])
        self.assertIn("1 - seat", zaal.split("room =")[1].split(";")[0])


class Klank(unittest.TestCase):
    """The line-up adapts to what can be heard: bass, held sounds and how bright it is."""

    def test_schikken(self):
        pop, rock = band.POP.split(), band.ROCK.split()
        self.assertIn("synth", band.suit(pop, (0.5, 0.7, 1.1), False))
        self.assertIn("piano", band.suit(pop, (0.5, 0.0, 0.9), False))
        self.assertIn("acoustic", band.suit(pop, (0.5, 0.0, 0.7), False))
        self.assertNotIn("bass", band.suit(pop, (0.1, 0.0, 1.1), False))
        self.assertEqual(band.suit(rock, (0.5, 0.0, 0.7), True).count("electric"), 2)
        self.assertEqual(band.suit(pop, None, False), pop)

    def test_een_keer_en_dan_vast(self):
        """Unknown song: after some fifteen seconds the line-up settles, and after that nobody switches instrument
        any more."""
        rng, b, kits = np.random.default_rng(3), band.Band(), []
        F = np.clip(0.3 + 0.02 * rng.random((3000, features.NF)), 0, 1).astype(np.float32)
        for i in range(50, 3000, 50):
            a = b.step(i / 50, "x", ["pop"], None, None, (F[:i], i, 0), "pop")
            kits.append((a["kind"], *a["kit"]))
        self.assertLessEqual(sum(p != q for p, q in zip(kits, kits[1:])), 1)


class Verloop(unittest.TestCase):
    def test_techno_houdt_de_dj(self):
        F = features.Extractor().feed(techno(130, seed=3)[0])
        self.assertEqual(set(play(band.Band(), F)), {"dj"})
        self.assertEqual(band.Band().step(0, "x", [], 0.85, band.whole(F))["kind"], "dj")

    def test_nieuw_nummer_wisselt_meteen(self):
        b, F = band.Band(), calm(60)
        for i, (n, who) in enumerate((("rock", "band"), ("techno", "dj"), ("classical", "orchestra"),
                ("Hardstyle", "dj"), ("jazz", "band"))):
            self.assertEqual(b.step(i, i, [n], live=(F[:50], 50, 0))["kind"], who)

    def test_zelfde_nummer_blijft_staan(self):
        """Names that come in one by one and contradict each other: at most a few changes, and the same line-up as
        long as there is nothing new."""
        b, H = band.Band(), []
        for i in range(120):
            H.append(b.step(i / 2, "x", [["rock"], ["techno"], ["classical"], ["house"]][i // 8 % 4])["kind"])
        self.assertLessEqual(flips(H), 4)
        b = band.Band()
        self.assertEqual(
                len({json.dumps(b.step(i / 2, "x", ["rock"], live=(calm(40)[:25 * i + 25], 25 * i + 25, 0))["kit"])
                for i in range(20)}),
                1)

    def test_zonder_drums(self):
        """Held strings without a hit are an orchestra; a pop song without drums is a singer at the piano."""
        self.assertEqual(band.Band().step(0, "x", ["Soundtracks"], 0.1, (0.0, 0.0, 0.26, 20))["kind"], "orchestra")
        # film music with drums
        self.assertEqual(band.Band().step(0, "x", ["Soundtracks"], 0.5, (-1.5, 1.0, 0.26, 20))["kind"], "band")
        self.assertEqual(band.Band().step(0, "x", ["pop"], 0.2, (-1.5, 0.0, 0.17, 20)),
                dict(kind="solo", kit=["vocals", "piano"]))

    def test_pop_zonder_drums_is_geen_orkest(self):
        """An intro without drums of a song that sounds like pop does not put down an orchestra; if it sounds like
        calm music, it does."""
        for heard, kind in (("pop", "band"), ("rock", "band"), ("calm music", "orchestra")):
            self.assertEqual(band.Band().cast("", [], 0.0, -2.0, 0.0, 0.4, 1.0, heard)["kind"], kind)

    def test_stilte_en_vreemde_invoer(self):
        for F in (np.zeros((900, features.NF), np.float32), np.ones((900, features.NF), np.float32),
                np.zeros((0, features.NF), np.float32)):
            self.assertIn(play(band.Band(), F)[-1:] or ["dj"], (["dj"], ["band"]))
            self.assertEqual(len(band.whole(F)), 5)
        self.assertEqual(set(play(band.Band(), np.zeros((900, features.NF), np.float32))), {"dj"})


class Pagina(unittest.TestCase):
    def test_alleen_als_er_iets_verandert(self):
        with tempfile.TemporaryDirectory() as d:
            old, config.DATA = config.DATA, d
            try:
                c = app.Core()
                self.assertEqual(c.message(1)["act"], band.DJ)
                self.assertNotIn("act", c.message(2))
                c.band.step(0, "x", ["jazz"])
                self.assertEqual(c.message(3)["act"]["kind"], "band")
                self.assertNotIn("act", c.message(8))
                c.shown = None  # one page is added
                self.assertIn("act", c.message(9))
                c.lib.close()
            finally:
                config.DATA = old


@unittest.skipUnless(glob.glob(os.path.join(SONGS, "volg2", "*.npy")), "geen kenmerken van echte nummers")
class Nummers(unittest.TestCase):
    """Real songs per genre folder. Note: the model was trained on these songs; honest figures come from a test where
    it did not know each song."""

    @classmethod
    def setUpClass(cls):
        cls.songs = [(os.path.basename(p).split("__")[0], np.load(p, mmap_mode="r"))
                for p in sorted(glob.glob(os.path.join(SONGS, "volg2", "*.npy")))]
        cls.songs += [(os.path.basename(p).split("__")[0], np.load(p)[0])
                for p in sorted(glob.glob(os.path.join(SONGS, "gen", "*.npy")))[::2]]

    def wrong(self, who):
        """Share of dance songs without a DJ, and share of other songs with a DJ."""
        W = [(g in EDM, k == "dj") for g, k in who if g in EDM or g in PLAYED]
        return [np.mean([dj != edm for edm, dj in W if edm == x]) for x in (True, False)]

    def test_bekend_nummer(self):
        R = [(g, band.whole(F)) for g, F in self.songs]
        met = self.wrong([(g, band.Band().step(0, "x", [g] if genre.named(g) else [], None, r)["kind"])
                for g, r in R])
        zonder = self.wrong([(g, band.Band().step(0, "x", [], None, r)["kind"]) for g, r in R])
        print(
                "\nbekend, met genremap: dans zonder dj %.1f%%, ander met dj %.1f%% | zonder naam: %.1f%% en %.1f%%" % tuple
                (100 * x for x in met + zonder))
        self.assertLess(met[0], 0.03)
        self.assertLess(met[1], 0.2)
        self.assertLess(max(zonder), 0.25)

    def test_op_gehoor(self):
        L = [(g, play(band.Band(), np.asarray(F[:3000], np.float32))) for g, F in self.songs[::4]]
        for s in (5, 10, 30, 60):
            print(
                    "op gehoor na %2d s: dans zonder dj %.0f%%, ander met dj %.0f%%" % (s,
                    *(100 * x for x in self.wrong([(g, h[min(len(h), 2 * s) - 1]) for g, h in L]))))
        n = [flips(h) for _, h in L]
        print("wissels per minuut: gemiddeld %.2f, meest %d" % (np.mean(n), max(n)), dict(collections.Counter(n)))
        self.assertLessEqual(max(n), 3)
        self.assertLess(np.mean(n), 1.3)
        self.assertLess(max(self.wrong([(g, h[-1]) for g, h in L])), 0.35)


if __name__ == "__main__":
    unittest.main()
