"""Zoekt het genre van een nummer op in open databanken. Staat uit tot de gebruiker het aanzet.
iTunes antwoordt snel maar grof (Rock, Techno); MusicBrainz is preciezer (nu metal, peak time techno), per album en per artiest.
Alleen titel, album en artiest gaan naar buiten, elk een keer; het antwoord wordt bewaard."""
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
            r"\s*[\(\[][^\)\]]*(edition|deluxe|remaster|version|expanded|bonus|anniversary|feat|with|original)[^\)\]]*[\)\]]",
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
        """Genres met hun aantal stemmen, het best passende eerst, of [] als er niets bekend is. Het album telt mee naarmate er stemmen
        voor zijn, het snelle antwoord van de winkel alleen zolang de rest weinig zegt. `heard` is de energie die de app zelf hoort: een
        artiest maakt soms iets heel anders, dus wat niet bij de klank past telt niet mee."""
        a, out, said = genre.norm(artist or ""), {}, 0
        for key, most in ((a, 1.0), (a + "|" + genre.norm(clean(album)), 1.5),
                (a + "||" + genre.norm(clean(title)), 0.0)):
            tags = ([(n, c)
                    for n, c in self.tags.get(key, []) if genre.named(n)
                    and (heard is None or "||" in key or genre.fits(n, heard))]
                    if a else [])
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
        """De genres van de juiste artiest uit het antwoord: de naam moet echt dezelfde zijn."""
        for a in d.get("artists") or []:
            names = [a.get("name", "")] + [q.get("name", "") for q in a.get("aliases") or []]
            if a.get("score", 0) >= 90 and genre.norm(artist) in [genre.norm(n) for n in names]:
                return cls.tagged(a)
        return []

    @classmethod
    def pick_album(cls, artist, album, d):
        """Alle uitgaven met precies deze titel van deze artiest samen."""
        out = {}
        for g in d.get("release-groups") or []:
            who = [genre.norm(c.get("name", "")) for c in g.get("artist-credit") or [] if isinstance(c, dict)]
            if genre.norm(clean(g.get("title", ""))) == genre.norm(clean(album)) and genre.norm(artist) in who:
                for n, c in cls.tagged(g):
                    out[n] = out.get(n, 0) + c
        return sorted(out.items(), key=lambda x: -x[1])[:12]

    @staticmethod
    def pick_song(artist, title, d):
        """Het genre dat de winkel aan dit nummer geeft; artiest en titel moeten kloppen."""
        a, t = genre.norm(artist), genre.norm(clean(title))
        for x in d.get("results") or []:
            if (a in genre.norm(x.get("artistName", "")) and genre.norm(clean(x.get("trackName", ""))) == t
                    and x.get("primaryGenreName")):
                return [(q.strip()[:40], 1) for q in str(x["primaryGenreName"]).split("/") if q.strip()]
        return []

    async def look(self, artist, now, album="", title=""):
        """Een vraag tegelijk, het snelle antwoord eerst. MusicBrainz is vaak druk; dan proberen we het later opnieuw."""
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
                self.tags[key] = read(await r.json(content_type=None))
        self.wait.pop(key, None)
        await asyncio.to_thread(self.save)

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(dict(list(self.tags.items())[-9000:]), f, ensure_ascii=False)
        os.replace(tmp, self.path)
