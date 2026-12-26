// The Songs page: everything the app knows, sorted into lists by how the algorithm sees it.
import {$, $$, el, api, live, cap, mmss, word, t as tr, raw, say, LEVELS, drawWave} from "./core.js";
import {fit} from "./stage.js";
import {picklist} from "./pick.js";
import {slide, stop} from "./slide.js";
import {song as songLink, artists} from "./links.js";

const lv = t => t.level === null || t.level === undefined ? -1 : t.level,
    between = (a, b) => t => lv(t) >= a && lv(t) < b;
const GROUPS = [
  ["all", "All songs", "Everything I have analysed", () => true, "#3b4157", "#262a38"],
  ["full", "Full power", "Strobes and flashes all the way", between(.9, 9), "#ff3d5a", "#8d1230"],
  ["high", "High energy", "Driving beat, flashes on the beat", between(.62, .9), "#ff7a3d", "#8c2f16"],
  ["energetic", "Energetic", "Quick lights, only the big hits flash", between(.42, .62), "#ffb547", "#8a5410"],
  ["lively", "Lively", "Lights jump along, no flashes", between(.25, .42), "#8fd14f", "#33611e"],
  ["gentle", "Gentle", "Soft swells on the rhythm", between(.1, .25), "#3fd3b0", "#125a4b"],
  ["calm", "Calm glow", "A slow glow and nothing more", t => lv(t) >= 0 && lv(t) < .1, "#5a96ff", "#1c3777"],
  ["builds", "Big build-ups", "Tension that ends in a drop", t => t.builds >= 2 && t.drops >= 2 && lv(t) >= .42,
      "#c65bff", "#4f1a72"],
  ["steady", "Steady groove", "One beat you can keep dancing to", t => t.groove > .55 && t.builds < 2, "#ff5bb0",
      "#7a1a50"],
  ["dynamic", "Quiet and loud", "Big difference between the parts", t => t.hard > .3 && t.calm > .25, "#7d8bff",
      "#2c3278"],
  ["fast", "Fast", "150 beats a minute and up", t => t.bpm >= 150, "#ff5252", "#6f1616"],
  ["slow", "Slow", "Below 95 beats a minute", t => t.bpm > 0 && t.bpm < 95, "#6fb7c9", "#1f4954"],
];
const SORTS = {
  energy: ["Most energetic first", (a, b) => lv(b) - lv(a)], quiet: ["Calmest first", (a, b) => lv(a) - lv(b)],
      fast: ["Fastest first", (a, b) => b.bpm - a.bpm], slow: ["Slowest first", (a, b) => a.bpm - b.bpm],
  dance: ["Easiest to dance to", (a, b) => (b.groove || 0) - (a.groove || 0)],
      drops: ["Most drops", (a, b) => b.drops - a.drops], title: ["Title", (a, b) => a.title.localeCompare(b.title)],
};
let all = [], pick = "all", sort = "energy", find = "", limit = 80, open = null;

export function build(box) {
  const order = picklist("sort", "Order", v => {
    sort = v;
    limit = 80;
    list();
  });
  order.classList.add("short");
  order.fill(Object.entries(SORTS).map(([v, [name]]) => ({v, name})), sort);
  box.replaceChildren(el("h1", {}, "Songs"), el("p.mut", {id: "songtxt"}), el("button", {
    id: "songnone", type: "button", hidden: true, onclick: () => {
      location.hash = "set";
    }
  }, "Choose a music folder"),
    el("div", {id: "songbox"}, el("div", {id: "lists", role: "group", "aria-label": "Lists"}),
      el("div.row.tools", {}, el("h2", {id: "listname"}), el("input", {
        type: "search", id: "find", placeholder: "Search title, artist or genre", "aria-label": "Search",
            oninput: e => {
          find = e.target.value.toLowerCase();
          limit = 80;
          list();
        }
      }),
        order),
      el("ul", {id: "songlist"}), el("button", {
        id: "more", type: "button", onclick: () => {
          limit += 200;
          list();
        }
      }, "Show more")));
}

export async function load() {
  all = await api("/api/library").catch(() => all);
  const wait = all.filter(t => lv(t) < 0).length, S = live.S;
  $("#songtxt").textContent = !all.length
      ? tr("Nothing here yet. Play some music, or choose your music folder under Settings.") :
    tr("This is how the show sees your music.") + " "
        + tr(wait ? wait + " songs still get their new analysis; that happens in the background."
        : "Tap a song to see its course.")
        + (S && S.library.busy ? " " + cap(tr(S.library.busy)) + "." : "");
  $("#songbox").hidden = !all.length;
  $("#songnone").hidden = !!all.length;
  lists();
  list();
}

function lists() {
  $("#lists").replaceChildren(...GROUPS.map(([id, name, text, test, c1, c2]) => {
    const n = all.filter(test).length;
    return !n && id !== "all" ? null : el("button.list", {
      type: "button", "aria-pressed": pick === id, style: `--c1:${c1};--c2:${c2}`, onclick: () => {
        pick = id;
        limit = 80;
        open = null;
        lists();
        list();
      }
    }, el("b", {}, name), el("span", {}, text), el("em", {}, n + (n === 1 ? " song" : " songs")));
  }).filter(Boolean));
}

const bars = v => el("span.bars",
    {role: "img", "aria-label": v < 0 ? "Not analysed yet" : word(v), title: v < 0 ? "" : word(v)},
    ...[...LEVELS].reverse().map(([a], i) => el(v >= a && v >= 0 ? "i.on" : "i", {style: `height:${5 + i * 3}px`})));

function list() {
  const g = GROUPS.find(q => q[0] === pick),
      L =
      all.filter(t => g[3](t)
      && (!find
      || (t.title + " " + t.artist + " " + t.genre + " " + (t.tags || []).join(" ")).toLowerCase().includes(find)))
      .sort(SORTS[sort][1]);
  $("#listname").textContent = `${tr(g[1])} (${L.length})`;
  $("#songlist").replaceChildren(...L.slice(0, limit).map(row));
  $("#more").hidden = L.length <= limit;
  $$(".song[aria-expanded=true] .name > *").forEach(slide);      // on a phone: tap a song to read its whole title
}

function row(t) {
  const li = el("li", {}), head = el("button.song", {
    type: "button", "aria-expanded": open === t.id, onclick: () => {
      open = open === t.id ? null : t.id;
      list();
    },
    onpointerenter: e => e.pointerType === "mouse" && open !== t.id && $$(".name > *", head).forEach(slide),
    onpointerleave: () => open !== t.id && $$(".name > *", head).forEach(stop)
  },
    bars(lv(t)),
        el("span.name", {}, el("b", {}, el("span", {}, raw(t.title))),
        el("small", {}, el("span", {},
            raw([t.artist, (t.tags && t.tags[0]) || t.genre || t.like].filter(Boolean).join(", "))))),
        el("span.num", {}, t.bpm + " bpm"), el("span.num.dur", {}, mmss(t.dur)));
  li.append(head);
  if (open === t.id) li.append(detail(t));
  return li;
}

function detail(t) {
  const c = el("canvas.course", {"aria-hidden": "true"}), box = el("div.detail", {}, c), S = live.S;
  api("/api/library/song?id=" + encodeURIComponent(t.id)).then(w => {
    const paint = () => {
      if (!c.isConnected)
        return;
      const [g, W, H] = fit(c);
      drawWave(g, W, H, w, w.dur, null);
    };
    paint();
    new ResizeObserver(paint).observe(c);
  }).catch(() => {});
  if (lv(t) >= 0) {
    const m = (n, v, a, b) => el("div.meter", {}, el("span", {}, n),
        el("i", {}, el("b", {style: `width:${Math.round(100 * v)}%`})),
        el("small", {}, v > .66 ? b : v > .33 ? "medium" : a));
    box.append(el("p", {},
        raw(`${tr(word(lv(t)))}: ${tr(GROUPS.find(q => q[1] === word(lv(t)))[2])}. ${t.drops || t.builds ? tr(`Build-ups: ${t.builds || 0}, drops: ${t.drops || 0}`) : tr("No build-ups or drops")}.`)),
      el("div.meters", {}, m("Danceable", t.groove, "loose", "steady beat"),
          m("Punch", t.vim, "soft", "hard-hitting"), m("How busy", t.busy, "sparse", "full"),
          m("Loud parts", t.hard, "few", "most of it"), m("Quiet parts", t.calm, "few", "most of it")));
  } else box.append(el("p.mut", {}, "This song still gets its new analysis."));
  const sp = /^spotify:([A-Za-z0-9]{22})$/.exec(t.id);
  const on = {spotify: S && S.spotify.linked}, id = sp && sp[1], who = t.artist ? [{name: t.artist}] : [];
  box.append(el("p.links", {}, songLink(t.title, who, id, on), who.length ? raw(", ") : null, ...artists(who, on)));
  box.append(el("div.row", {},
      sp && S && S.spotify.linked
      ? el("button.small",
      {type: "button", onclick: () => api("/api/player", {action: "song", value: sp[1]}).catch(() => {})},
      "Play on Spotify")
      : null,
    el("button.small", {
      type: "button", onclick: async () => {
        if (!confirm(tr(`Forget what I know about "${t.title}"? Your music file stays where it is.`)))
          return;
        await api("/api/library/remove", {id: t.id});
        open = null;
        load();
      }
    }, "Forget this song"),
    el("span.mut", {}, {bestand: "From your music folder", spotify: "Learned while you listened"}[t.source] || "")));
  return box;
}
