"""Looks up the genre of a song in open databases. Off until the user turns it on. iTunes answers fast but coarsely
(Rock, Techno); MusicBrainz is more precise (nu metal, peak time techno), per album and per artist. Only title,
album and artist are sent out, each once; the answer is stored."""
import asyncio
import json
import os
import re

import aiohttp

import genre

URL = "https://musicbrainz.org/ws/2/"
SHOP = "https://itunes.apple.com/search"


def clean(title):
    """Titel zonder toevoegingen zoals (Deluxe Edition) of - Remastered 2011."""
    t = re.sub(
            r"\s*[\(\[][^\)\]]*(edition|deluxe|remaster|version|expanded|bonus|anniversary|feat|with|"
            r"original)[^\)\]]*[\)\]]",
            "", title or "", flags=re.I)
    return (re.sub(r"\s+-\s+.*(remaster|version|edit|mono|stereo|single|ep).*$", "", t, flags=re.I).strip()
            or (title or ""))


class Names:
    def __init__(self, path):
        self.path, self.tags, self.wait = path, {}, {}
        try:
            with open(path, encoding="utf8") as f:
                d = json.load(f)
            self.tags = {str(k): [(str(n), int(c)) for n, c in v] for k, v in d.items()}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def of(self, artist, album="", title="", heard=None):
        """Genres with their vote counts, best fitting first, or [] if nothing is known. The album counts more the
        more votes it has, the store's quick answer only as long as the rest says little. `heard` is the energy
        the app hears itself: an artist sometimes makes something very different, so what does not match the sound
        does not count."""
        a, out, said = genre.norm(artist or ""), {}, 0
        # the store says dubstep and the artist is said to play metal: that is somebody else with the same name
        song = [n for n, _ in self.tags.get(a + "||" + genre.norm(clean(title)), [])
                if genre.named(n) and genre.exact(n) == 1]
        namesake = song and not genre.guitars(song) and genre.named(*song)[0] >= 0.6 and genre.guitars(
                [n for n, _ in self.tags.get(a, [])])
        for key, most in ((a, 1.0), (a + "|" + genre.norm(clean(album)), 1.5),
                (a + "||" + genre.norm(clean(title)), 0.0)):
            tags = ([(n, c)
                    for n, c in self.tags.get(key, []) if genre.named(n)
                    and (heard is None or "||" in key or genre.fits(n, heard))]
                    if a and not (namesake and key == a) else [])
            votes = sum(c for _, c in tags)
            if not votes:
                continue
            w = most * votes / (votes + 3) if most else 1 / (1 + said)
            for n, c in tags:
                out[n.lower()] = out.get(n.lower(), 0) + w * c / tags[0][1] * genre.exact(n)
            said += votes
        top = sorted(out.items(), key=lambda x: -x[1])
        return [(n, max(1, round(min(said, 12) * v / top[0][1]))) for n, v in top if v > 0.25 * top[0][1]][:6]

    @staticmethod
    def tagged(a):
        t = [(str(x["name"])[:40], int(x.get("count", 0))) for x in a.get("tags") or [] if x.get("name")]
        return sorted([x for x in t if x[1] > 0], key=lambda x: -x[1])[:12]

    @classmethod
    def pick(cls, artist, d):
        """The genres of the right artist from the answer: the name must really be the same."""
        who, also = genre.norm(artist), []
        for a in d.get("artists") or []:
            if genre.norm(a.get("name", "")) == who and a.get("score", 0) >= 80:
                return cls.tagged(a)
            if a.get("score", 0) >= 90 and who in [genre.norm(q.get("name", "")) for q in a.get("aliases") or []]:
                also.append(a)  # known under this name too: only if nobody is really called that
        return cls.tagged(also[0]) if also else []

    @classmethod
    def pick_album(cls, artist, album, d):
        """All releases with exactly this title by this artist together."""
        out = {}
        for g in d.get("release-groups") or []:
            who = [genre.norm(c.get("name", "")) for c in g.get("artist-credit") or [] if isinstance(c, dict)]
            if genre.norm(clean(g.get("title", ""))) == genre.norm(clean(album)) and genre.norm(artist) in who:
                for n, c in cls.tagged(g):
                    out[n] = out.get(n, 0) + c
        return sorted(out.items(), key=lambda x: -x[1])[:12]

    @staticmethod
    def pick_song(artist, title, d):
        """The genre the store gives this song; artist and title must match."""
        a, t = genre.norm(artist), genre.norm(clean(title))
        for x in d.get("results") or []:
            if (a in genre.norm(x.get("artistName", "")) and genre.norm(clean(x.get("trackName", ""))) == t
                    and x.get("primaryGenreName")):
                return [(q.strip()[:40], 1) for q in str(x["primaryGenreName"]).split("/") if q.strip()]
        return []

    @staticmethod
    def pick_credit(artist, title, d):
        """The full line of artists the store gives this song."""
        a, t = genre.norm(artist), genre.norm(clean(title))
        for x in d.get("results") or []:
            who = str(x.get("artistName", ""))
            if a in genre.norm(who) and genre.norm(clean(x.get("trackName", ""))) == t:
                return [(who[:200], 1)]
        return []

    def credit(self, artist, title):
        """All artists of a song as one text, "" if not looked up."""
        got = self.tags.get(genre.norm(artist or "") + "|||" + genre.norm(clean(title)))
        return got[0][0] if got else ""

    async def look(self, artist, now, album="", title=""):
        """One query at a time, the quick answer first. MusicBrainz is often busy; then we try again later."""
        a, say = genre.norm(artist), lambda s: '"' + s.replace("\\", " ").replace('"', " ") + '"'
        if not a:
            return
        jobs = [(a, URL + "artist", dict(query="artist:" + say(artist), limit="3", fmt="json"),
                lambda d: self.pick(artist, d))]
        if album:
            jobs.append((a + "|" + genre.norm(clean(album)), URL + "release-group",
                    dict(query=f"releasegroup:{say(clean(album))} AND artist:{say(artist)}", limit="8", fmt="json"),
                         lambda d: self.pick_album(artist, album, d)))
        if title:
            jobs.insert(0,
                    (a + "||" + genre.norm(clean(title)), SHOP,
                    dict(term=artist + " " + clean(title), entity="song", limit="8"),
                    lambda d: self.pick_song(artist, title, d)))
        job = next((j for j in jobs if j[0] not in self.tags and now >= self.wait.get(j[0], (0, 0))[0]), None)
        if not job:
            return
        key, url, ask, read = job
        n = self.wait.get(key, (0, 0))[1]
        self.wait[key] = (now + min(600, 3 * 2 ** n), n + 1)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
            async with s.get(url, params=ask, headers={"User-Agent": "light-show/1.0"}) as r:
                if r.status != 200:
                    return
                d = await r.json(content_type=None)
                self.tags[key] = read(d)
                if url == SHOP:
                    self.tags[key.replace("||", "|||", 1)] = self.pick_credit(artist, title, d)
        self.wait.pop(key, None)
        await asyncio.to_thread(self.save)

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(dict(list(self.tags.items())[-9000:]), f, ensure_ascii=False)
        os.replace(tmp, self.path)
