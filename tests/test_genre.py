"""The genre layer: names, sound and what the lamps do with it."""
import asyncio
import os
import sys
import tempfile
import types
import unittest

import numpy as np
from aiohttp import web

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import analysis
import features
import hearing
import structure
import app
import config
import genre
import names
from show import Show
from tuning import Cue
from synth import techno

SET = dict(palette="custom", custom=["#ff2010", "#60e0c0", "#4060ff"], saturation=1.0, bright=[0, 1], strobe=True,
        white=1.0,
           strobe_level=0.7, energy=1.0, size="auto", panic=False)


class Namen(unittest.TestCase):
    def test_breed(self):
        self.assertGreater(len(genre.KNOWN), 350)
        e = lambda n: genre.named(n)[0]
        for hard in ("Hardcore", "Hardstyle", "Drum & Bass", "hard techno/industrial", "Uptempo", "rawstyle"):
            self.assertGreater(e(hard), 0.9, hard)
        # club music: energetic, but a step below hardstyle
        for club in ("Techno", "tech house", "House", "trance"):
            self.assertTrue(0.75 < e(club) < 0.87, club)
        for zacht in ("Soundtracks", "classical", "Film Score", "singer-songwriter", "Jazz", "Lo-Fi"):
            self.assertLess(e(zacht), 0.2, zacht)
        for mid in ("pop", "belgian pop", "Hip-Hop/Rap", "R&B", "indie rock", "Rock 'n' Roll", "reggaeton"):
            self.assertTrue(0.35 < e(mid) < 0.7, mid)

    def test_langste_naam_telt(self):
        self.assertEqual(genre.named("tech house")[2], ["tech house"])
        self.assertEqual(genre.named("Hardstyle/Hard Techno")[2], ["hardstyle", "hard techno"])
        for onbekend in ("MISC", "", "FX's", "Hans Zimmer"):
            self.assertIsNone(genre.named(onbekend), onbekend)

    def test_klank_en_naam_samen(self):
        self.assertAlmostEqual(genre.blend(0.9)[0], 0.9)
        self.assertTrue(0.42 < genre.blend(0.9, "pop")[0] < 0.9)
        self.assertGreater(genre.blend(None)[0], 0.7)  # nothing known: just the show as it was


class Klank(unittest.TestCase):
    def test_techno_is_voluit(self):
        x, _ = techno(140, seed=2)
        F = features.Extractor().feed(x)
        self.assertGreater(genre.heat(genre.song(F, structure.drive_curve(F))[0]), 0.6)

    def test_loopje(self):
        """A clipped riff stands out, the same notes in a continuous sound do not."""
        F = np.zeros((1500, features.NF), np.float32)
        F[:, 0] = 0.3
        for i in range(0, 1500, 14):
            F[i:i + 1, 6] = 1.0
        vol = F.copy()
        for i in range(0, 1500, 14):
            F[i + 5:i + 14, 0] = 0.03
        self.assertGreater(genre.riff(F)[20:-20].min(), 0.8)
        self.assertEqual(genre.riff(vol).max(), 0)
        self.assertEqual(len(genre.riff(F)), 300)

    def test_vreemde_invoer(self):
        for F in (np.zeros((600, features.NF)), np.ones((500, features.NF)), np.zeros((40, features.NF))):
            e, _, _ = genre.song(F, structure.drive_curve(F) if len(F) > 100 else np.zeros(8))
            self.assertTrue(0 <= e <= 1)

    def test_nieuw_nummer_begint_waar_het_vorige_stopte(self):
        """A silent intro says little: it may barely shift the verdict on the genre."""
        x, _ = techno(140, seed=2)
        F = features.Extractor().feed(x)[-1500:]
        lv, o = hearing.Live(), genre.Ear()
        lv.base = 0.0
        for i in range(0, len(F), 75):
            lv._add(F[i:i + 75])
            o.step(lv)
        voor = o.e
        lv.born = lv.count
        rng = np.random.default_rng(1)
        for i in range(10):
            q = np.zeros((75, features.NF), np.float32)
            q[:, 0], q[:, 3], q[:, 9:21] = 0.05, 0.2, rng.random((75, 12)) * 0.1
            lv._add(q)
            o.step(lv)
        self.assertLess(o.sure, 0.1)
        # until there is really something to hear, it stays neutral
        self.assertAlmostEqual(o.now, genre.START, delta=0.05)


class Lampen(unittest.TestCase):
    def speel(self, heat, riff=0.0, **keuze):
        """Twenty seconds of hard beat. Returns (sharp flashes/s, white, light, movement, times that 4 lamps jump
        together, quick pulses/s)."""
        sh, L = Show(4), []
        pat = np.zeros((16, 4))
        pat[::4, 0], pat[2::4, 3], pat[4::8, 2], pat[:, 1] = 1.0, 0.5, 0.7, 0.4
        for i in range(1000):
            t = i / 50
            b = t * 2.2
            c = Cue(t=t, club=1.0, section="drop" if t < 6 else "groove", beat=int(b), phase=b % 1, bpm=132,
                    level=0.9, since_drop=t, since_kick=(b % 1) / 2.2,
                    drive=1.0, pace=0.5, pattern=lambda bar: pat, heat=heat, riff=riff)
            L.append(sh.render(c, 6, SET | keuze))
        L = np.array(L)
        m = L.max(2)
        op = (sum(((m[3:, j] - m[:-3, j] > 0.25) & (m[2:-1, j] - np.r_[m[:1, j], m[:-4, j]] <= 0.25)).sum()
                for j in range(6)) / 20)
        wit = ((L.min(2) > 0.55 * m) & (m > 0.4)).any(1).mean()
        d = m[60:] - m[50:-10]
        samen = ((d > 0.1).sum(1) >= 4) | ((d < -0.1).sum(1) >= 4)
        zacht = (np.diff((m[9:] - m[:-9] > 0.3).astype(int), axis=0) > 0).sum() / 20
        return op, wit, m.mean(), np.abs(m[25:] - m[:-25]).mean(), int((np.diff(samen.astype(int)) > 0).sum()), zacht

    def test_rustiger_genre_is_rustiger(self):
        hard, mid, zacht = (self.speel(h) for h in (1.0, 0.5, 0.0))
        self.assertGreater(hard[0], 1.3 * mid[0])
        self.assertGreater(mid[0], zacht[0])
        self.assertLess(zacht[0], 0.3)  # film music only glows
        self.assertGreater(hard[1], 0)
        self.assertEqual((mid[1], zacht[1]), (0, 0))  # white after the drop belongs to dance music
        self.assertGreater(zacht[2], hard[2])  # light remains: calm is not dark

    def test_pop_houdt_een_zachte_puls(self):
        h = genre.heat(genre.named("pop")[0])
        pop = self.speel(h)
        self.assertLess(pop[0], 0.35 * self.speel(1.0)[0])  # almost no sharp flashes
        self.assertGreater(pop[3], 0.045)  # but the light keeps moving
        self.assertLess(pop[4], 3)  # and never all lamps together
        self.assertLess(pop[5], 0.5)  # and everything goes gradually
        self.assertEqual(genre.heat(genre.named("soundtrack")[0]), 0)
        self.assertEqual(genre.heat(genre.named("hardstyle")[0]), 1)

    def test_techno_is_een_trap_onder_hardstyle(self):
        h = genre.heat(genre.named("techno")[0])
        self.assertTrue(0.7 < h < 0.85, h)  # white and strobe build-up (from 0.7) stay
        club, hard = self.speel(h), self.speel(1.0)
        self.assertLess(club[0], 0.9 * hard[0])
        self.assertGreater(club[0], 0.25 * hard[0])  # but it stays a club show
        self.assertGreater(club[1], 0)
        x = [genre.heat(e) for e in np.linspace(0, 1, 101)]
        self.assertTrue(all(b >= a for a, b in zip(x, x[1:])))

    def test_rustig_genre_flikkert_nooit(self):
        """Also in a build-up, with a riff that comes and goes and at every new chord, a lamp never changes fast."""
        sh, L = Show(5), []
        for i in range(2000):
            t = i / 50
            b = t * 2.1
            c = Cue(t=t, club=1.0, section=("groove", "build", "drop", "break")[int(t / 5) % 4], beat=int(b),
                    phase=b % 1, bpm=126, level=0.6 + 0.4 * (i % 70 < 20),
                    since_drop=t % 5, drive=1.0, pace=0.8, run=1.0, flash=True, tension=0.8, progress=t % 5 / 5,
                        to_drop=5 - t % 5, change=float(i % 45 == 0),
                    pattern=lambda bar: np.ones((16, 4)), heat=0.25, riff=float(i % 60 < 30))
            L.append(sh.render(c, 6, SET).max(1))
        d = np.abs(np.diff(np.array(L)[25:], axis=0))
        self.assertLess(d.max(), 0.03)  # at most one and a half per second

    def test_loopje_geeft_zachte_pulsen(self):
        """In a calm genre a riff may stand out a little, but it does not flash and the lamps do not jump together."""
        gewoon, loopje = self.speel(0.3), self.speel(0.3, riff=1.0)
        self.assertGreater(loopje[3], 1.05 * gewoon[3], (gewoon, loopje))
        self.assertLess(loopje[5], 0.5)  # a bit more movement, no flickering
        self.assertLess(loopje[0], 0.35 * self.speel(1.0)[0])
        self.assertLess(loopje[4], 5)
        self.assertEqual(self.speel(0.0, riff=1.0)[0], self.speel(0.0)[0])  # film music keeps glowing

    def test_club_kiezen_is_voluit(self):
        self.assertAlmostEqual(self.speel(0.0, genre=0.0)[0], self.speel(1.0, genre=0.0)[0], delta=0.01)

    def test_opbouw_flitst_niet_in_rustig_genre(self):
        for heat, flitst in ((1.0, True), (0.2, False)):
            sh, L = Show(2), []
            for i in range(400):
                t = i / 50
                c = Cue(t=t, club=1.0, section="build", beat=int(t * 2), phase=t * 2 % 1, bpm=120, level=0.6,
                        to_drop=8.2 - t, progress=t / 8, run=1.0,
                        flash=True, tension=t / 8, drive=0.2, heat=heat)
                L.append(sh.render(c, 6, SET).max(1))
            L = np.array(L)
            self.assertEqual(bool((np.diff(L[100:], axis=0) > 0.28).any()), flitst, heat)
            if not flitst:
                self.assertGreater(L[-50:].mean(), L[50:100].mean())  # but the light does grow
                self.assertGreater(L[-10:].mean(), 0.15)  # and does not go out


class Opzoeken(unittest.TestCase):
    BAND = dict(artists=[dict(name="Andere Band", score=100, tags=[dict(name="polka", count=9)]),
                         dict(name="De Band", score=95,
                             tags=[dict(name="pop", count=1), dict(name="nu metal", count=8),
                             dict(name="seen live", count=3)])])

    def test_juiste_artiest(self):
        self.assertEqual(names.Names.pick("de band", self.BAND)[0], ("nu metal", 8))
        self.assertEqual(names.Names.pick("Onbekend", self.BAND), [])

    def test_naamgenoot(self):
        """RIOT makes dubstep; Riot V, once called Riot, makes metal."""
        metal = dict(name="Riot V", score=100, aliases=[dict(name="Riot")], tags=[dict(name="heavy metal", count=5)])
        duo = dict(name="RIOT", score=88, tags=[dict(name="dubstep", count=3)])
        self.assertEqual(names.Names.pick("RIOT", dict(artists=[metal, duo])), [("dubstep", 3)])
        self.assertEqual(names.Names.pick("Riot", dict(artists=[metal])), [("heavy metal", 5)])
        N = names.Names(os.path.join(tempfile.mkdtemp(), "g.json"))
        N.tags = {"riot": [("heavy metal", 5), ("power metal", 4)], "riot||jungle fury": [("Dubstep", 1)],
                  "riot||warrior": [("Metal", 1)]}
        self.assertEqual([n for n, _ in N.of("RIOT", "", "Jungle Fury")], ["dubstep"])
        self.assertIn("heavy metal", [n for n, _ in N.of("RIOT", "", "Warrior")])

    def test_mengt_met_klank(self):
        e, g = genre.tagged(0.5, [("nu metal", 8), ("seen live", 3), ("pop", 1)])
        self.assertEqual(g, ["nu metal", "pop"])
        self.assertTrue(0.55 < e < 0.65)  # the sound stays in charge
        self.assertEqual(genre.tagged(0.5, []), (0.5, []))

    def test_drukke_databank_en_bewaren(self):
        """First busy, then an answer. A second time nothing is asked any more, not even after a restart."""
        async def go():
            gevraagd = []

            async def h(req):
                gevraagd.append(req.query["query"])
                return web.json_response(self.BAND) if len(gevraagd) > 1 else web.Response(status=503)
            a = web.Application()
            a.router.add_get("/artist", h)
            run = web.AppRunner(a)
            await run.setup()
            site = web.TCPSite(run, "127.0.0.1", 0)
            await site.start()
            oud, names.URL = names.URL, "http://127.0.0.1:%d/" % run.addresses[0][1]
            try:
                with tempfile.TemporaryDirectory() as d:
                    n = names.Names(os.path.join(d, "g.json"))
                    await n.look('De "Band"', 100.0)
                    await n.look('De "Band"', 100.5)  # too early: do not keep knocking
                    self.assertEqual(len(gevraagd), 1)
                    await n.look("De Band", 200.0)
                    await n.look("De Band", 300.0)
                    self.assertEqual(gevraagd[1:], ['artist:"De Band"'])
                    self.assertEqual(names.Names(os.path.join(d, "g.json")).of("de band")[0][0], "nu metal")
            finally:
                names.URL = oud
                await run.cleanup()
        asyncio.run(go())

    def test_nummer_en_klank_gaan_voor_op_artiest(self):
        with tempfile.TemporaryDirectory() as d:
            n = names.Names(os.path.join(d, "g.json"))
            n.tags = {"de band": [("rock", 40), ("progressive rock", 30), ("ambient", 25), ("hardstyle", 20)]}
            top = lambda **k: [x for x, _ in n.of("De Band", **k)]
            self.assertEqual(top()[0], "progressive rock")  # more precise than just rock
            self.assertNotIn("hardstyle", top(heard=0.45))
            self.assertNotIn("ambient", top(heard=0.95))
            n.tags["de band||lied"] = [("Techno", 1)]
            n.tags["de band|plaat"] = [("peak time techno", 6)]
            self.assertEqual(top(album="Plaat (Deluxe Edition)", title="Lied - Remastered 2011", heard=0.85)[0],
                    "peak time techno")
        self.assertEqual(names.clean("Lied - Remastered 2011"), "Lied")
        self.assertEqual(names.clean("Plaat (Deluxe Edition)"), "Plaat")
        self.assertEqual(names.clean("Shine On (Pts. 6-9)"), "Shine On (Pts. 6-9)")
        winkel = dict(
                results=[dict(artistName="Iemand Anders", trackName="Lied", primaryGenreName="Pop"),
                dict(artistName="De Band & Co", trackName="Lied (feat. X)", primaryGenreName="Hip-Hop/Rap")])
        self.assertEqual(names.Names.pick_song("De Band", "Lied", winkel), [("Hip-Hop", 1), ("Rap", 1)])
        platen = {
                "release-groups": [{"title": "Plaat", "artist-credit": [{"name": "De Band"}],
                "tags": [dict(name="nu metal", count=3)]},
                                     {"title": "Plaat", "artist-credit": [{"name": "Ander"}],
                                         "tags": [dict(name="polka", count=9)]}]}
        self.assertEqual(names.Names.pick_album("De Band", "Plaat", platen), [("nu metal", 3)])
        for leeg in ({}, {"results": None}, {"release-groups": None}):
            self.assertEqual(names.Names.pick_song("a", "b", leeg) + names.Names.pick_album("a", "b", leeg), [])

    def test_staat_uit(self):
        self.assertFalse(config.DEFAULTS["lookup"])
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            c.sp.track, c.sp.playing = dict(id="q", name="x", artist="De Band", lead="De Band", dur=120.0,
                    art=None), True
            c.names.tags["de band"] = [("nu metal", 8)]
            self.assertTrue(c.state()["genre"]["name"].startswith("sounds like"))
            c.s["lookup"] = True
            self.assertEqual(c.state()["genre"]["name"], "nu metal")


class Server(unittest.TestCase):
    def test_toestand(self):
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            self.assertTrue(c.state()["genre"]["name"].startswith("sounds like"))
            x, _ = techno(130, seed=4)
            F = features.Extractor().feed(x)[:2500]
            for g, lo, hi in (("Techno", 0.6, 0.95), ("Hardstyle", 0.75, 1), ("Soundtracks", 0, 0.75)):
                c.lib.add("file:" + g, g, "", "bestand", F, analysis.analyse_track(F), genre=g)
                e = c.lib.items["file:" + g].keep(True)
                c.known, c.lock = g, (e, 0.0, "klok")
                s = c.state()["genre"]
                self.assertEqual(s["name"], g.lower())
                self.assertTrue(lo <= s["energy"] <= hi, s)


class Energielaag(unittest.TestCase):
    """Besides the single energy value of a song, how powerful the part playing now is also counts."""

    def test_weging(self):
        P = np.r_[np.full(300, 0.35), np.full(300, 0.9), np.full(300, 0.35), np.full(300, 0.9)]
        c = genre.course(P)
        self.assertGreater(c[450], 0.7)
        self.assertLess(c[150], 0.05)
        vlak = 0.7 + 0.03 * np.sin(np.arange(1200) / 40)
        self.assertLess(np.abs(genre.course(vlak)).max(), 0.05)  # no real differences: follow the whole song
        self.assertEqual(np.abs(genre.course(np.zeros(50))).max(), 0)

    def lampen(self, lift, force, n=6, zest=0.0, heat=0.12, kick=False):
        from show import Show
        s = dict(palette="custom", custom=["#ff2010", "#ff8a10", "#2060ff"], saturation=1, bright=[0, 1],
                strobe=True, white=1.0,
                 strobe_level=0.7, energy=0.9, size="auto", panic=False)
        show = Show(3)
        L = np.array(
                [show.render(Cue(t=i / 50, club=0.5, section="groove", beat=int(i / 50 * 2.3),
                phase=i / 50 * 2.3 % 1, bpm=139, level=0.7,
                                      drive=0.8, heat=heat, lift=lift, force=force, zest=zest,
                                          since_kick=(i / 50 * 2.3 % 1) / 2.3 if kick else 9.0),
                                          n, s).max(
                                          1)
                                          for i in range(1500)])[300:]
        d = L[7:] - L[:-7]
        return np.abs(L[25:] - L[:-25]).mean(), ((d > 0.1).sum(1) >= 4).mean(), (L[1:] - L[:-1]).max()

    def test_krachtig_stuk_beweegt_meer_maar_flitst_niet(self):
        gewoon, sterk, stil = self.lampen(0.0, 0.35), self.lampen(1.0, 0.85), self.lampen(-1.0, 0.1)
        self.assertGreater(sterk[0], 1.25 * gewoon[0])
        self.assertLess(stil[0], 1.1 * gewoon[0])
        self.assertLess(sterk[1], 0.01)  # never all together
        # swell: never a jump from frame to frame
        self.assertLess(sterk[2], 0.08)
        for n in (1, 2, 11):
            self.lampen(1.0, 0.85, n)

    def test_dansbare_pop_gaat_mee_op_de_tel(self):
        x = np.zeros(87)
        x[2], x[11], x[7] = 0.94, 0.2, 6.3
        self.assertGreater(genre.nature(x, np.full(900, 0.88))[0], 0.95)
        x[11], x[7] = 0.35, 3.6
        # a powerful chorus alone is not enough
        self.assertLess(genre.nature(x, np.r_[np.full(600, 0.45), np.full(300, 0.9)])[0], 0.2)
        self.assertEqual(genre.nature(None, [])[0], 0)
        x[2], x[11], x[7] = 0.7, 0.84, 3.2
        # power without a steady pulse: not a dance song
        self.assertEqual(genre.nature(x, np.full(900, 0.88))[0], 0)
        self.assertLess(genre.nature(x, np.full(900, 0.88))[1], 0.1)
        gewoon, dansbaar = self.lampen(0.0, 0.88), self.lampen(0.0, 0.88, zest=1.0)
        self.assertGreater(dansbaar[0], 1.15 * gewoon[0])
        self.assertLess(dansbaar[1], 0.01)
        self.assertLess(dansbaar[2], 0.13)  # still no flash
        # on the real kick: livelier, never together, no flash
        slag = self.lampen(0.0, 0.88, zest=1.0, kick=True)
        self.assertGreater(slag[0], 1.2 * gewoon[0])
        self.assertLess(slag[1], 0.01)
        self.assertLess(slag[2], 0.14)
        # old disco: soft and openly mixed, but a crystal-clear kick
        x[2], x[11], x[7] = 1.03, 0.15, 3.0
        self.assertGreater(genre.nature(x, np.full(900, 0.51))[0], 0.8)
        x[11] = 0.27
        self.assertLess(genre.nature(x, np.full(900, 0.51))[0], 0.4)  # steady but sparse pulse: calm pop
        self.assertGreater(genre.groovy(["Disco"], 0.4), 0.7)
        self.assertEqual(genre.groovy(["Disco"], 0.0), 0)
        self.assertEqual(genre.groovy(["synth-pop"], 0.4), 0.4)
        self.assertLess(genre.groovy(["dark pop"], 0.8), 0.5)

    def test_karakter_op_gehoor_groeit_naar_dat_van_het_hele_nummer(self):
        import types
        F = features.Extractor().feed(techno(128, seed=5)[0])
        d = structure.drive_curve(F)
        X, w = genre.parts(F, d)
        heel = genre.nature(np.average(X, axis=0, weights=w), genre.power(F, d))
        oor = genre.Ear()
        self.assertEqual(oor.nature[0], 0)
        for c in range(25, len(F), 25):
            oor.step(types.SimpleNamespace(F=F[max(0, c - 2000):c], born=1, count=c,
                    drive=float(d[min(c // 5, len(d) - 1)]), seen=99))
            self.assertTrue(0 <= oor.nature[0] <= 1 and 0 <= oor.nature[1] <= 1)
        self.assertLess(abs(oor.nature[1] - heel[1]), 0.35)
        oor.step(types.SimpleNamespace(F=F[:200], born=9000, count=9200, drive=0.0, seen=0))
        self.assertEqual(oor.nature, (0.0, 0.4, 0.0))  # new song: start over

    def test_genre_van_onbekende_muziek_snel(self):
        """After a hard song: a calm intro starts as pop, and dance music is recognised within a few seconds."""
        F = features.Extractor().feed(techno(135, seed=3)[0])
        zacht = F.copy()
        zacht[:, 5:9] *= 0.05
        zacht[:, 1:3] *= 0.1

        def hoor(X, sec):
            oor = genre.Ear()
            oor.known(0.95)
            dx = structure.drive_curve(X)
            uit = [genre.heat(
                    oor.step(types.SimpleNamespace(F=X[:c], born=1, count=c,
                    drive=float(dx[min(c // 5, len(dx) - 1)]), seen=99)))
                    for c in range(25, int(sec * 50), 25)]
            return uit
        self.assertLess(max(hoor(zacht, 7)), 0.5)
        hard = next(i for i in range(0, len(F) - 1500, 250) if structure.drive_curve(F[i:i + 1500]).mean() > 0.8)
        u = hoor(F[hard:], 12)
        self.assertGreater(u[-1], 0.6)
        self.assertIsNotNone(genre.Q)
        for x in (np.zeros((150, features.NF)), F[:60], F[:150]):
            self.assertTrue(0 <= genre.quick(x) <= 1)


class Gitaren(unittest.TestCase):
    def test_rock_en_metal_stroben_nooit(self):
        import tuning
        for names in (["post-hardcore", "alternative metal"], ["Hard Rock"], ["nu metal", "rap rock"], ["punk rock"],
                ["grunge"], ["Metalcore"], ["pop rock", "electronic"]):
            for e in np.linspace(0, 1, 11):
                for vim in (0, 0.5, 1):
                    self.assertLess(genre.heat(e, vim, names), tuning.GENTLE, names)

    def test_dansmuziek_blijft_voluit(self):
        for names in (["Hardcore"], ["Hardstyle", "rock"], ["Techno"], ["Drum & Bass"], ["industrial techno"], []):
            self.assertEqual(genre.heat(0.95, 0.5, names), genre.heat(0.95, 0.5), names)
            self.assertGreater(genre.heat(0.95, 0.5, names), 0.9)


