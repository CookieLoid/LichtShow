"""Light show server: audio in, analysis, light show out, control page."""
import asyncio
import collections
import hashlib
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import time
from urllib.parse import urlparse

# numpy sets aside memory for every processor thread; the sums here are far too small to need more than one
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import aiohttp
import numpy as np
from aiohttp import WSMsgType, web

import config
import memory
import stages
from config import BUILD, HERE, LOOK, MUSIC, PORT, SIM, VERSION, clean, palettes
from core import Core
from hue import Hue, HueError
from library import EXT, REV
from media import cover
from preview import Demo
from spotify import art_palette


core: Core = None
routes = web.RouteTableDef()
OPEN = ("/", "/login", "/spotify/callback", "/pair")


@web.middleware
async def guard(req, handler):
    origin = req.headers.get("Origin")
    if origin and urlparse(origin).netloc != req.host:
        raise web.HTTPForbidden(text="Wrong origin")
    if req.path not in OPEN and not req.path.startswith("/static/"):  # static contains no data
        cookie = req.cookies.get("ls", "")
        bearer = req.headers.get("Authorization", "").removeprefix("Bearer ")
        if not (secrets.compare_digest(cookie.encode(), core.cfg["cookie"].encode())
                or secrets.compare_digest(bearer.encode(), core.cfg["key"].encode())):
            raise web.HTTPUnauthorized(text="Not signed in")
    try:
        r = await handler(req)
    except (HueError, RuntimeError) as e:
        return web.json_response({"error": str(e)}, status=400)
    except (OSError, asyncio.TimeoutError) as e:
        return web.json_response({"error": f"No connection ({type(e).__name__})"}, status=502)
    return r


@routes.get("/api/hello")
async def hello(req):
    """This way the page knows whether it is signed in."""
    return web.json_response({"version": VERSION, "build": BUILD})


@routes.get("/")
async def index(req):
    return web.FileResponse(os.path.join(HERE, "static", "index.html"), headers={
        "Cache-Control": "no-cache", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
        # the browser itself refuses to load anything from, or send anything to, any other address: no trackers
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        f"connect-src 'self' ws://{req.host} wss://{req.host}; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"})


@routes.post("/login")
async def login(req):
    await asyncio.sleep(0.5)  # slows down guessing
    d = await req.json()
    if not secrets.compare_digest(str(d.get("key", "")).strip().encode(), core.cfg["key"].encode()):
        raise web.HTTPUnauthorized(text="Wrong code")
    r = web.json_response({})
    r.set_cookie("ls", core.cfg["cookie"], max_age=31536000, httponly=True, samesite="Lax", secure=req.secure)
    return r


@routes.post("/pair")
async def pair_ask(req):
    """The PC program asks for access; the user approves it on the page, with the same code on both screens."""
    await asyncio.sleep(0.3)
    p, d = core.pairing, await req.json()
    if p and time.monotonic() - p["t"] > 300:
        p = core.pairing = None
    if d.get("id"):
        if not p or not secrets.compare_digest(p["id"].encode(), str(d["id"]).encode()):
            return web.json_response({"state": "weg"})
        if not p["ok"]:
            return web.json_response({"state": "wacht"})
        core.pairing = None
        return web.json_response({"state": "ok", "key": core.cfg["key"]})
    if p:
        raise RuntimeError("There already is a request; allow or deny it on the page")
    core.pairing = dict(id=secrets.token_urlsafe(24), code=f"{secrets.randbelow(9000) + 1000}", ok=False,
            t=time.monotonic())
    return web.json_response({"id": core.pairing["id"], "code": core.pairing["code"]})


@routes.post("/api/pair")
async def pair_answer(req):
    if core.pairing:
        if (await req.json()).get("ok") is True:
            core.pairing["ok"] = True
        else:
            core.pairing = None
    return web.json_response({})


@routes.get("/ws")
async def ws_ui(req):
    """Control and audio over one connection: text = command, binary = PCM s16le mono 22050 Hz."""
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 18)
    await ws.prepare(req)
    kind = "pc" if req.query.get("bron") == "pc" else "gsm"
    who = id(ws)
    if req.query.get("stil") != "1":
        core.clients.add(ws)
        core.shown = None
    try:
        async for m in ws:
            if m.type == WSMsgType.BINARY and len(m.data) % 2 == 0:
                x = np.frombuffer(m.data, "<i2").astype(np.float32) / 32768
                core.audio(kind, x, time.monotonic())
            elif m.type == WSMsgType.TEXT:
                try:
                    d = json.loads(m.data)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    core.command(d, who)
                    if d.get("cmd") == "agent" and kind == "pc":
                        core.agent_ws = ws
                    if d.get("cmd") == "agent":  # Spotify itself knows best whether it is playing; Windows lags a bit
                        await ws.send_json({"device": core.s["device"],
                                "spotify": core.sp.playing if core.sp.linked(time.monotonic()) else None})
    finally:
        core.clients.discard(ws)
        if core.agent_ws is ws:
            core.agent_ws = None
        core.holds.pop(who, None)  # a phone that dropped off must not keep strobing
        core.demos.discard(who)
        core.viewers.discard(who)
    return ws


@routes.get("/api/hue/discover")
async def hue_discover(req):
    return web.json_response(await Hue.discover())


@routes.post("/api/hue/pair")
async def hue_pair(req):
    import ipaddress
    try:
        ip = ipaddress.ip_address(str((await req.json()).get("ip", "")).strip())
    except ValueError:
        raise RuntimeError("That is not a valid IP address")
    if not ip.is_private:
        raise RuntimeError("The Hue Bridge must be on your own network")
    await core.hue.stop()
    await core.hue.pair(str(ip))
    return web.json_response({})


@routes.post("/api/hue/area")
async def hue_area(req):
    await core.hue.switch((await req.json()).get("id"))
    return web.json_response({})


def redirect_uri(req):
    return f"{"https" if req.secure else "http"}://{req.host}/spotify/callback"


@routes.post("/api/spotify/login")
async def sp_login(req):
    cid = str((await req.json()).get("client_id", "")).strip()
    if len(cid) != 32 or not cid.isalnum():
        raise RuntimeError("A Client ID has 32 letters and digits")
    core.cfg["spotify"]["client_id"] = cid
    core.save()
    return web.json_response({"url": core.sp.login_url(redirect_uri(req))})


@routes.post("/api/spotify/forget")
async def sp_forget(req):
    core.sp.forget()
    return web.json_response({})


@routes.get("/spotify/callback")
async def sp_callback(req):
    if "code" in req.query:
        await core.sp.callback(req.query.get("state", ""), req.query["code"])
    raise web.HTTPFound("/")


@routes.get("/api/wave")
async def wave_get(req):
    return web.json_response(await asyncio.to_thread(core.wave))


@routes.post("/api/cover")
async def cover_add(req):
    """Picture for what is playing on the PC, e.g. from a YouTube video."""
    raw = bytearray()
    async for part in req.content.iter_chunked(1 << 16):
        raw += part
        if len(raw) > 1 << 21:
            raise web.HTTPRequestEntityTooLarge(1 << 21, len(raw))
    try:
        mid = req.query.get("id", "")[:40]
        if core.sp.here and core.sp.here["id"] == mid:
            jpeg = await asyncio.to_thread(cover, bytes(raw))
            core.sp.set_art(mid, jpeg, await asyncio.to_thread(art_palette, jpeg))
        else:
            await asyncio.to_thread(core.media.set_art, mid, bytes(raw), art_palette)
    except (ValueError, OSError, SyntaxError):
        raise RuntimeError("This picture can't be used")
    return web.json_response({})


@routes.get("/api/cover")
async def cover_get(req):
    v = req.query.get("v")
    art = core.sp.art if v == core.sp.tag else core.sp.web if v == core.sp.web_tag else core.media.art
    if not art:
        raise web.HTTPNotFound
    return web.Response(body=art, content_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@routes.post("/api/plan")
async def plan_add(req):
    """Analysis from Spotify, passed on by the PC program."""
    raw = bytearray()
    async for part in req.content.iter_chunked(1 << 16):
        raw += part
        if len(raw) > 1 << 22:
            raise web.HTTPRequestEntityTooLarge(1 << 22, len(raw))
    try:
        j = json.loads(raw)
        if core.s["spotify_data"]:
            await asyncio.to_thread(core.plans.add, j["id"], j["a"], core.s["remember"])
    except (ValueError, KeyError, TypeError, IndexError):
        raise RuntimeError("This analysis can't be used")
    return web.json_response({})


@routes.post("/api/player")
async def player(req):
    j = await req.json()
    act, val = str(j.get("action")), j.get("value")
    if core.media.shown(time.monotonic(), core.sp.playing):  # a video in the browser: Windows controls it
        if act not in ("play", "pause", "seek") or act == "seek" and not isinstance(val, (int, float)):
            raise RuntimeError("That button only works for Spotify")
        if core.agent_ws is None:
            raise RuntimeError("The PC program is not running")
        await core.agent_ws.send_json(
                {"media": {"action": act, "value": float(val) if act == "seek" else None,
                "id": core.media.cur["id"]}})
        return web.json_response({})
    # Spotify on your PC: Windows controls it, without web API
    if act != "song" and core.sp.at_pc(time.monotonic()) and core.agent_ws is not None:
        num = isinstance(val, (int, float)) and not isinstance(val, bool) and 0 <= val < 36000
        if not (act in ("play", "pause", "next", "previous") or act == "seek" and num
                or act == "shuffle" and isinstance(val, bool)
                or act == "repeat" and val in ("off", "context", "track")):
            raise RuntimeError("Unknown button")
        await core.agent_ws.send_json({"song": {"action": act, "value": val}})
        return web.json_response({})
    await core.sp.control(act, val)
    return web.json_response({})


@routes.get("/api/library")
async def lib_list(req):
    L = core.lib.listing()
    if core.s["lookup"]:  # more precise genres, if they have been looked up
        for t in L:
            t["tags"] = [n for n, _ in core.names.of(t["artist"].split(",")[0].strip(), "", t["title"])[:2]]
    return web.json_response(L)


@routes.get("/api/library/song")
async def lib_song(req):
    """Course of a song: waveform, build-ups, drops and breaks."""
    e = core.lib.items.get(req.query.get("id", ""))
    if e is None:
        raise web.HTTPNotFound
    return web.json_response(await asyncio.to_thread(core.course, e))


@routes.post("/api/library/scan")
async def lib_scan(req):
    if not core.lib.music or not os.path.isdir(core.lib.music):
        raise RuntimeError("Choose a music folder first")
    core.spawn(asyncio.to_thread(core.lib.scan))
    return web.json_response({})


@routes.get("/api/folders")
async def folders(req):
    """Folders on the server, for choosing the music folder. Only shows folder names and how much music is in them."""
    return web.json_response(await asyncio.to_thread(browse, req.query.get("path") or core.lib.music or MUSIC))


@routes.post("/api/music")
async def music_set(req):
    path = os.path.normpath(str((await req.json()).get("path", "")).strip())
    if not os.path.isabs(path) or not await asyncio.to_thread(os.path.isdir, path):
        raise RuntimeError("That folder does not exist on the server")
    core.cfg["music"] = core.lib.music = path
    core.save()
    core.spawn(asyncio.to_thread(core.lib.scan))
    return web.json_response({})


@routes.get("/api/access")
async def access(req):
    """The access code, to add another device. Only for someone who is already signed in."""
    return web.json_response({"code": core.cfg["key"]}, headers={"Cache-Control": "no-store"})


def the_keys():
    """What you need for a full copy: the links with Hue and Spotify, the access code and the music folder."""
    return dict(hue=core.cfg["hue"], spotify=core.cfg["spotify"], key=core.cfg["key"],
            music=core.cfg.get("music") or "")


@routes.post("/api/export")
async def export(req):
    """keys: a full copy, keys included. looks: only moods and colours, for sharing."""
    what = (await req.json()).get("what")
    if what not in ("keys", "looks"):
        raise RuntimeError("Unknown export")
    d = dict(app="licht-show", version=VERSION, settings={}, presets=core.cfg["presets"],
            palettes=core.cfg["palettes"])
    if what == "keys":
        d.update(settings={k: v for k, v in core.whole().items() if k not in ("running", "panic")},
                stages=core.stages.all, keys=the_keys())
    return web.json_response(d, headers={"Cache-Control": "no-store"})


async def take_keys(d):
    """Restores the links from a full copy. Everything is checked; if anything is wrong, nothing changes."""
    import ipaddress
    text = lambda v, rule: isinstance(v, str) and re.fullmatch(rule, v)
    h, p = d.get("hue"), d.get("spotify")
    h, p = h if isinstance(h, dict) and h.get("user") else None, p if isinstance(p,
            dict) and p.get("refresh") else None
    try:
        ok = not h or (ipaddress.ip_address(str(h.get("ip"))).is_private and text(h["user"], r"[\w-]{8,100}")
                and text(h.get("clientkey"), r"[0-9A-Fa-f]{32}")
                       and text(h.get("cert"), r"[0-9a-f]{64}") and text(h.get("app_id"), r"[\w-]{8,100}"))
    except ValueError:
        ok = False
    if not ok or p and not (text(p.get("client_id"), r"[0-9A-Za-z]{32}") and text(p["refresh"], r"[\w.-]{20,1000}")):
        raise RuntimeError("The keys in this file are damaged")
    if text(d.get("key"), r"[\w-]{8,64}"):
        core.cfg["key"] = d["key"]
    if isinstance(d.get("music"), str) and d["music"] and os.path.isdir(d["music"]):
        core.cfg["music"] = core.lib.music = d["music"]
    now = core.cfg["spotify"]
    # Spotify renews this key: a working link is always newer than the copy
    if p and not (now.get("refresh") and now.get("client_id") == p["client_id"]):
        now.clear()
        now.update(client_id=p["client_id"], refresh=p["refresh"], scope=str(p.get("scope", "")))
        core.sp.token, core.sp.exp = None, 0
        core.sp.wake.set()
    if h:
        await core.hue.stop()
        core.cfg["hue"].clear()
        core.cfg["hue"].update({k: h[k] for k in ("ip", "user", "clientkey", "cert", "app_id")},
                area=str(h.get("area") or ""),
                               off=[str(q) for q in h["off"]][:200] if isinstance(h.get("off"), list) else [])
        core.hue.areas, core.hue.channels, core.hue.status, core.cfg["setup"] = [], [], "klaar", True
        core.save()
        try:
            await core.hue.load()
        except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError):
            # the bridge is not there now: the show tries again later by itself
            pass


async def body(req, most):
    """The body of a request that may be larger than the rest, but never larger than most bytes."""
    raw = b""
    async for part in req.content.iter_chunked(1 << 16):
        raw += part
        if len(raw) > most:
            raise RuntimeError("This file is too large")
    return raw


@routes.get("/api/stages")
async def stages_get(req):
    """Your own stages. The page fetches them as soon as stages in the state changes."""
    return web.json_response(dict(rev=core.stages.rev, max=stages.MAX, stages=core.stages.all),
            headers={"Cache-Control": "no-store"})


@routes.post("/api/stages")
async def stages_put(req):
    """Saves a stage from the builder or from someone else's file, after checking it. ?id= replaces an existing
    stage."""
    id = core.stages.put(stages.read(await body(req, stages.SIZE)), req.query.get("id"))
    return web.json_response(dict(id=id, rev=core.stages.rev, stage=core.stages.all[id]))


@routes.post("/api/stages/remove")
async def stages_remove(req):
    d = stages.read(await body(req, 1000))
    id = d.get("id") if isinstance(d, dict) and isinstance(d.get("id"), str) else ""
    core.stages.remove(id)
    if core.s["stage"]["set"] == id:  # the stage that was there is gone: back to the club
        core.s["stage"] = {**core.s["stage"], "set": "club"}
        core.save()
    return web.json_response(dict(rev=core.stages.rev))


@routes.get("/api/backup")
async def backup(req):
    """Settings and moods, without keys or links."""
    d = dict(app="licht-show", version=VERSION,
            settings={k: v for k, v in core.whole().items() if k not in ("running", "panic", "device")},
            presets=core.cfg["presets"], palettes=core.cfg["palettes"], stages=core.stages.all)
    return web.json_response(d, headers={"Content-Disposition": 'attachment; filename="licht-show-settings.json"'})


@routes.post("/api/backup")
async def restore(req):
    try:
        # with twenty own stages in it, it no longer fits within the normal limit
        d = json.loads(await body(req, 1 << 21))
    except (ValueError, RecursionError):
        d = None
    if not isinstance(d, dict) or d.get("app") != "licht-show" or not isinstance(d.get("settings"), dict):
        raise RuntimeError("This is not a settings file of this app")
    if isinstance(d.get("keys"), dict):
        await take_keys(d["keys"])
    v = {k: v for k, v in clean(d["settings"]).items() if k not in ("running", "panic")}
    on = v.pop("focus", core.s["focus"])
    core.focus(False)
    core.take(v)
    core.focus(on)
    for name, p in list((d.get("presets") if isinstance(d.get("presets"), dict) else {}).items())[:30]:
        if isinstance(p, dict) and str(name).strip():
            core.cfg["presets"][str(name).strip()[:30]] = {**LOOK, **{k: v for k, v in clean(p).items() if k in LOOK}}
    core.cfg["palettes"] = palettes({**core.cfg["palettes"], **palettes(d.get("palettes"))})
    lost = (len(d["stages"]) if isinstance(d.get("stages"), dict) else 0) - core.stages.merge(d.get("stages"))
    core.save()
    return web.json_response(dict(lost=lost))  # this many own stages no longer fitted, or were broken


def weight(path):
    """How much space a folder takes, in bytes."""
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path)
            for f in fs if os.path.exists(os.path.join(r, f)))


def stored():
    """How much space everything takes, in bytes: the analyses of your own files, what was learned by listening, and
    the whole data folder."""
    out = dict(files=0, heard=0)
    for e in list(core.lib.items.values()):
        k = {"bestand": "files", "spotify": "heard"}.get(e.meta["source"])
        for f in (e.path, e.path[:-4] + ".json") if k and e.path else ():
            out[k] += os.path.getsize(f) if os.path.exists(f) else 0
    return dict(out, all=weight(config.DATA))


@routes.get("/api/about")
async def about(req):
    """Technical details for the bottom of the settings. No keys."""
    n = collections.Counter(e.meta["source"] for e in core.lib.items.values())
    return web.json_response(dict(version=VERSION, analysis=REV, python=sys.version.split()[0], port=PORT,
            bridge=core.cfg["hue"].get("ip"), uptime=int(time.time() - core.t0),
                                  data=config.DATA, size=await asyncio.to_thread(stored), files=n["bestand"],
                                      heard=n["spotify"], genres=len(core.names.tags), lyrics=len(core.lyrics.songs)))


@routes.post("/api/clear")
async def clear(req):
    """Deletes stored analyses. Your own files are analysed again right away; what you listened to, the app learns
    again when you play it."""
    what = (await req.json()).get("what")
    if what in ("files", "heard"):
        await asyncio.to_thread(core.lib.clear, "bestand" if what == "files" else "spotify")
        if what == "files":
            async def again():
                while core.lib.busy:  # let a running round finish first
                    await asyncio.sleep(1)
                await asyncio.to_thread(core.lib.scan)
            core.spawn(again())
    else:
        raise RuntimeError("Unknown button")
    return web.json_response({})


@routes.post("/api/library/remove")
async def lib_remove(req):
    core.lib.remove(str((await req.json()).get("id")))
    return web.json_response({})


HIDDEN = {"proc", "sys", "dev", "etc", "usr", "bin", "sbin", "lib", "lib64", "boot", "run", "app", "tmp", "var",
        "root", "opt", "srv",
          "Windows", "Program Files", "Program Files (x86)", "ProgramData", "$Recycle.Bin",
              "System Volume Information"}


def browse(path):
    path = os.path.normpath(path)
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    top, out, songs = os.path.dirname(path) == path, [], 0
    try:
        for q in sorted(os.scandir(path), key=lambda q: q.name.lower()):
            if q.name.startswith(".") or top and q.name in HIDDEN:
                continue
            if q.is_dir():
                out.append(q.name)
            elif q.name.lower().endswith(EXT):
                songs += 1
    except OSError:
        raise RuntimeError("The server may not open that folder")
    return dict(path=path, parent=None if top else os.path.dirname(path), folders=out[:500], songs=songs)


def home_made(crt, key):
    """The same certificate as openssl makes, for computers without openssl (Windows)."""
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import rsa
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name, now = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "lichtshow")]), datetime.datetime.now(
            datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(
            x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650))
         .add_extension(x509.SubjectAlternativeName([x509.DNSName("lichtshow.local")]), False).sign(k,
             hashes.SHA256()))
    with open(key, "wb") as f:
        f.write(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.TraditionalOpenSSL, ser.NoEncryption()))
    with open(crt, "wb") as f:
        f.write(c.public_bytes(ser.Encoding.PEM))


def certificate():
    crt, key = os.path.join(config.DATA, "cert.pem"), os.path.join(config.DATA, "key.pem")
    if not os.path.exists(crt):
        if os.name == "nt":
            home_made(crt, key)
        else:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650", "-subj",
                            "/CN=lichtshow", "-addext", "subjectAltName=DNS:lichtshow.local", "-keyout", key, "-out",
                                crt],
                           check=True, capture_output=True)
        os.chmod(key, 0o600)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(crt, key)
    return c


async def local(app):
    """Everything on one PC (start-windows.ps1): the page over plain http that only this PC can reach, so the browser
    doesn't warn, and https for the sound program, or for phones on the same network when PHONE=1."""
    run = web.AppRunner(app, access_log=None, shutdown_timeout=3)
    await run.setup()
    await web.TCPSite(run, "0.0.0.0" if os.environ.get("PHONE") == "1" else "127.0.0.1", PORT,
            ssl_context=certificate()).start()
    await web.TCPSite(run, "127.0.0.1", PORT + 1).start()
    with open(os.path.join(config.DATA, "cert.pem"), encoding="utf8") as f:
        cert = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest()
    # the sound program on this same PC needs no pairing
    with open(os.path.join(config.DATA, "pc.json"), "w", encoding="utf8") as f:
        json.dump(dict(server=f"127.0.0.1:{PORT}", key=core.cfg["key"], cert=cert), f)
    try:
        await asyncio.Event().wait()
    finally:
        await run.cleanup()


async def newcomers():
    """New songs in the music folder are learned by themselves, without a restart or a button."""
    while True:
        await asyncio.sleep(600)
        if not core.lib.busy:
            await asyncio.to_thread(core.lib.scan, 60)


async def tidy():
    """Once a minute, everything that is no longer needed goes back to the system."""
    while True:
        await asyncio.sleep(60)
        await asyncio.to_thread(core.lib.tidy)


async def on_start(app):
    for loop in (core.lights, core.genre_loop, core.names_loop, core.calib_loop, core.hue_loop, core.matcher,
            core.broadcast, core.sp.run, newcomers, tidy):
        core.spawn(core.keep(loop))
    core.spawn(asyncio.to_thread(core.lib.scan))
    core.spawn(asyncio.to_thread(Demo.load))
    if core.cfg["hue"].get("user") and not SIM:
        async def first():
            try:
                await core.hue.load()
            except Exception as e:
                core.hue.status = f"can't reach the bridge ({type(e).__name__})"
        core.spawn(first())


async def on_stop(app):
    for t in list(core.tasks):
        t.cancel()
    await core.hue.stop()
    core.lib.close()


def site():
    """The web server itself, with nothing running in the background yet."""
    app = web.Application(middlewares=[guard], client_max_size=1 << 16)
    app.add_routes(routes)
    app.router.add_static("/static", os.path.join(HERE, "static"))

    async def fresh(req, resp):  # after an update, never mix new and old files
        if req.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-cache"
    app.on_response_prepare.append(fresh)
    return app


def main():
    global core
    memory.lean()
    core = Core()
    app = site()
    app.on_startup.append(on_start)
    app.on_shutdown.append(on_stop)
    if os.environ.get("LOCAL") == "1":
        try:
            asyncio.run(local(app))
        except KeyboardInterrupt:
            pass
        return
    http = os.environ.get("PLAIN_HTTP") == "1"  # only for testing locally
    print(f"Access code: {core.cfg["key"]}", flush=True)
    web.run_app(app, host="127.0.0.1" if http else "0.0.0.0", port=PORT, ssl_context=None if http else certificate(),
                access_log=None, shutdown_timeout=3)


if __name__ == "__main__":
    main()
