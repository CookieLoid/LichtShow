"""A small DTLS 1.2 client with a shared key (PSK-AES128-GCM-SHA256), only what the Hue Bridge needs for its fast
stream.

Used on Windows: `openssl s_client` holds packets back there for up to a second, and the lights would stutter."""
import asyncio
import hashlib
import hmac
import os
import socket
import struct
import time

V12 = b"\xfe\xfd"
ALERT, CCS, HANDSHAKE, DATA = 21, 20, 22, 23


def prf(secret, label, seed, n):
    seed, out, a = label + seed, b"", label + seed
    while len(out) < n:
        a = hmac.digest(secret, a, "sha256")
        out += hmac.digest(secret, a + seed, "sha256")
    return out[:n]


class Dtls:
    """Behaves like the openssl process it replaces: returncode, stdin.write, kill and wait."""

    def __init__(self, ip, port, identity, psk):
        self.who, self.psk = identity.encode(), bytes.fromhex(psk)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.connect((ip, port))
        self.epoch = 0
        self.seq = [0, 0]
        self.mseq = 0
        self.next = 0
        self.log = b''
        self.parts = {}
        self.ready = {}
        self.tx = None
        self.rx = None
        self.returncode, self.stdin, self.transport = None, self, self

    # --- records -------------------------------------------------------------------
    def record(self, kind, body, epoch=None):
        epoch = self.epoch if epoch is None else epoch
        num = struct.pack(">HQ", epoch, self.seq[epoch])[:2] + self.seq[epoch].to_bytes(6, "big")
        self.seq[epoch] += 1
        if epoch:
            aad = num + bytes([kind]) + V12 + struct.pack(">H", len(body))
            body = num + self.tx[0].encrypt(self.tx[1] + num, body, aad)
        return bytes([kind]) + V12 + num + struct.pack(">H", len(body)) + body

    def message(self, kind, body, log=True):
        m = (bytes([kind]) + len(body).to_bytes(3, "big") + struct.pack(">H", self.mseq) + b"\0\0\0"
                + len(body).to_bytes(3, "big") + body)
        self.mseq += 1
        if log:
            self.log += m
        return m

    def open(self, raw):
        """Yields (type, content) for every readable record in a datagram; anything damaged or foreign is skipped, as
        DTLS prescribes."""
        from cryptography.exceptions import InvalidTag
        while len(raw) >= 13:
            kind, num, n = raw[0], raw[3:11], struct.unpack(">H", raw[11:13])[0]
            body, raw = raw[13:13 + n], raw[13 + n:]
            if num[:2] == b"\0\x01":
                if self.rx is None or len(body) < 24:
                    continue
                try:
                    body = self.rx[0].decrypt(self.rx[1] + body[:8], body[8:],
                            num + bytes([kind]) + V12 + struct.pack(">H", len(body) - 24))
                except InvalidTag:
                    continue
            elif self.epoch and self.rx is not None and kind == ALERT:
                continue                              # an alert without encryption can't be trusted any more
            yield kind, body

    def gather(self, body):
        """Puts handshake messages back together: they can arrive in pieces and in any order."""
        while len(body) >= 12:
            kind, size, num = body[0], int.from_bytes(body[1:4], "big"), struct.unpack(">H", body[4:6])[0]
            at, n = int.from_bytes(body[6:9], "big"), int.from_bytes(body[9:12], "big")
            piece, body = body[12:12 + n], body[12 + n:]
            if num < self.next or size > 8192:
                continue
            got = self.parts.setdefault(num, {})
            got[at] = piece
            whole = b"".join(got[i] for i in sorted(got))
            if len(whole) == size:
                self.ready[num] = (kind, whole)

    # --- handshake -----------------------------------------------------------------
    def talk(self, flight, last, end):
        """Sends a flight, again after every second of silence, and returns the messages up to one of the types in
        `last`."""
        out, again = [], 0.0
        while True:
            now = time.monotonic()
            if now > end:
                raise TimeoutError("the bridge doesn't answer")
            if now >= again:
                for kind, body, epoch in flight:
                    self.sock.send(self.record(kind, body, epoch))
                again = now + 1
            self.sock.settimeout(max(0.01, min(again, end) - now))
            try:
                raw = self.sock.recv(65536)
            except (TimeoutError, ConnectionError):
                continue
            for kind, body in self.open(raw):
                if kind == ALERT and len(body) == 2 and body[0] == 2:
                    raise ConnectionError(f"the bridge refused (alert {body[1]})")
                if kind == HANDSHAKE:
                    self.gather(body)
            while self.next in self.ready:
                kind, body = self.ready.pop(self.next)
                m = (bytes([kind]) + len(body).to_bytes(3, "big") + struct.pack(">H", self.next) + b"\0\0\0"
                        + len(body).to_bytes(3, "big") + body)
                self.next += 1
                out.append((kind, body, m))
                if kind in last:
                    return out

    def shake(self, limit=4):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        end, rnd = time.monotonic() + limit, os.urandom(32)
        hello = lambda cookie: V12 + rnd + b"\0" + bytes(
                [len(cookie)]) + cookie + b"\x00\x04\x00\xa8\x00\xff" + b"\x01\x00"
        m = self.message(1, hello(b""))
        got = self.talk([(HANDSHAKE, m, 0)], (3, 14), end)
        # "prove that you really are at this address": say hello again with the cookie
        if got[0][0] == 3:
            self.log = b""
            m = self.message(1, hello(got[0][1][3:3 + got[0][1][2]]))
            got = self.talk([(HANDSHAKE, m, 0)], (14,), end)
        server = next((b for k, b, _ in got if k == 2), None)
        if server is None or server[:2] != V12 or server[35 + server[34]:37 + server[34]] != b"\x00\xa8":
            raise ConnectionError("the bridge answered with something unexpected")
        self.log += b"".join(x for _, _, x in got)
        their = server[2:34]
        key = self.message(16, struct.pack(">H", len(self.who)) + self.who)
        n = struct.pack(">H", len(self.psk))
        master = prf(n + bytes(len(self.psk)) + n + self.psk, b"master secret", rnd + their, 48)
        k = prf(master, b"key expansion", their + rnd, 40)
        self.tx, rx = (AESGCM(k[:16]), k[32:36]), (AESGCM(k[16:32]), k[36:40])
        done = self.message(20, prf(master, b"client finished", hashlib.sha256(self.log).digest(), 12))
        self.rx = rx
        got = self.talk([(HANDSHAKE, key, 0), (CCS, b"\x01", 0), (HANDSHAKE, done, 1)], (20,), end)
        # a new session ticket may come before the end; it belongs to the conversation
        log = self.log + b"".join(x for q, _, x in got if q != 20)
        if not hmac.compare_digest(got[-1][1], prf(master, b"server finished", hashlib.sha256(log).digest(), 12)):
            raise ConnectionError("the bridge doesn't know the key")
        self.epoch = 1
        self.sock.setblocking(False)

    @classmethod
    async def connect(cls, ip, port, identity, psk):
        c = cls(ip, port, identity, psk)
        try:
            await asyncio.to_thread(c.shake)
        except BaseException:
            c.sock.close()
            raise
        return c

    # --- the same shape as a process -------------------------------------------------
    def get_write_buffer_size(self):
        return 0

    def write(self, data):
        try:
            while True:                               # the bridge hardly says anything, except when it hangs up
                for kind, body in self.open(self.sock.recv(65536)):
                    if kind == ALERT and (body[:1] == b"\x02" or body[1:2] == b"\0"):
                        self.returncode = 1
                        self.sock.close()
                        return
        except BlockingIOError:
            pass
        except OSError:
            pass                                      # Windows reports here that an earlier packet didn't arrive
        try:
            self.sock.send(self.record(DATA, data))
        except BlockingIOError:
            pass

    def kill(self):
        if self.returncode is None:
            try:
                self.sock.send(self.record(ALERT, b"\x01\x00"))
            except OSError:
                pass
            self.returncode = 0
            self.sock.close()

    async def wait(self):
        return self.returncode
