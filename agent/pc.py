"""Windows program: sends PC sound (or a line-in) to the light show server and handles the hotkeys.

  python pc.py                      sound of the PC
  python pc.py --source "Line In"   a microphone or line-in, by (part of) its name
  python pc.py --list               shows the available inputs
  python pc.py --pair               only connects with the server, for install-sound.ps1
"""
import argparse
import asyncio
import ctypes
import hashlib
import http.client
import json
import os
import ssl
import sys
import threading
import time
import warnings
from ctypes import wintypes

# numpy sets aside memory for every processor thread, up to 800 MB; one thread is plenty for this
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import aiohttp
from aiohttp import web
import numpy as np
import psutil
import soundcard as sc  # must come before comtypes: sets up COM itself for multiple threads

sys.coinit_flags = 0  # comtypes in dezelfde stand
import comtypes
from pycaw.constants import CLSID_MMDeviceEnumerator
from pycaw.pycaw import IAudioMeterInformation, IAudioSessionControl2, IAudioSessionManager2, IMMDeviceEnumerator

from video import Video

CFG = os.environ.get("LICHTSHOW_PC") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "pc-config.json")
RATE = 44100
MODS = 0x0001 | 0x0002 | 0x4000  # Alt + Ctrl, without repeat
KEYS = {ord(str(n)): dict(cmd="preset_nr", nr=n - 1) for n in range(1, 10)}
KEYS.update({ord("L"): dict(cmd="toggle"), ord("0"): dict(cmd="panic"),
             ord("W"): dict(cmd="hold", kind="white"), ord("C"): dict(cmd="hold", kind="color")})


def post(host, cert, data):
    """Small https request that only talks to the pinned certificate."""
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    name, _, port = host.partition(":")
    c = http.client.HTTPSConnection(name, int(port), context=ctx, timeout=10)
    c.connect()
    if hashlib.sha256(c.sock.getpeercert(True)).hexdigest() != cert:
        raise SystemExit("The server's certificate changed while pairing. Try again.")
    c.request("POST", "/pair", json.dumps(data), {"Content-Type": "application/json"})
    r = c.getresponse()
    return json.loads(r.read())


def setup():
    if os.path.exists(CFG):
        with open(CFG, encoding="utf8") as f:
            return json.load(f)
    here = os.path.join(os.path.dirname(CFG), "server.txt")
    host = ""
    if os.path.exists(here):
        with open(here, encoding="utf8") as f:
            host = f.read()
    host = (host or input("Address of the server (e.g. 192.168.1.20:8443): ")).strip().removeprefix(
            "https://").rstrip(
            "/")
    host = host if ":" in host else host + ":8443"
    name, _, port = host.partition(":")
    cert = hashlib.sha256(
            ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate((name, int(port)), timeout=10))).hexdigest()
    a = post(host, cert, {})
    if "error" in a:
        raise SystemExit(a["error"])
    print(f"\nOpen https://{host} and click Allow for code {a['code']}.\n")
    while True:
        time.sleep(1.5)
        r = post(host, cert, {"id": a["id"]})
        if r["state"] == "ok":
            break
        if r["state"] != "wacht":
            raise SystemExit("The request was denied or expired. Start the program again.")
    c = dict(server=host, key=r["key"], cert=cert)
    with open(CFG, "w", encoding="utf8") as f:
        json.dump(c, f)
    print("Paired.")
    return c


def hotkeys(put):
    """Ctrl+Alt+1..9 presets, L on/off, 0 calm light, hold W and C for strobe."""
    u = ctypes.windll.user32
    for i, vk in enumerate(KEYS):
        if not u.RegisterHotKey(None, i + 1, MODS, vk):
            print(f"Hotkey Ctrl+Alt+{chr(vk)} is already used by another program")
    m, order = wintypes.MSG(), list(KEYS)
    while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
        if m.message != 0x0312:
            continue
        vk = order[m.wParam - 1]
        put(json.dumps(KEYS[vk]))
        if KEYS[vk]["cmd"] == "hold":
            while u.GetAsyncKeyState(vk) & 0x8000:
                time.sleep(0.01)
            put(json.dumps(dict(cmd="hold", kind=None)))


def candidates(name):
    """Sound sources in order: your preference, the default output, then the other outputs."""
    mics = sc.all_microphones(include_loopback=True)
    first = [m for m in mics if name and name.lower() in m.name.lower()]
    first.sort(key=lambda m: not m.isloopback)
    std = [m for m in mics if m.isloopback and m.id == sc.default_speaker().id]
    out = []
    for m in first[:1] + std + [m for m in mics if m.isloopback]:  # microphones only if you choose them yourself
        if all(m.id != o.id for o in out):
            out.append(m)
    return out


def players():
    """{output (id): {program: level}} of what is playing now, as Windows tracks it per output."""
    out = {}
    en = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)
    col = en.EnumAudioEndpoints(0, 1)
    for i in range(col.GetCount()):
        d = col.Item(i)
        ses = d.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(
                IAudioSessionManager2).GetSessionEnumerator()
        for k in range(ses.GetCount()):
            c = ses.GetSession(k).QueryInterface(IAudioSessionControl2)
            if c.GetState() != 1:  # 1 = playing
                continue
            try:
                name = psutil.Process(c.GetProcessId()).name().lower().removesuffix(".exe")
            except (psutil.Error, ValueError):
                continue
            p, v = out.setdefault(d.GetId(), {}), c.QueryInterface(IAudioMeterInformation).GetPeakValue()
            p[name] = max(p.get(name, 0), v)
    return out


def loopbacks():
    return [m for m in sc.all_microphones(include_loopback=True) if m.isloopback]


def outputs():
    """Everything you can choose yourself. Voicemeeter's B outputs are included: they also give a copy when the sound
    plays via ASIO. A microphone can be on those too, so they are never chosen automatically."""
    return [m
            for m in sc.all_microphones(include_loopback=True) if m.isloopback
            or m.name.startswith("Voicemeeter Out B")]


def can_open(dev):
    """False if another program holds the output in exclusive mode."""
    try:
        with dev.recorder(samplerate=RATE, blocksize=882):
            return True
    except (RuntimeError, OSError):
        return False


def has_sound(dev):
    try:
        with dev.recorder(samplerate=RATE, blocksize=2205) as r:
            return max(float(np.abs(r.record(numframes=2205)).max()) for _ in range(6)) > 1e-3
    except (RuntimeError, OSError):  # e.g. in use by a program with exclusive access
        return False


class Gain:
    """Boosts a soft signal (e.g. a speaker turned down in Voicemeeter) without flattening the song's build-up."""

    def __init__(self):
        self.peak, self.quiet = 0.003, 99

    def __call__(self, x):
        p = float(np.abs(x).max())
        self.peak = max(p, self.peak * 0.9998, 0.003)  # only drops to half after a minute
        self.quiet = 0 if p > 5e-4 else self.quiet + 1
        return x if self.quiet > 50 else x * min(max(0.3 / self.peak, 1), 100)


BROWSERS = ("firefox", "chrome", "msedge", "opera", "brave", "vivaldi")
CHAT = ("discord", "ms-teams", "teams", "zoom", "slack", "whatsapp", "telegram", "signal", "skype")


class Source:
    """Which source is used now. A separate thread looks for a better one when it goes silent."""

    def __init__(self, name):
        self.name, self.dev, self.loud_t = name, candidates(name)[0], time.monotonic()
        self.app, self.state, self.busy_dev = "", "ok", ""
        self.pick, self.now = "", {}  # output chosen by yourself (empty = automatic), and what is playing where now
        self.spotify = None  # is Spotify playing according to the server? None = unknown

    def follow_spotify(self):
        """If Spotify plays, we follow Spotify: directly, or via the speaker if Spotify keeps its output to itself."""
        now = self.now = players()
        rest = {n: v for p in now.values()
                for n, v in p.items() if v > 1e-3 and n != "spotify" and not n.startswith(("voicemeeter", "python"))}
        want = next((k for k, p in now.items() if "spotify" in p), None)
        if want is None or self.spotify is False:  # paused: follow what is playing, e.g. YouTube
            self.app = max(rest, key=rest.get) if rest else ""
            return False
        devs = {m.id: m for m in loopbacks()}
        if self.pick:
            return False
        if self.dev is not None and self.dev.id == want:
            self.app = "spotify"
            return True
        if want in devs and can_open(devs[want]):
            self.dev, self.app = devs[want], "spotify"
        else:
            # a mixer like Voicemeeter passes Spotify on to the real speaker: anyone may listen there
            mix = [k for k, p in now.items() if k in devs and any(n.startswith("voicemeeter") for n in p)]
            self.app = "mix" if rest else "spotify"  # if something else is playing too, it is not certainly Spotify
            if self.dev is None or self.dev.id not in mix or time.monotonic() - self.loud_t > 4:
                self.dev = next((devs[k] for k in mix if has_sound(devs[k])), None)
                self.loud_t = time.monotonic()
        if self.dev is None:
            self.app = "spotify"
            if self.state != "bezet":
                print("Spotify has exclusive use of its output and I can't hear it on another output either.")
        self.state, self.busy_dev = ("ok", "") if self.dev else ("bezet", devs[want].name if want in devs else "")
        return True

    def follow_app(self):
        """Another program that is playing, such as Firefox: listen on the output it plays on itself. The sound is
        clean there; a mixer like Voicemeeter often passes it on more quietly, together with everything else that
        is playing."""
        real = {}
        for k, p in self.now.items():
            for n, v in p.items():
                if v > 1e-3 and n != "spotify" and n not in CHAT and not n.startswith(("voicemeeter", "python")):
                    real[k] = max(real.get(k, (False, 0.0)), (n in BROWSERS, v))
        if not real:
            return False
        # a preference from the settings goes first as long as there is sound there
        named = self.dev is not None and self.name and self.name.lower() in self.dev.name.lower()
        if self.dev is not None and (self.dev.id in real or named) and time.monotonic() - self.loud_t < 4:
            return True
        devs = {m.id: m for m in loopbacks()}
        for k in sorted(real, key=real.get, reverse=True):
            if k in devs and has_sound(devs[k]):
                self.dev, self.state, self.busy_dev, self.loud_t = devs[k], "ok", "", time.monotonic()
                return True
        return False

    def follow_pick(self):
        """An output you chose yourself: only that one, never secretly another."""
        m = next((m for m in outputs() if m.name == self.pick), None)
        if m is None or not (self.dev is not None and self.dev.id == m.id or can_open(m)):
            self.dev, self.state, self.busy_dev = None, "bezet" if m else "weg", self.pick
            return
        if self.dev is None or self.dev.id != m.id:
            self.dev, self.loud_t = m, time.monotonic()
        self.state, self.busy_dev = "ok", ""
        here, loud = self.now.get(m.id, {}), {n for p in self.now.values()
                for n, v in p.items() if v > 1e-3 and not n.startswith(("voicemeeter", "python"))}
        mixed = any(n.startswith("voicemeeter") for n in here)
        apps = ((loud if mixed else set(here)) | ({"spotify"} if self.spotify and (mixed or "spotify" in here)
                else set()))
        self.app = next(iter(apps)) if len(apps) == 1 else "mix" if apps else ""

    def report(self):
        outs = [dict(name=m.name, apps=[n for n in self.now.get(m.id, {}) if not n.startswith("python")])
                for m in outputs()]
        return json.dumps(dict(cmd="agent", state=self.state, app=self.app,
                dev=self.busy_dev or (self.dev.name if self.dev else ""), outs=outs))

    def watch(self, put):
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        warnings.filterwarnings("ignore", category=sc.SoundcardRuntimeWarning)
        while True:
            time.sleep(2)
            try:
                put(self.report())
                spot = self.follow_spotify()
                if self.pick:
                    self.follow_pick()
                    continue
                if spot or self.follow_app():
                    continue
                if self.dev is None:  # Spotify stopped: back to the normal choice
                    self.dev, self.state, self.busy_dev = candidates(self.name)[0], "ok", ""
                for m in candidates(self.name):
                    if m.id == self.dev.id:
                        if time.monotonic() - self.loud_t < 4:
                            break  # current source is playing, and nothing with priority is
                    elif has_sound(m):
                        self.dev = m
                        self.loud_t = time.monotonic()
                        break
            except (RuntimeError, OSError, IndexError, comtypes.COMError):
                pass


def capture(src, put):
    ctypes.windll.ole32.CoInitializeEx(None, 0)
    warnings.filterwarnings("ignore", category=sc.SoundcardRuntimeWarning)
    last = None
    while True:
        dev = src.dev
        if dev is None:
            time.sleep(0.2)
            continue
        try:
            with dev.recorder(samplerate=RATE, blocksize=882) as r:
                print("Listening to:", dev.name)
                last, gain = None, Gain()
                while src.dev is dev:
                    x = r.record(numframes=882).mean(axis=1)
                    if np.abs(x).max() > 1e-3:
                        src.loud_t = time.monotonic()
                    x = gain((x[::2] + x[1::2]) / 2)  # 44100 to 22050 Hz
                    put((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        except (RuntimeError, OSError) as e:
            msg = ("Another program has exclusive use of this output. Turn off exclusive mode in Spotify."
                   if "8889000a" in str(e) else str(e))
            if "8889000a" in str(e) and src.app == "spotify":
                src.dev = None
            if msg != last:
                print(f"{dev.name}: {msg}")
                last = msg
            time.sleep(2)


SPICE_PORT = 18974
SPICE_ORIGIN = "https://xpui.app.spotify.com"
SPICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spotify-analyse")


KEEP = os.environ.get("LICHTSHOW_BEWAAR") == "1"  # keep raw analyses for tuning


async def spicetify(put, plans):
    """Receives position and analysis from the Spotify extension. Only Spotify on this PC may connect, no ordinary
    web page."""
    async def handler(req):
        if req.headers.get("Origin") != SPICE_ORIGIN or req.host != f"127.0.0.1:{SPICE_PORT}":
            raise web.HTTPForbidden
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 22)
        await ws.prepare(req)
        print("Spotify extension connected")
        async for m in ws:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            try:
                d = json.loads(m.data)
                tid = str(d["id"])
                if len(tid) != 22 or not (tid.isascii() and tid.isalnum()):
                    continue
                if d["t"] == "pos":
                    put(json.dumps(dict(cmd="spice", id=tid, pos=float(d["pos"]), playing=bool(d["playing"]))))
                elif d["t"] == "analyse":
                    plans[tid] = d["a"]
                    while len(plans) > 6:
                        plans.pop(next(iter(plans)))
                    put(("plan", tid))
                    if KEEP:
                        os.makedirs(SPICE_DIR, exist_ok=True)
                        with open(os.path.join(SPICE_DIR, tid + ".json"), "w", encoding="utf8") as f:
                            json.dump(d["a"], f)
                    print(f"Received Spotify's analysis: {len(d['a']['segments'])} pieces, {d['a']['tempo']:.0f} bpm")
                elif d["t"] == "fout":
                    print("Spotify has no analysis of", tid + ":", str(d.get("fout"))[:200])
            except (ValueError, KeyError, TypeError):
                continue
        return ws
    app = web.Application()
    app.router.add_get("/spotify", handler)
    run = web.AppRunner(app, access_log=None)
    await run.setup()
    try:
        await web.TCPSite(run, "127.0.0.1", SPICE_PORT).start()
    except OSError as e:
        print("Can't listen to the Spotify extension:", e)


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", "--bron", dest="bron",
            help="part of the name of your preferred output; it is remembered")
    p.add_argument("--list", "--lijst", dest="lijst", action="store_true", help="show the available inputs")
    p.add_argument("--pair", action="store_true", help="only connect with the server")
    a = p.parse_args()
    if a.lijst:
        for m in sc.all_microphones(include_loopback=True):
            print("output" if m.isloopback else "input ", m.name)
        return
    cfg, loop, q = setup(), asyncio.get_running_loop(), asyncio.Queue()
    if a.pair:
        return
    if a.bron is not None and a.bron != cfg.get("bron"):
        cfg["bron"] = a.bron
        with open(CFG, "w", encoding="utf8") as f:
            json.dump(cfg, f)
    src = Source(cfg.get("bron"))

    def put(x):
        def add():
            if not isinstance(x, bytes) or q.qsize() < 25:  # old sound is worthless, commands are not
                q.put_nowait(x)
        loop.call_soon_threadsafe(add)
    threading.Thread(target=capture, args=(src, put), daemon=True).start()
    threading.Thread(target=src.watch, args=(put,), daemon=True).start()
    threading.Thread(target=hotkeys, args=(put,), daemon=True).start()
    plans = {}  # latest analyses, to send again after a server restart
    await spicetify(put, plans)
    vid = Video(src)
    looking = asyncio.create_task(vid.run(put))
    fp = aiohttp.Fingerprint(bytes.fromhex(cfg["cert"]))
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                async with s.ws_connect(f"wss://{cfg['server']}/ws?bron=pc&stil=1", ssl=fp, heartbeat=20,
                                        headers={"Authorization": "Bearer " + cfg["key"]}) as ws:
                    print("Connected to", cfg["server"])
                    while not q.empty():
                        q.get_nowait()
                    for tid in plans:
                        q.put_nowait(("plan", tid))
                    vid.sent = vid.dress = None  # a restarted server does not know the picture yet

                    async def give(tid):
                        try:
                            async with s.post(f"https://{cfg['server']}/api/plan", ssl=fp,
                                    json={"id": tid, "a": plans[tid]},
                                              headers={"Authorization": "Bearer " + cfg["key"]}) as r:
                                print("Light plan ready on the server" if r.status == 200
                                        else f"The server refused the analysis ({r.status})")
                        except (aiohttp.ClientError, OSError, KeyError) as e:
                            print("Analysis not sent:", type(e).__name__)

                    async def show(mid, pic):
                        try:
                            async with s.post(f"https://{cfg['server']}/api/cover", ssl=fp, params={"id": mid},
                                    data=pic,
                                              headers={"Authorization": "Bearer " + cfg["key"]}) as r:
                                if r.status != 200:
                                    print(f"The server refused the picture ({r.status})")
                        except (aiohttp.ClientError, OSError) as e:
                            print("Picture not sent:", type(e).__name__)
                    jobs = set()

                    async def listen():
                        async for m in ws:
                            if m.type == aiohttp.WSMsgType.TEXT:
                                d = json.loads(m.data)
                                if isinstance(d.get("media"), dict):
                                    jobs.add(j := asyncio.create_task(vid.control(d["media"])))
                                    j.add_done_callback(jobs.discard)
                                if isinstance(d.get("song"), dict):
                                    jobs.add(j := asyncio.create_task(vid.steer(d["song"])))
                                    j.add_done_callback(jobs.discard)
                                if "device" in d:
                                    src.spotify, src.pick = d.get("spotify"), d.get("device") or ""
                    ear = asyncio.create_task(listen())
                    while not ws.closed:
                        try:
                            m = await asyncio.wait_for(q.get(), 1)
                        except asyncio.TimeoutError:
                            continue
                        if isinstance(m, tuple):
                            jobs.add(j := asyncio.create_task(give(m[1]) if m[0] == "plan" else show(m[1], m[2])))
                            j.add_done_callback(jobs.discard)
                            continue
                        await (ws.send_str(m) if isinstance(m, str) else ws.send_bytes(m))
        except aiohttp.ServerFingerprintMismatch:
            raise SystemExit("The server's certificate has changed. Did you reinstall the server? "
                             "If so, delete pc-config.json and start again.")
        except aiohttp.WSServerHandshakeError as e:
            print("Access code refused; delete pc-config.json to pair again" if e.status == 401 else e)
        except (aiohttp.ClientError, OSError) as e:
            print("No connection:", e)
        await asyncio.sleep(3)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
