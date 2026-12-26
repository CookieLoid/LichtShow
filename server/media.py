"""What plays outside Spotify, such as a YouTube video: title, picture, position and a waveform that grows while you
watch.

The PC program gets this from Windows. Everything stays in memory and is not stored."""
import hashlib
import io
import math

import numpy as np
from PIL import Image

BINS = 360


def cover(data):
    """Turns the picture from Windows into a small, clean jpeg without a transparent edge."""
    im = Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP", "BMP"])
    if im.width * im.height > 4_000_000:
        raise ValueError("too large")
    im = im.convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox() or (0, 0) + im.size)
    im.thumbnail((480, 480))
    out = Image.new("RGB", im.size)
    out.paste(im, mask=im.getchannel("A"))
    b = io.BytesIO()
    out.save(b, "JPEG", quality=88)
    return b.getvalue()


class Media:
    def __init__(self):
        self.cur, self.t, self.on = None, -99.0, False
        self.art, self.art_id, self.palette = None, None, None
        self.clear()

    def clear(self):
        self.sum, self.n, self.drops = np.zeros((BINS, 4)), np.zeros(BINS), []

    def update(self, m, now):
        """New message from the PC program; {} or without id = nothing is playing."""
        mid = m.get("id")
        if not isinstance(mid, str) or not mid:
            self.cur = None
            return
        num = lambda k: float(m[k]) if isinstance(m.get(k),
                (int, float)) and math.isfinite(m[k]) and 0 <= m[k] < 1e6 else 0.0
        new = dict(id=mid[:40], name=str(m.get("title") or "")[:200], artist=str(m.get("artist") or "")[:200],
                dur=num("dur"),
                   pos=num("pos"), playing=m.get("playing") is True, pause=m.get("pause") is True,
                       seek=m.get("seek") is True)
        if self.cur is None or self.cur["id"] != new["id"] or abs(self.cur["dur"] - new["dur"]) > 2:
            if (new["id"], round(new["dur"])) != getattr(self, "last", None):
                self.clear()
            self.last = (new["id"], round(new["dur"]))
        self.cur, self.t = new, now

    def set_art(self, mid, data, palette):
        self.art, self.art_id = cover(data), mid
        self.tag = hashlib.sha256(self.art).hexdigest()[:12]
        self.palette = palette(self.art)

    def shown(self, now, spotify):
        """Should the page show this? Stays up while paused too, until Spotify plays again."""
        if spotify or self.cur is None or now - self.t > 8:
            self.on = self.on and not spotify
            return False
        self.on = self.on or self.cur["playing"]
        return self.on

    def at(self, t):
        c = self.cur
        p = c["pos"] + (t - self.t if c["playing"] else 0)
        return min(max(0.0, p), c["dur"] or 1e9)

    def colours(self):
        return self.palette if self.cur and self.art_id == self.cur["id"] else None

    def track(self):
        c = self.cur
        art = f"/api/cover?v={self.tag}" if self.art and self.art_id == c["id"] else None
        return dict(id="media:" + c["id"], name=c["name"], artist=c["artist"], art=art, dur=c["dur"],
                people=[dict(name=c["artist"], id=None)] if c["artist"] else [], link=None, on=None)

    def audio(self, t0, rows, fps, drop):
        """Extends the waveform with what was just heard. `drop` = time of the last drop by ear."""
        c = self.cur
        if not c or not c["playing"] or not c["dur"] or not len(rows):
            return
        p = self.at(t0) + np.arange(len(rows)) / fps
        i = np.clip(p / c["dur"] * BINS, 0, BINS - 1).astype(int)
        np.add.at(self.sum, i, np.stack([rows[:, 0], np.maximum(rows[:, 1], rows[:, 2]), rows[:, 3], rows[:, 4]], 1))
        np.add.at(self.n, i, 1)
        if 0 <= t0 - drop < 30:
            d = self.at(drop)
            if all(abs(d - x) > 6 for x in self.drops) and len(self.drops) < 200:
                self.drops = sorted(self.drops + [d])

    def wave(self):
        ok = self.n > 0
        X = self.sum / np.maximum(self.n, 1)[:, None]
        top = np.percentile(X[ok], 95, axis=0) + 1e-6 if ok.any() else 1
        Y = (np.clip(X / top, 0, 1) * 100).astype(int).tolist()
        return dict(id="media:" + self.cur["id"], full=False, bins=[y if o else None for y, o in zip(Y, ok)],
                dur=self.cur["dur"],
                    drops=[round(d, 1) for d in self.drops], builds=[], breaks=[])
