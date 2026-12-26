"""Who made the song: all artists, also when Windows only passes on the first one, and what the page can link to."""
import re

ID = re.compile(r"[A-Za-z0-9]{22}")
CUT = re.compile(r"[\s(\[]*(?:[,;/|&+]|\b(?:feat|ft|featuring|with|vs|(?-i:x))\b\.?)\s*", re.I)
MOST = 12


def spotify(artists):
    """The list from Spotify itself: names with their ids."""
    return [dict(name=str(a.get("name"))[:200], id=a["id"] if ID.fullmatch(str(a.get("id"))) else None)
            for a in (artists or [])[:MOST] if a.get("name")]


def more(lead, full):
    """All names in `full`, a text such as "A, B & C". Only what follows the name we are sure of is cut into pieces,
    so "Earth, Wind & Fire" stays one band. [] if `full` is about somebody else or adds nothing."""
    lead, full = (lead or "").strip(), (full or "").strip()
    rest = full[len(lead):]
    if not lead or not full.lower().startswith(lead.lower()) or rest[:1].isalnum() or not CUT.match(rest):
        return []
    out = [lead]
    for n in (q.strip(" ()[]") for q in CUT.split(rest)):
        if n and n.lower() not in [o.lower() for o in out]:
            out.append(n[:200])
    return [dict(name=n, id=None) for n in out[:MOST]] if len(out) > 1 else []


def of(track, *others):
    """The artists of the song that plays, the surest source first. `others`: the same credit from elsewhere, such as
    the tags of your own music file."""
    if track.get("people"):
        return track["people"]
    name = track.get("artist") or ""
    lead = track.get("lead") or name
    return next((p for p in (more(lead, q) for q in (name, *others)) if p),
            [dict(name=name, id=None)] if name else [])


def song(track):
    """Spotify's id of this song, or None."""
    known = (track.get(k) for k in ("link", "real", "id"))
    return next((i for i in known if i and ID.fullmatch(str(i))), None)
