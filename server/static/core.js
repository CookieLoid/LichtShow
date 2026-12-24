// Shared bits: finding elements, talking to the server, and the latest state.

// --- languages ---------------------------------------------------------------
// The texts in the code are English. words.js has them in the other languages; a key may hold {0} for a part that changes. Everything that
// goes through el(), say() or msg() is translated by itself; names of songs, lights and files are wrapped in raw() and stay as they are.
export const LANGS = [["en", "English"], ["nl", "Nederlands"], ["fr", "Français"], ["de", "Deutsch"]];
const kept = () => {
  try {return localStorage.getItem("lang");} catch {return null;}
};
export const lang = LANGS.some(l => l[0] === kept()) ? kept() : "en";
const exact = new Map(), loose = [], done = new Map();
export const missing = new Set();                       // texts without a translation, to check the list
if (lang !== "en") try {
  const col = LANGS.findIndex(l => l[0] === lang);
  for (const w of (await import("./words.js")).WORDS) {
    if (!w[0].includes("{0}")) {
      exact.set(w[0], w[col]);
      continue;
    }
    loose.push([new RegExp("^" + w[0].replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{\d\}/g, "(.+?)") + "$", "s"),
        w[col], w[0].length]);
  }
  loose.sort((a, b) => b[2] - a[2]);
} catch (e) {console.warn("No translation:", e);}
document.documentElement.lang = lang;

export function t(s, quiet) {
  if (lang === "en" || typeof s !== "string" || !/[a-z]{2}/i.test(s)) return s;
  if (done.has(s)) return done.get(s);
  const [, a, m, z] = /^(\s*)(.*?)(\s*)$/s.exec(s);
  let r = exact.get(m);
  if (r === undefined)
    for (const [re, w] of loose) {
      const q = re.exec(m);
      if (q) {
        r = w.replace(/\{(\d)\}/g, (_, i) => t(q[+i + 1], true));
        break;
      }
    }
  if (r === undefined) {
    if (!quiet) missing.add(m);
    r = m;
  }
  if (done.size > 3000) done.clear();
  done.set(s, r = a + r + z);
  return r;
}

export const raw = s => document.createTextNode(s === null || s === undefined ? "" : s);
export const say = (e, s) => {
  s = t(s);
  if (e.textContent !== s) e.textContent = s;
};

// the language is a setting of the app: every screen that is open changes along
export function follow(l) {
  if (!l || l === lang) return;
  try {localStorage.setItem("lang", l);} catch {return;}
  if (kept() === l) location.reload();
}

const SPOKEN = ["placeholder", "title", "aria-label"];
if (lang !== "en") {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) w.currentNode.data = t(w.currentNode.data);
  document.querySelectorAll("[placeholder],[aria-label]").forEach(e =>
      SPOKEN.forEach(k => e.hasAttribute(k) && e.setAttribute(k, t(e.getAttribute(k)))));
}

// --- the page and the server ----------------------------------------------------
export const $ = (q, e = document) => e.querySelector(q), $$ = (q, e = document) => [...e.querySelectorAll(q)];
export const live = {ws: null, S: null, touched: {}};
export const send = m => live.ws && live.ws.readyState === 1 && live.ws.send(JSON.stringify(m));
export const set = v => {
  for (const k in v)
    live.touched[k] = Date.now();
  if (live.S)
    Object.assign(live.S.settings, v);
  send({cmd: "set", values: v});
};
// what you are just moving yourself is not pulled back
export const fresh = k => Date.now() - (live.touched[k] || 0) > 900;

// el("button.main", {onclick: f}, "Text", child)
export function el(tag, props = {}, ...kids) {
  const [name, ...cl] = tag.split("."), e = document.createElement(name || "div");
  if (cl.length) e.className = cl.join(" ");
  for (const [k, v] of Object.entries(props)) {
    const q = SPOKEN.includes(k) ? t(v) : v;
    k.includes("-") || k === "role" || k === "for" ? e.setAttribute(k, q) : e[k] = q;
  }
  e.append(...kids.filter(k => k !== null && k !== undefined && k !== false).map(k => t(k)));
  return e;
}

const NS = "http://www.w3.org/2000/svg";
const ICON = {
  calm: "M3 14c3 0 3-4 6-4s3 4 6 4 3-4 6-4",
  soft: "M3 15c2.6 0 2.4-7 5-7s2.4 8 5 8 2.4-8 5-8c1.5 0 2 1.5 3 3",
  show: "M3 5h18M7 5l-3 14M7 5l3 14M17 5l-3 14M17 5l3 14",
  songs: "M9 18V6l11-2v12M9 18a3 3 0 1 1-3-3 3 3 0 0 1 3 3zM20 16a3 3 0 1 1-3-3 3 3 0 0 1 3 3z",
  look: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5",
  settings: "M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M18.7 5.3l-2.1 2.1M7.4 16.6l-2.1 2.1",
  folder: "M3 6.5h6l2 2.5h10v10H3z",
  up: "M12 19V6M6 12l6-6 6 6",
  check: "M4 12.5 9.5 18 20 6.5",
  close: "M6 6l12 12M18 6 6 18",
  undo: "M9 5 4 10l5 5M4 10h10a5.5 5.5 0 0 1 0 11h-4",
  redo: "M15 5l5 5-5 5M20 10H10a5.5 5.5 0 0 0 0 11h4",
  lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
};

export function icon(name) {
  const s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("aria-hidden", "true");
  s.setAttribute("class", "ic");
  p.setAttribute("d", ICON[name]);
  s.append(p);
  return s;
}

let msgT;

export function msg(s) {
  const m = $("#msg");
  m.textContent = t(s);
  m.hidden = false;
  clearTimeout(msgT);
  msgT = setTimeout(() => m.hidden = true, 7000);
}

export async function api(path, body) {
  const r = await fetch(path,
      body === undefined ? {}
      : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const q = await r.text();
  let d = {};
  try {d = JSON.parse(q);} catch {
    d = {error: q};
  }
  if (!r.ok) {
    msg(d.error || "Something went wrong");
    throw new Error(d.error);
  }
  return d;
}

export const cap = a => a ? a[0].toUpperCase() + a.slice(1) : "";
export const mmss = t => {
  t = Math.max(0, Math.floor(t));
  return Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
};

// How energetic the show makes a song, in words. The Songs page sorts by the same steps.
export const LEVELS = [[.9, "Full power"], [.62, "High energy"], [.42, "Energetic"], [.25, "Lively"], [.1, "Gentle"],
    [-1, "Calm glow"]];
export const word = v => LEVELS.find(l => v >= l[0])[1];
export const MODES = [
  ["calm", .1, "Calm", "A slow glow that breathes with the rhythm"],
  ["soft", .4, "Soft", "Lights swell on the beat, nothing sudden"],
  ["default", 1, "Default", "The full show: flashes and strobes where the music asks for them"],
  ["high", 1.3, "High", "One step further: more hits on every kick and bass, and bigger drops"],
];

// The course of a song as a wave: warm where there is a lot of bass, with build-ups shaded and a mark on every drop.
// F: what the app expects of the next half minute of a song it does not know yet, in grey: per two seconds how loud, on the scale of the wave itself, and
// fainter where it is less sure. In a set of hours half a minute is only a few pixels wide, so there it gets a magnified piece of its own.
export function drawWave(g, w, h, W, d, t, F) {
  const px = t === null ? w : t / d * w, bins = W.bins || [], step = 4, n = Math.floor(w / step), mid = h * .54,
      grey = k => `rgba(178,184,200,${k.toFixed(2)})`;
  const span = F ? F.level.length * 2 : 0, real = span / d * w,
      wide = F ? Math.min(w - px, Math.max(real, Math.min(150, w * .2))) : 0, lens = wide > real * 1.05,
      to = s => px + s * (lens ? wide / span : w / d);
  let hi = 88;
  if (F) {
    const q = bins.filter(Boolean).map(b => b[0]).sort((a, b) => a - b);
    if (q.length > 7)
      hi = Math.max(30, q[Math.floor(q.length * .97)]);
  }      // as high as the loudest part so far
  if (F && F.drop !== null && F.drop < 16) {
    const a = to(F.drop);
    if (a < w) {
      g.fillStyle = grey(.1);
      g.beginPath();
      g.roundRect(px, 10, Math.max(2, a - px), h - 10, 4);
      g.fill();
    }
  }
  for (const x of W.builds || []) {
    const [a, b] = Array.isArray(x) ? x : [x, x];
    g.fillStyle = "rgba(255,181,71,.13)";
    g.beginPath();
    g.roundRect(a / d * w, 10, Math.max(2, (b - a) / d * w), h - 10, 4);
    g.fill();
  }
  for (let i = 0; i < n; i++) {
    let v = null;                                          // the loudest bit within this bar
    const a0 = Math.floor(i * bins.length / n), a1 = Math.max(Math.floor((i + 1) * bins.length / n), a0 + 1);
    for (let j = a0; j < a1 && j < bins.length; j++) if (bins[j] && (!v || bins[j][0] > v[0])) v = bins[j];
    const x = i * step, on = x < px;
    // so many seconds from now
    const s = F && !on && (lens || !v) ? (x + 1.5 - px) / (lens ? wide / span : w / d) : -1;
    if (s >= 0 && s < span) {
      const k = Math.floor(s / 2),
          a = Math.max(1.5, Math.pow(Math.min(1, hi / 100 * F.level[k] / 100), 1.5) * (mid - 12));
      g.fillStyle = grey(Math.max(.14, .8 - 1.55 * F.doubt[k] / 100));
      g.beginPath();
      g.roundRect(x, mid - a, 2.5, a * 1.72, 1.25);
      g.fill();
      continue;
    }
    if (!v) {
      g.fillStyle = on ? "#6b7180" : "#343844";
      g.fillRect(x, mid - 1, 2.5, 2);
      continue;
    }
    const a = Math.max(1.5, Math.pow(v[0] / 100, 1.5) * (mid - 12)), hue = 200 - 165 * Math.pow(v[1] / 100, 1.6);
    g.fillStyle = on ? `hsl(${hue} 95% 66%)` : `hsl(${hue} 26% 38%)`;
    g.beginPath();
    g.roundRect(x, mid - a, 2.5, a * 1.72, 1.25);
    g.fill();
  }
  for (const x of W.drops || []) {
    const q = x / d * w;
    g.fillStyle = t === null || x < t ? "#ffb547" : "#f1f2f6";
    g.beginPath();
    g.moveTo(q - 4, 0);
    g.lineTo(q + 4, 0);
    g.lineTo(q, 7);
    g.fill();
  }
  if (lens && wide > 60) {
    g.strokeStyle = grey(.35);
    g.lineWidth = 1;
    g.beginPath();
    g.moveTo(px + wide - .5, 14);
    g.lineTo(px + wide - .5, h - 14);
    g.stroke();
    g.fillStyle = grey(.6);
    g.font = "11px system-ui, sans-serif";
    g.textAlign = "right";
    g.fillText(`${span} s`, px + wide - 5, h - 3);
  }
  if (F && F.drop !== null && to(F.drop) < w) {
    const q = to(F.drop);
    g.strokeStyle = grey(Math.min(.95, F.sure + .1));
    g.lineWidth = 1.2;
    g.beginPath();
    g.moveTo(q - 4, .8);
    g.lineTo(q + 4, .8);
    g.lineTo(q, 7);
    g.closePath();
    g.stroke();
  }      // an open mark: only expected
  return px;
}

// lasers join the show at High, and at Default only if you ask for it
export const armed = s => s.lasers !== false && s.strobe && s.intensity > (s.lasers_default ? .85 : 1.15);
