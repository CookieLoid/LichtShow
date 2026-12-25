"""Hue with an imitated bridge (real DTLS via openssl), learning songs and the server itself."""
import asyncio
import io
import json
import os
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import unittest

import aiohttp
import numpy as np
from aiohttp import web
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRV = os.path.join(HERE, "..", "server")
sys.path[:0] = [SRV, HERE]
import analysis
import features
from hue import Hue, HueError
from library import HEARD, Learner, Library, wave
from spotify import art_palette
from synth import SR, techno
import app
import config

# The native Windows build of "openssl s_server" does not answer DTLS; the Git Bash version does.
GIT = r"C:\Program Files\Git\usr\bin\openssl.exe"
SSL_SERVER = GIT if os.path.exists(GIT) else "openssl"
AREA = "12345678-1234-1234-1234-123456789abc"
PSK = "00112233445566778899aabbccddeeff"


def cert(folder):
    c, k = os.path.join(folder, "c.pem"), os.path.join(folder, "k.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=test", "-keyout", k,
            "-out", c],
                   check=True, capture_output=True)
    x = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    x.load_cert_chain(c, k)
    return x


class HueTest(unittest.IsolatedAsyncioTestCase):
    async def test_bridge(self):
        acts, pressed = [], [False]

        async def pair(r):
            if not pressed[0]:
                return web.json_response([{"error": {"type": 101, "description": "link button not pressed"}}])
            return web.json_response([{"success": {"username": "gebruiker", "clientkey": PSK}}])

        async def auth(r):
            return web.Response(text="{}", headers={"hue-application-id": "app-id"})

        async def conf(r):
            ch = [{"channel_id": i, "position": {"x": x, "y": 0, "z": 0}} for i, x in ((0, .5), (1, -.5), (2, 0))]
            return web.json_response({"data": [{"id": AREA, "metadata": {"name": "Woonkamer"}, "channels": ch}]})

        async def act(r):
            acts.append((await r.json())["action"])
            return web.json_response({"data": []})
        app = web.Application()
        base = "/clip/v2/resource/entertainment_configuration"
        app.add_routes([web.post("/api", pair), web.get("/auth/v1", auth), web.get(base, conf),
                web.put(base + "/{i}", act)])
        with tempfile.TemporaryDirectory() as d:
            run = web.AppRunner(app)
            await run.setup()
            await web.TCPSite(run, "127.0.0.1", 18443, ssl_context=cert(d)).start()
            srv = await asyncio.create_subprocess_exec(
                SSL_SERVER, "s_server", "-dtls1_2", "-4", "-accept", "12100", "-psk", PSK, "-psk_identity", "app-id",
                "-nocert", "-cipher", "PSK-AES128-GCM-SHA256", "-quiet",
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                h = Hue({}, lambda: None, port=12100, https=18443)
                with self.assertRaisesRegex(HueError, "button"):
                    await h.pair("127.0.0.1")
                pressed[0] = True
                await h.pair("127.0.0.1")
                self.assertEqual(h.channels, [1, 2, 0])  # from left to right
                h.retry_at = 0
                await h.start()
                self.assertEqual(h.status, "streamt")
                for i in range(100):
                    h.send(np.array([[1, 0, 0], [0, 1, 0], [0, 0, i / 100]]))
                    await asyncio.sleep(0.02)
                await asyncio.sleep(0.3)
                raw = await asyncio.wait_for(srv.stdout.read(1 << 20), 3)
                pk = raw.split(b"HueStream")[1:]
                good = [p for p in pk if len(p) == 43 + 3 * 7]
                print("Hue-pakketten ontvangen:", len(pk), "correct:", len(good))
                self.assertEqual(len(good), len(pk))
                self.assertGreater(len(good), 50)  # the bridge processes 25 of them per second, this takes 2 s
                self.assertEqual(good[0][:2], b"\x02\x00")
                self.assertEqual(good[0][7:43].decode(), AREA)
                self.assertEqual(struct.unpack(">BHHH", good[0][43:50]), (1, 65535, 0, 0))
                await h.stop()
                h.cfg["clientkey"] = "ff" * 16  # a wrong key must never report "streamt"
                with self.assertRaises(HueError):
                    await h.connect()
                await h._kill()
                self.assertEqual(acts, ["start", "stop"])
                h.cfg["cert"] = "00" * 32  # another bridge posing as ours
                with self.assertRaises(aiohttp.ServerFingerprintMismatch):
                    await h.load()
            finally:
                if srv.returncode is None:
                    srv.kill()
                await srv.wait()
                srv._transport.close()
                await run.cleanup()


class LearnTest(unittest.TestCase):
    def test_learn_and_reload(self):
        """A song in two pieces, with a pause in between, is still learned completely."""
        x, drop = techno(130, seed=4)
        F = features.Extractor().feed(x)
        tr, rng, L, t, done = dict(id="abc", name="Test", artist="Ik",
                dur=len(F) / 50), np.random.default_rng(0), Learner(), 1000.0, None
        for a, b in ((0, 1800), (1700, len(F))):
            for i in range(a, b, 50):
                if (i - a) % 150 == 0:
                    r = L.spotify(tr, i / 50 + rng.normal(0, 0.05), t)
                    if r:  # learned as soon as 90% has been heard, not only at the end
                        self.assertIsNone(done)
                        self.assertGreater(i, 0.88 * len(F))
                        done = r
                L.audio(t, F[i:min(i + 50, b)])
                t += 1
            t += 20  # pause
        self.assertIsNotNone(done)
        self.assertGreater(L.cover(), 0.95)
        done = L.spotify(None, 0, t) or done  # and at the end once more with the whole song
        self.assertGreater(np.asarray(done[1]).any(1).mean(), 0.97 * F.any(1).mean())
        with tempfile.TemporaryDirectory() as d:
            a = analysis.analyse_track(done[1])
            Library(d).add("spotify:abc", "Test", "Ik", "spotify", done[1], a)
            # without certainty that it came from Spotify it does not count
            self.assertNotIn("spotify:abc", Library(d).items)
            Library(d).add("spotify:abc", "Test", "Ik", "spotify", done[1], a, heard=HEARD)
            e = Library(d).items["spotify:abc"].keep(True)  # from disk again
            print("geleerde drop:", e.a["drops"], "echt:", drop)
            self.assertAlmostEqual(e.a["drops"][0], drop, delta=0.12)
            self.assertEqual(e.cue(drop - 0.3)["section"], "build")
            self.assertEqual(e.cue(drop + 0.3)["section"], "drop")

    def test_dubbel_gehoord_telt_een_keer(self):
        """Rewinding and hearing the same part again does not move the learning forward."""
        L, F = Learner(), np.ones((100 * 50, features.NF), np.float32)
        tr = dict(id="q", name="N", artist="b", dur=100.0)
        for start, t in ((0, 0.0), (0, 60.0)):  # the first 50 s twice
            for i in range(start, 2500, 50):
                if i % 150 == 0:
                    self.assertIsNone(L.spotify(tr, i / 50, t + i / 50))
                L.audio(t + i / 50, F[i:i + 50])
        self.assertAlmostEqual(L.cover(), 0.5, delta=0.02)

    def test_herstart_tijdens_scan(self):
        """If the server stops during the scan, not a single song may end up on the skip list."""
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as m:
            for i in range(5):
                open(os.path.join(m, f"{i}.mp3"), "wb").close()
            L = Library(d, m)
            keer = []

            def work(fn, *a):
                keer.append(a)
                if len(keer) == 3:
                    L.close()
                    raise RuntimeError("cannot schedule new futures after shutdown")
                return None  # too short
            L.work = work
            L.scan()
            self.assertEqual(len(keer), 3)
            with open(os.path.join(d, "overgeslagen2.txt"), encoding="utf8") as f:
                self.assertEqual(len(f.readlines()), 2)
            L = Library(d, m)
            L.work = lambda fn, *a: keer.append(a)
            L.scan()
            self.assertEqual(len(keer), 6)  # the other three simply get their turn again

    def test_eigen_bestand_gaat_voor(self):
        """A song that has also been learned keeps your own file with its genre, unless that is a different version.
        """
        import app
        import config
        F = features.Extractor().feed(techno(130, seed=4)[0])
        a = analysis.analyse_track(F)
        with tempfile.TemporaryDirectory() as d:
            config.DATA = d
            c = app.Core()
            c.sp.track = dict(id="q" * 22, name="The Door", artist="Space 92", dur=a["dur"], art=None)
            c.lib.add("spotify:" + "q" * 22, "The Door", "Space 92", "spotify", F, a, heard=HEARD)
            self.assertEqual(c.entry().meta["source"], "spotify")
            c.lib.add("file:Techno/x.mp3:1:1", "The Door", "Space 92", "bestand", F, a, genre="Techno")
            self.assertEqual(c.entry().meta["genre"], "Techno")
            c.other.add("q" * 22)
            self.assertEqual(c.entry().meta["source"], "spotify")
            c.other.clear()
            c.lib.add("spotify:" + "q" * 22, "The Door", "Space 92", "spotify", F, a, heard=HEARD, anders=True)
            self.assertEqual(c.entry().meta["source"], "spotify")

    def test_ander_geluid_verdringt_eigen_bestand_niet(self):
        """Music that is briefly disturbed by other sound keeps following your own file. A really different version
        does not."""
        from library import same
        F, G = (features.Extractor().feed(techno(b, seed=s)[0]) for b, s in ((130, 4), (127, 9)))
        self.assertTrue(same(F[12:], F))
        self.assertFalse(same(G, F))
        a = dict(analysis.analyse_track(F))
        tid, ruis = "q" * 22, np.random.default_rng(0).random((len(F), features.NF)).astype(np.float32)

        async def play(d, stukken, learned=None):
            config.DATA = d
            c = app.Core()
            if learned is None:
                c.lib.add("file:Techno/x.mp3:1:1", "The Door", "Space 92", "bestand", F, a, genre="Techno")
            else:
                c.lib.add("spotify:" + tid, "The Door", "Space 92", "spotify", learned, heard=HEARD)
            c.sp.track, c.sp.playing = dict(id=tid, name="The Door", artist="Space 92", dur=a["dur"], art=None), True
            c.agent.update(app="spotify", state="ok")
            klok = [1000.0]
            c.sp.position = lambda now: klok[0] - 1000.0
            c.source = lambda now: "pc"
            lv = c.live["pc"]
            lv.silent = lambda now: False
            lv.time_of = lambda i: 1000.0 + i / features.FPS
            real, echt, wacht = app.time.monotonic, asyncio.sleep, asyncio.wait_for
            out = []

            async def stap(_):
                await echt(0)
                if klok[0] > 1000:
                    out.append(tid in c.other if learned is None else c.strange == tid)
                klok[0] += 1.5
                p = int((klok[0] - 1000.0) * features.FPS)
                if p >= len(F) - 100:
                    raise asyncio.CancelledError
                X = next(x for e, x in stukken if p < e * features.FPS)
                buf.extend(X[len(buf):p])
                lv.F, lv.count, c.agent["t"], c.jump_t = np.array(buf, np.float32), p, klok[0], 0

            # nobody changes song: the next round starts after one and a half seconds
            async def ronde(coro, _):
                coro.close()
                await stap(_)
                raise TimeoutError
            buf = []
            app.time.monotonic, app.asyncio.sleep, app.asyncio.wait_for = lambda: klok[0], stap, ronde
            try:
                await c.matcher()
            except asyncio.CancelledError:
                pass
            finally:
                app.time.monotonic, app.asyncio.sleep, app.asyncio.wait_for = real, echt, wacht
            return out
        n = len(F) / features.FPS
        # something else was stored under this id than Spotify plays: do not follow that for minutes
        with tempfile.TemporaryDirectory() as d:
            wrong = asyncio.run(play(d, [(n, F)], np.array(G[:len(F)] if len(G) >= len(F)
                    else np.concatenate([G, G])[:len(F)])))
        self.assertTrue(any(wrong), "the wrong analysis stays")
        self.assertLess(wrong.index(True) * 1.5, 25)
        half = np.array(F)  # learned, but the first part was never heard: that is no reason to let go of it
        half[:int(0.6 * len(F))] = 0
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(any(asyncio.run(play(d, [(n, F)], half))), "the right analysis was thrown away")
        with tempfile.TemporaryDirectory() as d:  # the right one stays, also with other sound through it for a while
            self.assertFalse(any(asyncio.run(play(d, [(15, F), (n, ruis)], F))))
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(any(asyncio.run(play(d, [(30, F), (60, ruis), (n, F)]))))
        with tempfile.TemporaryDirectory() as d:
            o = asyncio.run(play(d, [(n, ruis)]))
            self.assertTrue(o[-1])
        with tempfile.TemporaryDirectory() as d:  # disturbed at once: it judges too fast, but comes back on it
            o = asyncio.run(play(d, [(35, ruis), (n, F)]))
            self.assertTrue(any(o))
            self.assertFalse(o[-1])

    def test_eigen_bestand(self):
        """A Spotify song gets the analysis of your own file, but only with the same title, artist and length."""
        F = np.random.default_rng(0).random((5000, features.NF)).astype(np.float32)
        a = dict(analysis.analyse_track(F), dur=144.0)
        with tempfile.TemporaryDirectory() as d:
            L = Library(d)
            L.add("file:Industrial\\So Juice - On Fire.flac:1:2", "So Juice - On Fire", "", "bestand", F, a)
            L.add("file:Techno/x.mp3:1:2", "Numb (Radio Edit)", "Seeko", "bestand", F, dict(a, dur=200.0))
            self.assertEqual(L.own("On Fire", "So Juice", 144.9).meta["title"], "So Juice - On Fire")
            self.assertEqual(L.own("Numb", "Seeko, Iemand", 199.2).meta["artist"], "Seeko")
            self.assertIsNone(L.own("On Fire", "So Juice", 180))
            self.assertIsNone(L.own("On Fire", "Iemand Anders", 144))
            self.assertIsNone(L.own("Papi", "Novah", 144))
            w = wave(F)
            self.assertEqual((len(w), len(w[0])), (360, 4))
            have = np.arange(5000) < 2500
            self.assertIsNone(wave(F, have)[-1])

    def test_half_is_not_enough(self):
        L, tr, R = Learner(), dict(id="a", dur=100), np.ones((50, features.NF), np.float32)
        for i in range(50):
            if i % 3 == 0:
                L.spotify(tr, i, 1000 + i)
            L.audio(1000 + i, R)
        self.assertIsNone(L.spotify(None, 0, 1100))

    def test_verbeteren(self):
        """An old analysis is recalculated from the saved features, keeping the genre."""
        F = features.Extractor().feed(techno(130, seed=4)[0])
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as m:
            L = Library(d, m)
            L.work = lambda fn, *a: fn(*a)
            e = L.add("file:x", "T", "A", "bestand", F, dict(analysis.analyse_track(F), bpm=87.0), genre="Techno")
            e.meta["rev"] = 1
            L.scan()
            self.assertAlmostEqual(L.items["file:x"].a["bpm"], 130, delta=1)
            self.assertEqual(L.items["file:x"].meta["genre"], "Techno")
            self.assertEqual(L.busy, "")

    def test_genre(self):
        from library import genre_range
        self.assertEqual(genre_range("Hardstyle")[0], 0.85)
        self.assertEqual(genre_range("Chill-Lounge")[1], 0.15)
        self.assertEqual(genre_range("Pop"), (0.0, 1.0))

    def test_palette(self):
        im = Image.new("RGB", (300, 300), (10, 10, 12))
        im.paste((220, 30, 40), (0, 0, 150, 150))
        im.paste((20, 80, 220), (150, 150, 300, 300))
        b = io.BytesIO()
        im.save(b, "PNG")
        p = art_palette(b.getvalue())
        self.assertEqual(len(p), 2)
        self.assertEqual({int(np.argmax(c)) for c in p}, {0, 2})
        g = io.BytesIO()
        Image.new("RGB", (50, 50), (128, 128, 128)).save(g, "PNG")
        self.assertEqual(len(art_palette(g.getvalue())), 2)


def spotify_analyse(per=0.4, fout=False):
    """Imitated analysis: calm intro, drop, break, build-up, drop. The bars shift by one beat after the break."""
    seg, beats, bars, t, n = [], [], [], 0.2, 0
    plan = [(32, -18, 4), (64, -3, 14), (33, -16, 4), (64, -3, 14), (16, -20, 3)]
    drops, luid = [], 0
    for tel, L, att in plan:
        if L == -3:
            drops.append(t)
        for i in range(tel):
            if i % 4 == 0 and i + 3 < tel:
                bars.append([round(t, 3), 0.9])
            beats.append([round(t, 3), 0.8])
            for h in (0, 0.5):
                seg.append([round(t + h * per, 3), 0.8, L - att, 0.02, L if h == 0 else L - 5, [0.5] * 12,
                        [40.0, 30.0 - 60 * h] + [0.0] * 10])
            t += per
    return dict(dur=t, tempo=60 / per, loud=-5, sig=4, bars=bars, beats=beats, sections=[], segments=seg), drops


class PlanTest(unittest.TestCase):
    def test_plan(self):
        from plans import Plan, Plans, valid
        a, drops = spotify_analyse()
        self.assertTrue(valid(a))
        for kapot in ({}, [], dict(a, beats=[]), dict(a, dur="x"), dict(a, segments=[[1]] * 20),
                dict(a, tempo=float("nan"))):
            self.assertFalse(valid(kapot))
        p = Plan("a" * 22, a)
        self.assertEqual(len(p.a["drops"]), 2, p.a["drops"])
        np.testing.assert_allclose(p.a["drops"], drops, atol=0.02)
        self.assertAlmostEqual(p.a["bpm"], 150, delta=1)
        for d in drops:  # the drop falls on the first beat of a bar, and is hard
            c = p.cue(d + 0.05)
            self.assertEqual((c["section"], c["beat"] % 4), ("drop", 0))
            self.assertGreater(c["drive"], 0.6)
            self.assertLess(p.cue(d - 3)["drive"], 0.31)
            self.assertGreater(p.pattern(c["beat"] // 4)[0, 0], 0.6)
        n = [p.cue(t)["beat"] for t in np.arange(0, a["dur"], 0.1)]
        self.assertTrue(all(y >= x for x, y in zip(n, n[1:])))
        with tempfile.TemporaryDirectory() as d:
            P = Plans(d)
            P.add("a" * 22, a)
            for fout in ("../../x", "a" * 21, None):
                self.assertRaises(ValueError, P.add, fout, a)
            Q = Plans(d)
            Q.load("a" * 22)
            Q.load("b" * 22)
            self.assertEqual(list(Q.items), ["a" * 22])
            P.add("c" * 22, a, save=False)
            self.assertEqual(os.listdir(d), ["a" * 22 + ".json"])


class ServerTest(unittest.IsolatedAsyncioTestCase):
    async def play(self, known):
        """Plays a piece of techno around the drop in real time through the real server (https)."""
        with socket.socket() as q:  # a free port, because another test may still be running
            q.bind(("127.0.0.1", 0))
            port = q.getsockname()[1]
        x, drop = techno(130, seed=4)
        begin = 18.0 if known else 26.0
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            if known:
                F = features.Extractor().feed(x)
                Library(os.path.join(d, "tracks")).add("file:t", "Testnummer", "Ik", "bestand", F,
                        analysis.analyse_track(F))
            env = {**os.environ, "DATA_DIR": d, "PORT": str(port), "SIMULATE": "1", "MUSIC_DIR": d + "/geen"}
            p = subprocess.Popen([sys.executable, "-u", os.path.join(SRV, "app.py")], env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
            try:
                key = p.stdout.readline().split()[-1]
                u = f"https://127.0.0.1:{port}"
                async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
                    for _ in range(50):
                        try:
                            async with s.get(u + "/api/library", ssl=False) as r:
                                self.assertEqual(r.status, 401)
                            break
                        except aiohttp.ClientConnectorError:
                            await asyncio.sleep(0.2)
                    async with s.post(u + "/login", json={"key": "fout"}, ssl=False) as r:
                        self.assertEqual(r.status, 401)
                    async with s.post(u + "/login", json={"key": key}, ssl=False,
                            headers={"Origin": "https://kwaad.example"}) as r:
                        self.assertEqual(r.status, 403)
                    async with s.post(u + "/login", json={"key": key}, ssl=False) as r:
                        self.assertEqual(r.status, 200)
                    async with s.ws_connect(u.replace("http", "ws", 1) + "/ws", ssl=False) as w:
                        await w.send_json({"cmd": "set", "values": {"spotify_data": True}})
                        while not ((await w.receive_json(timeout=5)).get("state") or {}).get("settings", {}).get(
                                "spotify_data"):
                            pass
                    for lijf, goed in (({"id": "a" * 22, "a": spotify_analyse()[0]}, 200),
                            ({"id": "../x", "a": {}}, 400), ([], 400)):
                        async with s.post(u + "/api/plan", json=lijf, ssl=False) as r:
                            self.assertEqual(r.status, goed)
                    async with aiohttp.ClientSession() as pc:  # pair a PC without typing a code
                        ask = lambda j: pc.post(u + "/pair", json=j, ssl=False)
                        async with ask({}) as r:
                            q = await r.json()
                        async with ask({"id": "gok"}) as r:
                            self.assertNotIn("key", await r.json())
                        async with ask({"id": q["id"]}) as r:
                            self.assertEqual((await r.json())["state"], "wacht")
                        async with pc.post(u + "/api/pair", json={"ok": True}, ssl=False) as r:
                            self.assertEqual(r.status, 401)
                        async with pc.post(u + "/api/plan", json={}, ssl=False) as r:
                            self.assertEqual(r.status, 401)
                        async with pc.post(u + "/api/pair", json={"ok": True}, ssl=False) as r:
                            self.assertEqual(r.status, 401)  # approving itself is not possible
                        async with s.post(u + "/api/pair", json={"ok": True}, ssl=False) as r:
                            self.assertEqual(r.status, 200)
                        async with ask({"id": q["id"]}) as r:
                            self.assertEqual((await r.json())["key"], key)
                    async with s.ws_connect(u + "/ws", ssl=False) as ui, s.ws_connect(
                            u + "/ws?bron=pc&stil=1", ssl=False, headers={"Authorization": "Bearer " + key}) as au:
                        await ui.send_json({"cmd": "set",
                                "values": {"running": True, "latency_ms": 0, "energy": 999, "mode": "onzin"}})
                        await ui.send_str("geen json")
                        t0, log = time.monotonic(), []

                        async def feed():
                            i, y = 0, (x[int(begin * SR):] * 32767).astype("<i2")
                            while (i + 1) * 441 < len(y) and time.monotonic() - t0 < drop - begin + 4:
                                await au.send_bytes(y[i * 441:(i + 1) * 441].tobytes())
                                i += 1
                                await asyncio.sleep(max(0, t0 + i * 0.02 - time.monotonic()))

                        async def listen():
                            async for m in ui:
                                j = json.loads(m.data)
                                log.append((time.monotonic() - t0 + begin, np.array(j["lamps"]).max(),
                                        j.get("state")))
                        f = asyncio.create_task(listen())
                        await feed()
                        f.cancel()
            finally:
                p.terminate()
                out = p.communicate(timeout=10)[0]
        self.assertNotIn("Error", out, out)
        st = [(t, q) for t, _, q in log if q]
        self.assertEqual(st[-1][1]["settings"]["energy"], 1)
        self.assertNotIn("mode", st[-1][1]["settings"])
        return drop, log, st

    async def test_known(self):
        drop, log, st = await self.play(True)
        rec = next(t for t, q in st if q["known"])
        seen = next(t for t, q in st if q["section"] == "drop")
        pre = [l for t, l, _ in log if drop - 0.32 < t < drop - 0.12]
        print(f"bekend: herkend na {rec - 18:.1f}s, drop op {seen:.2f} (echt {drop:.2f}), licht vlak voor drop {pre}")
        self.assertLess(rec - 18, 15)
        self.assertLess(abs(seen - drop), 0.45)  # status only arrives 3x per second
        self.assertLess(max(pre), 30)

    async def test_unknown(self):
        drop, log, st = await self.play(False)
        # synthetic music does not always count as a drop, but the light does go fully on
        seen = next(t for t, q in st if q["section"] in ("drop", "groove") and t > drop - 1)
        print(f"onbekend: drop op {seen:.2f} (echt {drop:.2f}), club={st[-1][1]['club']}")
        self.assertTrue(all(q["known"] is None for _, q in st))
        self.assertLess(abs(seen - drop), 2.2)  # in real time, with the delay of the whole server included


if __name__ == "__main__":
    unittest.main()
