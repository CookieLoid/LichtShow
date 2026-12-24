"""Elke lamp apart aan of uit, wisselen van zone, en een andere app die de lampen overneemt."""
import asyncio
import os
import sys
import tempfile
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app
from hue import Hue


def zone(i, ids):
    return {"id": i, "metadata": {"name": i}, "status": "active",
            "channels": [{"channel_id": k, "position": {"x": k}, "members": [{"service": {"rid": r}}]}
                for k, r in enumerate(ids)]}


class Proc:
    returncode = None

    def kill(self):
        self.returncode = 0

    async def wait(self):
        return 0


class Bridge(Hue):
    """Hue zonder echte bridge: onthoudt wat er gevraagd wordt."""

    def __init__(self):
        super().__init__(dict(user="u", ip="x", area="A"), lambda: None)
        self.log, self.zones, self.slow = [], [zone("A", "abcdef"), zone("B", "abgh")], 0.0

    async def _req(self, method, path, body=None):
        await asyncio.sleep(self.slow)
        if path.endswith("/device"):
            return {"data": [{"metadata": {"name": f"Lamp {r}"}, "services": [{"rid": r}]} for r in "abcdefg"]}, {}
        if method == "PUT":
            self.log.append((path.rsplit("/", 1)[1], body["action"]))
            return {}, {}
        last = path.rsplit("/", 1)[1]
        return {"data": [z for z in self.zones if last in ("entertainment_configuration", z["id"])]}, {}

    async def connect(self):
        self.proc = Proc()


class Zones(unittest.IsolatedAsyncioTestCase):
    async def test_namen(self):
        h = Bridge()
        await h.load()
        self.assertEqual([q["name"] for q in h.lamps], ["Lamp " + r for r in "abcdef"])
        await h.switch("B")
        self.assertEqual([q["name"] for q in h.lamps], ["Lamp a", "Lamp b", "Lamp g", "Light 4"])

    async def test_wisselen_start_nooit_de_oude_zone_opnieuw(self):
        h = Bridge()
        await h.load()
        await h.start()
        h.slow, h.log = 0.05, []

        async def loop():               # wat de server intussen de hele tijd doet
            for _ in range(60):
                await h.start()
                await asyncio.sleep(0.01)
        t = asyncio.create_task(loop())
        await h.switch("B")
        await t
        self.assertEqual(h.log, [("A", "stop"), ("B", "start")])
        self.assertEqual((h.cfg["area"], len(h.channels), h.status), ("B", 4, "streamt"))
        await h.switch("bestaat niet")
        self.assertEqual(h.cfg["area"], "B")

    async def test_andere_app_neemt_over(self):
        h = Bridge()
        await h.load()
        await h.start()
        h.checked = 0
        await h.check()
        self.assertTrue(h.streaming)
        h.zones[0]["status"], h.checked = "inactive", 0
        await h.check()
        self.assertFalse(h.streaming)
        self.assertIn("reconnecting", h.status)
        await h.start()                 # en meteen terug, zonder te wachten
        self.assertEqual(h.status, "streamt")


class Lampen(unittest.TestCase):
    def test_lamp_uit(self):
        with tempfile.TemporaryDirectory() as d:
            app.DATA = d
            c = app.Core()
            c.hue.lamps = [{"id": r, "name": r} for r in "abcdee"]           # de laatste twee zijn een ledstrip
            c.command(dict(cmd="lamp", id="b", on=False), 1)
            c.command(dict(cmd="lamp", id="e", on=False), 1)
            c.command(dict(cmd="lamp", id="onbekend", on=False), 1)
            c.command(dict(cmd="lamp", id=["a"], on=False), 1)
            c.command(dict(cmd="lamp", id="a", on="nee"), 1)
            self.assertEqual([q["on"] for q in c.lamps()], [True, False, True, True, False, False])
            out = np.array([c.render(100 + i / 50, 6) for i in range(100)]).max((0, 2))
            self.assertEqual(list(out > 0), [True, False, True, True, False, False])
            self.assertEqual(app.Core().cfg["hue"]["off"], ["b", "e"])       # blijft bewaard
            self.assertEqual(len(c.state()["hue"]["lamps"]), 6)
            c.command(dict(cmd="lamp", id="all", on=False), 1)
            self.assertEqual(c.render(time.monotonic(), 6).max(), 0)
            c.command(dict(cmd="lamp", id="all", on=True), 1)
            self.assertTrue(all(q["on"] for q in c.lamps()))


class Aantal(unittest.TestCase):
    """De show schikt zich naar het aantal lampen dat aan staat."""

    def speel(self, n, **kw):
        from show import Cue, Show
        from test_moments import S
        sh, out, beat = Show(2), [], 0.5
        for i in range(20 * 50):
            t = i / 50
            out.append(
                    sh.render(Cue(t=t, bpm=120, beat=int(t / beat), phase=t / beat % 1, since_kick=t % beat,
                    **{k: v(t) if callable(v) else v for k, v in kw.items()}),
                    n, S).max(
                    1))
        return np.array(out)[250:]

    def test_rustig_nummer_wordt_niet_druk_met_weinig_lampen(self):
        pop = dict(heat=0.12, zest=1.0, force=0.8, busy=0.5, drive=0.4, club=0.3, section="groove")
        per_lamp = {n: np.abs(np.diff(self.speel(n, **pop), axis=0)).sum() / n for n in (1, 2, 3, 4, 6)}
        self.assertLess(per_lamp[1], 2.6 * per_lamp[6])
        self.assertLess(per_lamp[4], 1.8 * per_lamp[6])
        self.assertGreater(per_lamp[1], 0.5 * per_lamp[6])             # maar ook met een lamp gebeurt er iets

    def test_drumsolo_met_een_lamp_is_geen_strobe(self):
        def drum(t):
            return (int(t / 0.12), t % 0.12, 1.0)
        for n in (1, 2, 6):
            L = self.speel(n, heat=0.1, drive=0.1, club=0.3, section="break", drum=drum)
            for j in range(n):
                op = np.flatnonzero((L[4:, j] - L[:-4, j] > 0.2)[1:] & ~(L[4:, j] - L[:-4, j] > 0.2)[:-1])
                self.assertTrue(len(op) < 2 or np.diff(op).min() > 0.3 * 50, (n, np.diff(op)))


if __name__ == "__main__":
    unittest.main()
