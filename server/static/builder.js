// The stage builder: put parts on the stage, drag them where you want, and see at once how your lights play on them.
// It works on the same plain
// data as the stages of the app. The picture is the real stage; on top lies a see-through layer that catches the
// mouse or finger.
import {$, $$, el, api, icon as sign, msg, raw, say, send, t} from "./core.js";
import {Stage, fit} from "./stage.js";
import {BASE, water} from "./podium.js";
import {DJ} from "./act.js";
import {KINDS, GROUPS, amount, depth, has, paint} from "./decor.js";

const LIMIT = {items: 220, spots: 24, places: 60, moves: 32}, WIDE = 16 / 9,
    SPECIAL = {band: "Performers", low: "Lasers on the floor", high: "Lasers up high"};
const lim = (x, a, b) => Math.min(b, Math.max(a, x)), r4 = v => Math.round(v * 1e4) / 1e4,
    copy = o => JSON.parse(JSON.stringify(o)), DEG = 180 / Math.PI;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// finger: the last touch was no mouse; mark: the part whose row in the list is pointed at
let root = null, stage, over, D, id, done, sel = null, tab = "add", undo = [], redo = [], saved = "", rev = 0,
    demo = false, lights = 0, drag = null, frames = null, kick = 0, coalesce = "", coalT = 0, guide = false,
    finger = matchMedia("(pointer: coarse)").matches, mark = -1;

// the music decides who plays; here you see whether they fit
const WHO = [["DJ", DJ], ["Band", {kind: "band", kit: ["vocals", "electric", "bass", "keys", "drums"]}],
    ["Orchestra", {kind: "orchestra", kit: []}], ["Solo", {kind: "solo", kit: ["vocals", "acoustic"]}]];
const plain = () => {
  const {rev, ...d} = D;
  return d;
}, text = () => JSON.stringify(plain()), dirty = () => text() !== saved;
const bump = () => {
  D = stage.own.design = {...D, rev: ++rev};
};                    // the drawing only looks again when this changes
const pick = () => typeof sel === "number" ? D.items[sel] : sel ? D[sel] : null;

// --- changes, with undo ---------------------------------------------------------
function before(what = "") {              // remember how it was; sliding on with the same control counts as one step
  if (what && what === coalesce && Date.now() - coalT < 900) {
    coalT = Date.now();
    return;
  }
  coalesce = what;
  coalT = Date.now();
  undo.push(text());
  if (undo.length > 100) undo.shift();
  redo = [];
}

function after(quiet) {
  bump();
  const d = dirty();
  try {
    d ? localStorage.setItem("stage-draft", JSON.stringify({id, d: plain()}))
        : localStorage.removeItem("stage-draft");
  } catch {}
  if (!quiet)
    panel();
  buttons();
}

const change = (f, what) => {
  before(what);
  f(pick());
  after(what);
};

function step(from, to) {
  if (!from.length)
    return;
  to.push(text());
  D = {...JSON.parse(from.pop())};
  coalesce = "";
  if (typeof sel === "number" && sel >= D.items.length)
    sel = null;
  select(sel);
  after();
  $("#bname").value = D.name;
  $("#bauthor") && ($("#bauthor").value = D.author || "");
}

function buttons() {
  $("#bundo").disabled = !undo.length;
  $("#bredo").disabled = !redo.length;
  $("#bsave").disabled = !!id && !dirty();
}

const total = f => D.items.reduce((n, o) => n + (f(o) ? 1 + !!o.pair : 0), 0);

function room(o) {                        // the server has the same limits; here they come with a word in time
  const place = q => q.type === "spot" || q.lamp, more = 1 + !!o.pair;
  if (D.items.length >= LIMIT.items) return msg(`A stage can hold ${LIMIT.items} parts at most`), false;
  if (o.type === "spot" && total(q => q.type === "spot") + more > LIMIT.spots)
    return msg(`A stage can hold ${LIMIT.spots} moving spots at most`), false;
  if (place(o) && total(place) + more > LIMIT.places)
    return msg(`A stage can hold ${LIMIT.places} places for lights at most`), false;
  if (o.move && total(q => q.move) + more > LIMIT.moves)
    return msg(`A stage can hold ${LIMIT.moves} moving parts at most`), false;
  return true;
}

function add(o) {
  if (!room(o))
    return;
  before();
  D.items = [...D.items, o];
  select(D.items.length - 1, "part");
  after();
}

function fresh(type) {
  const K = KINDS[type],
      o = {type, x: .5,
      y: K.group === "back" ? K.h / 2 : K.base ? lim(.7 - K.h / 2, .1, .7) : type === "spot" ? .12 : .38, w: r4(K.w),
      h: r4(K.h)};
  if (type === "truss")
    o.y = .06;
  if (K.glow) o.lamp = true;
  if (type === "castle") o.y = .5;
  return o;
}

const twin = () => {
  const o = pick();
  if (typeof sel === "number")
    add({...copy(o), x: r4(lim(o.x + .03, -.5, 1.5)), y: r4(lim(o.y + .03, -.5, 1.5))});
};

function quarter() {
  change(o => {
    const v = ((o.turn || 0) + 270) % 360 - 180 || 0;
    v ? o.turn = v === -180 ? 180 : v : delete o.turn;
  });
}       // onto a mast, a wall or upside down, a quarter turn at a time

function drop() {
  if (typeof sel !== "number")
    return;
  before();
  D.items = D.items.filter((_, i) => i !== sel);
  select(null, tab === "part" ? "add" : tab);
  after();
}

function order(up) {                      // one step forward or backward, among the parts at the same depth
  const o = pick(), z = depth(o);
  let j = sel;
  do j += up ? 1 : -1; while (D.items[j] && depth(D.items[j]) !== z);
  if (!D.items[j])
    return;
  before();
  const L = D.items.filter((_, i) => i !== sel);
  L.splice(j, 0, o);
  D.items = L;
  sel = j;
  select(j);
  after();
}

function toggle(k, v) {
  const o = pick(), n = {...o, [k]: v};
  const L = D.items;
  D.items = L.filter((_, i) => i !== sel);
  const ok = !v || room(n);
  D.items = L;
  if (!ok)
    return panel();
  change(o => {
    v ? o[k] = v : delete o[k];
  });
}

function select(i, to) {
  sel = i;
  stage.podium && (stage.podium.live = typeof i === "number" ? i : -1);
  if (to)
    tab = to;
  else if (i === null && tab === "part")
    tab = "add";
}

// --- the picture ------------------------------------------------------------------
const LOOK = [[255, 72, 120], [255, 140, 60], [250, 190, 90], [90, 130, 255], [70, 180, 255], [190, 90, 255]];
export const opened = () => !!root;

export function frame(m) {
  if (!root)
    return;
  if (m.sp)
    kick = m.k;
  if (demo && m.demo) {
    frames = true;
    push(m.demo, m.demo_fx, m.sp, m.demo_lz, m.demo_mv);
  }
}

function push(L, fx, sp, lz, mv = null) {
  const n = lights;
  stage.push(n ? L.map(f => Array.from({length: n}, (_, i) => f[Math.floor((i + .5) * f.length / n) % f.length]))
      : L,
      fx, sp, lz, mv);
}

let restT = 0;

export function draw(now) {
  if (!root) return;
  if (!demo && now - restT > 100) {
    restT = now;
    const s = now / 1000;
    push([LOOK.map((c, i) => c.map(v => v * (.55 + .18 * Math.sin(s * .8 + i * 1.3))))], [2, 0, s, 9, 45, 90, 0],
        Array(48).fill(20), null);
  }
  stage.lasers.armed = tab === "stage" || demo;
  stage.draw(now, demo ? kick : 0);
  hints();
}

const inst = () => stage.podium && stage.podium.all || [];
// a moving spot hangs below the point where it is fixed
const boxOf = p =>
    ({X: p.X, Y: p.Y + (p.K.spot ? p.H * (Math.cos(p.R) < 0 ? -.36 : .36) : 0), W: p.W, H: p.H, R: p.R, m: p.m, p});

// what is selected, as boxes on the screen: [middle x, y, width, height, angle, is the copy?]
function boxes() {
  const P = stage.podium;
  if (!P || !P.G) return [];
  if (typeof sel === "number") return inst().filter(p => p.i === sel).map(boxOf);
  return sel ? [special(sel)] : [];
}

const place = k => ({...BASE[k], ...D[k]});

function special(k) {
  const G = stage.podium.G, o = place(k), W = o.w * G.W;
  return k === "band" ? {k, X: G.X(o.x), Y: G.Y(o.y) - o.h * G.U / 2, W, H: o.h * G.U, R: 0}
      : {k, X: G.X(o.x), Y: G.Y(o.y), W, H: 16 + 2 * G.H * Math.max(0, ...(o.spread || []).map(q => Math.abs(q[1]))),
      R: 0};
}

// only the handles that fit: a truss is made longer, a tiny lamp larger; for a finger they stay well clear of the
// middle
const knobs = b => {
  const c = Math.cos(b.R), s = Math.sin(b.R), at = (x, y) => [b.X + x * c - y * s, b.Y + x * s + y * c],
      a = Math.max(b.W, 14) / 2, h = Math.max(b.H, 14) / 2, L = {}, thin = b.W < 36, low = b.H < 36,
      z = finger ? 30 : 0, x = Math.max(a + 5, z), y = Math.max(h + 5, z), up = Math.max(h + 26, z * 1.7);
  if (b.k && b.k !== "band")
    L.w = at(x, 0);
  else {
    if (!thin && !low || thin && low)
      L.wh = at(x, y);
    if (!thin)
      L.w = at(Math.max(x, z * 1.3), 0);
    if (!low)
      L.h = at(0, Math.max(y, z * 1.3));
  }
  if (!b.k) {
    L.turn = at(0, -up);
    if (L.turn[1] < 10)
      L.turn = at(0, up + 4);
  }
  const W = over.clientWidth - 10, H = over.clientHeight - 10;
  for (const k in L)
    L[k] = [lim(L[k][0], 10, W), lim(L[k][1], 10, H)];
  return L;
};      // always in reach

function hints() {
  const [g, w, h] = fit(over), P = stage.podium;
  if (!P || !P.G) return;
  if (tab === "stage")
    for (const k in SPECIAL) {
      const b = special(k);
      g.strokeStyle = k === sel ? "#ffb547" : "#ffffffb0";
      g.setLineDash([6, 5]);
      g.lineWidth = 1.5;
      g.strokeRect(b.X - b.W / 2, b.Y - b.H / 2, b.W, b.H);
      g.setLineDash([]);
      g.font = "600 12px system-ui, sans-serif";
      const s = t(SPECIAL[k]), W = g.measureText(s).width + 12, up = b.Y - b.H / 2 - 20,
          y = k === "low" || up < 2 ? b.Y + b.H / 2 + 4 : up;
      g.fillStyle = "#0b0c11d8";
      g.beginPath();
      g.roundRect(b.X - W / 2, y, W, 18, 5);
      g.fill();
      g.fillStyle = k === sel ? "#ffb547" : "#f1f2f6";
      g.textAlign = "center";
      g.fillText(s, b.X, y + 13);
    }
  if (guide) {
    g.strokeStyle = "#ffb547a0";
    g.lineWidth = 1;
    g.beginPath();
    g.moveTo(w / 2, 0);
    g.lineTo(w / 2, h);
    g.stroke();
  }
  for (const p of inst())
    if (p.i === mark) {
      const b = boxOf(p), a = Math.max(b.W, 14) + 10, c = Math.max(b.H, 14) + 10;
      g.save();
      g.translate(b.X, b.Y);
      g.rotate(b.R);
      g.fillStyle = "#ffb5472e";
      g.strokeStyle = "#ffb547";
      g.lineWidth = 2;
      g.beginPath();
      g.roundRect(-a / 2, -c / 2, a, c, 5);
      g.fill();
      g.stroke();
      g.restore();
    }
  for (const b of boxes()) {
    const main = !b.m === !(drag && drag.m) || b.k;
    g.save();
    g.translate(b.X, b.Y);
    g.rotate(b.R);
    g.strokeStyle = main ? "#ffb547" : "#ffb54766";
    g.lineWidth = 1.5;
    const a = Math.max(b.W, 14), c = Math.max(b.H, 14);
    g.strokeRect(-a / 2 - 5, -c / 2 - 5, a + 10, c + 10);
    g.restore();
    if (!main) continue;
    const K = knobs(b);
    g.strokeStyle = "#ffb547";
    g.lineWidth = 2;
    for (const k in K) {
      const [x, y] = K[k], A = Math.max(b.W, 14) / 2 + 5, C = Math.max(b.H, 14) / 2 + 5,
          q = (k === "w" ? A : k === "wh" ? Math.hypot(A, C) : C) / Math.hypot(x - b.X, y - b.Y);
      if (q < .95) {
        g.beginPath();
        g.moveTo(b.X + (x - b.X) * q, b.Y + (y - b.Y) * q);
        g.lineTo(x, y);
        g.stroke();
      }
    }
    for (const k in K) {
      const [x, y] = K[k];
      g.fillStyle = "#0b0c11";
      g.beginPath();
      if (k === "turn" || k === "wh")
        g.arc(x, y, 8, 0, 7);
      else g.roundRect(x - 6, y - 6, 12, 12, 3);
      g.fill();
      g.stroke();
      if (k === "turn") {
        g.beginPath();
        g.arc(x, y, 3.6, .6, 5.2);
        g.stroke();
      }
      if (k === "wh") {
        g.fillStyle = "#ffb547";
        g.beginPath();
        g.arc(x, y, 3, 0, 7);
        g.fill();
      }
    }
  }
}

// the parts below a point: small ones first, so a gem on a castle is easy to grab
function under(x, y) {
  const L = [];
  for (const p of inst()) {
    const c = Math.cos(p.R), s = Math.sin(p.R), o = boxOf(p), dx = x - o.X, dy = y - o.Y,
        e = finger ? p.i === sel ? 24 : 15 : 9;
    if (Math.abs(dx * c + dy * s) <= Math.max(p.W / 2, e) && Math.abs(dy * c - dx * s) <= Math.max(p.H / 2, e))
      L.push(p);
  }
  return L.sort((a, b) => a.W * a.H - b.W * b.H);
}

const spot = e => {
  const r = over.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
};

function down(e) {
  if (e.button > 0)
    return;
  e.preventDefault();
  over.focus({preventScroll: true});
  const [x, y] = spot(e);
  finger = e.pointerType !== "mouse";
  let grab = null;
  for (const b of boxes())
    for (const [k, [X, Y]] of Object.entries(knobs(b))) {
      const d = Math.hypot(x - X, y - Y);
      if (!(b.m && !drag && boxes().some(q => !q.m && q !== b))
          && d < (finger ? Math.min(22, Math.hypot(X - b.X, Y - b.Y) / 2) : 13) && (!grab || d < grab.d))
        grab = {k, b, d};
    }
  if (!grab) {
    if (tab === "stage") {
      const k = Object.keys(SPECIAL).find(k => {
        const b = special(k);
        return Math.abs(x - b.X) < b.W / 2 + 8 && Math.abs(y - b.Y) < b.H / 2 + 8;
      });
      select(k || null);
      grab = k && {k: "move", b: special(k)};
    }
    else {
      const L = under(x, y), on = L.find(p => p.i === sel), p = on || L[0];
      if (p && p.i !== sel)
        select(p.i, "part");
      else if (!p)
        select(null);
      grab = p
          && {k: "move", b: {X: p.X, Y: p.Y, W: p.W, H: p.H, R: p.R, m: p.m, p},
          next: on && L.length > 1 ? L[(L.indexOf(on) + 1) % L.length].i : -1};
    }
    panel();
  }
  if (!grab)
    return;
  over.setPointerCapture(e.pointerId);
  drag = {...grab, x, y, was: text(), o: copy(typeof sel === "number" ? pick() : place(sel)), m: !!grab.b.m,
      far: false};
}

function move(e) {
  if (!drag) {
    if (e.pointerType === "mouse") {
      finger = false;
      const [x, y] = spot(e), b = boxes()[0],
          k = b && Object.entries(knobs(b)).find(([, [X, Y]]) => Math.hypot(x - X, y - Y) < 13);
      over.style.cursor = k ? {turn: "grab", w: "ew-resize", h: "ns-resize", wh: "nwse-resize"}[k[0]]
          : tab === "stage" || under(x, y).length ? "move" : "default";
    }
    return;
  }
  const [x, y] = spot(e), G = stage.podium.G, {b, o} = drag, dx = x - drag.x, dy = y - drag.y;
  if (!drag.far && Math.hypot(dx, dy) < 4)
    return;
  if (!drag.far) {
    undo.push(drag.was);
    redo = [];
    coalesce = "";
    drag.far = true;
  }
  const n = {...o}, s = drag.m ? -1 : 1, K = b.p && b.p.K;
  guide = false;
  if (drag.k === "move") {
    n.x = r4(lim(o.x + s * dx / G.W, -.5, 1.5));
    n.y = r4(lim(o.y + dy / G.H, -.5, 1.5));
    if (b.k) {
      n.x = lim(n.x, 0, 1);
      n.y = lim(n.y, 0, 1);
    }
    if (Math.abs(n.x - .5) < 7 / G.W && !n.pair) {
      n.x = .5;
      guide = true;
    }
  }
  else if (drag.k === "turn") {
    const R = (b.R + Math.atan2(x - b.X, b.Y - y) - Math.atan2(drag.x - b.X, b.Y - drag.y)) * s,
        a = K.rigid ? R : Math.atan2(Math.sin(R) / G.ax, Math.cos(R));
    let v = a * DEG;
    for (let q = -180; q <= 180; q += 15)
      if (Math.abs(v - q) < 3)
        v = q;
    v = Math.round(v <= -180 ? 180 : v);
    v ? n.turn = v : delete n.turn;
  }
  // sizes: the opposite side stays where it is, except for parts that are one of a pair or in the middle
  else {
    const c = Math.cos(b.R), z = Math.sin(b.R), ax = dx * c + dy * z, ay = dy * c - dx * z,
        mid = Math.abs(o.x - .5) < .001 && !o.pair && !n.turn;
    let kw = 1, kh = 1;
    if (drag.k === "wh")
      kw = kh = Math.max(.1, 1 + (ax * b.W + ay * b.H) / (b.W * b.W + b.H * b.H) * (mid ? 1.4 : 1));
    else if (drag.k === "w")
      kw = Math.max(.05, 1 + ax / Math.max(b.W, 8) * (mid || b.k ? 2 : 1));
    else kh = Math.max(.05, 1 + ay / Math.max(b.H, 8));
    n.w = r4(lim(o.w * kw, .005, b.k ? 1 : 1.5));
    if (o.h)
      n.h = r4(lim(o.h * kh, .005, b.k ? 1 : 1.5));
    if (b.k) {
      n.w = Math.max(.05, n.w);
      if (n.h)
        n.h = Math.max(.05, n.h);
    }
    if (b.k !== "band") {
      const ex = mid || b.k ? 0 : b.W * (n.w / o.w - 1) / 2,
          ey = o.h && !(K && K.spot) ? b.H * (n.h / o.h - 1) / 2 : 0;
      n.x = r4(lim(o.x + s * (ex * c - ey * z) / G.W, -.5, 1.5));
      n.y = r4(lim(o.y + (ex * z + ey * c) / G.H, -.5, 1.5));
    } else if (drag.k !== "w")
      n.y = r4(lim(o.y + b.H * (n.h / o.h - 1) / G.H, 0, 1));
  }
  if (typeof sel === "number") D.items = D.items.map((q, i) => i === sel ? n : q); else D[sel] = n;
  bump();
  sizes();
}

function up() {
  if (!drag)
    return;
  const d = drag;
  drag = null;
  guide = false;
  if (d.far)
    return after();
  if (d.next >= 0) {
    select(d.next, "part");
    panel();
  }
}

function keys(e) {
  if (!root)
    return;
  const typing = e.target.matches("input[type=text], select"), ctl = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (e.target.closest("dialog")) return;
  if (ctl && k === "z" && !typing) {
    e.preventDefault();
    return e.shiftKey ? step(redo, undo) : step(undo, redo);
  }
  if (ctl && k === "y" && !typing) {
    e.preventDefault();
    return step(redo, undo);
  }
  if (ctl && k === "s") {
    e.preventDefault();
    return store();
  }
  if (typing) return;
  if (ctl && k === "d") {
    e.preventDefault();
    return twin();
  }
  if (ctl) return;
  if (k === "escape") {
    e.preventDefault();
    if (sel !== null) {
      select(null);
      panel();
    } else leave();
    return;
  }
  if (sel === null || e.target.matches("input[type=range]")) return;
  if (k === "r") {
    e.preventDefault();
    return quarter();
  }
  if (k === "delete" || k === "backspace") {
    e.preventDefault();
    return drop();
  }
  const d = {arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1]}[k];
  if (!d)
    return;
  e.preventDefault();
  const z = e.shiftKey ? .025 : .004;
  before("keys");
  const n = {...(typeof sel === "number" ? pick() : place(sel))}, a = typeof sel === "number" ? -.5 : 0;
  n.x = r4(lim(n.x + d[0] * z, a, 1 - a));
  n.y = r4(lim(n.y + d[1] * z, a, 1 - a));
  if (typeof sel === "number")
    D.items = D.items.map((q, i) => i === sel ? n : q);
  else D[sel] = n;
  after(true);
}

// --- the panel --------------------------------------------------------------------
function icon(type) {                     // a small picture of a part, in the colours of the app
  const K = KINDS[type], c = el("canvas"), k = 2, W = 72, H = 46;
  c.width = W * k;
  c.height = H * k;
  const g = c.getContext("2d"), q = Math.min((W - 10) / (K.w * WIDE), (H - 6) / K.h), w = K.w * WIDE * q,
      h = K.h * q, o = {type, w: K.w, h: K.h, layer: 1};
  g.scale(k, k);
  g.translate(W / 2, H / 2);
  const tint = g.createLinearGradient(-W / 2, 0, W / 2, 0);
  tint.addColorStop(0, "#ff6f91");
  tint.addColorStop(.5, "#ffb547");
  tint.addColorStop(1, "#6aa8ff");
  if (K.spot) {
    Stage.prototype.head(g, 0, -12, 3, 11, {p: .5, dx: .35, dy: .9, dz: .25, lx: 0, ly: 0}, .9, "255,181,71", false,
        false);
    return c;
  }
  if (K.screen) {
    g.fillStyle = tint;
    g.globalAlpha = .75;
    g.fill(new Path2D(K.path(w, h)));
    return c;
  }
  const m = Object.assign(document.createElement("canvas"), {width: c.width, height: c.height}),
      n = m.getContext("2d");
  n.fillStyle = "#000";
  n.fillRect(0, 0, m.width, m.height);
  n.scale(k, k);
  n.translate(W / 2, H / 2);
  const u = Math.max(h / K.h / 100, .85);
  g.save();
  g.filter = "brightness(1.7)";
  paint(g, o, w, h, u, k, false);
  g.restore();
  paint(n, o, w, h, u, k, true);
  if (K.flow)
    n.drawImage(water(), -w / 2, -h / 2, w, h);
  n.globalCompositeOperation = "multiply";
  n.fillStyle = tint;
  n.fillRect(-W / 2, -H / 2, W, H);
  g.globalCompositeOperation = "lighter";
  g.drawImage(m, -W / 2, -H / 2, W, H);
  return c;
}

const icons = {}, name = o => KINDS[o.type].name;
const listed = () => D.items.map((o, i) => [o, i]).reverse().sort((a, b) => depth(b[0]) - depth(a[0]));
const label = i => {
  const o = D.items[i], L = listed().filter(q => q[0].type === o.type);
  return raw(t(name(o)) + (L.length > 1 ? " " + (L.findIndex(q => q[1] === i) + 1) : ""));
};      // equal parts get a number
const where = o => {
  const v = o.y < .28 ? "top" : o.y > .58 ? "bottom" : "", h = o.x < .38 ? "left" : o.x > .62 ? "right" : "";
  return raw(o.pair ? t("On both sides") + ", " + t(v || "middle")
      : o.w > .9 ? t(v) : t([v, h].filter(Boolean).join(" ") || "middle"));
};
const seg = (label, opts, v, f) => el("div.bitem", {}, el("b", {}, label),
    el("div.seg", {role: "group", "aria-label": label},
    ...opts.map(([k, s]) => el("button", {type: "button", "aria-pressed": k === v, onclick: () => f(k)}, s))));
const tick = (label, on, f, note) => el("label.between.bitem", {},
    el("span", {}, label, note ? el("span.mut.block", {}, note) : null),
    el("input.switch", {type: "checkbox", checked: on, onchange: e => f(e.target.checked)}));

function slide(k, label, min, max, st, get, put, fmt) {
  const out = el("output"), i = el("input", {type: "range", id: "b-" + k, min, max, step: st});
  i.k = k;
  i.get = get;
  i.show = () => {
    const v = +i.value;
    out.textContent = fmt(v);
    i.setAttribute("aria-valuetext", fmt(v));
    i.style.setProperty("--p", lim((v - min) / (max - min), 0, 1));
    i.style.setProperty("--d", -9);
  };
  i.value = get();
  i.oninput = () => {
    before("slide" + k + sel);
    put(+i.value);
    i.show();
    after(true);
  };
  i.show();
  return el("div.bitem", {}, el("div.lab", {}, el("label", {for: "b-" + k}, label), out), i);
}

const sizes = () => $$("#bpanel input[type=range]").forEach(i => {
  if (document.activeElement !== i || drag) {
    i.value = i.get();
    i.show();
  }
});      // the sliders follow while you drag on the stage
const pc = v => Math.round(v * 100) + "%", put = (k, v) => {
  D.items = D.items.map((q, i) => i === sel ? {...q, [k]: v} : q);
};

function panel() {
  mark = -1;
  const box = $("#bpanel"), fill = (...k) => box.replaceChildren(...k.filter(Boolean)), at = box.scrollTop,
      was = box.t === tab;
  box.t = tab;
  $$("#btabs button").forEach(b => {
    b.setAttribute("aria-pressed", b.t === tab);
    if (b.t === "part")
      b.disabled = typeof sel !== "number";
  });
  const tile = k => el("button.tile", {type: "button", onclick: () => add(fresh(k))}, icons[k] ||= icon(k),
      el("span", {}, KINDS[k].name));
  if (tab === "add") {
    if (!was)
      fill(el("p.mut", {},
          "Tap a part to put it on the stage. Drag it to its place, or tap something on the stage to change it."),
          ...GROUPS.flatMap(([g, title]) => [el("h3", {}, title),
          el("div.tiles", {}, ...Object.keys(KINDS).filter(k => KINDS[k].group === g).map(tile))]));
    return;
  }
  if (tab === "list") {
    const L = listed(), on = i => () => {mark = i;}, off = () => {mark = -1;};
    fill(el("p.mut", {}, L.length ? "What is in front comes first." : "This stage is still empty."),
        el("ul.parts", {}, ...L.map(([o, i]) => el("li", {}, el("button", {
      type: "button", "aria-pressed": i === sel, onpointerenter: on(i), onpointerdown: on(i), onpointerleave: off,
          onfocus: on(i), onblur: off, onclick: () => {
        select(i, "part");
        panel();
      }
    }, el("span", {}, label(i)), el("small", {}, where(o)))))));
    if (was)
      box.scrollTop = at;
    return;
  }
  if (tab === "stage") {
    const line = (k, label, a, b) => slide(k, label, a, b, .01, () => D[k] ?? BASE[k], v => {
      D[k] = v;
      if (k === "floor")
        D.back = Math.min(D.back ?? BASE.back, v - .01);
      else D.back = Math.min(v, (D.floor ?? BASE.floor) - .01);
    }, pc);
    const by = el("input", {
      type: "text", id: "bauthor", maxLength: 40, value: D.author || "", placeholder: "Your name or nickname",
          oninput: e => {
        before("author");
        D.author = e.target.value;
        after(true);
      }
    });
    fill(el("p.mut", {}, "Drag the dashed boxes to where the performers and the lasers belong."),
        seg("Floor", [["gloss", "Shiny"], ["wood", "Wood"], ["grass", "Grass"], ["dark", "Dark"]],
        D.ground || "gloss", v => change(() => {
      D.ground = v;
    })),
      seg("Camera", [["", "In the crowd"], ["above", "From above"]], D.above ? "above" : "", v => change(() => {
        if (v) D.above = true; else delete D.above;
      })),
      seg("Style of the light",
          [["club", "Club"], ["festival", "Festival"], ["bloom", "Flower"], ["concert", "Concert"],
          ["forest", "Forest"], ["lines", "Clean"]],
          D.style || "club", v => change(() => {
        if (v === "club")
          delete D.style;
        else D.style = v;
      })),
      line("floor", "Where the crowd begins", .6, .94), line("back", "Where the floor begins", .35, .93),
          el("div.bitem", {}, el("label", {for: "bauthor"}, "Made by"), by,
          el("p.mut", {}, "Goes into the file when you share this stage. You can leave it empty.")),
      id
          ? el("div.bitem", {},
          el("button.small", {type: "button", onclick: () => store(true)}, "Save as a new stage"))
          : null);
    return;
  }
  const o = pick();
  if (!o || typeof sel !== "number") {
    tab = "add";
    return panel();
  }
  const K = KINDS[o.type], n = K.count, z = Math.max(1.5, 0), col = el("input", {
    type: "color", value: o.color || (K.glow ? "#ffd9a0" : "#8f86c9"), "aria-label": "Colour", oninput: e => {
      before("colour" + sel);
      put("color", e.target.value);
      after(true);
    }
  });
  fill(el("h3", {}, label(sel)),
      el("div.row", {},
      ...[["Duplicate", twin], ["Mirror", () => toggle("flip", !o.flip)], ["Turn 90°", quarter],
      ["Forward", () => order(true)], ["Backward", () => order(false)], ["Delete", drop]].map(([s, f]) =>
      el("button.small", {type: "button", onclick: f}, s))),
    tick("On both sides", !!o.pair, v => toggle("pair", v),
        "The same part in mirror image on the other half of the stage"),
        K.glow ? tick("Shows one of my lights", !!o.lamp, v => toggle("lamp", v)) : null,
    K.spot || o.lamp ? null
        : el("div.bitem", {},
        el("label.between", {},
        el("span", {}, "A colour of its own",
        el("span.mut.block", {},
        K.glow ? "Without it, this part takes the colour of your lights" : "Your lights still shine on it")),
        el("input.switch", {
      type: "checkbox", checked: !!o.color, onchange: e => change(q => {
        e.target.checked ? q.color = col.value : delete q.color;
      })
    })), o.color ? col : null),
    slide("w", "Width", .005, z, .005, () => pick()?.w ?? 0, v => put("w", v), pc),
        slide("h", "Height", .005, z, .005, () => pick()?.h ?? 0, v => put("h", v), pc),
        slide("turn", "Angle", -180, 180, 1, () => pick()?.turn || 0, v => put("turn", v || undefined), v => v + "°"),
    n
        ? slide("count", "How many details", n[0], n[2], 1, () => amount(pick() || o), v => put("count", v),
        v => String(v))
        : null,
    seg("Depth", [[0, "Back"], [1, "Middle"], [2, "Front"]], depth(o), v => change(q => {
      q.layer = v;
    })),
        K.spot || K.screen || K.flow ? null
        : seg("Movement", [["", "None"], ["turn", "Turns"], ["sway", "Sways"], ["breathe", "Breathes"]],
        o.move || "", v => toggle("move", v)));
  box.scrollTop = was ? at : 0;
}

// --- opening, saving, leaving ------------------------------------------------------
export const ask = (title, words, opts) => new Promise(ok => {            // a question with more than two answers
  const d = el("dialog", {}, el("h2", {}, title), el("p", {}, words),
      el("div.row", {}, ...opts.map(([v, s], i) => el("button" + (i ? "" : ".main"), {
    type: "button", onclick: () => {
      d.v = v;
      d.close();
    }
  }, s))));
  d.onclose = () => {
    d.remove();
    ok(d.v);
  };
  (root || document.body).append(d);
  d.showModal();
});

async function store(anew) {
  D.name = $("#bname").value.trim();
  if (!D.name) {
    msg("Give your stage a name first");
    $("#bname").focus();
    return false;
  }
  const b = $("#bsave");
  b.disabled = true;
  try {
    const r = await api("/api/stages" + (id && !anew ? "?id=" + encodeURIComponent(id) : ""), plain());
    id = r.id;
    D = {...r.stage};
    bump();
    saved = text();
    $("#bname").value = D.name;
    try {
      localStorage.removeItem("stage-draft");
    } catch {}
    await done(id);
    msg("Saved. This is your stage now");
    panel();
    return true;
  } catch {
    return false;
  } finally {
    if (root)
      buttons();
  }
}

async function leave() {
  if (dirty()) {
    const v = await ask("Save your changes?", "Your stage has changes that are not saved yet.",
        [["save", "Save"], ["drop", "Don't save"], ["stay", "Keep building"]]);
    if (v === "save" ? !await store() : v !== "drop")
      return;
  }
  try {
    localStorage.removeItem("stage-draft");
  } catch {}
  play(false);
  document.body.classList.remove("building");
  root.remove();
  root = null;
  ["#app", "#bar"].forEach(q => $(q).inert = false);
  removeEventListener("beforeunload", stay);
  $("#stgedit")?.focus();
}

const stay = e => {if (root && dirty()) e.preventDefault();};

function play(on) {
  if (demo === on)
    return;
  demo = on;
  frames = null;
  stage.q = [];
  stage.lasers.q = [];
  stage.lasers.now = null;
  send({cmd: "demo", on});
  const b = $("#bplay");
  if (b) {
    b.setAttribute("aria-pressed", on);
    say(b, on ? "Stop the demo" : "Play demo light");
  }
}

export async function open(from, own, cb) {      // from: the stage to start with; own: its id when it is one of yours
  if (root) return;
  let old = null;
  try {old = JSON.parse(localStorage.getItem("stage-draft"));} catch {}
  if (old && old.d && Array.isArray(old.d.items) && old.d.items.every(o => o && has(o.type)) && !same(old.d, from)) {
    const v = await ask("Go on where you left off?", "You were still building a stage when this page was closed.",
        [["yes", "Go on"], ["no", "Start over"]]);
    if (v === "yes") {
      from = old.d;
      own = old.id;
      saved = "-";
    } else {
      try {
        localStorage.removeItem("stage-draft");
      } catch {}
      old = null;
    }
  } else old = null;
  done = cb;
  id = own;
  sel = null;
  tab = "add";
  undo = [];
  redo = [];
  coalesce = "";
  lights = 0;
  demo = false;
  drag = null;
  const {rev: _, ...d} = copy(from);
  D = d;
  if (!old)
    saved = JSON.stringify(D);
  const can = el("canvas");
  over = el("canvas", {id: "bover", tabIndex: 0, role: "application"});
  over.setAttribute("aria-label", t("The stage. Choose a part and move it with the arrow keys"));
  const btn = (i, s, f, c = "") => el("button.small" + c, {type: "button", id: i, onclick: f}, s);
  const tool = (i, pic, s, f) => el("button.small", {type: "button", id: i, title: s, "aria-label": s, onclick: f},
      sign(pic));
  root = el("div", {id: "builder", role: "dialog", "aria-modal": "true", "aria-label": "Stage builder"},
    el("div", {id: "bhead"},
        el("button.small", {type: "button", id: "bclose", "aria-label": "Close", onclick: leave}, sign("close"),
        el("span", {}, "Close")),
        el("input", {
      id: "bname", type: "text", maxLength: 40, value: D.name || "", placeholder: "Name of your stage",
          "aria-label": "Name of your stage", oninput: e => {
        before("name");
        D.name = e.target.value;
        after(true);
      }
    }), tool("bundo", "undo", "Undo", () => step(undo, redo)), tool("bredo", "redo", "Redo", () => step(redo, undo)),
        btn("bsave", "Save", () => store(), ".main")),
    el("div", {id: "bmain"}, el("div", {id: "bstage"}, el("div", {id: "bpic"}, can, over),
      el("div.row", {id: "btools"}, btn("bplay", "Play demo light", () => play(!demo)),
          el("label", {for: "blights"}, "Try it with"), el("select", {
        id: "blights", onchange: e => {
          lights = +e.target.value;
        }
      },
          ...[[0, "6 lights"], [1, "1 light"], [3, "3 lights"], [12, "12 lights"], [25, "25 lights"],
          [50, "50 lights"]].map(([v, s]) => el("option", {value: v}, s))),
        el("select", {
          id: "bwho", "aria-label": "Performers", onchange: e => {
            stage.set.cast = WHO[e.target.value][1];
          }
        }, ...WHO.map(([s], i) => el("option", {value: i}, s))))),
      el("div", {id: "bside"},
          el("div.seg", {id: "btabs", role: "group", "aria-label": "What to change"},
          ...[["add", "Add"], ["part", "Part"], ["list", "All parts"], ["stage", "Stage"]].map(([k, s]) =>
          Object.assign(el("button", {
        type: "button", onclick: () => {
          if (k !== "part" && k !== "list" && typeof sel === "number" || k !== "stage" && typeof sel === "string")
            select(null);
          tab = k;
          panel();
        }
      }, s), {t: k}))), el("div", {id: "bpanel"}))));
  document.body.append(root);
  document.body.classList.add("building");
  ["#app", "#bar"].forEach(q => $(q).inert = true);
  addEventListener("beforeunload", stay);
  stage = new Stage(can, false,
      {crowd: true, performers: true, lasers: true, wall: true, smoke: true, decor: true, moving: true,
      motion: "full", design: D});
  bump();
  Object.assign(over, {onpointerdown: down, onpointermove: move, onpointerup: up, onpointercancel: up});
  panel();
  buttons();
  $("#bclose").focus();
}

addEventListener("keydown", keys);
