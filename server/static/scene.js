// Everything around the lights: an LED wall, line arrays, a curtain, the DJ, haze, smoke and the crowd. None of it plays a show of its own.
// The wall is one big picture that all your lamps light up together, however many you have: it takes their colours, their brightness and
// their timing, and every lamp that flashes sends a ripple over it.
import {PICS} from "./pics.js";
import {FX} from "./fx.js";
import {Act} from "./act.js";
const rnd = i => {
  const x = Math.sin(i * 127.1 + 11.7) * 43758.5453;
  return x - Math.floor(x);
};
// ready-made chance: much faster on a phone
const LOT = Float32Array.from({length: 4096}, (_, i) => rnd(i + 1)), luck = i => LOT[i & 4095];
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const frac = x => x - Math.floor(x);
const make = (w, h) => Object.assign(document.createElement("canvas"),
    {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});
// What is drawn once and used in every picture lives in ordinary memory: a browser may wipe drawings on the graphics card at any time.
const keep = (w, h) => {
  const c = make(w, h);
  c.getContext("2d", {willReadFrequently: true});
  return c;
};
const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${lim(a).toFixed(3)})`;
export const CALM = 0, BUILD = 1, GROOVE = 2, DROP = 3, SILENT = 4;

function clouds(w, h) {                   // soft noise without a seam: the haze that the beams light up
  const c = keep(w, h), g = c.getContext("2d"), im = g.createImageData(w, h);
  const at = (x, y, n, o) => {
    const m = n / 2, X = x / w * n, Y = y / h * m, i = Math.floor(X), j = Math.floor(Y), f = X - i, q = Y - j,
        s = f * f * (3 - 2 * f), t = q * q * (3 - 2 * q);
    const a = (u, v) => rnd((u % n) * 57 + (v % m) * 131 + o * 977);
    return (a(i, j) * (1 - s) + a(i + 1, j) * s) * (1 - t) + (a(i, j + 1) * (1 - s) + a(i + 1, j + 1) * s) * t;
  };
  for (let y = 0, k = 0; y < h; y++) for (let x = 0; x < w; x++, k += 4)
    im.data[k + 3] = 255 * lim((.5 * at(x, y, 4, 1) + .3 * at(x, y, 8, 2) + .2 * at(x, y, 16, 3) - .36) * 3);
  g.putImageData(im, 0, 0);
  return c;
}

function dot() {                          // a soft white spot: smoke puffs and small lights
  const c = keep(64, 64), g = c.getContext("2d"), q = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  q.addColorStop(0, "#fff");
  q.addColorStop(.35, "#ffffff8c");
  q.addColorStop(1, "#fff0");
  g.fillStyle = q;
  g.fillRect(0, 0, 64, 64);
  return c;
}

// The pictures on the wall. Each one covers the whole wall; 0 is dark, 1 is full light. x runs from -1 to 1, y from 0 to 1, r and a are the
// distance and the angle seen from the middle, cx and cy count tiles.
const flow = (s, u) => s.dir > 0 ? frac(u - s.run) : 1 - frac(u + s.run);        // running outwards or inwards
const PAT = {
  waves: (s, x, y) => {
    const z = .5 + .5 * Math.sin(x * 3 + s.run * 4 + 1.4 * Math.sin(y * 4 + s.t * .3));
    return z * z * (.7 + .3 * Math.sin(y * 3 - s.t * .25));
  },
  silk: (s, x, y) =>
      lim(.46 + .34 * Math.sin(x * 2.3 + 1.3 * Math.sin(y * 2.6 + s.t * .33) + s.t * .24)
      + .2 * Math.sin(x * 4.6 - y * 2 - s.t * .19)),
  lines: (s, x, y) => {
    let v = 0;
    for (let k = 0; k < 3; k++) {
      const q =
          (y - .5
          - (.14 + .22 * s.light) * Math.sin(x * (3 + 1.4 * k) + s.run * (5 + 2 * k) + k * 2.1)
          * (1 - .5 * x * x)) / .06;
      v += (1 - .25 * k) * Math.exp(-q * q);
    }
    return Math.min(1, v);
  },
  rings: (s, x, y, r) => {
    const z = flow(s, r * 1.4);
    return z * z * z;
  },
  tunnel: (s, x, y) => {
    const z = flow(s, Math.max(Math.abs(x) * s.asp / 2, Math.abs(y - .5)) * 1.5);
    return z * z * z;
  },
  stripes: (s, x, y) => {
    const z = flow(s, Math.abs(x) * 2.6 + Math.abs(y - .5) * 1.4 * s.turn);
    return z > .5 ? .2 + 1.6 * (z - .5) : .02;
  },
  bars: (s, x, y) => {
    const h = Math.max(.04, s.bars[Math.min(47, Math.abs(x) * 48 | 0)] / 95), q = 1 - y;
    return q < h ? .4 + .6 * q / h : .03;
  },          // the sound itself
  tiles: (s, x, y, r, a, cx, cy) => {
    const c = (cx / 6 | 0) * 7 + (cy / 5 | 0) * 131 + s.seed * 17, p = luck(c);
    return p > .55 ? .3 + .7 * luck(c + 3) : .03;
  },
  dots: (s, x, y, r, a, cx, cy) => {
    const z = .5 + .5 * Math.sin((r * 1.1 - s.run * s.dir) * 6.283);
    return Math.hypot(cx % 5 - 2, cy % 5 - 2) < .3 + 2.1 * z ? .35 + .65 * z : .02;
  },
  columns: (s, x, y, r, a, cx) => {
    const p = luck((cx >> 1) * 13 + 5), z = frac(p * 7 + y * .7 - s.run * (.6 + p));
    return p > .3 ? z * z * z : .02;
  },
  burst: (s, x, y, r, a) => {
    const z = .5 + .5 * Math.cos(a * 12 + s.run * .8 * s.turn), q = flow(s, r * .9);
    return Math.min(1, z * z * z * (1.1 - .3 * r) + .6 * q * q * q);
  },
};
// which pictures suit which part of the music: calm, build-up, groove, drop, silence
const FITS = [["waves", "silk", "lines", "lava", "aurora", "bokeh"],
    ["rings", "tunnel", "arrows", "iris", "warp", "spiral"],
    ["bars", "stripes", "tiles", "rings", "dots", "columns", "lines", "grid", "cubes", "orbit", "speakers", "helix",
    "ridges", "code", "pulse", "plus", "honeycomb"],
["burst", "rings", "tunnel", "stripes", "warp", "kaleido", "cubes", "speakers", "orbit", "spiral", "plus"],
    ["silk", "waves", "bokeh", "aurora"]];
const QUIET = ["silk", "waves"];           // in Focus mode the wall only shows these, very slowly
const PACE = [.05, .25, .25, .5, .03];

export class Scene {
  constructor() {
    Object.assign(this,
        {view: {}, move: 1, part: SILENT, q: 0, beat: 0, at: 0, since: 99, heat: .3, bpm: 120, big: 0, kick: 0,
        light: 0, calm: 0, bars: Array(48).fill(0), col: [[255, 120, 60], [70, 110, 255]], bits: [], shot: false,
        was: [], rip: [], fade: 1, last: 0, len: 1000, sway: 0, tempo: 120, seen: SILENT, seenT: 0, quiet: 1,
        pace: .05, jolt: 0, loud: .4, hype: 0, seat: 0});
    this.pic = this.picture("silk");
    this.old = null;
    this.haze = clouds(256, 128);
    this.dot = dot();
    this.act = new Act((g, box, off, k) => {
      const l = this.light;
      this.light *= k;
      this.booth(g, box.x, box.y, box.h * 136 / 130 / 96, off);
      this.light = l;
    });
    this.cast = null;         // who plays: the server tells
    this.out = make(64, 32);
    this.og = this.out.getContext("2d");
    this.edge = keep(64, 32);             // the glow of the wall, soft at the edges
    const g = this.edge.getContext("2d");
    g.scale(1, .5);
    const q = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    q.addColorStop(0, "#000");
    q.addColorStop(.45, "#000b");
    q.addColorStop(1, "#0000");
    g.fillStyle = q;
    g.fillRect(0, 0, 64, 64);
  }

  hear(fx, bars) {
    if (fx) {
      [this.part, , this.beat, this.since, , this.bpm, this.big] = fx;
      this.song = PICS[fx[7]] ? fx[7] : "";
      this.rig = fx[9] || null;
      this.loud = (fx[8] ?? fx[4]) / 100;
      this.goal = fx[1] / 100;
      this.heat += (fx[4] / 100 - this.heat) * .1;
      this.at = performance.now();
    }
    if (bars) this.bars = bars;
  }

  picture(look) {
    return Object.assign(Object.create(this),
        {look, draw: FX[look], run: 0, seed: 1 + (Math.random() * 90 | 0),
        dir: this.part === BUILD ? -1 : this.part === DROP || Math.random() < .5 ? 1 : -1,
        turn: Math.random() < .5 ? 1 : -1});
  }     // every picture runs in its own way, also while it fades out

  // lamps: [[r, g, b] 0..255, ...]; move: how much may move, 0 (Still), .4 (Gentle) or 1 (Full)
  step(dt, lamps, kick, still, move = 1) {
    const focus = this.view.focus, beats = move < 1 ? .5 : 1, choice = focus ? QUIET : (this.pics || FITS)[this.part];
    this.still = still;
    this.move = move;
    this.t = (this.t || 0) + dt / 1000;
    this.kick = Math.max(kick / 100, this.kick * Math.exp(-dt / 130));
    this.q += ((this.goal || 0) - this.q) * (1 - Math.exp(-dt / 250));
    let sum = 0;
    // the rest of the stage takes its two colours from the left and the right half of your lights; white flashes don't count
    for (const s of [0, 1]) {
      let m = 0;
      const c = [0, 0, 0];
      lamps.forEach((p, i) => {
        const hi = Math.max(...p), w = hi / 255 * lim((hi - Math.min(...p)) / (hi + 1) * 2.5 - .5);
        if ((i * 2 < lamps.length ? 0 : 1) !== s || !hi)
          return;
        m += w;
        p.forEach((v, k) => c[k] += v / hi * 255 * w);
      });
      if (m > .02)
        this.col[s] = this.col[s].map((v, k) => v + (c[k] / m - v) * (1 - Math.exp(-dt * Math.min(1, m) / 700)));
    }
    for (const p of lamps) sum += Math.max(...p) / 255;
    sum /= Math.max(1, lamps.length);
    this.light = Math.max(sum, this.light * Math.exp(-dt / 160));
    this.calm += (sum - this.calm) * (1 - Math.exp(-dt / 900));
    // The wall flows from one picture into the next. A new one comes when the music really moves to another part, or after some 32 beats; only
    // a drop may switch at once. The sway of the beams has its own steady clock, which drifts along with the beat, so a corrected tempo or a new song never makes them jump.
    this.tempo += (this.bpm - this.tempo) * (1 - Math.exp(-dt / 1500));
    this.sway += dt / 60000 * this.tempo * beats;
    this.last += dt;
    const beat = this.beat + Math.min(.4, (performance.now() - this.at) / 1000) * this.bpm / 60,
        off = frac(beat * beats - this.sway + .5) - .5;
    this.sway += off * (1 - Math.exp(-dt / 500));       // drift towards the real beat
    if (this.part !== this.seen) {
      this.seen = this.part;
      this.seenT = 0;
    } else this.seenT += dt;
    const drop = this.part === DROP, fits = choice.includes(this.pic.look),
        old = this.last > (this.quiet > .5 ? 24000 : 16000);
    if (this.fade >= 1
        && (drop ? this.since < 1.5 && this.last > 1500 || old
        : this.seenT > (this.part === BUILD ? 500 : 1800) && (!fits && this.last > 5000 || old))) {
      const L = choice.filter(k => k !== this.pic.look);
      this.old = this.pic;
      this.pic = this.picture(L[Math.random() * L.length | 0]);
      this.fade = this.last = 0;
      this.len = drop ? 350 : this.part === BUILD ? 1600 : 3000;
    }
    // when the song sings of something the wall can show, that picture slides in front of the others for a moment
    if (this.song && !focus && !(this.pk > 0)) {
      this.pn = this.song;
      this.pt = 0;
    }
    this.pk = lim((this.pk || 0) + (this.song && !focus && this.song === this.pn ? dt / 900 : -dt / 1300));
    this.pt = (this.pt || 0) + dt / 1000 * (still ? .25 : move < 1 ? .5 : 1);
    this.fade = Math.min(1, this.fade + dt / this.len);
    if (this.fade >= 1) this.old = null;
    this.quiet += ((this.part === CALM || this.part === SILENT || this.heat < .45 ? 1 : 0) - this.quiet)
        * (1 - Math.exp(-dt / (drop ? 200 : 1500)));
    // how much the DJ lets go
    const hype = this.part === DROP ? .55 + .45 * this.heat
        : this.part === GROOVE ? lim(1.5 * this.heat * this.loud - .3) * (Math.floor(this.sway / 32) % 2 ? .55 : 1)
        : this.part === BUILD ? .75 * this.q * this.heat : 0;
    this.hype += (hype - this.hype) * (1 - Math.exp(-dt / (drop ? 150 : 900)));
    this.pace += (PACE[this.part] + (this.part === BUILD ? this.q : 0) - this.pace)
        * (1 - Math.exp(-dt / (drop ? 200 : 1200)));
    let push = 0;
    // what the wall remembers of every lamp: its colour, and its light with a soft tail
    lamps.forEach((p, i) => {
      const hi = Math.max(...p), v = hi / 255,
          o = this.was[i] || (this.was[i] = {v: 0, e: 0, t: 9, c: [255, 255, 255]}),
          up = v > .3 && v - o.v > .2 && o.t > .08 / Math.max(.1, move) ** 2;
      if (hi > 12) {
        const k = up ? 1 : 1 - Math.exp(-dt / 90);
        o.c = o.c.map((c, j) => c + (p[j] * 255 / hi - c) * k);
      }
      o.e = Math.max(v, o.e * Math.exp(-dt / 260));
      o.v = Math.max(v, o.v * Math.exp(-dt / 60));
      o.t = up ? 0 : o.t + dt / 1000;
      if (!up || still) return;
      push = Math.max(push, v);
      this.rip.push({x: (i + .5) / lamps.length - .5, y: .3 * (Math.random() - .5), v: v * (move < 1 ? .5 : 1), t: 0,
          c: [...o.c], band: Math.random() < .35});
      if (this.rip.length > 4)
        this.rip.shift();
    });
    this.was.length = lamps.length;
    if (push && this.t - (this.hit || 0) > .3) {
      this.hit = this.t;
      this.pic.seed++;
    }
    this.jolt = Math.max(push, this.jolt * Math.exp(-dt / 140));
    const go = dt / 60000 * this.tempo * (still ? .2 : move < 1 ? .5 : 1) * this.pace * (.5 + .5 * this.heat)
        * (1 + 1.6 * this.jolt * move);
    this.pic.run += go;
    if (this.old) this.old.run += go;
    for (const q of this.rip) q.t += dt / 1000;
    this.rip = this.rip.filter(q => q.t < 1);
    const fresh = this.part === DROP && this.since < 1;
    if (fresh && !this.shot && this.big && this.heat > .6 && move === 1)
      for (let i = 0; i < 150; i++)
        this.bits.push({x: rnd(i + this.t), y: -.02 - .55 * rnd(i * 3 + this.t), v: .3 + .26 * rnd(i * 7),
            s: rnd(i * 5) * 7, k: i % 3});
    this.shot = fresh;
    this.bits = this.bits.filter(b => (b.y += b.v * dt / 1000, b.y < 1));
  }

  // --- the decor: a curtain that catches your light, and the towers that carry the truss ---
  // drawn once per size: how much light every fold catches, and the metal in front of it
  build(w, h) {
    const f = this.folds = keep(w / 2, h / 2), g = f.getContext("2d"), m = this.metal = keep(w * 2, h * 2),
        k = m.getContext("2d");
    for (let x = 0; x < f.width; x++) {
      const u = x / f.height * 7,
          v = lim(.5 + .3 * Math.sin(u * 2.3 + .9 * Math.sin(u * .6)) + .16 * Math.sin(u * 5.1 + 1.3)
          + .1 * Math.sin(u * 11.7)),
          c = Math.round(40 + 205 * v);
      g.fillStyle = `rgb(${c},${c},${c})`;
      g.fillRect(x, 0, 1, f.height);
    }
    const q = g.createLinearGradient(0, 0, 0, f.height);
    q.addColorStop(0, "rgba(0,0,0,.62)");
    q.addColorStop(.3, "rgba(0,0,0,.12)");
    q.addColorStop(.75, "rgba(0,0,0,.2)");
    q.addColorStop(1, "rgba(0,0,0,.6)");
    g.fillStyle = q;
    g.fillRect(0, 0, f.width, f.height);
    k.scale(2, 2);
    k.strokeStyle = "#39415a";
    k.lineWidth = 1.2;
    k.beginPath();
    const a = Math.min(12, w * .022);     // the towers that carry the truss
    for (const x of [w * .045, w * .955 - a]) {
      k.moveTo(x, 0);
      k.lineTo(x, h);
      k.moveTo(x + a, 0);
      k.lineTo(x + a, h);
      for (let y = 0; y < h; y += a) {
        k.moveTo(x, y);
        k.lineTo(x + a, y + a / 2);
        k.lineTo(x, y + a);
      }
    }
    k.stroke();
  }

  decor(g, w, top, low, lamps, at, gap, metal) {      // lamps: [{v, rgb}], at(i): where the light of lamp i falls
    const h = low - top, W = Math.round(w), H = Math.round(h);
    if (!this.folds || this.fw !== W || this.fh !== H) {
      this.fw = W;
      this.fh = H;
      this.build(W, H);
      this.wash = make(W / 2, H / 2);
    }
    const c = this.wash.getContext("2d"), cw = this.wash.width, ch = this.wash.height;
    c.globalCompositeOperation = "source-over";
    c.fillStyle = "#0b0d15";
    c.fillRect(0, 0, cw, ch);
    c.globalCompositeOperation = "lighter";
    lamps.forEach(({v, rgb}, i) => {      // every lamp washes its own piece of curtain
      if (v < .01) return;
      const r = lim(gap * .8, 34, 130) / 2;
      c.save();
      c.translate(at(i) / 2, ch * .5);
      c.scale(1, ch * .72 / r);
      const q = c.createRadialGradient(0, 0, 0, 0, 0, r);
      q.addColorStop(0, `rgba(${rgb},${.6 * v})`);
      q.addColorStop(.5, `rgba(${rgb},${.26 * v})`);
      q.addColorStop(1, `rgba(${rgb},0)`);
      c.fillStyle = q;
      c.beginPath();
      c.arc(0, 0, r, 0, 7);
      c.fill();
      c.restore();
    });
    c.globalCompositeOperation = "multiply";
    c.drawImage(this.folds, 0, 0, cw, ch);
    g.imageSmoothingEnabled = true;
    g.drawImage(this.wash, 0, top, w, h);
    if (!metal) return;
    g.drawImage(this.metal, 0, top, w, h);
  }

  // --- LED wall: one picture across the stage ------------------------------------
  // square panels full of LEDs, big enough to see every single one; box: only this part of the picture, shown by tile()
  wall(g, w, top, low, s, small, box) {
    const k = g.getTransform().a || 1, pad = small ? w * .03 : Math.max(w * .115, 92 * s),
        H = box ? box.h : low - top,
        sizes = box ? box.fine.map(q => Math.max(2, Math.round(q * k)))
        : [Math.max(2, Math.round(H * k / (small ? 22 : 36)))],
        dot = sizes[0], up = box ? Math.ceil : Math.floor, rows = Math.max(12, up(H * k / dot)),
        cols = Math.max(20, up((box ? box.w : w - pad * 2) * k / dot)), W = cols * dot / k, hh = rows * dot / k,
        x0 = Math.round((box ? box.x : (w - W) / 2) * k) / k, y0 = Math.round((box ? box.y : low - hh) * k) / k;
    if (!this.led || this.led.width !== cols || this.led.height !== rows || this.dots !== sizes.join())
      this.panels(cols, rows, sizes);
    if (!(this.t - this.drawn < .03 && this.drawn <= this.t)) {
      this.drawn = this.t;
      this.paint();
      for (const v of this.views)
        if (v.led !== this.led) {
          v.g.imageSmoothingEnabled = true;
          v.g.drawImage(this.led, 0, 0, v.led.width, v.led.height);
        }
    }                       // 30 pictures a second are plenty here
    const o = this.og;
    o.globalCompositeOperation = "source-over";
    o.clearRect(0, 0, 64, 32);
    o.drawImage(this.led, 10, 7, 44, 18);
    o.globalCompositeOperation = "destination-in";
    o.drawImage(this.edge, 0, 0);
    g.save();
    g.globalCompositeOperation = "lighter";
    g.globalAlpha = box ? box.glow : .4;
    g.imageSmoothingEnabled = true;
    g.drawImage(this.out, x0 - W * .23, y0 - hh * .39, W * 1.46, hh * 1.78);
    g.restore();
    Object.assign(this, {wx: x0, ww: W, wy: y0, wh: hh});
    if (box)
      return;
    g.fillStyle = "#04050a";
    g.fillRect(x0 - 4, y0 - 4, W + 8, hh + 6);
    g.strokeStyle = "#2c3347";
    g.lineWidth = 1.2;
    g.strokeRect(x0 - 4, y0 - 4, W + 8, hh + 6);
    g.imageSmoothingEnabled = false;
    g.drawImage(this.led, x0, y0, W, hh);
    g.drawImage(this.mesh, x0, y0, W, hh);
    g.imageSmoothingEnabled = true;
  }

  // one screen of a stage that is made of parts: a window on that same big picture, with finer LEDs the further away it stands
  tile(g, p, path) {
    if (!this.led)
      return;
    const {wx, wy} = this, v = this.views[p.near || 0] || this.views[0], ww = this.ww * v.sx, wh = this.wh * v.sy;
    g.save();
    g.translate(p.X, p.Y);
    g.rotate(p.R);
    g.fillStyle = "#04050a";
    g.fill(path);
    g.lineJoin = "round";
    g.strokeStyle = "#04050a";
    g.lineWidth = 8;
    g.stroke(path);
    g.strokeStyle = "#343c54";
    g.lineWidth = 1.2;
    g.stroke(path);
    g.clip(path);
    g.rotate(-p.R);
    g.translate(-p.X, -p.Y);
    g.imageSmoothingEnabled = false;
    g.drawImage(v.led, wx, wy, ww, wh);
    g.drawImage(v.mesh, wx, wy, ww, wh);
    g.restore();
  }

  panels(cols, rows, sizes) {             // everything that only depends on the size
    const dot = sizes[0];
    this.dots = sizes.join();
    this.asp = cols / rows;
    this.drawn = -1;
    this.led = make(cols, rows);
    this.lg = this.led.getContext("2d");                                        // what the LEDs show
    // the flowing pictures are worked out on fewer points and then smoothed
    const R = this.rows = Math.min(rows, 36), C = this.cols = Math.round(R * this.asp), N = C * R;
    this.raw = make(C, R);
    this.rg = this.raw.getContext("2d");
    this.im = this.rg.createImageData(C, R);
    this.art = make(cols, rows);
    // drawings, before they get their colour
    this.ag = this.art.getContext("2d");
    this.lamp = make(C, 1);
    this.pg = this.lamp.getContext("2d");
    this.li = this.pg.createImageData(C, 1);
    this.pr = new Float32Array(N);
    this.pa = new Float32Array(N);
    this.mixed = new Float32Array(C * 4);
    this.even = new Float32Array(C * 4);
    for (let y = 0, i = 0; y < R; y++)
      for (let x = 0; x < C; x++, i++) {
        const X = ((x + .5) / C - .5) * this.asp, Y = (y + .5) / R - .5;
        this.pr[i] = Math.hypot(X, Y);
        this.pa[i] = Math.atan2(Y, X);
      }
    this.views = [];
    sizes.forEach((d, i) => {      // screens further away have smaller LEDs; the same size is only made once
      const j = sizes.indexOf(d);
      if (j < i) {
        this.views.push(this.views[j]);
        return;
      }
      const c = i ? Math.ceil(cols * dot / d) : cols, r = i ? Math.ceil(rows * dot / d) : rows,
          led = i ? make(c, r) : this.led;
      this.views.push({led, g: led.getContext("2d"), mesh: this.weave(c, r, d), sx: c * d / (cols * dot),
          sy: r * d / (rows * dot)});
    });
    this.mesh = this.views[0].mesh;
  }

  weave(cols, rows, dot) {                // the dark lines between the LEDs, and the panels they sit in
    const M = keep(cols * dot, rows * dot), m = M.getContext("2d"), one = make(dot, dot), q = one.getContext("2d");
    const e = Math.max(1, Math.round(dot * .17)), z = dot - e;
    q.fillStyle = `rgba(3,4,9,${dot < 3 ? .3 : dot < 5 ? .46 : .6})`;
    q.fillRect(z, 0, e, dot);
    q.fillRect(0, z, z, e);                       // the dark gap round every LED
    if (dot > 5) for (const x of [0, z - 1]) for (const y of [0, z - 1]) q.fillRect(x, y, 1, 1);
    m.fillStyle = m.createPattern(one, "repeat");
    m.fillRect(0, 0, M.width, M.height);
    // the panels: a hair apart, and never quite equally bright
    const P = Math.max(6, Math.round(rows / 4)) * dot;
    for (let y = 0, j = 0; y < M.height; y += P, j++)
      for (let x = 0, i = 0; x < M.width; x += P, i++) {
        m.fillStyle = `rgba(3,4,9,${(.09 * luck(i * 7 + j * 31)).toFixed(3)})`;
        m.fillRect(x, y, P, P);
        m.fillStyle = "rgba(2,3,7,.5)";
        m.fillRect(x + P - 1, y, 1, P);
        m.fillRect(x, y + P - 1, P, 1);
      }
    const v = m.createLinearGradient(0, 0, M.width * .5, M.height);
    v.addColorStop(0, "rgba(190,210,255,.05)");
    v.addColorStop(.6, "rgba(190,210,255,0)");
    m.fillStyle = v;
    m.fillRect(0, 0, M.width, M.height);
    return M;      // a breath of light on the glass
  }

  paint() {
    const cols = this.cols, rows = this.rows, L = this.was, n = L.length, A = this.mixed, B = this.even,
        d = this.im.data, quiet = this.quiet, base = .14 + .2 * quiet;
    let mean = 0;
    for (const o of L) mean += o.e / n;
    mean = Math.min(1, mean * 1.25);
    for (let x = 0; x < cols; x++) {      // the light of the lamps from left to right, flowing into each other
      const u = lim((x + .5) / cols * n - .5, 0, n - 1), i = Math.floor(u), j = Math.min(n - 1, i + 1),
          f = (u - i) ** 2 * (3 - 2 * (u - i)), p = L[i], q = L[j], a = (p.e + .04) * (1 - f), b = (q.e + .04) * f;
      A[x * 4] = .66 * mean + .34 * (p.e * (1 - f) + q.e * f);
      for (let c = 0; c < 3; c++) A[x * 4 + c + 1] = (p.c[c] * a + q.c[c] * b) / (a + b);
    }
    const R = Math.max(2, Math.round(cols * .09));
    for (let c = 0; c < 4; c++) {
      let sum = 0;
      for (let x = -R; x <= R; x++)
        sum += A[lim(x, 0, cols - 1) * 4 + c];
      for (let x = 0; x < cols; x++) {
        B[x * 4 + c] = sum / (2 * R + 1);
        sum += A[Math.min(cols - 1, x + R + 1) * 4 + c] - A[Math.max(0, x - R) * 4 + c];
      }
    }
    const s1 = this.pic, s0 = this.old, f = PAT[s1.look], old = s0 && PAT[s0.look],
        k1 = this.fade ** 2 * (3 - 2 * this.fade), k0 = f ? s0 ? k1 : 1 : 0;
    for (let y = 0, i = 0, k = 0; y < rows; y++) for (let x = 0; x < cols; x++, i++, k += 4) {
      const X = (x + .5) / cols, Y = (y + .5) / rows, r = this.pr[i], a = this.pa[i], o = x * 4;
      let v = k0 ? f(s1, X * 2 - 1, Y, r, a, x, y) * k0 : 0;
      if (old) v += old(s0, X * 2 - 1, Y, r, a, x, y) * (1 - k1);
      v = B[o] * (base + (1 - base) * v);
      const c0 = B[o + 1] * v, c1 = B[o + 2] * v, c2 = B[o + 3] * v;
      const m = Math.max(1, c0 / 232, c1 / 232, c2 / 232);
      d[k] = c0 / m;
      d[k + 1] = c1 / m;
      d[k + 2] = c2 / m;
      d[k + 3] = 255;
    }
    this.rg.putImageData(this.im, 0, 0);
    const g = this.lg, W = this.led.width, H = this.led.height;
    g.globalAlpha = 1;
    g.globalCompositeOperation = "source-over";
    g.imageSmoothingEnabled = true;
    g.drawImage(this.raw, 0, 0, W, H);
    // Drawings get their light from your lamps too: the colours and brightness of this moment, from left to right.
    const art = (how, light, tint) => {
      const p = this.ag, z = H / 30, c = this.li.data;
      p.setTransform(1, 0, 0, 1, 0, 0);
      p.globalAlpha = 1;
      p.globalCompositeOperation = "source-over";
      p.fillStyle = "#000";
      p.fillRect(0, 0, W, H);
      p.setTransform(z, 0, 0, z, 0, 0);
      p.lineCap = "butt";
      p.lineJoin = "miter";
      how(p, W / z);
      for (let x = 0; x < cols; x++) {
        const v = light(B[x * 4]);
        for (let j = 0; j < 3; j++)
          c[x * 4 + j] = v * (255 * (1 - tint) + B[x * 4 + j + 1] * tint);
        c[x * 4 + 3] = 255;
      }
      this.pg.putImageData(this.li, 0, 0);
      p.setTransform(1, 0, 0, 1, 0, 0);
      p.globalAlpha = 1;
      p.globalCompositeOperation = "multiply";
      p.drawImage(this.lamp, 0, 0, W, H);
    };
    for (const [q, a] of [[s0, 1 - k1], [s1, s0 ? k1 : 1]])
      if (q && q.draw && a > .01) {
        art((p, w) => q.draw(p, w, 30, q), v => Math.min(1, .1 + 1.15 * v), 1);
        g.globalCompositeOperation = "lighter";
        g.globalAlpha = a;
        g.drawImage(this.art, 0, 0);
      }
    const pk = (this.pk || 0) ** 2 * (3 - 2 * (this.pk || 0));
    if (pk > .01) {
      art((p, w) => PICS[this.pn](p, w, 30, this.pt), v => Math.min(1, .44 + .62 * v), .22);
      g.globalCompositeOperation = "source-over";
      g.globalAlpha = pk;
      g.drawImage(this.art, 0, 0);
      g.globalCompositeOperation = "lighter";
      g.globalAlpha = .16 * pk;
      g.drawImage(this.raw, 0, 0, W, H);
    }      // it keeps its own colours, and breathes with your lights
    // Drops in water: where a lamp lights up, rings run over the whole wall, on top of whatever is showing. The harder the music, the clearer.
    g.globalCompositeOperation = "lighter";
    g.lineCap = "butt";
    for (const q of this.rip) {
      const r = (q.t * (2.4 - 1.5 * quiet) + .05) * H, x = (q.x + .5) * W, y = (q.y + .5) * H,
          k = q.v * (1 - q.t) ** 2 * (.2 + .5 * (1 - quiet) * this.heat) * (1 - .5 * pk);
      g.strokeStyle = `rgb(${q.c.map(Math.round)})`;
      for (const [far, much] of q.band ? [[1, 1]] : [[1, 1], [.7, .5], [.44, .25]])
        for (const [l, z] of [[.15, .22], [.08, .3], [.035, .5]]) {
          g.globalAlpha = lim(k * much * z);
          g.lineWidth = Math.max(1, l * H);
          g.beginPath();
          if (q.band)
            for (const e of [-1, 1]) {
              g.moveTo(x + e * r, 0);
              g.lineTo(x + e * r, H);
            }
          else g.arc(x, y, r * far, 0, 7);
          g.stroke();
        }
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = "source-over";
  }

  // two line arrays hang straight down from the truss, with subs on the floor below them
  speakers(g, w, floor, s, top) {
    const k = this.still ? 0 : this.kick, bw = 50 * s, bh = 13 * s, N = 9;
    for (const m of [0, 1]) {
      g.save();
      g.translate(m ? w : 0, 0);
      if (m)
        g.scale(-1, 1);                                     // drawn once, mirrored for the other side
      const rim = a => rgba(this.col[m], a);
      for (let i = 0; i < 2; i++) {
        const x = 7 * s, y = floor - 19 * s * (i + 1), ww = 66 * s, h = 18 * s;
        g.fillStyle = "#0b0d14";
        g.fillRect(x, y, ww, h);
        g.strokeStyle = "#232939";
        g.lineWidth = 1;
        g.strokeRect(x, y, ww, h);
        g.fillStyle = "#05060a";
        g.fillRect(x + ww * .08, y + h * .24, ww * .84, h * .52);
        g.fillStyle = rim(.1 + .55 * k);
        g.fillRect(x + ww * .08, y + h * .76, ww * .84, 1.2 * s);
      }
      g.translate(bw * .5 + 27 * s, top - 9 * s);
      g.strokeStyle = "#444c63";
      g.lineWidth = 1.4 * s;
      g.beginPath();
      for (const x of [-.3, .3]) {
        g.moveTo(bw * x, -8 * s);
        g.lineTo(bw * x, 0);
      }
      g.stroke();
      g.fillStyle = "#353c50";
      g.fillRect(-bw * .5, 0, bw, 3 * s);
      g.translate(0, 4 * s);
      const body = g.createLinearGradient(-bw / 2, 0, bw / 2, 0);
      body.addColorStop(0, "#0c0e15");
      body.addColorStop(.7, "#1c2130");
      body.addColorStop(1, "#2a3145");
      for (let i = 0; i < N; i++) {
        g.fillStyle = body;
        g.fillRect(-bw / 2, 0, bw, bh);
        g.fillStyle = "#06070c";
        g.fillRect(-bw * .42, bh * .24, bw * .32, bh * .52);
        g.fillRect(bw * .1, bh * .22, bw * .32, bh * .56);              // the woofers behind their grille
        g.fillStyle = "#39415a";
        g.fillRect(-bw * .06, bh * .14, bw * .12, bh * .72);
        g.fillStyle = "#0a0c13";
        g.fillRect(-bw * .02, bh * .2, bw * .04, bh * .6);        // the horn in the middle
        g.fillStyle = rim(.22 + .7 * k);
        g.fillRect(bw / 2 - 1.6 * s, 0, 1.6 * s, bh);
        g.translate(0, bh + .9 * s);
      }
      g.restore();
    }
  }

  // Whoever plays: the one place where the artists come on stage. box: x is their middle, y the floor they stand on, w and h how much room they have.
  performers(g, box, off) {
    this.act.draw(g, {...box, h: box.h * 130 / 148},
        {a: this.col[0], b: this.col[1], lit: off ? .15 : .35 + .65 * this.light, off},
      {act: this.cast, levels: this.bars, kick: this.kick, beat: this.sway, bpm: this.tempo, section: this.part,
          q: this.q, heat: this.heat, loud: this.loud, move: this.still ? 0 : this.move, t: this.t});
  }

  booth(g, x, floor, s, off) {
    const t = this.sway, W = 96 * s, H = 34 * s, y = floor - H, lit = off ? .15 : .35 + .65 * this.light,
        [a, b] = this.col;
    const up = this.still || this.part === SILENT ? 0
        : (Math.abs(Math.sin(Math.PI * t)) * 6.5 * this.hype
        + 1.3 * (.5 + .5 * Math.sin(Math.PI * t)) * (1 - this.hype))
        * s * this.move,
        lean = this.still ? 0
        : Math.sin(Math.PI * t / 4) * 3.2 * (1 - .75 * this.hype) * s * this.move * (this.part === SILENT ? 0 : 1),
        wild = this.move === 1
        && (this.hype > .62 && Math.floor(t / 8) % 3 !== 1 || this.part === BUILD && this.q > .8);
    // the DJ: works the desk and sways along in calm parts, nods in a groove, and only jumps when the music lets go
    const sh = y - 25 * s - up,
        hy = sh - 12 * s - up * .4
        + 1.6 * s * (1 - this.hype) * Math.abs(Math.sin(Math.PI * t)) * this.move
        * (this.still || this.part === SILENT ? 0 : 1),
        X = x + lean, arm = wild && !this.still ? 1 : 0, pump = arm * Math.abs(Math.sin(Math.PI * t)) * 7 * s;
    g.fillStyle = "#05060a";
    g.strokeStyle = "#05060a";
    g.lineCap = "round";
    g.lineJoin = "round";
    g.beginPath();
    g.moveTo(x - 19 * s, y + 2);
    g.quadraticCurveTo(X - 21 * s, sh + 3 * s, X - 9 * s, sh);
    g.lineTo(X + 9 * s, sh);
    g.quadraticCurveTo(X + 21 * s, sh + 3 * s, x + 19 * s, y + 2);
    g.fill();
    g.strokeStyle = rgba(b, .55 * lit);
    g.lineWidth = 1.3 * s;
    g.stroke();
    g.beginPath();
    g.ellipse(X + lean * .5, hy, 7.2 * s, 8.8 * s, 0, 0, 7);
    g.fill();
    g.stroke();
    g.strokeStyle = rgba(a.map(v => 60 + v * .75), .5 + .5 * lit);
    g.lineWidth = 2 * s;
    g.beginPath();
    g.arc(X + lean * .5, hy - 1 * s, 8.6 * s, Math.PI * 1.08, Math.PI * 1.92);
    g.stroke();
    g.fillStyle = "#1b2030";
    for (const d of [-1, 1]) {
      g.beginPath();
      g.roundRect(X + lean * .5 + d * 8 * s - 2.2 * s, hy - 3 * s, 4.4 * s, 8 * s, 2 * s);
      g.fill();
    }
    g.strokeStyle = "#05060a";
    g.lineWidth = 6 * s;
    g.beginPath();
    g.moveTo(X - 15 * s, sh + 5 * s);
    g.quadraticCurveTo(X - 27 * s, sh + 14 * s, x - 22 * s, y - 1 * s);
    g.stroke();
    g.beginPath();
    g.moveTo(X + 15 * s, sh + 5 * s);
    if (arm)
      g.quadraticCurveTo(X + 27 * s, sh - 2 * s, X + 23 * s, sh - 25 * s - pump);
    else g.quadraticCurveTo(X + 27 * s, sh + 14 * s, x + 22 * s, y - 1 * s);
    g.stroke();
    // decks, mixer and the desk
    g.fillStyle = "#10131c";
    for (const d of [-1, 1]) {
      g.beginPath();
      g.ellipse(x + d * 27 * s, y - 1.5 * s, 15 * s, 3.6 * s, 0, 0, 7);
      g.fill();
      g.strokeStyle = rgba(d < 0 ? a : b, .7 * lit);
      g.lineWidth = 1;
      g.stroke();
    }
    g.fillStyle = "#090b12";
    g.beginPath();
    g.moveTo(x - W / 2, y);
    g.lineTo(x + W / 2, y);
    g.lineTo(x + W * .46, floor);
    g.lineTo(x - W * .46, floor);
    g.fill();
    g.strokeStyle = rgba(a, .35 + .65 * lit);
    g.lineWidth = 1.8 * s;
    g.beginPath();
    g.moveTo(x - W / 2, y);
    g.lineTo(x + W / 2, y);
    g.stroke();
    // two light strips in the colours of the lamps; the sound itself is shown below the stage
    const band = g.createLinearGradient(x - W * .4, 0, x + W * .4, 0);
    band.addColorStop(0, rgba(a, lit));
    band.addColorStop(1, rgba(b, lit));
    g.strokeStyle = band;
    g.lineWidth = 1.6 * s;
    g.beginPath();
    for (const [k, q] of [[.4, .36], [.385, .68]]) {
      g.moveTo(x - W * k, y + H * q);
      g.lineTo(x + W * k, y + H * q);
    }
    g.stroke();
  }

  // eats soft holes in the layer with beams, so the light seems to hang in haze
  smoke(g, w, h, drift = 0, much = 1) {
    const p = this.haze, t = (this.t || 0) * (this.still ? .3 : 1);
    g.save();
    g.globalCompositeOperation = "destination-out";
    [[2.1, 9, .5, 0], [1.2, -5, .38, .3]].forEach(([k, v, al, oy]) => {
      const W = w * k, x = -(((t * v * w / 420 + drift) % W) + W) % W;
      g.globalAlpha = al * much;
      g.drawImage(p, x, -h * oy, W, h * 1.35);
      g.drawImage(p, x + W, -h * oy, W, h * 1.35);
    });
    g.restore();
  }

  jets(g, w, lip, s) {                     // CO2 at the start of a big drop
    if (this.part !== DROP || !this.big || this.heat < .6 || this.since > 2.2 || this.move < 1) return;
    const t = this.since, on = lim(t / .12) * lim((2.2 - t) / 1.3);
    g.save();
    g.globalCompositeOperation = "lighter";
    for (const f of [.17, .345, .655, .83]) for (let i = 0; i < 13; i++) {
      const u = i / 12, rise = lim(t * 4) * u, r = (8 + 44 * rise) * s,
          x = w * f + (rnd(i + Math.floor(this.t * 18)) - .5) * r * .5, y = lip - rise * 215 * s;
      g.globalAlpha = .5 * on * (1 - .7 * u);
      g.drawImage(this.dot, x - r, y - r, r * 2, r * 2);
    }
    g.restore();
  }

  confetti(g, w, h, s) {
    for (const b of this.bits) {
      const x = (b.x + .02 * Math.sin(this.t * 2.2 + b.s)) * w, y = b.y * h,
          c = b.k === 2 ? [255, 255, 255] : this.col[b.k];
      g.fillStyle = rgba(c, .9 * lim((1 - b.y) * 4));
      g.fillRect(x, y, 5 * s * Math.abs(Math.cos(this.t * 6 + b.s)) + 1, 3.4 * s);
    }
  }

  // --- the crowd ---------------------------------------------------------------
  // hall: they sit in the red plush seats of a concert hall. They listen: heads nod along, and a big moment gets applause.
  crowd(g, w, h, s, hall = false) {
    const who = this.cast && this.view.performers ? this.cast.kind : "", dt = lim(this.t - (this.satT || 0), 0, 1),
        sits = +(hall || who === "orchestra"),
        seat = this.seat = this.satT ? this.seat + (sits - this.seat) * (1 - Math.exp(-dt / .6)) : sits,
        room = who === "solo" && !hall ? .45 : 1 - seat;
    this.satT = this.t;      // for an orchestra they sit and listen; one voice and a piano get a quiet hall
    const t = this.sway, e = this.heat, part = this.part, still = this.still || part === SILENT,
        light = lim(this.light * 1.3), calm = part === CALM || e < .35 && part !== DROP;
    const amp = still ? 0
        : (part === DROP ? 1.25 : part === GROOVE ? .95 : part === BUILD ? .25 + .5 * this.q : .15)
        * (.12 + 1.05 * e) * this.move * room;
    const hands = still ? 0
        : this.move
        * (part === DROP ? .3 + .45 * e : part === BUILD ? .1 + .6 * this.q * e : part === GROOVE ? .28 * e : .03)
        * room;
    if (this.heard === DROP && part !== DROP) this.praise = this.t;
    this.heard = part;
    const claps = hall && !still ? .5 * lim((3.5 - (this.t - (this.praise ?? -9))) / 1.5) * this.move : 0,
        nod = hall && !still ? (.1 + .2 * e) * this.move : 0;
    // stage light in the haze behind them
    const air = g.createLinearGradient(0, h - 74 * s, 0, h), c0 = this.col[0].map((v, k) => (v + this.col[1][k]) / 2);
    air.addColorStop(0, rgba(c0, 0));
    air.addColorStop(.45, rgba(c0, .1 + .26 * light));
    air.addColorStop(1, rgba(c0, .04));
    g.fillStyle = air;
    g.fillRect(0, h - 74 * s, w, 74 * s);
    [[6.4, 36, "#10131e", .75], [8.2, 21, "#090b12", .55],
        [10.4, 4, "#040508", .4]].forEach(([size, off, tone, rim], row) => {
      const r = size * s, n = Math.ceil(w / (r * 3.1)), body = new Path2D(), backs = new Path2D(),
          arms = new Path2D(), edge = new Path2D(), seams = new Path2D(), spots = [];
      if (hall) off += 11;
      for (let i = 0; i <= n; i++) {
        const id = i * 3 + row * 101,
            hop = Math.abs(Math.sin(Math.PI * (t + .12 * (rnd(id + 2) - .5)))) * amp * r * (.7 + .6 * rnd(id + 3)),
            sway = still ? 0
            : (calm ? Math.sin(t * Math.PI / 2 + i * .25) * r * .35 * (1 - seat) : 0)
            + Math.sin(t * Math.PI / 8 + i * 1.7 + row) * r * .07 * seat;
        const q = r * (.86 + .3 * rnd(id + 9)),
            x = (i + (row % 2 ? .5 : 0) + (rnd(id) - .5) * (.45 - .33 * seat)) * w / n + sway,
            y = h - off * s - hop - (5 - 3 * seat) * s * rnd(id + 5) + 2 * s * seat;
        if (hall) {
          const X = x - sway, Y = h - off * s + r * 1.3, W = r * 2.72;
          backs.roundRect(X - W / 2, Y, W, h + 9 - Y, [r * .95, r * .95, 0, 0]);
          for (const d of [-.42, 0, .42]) {
            seams.moveTo(X + d * W * .6, Y + r * .55);
            seams.lineTo(X + d * W * .66, h + 4);
          }
          if (rnd(id + 11) > .95) continue;         // here and there a seat stays empty
        }
        // most of them nod along: on every beat, or on every other one when the music is quiet
        const dip = rnd(id + 6) > .3 ? nod * r * (1 + Math.cos(Math.PI * (calm ? 1 : 2) * (t + .1 * rnd(id + 2)))) : 0;
        body.moveTo(x + q, y + dip);
        body.ellipse(x, y + dip, q * .86, q, 0, 0, 7);
        body.moveTo(x - q * 1.75, h + 4);
        body.quadraticCurveTo(x - q * 1.9, y + q * 1.25, x - q * .55, y + q * 1.02);
        body.lineTo(x + q * .55, y + q * 1.02);
        body.quadraticCurveTo(x + q * 1.9, y + q * 1.25, x + q * 1.75, h + 4);
        edge.moveTo(x - q * .8, y + dip - q * .42);
        edge.arc(x, y + dip, q * .92, Math.PI * 1.15, Math.PI * 1.85);
        if (rnd(id + 7) < claps) {                  // hands together, next to the head
          const open = q * (.12 + .4 * Math.abs(Math.sin(this.t * 11 + i * 1.9)));
          for (const d of [-1, 1]) {
            arms.moveTo(x + q * (1.05 + .45 * d), y + q * 1.6);
            arms.lineTo(x + q * 1.45 + d * open, y + q * .1);
          }
        }
        if (seat > .02 && !hall) {
          const X = x - sway, Y = h - off * s + r * 1.55 + (1 - seat) * r * 3;
          backs.roundRect(X - r * 1.22, Y, r * 2.44, h + 9 - Y, r * .5);
        }
        if (rnd(id + 7) < hands)
          for (const d of rnd(id + 8) > .5 ? [-1, 1] : [rnd(id) > .5 ? 1 : -1]) {
            const lift = q * (2.5 + .5 * rnd(id + 4)) + hop * .5;
            arms.moveTo(x + d * q * 1.2, y + q * 1.5);
            arms.lineTo(x + d * q * (1.65 + .3 * Math.sin(t * Math.PI + i)), y - lift + q);
          }
        else if (calm && seat < .3 && row < 2 && rnd(id + 6) > .84) spots.push([x + q * 1.3, y - q * 2.1, q]);
      }
      g.fillStyle = g.strokeStyle = tone;
      g.lineCap = "round";
      g.lineWidth = r * .52;
      g.fill(body);
      g.stroke(arms);
      g.strokeStyle = rgba(this.col[row % 2].map(v => 70 + v * .7), rim * light);
      g.lineWidth = 1.3 * s;
      g.stroke(edge);
      if (hall) {
        const plush = g.createLinearGradient(0, h - off * s + r, 0, h + 4), a = .55 + .45 * light;
        plush.addColorStop(0, rgba([176 - 26 * row, 34 - 6 * row, 42 - 7 * row].map(v => v * a), 1));
        plush.addColorStop(1, rgba([70 - 12 * row, 10, 16].map(v => v * a), 1));
        g.fillStyle = plush;
        g.fill(backs);
        g.lineWidth = .8 * s;
        g.strokeStyle = "rgba(20,2,5,.4)";
        g.stroke(seams);
        g.strokeStyle = `rgba(214,164,92,${.35 + .35 * light})`;
        g.stroke(backs);
      } else if (seat > .02) {
        g.lineWidth = s;
        g.globalAlpha = .55 * seat;
        g.stroke(backs);
        g.globalAlpha = 1;
        g.fillStyle = tone;
        g.fill(backs);
      }
      g.save();
      // in calm songs some hold up a phone light
      g.globalCompositeOperation = "lighter";
      for (const [x, y, q] of spots) {
        g.globalAlpha = .75;
        g.drawImage(this.dot, x - q * .9, y - q * .9, q * 1.8, q * 1.8);
        g.globalAlpha = .16;
        g.drawImage(this.dot, x - q * 3, y - q * 3, q * 6, q * 6);
      }
      g.restore();
    });
  }
}
