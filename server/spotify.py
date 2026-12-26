"""Which song is playing in Spotify? Windows tells the PC program itself (title, cover, position) and controls the
player. Spotify's web API is only there for music on another device, such as your phone: sign in with PKCE,
without client secret."""
import asyncio
import base64
import colorsys
import hashlib
import io
import math
import secrets
import time
from urllib.parse import urlencode, urlparse

import aiohttp
import numpy as np
from PIL import Image

import credits

# title and id must both stay unchanged this long before the app combines them; when skipping quickly they get
# crossed
SETTLE = 1.2
REPAIR = 3.0  # an id that keeps differing for this long (s) replaces the one the song started with
WHO = 3.0  # so long (s) after a song started, Spotify surely knows which one it is
HERE = 6  # a message from the PC program is valid for this long (s)
AUTH = "https://accounts.spotify.com"


def art_palette(data, k=3):
    """The colours you really see on an album cover, at full brightness for lamps. Every pixel counts according to
    how colourful and light it is. A small or dark spot does not count: blown up into a bright lamp it seems a
    colour that is not on it."""
    im = np.asarray(Image.open(io.BytesIO(data)).convert("RGB").resize((96, 96)), dtype=float) / 255
    px = im.reshape(-1, 3)
    v = px.max(1)
    d = v - px.min(1)
    s = d / np.maximum(v, 1e-6)
    r, g, b = px.T
    dd = np.maximum(d, 1e-6)
    h = np.where(v == r, (g - b) / dd % 6, np.where(v == g, (b - r) / dd + 2, (r - g) / dd + 4)) / 6
    w = np.where((s > 0.22) & (v > 0.18), (s * v) ** 1.5, 0.0)
    hist = np.bincount((h * 72).astype(int) % 72, w, 72)
    hist = sum(np.roll(hist, i) * q for i, q in zip(range(-2, 3), (0.25, 0.75, 1, 0.75, 0.25)))
    out, left = [], hist.copy()
    if w.sum() > 0.002 * len(px):
        while len(out) < k and left.max() > 0.15 * hist.max():
            top = int(left.argmax())
            near = np.abs((h - (top + 0.5) / 72 + 0.5) % 1 - 0.5) < 0.05
            mean = float((((h[near] - top / 72 + 0.5) % 1 - 0.5) * w[near]).sum() / max(w[near].sum(), 1e-9))
            sat = float((s[near] * w[near]).sum() / max(w[near].sum(), 1e-9))
            out.append(((top / 72 + mean) % 1, min(1, sat * 1.3 + 0.15)))
            left[[(top + i) % 72 for i in range(-6, 7)]] = 0
    if not out:
        return [(1.0, 0.75, 0.5), (0.6, 0.75, 1.0)]  # black-and-white cover: warm and cool white
    if len(out) == 1:
        out.append(((out[0][0] + 0.08) % 1, out[0][1]))
    return [colorsys.hsv_to_rgb(h, s, 1) for h, s in out[:k]]


def song_key(name, artist):
    """Same song? Windows and the web API do not always write the artists equally fully."""
    return " ".join((name or "").lower().split()), (artist or "").split(",")[0].strip().lower()


class Spotify:
    """cfg: client_id, refresh. `track` = None or dict with id, name, artist, duration, art."""

    def __init__(self, cfg, save):
        self.cfg, self.save = cfg, save
        self.token, self.exp, self.pending = None, 0, {}
        self.track = None
        self.playing = False
        self.pos = 0.0
        self.pos_t = 0.0
        self.palette, self.status = None, "not linked"
        self.seen = 0  # counts successful measurements
        self.shuffle, self.repeat = False, "off"
        self.exact_t, self.ask_t = -99.0, 0.0  # last exact position from the Spotify extension
        self.here, self.here_t, self.new_key = None, -99.0, None  # what Windows says about Spotify on the PC
        self.block = 0.0  # until then Spotify wants no more requests
        # last song id from the Spotify extension, since when, and since when this title has been there
        self.real, self.real_t, self.track_t = None, -99.0, -99.0
        self.art, self.tag, self.pic = None, "", None  # cover from Windows, and which song it belongs to
        self.web, self.web_tag = None, ""  # cover from the web API
        self.find = lambda name, artist, dur, real: real  # finds the id under which a song is already known
        self.wake = asyncio.Event()  # after a button, check again right away what is playing

    def login_url(self, redirect):
        ver, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
        self.pending = {state: (ver, redirect, time.monotonic())}
        ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
        return f"{AUTH}/authorize?" + urlencode(dict(
            client_id=self.cfg["client_id"], response_type="code", redirect_uri=redirect, state=state,
            scope="user-read-playback-state user-modify-playback-state", code_challenge_method="S256",
                code_challenge=ch))

    async def _token(self, form):
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.post(f"{AUTH}/api/token", data={"client_id": self.cfg["client_id"], **form}) as r:
                d = await r.json(content_type=None)
                if r.status != 200:
                    if d.get("error") == "invalid_grant":
                        self.cfg["refresh"] = None
                        self.save()
                    raise RuntimeError(f"Spotify refused the sign-in ({d.get("error", r.status)})")
        self.token, self.exp = d["access_token"], time.monotonic() + d["expires_in"] - 60
        if d.get("scope"):
            self.cfg["scope"] = d["scope"]
        if d.get("refresh_token"):
            self.cfg["refresh"] = d["refresh_token"]
            self.save()

    async def callback(self, state, code):
        p = self.pending.pop(state, None)
        if not p or time.monotonic() - p[2] > 600:
            raise RuntimeError("The sign-in expired, try again")
        await self._token(dict(grant_type="authorization_code", code=code, redirect_uri=p[1], code_verifier=p[0]))
        self.status = "gekoppeld"

    def forget(self):
        """Unlinks the account: the keys are gone, here and on disk."""
        for k in ("refresh", "scope", "client_id"):
            self.cfg[k] = None if k == "refresh" else ""
        self.token, self.exp, self.pending = None, 0, {}
        self.web, self.web_tag = None, ""
        self.save()

    # --- what Windows says -------------------------------------------------
    def local(self, m, now):
        """Message from the PC program about the Spotify app on that PC; without title = Spotify is not open there."""
        num = lambda k: float(m[k]) if isinstance(m.get(k),
                (int, float)) and math.isfinite(m[k]) and 0 <= m[k] < 1e5 else 0.0
        name, artist = str(m.get("title") or "")[:200], str(m.get("artist") or "")[:200]
        if not name:
            self.here = None
            return
        on, key = m.get("playing") is True, song_key(name, artist)
        same = bool(self.track) and song_key(self.track["name"], self.track["artist"]) == key
        self.here, self.here_t = dict(id=str(m.get("id"))[:40], key=key, playing=on), now
        if not on and not same:
            return  # paused on the PC, and something else is playing on another device
        self.status = "gekoppeld"
        self.shuffle, self.repeat = m.get("shuffle") is True, m.get("repeat") if m.get("repeat") in ("context",
                "track") else "off"
        pos, dur = num("pos"), num("dur")
        if not same or abs(self.track["dur"] - dur) > 3 and dur:
            # title and id arrive separately. Only if the id has certainly changed since the previous song does it
            # belong to this title
            old = (self.track or {}).get("real")
            real, self.track_t = self.real if self.real and (old
                    or not self.track) and self.real != old and now - self.real_t < 3 else None, now
            self.track = dict(
                    id=self.find(name, artist, dur, real)
                    or "pc" + hashlib.sha256("|".join(key).encode()).hexdigest()[:16],
                    real=real, name=name,
                              lead=artist.split(",")[0].strip(), album=str(m.get("album") or "")[:200],
                                  artist=artist, dur=dur, art=None)
            self.palette = None
            self.exact_t = -99.0
            self._dress()
        # the extension knows the position more precisely, but pause counts right away
        if on != self.playing or now - self.exact_t > 4:
            self.playing, self.pos, self.pos_t = on, pos, now
            self.seen += 1

    def set_art(self, mid, jpeg, palette):
        self.art, self.tag, self.pic, self.pic_pal = jpeg, hashlib.sha256(jpeg).hexdigest()[:12], mid, palette
        self._dress()

    def _dress(self):
        """Cover and colours for the song, as soon as they are there."""
        if (self.track and self.here and self.pic == self.here["id"]
                and song_key(self.track["name"], self.track["artist"]) == self.here["key"]):
            self.track["art"], self.palette = "/api/cover?v=" + self.tag, self.pic_pal

    def at_pc(self, now):
        """Is Spotify playing or paused on the PC? Then the web API is not needed at all."""
        return (self.here is not None and now - self.here_t < HERE and bool(self.track)
                and song_key(self.track["name"], self.track["artist"]) == self.here["key"])

    def linked(self, now):
        """Weten we of Spotify speelt?"""
        return bool(self.cfg.get("refresh")) or self.at_pc(now)

    def _wait(self, r):
        """Spotify asks to stop for a while. Whoever keeps asking has to wait longer each time."""
        try:
            sec = int(r.headers.get("Retry-After", 30))
        except ValueError:
            sec = 30
        self.block = time.monotonic() + max(5, sec) + 1
        self.status = "too many requests, waiting a moment"

    @property
    def can_control(self):
        return bool(self.cfg.get("refresh")) and "user-modify-playback-state" in self.cfg.get("scope", "")

    async def control(self, action, value=None):
        """Player buttons. Gives an understandable error if Spotify refuses."""
        calls = {"play": ("PUT", "play", {}), "pause": ("PUT", "pause", {}), "next": ("POST", "next", {}),
                "previous": ("POST", "previous", {})}
        if (action == "seek" and isinstance(value, (int, float)) and not isinstance(value, bool)
                and 0 <= value < 36000):
            call = ("PUT", "seek", {"position_ms": int(value * 1000)})
        elif action == "shuffle" and isinstance(value, bool):
            call = ("PUT", "shuffle", {"state": "true" if value else "false"})
        elif action == "repeat" and value in ("off", "context", "track"):
            call = ("PUT", "repeat", {"state": value})
        elif action == "song" and isinstance(value, str) and len(value) == 22 and value.isascii() and value.isalnum():
            call = ("PUT", "play", {})
        elif action in calls:
            call = calls[action]
        else:
            raise RuntimeError("Unknown button")
        if not self.can_control:
            raise RuntimeError("Reconnect Spotify in Settings so the app may control it too")
        if time.monotonic() < self.block:
            raise RuntimeError("Too many requests, try again in a moment")
        if time.monotonic() > self.exp:
            await self._token(dict(grant_type="refresh_token", refresh_token=self.cfg["refresh"]))
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
            async with s.request(call[0], "https://api.spotify.com/v1/me/player/" + call[1], params=call[2],
                                 json={"uris": ["spotify:track:" + value]} if action == "song" else None,
                                 headers={"Authorization": f"Bearer {self.token}"}) as r:
                if r.status == 404:
                    raise RuntimeError("Spotify is not open anywhere. Start a song in Spotify first")
                if r.status == 403:
                    raise RuntimeError(
                            "Spotify does not allow this right now (it needs Premium, or the button does not work "
                            "here)")
                if r.status == 429:
                    self._wait(r)
                    raise RuntimeError("Too many requests, try again in a moment")
                if r.status >= 400:
                    raise RuntimeError(f"Spotify replied with error {r.status}")
        if action in ("play", "pause"):
            self.pos, self.pos_t, self.playing = self.position(time.monotonic()), time.monotonic(), action == "play"
        elif action in ("seek", "song"):
            self.pos, self.pos_t = float(value) if action == "seek" else 0.0, time.monotonic()
        elif action == "shuffle":
            self.shuffle = value
        elif action == "repeat":
            self.repeat = value
        self.wake.set()

    def position(self, now):
        """Position in the song (s) according to Spotify's clock."""
        return self.pos + (now - self.pos_t if self.playing else 0)

    def exact(self, tid, pos, playing, now):
        """State straight from the Spotify app on your PC: more accurate and faster than the web API."""
        new, self.real = tid != self.real, tid
        if new:
            self.real_t = now
        # both unchanged for a while: then they belong together
        steady = min(now - self.real_t, now - self.track_t)
        if (self.at_pc(now) and self.track.get("real") != tid
                and steady >= (SETTLE if self.track.get("real") is None else REPAIR)):
            self.track["real"] = tid
            self.track["id"] = self.find(self.track["name"], self.track["artist"], self.track["dur"], tid) or tid
        if not self.track or tid not in (self.track["id"], self.track.get("real")):
            if new and now - self.ask_t > 3:  # new song: ask once, and never keep insisting
                self.ask_t = now
                self.wake.set()
            return
        if not 0 <= pos <= self.track["dur"] + 5:
            return
        self.pos, self.pos_t, self.playing, self.exact_t = pos, now, playing, now
        self.seen += 1

    async def poll(self):
        now = time.monotonic()
        if self.at_pc(now) and self.here["playing"]:  # Windows already says it, faster and without internet
            t = self.track
            if self.cfg.get("refresh") and now > self.block and not t.get("people") and t.get("asked", 0) < 2 \
                    and now - self.track_t > WHO * (1 + 4 * t.get("asked", 0)):
                t["asked"] = t.get("asked", 0) + 1
                await self.credit(t)
            return 2
        if not self.cfg.get("refresh"):
            if self.track and now - self.here_t > HERE:
                self.track, self.palette, self.playing, self.status = None, None, False, "not linked"
            return 2
        if now < self.block:
            # past the end: it is certainly no longer this song
            if self.track and self.position(now) > self.track["dur"] + 3:
                self.track, self.palette, self.playing = None, None, False
            return min(2, self.block - now)
        if time.monotonic() > self.exp:
            await self._token(dict(grant_type="refresh_token", refresh_token=self.cfg["refresh"]))
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
            t0 = time.monotonic()
            async with s.get("https://api.spotify.com/v1/me/player",
                             headers={"Authorization": f"Bearer {self.token}"}) as r:
                if r.status == 204 and self.at_pc(time.monotonic()):  # paused on the PC
                    return 6
                if r.status == 204:
                    self.playing, self.track, self.palette, self.status = False, None, None, "nothing is playing"
                    return 5
                if r.status == 429:
                    self._wait(r)
                    return 2
                if r.status == 401:
                    self.exp = 0
                    return 1
                if r.status != 200:
                    self.status = f"Spotify replied with error {r.status}"
                    return 10
                d = await r.json()
            t1, it = time.monotonic(), d.get("item")
            if self.at_pc(t1) and self.here["playing"]:  # meanwhile it started on the PC
                return 2
            if not it or it.get("type") != "track":
                self.track, self.palette, self.playing = None, None, False
                return 5
            self.status = "gekoppeld"
            lead = it["artists"][0]["name"] if it["artists"] else ""
            tid = self.find(it["name"], lead, it["duration_ms"] / 1000, it.get("id")) or it.get("id") or it["uri"]
            if not self.track or self.track["id"] != tid or t1 - self.exact_t > 4:
                self.playing, self.pos, self.pos_t = d["is_playing"], d["progress_ms"] / 1000, (t0 + t1) / 2
                self.seen += 1
            self.shuffle, self.repeat = bool(d.get("shuffle_state")), d.get("repeat_state") or "off"
            if not self.track or self.track["id"] != tid:
                imgs = it["album"].get("images") or []
                art = next((i["url"] for i in imgs if 200 <= (i.get("width") or 0) <= 400),
                        imgs[0]["url"] if imgs else None)
                self.track = dict(id=tid, real=it.get("id"), name=it["name"],
                        lead=it["artists"][0]["name"] if it["artists"] else "", album=it["album"].get("name", ""),
                        artist=", ".join(a["name"] for a in it["artists"]),
                                  dur=it["duration_ms"] / 1000, art=None, link=it.get("id"),
                        people=credits.spotify(it["artists"]))
                self.palette = None
                host = urlparse(art).hostname if art else None
                if host and (host.endswith(".scdn.co") or host.endswith(".spotifycdn.com")):
                    async with s.get(art) as r:
                        if r.status == 200:
                            pic = await r.read()
                            self.palette = await asyncio.to_thread(art_palette, pic)
                            # the page gets it from this server, so your browser never contacts Spotify's
                            self.web, self.web_tag = pic, hashlib.sha256(pic).hexdigest()[:12]
                            self.track["art"] = "/api/cover?v=" + self.web_tag
            left = self.track["dur"] - self.pos
            return 5 if self.playing and left > 6 else max(1.5, left + 0.5) if self.playing else 6

    async def credit(self, t):
        """Windows names only the first artist. With an account linked, Spotify is asked once per song who else is on
        it."""
        if time.monotonic() > self.exp:
            await self._token(dict(grant_type="refresh_token", refresh_token=self.cfg["refresh"]))
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
            async with s.get("https://api.spotify.com/v1/me/player",
                             headers={"Authorization": f"Bearer {self.token}"}) as r:
                if r.status == 429:
                    return self._wait(r)
                if r.status == 401:
                    self.exp = 0
                if r.status != 200:
                    return
                it = (await r.json()).get("item") or {}
        who = credits.spotify(it.get("artists"))
        if who and song_key(it.get("name"), who[0]["name"]) == song_key(t["name"], t["artist"]):
            t["people"], t["link"] = who, it.get("id")

    async def run(self):
        while True:
            try:
                wait = await self.poll()
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                self.status, wait = "can't reach Spotify", 10
            except (RuntimeError, KeyError, ValueError) as e:
                self.status, wait = str(e), 15
            try:
                await asyncio.wait_for(self.wake.wait(), wait)
                await asyncio.sleep(0.4)  # Spotify needs a moment before the new song is right
            except asyncio.TimeoutError:
                pass
            self.wake.clear()
