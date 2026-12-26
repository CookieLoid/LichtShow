"""The moving spots (motion.py): where they point, how fast that may go, and how the lamps pulse along in High mode.
"""
import json
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import app
import config
import laser
import motion
from laserist import FIGURES, LONG
from motion import HEADS, PUSH, TOP, Motion, of
from show import Show
from tuning import Cue

PAL = [(0.1, 1, 0.45), (0.15, 0.3, 1), (1, 0.1, 0.6)]


def beat(b):
    P = np.zeros((16, 4))
    P[::4, 0], P[2::4, 1], P[4::8, 2] = 1, 0.7, 0.8
    return P


def song(parts, bpm=128, heat=0.95, name="x"):
    """A song as a list (part, seconds): returns per frame the Cue and the first bar of that part."""
    t0 = 0.0
    for sec, dur in parts:
        for i in range(int(dur * 50)):
            t = t0 + i / 50
            x, first = t * bpm / 60, int(t0 * bpm / 60 / 4)
            build = sec == "build"
            yield Cue(t=50 + t, club=1.0, section=sec, beat=int(x), phase=x % 1, bpm=bpm,
                    level=0.9 if sec != "break" else 0.6, power=0.9 if sec != "break" else 0.5,
                    since_kick=x % 1 * 60 / bpm,
                      since_drop=i / 50 if sec == "drop" else 99.0, to_drop=dur - i / 50 if build else None,
                          progress=i / 50 / dur if build else 0.0, heat=heat, song=name,
                      drive=0.9 if sec != "break" else 0.1, flash=sec != "break", pulse=True, pattern=beat), first
        t0 += dur


WHOLE = (("groove", 32), ("break", 20), ("build", 16), ("drop", 9), ("groove", 40), ("break", 12), ("build", 12),
        ("drop", 9), ("groove", 20))


SHORT = (("groove", 12), ("build", 8), ("drop", 8), ("groove", 12))


def follow(parts, n=HEADS, seed=1, **k):
    m, P, V, names = Motion(n, seed), [], [], []
    for c, first in song(parts, **k):
        m.step(c, first)
        P.append(m.p.copy()), V.append(m.v.copy()), names.append((c.section, m.name))
    return np.array(P), np.array(V), names, m


class Grenzen(unittest.TestCase):
    def test_nooit_sneller_dan_echte_motoren(self):
        """Speed and acceleration stay everywhere within what a real spot can do, also in a fast song and with a
        stuttering server."""
        for bpm in (70, 128, 176, 200):
            for heat in (0.1, 1.0):
                P, V, _, _ = follow(WHOLE, bpm=bpm, heat=heat)
                self.assertTrue(np.isfinite(P).all())
                self.assertTrue((np.abs(V) <= TOP + 1e-6).all(), bpm)
                self.assertLess(np.abs(np.diff(V, axis=0)).max() * 50, PUSH * 1.01, bpm)
                self.assertLess(np.abs(np.diff(P, axis=0)).max() * 50, TOP.max() * 1.01, bpm)
                self.assertTrue(5 < P[:, 1].min() and P[:, 1].max() < 75,
                        "nooit recht naar beneden of voorbij de horizon")
                self.assertLess(np.abs(P[:, 0]).max(), 100)

    def test_sprong_in_het_nummer(self):
        """Another song, a jump or a stutter never gives a jerk."""
        m, r = Motion(8, 2), np.random.RandomState(3)
        t, x, v, p = 10.0, 0.0, m.v.copy(), m.p.copy()
        for i in range(4000):
            dt = float(r.choice((0.0, 0.02, 0.02, 0.05, 0.4)))
            t, x = t + dt, r.uniform(0, 500) if r.rand() < 0.02 else x + dt * 2.2
            m.step(Cue(t=t, beat=int(x), phase=x % 1, bpm=float(r.choice((90, 128, 175))),
                    section=str(r.choice(("groove", "break", "build", "drop", "stil"))) if i % 60 == 0 or i == 0
                    else sec,
                       song="n%d" % (i // 700), since_drop=x % 40), 0)
            sec = (str(r.choice(("groove", "break", "build", "drop", "stil"))) if i % 60 == 59
                    else (sec if i else "groove"))
            step = min(dt, 0.1)
            self.assertTrue((np.abs(m.v - v) <= PUSH * step + 1e-6).all())
            self.assertTrue((np.abs(m.p - p) <= TOP * step + 1e-6).all())
            v, p = m.v.copy(), m.p.copy()

    def test_elk_aantal_spots(self):
        for n in (1, 2, 3, 7, 8, 24, 50):
            P, _, _, m = follow(WHOLE[:4], n=n)
            self.assertTrue(np.isfinite(P).all())
            self.assertEqual(len(m.aim), 2 + 2 * n)
        for n in range(1, 51):
            q = of(n)
            self.assertEqual(len(q), n)
            self.assertTrue(((q >= 0) & (q < HEADS)).all() and (np.diff(q) >= 0).all(), n)


class Zwaaien(unittest.TestCase):
    def test_een_gewone_break_hangt_niet_stil(self):
        """As long as music sounds, the spots keep sweeping slowly; only real silence parks them."""
        for level, stil in ((0.35, False), (0.02, True)):
            sh, still, best = Show(3), 0, 0
            for i in range(50 * 60):
                t = i / 50
                sh.render(Cue(t=t, song="x", section="break", beat=int(t * 2), phase=t * 2 % 1, bpm=120, heat=1.0,
                        club=1.0, level=level, power=0.05, drive=0.0),
                        6, {**config.DEFAULTS, "running": True})
                still = still + 1 if np.abs(sh.motion.v).max() < 1 else 0
                best = max(best, still)
            self.assertEqual(best > 50 * 20, stil)


class Vlot(unittest.TestCase):
    def test_buiten_dansmuziek_zwaaien_ze_hoorbaar_mee(self):
        """In an ordinary pop song a wave lasts a few seconds, however the tempo is counted; in a breakdown it stays
        slow."""
        def gang(heat, bpm, level=0.6, power=0.6):
            sh, v = Show(3), []
            for i in range(50 * 60):
                t = i / 50
                b = t * bpm / 60
                sh.render(Cue(t=t, song="x", section="groove" if heat < 0.5 else "break", beat=int(b), phase=b % 1,
                        bpm=bpm, heat=heat, club=heat, level=level, power=power, drive=0.4),
                        6, {**config.DEFAULTS, "running": True})
                v.append(np.hypot(*sh.motion.v).mean())
            return float(np.mean(v[500:]))
        traag, pop = gang(1.0, 128), [gang(0.3, q) for q in (70, 94, 140, 188)]
        self.assertGreater(min(pop), 5)
        self.assertLess(max(pop), 25)
        self.assertLess(max(pop) / min(pop), 2.2)
        self.assertLess(gang(0.1, 90, 0.2, 0.05), 0.75 * float(np.mean(pop)))
        self.assertLess(traag, min(pop))


class Verloop(unittest.TestCase):
    def test_zelfde_zaad_zelfde_beweging(self):
        a, b = follow(WHOLE)[0], follow(WHOLE)[0]
        self.assertTrue(np.array_equal(a, b))
        self.assertGreater(np.abs(a - follow(WHOLE, name="ander nummer")[0]).max(), 5)

    def test_een_figuur_duurt_een_zin(self):
        """In a groove a figure stays a whole phrase of 16 beats, and the same one never comes twice in a row."""
        _, _, names, _ = follow((("groove", 90),))
        N = [q[1] for q in names]
        at = [i for i in range(1, len(N)) if N[i] != N[i - 1]]
        gaps = np.diff(at) / 50 * 128 / 60
        self.assertGreater(len(at), 8)
        self.assertGreater(gaps.min(), 14)
        self.assertGreaterEqual(len(set(N)), 5, "afwisseling")

    def test_nooit_twee_keer_dezelfde_soort(self):
        """After swaying comes something else: turning, snapping, sweeping, lifting, pointing, a fan or holding."""
        for name in "abc":
            _, _, names, _ = follow((("groove", 90),), name=name)
            N = [q[1] for i, q in enumerate(names) if i == 0 or names[i - 1][1] != q[1]]
            kinds = [motion.KIND[q] for q in N if q in motion.KIND]
            self.assertTrue(all(a != b for a, b in zip(kinds, kinds[1:])), kinds)
            self.assertGreaterEqual(len(set(kinds)), 5, kinds)

    def test_opbouw_komt_samen_en_staat_dan_stil(self):
        P, V, _, m = follow((("groove", 16), ("build", 16)))
        # where each beam hits the floor, calculated from its spot
        side = np.sin(np.radians(P[:, 0])) * np.tan(np.radians(P[:, 1]))
        spread = np.ptp(motion.WIDE * m.u + side, axis=1)
        i = int((32 - 3 * 60 / 128 * 1) * 50)
        self.assertLess(spread[i], 0.4 * spread[17 * 50], "alles wijst naar de dj")
        self.assertLess(np.abs(V[i:i + 40]).max(), 12, "de laatste tellen staat het stil")

    def test_drop_klapt_open(self):
        P, _, names, m = follow((("build", 16), ("drop", 9)))
        self.assertIn("ready", {q[1] for q in names[:800]}, "in het donker al klaar voor de drop")
        self.assertEqual(names[830][1], "open")
        self.assertGreater(P[800 + 60, 1].min(), P[798, 1].mean() + 10, "van laag naar over het publiek")
        self.assertLess(np.ptp(P[800 + 90:800 + 170], axis=0).max(), 2, "en dan blijven hangen")

    def test_rustig_is_traag(self):
        for heat in (0.1, 0.45):
            _, V, _, _ = follow(WHOLE, heat=heat)
            self.assertLess(np.abs(V).max(), 60, heat)
            self.assertLess(np.median(np.abs(V)), 12, heat)
        _, V, _, _ = follow((("break", 30),))
        self.assertLess(np.abs(V[200:]).max(), 25)

    def test_stil_hangt_geparkeerd(self):
        _, V, names, _ = follow((("groove", 10), ("stil", 10)))
        self.assertEqual(names[-1][1], "park")
        self.assertLess(np.abs(V[-100:]).max(), 0.5)


class Pagina(unittest.TestCase):
    def test_kort_en_leesbaar(self):
        d = app.Demo()
        for _ in range(200):
            d.frames(dict(config.DEFAULTS, running=True))
            self.assertEqual(len(d.aim), 2 + 2 * HEADS)
            self.assertTrue(all(isinstance(q, int) for q in d.aim))
            self.assertLess(len(json.dumps(d.aim)), 130)

    def test_wanneer_niets_beweegt(self):
        c = app.Core.__new__(app.Core)
        for focus, motion_, moving, want in ((False, "full", True, True), (False, "gentle", True, True),
                (False, "still", True, False), (False, "full", False, False), (True, "full", True, False)):
            c.s = dict(config.DEFAULTS, focus=focus, stage=dict(config.STAGE, motion=motion_, moving=moving))
            self.assertEqual(c.moving(), want)


class Laserstralen(unittest.TestCase):
    def speel(self, kind, bpm, sec):
        L = laser.Lasers()
        L.choose = lambda c, x, f: (kind, 1.0, 0.9, 1)
        for i in range(600):
            x = 64 + i / 50 * bpm / 60
            L.step(Cue(t=i / 50, beat=int(x), phase=x % 1, bpm=bpm, section=sec,
                    progress=i / 600 if sec == "build" else 0.0, since_kick=x % 1 * 60 / bpm, song="x", heat=1.0,
                    pattern=beat),
                    np.eye(3), 0)
            yield L, L.shine * L.level > 0.03

    def test_waaier_en_glijden(self):
        """No fan wider than 60 degrees, no lit beam faster than 45 degrees per second, and never two rows of wide
        fans mixed together."""
        for kind in FIGURES:
            for bpm, sec in ((130, "build"), (175, "groove")):
                old = None
                for L, lit in self.speel(kind, bpm, sec):
                    self.assertLessEqual(np.degrees(3 * L.spread.max()), 60.5, kind)
                    if old is not None:
                        both = lit & old[2]
                        v = np.degrees(np.hypot(L.aim - old[0], L.tilt - old[1]) * 1.3)[both] * 50
                        self.assertLess(v.max(initial=0), 45.5, kind)
                    if not L.round:
                        wide = [(lit & (laser.TOP == r) & (L.spread > 0.14)).any() for r in (0, 1)]
                        self.assertFalse(all(wide), kind)
                    old = L.aim.copy(), L.tilt.copy(), lit

    def test_ademt_in_de_groove(self):
        """However much a long groove asks for it: after at most one and a half phrases the lasers go quiet again."""
        on = []
        sh, S = Show(3), dict(config.DEFAULTS, intensity=1.3)
        riff = np.zeros((16, 4))
        riff[::4, 0], riff[[0, 3, 6, 8, 11, 14], 2] = 1, 1
        for c, _ in song((("groove", 100),)):
            c.pattern = lambda b: riff
            sh.render(c, 6, S, PAL, None)
            on.append(bool(sh.beam) and sh.beam[0] > 8)
        runs = [len(q) / 50 * 128 / 60 for q in "".join(".#"[q] for q in on).split(".") if q]
        self.assertGreater(len(runs), 2)
        self.assertLess(max(runs), 26)
        self.assertLess(np.mean(on), 0.6)

    def test_ook_elders_nooit_eindeloos(self):
        m, x, run, best = laser.Lasers().mind, 0.0, 0.0, 0.0
        m._decide = lambda cue, x, at: ("sky", 0.5, 0.0, 0)
        m.song, m.block = "x", ("break", "break", 0)
        for i in range(12000):
            x = i / 50 * 2.1
            run = (run + 2.1 / 50 if m.decide(Cue(t=i / 50, section="break", song="x", bpm=126, heat=0.9), x, 0)
                    else 0.0)
            best = max(best, run)
        self.assertLess(best, LONG["break"] + 9)


def lamps(intensity, n=6, heat=0.95, seed=3, swap=None, parts=SHORT, **s):
    """The lamps over a whole song. `swap` replaces Show.moved, to see what the movement itself does."""
    sh, out, S = Show(seed), [], dict(config.DEFAULTS, intensity=intensity, **s)
    if swap:
        sh.moved, sh.steer = swap, lambda lamps, n, t: lamps
    for c, _ in song(parts, heat=heat):
        out.append(sh.render(c, n, S, PAL, None))
    return np.array(out), sh


class Verschil(unittest.TestCase):
    def test_elke_beweging_is_groot_en_anders(self):
        """Seen from the hall every figure of a groove moves the beams far enough, and no two draw the same."""
        seen = {}
        for f in motion.FIT["groove"]:
            if f == "rest":
                continue
            m, out = Motion(HEADS, 3), []
            m.pick, m.part, m.apart = (lambda *a, f=f: f), (lambda c: "groove"), (lambda c: 0.0)
            for c, _ in song((("groove", 16),)):
                m.step(c, 0)
                pan, tilt = np.radians(m.p)
                out.append(np.degrees(np.arctan2(np.sin(pan) * np.sin(tilt), np.cos(tilt))))
            seen[f] = np.array(out[200:])
            self.assertGreater(np.ptp(seen[f], 0).max(), 30, f)
        names = list(seen)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                self.assertGreater(np.abs(seen[a] - seen[b]).mean(), 8, (a, b))


class Lampen(unittest.TestCase):
    ZONDER = staticmethod(lambda cue, n, pal, out, gentle, room: out)

    def test_tot_en_met_default_verandert_niets(self):
        for v, heat in ((0.4, 0.95), (1.0, 0.3), (1.0, 0.95)):
            self.assertTrue(np.array_equal(lamps(v, heat=heat)[0], lamps(v, heat=heat, swap=self.ZONDER)[0]), v)

    def test_high_pulst_mee(self):
        a, b = lamps(1.3)[0].max(2), lamps(1.3, swap=self.ZONDER)[0].max(2)
        self.assertGreater(np.abs(a - b).mean(), 0.01)
        mid = np.abs(lamps(1.15)[0].max(2) - lamps(1.15, swap=self.ZONDER)[0].max(2)).mean()
        self.assertGreater(mid, 0.001, "vanaf net boven Default schuift het in")

    def test_puls_valt_op_de_tel(self):
        sh, S, ph = Show(3), dict(config.DEFAULTS, intensity=1.3), []
        for c, _ in song(WHOLE):
            sh.render(c, 6, S, PAL, None)
            ph += [c.phase * 2 % 1] * int((sh.pulse_at == c.t).sum())
        self.assertGreater(len(ph), 10)
        self.assertLess(max(min(p, 1 - p) for p in ph), 0.2)

    def test_nooit_allemaal_samen(self):
        """The hit of the drop may hit the whole room, but the movement creates no new moments anywhere where
        everything jumps up together."""
        def together(v):
            return int((v[1:] - v[:-1] > 0.35).all(1).sum())
        self.assertEqual(together(lamps(1.3, 2)[0].max(2)), 0, "twee lampen nooit")
        for n in (3, 6, 50):
            self.assertLessEqual(together(lamps(1.3, n)[0].max(2)),
                    together(lamps(1.3, n, swap=self.ZONDER)[0].max(2)), n)

    def test_een_lamp_flitst_niet_te_snel(self):
        for n in (1, 2, 6, 50):
            v = lamps(1.3, n)[0].max(2)
            up = v[1:] - v[:-1] > 0.25
            up[1:] &= ~up[:-1]
            self.assertLessEqual(max(up[i:i + 50].sum(0).max() for i in range(0, len(up) - 50, 10)), 5, n)

    def test_rustige_muziek_flitst_nooit(self):
        for n in (1, 6, 50):
            v = lamps(1.3, n, heat=0.3)[0].max(2)
            self.assertLess(np.abs(np.diff(v, axis=0)).max(), 0.12, n)

    def test_donker_blijft_donker(self):
        """Silence in a build-up, a fake drop and the last beat before the drop: the movement adds nothing."""
        sh, S = Show(3), dict(config.DEFAULTS, intensity=1.3)
        for i, (c, _) in enumerate(song((("groove", 10), ("build", 12)))):
            c.dark = i > 900
            v = sh.render(c, 6, S, PAL, None).max()
        self.assertLess(v, 0.02)

    def test_helderheid_en_focus(self):
        v = lamps(1.3, bright=[0.0, 0.5])[0]
        self.assertLessEqual(v.max(), 0.501)
        a, b = lamps(1.3, focus=True)[0], lamps(1.3, focus=True, swap=self.ZONDER)[0]
        self.assertTrue(np.array_equal(a, b), "Focus voelt de spots niet")


if __name__ == "__main__":
    unittest.main()
