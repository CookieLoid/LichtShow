"""Philips Hue: koppelen en streamen via de Entertainment API (DTLS via openssl)."""
import asyncio
import hashlib
import os
import ssl
import struct
import time

import aiohttp


class HueError(Exception):
    pass


def packet(seq, area, colours):
    """HueStream v2-pakket. `colours` = [(kanaal-id, (r, g, b))] met waarden 0..1."""
    out = b"HueStream\x02\x00" + bytes([seq & 255]) + b"\x00\x00\x00\x00" + area.encode()
    for cid, c in colours[:20]:
        out += struct.pack(">BHHH", cid, *(int(max(0.0, min(1.0, float(v))) * 65535) for v in c))
    return out


class Hue:
    """cfg: ip, user, clientkey, app_id, cert (sha256), area. Alles wordt door de server bewaard."""

    def __init__(self, cfg, save, port=2100, https=443):
        self.cfg, self.save, self.port, self.https = cfg, save, port, https
        self.channels, self.areas, self.lamps, self.names = [], [], [], {}
        self.lock, self.checked = asyncio.Lock(), 0.0       # starten, stoppen en wisselen nooit door elkaar
        self.proc, self.seq, self.retry_at = None, 0, 0.0
        self.status = "not paired" if not cfg.get("user") else "klaar"

    async def _req(self, method, path, body=None):
        fp = aiohttp.Fingerprint(bytes.fromhex(self.cfg["cert"]))  # vastgezet bij het koppelen
        hdr = {"hue-application-key": self.cfg["user"]} if self.cfg.get("user") else {}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as s:
            async with s.request(method, f"https://{self.cfg['ip']}:{self.https}{path}", json=body, headers=hdr,
                    ssl=fp) as r:
                if r.status >= 400:
                    raise HueError(f"The Hue Bridge replied with error {r.status}")
                return await r.json(content_type=None), r.headers

    @staticmethod
    async def discover():
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as s:
            async with s.get("https://discovery.meethue.com/") as r:
                return [b["internalipaddress"] for b in await r.json(content_type=None)]

    async def pair(self, ip):
        pem = await asyncio.to_thread(ssl.get_server_certificate, (ip, self.https), timeout=6)
        self.cfg.update(ip=ip, cert=hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest(), user=None)
        data, _ = await self._req("POST", "/api", {"devicetype": "lichtshow#server", "generateclientkey": True})
        res = data[0]
        if "error" in res:
            if res["error"].get("type") == 101:
                raise HueError("First press the button on the Hue Bridge, then try again within 30 seconds.")
            raise HueError(res["error"].get("description", "Pairing failed"))
        self.cfg.update(user=res["success"]["username"], clientkey=res["success"]["clientkey"])
        _, h = await self._req("GET", "/auth/v1")
        self.cfg["app_id"] = h.get("hue-application-id") or self.cfg["user"]
        self.status = "klaar"
        self.save()
        await self.load()

    async def load(self):
        data, _ = await self._req("GET", "/clip/v2/resource/entertainment_configuration")
        try:            # hoe de lampen heten; lukt dat niet, dan krijgen ze een nummer
            dev, _ = await self._req("GET", "/clip/v2/resource/device")
            self.names = {s["rid"]: d["metadata"]["name"] for d in dev["data"] for s in d.get("services", [])}
        except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError, KeyError, TypeError, ValueError):
            pass
        self.areas = [{"id": a["id"], "name": a["metadata"]["name"], "n": len(a["channels"]),
                       "channels": sorted(a["channels"], key=lambda c: c["position"]["x"])} for a in data["data"]]
        if self.areas and self.cfg.get("area") not in [a["id"] for a in self.areas]:
            self.cfg["area"] = self.areas[0]["id"]
            self.save()
        self.pick()

    def pick(self):
        a = next((a for a in self.areas if a["id"] == self.cfg.get("area")), None)
        self.channels = [c["channel_id"] for c in a["channels"]] if a else []
        self.lamps = []
        for i, c in enumerate(a["channels"] if a else []):
            m = c.get("members") or []
            # een ledstrip met meer kanalen blijft een lamp
            rid = m[0].get("service", {}).get("rid") if m else None
            self.lamps.append({"id": rid or f"{a['id']}:{c['channel_id']}",
                    "name": self.names.get(rid) or f"Light {i + 1}"})

    async def _action(self, action, area=None):
        await self._req("PUT", f"/clip/v2/resource/entertainment_configuration/{area or self.cfg['area']}",
                {"action": action})

    @property
    def streaming(self):
        return self.proc is not None and self.proc.returncode is None

    async def switch(self, area):
        """Naar een andere zone: de pagina toont die meteen, en de oude wordt netjes gestopt."""
        async with self.lock:
            if area not in [a["id"] for a in self.areas]:
                await self.load()
            old = self.cfg.get("area")
            if area not in [a["id"] for a in self.areas] or area == old:
                return
            was = self.proc is not None
            await self._kill()
            self.cfg["area"] = area
            self.pick()
            self.save()
            if was:
                try:
                    await self._action("stop", old)
                except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError):
                    pass
            self.retry_at = 0

    async def check(self):
        """Nam een andere app de lampen over? Dan luistert de bridge niet meer naar ons: opnieuw verbinden in plaats van te doen alsof."""
        if not self.streaming or time.monotonic() < self.checked:
            return
        self.checked = time.monotonic() + 4
        try:
            data, _ = await self._req("GET", f"/clip/v2/resource/entertainment_configuration/{self.cfg['area']}")
            lost = data["data"][0].get("status", "active") != "active"
        except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError, KeyError, IndexError, TypeError,
            ValueError):
            return                              # even geen antwoord zegt niets over de lampen
        if lost:
            async with self.lock:
                await self._kill()
                self.status, self.retry_at = "Another app took over the lights, reconnecting", 0

    async def start(self):
        async with self.lock:
            await self._start()

    async def _start(self):
        """Start de stream; bij een fout volgt na 4 s een nieuwe poging."""
        if self.streaming or time.monotonic() < self.retry_at or not self.cfg.get("user"):
            return
        self.retry_at = time.monotonic() + 4
        try:
            if not self.channels:
                await self.load()
            if not self.channels:
                self.status = "First create an entertainment area in the Philips Hue app"
                return
            await self._action("start")
            await self.connect()
            self.status, self.checked = "streamt", time.monotonic() + 4
        except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError) as e:
            await self._kill()
            self.status = f"no connection: {e or type(e).__name__}"

    async def connect(self):
        # openssl for Windows holds packets back: the lights would stutter
        if os.name == "nt":
            from dtls import Dtls
            try:
                self.proc = await Dtls.connect(self.cfg["ip"], self.port, self.cfg["app_id"], self.cfg["clientkey"])
            except (OSError, ValueError):
                raise HueError("the secure connection to the bridge failed")
            return
        self.proc = await asyncio.create_subprocess_exec(
            "openssl", "s_client", "-dtls1_2", "-connect", f"{self.cfg['ip']}:{self.port}",
            "-psk_identity", self.cfg["app_id"], "-psk", self.cfg["clientkey"],
            "-cipher", "PSK-AES128-GCM-SHA256",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:  # pas verder als de versleuteling echt bevestigd is
            async with asyncio.timeout(4):
                async for line in self.proc.stdout:
                    if b"Cipher is PSK" in line:
                        self.drain = asyncio.create_task(self._drain(self.proc.stdout))
                        return
        except asyncio.TimeoutError:
            pass
        raise HueError("the secure connection to the bridge failed")

    @staticmethod
    async def _drain(out):
        while await out.read(4096):  # anders loopt de uitvoer van openssl vol
            pass

    def send(self, colours):
        if not self.streaming:
            return
        w = self.proc.stdin
        if w.transport.get_write_buffer_size():  # nooit pakketten laten samenklonteren
            return
        self.seq += 1
        try:
            w.write(packet(self.seq, self.cfg["area"], list(zip(self.channels, colours))))
        except (ConnectionError, RuntimeError):
            pass

    async def _kill(self):
        if self.streaming:
            self.proc.kill()
            await self.proc.wait()
        self.proc = None

    async def stop(self):
        async with self.lock:
            await self._stop()

    async def _stop(self):
        was = self.proc is not None
        await self._kill()
        self.retry_at = 0
        if was:
            try:
                await self._action("stop")
                self.status = "klaar"
            except (aiohttp.ClientError, HueError, OSError, asyncio.TimeoutError) as e:
                self.status = f"stopping failed: {e or type(e).__name__}"
