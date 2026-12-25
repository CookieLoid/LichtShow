"""Your own stages: checking, saving and loading.

A stage is just a list of parts with numbers; the page draws them itself. Someone else's file cannot be trusted: only
what is named here gets through, every number within its limits, and of text only a name and a maker remain."""
import json
import math
import os
import re
import secrets
import unicodedata

VERSION = 1
MAX = 20  # this many own stages can be saved
# at most this many parts, places for lamps, spots and moving parts: otherwise drawing gets too slow
ITEMS, PLACES, SPOTS, MOVERS = 220, 60, 24, 32
SIZE = 60_000  # a stage file may be this large, in bytes
GROUNDS = ("gloss", "wood", "grass", "dark")
MOVES = ("turn", "sway", "breathe")
# how the light runs over the set; see style.js
STYLES = ("club", "festival", "bloom", "concert", "forest", "lines")
# Every part decor.js can draw, with how much of something it holds (least, most). "lamp": it gives light and so can
# stand for a lamp.
KINDS = dict(sky=(0, 30), hills=(1, 4), woods=(3, 30), curtain=(4, 60), drape=(1, 20), arch=(1, 3), gothic=(1, 3),
        tower=(0, 8), column=None, castle=(1, 20), dome=(2, 12), roof=(2, 30),
             stairs=(2, 16), riser=(1, 20), book=(0, 14), panel=(1, 5), balcony=(2, 14), gallery=(1, 5), campfire=None,
             tree=(4, 16), pine=(2, 9),
                 petal=None, leaf=None, birch=(3, 14),
             boughs=(4, 18), fern=(3, 14), mist=None, flower=(4, 18), vine=(2, 24), mushroom=(0, 12),
             waterfall=None, tusk=None, fountain=None, ruin=(2, 8), digger=None, shell=None, ferris=(8, 36),
                 hall=(3, 40), spire=(2, 14), torch=None, rock=(1, 10), screen=None, archscreen=None,
                 roundscreen=None, ledblock=None,
                 truss=None, mast=None, speakers=(2, 16), subs=(1, 8), wheel=(4, 20), ring=(1, 5),
             vault=(0, 6), passage=None, terrace=(0, 12), flight=(4, 24), minaret=(0, 6), kiosk=(3, 9), canopy=None,
                 face=(1, 5), statue=None, cloud=(1, 8), cliff=(2, 10), dove=None, butterfly=None, balloon=None,
                 lily=(3, 8), hoist=None, array=(6, 30),
             spot=None, window=None, rose=(5, 16), gem=None, crystal=None, lantern=None, post=None,
             orb=None, star=(4, 12),
                 tube=None, bulbs=(3, 40), bar=(4, 20), strobe=None, blinder=(1, 8), balls=(2, 24),
                 chandelier=(6, 26), moon=None)
LAMPS = ("spot", "window", "rose", "gem", "crystal", "lantern", "orb", "star", "tube", "bulbs", "chandelier", "moon")
DAMAGED = "This stage file is damaged"


class StageError(RuntimeError):
    """A stage that fails the check; the text is for the user."""


def text(v, n=40):
    """A name as plain text: no control characters, no html, no web addresses."""
    v = ("".join(c if unicodedata.category(c)[0] != "C" else " " for c in unicodedata.normalize("NFC", v[:400]))
            if isinstance(v, str) else "")
    v = re.sub(r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.|(?:javascript|data):)\S*|[<>]", " ", v)
    return " ".join(v.split())[:n].strip()


def number(v, lo, hi, digits=4):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise StageError(DAMAGED)
    try:
        v = float(v)
    except OverflowError:
        raise StageError(DAMAGED) from None
    if not math.isfinite(v):
        raise StageError(DAMAGED)
    return round(min(max(v, lo), hi), digits)


def flag(d, k):
    if not isinstance(d.get(k, False), bool):
        raise StageError(DAMAGED)
    return d.get(k, False)


def item(d):
    """One part; default values are not stored."""
    if not isinstance(d, dict) or not isinstance(d.get("type"), str):
        raise StageError(DAMAGED)
    kind = d["type"]
    if kind not in KINDS:
        raise StageError("This stage has parts that this app does not know. Update the app and try again")
    o = dict(type=kind, x=number(d.get("x"), -0.5, 1.5), y=number(d.get("y"), -0.5, 1.5),
            w=number(d.get("w"), 0.005, 1.5), h=number(d.get("h"), 0.005, 1.5))
    turn = (number(d.get("turn", 0), -3600, 3600, 1) + 180) % 360 - 180
    if turn:
        o["turn"] = round(turn, 1)
    for k in ("flip", "pair"):
        if flag(d, k):
            o[k] = True
    if flag(d, "lamp") and kind in LAMPS and kind != "spot":
        o["lamp"] = True
    c = d.get("color", "")
    if c:
        if not isinstance(c, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            raise StageError(DAMAGED)
        o["color"] = c.lower()
    if "layer" in d:
        o["layer"] = int(number(d["layer"], 0, 2, 0))
    if "far" in d:  # -1 close to you, 0 as sharp as the stage itself, 1 far away in the haze
        o["far"] = number(d["far"], -1, 1, 2)
    if d.get("move"):
        if d["move"] not in MOVES:
            raise StageError(DAMAGED)
        o["move"] = d["move"]
    if "count" in d and KINDS[kind]:
        o["count"] = int(number(d["count"], *KINDS[kind], 0))
    return o


def tidy(d, inner=False):
    """Checks a stage and returns a clean copy, with only what the app knows. If something is wrong, the error says
    what."""
    if isinstance(d, dict) and d.get("app") == "licht-show-stage":
        v = d.get("v")
        if isinstance(v, int) and v > VERSION:
            raise StageError("This stage was made with a newer version of the app. Update the app and try again")
        d = d.get("stage")
    if not isinstance(d, dict) or not isinstance(d.get("items"), list):
        raise StageError("This is not a stage file of this app")
    if len(d["items"]) > ITEMS:
        raise StageError(f"A stage can hold {ITEMS} parts at most")
    L = [item(q) for q in d["items"]]
    def times(what):
        return sum(1 + q.get("pair", False) for q in L if what(q))
    if times(lambda q: q["type"] == "spot") > SPOTS:
        raise StageError(f"A stage can hold {SPOTS} moving spots at most")
    if times(lambda q: q["type"] == "spot" or q.get("lamp")) > PLACES:
        raise StageError(f"A stage can hold {PLACES} places for lights at most")
    if times(lambda q: "move" in q) > MOVERS:
        raise StageError(f"A stage can hold {MOVERS} moving parts at most")
    out = dict(name=text(d.get("name")) or "My stage", author=text(d.get("author")),
            ground=d["ground"] if d.get("ground") in GROUNDS else "gloss",
               floor=number(d.get("floor", 0.76), 0.6, 0.94), back=number(d.get("back", 0.63), 0.35, 0.93))
    if d.get("style") in STYLES[1:]:
        out["style"] = d["style"]
    out["back"] = min(out["back"], out["floor"] - 0.01)
    for k, size in dict(band=("w", "h"), low=("w",), high=("w",), heart=()).items():
        q = d.get(k)
        if q is not None:
            if not isinstance(q, dict):
                raise StageError(DAMAGED)
            out[k] = dict(x=number(q.get("x"), 0, 1), y=number(q.get("y"), 0, 1),
                    **{a: number(q.get(a), 0.05, 1) for a in size})
            # lasers may each have their own place, relative to the middle of their row, and stand on something
            # instead of hanging
            if k in ("low", "high"):
                if (isinstance(q.get("spread"), list) and len(q["spread"]) == 5
                        and all(isinstance(p, list) and len(p) == 2 for p in q["spread"])):
                    out[k]["spread"] = [[number(p[0], -1, 1), number(p[1], -1, 1)] for p in q["spread"]]
                if q.get("stand") is True:
                    out[k]["stand"] = True
    if d.get("above") is True:  # the camera hangs above the crowd
        out["above"] = True
    if "lasers" in d:  # a small stage can do with fewer than the usual ten
        out["lasers"] = int(number(d["lasers"], 1, 5, 0))
    if d.get("keep") is True:  # locked: this stage cannot be deleted by accident
        out["keep"] = True
    q = d.get("after")
    # after this many hours of show this stage makes way for another; see blaze.js
    if q is not None and not inner:
        if not isinstance(q, dict):
            raise StageError(DAMAGED)
        out["after"] = dict(hours=number(q.get("hours"), 0.01, 24), stage=tidy(q.get("stage"), True))
    return dict(out, items=L)


def read(raw):
    """Reads the bytes of a file; even with something unreadable or deeply nested you get a normal error."""
    if len(raw) > SIZE:
        raise StageError("This file is too large for a stage")
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise StageError("This is not a stage file of this app") from None


class Stages:
    """Your own stages in stages.json, separate from the settings: those are written on every click."""

    def __init__(self, path):
        self.path, self.all, self.rev = path, {}, secrets.token_hex(3)
        try:
            with open(path, encoding="utf8") as f:
                self.merge(json.load(f), save=False)
        except (OSError, ValueError, RecursionError):
            pass

    def save(self):
        self.rev = secrets.token_hex(3)
        with open(self.path + ".tmp", "w", encoding="utf8") as f:
            json.dump(self.all, f, ensure_ascii=False)
        os.replace(self.path + ".tmp", self.path)

    def put(self, d, id=None):
        """Saves a stage; with a known id it replaces that one."""
        d = tidy(d)
        if id not in self.all:
            if len(self.all) >= MAX:
                raise StageError(f"All {MAX} places are taken. Delete a stage first")
            id = "s" + secrets.token_hex(5)
            d.pop("keep", None)  # a lock does not travel along with a file
        self.all[id] = d
        self.save()
        return id

    def remove(self, id):
        if self.all.get(id, {}).get("keep"):
            raise StageError("This stage is locked. Unlock it first")
        if self.all.pop(id, None):
            self.save()

    def merge(self, d, save=True):
        """Stages from a backup: the same id replaces, what is broken or no longer fits is dropped."""
        n = 0
        for id, q in list(d.items())[:200] if isinstance(d, dict) else ():
            if isinstance(id, str) and re.fullmatch(r"s[0-9a-f]{10}", id) and (id in self.all or len(self.all) < MAX):
                try:
                    self.all[id] = tidy(q)
                    n += 1
                except StageError:
                    pass
        if n and save:
            self.save()
        return n
