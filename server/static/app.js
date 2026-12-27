// Start of the page: signing in, the live connection, the Show page and the player.
import {$, $$, el, icon, api, live, send, msg, cap, mmss, word, t, raw, say, fresh, follow, LEVELS, MODES, drawWave,
    armed} from "./core.js";
import {Stage, Spectrum, BANDS, dress, ages, fit} from "./stage.js";
import {tick} from "./viz.js";
import * as look from "./look.js";
import * as songs from "./songs.js";
import * as settings from "./settings.js";
import * as setup from "./setup.js";
import * as builder from "./builder.js";
import {keepSliding} from "./slide.js";
import {song as songLink, artists} from "./links.js";
import "./sound.js";

let page = "show", S = null, kick = 0;
keepSliding($("#title"));
keepSliding($("#sub"));
const stage = new Stage($("#stage")), spectrum = new Spectrum($("#spectrum"));

// --- connection -------------------------------------------------------------
const view = ok => {
  $("#login").hidden = ok;
  $("#app").hidden = !ok;
  $("#bar").hidden = !ok;
};

async function connect() {
  const r = await fetch("/api/hello").catch(() => null);
  if (!r) {
    msg("Can't reach the server, trying again");
    return setTimeout(connect, 3000);
  }
  // opened by start-windows.ps1
  const code = location.hash.startsWith("#code=") && decodeURIComponent(location.hash.slice(6));
  if (code) history.replaceState(null, "", location.pathname);
  if (r.status === 401) {
    if (code) try {
      await api("/login", {key: code});
      return connect();
    } catch {}
    return view(false);
  }
  const {build} = await r.json().catch(() => ({}));
  if (live.build && build && build !== live.build)
    // the app was updated while this page was open; what you were building is kept as a draft
    return location.reload();
  live.build = build;
  view(true);
  if (page === "songs") songs.load();      // just signed in, or the server is back
  const ws =
      live.ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws?bron=gsm");
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.modes) live.modes = m.modes;
    if (m.lamps) {
      live.now = m.lamps[m.lamps.length - 1];
      stage.push(m.lamps, m.fx, m.sp, m.lz, m.mv || null);
      spectrum.set(m.sp, m.k);
      kick = m.k;
    }
    if (m.act) live.act = stage.set.cast = m.act;         // who plays: comes only when it changes
    look.frame(m);
    setup.frame(m);
    builder.frame(m);
    if (m.state)
      try {
        draw(m.state);
      } finally {
        document.body.classList.remove("waiting");
      }        // before this there is nothing true to show
  };
  ws.onopen = () => watch(true);
  ws.onclose = () => setTimeout(connect, 1500);
}

$("#login").onsubmit = async e => {
  e.preventDefault();
  try {
    await api("/login", {key: $("#key").value});
    connect();
  } catch {}
};

// --- Show page --------------------------------------------------------------
const PART = {groove: "Groove", break: "Quiet part", build: "Build-up", drop: "Drop", stil: "Silence"};
const put = (id, s) => say($(id), s), name = (id, s) => {
  const e = $(id);
  if (e.textContent !== s)
    e.textContent = s;
};
// Between two songs, and while the app makes up its mind, texts would jump up and down. A new value has to last for a while before it shows.
const slow = {};

function steady(k, v, ms) {
  const o = slow[k] || (slow[k] = {v, n: v, t: 0}), now = Date.now();
  if (v !== o.n) {
    o.n = v;
    o.t = now;
  }
  if (now - o.t >= ms) o.v = v;
  return o.v;
}

let lastTrack = null, lastAt = 0, songNow = "", songAt = 0;
// The four Intensity buttons show the real algorithm with the music of now; the server only sends that to a page that shows them.
let watching = false;

function watch(again) {
  const on = !document.hidden && (page === "show" || page === "look" || !$("#setup").hidden);
  if (on === watching && !again) return;
  watching = on;
  send({cmd: "modes", on});
}

const BASIS = {plan: "Follows Spotify's own analysis, because I can't hear it",
    bestand: "Based on your own music file", spotify: "Based on what I learned from earlier plays",
    gehoord: "Based on what I heard just now"};
let lampK = "", lampT = 0, lampAll = false;
let dots = [];                           // the small live lights in the list: [element, channel, colour shown]

// one button per light, with its own live light in it: tap it to switch the light on or off
function lamps(L) {
  const groups = [];                     // a gradient strip has several channels, but it is one light with one switch
  L.forEach((q, i) => {
    const g = groups.find(x => x.q.id === q.id);
    if (g)
      g.at.push(i);
    else groups.push({q, at: [i]});
  });
  const off = groups.filter(g => !g.q.on).length, k = JSON.stringify(L);
  stage.on = L.map(q => q.on);
  put("#lampnote span",
      off ? `${groups.length - off} of ${groups.length} lights in the show` : "Tap a light to switch it on or off");
  $("#allon").hidden = !off;
  const many = groups.length > 12;
  $("#lamps").classList.toggle("swipe", many && !lampAll);
  $("#lampmore").hidden = !many;
  if (many)
    // a long list becomes two rows to swipe through
    put("#lampmore", lampAll ? "Show fewer" : "Show all lights");
  if (k === lampK || Date.now() - lampT < 700) return;
  lampK = k;
  dots = [];
  $("#lamps").replaceChildren(...groups.map(({q, at}) => el("button", {
    type: "button", "aria-pressed": q.on, title: q.name, onclick: e => {
      const on = !q.on;
      lampT = Date.now();
      L.forEach(x => {
        if (x.id === q.id)
          x.on = on;
      });
      stage.on = L.map(x => x.on);
      e.currentTarget.setAttribute("aria-pressed", on);
      send({cmd: "lamp", id: q.id, on});
    }
  },
    el("span", {}, ...at.map(i => {
      const d = el("i");
      dots.push([d, i, ""]);
      return d;
    })), raw(q.name.replace(/ spot$/, "")), el("small", {}, "off"))));
}

function glow() {                        // the live lights show exactly what each lamp gets
  for (const d of dots) {
    const p = stage.soft[d[1]], c = p ? `rgb(${p.map(Math.round)})` : "#000";
    if (c !== d[2])
      d[0].style.color = d[2] = c;
  }
}

// The title and every artist are links; they are only made again when something changes, so a click is never lost
let credited = "";

function credit(st) {
  const k = st.track, now = st.video && st.known ? t("now:") + " " + st.known : "",
      key = JSON.stringify([k.name, k.people, k.link, k.on, now]);
  if (key === credited) return;
  credited = key;
  $("#title span").replaceChildren(k.on ? songLink(k.name, k.people, k.link, k.on) : raw(k.name));
  $("#sub span").replaceChildren(...artists(k.people, k.on || {}), raw(now && k.people.length ? ", " + now : now));
}

function draw(st) {
  if (st.track) {
    lastTrack = st.track;
    lastAt = Date.now();
  } else if (lastTrack && Date.now() - lastAt < 5000) {
    st.track = lastTrack;
    st.pos = null;
  }       // between two songs
  const song = st.track ? st.track.name + "|" + st.track.artist : "";
  if (song !== songNow) {
    songNow = song;
    songAt = Date.now();
    for (const k of ["genre", "word", "level", "bpm"])
      delete slow[k];
  }      // a new song: what the card said about the old one is no longer true
  S = live.S = st;
  const s = st.settings, g = st.genre, silent = st.section === "stil", debug = s.debug;
  follow(s.lang);
  setup.state(st);
  watch();
  ages(st.age || 0);
  if (fresh("stage") && fresh("focus")) dress(s);
  document.body.classList.toggle("focus", !!s.focus);
  $("#focuschip").hidden = !s.focus;
  $("#info").hidden = !!s.focus && !debug && s.running;
  if (st.track) credit(st);
  else {
    credited = "";
    name("#title span", st.known || t(steady("title", st.source ? "Unknown song" : "No music yet", 4000)));
    name("#sub span",
        t(steady("sub", st.source ? "Play it through Spotify to see the title" : "Play something to begin", 4000)));
  }
  const art = st.track && st.track.art || "";
  $("#art").hidden = !art;
  if ($("#art").dataset.src !== art) {
    $("#art").dataset.src = art;
    if (art)
      $("#art").src = art;
    $("#blur").style.backgroundImage = art ? `url("${encodeURI(art)}")` : "none";
  }
  $("#nosound").hidden = !st.silent;
  $("#pairbox").hidden = !st.pairing;
  name("#paircode", st.pairing || "");
  const busy = st.agent && steady("busy", !!(st.playing && !st.video && st.agent.state === "bezet"), 6000);
  $("#busy").hidden = !busy;
  if (busy) {
    $("#nosound").hidden = true;
    name("#busytxt",
        t(`Spotify keeps ${st.agent.dev.split(" (")[0]} to itself. In Spotify, go to Settings > Playback, turn off exclusive mode and restart Spotify.`)
        + " "
        + t(st.known ? "I already know this song, so the show follows Spotify's clock."
        : "Until then the light stays calm for this song."));
  }
  $("#run").setAttribute("aria-pressed", s.running);
  put("#run", s.running ? "Stop show" : "Start show");
  $("#off").hidden = s.running;
  name("#modetxt",
      s.focus ? t("Focus mode keeps every step soft: a higher one only moves more, and nothing ever flashes.")
      : t((MODES.find(m => Math.abs(m[1] - s.intensity) < .02)
      || [0, 0, 0, `Your own setting: ${Math.round(s.intensity * 100)}%`])[3])
      + (s.strobe || s.focus ? "" : ". " + t("Flashing is switched off.")));
  // Normally this card only tells what stays the same for a while. With Debug on it shows everything, as it happens.
  const calm = (k, v, ms) => debug ? v
      : steady(k, v, Date.now() - songAt < 8000 ? 0 : v === "-" || v === "" || v < 0 ? 9000 : ms);
  put("#doing", !s.running ? "Press Start show and play some music" : debug ? st.doing : "");
  $("#doing").hidden = !debug && s.running;
  // the server only sends a tempo it is sure of
  put("#bpm", steady("bpm", silent || !st.tempo ? "-" : st.tempo + " bpm", silent ? 9000 : 0));
  $("#partbox").hidden = !debug;
  if (debug) {
    name("#part", t(PART[st.section]) + (st.section === "break" && st.rising ? ", " + t("building tension") : ""));
    details(st);
  }
  $("#debug").hidden = !debug;
  stage.lasers.armed = s.running && armed(s);
  const lv = calm("level", g && !silent ? g.level : -1, 0), wd = calm("word", lv < 0 ? "-" : word(lv), 4000);
  put("#energyword", wd);
  const at = LEVELS.length - 1 - LEVELS.findIndex(l => l[1] === wd);
  [...$("#energybar").children].forEach((e, i) => e.classList.toggle("on", wd !== "-" && i <= at));
  if (g && g.wait && !silent) {
    for (const k of ["genre", "word", "level"])
      delete slow[k];
    name("#genre", t("Still listening"));
  }      // no guess before the app has heard enough
  else name("#genre", cap(t(calm("genre", g && !silent && g.name ? g.name : "-", 4000))));
  const app = st.source === "pc" && st.agent && (st.video || !st.playing) && st.agent.app
      && st.agent.app !== "spotify"
      ? "Listening to " + cap(st.agent.app) : "";
  name("#basis",
      calm("basis",
      silent && !st.known ? ""
      : [app,
      st.known ? BASIS[st.origin] || "I know this song"
      : st.learning
      ? debug ? `New to me, I have learned ${Math.round(st.learning * 100)}% so far`
      : "New to me, I learn it while it plays"
      : st.source ? "Following it by ear" : ""].filter(Boolean)
      .map(q => t(q))
      .concat(silent || !(st.own || []).length ? []
      : t("What stands out") + ": " + st.own.map(q => t(q)).join(", "))
      .join(". "),
      3000));
  lamps(st.hue.lamps);
  player(st);
  look.state(st);
  settings.state(st);
}

function details(st) {                    // Debug: what the algorithm measures right now
  const g = st.genre || {},
      v = x => x === null || x === undefined ? "-"
      : typeof x === "number" ? String(Math.round(x * 100) / 100) : x === true ? "yes" : x === false ? "no" : x;
  const L = [["Section", st.section], ["To the drop", st.to_drop], ["Show strength", st.heat], ["Drive", st.club],
      ["Style", st.style], ["Loudness", st.level], ["Flash softness", st.feather], ["Groove", g.groove],
      ["Genre energy", g.energy],
  ["Song level", g.level], ["Sound from", st.source], ["Known from", st.origin], ["Match", st.sync],
      ["Learned", st.learning], ["Position", st.pos], ["PC program", st.agent && st.agent.state]];
  $("#debug").replaceChildren(...L.map(([k, x]) => el("div", {}, el("dt", {}, k), el("dd", {}, raw(v(x))))));
}

$("#focuschip").prepend(icon("lock"));
$("#focuschip").onclick = () => open("set");
let taps = [];                          // a secret: who taps the DJ five times
$("#stage").addEventListener("click", e => {
  const now = performance.now(), b = stage.podium && stage.podium.box, c = e.currentTarget.getBoundingClientRect(),
      x = e.clientX - c.left, y = e.clientY - c.top;
  if (!b || Math.abs(x - b.x) > c.width * .09 || Math.abs(y - b.y) > c.height * .2)
    return;
  taps = [...taps.filter(t => now - t < 3000), now];
  if (taps.length >= 5) {
    taps = [];
    send({cmd: "burn"});
  }
});
$("#run").onclick = () => send({cmd: "toggle"});
$("#lampmore").onclick = () => {
  lampAll = !lampAll;
  if (S) lamps(S.hue.lamps);
};
$("#allon").onclick = () => {
  lampK = "";
  send({cmd: "lamp", id: "all", on: true});
};
$("#pairok").onclick = () => api("/api/pair", {ok: true});
$("#pairno").onclick = () => api("/api/pair", {ok: false});
$("#bands").append(...BANDS.map(([n, w, c]) => el("span", {style: `flex:${w};color:${c}`}, n)));
$("#energybar").append(...LEVELS.map(() => el("i")));

// --- player -----------------------------------------------------------------
let W = {id: null, bins: []}, waveAt = 0, posAt = 0, pos0 = 0, dragTo = null, waveBusy = false;
const PLAY = "M7 4.5v15l12-7.5z", PAUSE = "M6 5h4.2v14H6zM13.8 5H18v14h-4.2z";
const dur = () => S && S.track ? S.track.dur || 1 : 1;
const here = () => dragTo !== null ? dragTo
    : Math.min(dur(), pos0 + (S && S.playing ? (performance.now() - posAt) / 1000 : 0));

function player(st) {
  const p = $("#player");
  p.hidden = !st.track && !st.source;
  p.classList.toggle("bare", !st.track);
  if (!st.track) return;
  p.classList.toggle("live", !!st.video && !st.track.dur);
  ["shuffle", "prev", "next", "repeat"].forEach(k => $("#" + k).hidden = !!st.video);
  if (st.pos !== null) {                  // a small difference is network noise: don't let the line jump
    const h = here();
    if (Math.abs(h - st.pos) > .4 || !st.playing || dragTo === null && W.id !== st.track.id) {
      pos0 = st.pos;
      posAt = performance.now();
    }
  }
  p.classList.toggle("can", st.control && (!st.video || st.video.seek));
  $("#relink").hidden = st.control || st.video || !st.spotify.linked;
  $$("#keys button").forEach(b => b.disabled = !st.control);
  $("#play").setAttribute("aria-label", t(st.playing ? "Pause" : "Play"));
  $("#play path").setAttribute("d", st.playing ? PAUSE : PLAY);
  $("#shuffle").setAttribute("aria-pressed", st.shuffle);
  $("#repeat").setAttribute("aria-pressed", st.repeat !== "off");
  $("#repeat").classList.toggle("one", st.repeat === "track");
  $("#repeat").setAttribute("aria-label",
      t({off: "Repeat is off", context: "Repeating the list", track: "Repeating this song"}[st.repeat]));
  if (!waveBusy && (W.id !== st.track.id && Date.now() - waveAt > 700 || !W.full && Date.now() - waveAt > 3000)) {
    waveBusy = true;
    waveAt = Date.now();
    fetch("/api/wave").then(r => r.json()).then(w => {
      if (S.track && w.id === S.track.id)
        W = w;
    }).catch(() => {}).finally(() => waveBusy = false);
  }
}

// the expected course of an unknown song, that glides along instead of jumping
let F = null;

function expect() {
  const n = S.ahead;
  if (!n || dragTo !== null) return F = null;
  if (!F || F.song !== S.track.id)
    return F = {song: S.track.id, level: [...n.level], doubt: [...n.doubt], drop: n.drop, sure: n.sure, from: n,
        at: performance.now()};
  if (F.from !== n) {
    F.from = n;
    F.at = performance.now();
    if (n.drop === null || F.drop === null) F.drop = n.drop;
  }
  const past = S.playing ? (performance.now() - F.at) / 1000 : 0;
  for (const k of ["level", "doubt"])
    n[k].forEach((v, i) => F[k][i] += (v - F[k][i]) * .06);
  F.sure += (n.sure - F.sure) * .06;
  if (n.drop !== null) {
    const to = Math.max(0, n.drop - past);
    F.drop += (to - F.drop) * .08;
  }
  return F;
}

function wave() {
  if (!S || !S.track) return;
  const c = $("#wave"), d = dur(), at = here(), ok = W.id === S.track.id, [g, w, h] = fit(c),
      px = drawWave(g, w, h, ok ? W : {}, d, at, ok && !W.full ? expect() : null);
  g.fillStyle = "#fff";
  g.beginPath();
  g.roundRect(Math.min(w - 2, px), 8, 2, h - 8, 1);
  g.fill();
  const a = mmss(at);
  if ($("#t0").textContent !== a) {
    name("#t0", a);
    c.setAttribute("aria-valuenow", Math.floor(at));
    c.setAttribute("aria-valuemax", Math.floor(d));
    c.setAttribute("aria-valuetext", `${a} of ${mmss(d)}`);
  }
  name("#t1", mmss(d));
  put("#tinfo", ok && !W.full ? F ? "New to me: grey is what I expect next" : "The wave grows while you listen" : "");
}

const ctl = (action, value) => api("/api/player", {action, value}).catch(() => {});
const jump = to => {
  to = Math.min(Math.max(0, to), dur() - 1);
  pos0 = to;
  posAt = performance.now();
  ctl("seek", to);
};
const can = () => S && S.control && (!S.video || S.video.seek);
{
  const c = $("#wave"), at = e => {
    const b = c.getBoundingClientRect();
    return Math.min(1, Math.max(0, (e.clientX - b.left) / b.width)) * dur();
  };
  c.onpointerdown = e => {
    if (can()) {
      c.setPointerCapture(e.pointerId);
      dragTo = at(e);
    }
  };
  c.onpointermove = e => {if (dragTo !== null) dragTo = at(e);};
  c.onpointerup = () => {
    if (dragTo !== null) {
      const to = dragTo;
      dragTo = null;
      jump(to);
    }
  };
  c.onpointercancel = () => dragTo = null;
  c.onkeydown = e => {
    const q = {ArrowLeft: -5, ArrowRight: 5}[e.key];
    if (q && can()) {
      e.preventDefault();
      jump(here() + q);
    }
  };
}
$("#play").onclick = () => {
  const p = S.playing;
  pos0 = here();
  posAt = performance.now();
  ctl(p ? "pause" : "play");
};
$("#next").onclick = () => ctl("next");
$("#prev").onclick = () => here() > 4 ? jump(0) : ctl("previous");
$("#shuffle").onclick = () => ctl("shuffle", !S.shuffle);
$("#repeat").onclick = () => ctl("repeat", {off: "context", context: "track", track: "off"}[S.repeat]);

// --- pages and drawing ------------------------------------------------------
function open(p) {
  if (page === "look" && p !== "look") look.leave();
  page = p;
  $$("[data-page]").forEach(b => b.dataset.page === p ? b.setAttribute("aria-current", "page")
      : b.removeAttribute("aria-current"));
  ["show", "songs", "look", "set"].forEach(q => $("#p-" + q).hidden = q !== p);
  scrollTo(0, 0);
  if (p === "songs") songs.load();
  if (p === "set") settings.about();
  watch();
  history.replaceState(null, "", p === "show" ? location.pathname : "#" + p);
}

$$("[data-page]").forEach(b => {
  b.prepend(icon({set: "settings"}[b.dataset.page] || b.dataset.page));
  b.onclick = () => open(b.dataset.page);
});
look.build($("#p-look"));
songs.build($("#p-songs"));
settings.build($("#p-set"), () => setup.go(0));
look.modeButtons($("#modes"));
if (!navigator.mediaDevices?.getDisplayMedia)
  document.body.classList.add("nocap");      // a phone cannot share the sound of its apps
let shown = 0;

function loop(now) {
  requestAnimationFrame(loop);
  if (now - shown < 14) return;          // 60 pictures a second are enough, also on a screen that can show 120
  shown = now;
  if (document.hidden) return;
  if (builder.opened()) return builder.draw(now);
  if (page === "show" && $("#setup").hidden) {
    stage.draw(now, kick, !!S && !S.settings.running);
    glow();
    wave();
    if (!S || !S.settings.focus) {
      spectrum.draw(now);
      $("#pulse").style.setProperty("--k", (spectrum.kick || 0).toFixed(2));
    }
  }
  if (page === "look") look.draw(now);
  setup.draw(now);
  tick(now);
}

requestAnimationFrame(loop);
const there = () => ["songs", "look", "set"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "show";
if (there() !== "show") open(there());
document.addEventListener("visibilitychange", () => watch());
addEventListener("hashchange", () => {if (there() !== page) open(there());});
connect();
