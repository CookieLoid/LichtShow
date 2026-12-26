// Builds a stage out of its parts and lights it with your lamps. A stage is plain data: a list of parts with a place (0 to 1, from the left and
// from the top), a size, and what they do. Everything that stands still is drawn once per size; each picture only lays the light over it.
import {KINDS, has, paint, lightOf, depth, far} from "./decor.js";
import {Style, styleOf} from "./style.js";
import {flame} from "./blaze.js";
import {Block, faces} from "./block.js";
const make = (w, h) => Object.assign(document.createElement("canvas"),
    {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});
const keep = (w, h) => {
  const c = make(w, h);
  c.getContext("2d", {willReadFrequently: true});
  return c;
};       // see scene.js: a browser may wipe drawings on the graphics card
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), r4 = v => Math.round(v * 1e4) / 1e4, rnd = i => {
  const x = Math.sin(i * 91.7 + 4.1) * 43758.5453;
  return x - Math.floor(x);
};
const WIDE = 16 / 9, WATER = {}, AWAY = .88;
const GROUND = {gloss: ["#161926", "#0c0e15", 1], wood: ["#2b1c14", "#130c09", 1], grass: ["#0e1a14", "#060b09", 0],
    dark: ["#0b0c12", "#07080c", 0]};
export const BASE = {ground: "gloss", back: .63, floor: .76, band: {x: .5, y: .745, w: .34, h: .34},
    low: {x: .5, y: .765, w: .74}, high: {x: .5, y: .1, w: .74}};

export function water() {                 // falling water: soft streaks without a seam
  if (WATER.c) return WATER.c;
  const c = WATER.c = keep(64, 256), g = c.getContext("2d");
  for (let i = 0; i < 150; i++) {
    const x = rnd(i) * 64, y = rnd(i + 300) * 256, l = 20 + 90 * rnd(i + 600), a = .1 + .5 * rnd(i + 900) ** 2;
    for (const o of [0, -256]) {
      const q = g.createLinearGradient(0, y + o, 0, y + o + l);
      q.addColorStop(0, "#fff0");
      q.addColorStop(.7, `rgba(255,255,255,${a})`);
      q.addColorStop(1, "#fff0");
      g.fillStyle = q;
      g.fillRect(x, y + o, .8 + 1.8 * rnd(i + 50), l);
    }
  }
  return c;
}

export class Podium {
  constructor() {
    Object.assign(this,
        {key: "", runs: [], places: [], spots: [], turn: 0, open: .5, pull: 0, speed: 0, t: 0, map: make(96, 54),
        live: -1, style: new Style(), block: new Block()});
  }        // live: the part that is being edited; it stands still and is drawn on its own

  // Where everything comes: the design is as wide as the screen, but never wider than fits its height. Large shapes stretch along, small round ones keep their form.
  // A stage under the open sky stands back a little: some air beside it and more sky above. What reaches the top of the design reaches the top of the picture.
  frame(D, w, h, crowd = true) {
    const line = D.floor || BASE.floor, floor = h * (crowd ? line : Math.min(.94, line + .13)), open = (D.items || []).some(o => o.type === "sky"),
        H = floor / line * (open ? AWAY : 1), W = open ? Math.min(w * .96, 2.4 * H) : Math.min(w, 2.9 * H),
        ax = W / WIDE / H, top = floor - line * H;
    return {w, h, floor, line, H, W, ax, top, U: H * Math.min(1, ax * 1.15), back: top + (D.back || BASE.back) * H,
        X: x => w / 2 + (x - .5) * W, Y: y => top + y * H};
  }

  spot(o, m, G) {                         // one part in points: middle, size and angle; m: the copy on the other side
    const K = KINDS[o.type], r = (o.turn || 0) * Math.PI / 180 * (m ? -1 : 1), x = m ? 1 - o.x : o.x,
        side = depth(o) > 1 && Math.abs(x - .5) > .35 ? Math.sign(x - .5) * (G.w - G.W) / 2 : 0,
        p = {o, m, X: G.X(x) + side, Y: G.Y(o.y), R: r, flip: !!o.flip !== m};
    if (K.rigid) return Object.assign(p, {W: o.w * WIDE * G.U, H: o.h * G.U});
    if (K.wide && o.w > .97 && !o.turn) {
      const up = o.y - o.h / 2 < .02 ? G.top : 0;
      return Object.assign(p, {X: G.w / 2, W: G.w + 6, Y: p.Y - up / 2, H: o.h * G.H + up});
    }
    const s = Math.sin(r), c = Math.cos(r);
    return Object.assign(p,
        {W: o.w * WIDE * G.H * Math.hypot(c * G.ax, s), H: o.h * G.H * Math.hypot(s * G.ax, c),
        R: Math.atan2(s * G.ax, c)});
  }

  // Without the decor nothing may float. A lamp that was fixed to something that is gone goes too, unless that would leave no lamp at all; a spot that
  // points up stands on the floor, and spots that hung from something else get a plain truss. Every truss hangs on two cables.
  plain(all, gone, G, high) {
    const half = p => {
      const c = Math.abs(Math.cos(p.R)), s = Math.abs(Math.sin(p.R));
      return [(p.W * c + p.H * s) / 2, (p.W * s + p.H * c) / 2];
    };
    const touch = (p, q) => {
      const [a, b] = half(p), [c, d] = half(q);
      return Math.abs(p.X - q.X) < a + c && Math.abs(p.Y - q.Y) < b + d;
    };
    const stays = p => !p.K.glow
        || (p.K.hang ? p.Y - p.H / 2 < G.top + G.H * .04
        : p.Y + half(p)[1] > G.back || !gone.some(q => q.K.group !== "back" && touch(p, q)));
    let L = all.filter(stays);
    if (!L.some(p => p.K.spot || p.K.glow)) L = all;
    const bars = L.filter(p => p.o.type === "truss"), rows = [];
    for (const p of L.filter(p => p.K.spot).sort((a, b) => a.Y - b.Y)) {
      if (Math.abs(p.R) > 1.6) {
        if (p.Y < G.back) p.Y = G.floor - G.H * .008;
        continue;
      }
      if (bars.some(q => {
        const c = Math.cos(q.R), s = Math.sin(q.R), x = p.X - q.X, y = p.Y - q.Y;
        return Math.abs(x * c + y * s) < (q.W + p.W) / 2 && Math.abs(y * c - x * s) < q.H / 2 + p.H * .4;
      }))
        continue;
      const r = rows.find(r => p.Y - r.y < G.H * .05) || (rows.push({y: p.Y, a: p.X, b: p.X}), rows[rows.length - 1]);
      r.a = Math.min(r.a, p.X - p.W);
      r.b = Math.max(r.b, p.X + p.W);
    }
    for (const {y, a, b} of rows) {
      const wide = high && Math.abs(high.y - y) < G.H * .06 ? high.w / 2 + G.H * .04 : 0,
          x0 = wide ? Math.min(a, high.x - wide) : a, x1 = wide ? Math.max(b, high.x + wide) : b, H = .021 * G.H,
          q = {o: {type: "truss", w: r4(x1 - x0), h: r4(H), x: r4(x0), y: r4(y)}, m: false, X: (x0 + x1) / 2,
          Y: y - H / 2, W: x1 - x0, H, R: 0, flip: false, i: -2, K: KINDS.truss, layer: 0};
      bars.push(q);
      L.push(q);
    }
    this.ropes = new Path2D();
    for (const q of bars)
      for (const s of [-.46, .46]) {
        const x = q.X + Math.cos(q.R) * q.W * s, y = q.Y + Math.sin(q.R) * q.W * s - q.H / 2;
        this.ropes.moveTo(x, 0);
        this.ropes.lineTo(x, y);
      }
    return L;
  }

  lay(D, w, h, V, k) {
    const q = Math.min(k, 1.25), moves = V.motion !== "still", bare = !V.decor && !V.focus,
        key = [w, h, k, V.crowd, V.wall, V.lasers, moves, bare, this.live].join();
    if (this.D === D && this.rev === D.rev && this.key === key) return this;
    if (!this.lit || this.lit.width !== Math.round(w * q) || this.lit.height !== Math.round(h * q))
      this.lit = make(w * q, h * q);
    this.size = [w, h, k, V.crowd, D.floor, D.back].join();
    const had = new Map(this.runs.map(r => [r.sig, r]));
    this.had = had;        // what did not change is not drawn again: building stays smooth
    Object.assign(this, {D, rev: D.rev, key, k, q});
    const G = this.G = this.frame(D, w, h, V.crowd);
    Object.assign(this, {floor: G.floor, back: G.back, w, h, lip: GROUND[D.ground || "gloss"][2]});
    const b = {...BASE.band, ...D.band}, row = (a, d) => {
      const o = {...d, ...a};
      return {x: G.X(o.x), y: G.Y(o.y), w: o.w * G.W, spread: o.spread, stand: !!o.stand};
    };
    this.rows = [row(D.low, BASE.low), row(D.high, BASE.high)];
    let all = [];
    const gone = [];
    (D.items || []).forEach((o, i) => {
      if (!has(o.type))
        return;
      const K = KINDS[o.type];
      if (K.screen && !V.wall)
        return;
      const to = bare && !(K.screen || K.spot || o.lamp || o.type === "truss" || o.type === "sky") ? gone : all;
      for (const m of o.pair ? [false, true] : [false])
        to.push(Object.assign(this.spot(o, m, G), {i, K, layer: depth(o)}));
    });
    this.ropes = null;
    if (bare) {
      all = this.plain(all, gone, G, V.lasers && this.rows[1]);
      b.y = Math.max(b.y, ((D.back || BASE.back) + G.line) / 2);
    }        // whoever plays stands on the floor when the platform is gone
    all.sort((a, b) => a.layer - b.layer);
    this.all = all;
    this.runs = [];
    let still = null;
    for (const p of all) {
      const front = p.layer > 1;
      if (p.K.spot) continue;
      if (p.K.screen || p.K.flow || p.o.move && moves || p.i === this.live) {
        this.runs.push(this.part(p, front));
        still = null;
        continue;
      }
      const sky = p.K.group === "back" && !front;
      if (!still || still.front !== front || still.sky && !sky)
        this.runs.push(still = {front, sky, list: []});
      still.list.push(p);
    }
    for (const r of this.runs) if (r.list) this.bake(r);
    this.gates = all.filter(p => p.K.walk).map((p, i) => ({p, i, path: new Path2D(p.K.walk(p.W, p.H))}));
    // What stands in front gets its light on a canvas of its own, no larger than needed: drawing twice a picture on the same one makes a browser copy it each time.
    let x0 = w, y0 = h, x1 = 0, y1 = 0;
    for (const r of this.runs)
      if (r.front && !r.off) {
        const p = r.p, a = p ? Math.hypot(p.W, p.H) + r.m : 0,
            [x, y, W, H] = p ? [p.X - a, p.Y - a, 2 * a, 2 * a] : [r.x, r.y, r.w, r.h];
        x0 = Math.min(x0, x);
        y0 = Math.min(y0, y);
        x1 = Math.max(x1, x + W);
        y1 = Math.max(y1, y + H);
      }
    x0 = Math.max(0, Math.floor(x0));
    y0 = Math.max(0, Math.floor(y0));
    const A = this.area = {x: x0, y: y0, w: Math.min(w, Math.ceil(x1)) - x0, h: Math.min(h, Math.ceil(y1)) - y0};
    if (A.w > 0 && A.h > 0
        && !(this.near && this.near.width === Math.round(A.w * q) && this.near.height === Math.round(A.h * q)))
      this.near = make(A.w * q, A.h * q);
    this.soil();
    this.places = all.filter(p => p.K.spot || p.K.glow && p.o.lamp).sort((a, b) => a.X - b.X || a.Y - b.Y);
    this.spots = this.places.filter(p => p.K.spot);
    for (const p of this.places)
      if (!p.K.spot) {
        p.light = lightOf(p.o, p.W, p.H, G.H / 100);
        if (p.K.over)
          p.over = new Path2D(p.K.over(p.W, p.H));
        if (p.K.facet)
          p.facet = new Path2D(p.K.facet(p.W, p.H));
      }
    const S = all.filter(p => p.K.screen);
    this.wall = null;
    if (S.length) {                       // however many screens there are, together they show one picture
      const e = S.map(p => {
        const c = Math.abs(Math.cos(p.R)), s = Math.abs(Math.sin(p.R)), a = (p.W * c + p.H * s) / 2,
            b = (p.W * s + p.H * c) / 2;
        return [p.X - a, p.Y - b, p.X + a, p.Y + b];
      });
      const x = Math.max(-9, Math.min(...e.map(q => q[0]))), y = Math.max(-9, Math.min(...e.map(q => q[1])));
      this.wall = {x, y, w: Math.max(30, Math.min(w + 9, Math.max(...e.map(q => q[2]))) - x),
          h: Math.max(20, Math.min(h, Math.max(...e.map(q => q[3]))) - y), glow: S.length > 1 ? .25 : .4,
          fine: [.0058, .0076, .0095].map(q => G.H * q)};
      for (const p of S) {
        const foot = lim(((p.Y + p.H / 2 - G.top) / G.H - .3) / .5);
        p.near = Math.round(2 * (p.layer > 1 ? 1 : p.layer < 1 ? foot * .5 : foot));
      }      // how close: a foot high up in the picture stands far away
    }
    // seen from above the crowd stands round the LED block and runs on to the bottom of the picture
    const B = D.above && all.find(p => p.K.block), f = B && faces(B.W, B.H).front;
    this.field = !D.above ? null : f ? {key: this.key, x0: B.X + f[0] - f[3] * .3, x1: B.X + f[0] + f[2], y0: B.Y + f[1] - f[3] * .05,
        y1: B.Y + f[1] + f[3]} : {key: this.key, x0: 0, x1: 0, y0: G.floor, y1: G.floor};
    this.box = {x: G.X(b.x), y: G.Y(b.y), w: b.w * G.W, h: b.h * G.U};
    const mid = D.heart
        || (D.items || []).find(o => !o.pair && ["ring", "roundscreen", "rose", "flower"].includes(o.type))
        || {x: .5, y: .38};
    this.heart = {x: G.X(mid.x), y: G.Y(mid.y)};
    this.kind = styleOf(D);       // where the light of this stage starts
    return this;
  }

  put(g, p) {
    g.translate(p.X, p.Y);
    g.rotate(p.R);
    if (p.flip) g.scale(-1, 1);
  }

  bake(r) {                               // everything that stands still, in one picture and one mask
    r.sig = this.size + JSON.stringify(r.list.map(p => [p.o, p.m]));
    const had = this.had.get(r.sig);
    if (had)
      return Object.assign(r, had, {front: r.front, list: r.list});
    const {k, q, G} = this, m = G.H * .05;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const p of r.list) {
      const a = Math.hypot(p.W, p.H) / 2, bx = p.R ? a : p.W / 2, by = p.R ? a : p.H / 2;
      x0 = Math.min(x0, p.X - bx * 1.25 - m);
      x1 = Math.max(x1, p.X + bx * 1.25 + m);
      y0 = Math.min(y0, p.Y - by * 1.1 - m);
      y1 = Math.max(y1, p.Y + by * 1.1 + m);
    }
    x0 = Math.max(0, Math.floor(x0));
    y0 = Math.max(0, Math.floor(y0));
    x1 = Math.min(this.w, Math.ceil(x1));
    y1 = Math.min(this.h, Math.ceil(y1));
    if (x1 <= x0 || y1 <= y0) {
      r.off = true;
      return;
    }
    Object.assign(r, {x: x0, y: y0, w: x1 - x0, h: y1 - y0});
    for (const [name, z] of [["base", k], ["mask", q]]) {
      const c = r[name] = keep(r.w * z, r.h * z), g = c.getContext("2d");
      g.scale(z, z);
      g.translate(-x0, -y0);
      for (let i = 0; i < r.list.length;) {        // neighbours that stand equally far away go through the haze together
        const a = far(r.list[i].o), t = a ? keep(c.width, c.height) : c, b = a ? t.getContext("2d") : g;
        if (a) b.setTransform(g.getTransform());
        for (; i < r.list.length && far(r.list[i].o) === a; i++) {
          const p = r.list[i];
          b.save();
          this.put(b, p);
          paint(b, p.o, p.W, p.H, G.H / 100, z, name === "mask");
          b.restore();
        }
        if (a) this.air(g, t, a, z, name === "mask");
      }
    }
  }

  part(p, front) {                        // something that moves: a picture and a mask of its own
    const {k, q, G} = this, m = Math.ceil(G.H * .05 + p.W * .12), r = {front, p, m, seed: p.i * 1.7};
    if (p.K.screen) {
      r.path = new Path2D(p.K.path(p.W, p.H));
      return r;
    }
    r.sig = [this.size, p.o.type, p.W, p.H, p.o.color, p.o.count, p.layer, p.o.lamp, far(p.o)].join();
    const had = this.had.get(r.sig);
    if (had) {
      r.base = had.base;
      r.mask = had.mask;
      return p.run = r;
    }
    for (const [name, z] of [["base", k], ["mask", q]]) {
      const c = r[name] = keep((p.W + 2 * m) * z, (p.H + 2 * m) * z), g = c.getContext("2d");
      g.scale(z, z);
      g.translate(p.W / 2 + m, p.H / 2 + m);
      paint(g, p.o, p.W, p.H, G.H / 100, z, name === "mask");
      if (far(p.o)) {
        const t = keep(c.width, c.height);
        t.getContext("2d").drawImage(c, 0, 0);
        g.setTransform(1, 0, 0, 1, 0, 0);
        g.clearRect(0, 0, c.width, c.height);
        this.air(g, t, far(p.o), z, name === "mask");
      }
    }
    return p.run = r;
  }

  // Depth: what is far away fades into the haze and gets softer, what is right in front of you is dark and out of focus.
  // This happens once, when the stage is drawn, so it costs nothing while the show runs.
  air(g, c, a, z, mask) {
    const b = c.getContext("2d"), sky = (this.D.items || []).find(o => o.type === "sky" && o.color), s = sky ? sky.color : "#3a4066",
        q = [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
    b.setTransform(1, 0, 0, 1, 0, 0);
    b.globalCompositeOperation = "source-atop";
    b.fillStyle = a < 0 ? `rgba(3,4,8,${-.5 * a})` : mask ? `rgba(${q.map(v => Math.round(34 + v * .22))},${.6 * a})`
        : `rgba(${q.map(v => Math.round(8 + v * .3))},${.72 * a})`;
    b.fillRect(0, 0, c.width, c.height);
    b.globalCompositeOperation = "source-over";
    g.save();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.filter = `blur(${(this.G.H * z * (a < 0 ? -.0045 * a : .0036 * a)).toFixed(2)}px)`;      // older browsers skip this
    g.drawImage(c, 0, 0);
    g.restore();
  }

  soil() {                                // the floor, from the back of the stage to the bottom of the picture
    const {G, w, h, k, q, D} = this, y0 = Math.floor(G.back), H = h - y0, kind = D.ground || "gloss",
        [a, b] = GROUND[kind], sig = this.size + kind;
    if (this.ground && this.ground.sig === sig)
      return;
    this.ground = {y: y0, h: H, sig};
    for (const [name, z] of [["base", k], ["mask", q]]) {
      const c = this.ground[name] = keep(w * z, H * z), g = c.getContext("2d"), mask = name === "mask";
      g.scale(z, z);
      const f = g.createLinearGradient(0, 0, 0, H);
      if (mask) {
        const s = {gloss: 26, wood: 92, grass: 74, dark: 14}[kind],
            t = {wood: [1, .72, .5], grass: [.55, .8, .5]}[kind] || [1, 1, 1.1];
        f.addColorStop(0, `rgb(${t.map(v => v * s)})`);
        f.addColorStop(1, `rgb(${t.map(v => v * s * .35)})`);
      } else {
        f.addColorStop(0, a);
        f.addColorStop(.5, b);
        f.addColorStop(1, "#05060a");
      }
      g.fillStyle = f;
      g.fillRect(0, 0, w, H);
      if (kind === "wood") {
        g.strokeStyle = mask ? "rgba(0,0,0,.4)" : "rgba(0,0,0,.45)";
        g.lineWidth = 1;
        g.beginPath();
        for (let i = -30; i <= 30; i++) {
          g.moveTo(w / 2 + i * w * .03, 0);
          g.lineTo(w / 2 + i * w * .07, H);
        }
        g.stroke();
      }
      if (kind === "grass")
        for (let i = 0; i < w * .9; i++) {
          const y = rnd(i) * H, x = rnd(i + 999) * w, l = (2 + 5 * y / H) * h / 420;
          g.strokeStyle = mask ? `rgba(120,190,130,${.12 + .22 * rnd(i + 5)})`
              : `rgba(38,66,48,${.3 + .4 * rnd(i + 5)})`;
          g.lineWidth = 1;
          g.beginPath();
          g.moveTo(x, y);
          g.lineTo(x + (rnd(i + 7) - .5) * l, y - l);
          g.stroke();
        }
    }
  }

  // --- the light -----------------------------------------------------------------
  // Your lamps are shared out over the places from left to right. With fewer lamps than places neighbours share one, with more a place shows a few together:
  // the brightest decides how bright, and all of them the colour.
  share(lamps, on) {
    const n = lamps.length, P = this.places.length;
    this.places.forEach((p, j) => {
      const a = n <= P ? Math.min(n - 1, Math.floor((j + .5) * n / P)) : Math.floor(j * n / P),
          b = n <= P ? a + 1 : Math.max(a + 1, Math.floor((j + 1) * n / P));
      let v = 0, sum = 0, c = [0, 0, 0], dark = true;
      for (let i = a; i < b; i++) {
        const q = lamps[i], hi = Math.max(...q) / 255, m = hi * hi + 1e-6;
        if (on[i] !== false)
          dark = false;
        v = Math.max(v, hi);
        sum += m;
        if (hi > .003)
          q.forEach((x, z) => c[z] += x / hi * m);
      }
      p.v = v ** .72;
      p.rgb = v > .003 ? c.map(x => Math.round(Math.min(255, x / sum))).join() : "0,0,0";
      p.dark = dark;
    });
    return this.spots;
  }

  step(dt, e, lamps, move) {              // e: the scene, which knows the music
    const s = Math.min(dt, 50) / 1000;
    this.t += s * move;
    this.beat = e.sway;
    // what breathes closes in a build-up and opens wide at the drop
    const goal = [.42 + .12 * Math.sin(this.t * .5), .55 * (1 - e.q), .5 + .3 * e.heat, 1, .3][e.part],
        far = move < 1 ? .5 + (goal - .5) * .4 : goal;
    this.pull = lim(this.pull
        + ((far - this.open) * (e.part === 3 ? 26 : 7) - this.pull * (e.part === 3 ? 8 : 5)) * s,
        -1.2, 2.2);
    this.open += this.pull * s * (move ? 1 : 0);
    this.speed += ((.05 + .3 * e.heat * (e.part === 3 ? 1.7 : e.part === 1 ? .5 + e.q : 1)) * move - this.speed)
        * (1 - Math.exp(-s * 1.2));
    this.turn += this.speed * s;
    const g = this.map.getContext("2d"), {w, h} = this, n = lamps.length;
    let m = 0;
    const L = lamps.map(p => {
      const hi = Math.max(...p) / 255, v = hi ** .8;
      m += v / n;
      return hi > .003 ? [p.map(x => Math.round(x / hi)).join(), v] : ["0,0,0", 0];
    });
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = "source-over";
    g.fillStyle = "#000";
    g.fillRect(0, 0, 96, 54);
    g.globalCompositeOperation = "lighter";
    // from left to right the light of every lamp, flowing into each other
    const most = Math.min(n, 24), wash = g.createLinearGradient(48 - 48 * this.G.W / w, 0, 48 + 48 * this.G.W / w, 0);
    for (let j = 0; j < most; j++) {
      let b = 0, i = 0;
      for (let z = Math.floor(j * n / most); z < Math.floor((j + 1) * n / most); z++)
        if (L[z][1] >= b) {
          b = L[z][1];
          i = z;
        }
      wash.addColorStop(most > 1 ? j / (most - 1) : .5, `rgba(${L[i][0]},${(.1 * m + .42 * b).toFixed(3)})`);
    }
    g.fillStyle = wash;
    g.fillRect(0, 0, 96, 54);
    g.setTransform(96 / w, 0, 0, 54 / h, 0, 0);
    const R = lim(this.G.W / Math.sqrt(this.places.length || 1) * .55, h * .16, h * .42);
    for (const p of this.places)
      if (p.v > .02) {
        const y = p.K.spot ? p.Y + h * .1 : p.Y, q = g.createRadialGradient(p.X, y, 0, p.X, y, R);
        q.addColorStop(0, `rgba(${p.rgb},${.62 * p.v})`);
        q.addColorStop(.4, `rgba(${p.rgb},${.26 * p.v})`);
        q.addColorStop(1, `rgba(${p.rgb},0)`);
        g.fillStyle = q;
        g.fillRect(p.X - R, y - R, 2 * R, 2 * R);
      }
    this.style.step(dt, e, this.open, move);
    this.style.paint(this.kind, g, e, this.heart.x, this.heart.y, this.G.W / 2, h);
    for (const q of e.rip) {
      const a = q.v * (1 - q.t) ** 2 * .5 * e.heat, x = w / 2 + q.x * this.G.W;
      if (a < .02)
        continue;
      g.strokeStyle = `rgba(${q.c.map(Math.round)},${a.toFixed(3)})`;
      g.lineWidth = h * .09;
      g.beginPath();
      g.arc(x, h * .4, (.05 + q.t * 1.1) * w * .6, 0, 7);
      g.stroke();
    }       // a lamp that flashes sends a ripple over the whole front
  }

  pose(g, r) {                            // moves a part round the point where it is fixed
    const {p} = r, K = p.K, mv = p.o.move, y = K.base ? p.H / 2 : K.hang ? -p.H / 2 : 0, d = p.m ? -1 : 1,
        z = p.i === this.live ? 0 : 1;
    g.translate(p.X - Math.sin(p.R) * y, p.Y + Math.cos(p.R) * y);
    let R = p.R, s = 1;
    if (mv === "turn")
      R += this.turn * d * z;
    else if (mv === "sway")
      R += (K.hang ? .06 : .022) * Math.sin(this.t * (K.hang ? 1.5 : .9) + p.X * .02 + r.seed) * z;
    else if (mv === "breathe") {
      s = 1 + (.12 * this.open - .06 + .01 * Math.sin(this.t * 1.3 + r.seed)) * z;
      if (K.base)
        R += Math.max(-1, Math.min(1, p.R * 2)) * .13 * (this.open - .5) * z;
    }
    g.rotate(R);
    g.scale(p.flip ? -s : s, s);
    g.translate(0, -y);
  }

  draw(g, e, front, dim = 0) {            // the back and the middle of the stage, or what stands at the front
    const {q, w, h} = this, runs = this.runs.filter(r => r.front === front && !r.off),
        A = front ? this.area : {x: 0, y: 0, w, h};
    if (front && (!runs.length || A.w <= 0 || A.h <= 0))
      return this.glow(g, front, dim);
    const lit = front ? this.near : this.lit, c = lit.getContext("2d");
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = "source-over";
    c.globalAlpha = 1;
    if (!front) {                         // first the floor, with the stage of a moment ago mirrored in it
      const {y, h: H, base, mask} = this.ground,
          much = {gloss: .34, wood: .16, grass: .03, dark: .2}[this.D.ground || "gloss"], 
              z = this.D.above ? 0 : (this.floor - y) * 1.7;
      g.drawImage(base, 0, y, w, H);
      if (z > 4) {
        g.save();
        g.beginPath();
        g.rect(0, y, w, this.floor - y + 6);
        g.clip();
        g.globalCompositeOperation = "lighter";
        g.globalAlpha = much;
        g.translate(0, y * 2);
        g.scale(1, -1);
        g.drawImage(lit, 0, 0, lit.width, y * q, 0, y - z, w, z);
        if (this.wall && e.led)
          g.drawImage(e.led, e.wx, y - z * .9, e.ww, z * .8);
        g.restore();
      }
      c.fillStyle = "#000";
      c.fillRect(0, 0, lit.width, lit.height);
      c.drawImage(mask, 0, y * q, lit.width, H * q);
    } else {
      c.fillStyle = "#000";
      c.fillRect(0, 0, lit.width, lit.height);
    }
    c.setTransform(q, 0, 0, q, -A.x * q, -A.y * q);
    let sky = !front;
    for (const r of runs) {
      if (sky && !r.sky) {
        sky = false;
        this.style.behind(this.kind, g, e, this);
      }          // between the sky and the first wall: the lights behind the stage
      if (r.list) {
        g.drawImage(r.base, r.x, r.y, r.w, r.h);
        c.drawImage(r.mask, r.x, r.y, r.w, r.h);
        continue;
      }
      const {p, m} = r;
      if (r.path) {
        if (p.K.block) this.block.draw(g, p, e, this.lamps); else e.tile(g, p, r.path);
        c.save();
        this.put(c, p);
        c.fillStyle = "#000";
        c.fill(r.path);
        c.restore();
        continue;
      }
      for (const [t, pic] of [[g, r.base], [c, r.mask]]) {
        t.save();
        this.pose(t, r);
        t.drawImage(pic, -p.W / 2 - m, -p.H / 2 - m, p.W + 2 * m, p.H + 2 * m);
        t.restore();
      }
      if (p.K.jet) this.jet(g, c, p, e); else if (p.K.flow) this.flow(c, p, e);
    }
    if (!front && this.ropes) {
      g.strokeStyle = "#39415a";
      g.lineWidth = Math.max(.7, h / 500);
      g.stroke(this.ropes);
    }
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = "multiply";
    c.imageSmoothingEnabled = true;
    // the light of the lamps is a tiny picture: once made twice as large with care, the rest of the way is quick
    const M = this.fine ||= make(192, 108);
    if (!front) {
      const f = M.getContext("2d");
      f.imageSmoothingQuality = "high";
      f.drawImage(this.map, 0, 0, 192, 108);
    }
    c.imageSmoothingQuality = "low";
    c.drawImage(M, A.x / w * 192, A.y / h * 108, A.w / w * 192, A.h / h * 108, 0, 0, lit.width, lit.height);
    g.save();
    g.globalCompositeOperation = "lighter";
    g.globalAlpha = 1 - dim;
    g.drawImage(lit, A.x, A.y, A.w, A.h);
    g.restore();
    if (!front && this.gates.length) this.style.walk(g, e, this, dim);
    this.glow(g, front, dim);
  }

  // water or fire that goes up; it follows how much happens in the music, never every single beat
  jet(g, c, p, e) {
    const {W: w, H: h} = p, t = this.t + p.i * 3.7, on = this.lamps && this.lamps.length ? e.part === 4 ? 0 : 1 : 0;
    p.up = (p.up ?? .6) + ((on * (.5 + .5 * e.heat * (e.part === 3 ? 1 : .55)) || .12) - (p.up ?? .6)) * .03;
    if (p.K.jet === "fire") {
      g.save();
      this.put(g, p);
      for (let i = 0; i < 3; i++)
        flame(g, (i - 1) * w * .2, h * .36, h * (.75 + .5 * p.up) * (i === 1 ? 1 : .72), t + i * 1.3, p.i + i, .9);
      g.restore();
      return;
    }
    const H = h * .97 * p.up, y0 = h / 2, L = [new Path2D(), new Path2D(), new Path2D()];
    c.save();
    this.put(c, p);
    c.lineCap = "round";
    c.globalCompositeOperation = "lighter";
    for (let i = 0; i < 170; i++) {         // every drop flies a little arc of its own, thrown up at the middle
      const a = rnd(i * 3 + 1) * 2 - 1, high = .55 + .45 * rnd(i + 9), T = 1.25 * Math.sqrt(high),
          z = (t / T + rnd(i + 31)) % 1, q = L[i % 3];
      for (let k = 0; k < 2; k++) {
        const s = Math.max(0, z - .055 * k), v = 4 * s * (1 - s), x = a * w * .5 * s * (.5 + .5 * s),
            y = y0 - H * high * v;
        k ? q.lineTo(x, y) : q.moveTo(x, y);
      }
    }
    L.forEach((q, i) => {
      c.strokeStyle = `rgba(255,255,255,${[.75, .5, .3][i]})`;
      c.lineWidth = Math.max(1, h * [.0045, .008, .014][i]);
      c.stroke(q);
    });
    const m = c.createLinearGradient(0, y0 - H, 0, y0);
    m.addColorStop(0, "rgba(255,255,255,0)");
    m.addColorStop(1, "rgba(255,255,255,.3)");
    c.fillStyle = m;
    c.beginPath();
    c.moveTo(-w * .02, y0);
    c.quadraticCurveTo(-w * .02, y0 - H * .8, -w * .16, y0 - H * .9);
    c.quadraticCurveTo(0, y0 - H * 1.02, w * .16, y0 - H * .9);
    c.quadraticCurveTo(w * .02, y0 - H * .8, w * .02, y0);
    c.fill();
    c.restore();
  }

  flow(c, p, e) {
    const W = water(), {W: w, H: h} = p;
    c.save();
    this.put(c, p);
    c.beginPath();
    c.rect(-w / 2, -h / 2, w, h);
    c.clip();
    for (const [k, v, a] of [[1, .55, .95], [1.7, .8, .6]]) {
      const H = Math.max(h, w * 3) * k, y = (this.t * v * this.G.H * .45) % H;
      c.globalAlpha = a;
      for (const o of [-H, 0, H])
        if (y + o < h && y + o + H > 0)
          c.drawImage(W, -w / 2, -h / 2 + y + o, w * k, H + 1);
    }
    c.restore();
    c.save();
    this.put(c, p);
    c.translate(0, h / 2);
    c.scale(1, .34);
    c.globalAlpha = .55;
    c.drawImage(e.dot, -w * .95, -w * .95, w * 1.9, w * 1.9);
    c.restore();                 // and the mist where it lands
  }

  glow(g, front, dim = 0) {               // windows, gems and lanterns that stand for a lamp
    for (const p of this.places) {
      if (p.K.spot || p.layer > 1 !== front) continue;
      const v = p.v * (1 - dim), {W, H, rgb} = p;
      g.save();
      if (p.run) this.pose(g, p.run); else this.put(g, p);
      if (v > .015 && !p.dark) {
        const R = Math.max(W, H, this.G.H * .05) * (.9 + .5 * v), a = Math.sqrt(lim(W / H, .3, 3));
        g.globalCompositeOperation = "lighter";
        g.save();
        g.scale(a, 1 / a);
        const q = g.createRadialGradient(0, 0, 0, 0, 0, R);
        q.addColorStop(0, `rgba(${rgb},${.5 * v})`);
        q.addColorStop(.4, `rgba(${rgb},${.17 * v})`);
        q.addColorStop(1, `rgba(${rgb},0)`);
        g.fillStyle = q;
        g.fillRect(-R, -R, 2 * R, 2 * R);
        g.restore();
        const c = g.createRadialGradient(0, 0, 0, 0, 0, Math.max(W, H) * .55),
            z = .62 * v * lim(this.G.H * .12 / Math.min(W, H), .25, 1),
            l = rgb.split(",").map(x => Math.round(+x + (255 - x) * z));
        c.addColorStop(0, `rgba(${l},${.12 + .88 * v})`);
        c.addColorStop(1, `rgba(${rgb},${.12 + .85 * v})`);
        g.fillStyle = c;
        g.fill(p.light);
        if (p.facet) {
          g.fillStyle = `rgba(255,255,255,${.3 * v})`;
          g.fill(p.facet);
        }
        g.globalCompositeOperation = "source-over";
      }
      if (p.over) {
        g.fillStyle = "rgba(6,7,13,.75)";
        g.fill(p.over);
      }
      g.restore();
    }
  }

  beams(la, s, crowd) {                   // the two rows of lasers: five that stand, five that hang
    // a small stage may hold fewer lasers: then only the hanging row is used, spread out evenly
    const few = la.few = this.D.lasers || 0, on = {1: [7], 2: [6, 8], 3: [5, 7, 9], 4: [5, 6, 8, 9], 5: [5, 6, 7, 8, 9]}[few];
    la.at.forEach((q, i) => {
      q.off = !!on && !on.includes(i);
      const low = i < 5, r = this.rows[low ? 0 : 1], up = low || r.stand,
          [dx, dy] = r.spread ? r.spread[i % 5] : [(i % 5) / 4 - .5, 0];
      let y = r.y + dy * this.G.H;
      if (low && !r.spread && Math.abs(this.box.y - y) < 15 * s)
        y = Math.max(y, this.box.y + 15 * s);
      if (low && crowd)
        // never down among the people: it stands on something just above their heads
        y = Math.min(y, this.h - 54 * s);
      const x = r.x + dx * r.w, oy = up ? y - 9.5 * la.u : y + 9.5 * la.u;
      Object.assign(q, {x, y, up, ox: x, oy, X: (x - la.cx) / la.H, Y: .45 + (la.eye - oy) / la.H});
    });
  }
}
