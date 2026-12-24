"""Lasers (only at High), the lamps that join in, and the images from the lyrics."""
import json
import os
import re
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import structure
import config
import hearing
import laser
import lyrics
from laserist import CALM, FIGURES, FIT, SOFT
from show import Show
from tuning import Cue

PAL = np.array([(0.1, 1, 0.45), (0.15, 0.3, 1), (1, 0.1, 0.6)])


def beat(kind="four"):
    P = np.zeros((16, 4))
    P[::4, 0] = 1
    P[2::4, 1] = 0.7
    if kind == "riff":
        P[[0, 3, 6, 8, 11, 14], 2] = 1
    return P


def run(sec="drop", secs=8.0, n=6, intensity=1.3, bpm=130, heat=0.95, start=0.0, drop=None, pattern="four", **over):
    """Plays a part: (lamps (t, n), laser frames, show)."""
    s, sh, L, B = dict(config.DEFAULTS, intensity=intensity), Show(1), [], []
    s.update(over.pop("settings", {}))
    for i in range(int(secs * 50)):
        t = i / 50
        x = (start + t) * bpm / 60
        c = Cue(t=100 + t, club=1.0, section=sec, beat=int(x), phase=x % 1, bpm=bpm, level=0.9,
                since_kick=(x % 1) * 60 / bpm, since_drop=t if sec == "drop" else 99.0,
                to_drop=drop - t if drop else None, progress=min(1.0, t / drop) if drop else 0.0, heat=heat,
                    song="x", look=1, inpart=int(x) // 4, pattern=lambda b: beat(pattern),
                    **dict(dict(flash=sec != "break", drive=0.9, pulse=True), **over))
        L.append(np.asarray(sh.render(c, n, s, [tuple(p) for p in PAL], None)).max(1))
        B.append(sh.beam)
    return np.array(L), B, sh


class Wanneer(unittest.TestCase):
    def test_enkel_bij_high(self):
        self.assertTrue(any(run("build", 5, drop=8.0, intensity=1.3)[1]))
        for v in (0.1, 0.4, 1.0):
            self.assertFalse(any(run("build", 5, drop=8.0, intensity=v)[1]), v)
        self.assertFalse(any(run("build", 5, drop=8.0, settings={"lasers": False})[1]))
        self.assertFalse(any(run("build", 5, drop=8.0, settings={"strobe": False})[1]),
                "wie geen flitsen wil, krijgt ook geen lasers")

    def test_zwart_vlak_voor_de_drop(self):
        _, B, _ = run("build", 8, drop=8.0)
        self.assertTrue(any(B[100:300]))
        self.assertFalse(any(B[-12:]), "de laatste halve tel is alles uit")

    def aan(self, *q, **k):
        return np.array([b is not None and b[0] > 15 for b in run(*q, **k)[1]])

    def test_de_drop_is_eerst_voor_de_lampen(self):
        for p in ("four", "riff"):
            self.assertFalse(self.aan("drop", 3.4, pattern=p).any(),
                    "de eerste acht tellen zijn nooit voor de lasers")
        self.assertFalse(self.aan("drop", 16).any(), "een gewone drop vraagt niet om lasers")
        self.assertTrue(self.aan("drop", 16, pattern="riff").any(), "een drop met een duidelijk loopje wel")

    def test_een_groove_moet_erom_vragen(self):
        self.assertFalse(self.aan("groove", 40).any(), "enkel een kick is geen reden")
        r = self.aan("groove", 120, pattern="riff")
        self.assertFalse(r[:170].any(), "ook dan komen ze pas na twee maten")
        self.assertTrue(0.25 < r.mean() < 0.7, "vaak genoeg, maar nooit de hele tijd: %.2f" % r.mean())

    def test_zwevend_stuk_krijgt_brede_zachte_waaiers(self):
        _, B, sh = run("break", 20, wall=0.9, bloom=0.8, pulse=False, drive=0.1)
        self.assertEqual(sh.laser.mind.last[0], "sky", "eerst de brede waaiers")
        self.assertIn(sh.laser.kind, CALM)
        self.assertFalse(any(B[:85]), "eerst een maat rust")
        self.assertTrue(all(b is None or b[1] == 0 and b[0] < 75 for b in B), "zacht, en de lampen houden de leiding")
        self.assertFalse(self.aan("break", 20, pulse=False, drive=0.1).any(), "een leeg stuk blijft leeg")

    def test_lange_opbouw_wisselt_af(self):
        namen = set()
        for x in (0, 1, 2):
            sh = Show(1)
            m = sh.laser.mind
            for i in range(0, 60 * 50, 5):
                c = Cue(t=i / 50, beat=int(i / 50 * 13 / 6), phase=i / 50 * 13 / 6 % 1, bpm=130, section="build",
                        progress=i / 3000, to_drop=60 - i / 50, song="y%d" % x,
                        pattern=lambda b: beat("riff" if b % 8 < 4 else "four"))
                q = m.decide(c, c.beat + c.phase, 0)
                if q:
                    namen.add(q[0])
        self.assertGreaterEqual(len(namen), 5, namen)

    def test_rustige_muziek_blijft_rustig(self):
        _, B, sh = run("groove", 10, heat=0.2, force=0.9)
        self.assertTrue(all(b is None or b[1] == 0 for b in B), "de lasers leiden de lampen niet")
        self.assertIn(sh.laser.kind, ("sky", "wall"))


class Beweging(unittest.TestCase):
    def hoek(self, pattern, bpm):
        L, out = laser.Lasers(), []
        for i in range(400):
            x = i / 50 * bpm / 60
            c = Cue(t=i / 50, beat=int(x), phase=x % 1, bpm=bpm, song="x", pattern=lambda b: beat(pattern))
            out.append(L.swing(c, x)[0])
        return np.array(out)

    def test_een_keer_heen_en_weer_per_tel(self):
        h = self.hoek("four", 130)
        self.assertGreater(h.max(), 0.95)
        self.assertLess(h.min(), -0.95)
        draai = np.flatnonzero(np.diff(np.sign(np.diff(h))) != 0)
        self.assertAlmostEqual(len(draai) / 8, 2 * 130 / 60, delta=0.4)

    def test_snel_nummer_halveert(self):
        d = lambda b: np.count_nonzero(np.diff(np.sign(self.hoek("four", b)))) / 8 / (b / 60)
        self.assertAlmostEqual(d(130), 2 * d(175), delta=0.3)

    def test_volgt_de_melodie(self):
        n = laser.notes(beat("riff"), 130)
        self.assertEqual(n, [0, 3, 6, 8, 11, 14])
        self.assertEqual(laser.notes(beat("four"), 130), list(range(0, 16, 2)))

    def test_elk_beeld_is_volledig_en_eindig(self):
        for sec in ("drop", "groove", "break", "build"):
            for b in run(sec, 20, drop=21 if sec == "build" else None, pattern="riff")[1]:
                if b:
                    self.assertEqual(len(b), 13 + 4 * laser.N)
                    self.assertTrue(all(isinstance(v, int) for v in b))
                    json.dumps(b)

    def test_stilte_in_de_opbouw_is_alles_uit(self):
        """Standing wish: if the music really goes silent for a moment in a build-up, all lamps and lasers go out."""
        L, B, _ = run("build", 3, drop=3.5, dark=True)
        self.assertFalse(any(B))
        self.assertLess(L[40:].max(), 0.05)


class ValseDrop(unittest.TestCase):
    def na(self, drive):
        """Two seconds after a drop that came out of a build-up: what is it now?"""
        lv = hearing.Live()
        lv.F = np.zeros((600, 21), np.float32)
        lv.section, lv.last_drop, lv.mild_t, lv.calm_t = "drop", 98.0, 98.8 if drive < 0.45 else None, 99.0
        lv.period, lv.style = 23.0, 0.9  # 130 bpm, club music
        lv.back = dict(section="build", low_since=80.0, tension=0.7)
        lv._drive = lambda k, t: setattr(lv, "drive", drive)
        lv._kicking = lambda k, t: drive > 0.5
        lv._tension = lambda k, t: None
        lv._sections(599, 100.0)
        return lv

    def test_beat_valt_meteen_weer_weg(self):
        """A spike in the middle of the build-up is not a drop: the build-up carries on with the tension that was
        already there."""
        lv = self.na(0.0)
        self.assertNotEqual(lv.section, "drop")
        self.assertEqual(lv.tension, 0.7)

    def test_echte_drop_blijft(self):
        self.assertEqual(self.na(1.0).section, "drop")


class Echt(unittest.TestCase):
    """Standing wish: it need not be realistic, but every beam must be possible in real life."""
    def speel(self, kind, bpm, secs=10, sec="groove"):
        """One figure alone: after each frame the laser itself."""
        L = laser.Lasers()
        L.choose = lambda c, x, f: (kind, 1.0, 0.9, 1)
        for i in range(int(secs * 50)):
            x = 64 + i / 50 * bpm / 60
            c = Cue(t=i / 50, beat=int(x), phase=x % 1, bpm=bpm, section=sec, since_kick=x % 1 * 60 / bpm, song="x",
                    heat=1.0, pattern=lambda b: beat("riff"))
            yield x, L, L.step(c, np.eye(3), 0)

    def test_stralen_glijden_traag(self):
        """A laser changes direction slowly, also at the edge of its fan. Only what is dark at that moment may jump.
        """
        for kind in FIGURES:
            for bpm in (100, 130, 175):
                old, fast, edge = None, [], []
                for i, (x, L, _) in enumerate(self.speel(kind, bpm, 16)):
                    now = np.array([L.aim * 1.3, L.tilt * 1.3, L.aim * 1.3 - L.spread * 1.5, L.aim * 1.3 + L.spread * 1.5])
                    lit = L.shine > 0.05
                    if old is not None and i > 10:
                        v = np.abs(now - old)[:, lit] * 50 if lit.any() else np.zeros((4, 1))
                        fast.append(v[:2].max())
                        edge.append(v[2:].max())
                    old = now
                self.assertLess(max(fast), 2.6, f"{kind} {bpm}")  # radians per second
                self.assertLess(max(edge), 3.6, f"{kind} {bpm}")
                self.assertLess(np.median(fast), 0.6, f"{kind} {bpm}")

    def test_hoeken_die_een_scanner_kan(self):
        """No fan wider than a wide scanner can manage, no beam past the horizon or backwards, and every laser within
        its limits."""
        for kind in list(FIGURES) + ["burst"]:
            for sec in ("groove", "build"):
                seen = np.zeros(laser.N, bool)
                for x, L, z in self.speel(kind, 130, 16, sec):
                    if z is None:
                        continue
                    wide, lit = 1.5 * L.spread, L.shine > 0.03
                    self.assertTrue(np.isfinite([L.aim, L.spread, L.shine, L.tilt]).all(), kind)
                    self.assertTrue((L.spread >= 0).all() and wide.max() <= 1.0, kind)
                    self.assertLess((np.abs(1.3 * L.aim) + wide).max(), 1.4, kind)
                    self.assertTrue(((L.tilt >= 0) & (1.3 * L.tilt + L.round * wide < 1.55)).all(), kind)
                    self.assertTrue(1 <= L.lines <= 32, kind)
                    seen |= lit
                self.assertTrue(seen.any(), kind)

    def test_figuren_verschillen(self):
        """No two figures give the same image."""
        beeld = {k: np.array(
                [np.r_[L.aim * L.shine, L.spread * L.shine, L.tilt * L.shine, L.shine, L.lines / 10, L.round, L.sheet]
                for _, L, _ in self.speel(k, 130, 8)][5::20])
                for k in FIGURES}
        for i, a in enumerate(FIGURES):
            for b in list(FIGURES)[i + 1:]:
                self.assertGreater(np.abs(beeld[a] - beeld[b]).mean(), 0.04, f"{a} {b}")

    def test_wissel_gebeurt_in_het_donker(self):
        """A next figure never starts with beams that visibly jump: between two figures there is a dark frame."""
        for sec in ("groove", "break"):
            L, old, wissels = laser.Lasers(), None, 0
            names = list(FIGURES)
            L.choose = lambda c, x, f: (names[int(x // 16) % len(names)], 1.0, 0.5, int(x // 16))
            for i in range(50 * 60):
                x = i / 50 * 130 / 60
                z = L.step(Cue(t=i / 50, beat=int(x), phase=x % 1, bpm=130, section=sec, song="x", heat=1.0,
                        pattern=lambda b: beat("riff")),
                        np.eye(3), 0)
                now = (L.kind, L.aim.copy(), L.shine * (z[0] / 100 if z else 0))
                if old and now[0] != old[0]:
                    wissels += 1
                    self.assertLess(old[2].max(), 0.05, f"{old[0]} -> {now[0]}")
                old = now
            self.assertGreater(wissels, 6)

    def test_een_figuur_duurt_een_muzikale_zin(self):
        for sec, k in (("groove", dict(pattern="riff")), ("build", dict(drop=62.0)),
                ("break", dict(wall=0.9, bloom=0.8, pulse=False, drive=0.1)), ("drop", dict(pattern="riff"))):
            for hit in (None, (3, 0.1, 1.0, 0.1, 4)):
                m, was, n, last = laser.Laserist(), None, 0, 0.0
                over = {q: v for q, v in k.items() if q not in ("pattern", "drop")}
                for i in range(0, 60 * 50, 5):
                    t, x = i / 50, i / 50 * 13 / 6
                    c = Cue(
                            **dict(dict(t=t, beat=int(x), phase=x % 1, bpm=130, section=sec, since_drop=t,
                            to_drop=62 - t if sec == "build" else None, progress=t / 62 if sec == "build" else 0.0,
                                        song="z", hit=hit, pattern=lambda b: beat(k.get("pattern", "four"))), **over))
                    q = m.decide(c, x, 0)
                    if q and was and q[0] != was:
                        n += 1
                        self.assertGreater(x - last, 7.5 if q[0] == "wall" else 14.5, f"{sec}: {was} -> {q[0]}")
                    if q and q[0] != was:
                        last = x
                    was = q[0] if q else was
                self.assertGreater(n, 0, sec)

    def test_elke_figuur_komt_aan_bod(self):
        """Over many songs the laser operator uses everything he can, and every figure can be drawn."""
        self.assertEqual(set(FIGURES), {k for v in FIT.values() for k in v})
        self.assertTrue(set(SOFT) | set(CALM) <= set(FIGURES))
        for k in FIGURES:
            self.assertTrue(hasattr(laser.Lasers, "f_" + k), k)
        got, m = set(), laser.Laserist()
        for i in range(400):
            r = np.random.RandomState(i)
            m.reset("n%d" % i)
            q = dict(zip(("riff", "flow", "air", "roll", "punch", "lift"), r.rand(6)))
            sec = ("build", "break", "groove", "drop")[i % 4]
            for n in range(3):
                got.add(m.take(m.figure(Cue(song="n%d" % i, section=sec), sec, q, n), 16 * n, n))
        self.assertEqual(got, set(FIGURES))

    def test_vloer_of_truss(self):
        """The two rows do not cross each other all the time: they only burn together at the end of a build-up."""
        _, B, _ = run("groove", 60, pattern="riff")
        both = [any(b[33:38]) and any(b[38:43]) for b in B if b and b[0] > 15 and b[2] != 18 and b[3] == 0]
        self.assertLess(np.mean(both), 0.05)


class Lampen(unittest.TestCase):
    def test_lampen_volgen_elke_figuur(self):
        """For every figure and every number of lamps: never all together, every lamp takes part, and no lamp flashes
        too fast."""
        for kind in FIGURES:
            many = (1, 2, 3, 4, 6, 12, 50)
            rows = [[L.light(n).max(1) for n in many] for _, L, z in Echt().speel(kind, 130, 30) if z]
            for q, n in enumerate(many):
                b = np.array([r[q] for r in rows])
                self.assertTrue(np.isfinite(b).all() and b.min() >= 0 and b.max() <= 1.001, kind)
                self.assertGreater(b.max(0).min(), 0.4, f"{kind} {n}")
                if n > 1:
                    self.assertLess((b > 0.5).all(1).mean(), 0.12 if n == 2 else 0.03, f"{kind} {n}")
                up = b[2:] - b[:-2] > 0.25
                up &= ~np.vstack([np.zeros((1, n), bool), up[:-1]])
                self.assertLessEqual(max(up[i:i + 50].sum(0).max() for i in range(0, len(up) - 50, 10)), 6,
                        f"{kind} {n}")

    def test_nooit_allemaal_samen(self):
        for n in (2, 3, 4, 6, 10, 20):
            L, B, _ = run("groove", 24, n=n, pattern="riff")
            lead = np.array([b is not None and b[1] > 40 for b in B])
            self.assertTrue(lead.any())
            self.assertLess((L[lead] > 0.5).all(1).mean(), 0.12 if n == 2 else 0.03, n)

    def test_elke_lamp_doet_mee(self):
        for n in (1, 3, 6, 12):
            L, B, _ = run("groove", 44, n=n, pattern="riff")
            lead = np.array([b is not None and b[1] > 40 for b in B])
            self.assertTrue((L[lead].max(0) > 0.5).all(), n)

    def test_een_lamp_flitst_niet_te_snel(self):
        for bpm in (130, 175):
            L, _, _ = run("groove", 24, bpm=bpm, pattern="riff")
            u = L[2:] - L[:-2] > 0.25
            u &= ~np.vstack([np.zeros((1, 6), bool), u[:-1]])
            self.assertLessEqual(max(u[i:i + 50].sum(0).max() for i in range(0, len(u) - 50, 5)), 6)


class Opbouw(unittest.TestCase):
    def test_klim_met_adem(self):
        """Twenty seconds of climbing, six seconds of holding back, then the drop: the climb is the build-up, not
        only the last part."""
        per, d = 0.375, 60.0
        raw = np.r_[np.full(340, 0.3), np.linspace(0.3, 0.75, 200), np.full(60, 0.45)].astype(np.float32)
        rate = np.r_[np.full(340, 6.0), np.linspace(6, 12, 200), np.full(60, 6.0)]
        got = structure.surge(raw, rate, np.full(600, 0.5), d, 600, 60 - 64 * per, per)
        self.assertIsNotNone(got)
        self.assertGreater(got[0] * per, 18)
        self.assertGreaterEqual(got[1], d - 32 * per - 0.01)
        self.assertIsNone(structure.surge(raw, rate, np.full(600, 0.2), d, 600, 60 - 64 * per, per),
                "een stil stuk is geen opbouw")
        self.assertIsNone(structure.surge(raw, np.full(600, 8.0), np.full(600, 0.5), d, 600, 60 - 64 * per, per),
                "enkel luider ook niet")

    def test_eerste_flitsen_zijn_zacht(self):
        L, _, _ = run("build", 12, drop=12.5, intensity=1.0, run=1.0)
        self.assertLess(L[:60].max(), 0.75)
        self.assertGreater(L[-150:-30].max(), 0.8)


class Tekst(unittest.TestCase):
    ZIN = "[00:10.00] we walked beside a waterfall that night\n[00:14.00] nothing here\n[00:20.00] and the rain came down\n[00:40.00] my heart is slow\n[01:30.00] under a million stars in the sky"

    def test_titels_in_vijf_talen(self):
        for t, p in (("Waterfalls", "waterfall"), ("A Sky Full of Stars", "stars"),
                ("Als de sterren stralen", "stars"), ("Feuer frei!", "fire"), ("Sous la pluie", "rain"),
                ("Mariposa", "butterflies"), ("Clocks - Remastered 2011", "clock"),
                ("Als Een Leeuw In Een Kooi", "lion"), ("Ta fête", "party"), ("Demons", "skull"),
                ("99 Luftballons", "balloons"), ("Wolves", "wolf")):
            self.assertEqual(lyrics.title(t), p, t)
        for t in ("Yellow", "Sunday", "Reign", "Trainer", "Boom", "Breakaway", "Starboy", ""):
            self.assertEqual(lyrics.title(t), "", t)

    def test_beelden_op_het_juiste_moment(self):
        c = lyrics.cues(self.ZIN)
        self.assertEqual([p for _, p in c], ["waterfall", "stars"],
                "een hart dat maar een keer valt telt niet, en beelden volgen elkaar niet te snel op")
        self.assertTrue(10 <= c[0][0] < 14)

    def test_bewaart_nooit_tekst(self):
        with tempfile.TemporaryDirectory() as d:
            q = lyrics.Lyrics(d + "/l.json")
            q.songs[q.key("Band", "Tune")] = lyrics.cues(self.ZIN)
            q.save()
            self.assertNotRegex(open(d + "/l.json").read(), "walked|night|million")
            self.assertEqual(lyrics.Lyrics(d + "/l.json").songs, q.songs)
            c = Cue(t=0, section="groove")
            self.assertEqual(q.at("Band", "Tune", 13.0, c, True), "waterfall")
            self.assertEqual(q.at("Band", "Tune", 60.0, c, True), "")
            self.assertEqual(q.at("Band", "Tune", 13.0, c, False), "",
                    "staat het opzoeken uit, dan telt enkel de titel")

    def test_kiest_de_tekst_met_de_juiste_duur(self):
        rows = [{"duration": 100, "syncedLyrics": "a"}, {"duration": 201.5, "syncedLyrics": "b"},
                {"duration": 200, "syncedLyrics": None}]
        self.assertEqual(lyrics.Lyrics.pick(200, rows), "b")
        self.assertEqual(lyrics.Lyrics.pick(300, rows), "")

    def test_elk_beeld_bestaat_op_de_pagina(self):
        js = open(os.path.join(os.path.dirname(__file__), "..", "server", "static", "pics.js"),
                encoding="utf8").read()
        self.assertEqual(set(re.findall(r"^  (\w+)\(g, w, h, t\)", js, re.M)), set(lyrics.WORDS))


if __name__ == "__main__":
    unittest.main()
