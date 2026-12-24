"""Vraagt aan Windows welke video of welk nummer er speelt (dezelfde gegevens als bij de volumeknop) en bedient die speler.
Ook voor Spotify: zo kent de lichtshow titel en hoes zonder de web-API van Spotify."""
import asyncio
import hashlib
import json
from datetime import datetime, timezone

try:
    from winrt.windows.media import MediaPlaybackAutoRepeatMode as Repeat
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
except ImportError:  # zonder dit onderdeel werkt al de rest gewoon
    Manager = None

FIREFOX = "308046b0af4a39cb"  # zo noemt Firefox zich bij Windows


def same(aumid, app):
    a = aumid.lower()
    return bool(app) and (a.startswith(app) or a.split("!")[-1].startswith(app) or app == "firefox" and FIREFOX in a)


def choose(sessions, app, last):
    """sessions: [(naam bij Windows, speelt)]. Geeft de index van de speler die we horen, of None. Spotify gaat apart, zie Video.song."""
    s = [(i, a, p) for i, (a, p) in enumerate(sessions) if "spotify" not in a.lower()]
    if app in ("", "mix"):  # even stil, of niet te onderscheiden
        hit = [x for x in s if x[1] == last] or [x for x in s if x[2] and app == "mix"]
        return hit[0][0] if len(hit) == 1 or hit and hit[0][1] == last else None
    hit = sorted((x for x in s if same(x[1], app)), key=lambda x: not x[2])
    return hit[0][0] if hit else None


class Video:
    def __init__(self, src):
        self.src, self.ses, self.last, self.id, self.sent = src, None, None, None, None
        self.spot, self.dress = None, None  # Spotify zelf, en de hoes die al verstuurd is

    async def read(self, s, extra=""):
        """(gegevens, beeld) van een speler, of None zonder titel."""
        p, t, info = await s.try_get_media_properties_async(), s.get_timeline_properties(), s.get_playback_info()
        if not p or not p.title:
            return None
        playing = int(info.playback_status) == 4
        pos, dur = t.position.total_seconds(), (t.end_time - t.start_time).total_seconds()
        if playing:  # Windows bewaart enkel de laatste melding van de speler
            pos += (max(0.0, (datetime.now(timezone.utc) - t.last_updated_time).total_seconds())
                    * (info.playback_rate or 1))
        pic = None
        if p.thumbnail:
            st = await p.thumbnail.open_read_async()
            if 0 < st.size < 1 << 21:
                b = Buffer(st.size)
                await st.read_async(b, st.size, InputStreamOptions.READ_AHEAD)
                pic = bytes(memoryview(b))
        c = info.controls
        d = dict(id=hashlib.sha256(f"{s.source_app_user_model_id}|{p.title}|{p.artist}".encode()).hexdigest()[:16],
                title=p.title, artist=p.artist,
                 pos=min(pos, dur) if dur > 0 else 0, dur=max(dur, 0) if dur < 86400 else 0, playing=playing,
                 pause=bool(c.is_pause_enabled or c.is_play_enabled or c.is_play_pause_toggle_enabled),
                     seek=bool(c.is_playback_position_enabled))
        return d, pic, p, info

    async def song(self, mgr):
        """Wat Spotify op deze pc speelt; {} als het niet open staat."""
        l = [s for s in mgr.get_sessions() if "spotify" in s.source_app_user_model_id.lower()]
        self.spot = l[0] if l else None
        r = await self.read(l[0]) if l else None
        if r is None:
            return {}, None
        d, pic, p, info = r
        d.update(album=p.album_title or "", shuffle=bool(info.is_shuffle_active),
                repeat={1: "track", 2: "context"}.get(int(info.auto_repeat_mode or 0), "off"))
        return d, pic

    async def look(self, mgr):
        """(gegevens, beeld of None) van de speler die we horen."""
        l = list(mgr.get_sessions())
        i = (None if self.src.spotify
                else choose([(s.source_app_user_model_id, int(s.get_playback_info().playback_status) == 4)
                for s in l],
                self.src.app, self.last))
        if i is None:
            self.ses = self.id = None
            if self.src.app not in ("", "mix"):
                self.last = None
            return {}, None
        s = self.ses = l[i]
        self.last = s.source_app_user_model_id
        r = await self.read(s)
        self.id = r and r[0]["id"]
        return r[:2] if r else ({}, None)

    async def run(self, put):
        if Manager is None:
            print("Video titles are not available (the Windows media component is missing).")
            return
        mgr = None
        while True:
            try:
                mgr = mgr or await Manager.request_async()
                d, pic = await self.song(mgr)
                put(json.dumps(dict(cmd="song", **d)))
                tag = pic and (d["id"], hashlib.sha256(pic).digest())
                if tag and tag != self.dress:
                    self.dress = tag
                    put(("cover", d["id"], pic))
                d, pic = await self.look(mgr)
                put(json.dumps(dict(cmd="media", **d)))
                tag = pic and (d["id"], hashlib.sha256(pic).digest())
                if tag and tag != self.sent:
                    self.sent = tag
                    put(("cover", d["id"], pic))
            except (OSError, ValueError, AttributeError) as e:  # speler net gesloten
                self.ses, self.spot, mgr = None, None, None
                if not isinstance(e, OSError):
                    print("Windows media:", type(e).__name__, e)
            await asyncio.sleep(1)

    async def control(self, m):
        """Pauze, verder of spoelen, alleen in de speler die de pagina toont."""
        s = self.ses
        if s is None or m.get("id") != self.id:
            return
        try:
            if m["action"] == "pause":
                await s.try_pause_async()
            elif m["action"] == "play":
                await s.try_play_async()
            elif m["action"] == "seek":
                await s.try_change_playback_position_async(int(max(0.0, float(m["value"])) * 1e7))
        except (OSError, KeyError, TypeError, ValueError) as e:
            print("Player does not respond:", type(e).__name__)

    async def steer(self, m):
        """De knoppen van de Spotify-speler: Windows geeft ze door."""
        s, act, v = self.spot, m.get("action"), m.get("value")
        if s is None:
            return
        try:
            if act in ("play", "pause", "next", "previous"):
                await {"play": s.try_play_async, "pause": s.try_pause_async, "next": s.try_skip_next_async,
                        "previous": s.try_skip_previous_async}[act]()
            elif act == "seek":
                await s.try_change_playback_position_async(int(max(0.0, float(v)) * 1e7))
            elif act == "shuffle":
                await s.try_change_shuffle_active_async(bool(v))
            elif act == "repeat":
                await s.try_change_auto_repeat_mode_async({"track": Repeat.TRACK, "context": Repeat.LIST}.get(v,
                        Repeat.NONE))
        except (OSError, TypeError, ValueError) as e:
            print("Spotify does not respond:", type(e).__name__)
