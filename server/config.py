"""Settings: the defaults, what is allowed, and what comes from the environment."""
import hashlib
import math
import os
import re

from tuning import MODES, TUNE


DATA = os.environ.get("DATA_DIR", "/data")
MUSIC = os.environ.get("MUSIC_DIR", "/music")
PORT = int(os.environ.get("PORT", "8443"))
SIM = os.environ.get("SIMULATE", "") == "1"  # no lamps, only the preview on the page
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "0.2.2"
# If something about the page changes, a page that is still open reloads itself as soon as it reconnects.
BUILD = hashlib.sha256(
        b"".join(open(os.path.join(HERE, "static", f), "rb").read()
        for f in sorted(os.listdir(os.path.join(HERE, "static"))))).hexdigest()[:12]
# What the show looks like; a saved mood consists of this too. The sliders from TUNE are explained in show.py.
LOOK = dict(TUNE, energy=0.7, size="auto", strobe=True, lasers=True, lasers_default=False, strobe_level=0.6,
        bright=[0.05, 1.0],
        palette="art",
            custom=["#ff0040", "#00c8ff", "#7a00ff"], saturation=1.0, lighting="own")
# What is on the stage on the page. This changes nothing on the real lamps, so it is not part of a mood. set: which
# stage, one of the app's or your own (see stages.py)
STAGE = dict(crowd=True, performers=True, lasers=True, wall=True, smoke=True, decor=True, moving=True, motion="full",
        set="club")
MOTION = ("still", "gentle", "full")
LOCKED = dict(strobe=False, lasers=False)  # what Focus locks, whatever a page or shortcut asks
DEFAULTS = dict(LOOK, stage=STAGE, focus=False, running=False, panic=False, source="auto", latency_ms=60, delay_ms=0,
        remember=True, lookup=False, lyrics=False, spotify_data=False, device="",
                advanced=False, autostart=False, stop_after=0, idle="glow", debug=False, lang="en")
PRESETS = {
    "Party": dict(LOOK, intensity=MODES["high"], energy=0.8),
    "Nightclub": dict(LOOK, genre=0.0, energy=1.0, strobe_level=0.75, palette="auto"),
    "Dinner": dict(LOOK, intensity=MODES["calm"], bright=[0.1, 0.6]),
    "Gaming": dict(LOOK, intensity=MODES["soft"], size="25", bright=[0.15, 0.7]),
}
PALETTES = 12  # this many own colour sequences can be saved


def palettes(d):
    """Only valid colour sequences, with a name of at most 30 characters and never more than PALETTES."""
    out = {}
    for name, c in (d.items() if isinstance(d, dict) else ()):
        name, c = str(name).strip()[:30], clean(dict(custom=c)).get("custom")
        if name and c and (name in out or len(out) < PALETTES):
            out[name] = c
    return out


def modern(d):
    """Convert settings from before version 0.1: style and white strobes became positions on a slider."""
    d = dict(d)
    mode, white = d.pop("mode", None), d.pop("strobe_white", None)
    if mode == "club":
        d.setdefault("genre", 0.0)
    if mode == "ambient":
        d.setdefault("intensity", MODES["calm"])
    elif mode and d.get("strobe") is False:
        d.setdefault("intensity", MODES["soft"])
        d["strobe"] = True
    if white is False:
        d.setdefault("white", 0.0)
    # a flash now grows toward the drop: with the old value you do not see the start of a build-up
    if d.get("strobe_level", 1) < 0.5:
        d["strobe_level"] = 0.5
    return d


def number(v):
    """A real, finite number, or None. NaN, infinity and absurdly large numbers would stall every lamp."""
    try:
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    except OverflowError:
        return None


def clean(d):
    """Only let valid settings through."""
    out = {}
    num = dict(intensity=(0, 1.3), softness=(0, 1), white=(0, 1), genre=(0, 1), beat=(0, 2), flow=(0.4, 2),
            builds=(0, 2), drops=(0, 2), contrast=(0, 2), voice=(0, 2),
               energy=(0, 1), strobe_level=(0.1, 1), saturation=(0, 1), latency_ms=(-500, 1000), delay_ms=(0, 1500),
                   stop_after=(0, 240))
    opt = dict(lighting=("own", "festival"), size=("auto", "1", "25", "50", "100"),
            palette=("auto", "art", "custom"), source=("auto", "pc", "gsm"), idle=("glow", "dim", "off"),
            lang=("en", "nl", "fr", "de"))
    for k, v in d.items():
        if k in num and number(v) is not None:
            out[k] = min(max(number(v), num[k][0]), num[k][1])
        elif k in opt and v in opt[k]:
            out[k] = v
        elif (k in ("strobe", "running", "panic", "remember", "lookup", "spotify_data", "advanced", "autostart",
                "debug", "lasers", "lasers_default", "lyrics", "focus")
                and isinstance(v, bool)):
            out[k] = v
        elif k == "stage" and isinstance(v, dict):
            q = {a: b
                    for a, b in v.items() if a in STAGE
                    and (b in MOTION if a == "motion"
                    else isinstance(b, str) and re.fullmatch(r"[a-z0-9]{2,20}", b) is not None if a == "set"
                    else isinstance(b, bool))}
            if q:
                out[k] = q
        elif k == "device" and isinstance(v, str) and len(v) <= 120:
            out[k] = v
        elif k == "bright" and isinstance(v, list) and len(v) == 2 and all(number(q) is not None for q in v):
            lo, hi = sorted(min(max(float(q), 0), 1) for q in v)
            out[k] = [lo, hi]
        elif k == "custom" and isinstance(v, list) and 1 <= len(v) <= 6:
            if all(isinstance(c, str) and len(c) == 7 and c[0] == "#"
                   and all(h in "0123456789abcdefABCDEF" for h in c[1:]) for c in v):
                out[k] = v
    return out
