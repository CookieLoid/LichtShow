// A song and its artists as links. Nothing is loaded or sent until you click, and the address holds only what is needed to find them: no share code, no
// campaign, no account. The other site isn't told where you came from either.
import {el, raw} from "./core.js";

const WEB = "https://open.spotify.com/", APP = "spotify:", OPEN = "https://musicbrainz.org/search?query=";
const windows = /Windows/.test(navigator.userAgent);

// kind: "track" or "artist". On the PC where Spotify itself is open the app opens, so no website is involved at all.
function address(kind, name, id, on) {
  const q = encodeURIComponent(name);
  if (on.spotify || id) {
    const app = on.app && windows;
    return id ? (app ? `${APP}${kind}:${id}` : `${WEB}${kind}/${id}`) : app ? `${APP}search:${q}` : `${WEB}search/${q}`;
  }
  return `${OPEN}${q}&type=${kind === "track" ? "recording" : "artist"}`;
}

function link(kind, name, find, id, on) {
  const href = address(kind, find, id, on), out = href.startsWith("https:");
  return el("a.quiet", {href, title: href.includes("musicbrainz") ? "Look up on MusicBrainz" : "Open in Spotify",
    referrerPolicy: "no-referrer", rel: "noopener noreferrer", ...(out ? {target: "_blank"} : {})}, raw(name));
}

export const song = (name, people, id, on) =>
  link("track", name, [name, people.length ? people[0].name : ""].join(" ").trim(), id, on);
export const artists = (people, on) =>
  people.flatMap((p, i) => [i ? raw(", ") : null, link("artist", p.name, p.name, p.id, on)]).filter(Boolean);
