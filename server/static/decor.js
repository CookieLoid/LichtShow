// The parts a stage is built from. Every part draws itself inside its own box with the middle at 0, 0, and it draws twice: once as it looks in
// the dark, and once as a mask that says how much light it gives back. The light of your lamps is laid over that mask, so a whole castle
// colours along for the price of a few pictures, however many parts it has. Nothing in here is a photo or a file: a stage is only numbers.
import {outline} from "./block.js";
const rnd = i => {
  const x = Math.sin(i * 127.1 + 11.7) * 43758.5453;
  return x - Math.floor(x);
};
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), TAU = Math.PI * 2;
const rgb = c => `rgb(${c.map(v => Math.round(lim(v, 0, 255)))})`,
    hex = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
const STONE = [150, 160, 196], times = (n, f) => Array.from({length: n}, (_, i) => f(i));

class Pen {
  // u: one hundredth of the height of the stage, for lines that look the same on every part; k: pixels per point
  constructor(g, mask, w, h, u, o, k) {
    Object.assign(this,
        {g, mask, w, h, u, o, k, dim: o.lamp ? .2 : 1, far: depth(o) ? 1 : .62,
        body: o.color && !KINDS[o.type].glow ? hex(o.color).map(v => 40 + v * .84) : STONE,
        tint: o.color && !o.lamp && KINDS[o.type].glow ? hex(o.color) : null});
  }

  tone(t) {
    const {body, far} = this;
    return this.mask ? rgb(body.map(v => v * .62 * t * far))
        : rgb(body.map((v, i) => v * (.045 + .23 * t) * (.55 + .45 * far) + [5, 6, 13][i] * (2 - far)));
  }

  shade(a, b, side) {
    const {w, h} = this,
        q = side ? this.g.createLinearGradient(-w / 2, 0, w / 2, 0)
        : this.g.createLinearGradient(0, -h / 2, 0, h / 2);
    q.addColorStop(0, this.tone(a));
    if (side)
      q.addColorStop(.38, this.tone(b));
    q.addColorStop(1, this.tone(side ? a * .55 : b));
    return q;
  }

  fill(d, a = .5, b = a, side, rule = "evenodd") {
    this.g.fillStyle = this.shade(a, b, side);
    this.g.fill(new Path2D(d), rule);
    return this;
  }

  line(d, t = .8, k = .3) {
    this.g.strokeStyle = this.tone(t);
    this.g.lineWidth = Math.max(.6, k * this.u);
    this.g.stroke(new Path2D(d));
    return this;
  }

  dark(d, k = 1) {
    this.g.fillStyle = this.mask ? `rgba(0,0,0,${k})` : `rgba(5,6,11,${k})`;
    this.g.fill(new Path2D(d), "evenodd");
    return this;
  }

  case(d, k = 0) {
    this.g.fillStyle = this.mask ? ["#0b0c10", "#111319", "#191c25"][k] : ["#232836", "#30374a", "#4a5369"][k];
    this.g.fill(new Path2D(d));
    return this;
  }       // the metal of a lamp: dark, middle, light

  edge(d, c = "#5d6782") {
    if (this.mask)
      return this;
    this.g.strokeStyle = c;
    this.g.lineWidth = Math.max(.6, .12 * this.u);
    this.g.stroke(new Path2D(d));
    return this;
  }

  led(d, k = 1, wide = .62) {              // a strip of light along an edge
    const {g, u} = this, W = Math.max(1.1, wide * u), p = new Path2D(d);
    g.lineCap = "round";
    g.lineJoin = "round";
    if (!this.mask) {
      g.strokeStyle = this.tint ? rgb(this.tint.map(v => v * .5)) : "#262c40";
      g.lineWidth = W;
      g.stroke(p);
      return this;
    }
    k *= .55 + .45 * this.far;
    g.save();
    g.globalCompositeOperation = "lighter";
    g.strokeStyle = `rgba(255,255,255,${.09 * k})`;
    g.lineWidth = W * 7;
    g.stroke(p);
    g.lineWidth = W * 3.4;
    g.strokeStyle = `rgba(255,255,255,${.17 * k})`;
    g.stroke(p);
    g.restore();
    g.strokeStyle = `rgba(255,255,255,${.95 * k})`;
    g.lineWidth = W;
    g.stroke(p);
    return this;
  }

  // a surface that softly takes on the colour of your lamps, without shining itself
  tinge(d, k = .4) {
    if (!this.mask) return this;
    this.g.fillStyle = `rgba(255,255,255,${k})`;
    this.g.fill(new Path2D(d));
    return this;
  }

  // a surface that shines by itself: with a colour of its own it always glows a little, otherwise it waits for your lamps
  glass(d, k = 1) {
    const {g, tint, u} = this, p = new Path2D(d), blur = u * this.k;
    if (!this.mask) {
      g.fillStyle = tint ? rgb(tint.map(v => v * .62 * k)) : "#171c2c";
      if (tint) {
        g.save();
        g.shadowColor = rgb(tint);
        g.shadowBlur = 3 * blur;
        g.fill(p);
        g.restore();
      }
      g.fill(p);
      return this;
    }
    g.save();
    g.shadowColor = "#fff";
    g.shadowBlur = 2.4 * blur;
    g.fillStyle = tint ? rgb(tint.map(v => 60 + v * .5)) : `rgba(255,255,255,${.9 * k * this.dim})`;
    g.fill(p);
    g.restore();
    return this;
  }
}

// --- shapes as path texts ---------------------------------------------------------
const N = v => Math.round(v * 100) / 100, M = (x, y) => `M${N(x)} ${N(y)}`, L = (...p) => {
  let d = "";
  for (let i = 0; i < p.length; i += 2)
    d += `L${N(p[i])} ${N(p[i + 1])}`;
  return d;
};
const Q = (...p) => {
  let d = "";
  for (let i = 0; i < p.length; i += 4)
    d += `Q${N(p[i])} ${N(p[i + 1])} ${N(p[i + 2])} ${N(p[i + 3])}`;
  return d;
};
const box = (x, y, w, h) => `M${N(x)} ${N(y)}h${N(w)}v${N(h)}h${N(-w)}Z`,
    oval = (x, y, a, b = a) =>
    `M${N(x - a)} ${N(y)}a${N(a)} ${N(b)} 0 1 0 ${N(2 * a)} 0a${N(a)} ${N(b)} 0 1 0 ${N(-2 * a)} 0Z`;
const poly = p => M(p[0][0], p[0][1]) + p.slice(1).map(q => L(...q)).join("") + "Z",
    at = (a, r, x = 0, y = 0, b = r) => [x + Math.sin(a) * r, y - Math.cos(a) * b];
const round = (w, h) => {
  const r = Math.min(w / 2, h);
  return M(-w / 2, h / 2) + L(-w / 2, -h / 2 + r) + `A${N(w / 2)} ${N(r)} 0 0 1 ${N(w / 2)} ${N(-h / 2 + r)}`
      + L(w / 2, h / 2);
};          // an opening with a round top
const lancet = (w, h) => {
  const y = -h / 2 + Math.min(h * .55, w * .95);
  return M(-w / 2, h / 2) + L(-w / 2, y)
      + Q(-w * .47, -h * .5 + (y + h / 2) * .28, 0, -h / 2, w * .47, -h * .5 + (y + h / 2) * .28, w / 2, y)
      + L(w / 2, h / 2);
};       // and one with a point
const blade = (w, h, bend = 0) => M(0, h / 2)
    + `C${N(-w * .62)} ${N(h * .22)} ${N(-w * .62 + bend * w)} ${N(-h * .2)} ${N(bend * w)} ${N(-h / 2)}C${N(w * .62 + bend * w)} ${N(-h * .2)} ${N(w * .62)} ${N(h * .22)} 0 ${N(h / 2)}Z`;
// a clump of leaves: round, but with a ragged edge
const clump = (x, y, a, b, seed) => {
  const m = 22, q = times(m, i => {
    const k = (.78 + .3 * rnd(seed * 13 + i * 3)) * (i % 2 ? .8 : 1.08), z = (i + .5 * rnd(seed + i)) / m * TAU;
    return [x + Math.sin(z) * a * k, y - Math.cos(z) * b * k];
  });
  return poly(q);
};
const heart = (h, bend = 0, w = 1) => M(0, h * .46) + Q(bend * w * .2, 0, bend * w * .8, -h * .36);

// A smooth line through points in hundredths of the box, with 0 0 in the middle: for everything that is drawn by hand.
const flow = (w, h, p, close) => {
  const n = p.length / 2, P = i => {
    const j = close ? (i + n) % n : lim(i, 0, n - 1);
    return [p[2 * j] * w / 100, p[2 * j + 1] * h / 100];
  };
  let d = M(...P(0));
  for (let i = 0; i < (close ? n : n - 1); i++) {
    const [a, b, c, e] = [P(i - 1), P(i), P(i + 1), P(i + 2)];
    d += `C${N(b[0] + (c[0] - a[0]) / 6)} ${N(b[1] + (c[1] - a[1]) / 6)} ${N(c[0] - (e[0] - b[0]) / 6)} ${N(c[1] - (e[1] - b[1]) / 6)} ${N(c[0])} ${N(c[1])}`;
  }
  return d + (close ? "Z" : "");
};
const pts = (w, h, p) => poly(times(p.length / 2, i => [p[2 * i] * w / 100, p[2 * i + 1] * h / 100])),
    GOLD = [236, 186, 84], BLUE = [58, 142, 196], LEAF = [92, 156, 84];
const dyed = (p, c, f) => {
  const was = p.body;
  p.body = c.map(v => 40 + v * .84);
  f();
  p.body = was;
};      // a detail in a colour of its own
const bricks = (p, x, y, w, h, seed = 0) => {
  const r = Math.max(1, Math.round(h / (2.6 * p.u)));
  let d = "";
  for (let j = 1; j < r; j++)
    for (let i = 0; i < w / p.u / 3.4; i++)
      if (rnd(i * 3 + j * 17 + seed) > .5) {
        const a = x + rnd(i + j * 7 + seed) * Math.max(0, w - 2 * p.u), b = y + h * j / r;
        d += M(a, b) + L(a + Math.min(w, (1 + rnd(i + j)) * p.u), b);
      }
  if (d)
    p.line(d, .26, .16);
};
// The great faces. out: the outline; soft: shadows with how dark; line: closed eyes, nose and mouth; gold: seams of gold; torn: holes; top: a part in another colour.
const FACES = [
  {
    out: [39, -50, 30, -40, 15, -33, -4, -21, -21, -8, -31, 2, -36, 10, -35, 15, -30, 18, -36, 21, -45, 25, -41, 29,
        -48, 33, -50, 38, -44, 45, -28, 50, -10, 49, 7, 42, 23, 28, 34, 13, 40, -2, 41, -20, 47, -32, 43, -43],
        soft: [[.3, 10, -22, 38, -26, 39, 0, 30, 18, 12, 38, -6, 46, 8, 24, 20, 6, 22, -10],
        [.34, -7, -9, 8, -13, 24, -10, 10, -2, -2, -4], [.26, -20, 0, -10, 6, -9, 16, -20, 19, -13, 12],
        [.24, -36, 32, -20, 33, -4, 31, -16, 38, -32, 38]],
    line: [[-6, -7, 2, -3, 12, -3, 23, -9], [-31, 18, -24, 16, -18, 19, -12, 15], [-43, 29, -28, 28, -14, 30, 0, 28],
        [-10, -15, 4, -19, 22, -16]],
        gold: [[31, -36, 24, -26, 29, -16, 22, -9, 30, 2, 20, 10], [-2, -20, 6, -12, 0, -4],
        [-29, 1, -12, 3, 4, 0, 16, 6, 30, 2], [-14, 30, -8, 38, -14, 49], [-8, 38, 8, 34, 18, 22, 14, 12],
        [-44, 36, -30, 42, -8, 39]],
        torn: [[18, 14, 26, 10, 32, 16, 26, 24, 18, 22]],
        shine: [[-31, 4, -24, -4, -20, 6, -26, 15, -32, 14], [-4, 6, 10, 4, 14, 14, 2, 22, -8, 14],
        [6, -26, 24, -36, 30, -28, 16, -22], [-38, 38, -24, 40, -26, 46, -38, 44],
        [-38, 25, -28, 24, -30, 27, -38, 28]]
  },
  {
    out: [-37, -36, -30, -44, -20, -40, -15, -47, -8, -36, 2, -40, 14, -50, 21, -40, 34, -50, 38, -38, 44, -26, 46,
        -8, 40, 6, 41, 24, 40, 50, 15, 50, 14, 24, 2, 30, -27, 32, -40, 20, -48, 4, -49, -14, -45, -28],
        soft: [[.4, 12, 0, 22, 8, 20, 30, 30, 50, 15, 50, 13, 20], [.34, 16, -16, 40, -16, 40, -9, 22, -8],
        [.5, -40, 12, -20, 22, 6, 20, 2, 30, -27, 32, -40, 20], [.24, 6, -38, 16, -30, 10, -14, 4, -20]],
    line: [[-38, -28, -40, -8, -36, 10], [-26, -34, -29, -10, -25, 14], [-13, -34, -16, -8, -11, 14],
        [0, -30, -3, -8, 2, 10], [10, -26, 9, -6, 12, 6], [18, -12, 28, -8, 40, -13], [18, -20, 30, -23, 42, -19],
        [28, 6, 27, 24, 31, 46]],
        gold: [], torn: [],
        shine: [[-34, -26, -30, -26, -33, 6, -38, 4], [-21, -34, -18, -34, -20, 8, -25, 8],
        [-8, -32, -4, -30, -6, 4, -10, 4], [4, -28, 8, -26, 6, 2, 2, 0], [16, -36, 34, -40, 40, -28, 20, -26],
        [18, 2, 26, 4, 24, 20, 18, 16]]
  },
  {
    out: [-49, -14, -43, -15, -34, -9, -40, -20, -36, -27, -24, -22, -10, -30, 8, -33, 26, -28, 30, -28, 33, -20, 30,
        -12, 39, -17, 41, -8, 35, 7, 26, 12, 24, 24, 16, 34, 5, 47, -5, 50, -18, 40, -25, 32, -28, 20, -25, 8, -34,
        5, -44, -1],
        soft: [[.32, -26, -12, -8, -14, -4, -6, -14, -2, -24, -5], [.32, 8, -14, 22, -13, 20, -5, 10, -4],
        [.3, 3, -10, 8, 8, 6, 17, 0, 14], [.36, -24, 22, 0, 20, 22, 23, 12, 36, 2, 48, -8, 47, -18, 38]],
    line: [[-22, -8, -14, -5, -6, -8], [9, -8, 15, -5, 22, -8], [-7, 11, -2, 16, 4, 16, 9, 11],
        [-15, 28, -4, 26, 2, 28, 16, 27], [-24, -15, -14, -18, -5, -15], [8, -16, 16, -18, 24, -15],
        [-30, 6, -20, 10, -22, 20], [-36, -20, -26, -14, -30, -6]],
        gold: [], torn: [],
        shine: [[-2, -12, 2, -12, 4, 9, -2, 9], [-22, -1, -10, 0, -12, 10, -22, 8], [12, -1, 24, -1, 20, 9, 11, 9],
        [-10, 38, 2, 37, 0, 44, -8, 44], [-22, -20, 16, -26, 16, -19, -18, -15], [-46, -10, -36, -6, -38, 2, -44, 0]]
  },
  {
    out: [-42, -36, -14, -49, 20, -46, 36, -28, 45, -12, 42, -1, 46, 7, 36, 26, 18, 42, -4, 50, -18, 46, -26, 25,
        -44, 10, -50, -14],
        soft: [[.3, -44, -26, -28, -10, -24, 20, -10, 44, -20, 44, -30, 22, -46, 8],
        [.26, -30, -24, -8, -24, -10, -16, -26, -16], [.26, 16, -24, 36, -26, 34, -18, 18, -17]],
    line: [[-30, -20, -18, -16, -6, -20], [18, -20, 26, -17, 36, -21], [6, -20, 14, 0, 4, 4, -4, 1],
        [-14, 12, 4, 9, 22, 11], [-10, 18, 6, 20, 18, 16], [-32, -28, -18, -32, -4, -28],
        [16, -28, 28, -32, 36, -28]],
        gold: [[-46, 8, -30, 4, -20, 12, -8, 6], [30, 24, 20, 14, 30, 4]], torn: [],
        shine: [[10, -18, 14, -18, 14, 2, 8, 2], [-28, -10, -12, -8, -14, 6, -28, 4],
        [24, -10, 34, -10, 30, 4, 22, 2], [-6, 24, 12, 24, 8, 34, -4, 34], [-20, -38, 10, -42, 10, -32, -18, -30]],
        top: [GOLD, -46, -36, -14, -49, 20, -46, 38, -28, 30, -22, 12, -28, 2, -10, -14, -6, -24, 6, -40, 6, -50, -14]
  },
  {
      out: [-22, -36, 2, -50, 30, -40, 44, -14, 47, 8, 30, 26, 0, 38, -30, 48, -42, 40, -42, 28, -48, 20, -40, 14,
      -46, 4, -36, -6, -34, -22],
      soft: [[.34, 14, -40, 34, -30, 46, 4, 28, 26, 4, 36, 18, 10, 22, -14],
      [.32, -28, -14, -6, -18, 0, -10, -16, -6], [.4, -30, 30, 0, 26, 10, 32, -28, 46]],
      line: [[-28, -11, -16, -8, -2, -13], [-46, 4, -36, 8, -28, 4], [-42, 20, -28, 18, -8, 18],
      [-28, -20, -14, -24, 2, -21], [10, -30, 20, -10, 12, 10]],
      gold: [], torn: [[8, -40, 22, -36, 14, -24, 4, -30]],
      shine: [[-34, -8, -28, -6, -28, 4, -42, 6], [-22, -2, -4, 0, -6, 12, -22, 14],
      [-20, -34, 0, -40, -4, -30, -20, -28], [-34, 32, -16, 30, -18, 38, -36, 40]]}];

// A length of box truss, seen a little from below: the front frame with thick round tubes, the frame behind it a bit higher and smaller, the braces
// that run up and down between the tubes, a rung at the end of every piece, and couplers with bolts where two pieces meet.
const boom = (p, w, h) => {
  const z = Math.max(.8, h * .13), y = h / 2 - z / 2, up = h * .17, m = Math.max(1, Math.round(w / h / 7)),
      l = w / m, u = p.u, {g} = p;
  g.lineCap = "round";
  const tube = (x0, x1, v, d, t) => {
    p.fill(box(x0, v - d / 2, x1 - x0, d), t * .62, t * .3);
    p.fill(box(x0, v - d * .32, x1 - x0, d * .3), t * 1.2);
  };
  const braces = (x0, x1, a, b, d, t) => {
    const n = Math.max(1, Math.round((x1 - x0) / (b - a) / 1.05)), c = (x1 - x0) / n;
    let k = "";
    for (let i = 0; i < n; i++)
      k += i % 2 ? M(x0 + c * i, b) + L(x0 + c * (i + 1), a) : M(x0 + c * i, a) + L(x0 + c * (i + 1), b);
    p.line(k, t * .5, d * 1.5 / u);
    p.line(k, t, d / u);
    let r = "";
    for (let i = 1; i < n; i++)
      r += M(x0 + c * i, a) + L(x0 + c * i, b);
    p.line(r, t * .7, d * .8 / u);
  };
  dyed(p, [196, 203, 220], () => {
    for (let j = 0; j < m; j++)
      // the frame behind
      braces(-w / 2 + l * j + z, -w / 2 + l * (j + 1) - z, -y - up + z * .3, y - up - z * .3, h * .035, .26);
    tube(-w / 2, w / 2, -y - up * .8, z * .62, .42);
    tube(-w / 2, w / 2, y - up, z * .62, .36);
    let c = "";
    for (let j = 0; j < m; j++) {
      const n = Math.max(1, Math.round((l - 2 * z) / (2 * y) / 1.05));
      for (let i = 0; i <= n; i++) {
        const x = -w / 2 + l * j + z + (l - 2 * z) * i / n;
        c += M(x, y) + L(x + h * .06, y - up);
      }
    }
    p.line(c, .34, h * .035 / u);                   // and what joins the two
    for (let j = 0; j < m; j++) braces(-w / 2 + l * j + z, -w / 2 + l * (j + 1) - z, -y, y, h * .06, .82);
    for (const s of [-1, 1]) tube(-w / 2, w / 2, s * y, z, 1);
    for (let j = 0; j <= m; j++) {
      const x = Math.max(-w / 2 + z * .5, Math.min(w / 2 - z * .5, -w / 2 + l * j));
      p.fill(box(x - z * .34, -y, z * .68, 2 * y), .8, .4);
      for (const s of [-1, 1]) {
        p.fill(box(x - z * 1.15, s * y - z * .68, z * 2.3, z * 1.36), .95, .45);
        if (z * p.k > 2.5) {
          p.dark(box(x - z * .07, s * y - z * .68, z * .14, z * 1.36), .75);
          for (const q of [-.62, .62])
            p.dark(oval(x + q * z, s * y, z * .17), .7);
        }
      }
    }
  });
};

// Every kind of part: name, group, size it starts with, how it draws, and what it may do. rigid keeps its shape on a narrow screen; pivot says
// where it is fixed when it moves; count is [lowest, normal, highest] for parts with a number of something; glow: it gives light, so it can stand for a lamp.
const kind = (name, group, w, h, draw, more = {}) => ({name, group, w, h, draw, ...more});
export const KINDS = {
  // the background
  sky: kind("Night sky", "back", 1, .7, (p, w, h, n) => {
    const {g, mask} = p, c = p.o.color ? hex(p.o.color) : [52, 44, 104],
        q = g.createLinearGradient(0, -h / 2, 0, h / 2);
    if (mask) {
      q.addColorStop(0, "#000");
      q.addColorStop(.55, rgb(c.map(v => 6 + v * .05)));
      q.addColorStop(1, rgb(c.map(v => 22 + v * .2)));
    } else {
      q.addColorStop(0, "#05060d");
      q.addColorStop(.5, rgb(c.map(v => 5 + v * .16)));
      q.addColorStop(1, rgb(c.map(v => 8 + v * .42)));
    }
    g.fillStyle = q;
    g.fillRect(-w / 2, -h / 2, w, h);
    if (mask) return;
    for (let i = 0; i < n * 10; i++) {
      const z = rnd(i * 5 + 1), y = rnd(i * 3 + 2) ** 1.5;
      g.fillStyle = `rgba(214,224,255,${(.75 * z * z * (1 - y) + .06).toFixed(3)})`;
      g.beginPath();
      g.arc((rnd(i * 7 + 3) - .5) * w, (y - .5) * h, (.12 + .16 * z ** 4) * p.u + .25, 0, 7);
      g.fill();
    }
  }, {wide: true, count: [0, 12, 30]}),
  hills: kind("Hills", "back", 1, .2, (p, w, h, n) => {
    for (let j = 0; j < n; j++) {
      let d = M(-w / 2, h / 2);
      for (let i = 0; i <= 60; i++) {
        const x = i / 60, y = .5 + .5 * Math.sin(x * (5 + j * 2.3) + j * 2.1 + 1) * (.6 + .4 * Math.sin(x * 13 + j));
        d += L((x - .5) * w, h * (-.5 + j / n * .72 + .28 * y));
      }
      p.fill(d + L(w / 2, h / 2) + "Z", .3 - .16 * j / n, .06);
    }
  }, {wide: true, count: [1, 2, 4]}),
  woods: kind("Edge of the forest", "back", 1, .3, (p, w, h, n) => {
    for (const j of [0, 1, 2]) {
      let d = "";
      const m = n * 3;
      for (let i = 0; i <= m; i++) {
        const x = (i / m + (rnd(i * 3 + j * 50) - .5) * .8 / m - .5) * w,
            k = h * (.5 + .5 * rnd(i * 7 + j * 31)) * (1 - j * .17), a = k * (.13 + .05 * rnd(i + j)), b = h / 2;
        d += M(x, b - k);
        for (let q = 1; q < 6; q++)
          d += L(x + a * q / 5 * 1.15, b - k + k * q / 5.4, x + a * q / 5 * .62, b - k + k * q / 5.4);
        d += L(x + a * .5, b, x - a * .5, b);
        for (let q = 5; q; q--)
          d += L(x - a * q / 5 * .62, b - k + k * q / 5.4, x - a * q / 5 * 1.15, b - k + k * q / 5.4);
        d += "Z";
      }
      p.g.fillStyle = p.shade(.34 - .13 * j, .1 - .04 * j);
      p.g.fill(new Path2D(d));
    }
  }, {wide: true, count: [3, 12, 30]}),
  curtain: kind("Curtain", "back", 1, .62, (p, w, h, n) => {
    const {g} = p, m = Math.max(2, Math.round(w / p.u / 1.1));
    for (let i = 0; i < m; i++) {
      const x = i / m,
          v = lim(.5 + .34 * Math.sin(x * n * TAU + .9 * Math.sin(x * 17)) + .16 * Math.sin(x * n * 2.3 * TAU + 1.3));
      g.fillStyle = p.shade(.1 + .5 * v, .28 + .72 * v);
      g.fillRect((x - .5) * w, -h / 2, w / m + .7, h);
    }
    const q = g.createLinearGradient(0, h * .3, 0, h / 2);
    q.addColorStop(0, "#0000");
    q.addColorStop(1, "#000a");
    g.fillStyle = q;
    g.fillRect(-w / 2, h * .3, w, h * .2);
  }, {wide: true, count: [4, 22, 60]}),
  drape: kind("Draped cloth", "back", .8, .1, (p, w, h, n) => {
    const b = w / n;
    for (let i = 0; i < n; i++) {
      const x = -w / 2 + i * b;
      for (const [y, a] of [[.5, .3], [.28, .5], [.04, .72], [-.2, .9]])
        p.fill(M(x, -h / 2) + Q(x + b / 2, h * y * 1.55, x + b, -h / 2) + "Z", a * .7, a);
      p.led(M(x, -h / 2) + Q(x + b / 2, h * .775, x + b, -h / 2), .5, .4);
    }
    for (let i = 0; i <= n; i++) {
      const x = -w / 2 + i * b;
      p.fill(M(x - b * .06, -h / 2) + L(x + b * .06, -h / 2, x + b * .09, h * .38, x - b * .09, h * .38) + "Z", .95,
          .5);
    }
  }, {wide: true, count: [1, 7, 20]}),

  // buildings
  arch: kind("Round arch", "build", .3, .5, (p, w, h, n) => {
    const t = Math.min(w * .13, h * .16), o = round(w, h),
        i = round(w - 2 * t, h - t).replace(/M(\S+) (\S+)/, "M$1 $2"), low = k => {
      p.g.save();
      p.g.translate(0, k);
    };
    p.fill(o + "Z", .75, .4);
    low(t / 2);
    p.dark(i + "Z", depth(p.o) ? 1 : .9);
    p.g.restore();
    const k = 9;
    for (let j = 0; j <= k; j++) {
      const a = (j / k - .5) * Math.PI, r = Math.min(w / 2, h), y = -h / 2 + r;
      p.line(M(...at(a, w / 2, 0, y, r)) + L(...at(a, w / 2 - t, 0, y, r - t)), .15, .25);
    }
    p.led(o);
    if (n > 1) {
      low(t / 2);
      p.led(i, .9);
      p.g.restore();
    }
    if (n > 2) {
      p.g.save();
      p.g.scale(1 - t / w, 1);
      p.g.translate(0, t / 4);
      p.led(round(w, h - t / 2), .45, .4);
      p.g.restore();
    }
  }, {count: [1, 2, 3], base: true}),
  gothic: kind("Pointed arch", "build", .22, .55, (p, w, h, n) => {
    const t = w * .13, o = lancet(w, h);
    p.fill(o + "Z", .8, .38);
    p.g.save();
    p.g.translate(0, t * .75);
    p.dark(lancet(w - 2 * t, h - t * 1.5) + "Z");
    if (n > 1)
      p.led(lancet(w - 2 * t, h - t * 1.5), .85);
    p.g.restore();
    p.led(o);
    if (n > 2) {
      p.g.save();
      p.g.translate(0, t * .4);
      p.led(lancet(w - t, h - t * .8), .4, .4);
      p.g.restore();
    }
    for (const x of [-1, 1])
      p.fill(box(x > 0 ? w / 2 - t * 1.25 : -w / 2 - t * .25, h * .1, t * 1.5, t * .5), .95);
  }, {count: [1, 2, 3], base: true}),
  tower: kind("Tower", "build", .1, .6, (p, w, h, n) => {
    const y = -h * .5 + Math.min(h * .36, w * 2.3), b = w * .36, a = w * .3;
    p.fill(M(-a, y) + L(a, y, b, h / 2, -b, h / 2) + "Z", .34, .8, true);
    for (let i = 0; i < 9; i++) {
      const v = y + (h / 2 - y) * (i + .5) / 9;
      p.line(M(-b * .96, v) + L(b * .96, v), .2, .18);
    }
    for (let i = 0; i < n; i++) {
      const v = y + (h / 2 - y) * (.2 + i / n * .72), q = w * .075;
      p.glass(M(-q, v + q * 3) + L(-q, v) + Q(-q, -q * 1.6 + v, 0, v - q * 2, q, -q * 1.6 + v, q, v)
          + L(q, v + q * 3) + "Z",
          .8);
    }
    p.fill(M(-w * .4, y)
        + L(-w * .33, y - w * .09, w * .33, y - w * .09, w * .4, y, w * .33, y + w * .1, -w * .33, y + w * .1) + "Z",
        .95, .5);
    const r = M(-w / 2, y - w * .06)
        + Q(-w * .14, y - w * .28, 0, -h / 2 + w * .1, w * .14, y - w * .28, w / 2, y - w * .06) + "Z";
    p.fill(r, .2, .75, true);
    p.line(M(-w * .22, y - w * .1) + Q(-w * .06, y - w * .5, 0, -h / 2 + w * .1) + M(w * .22, y - w * .1)
        + Q(w * .06, y - w * .5, 0, -h / 2 + w * .1),
        .1, .25);
    p.led(M(-w / 2, y - w * .06)
        + Q(-w * .14, y - w * .28, 0, -h / 2 + w * .1, w * .14, y - w * .28, w / 2, y - w * .06));
    p.led(M(-w * .37, y) + L(w * .37, y), .8);
    p.glass(oval(0, -h / 2 + w * .06, w * .055), 1);
  }, {count: [0, 3, 8], base: true}),
  column: kind("Column", "build", .05, .5, (p, w, h) => {
    const c = w * .34, t = Math.min(w * .5, h * .12);
    p.fill(box(-c, -h / 2 + t, 2 * c, h - 2 * t), .3, .85, true);
    for (const x of [-.55, -.2, .15, .5])
      p.line(M(c * x, -h / 2 + t) + L(c * x, h / 2 - t), .12, .3);
    for (const s of [-1, 1]) {
      const y = s * h / 2;
      p.fill(
          poly([[-w / 2, y], [w / 2, y], [w / 2, y - s * t * .35], [c * 1.1, y - s * t], [-c * 1.1, y - s * t],
          [-w / 2, y - s * t * .35]]),
          .95, .6);
    }
    p.led(M(-c, -h / 2 + t) + L(-c, h / 2 - t), .7, .45).led(M(c, -h / 2 + t) + L(c, h / 2 - t), .7, .45);
  }, {base: true}),
  castle: kind("Castle wall", "build", .3, .3, (p, w, h, n) => {
    const b = w / (2 * n + 1), t = Math.min(b * .9, h * .2);
    let e = M(-w / 2, -h / 2);
    for (let i = 0; i < 2 * n + 1; i++) {
      const x = -w / 2 + b * i, y = i % 2 ? -h / 2 + t : -h / 2;
      e += L(x, y, x + b, y);
    }
    p.fill(e + L(w / 2, h / 2, -w / 2, h / 2) + "Z", .7, .26);
    const r = Math.max(3, Math.round((h - t) / (3.2 * p.u)));
    for (let j = 1; j < r; j++) {
      const y = -h / 2 + t + (h - t) * j / r;
      for (let i = 0; i < w / p.u / 5; i++)
        if (rnd(i * 3 + j * 17) > .45) {
          const x = (rnd(i + j * 7) - .5) * (w - 2.6 * p.u);
          if (Math.abs(x + 1.2 * p.u) > w / 2 - 1.4 * p.u)
            continue;
          p.line(M(x, y) + L(x + 2.4 * p.u, y), .2, .2);
        }
    }
    p.led(e.replace(/^M\S+ \S+L/, "M"), .9);
  }, {count: [1, 5, 20], base: true}),
  vault: kind("Deep arch", "build", .1, .4, (p, w, h, n) => {
    const t = w * .15, r = Math.min(w / 2, h), i = round(w - 2 * t, h - t), {g} = p;
    p.fill(round(w, h) + "Z", .95, .55);
    bricks(p, -w / 2, -h / 2 + r, t, h - r);
    bricks(p, w / 2 - t, -h / 2 + r, t, h - r, 9);
    g.save();
    g.translate(0, t / 2);
    p.dark(i + "Z");
    g.clip(new Path2D(i + "Z"));
    dyed(p, [128, 62, 74], () => {
      p.fill(round(w - 2 * t, h - t) + "Z", .42, .3);
      g.save();
      g.translate(0, r * .3);
      p.fill(round(w - 3.6 * t, h) + "Z", .12, .3);
      g.restore();
      for (let j = 0; j < n; j++) {
        const y = h * (-.08 + .5 * j / n);
        let d = M(-w / 2, h / 2);
        for (let q = 0; q <= 12; q++)
          d += L((q / 12 - .5) * w, y + h * .05 * Math.sin(q * .62 + j * 2.4 + w) + h * .02 * Math.sin(q * 1.7 + j));
        p.fill(d + L(w / 2, h / 2) + "Z", 1.1 + .12 * j, .42);
        for (const z of [.03, .06])
          p.line(M(-w / 2, y + h * z) + Q(-w * .1, y + h * (z + .05 * Math.sin(j)), w / 2, y + h * (z + .03)), .3,
              .22);
      }
    });
    g.restore();
    for (let j = 0; j <= 14; j++) {
      const a = (j / 14 - .5) * Math.PI, y = -h / 2 + r;
      p.line(M(...at(a, w / 2, 0, y, r)) + L(...at(a, w / 2 - t, 0, y, r - t)), .3, .2);
    }
    p.led(round(w - t * .3, h - t * .15), .7, .4);
    g.save();
    g.translate(0, t / 2);
    p.led(i, .5, .32);
    g.restore();
    const m = Math.floor((h - r) / (6.5 * p.u));
    for (const x of [-1, 1])
      for (let j = 0; j < m; j++) {
        const y = -h / 2 + r + (h - r) * (j + .5) / m, X = x * (w / 2 - t / 2), a = .55 * p.u;
        p.dark(box(X - a, y - a, 2 * a, 2.6 * a), .9);
        p.led(M(X, y + a * .3) + "h.01", 1, .7);
      }
  }, {count: [0, 3, 6], base: true}),
  // a wide gate in the rock with daylight at the far end; podium.js lets people walk through it
  passage: kind("Walkway with people", "build", .11, .1, (p, w, h) => {
    const o = KINDS.passage.walk(w, h), {g} = p;
    p.fill(round(w, h) + "Z", .95, .55);
    g.save();
    g.clip(new Path2D(o));
    p.dark(o);
    dyed(p, [150, 118, 92], () => {
      p.fill(box(-w / 2, -h / 2, w, h), .26, .5);
      for (let i = 1; i < 5; i++) {
        const k = 1 - i * .17;
        g.save();
        g.translate(0, h * .5 * (1 - k) * .55);
        p.line(round(w * .86 * k, h * .88 * k), .7 - .1 * i, .28);
        g.restore();
      }
      p.fill(poly([[-w / 2, h / 2], [-w * .13, h * .2], [w * .13, h * .2], [w / 2, h / 2]]), .5, .95);
    });
    dyed(p, [255, 206, 140], () => {
      g.save();
      g.translate(0, h * .06);
      p.fill(round(w * .24, h * .3) + "Z", .9, 1.1);
      g.restore();
      for (const s of [-1, 1])
        for (let i = 0; i < 4; i++)
          p.led(M(s * w * (.4 - i * .075), -h * (.12 - i * .035)) + "h.01", 1, 1.1 - .2 * i);
    });
    g.restore();
    p.led(o, .55, .34);
    bricks(p, -w / 2, 0, w * .07, h / 2);
    bricks(p, w * .43, 0, w * .07, h / 2, 5);
  }, {
    base: true, walk: (w, h) => {
      const k = h * .06;
      return M(-w * .43, h / 2) + L(-w * .43, -h / 2 + Math.min(w * .43, h * .5) + k)
          + `A${N(w * .43)} ${N(Math.min(w * .43, h * .5))} 0 0 1 ${N(w * .43)} ${N(-h / 2 + Math.min(w * .43, h * .5) + k)}`
          + L(w * .43, h / 2) + "Z";
    }
  }),
  terrace: kind("Stone wall with arches", "build", .16, .14, (p, w, h, n) => {
    p.fill(box(-w / 2, -h / 2, w, h), .82, .42);
    bricks(p, -w / 2, -h / 2, w, h, w);
    p.fill(box(-w / 2 - p.u * .4, -h / 2, w + p.u * .8, Math.min(h * .12, 1.6 * p.u)), 1, .8);
    const b = w / Math.max(1, n);
    for (let i = 0; i < n; i++) {
      const a = Math.min(b * .62, h * .7), k = h * .68, {g} = p;
      g.save();
      g.translate(-w / 2 + b * (i + .5), h / 2 - k / 2);
      p.fill(round(a * 1.24, k * 1.1) + "Z", 1, .6);
      p.dark(round(a, k) + "Z", .82);
      dyed(p, [128, 62, 74],
          () => p.fill(M(-a / 2, k / 2) + L(-a / 2, k * .2) + Q(0, 0, a / 2, k * .26) + L(a / 2, k / 2) + "Z", .5,
          .2));
      p.led(round(a, k), .45, .3);
      g.restore();
    }
    p.led(M(-w / 2, -h / 2) + L(w / 2, -h / 2), .5, .34);
  }, {count: [0, 2, 12], base: true}),
  flight: kind("Climbing stairs", "build", .1, .16, (p, w, h, n) => {
    let d = M(-w / 2, h / 2);
    for (let i = 0; i < n; i++)
      d += L(-w / 2 + w * i / n, h / 2 - h * (i + 1) / n, -w / 2 + w * (i + 1) / n, h / 2 - h * (i + 1) / n);
    const top = d;
    d += L(w / 2, -h / 2 + h * .34, -w / 2 + w * .3, h / 2) + "Z";
    p.fill(d, .95, .5);
    p.line(top.replace(/^M\S+ \S+L/, "M"), .3, .2);
    p.fill(M(-w / 2 + w * .3, h / 2) + L(w / 2, -h / 2 + h * .34, w / 2, h / 2) + "Z", .5, .3);
    bricks(p, w * .05, 0, w * .42, h * .48, h);
    p.led(M(-w / 2, h / 2 - h / n) + L(w / 2 - w / n, -h / 2), .4, .3);
  }, {count: [4, 10, 24], base: true}),
  minaret: kind("Tower with a blue dome", "build", .04, .22, (p, w, h, n) => {
    const k = Math.min(h * .42, w * .62), y = -h / 2 + k + h * .04, a = w * .42;
    p.fill(box(-a, y, 2 * a, h / 2 - y), 1, .5);
    p.fill(box(a * .3, y, a * .7, h / 2 - y), .42, .26);
    bricks(p, -a, y, 2 * a, h / 2 - y, w);
    p.fill(box(-w / 2, y, w, Math.max(1, k * .14)), 1, .8).fill(box(-w * .47, y + k * .36, w * .94, k * .1), 1, .7);
    const e = Math.max(2, Math.round(w / p.u / 1.6));
    for (let i = 0; i < e; i++) {
      const x = -a + 2 * a * (i + .5) / e;
      p.dark(box(x - a / e * .5, y + k * .16, a / e, k * .19), .8);
    }
    const d = M(-w * .46, y)
        + `C${N(-w * .5)} ${N(y - k * .62)} ${N(-w * .14)} ${N(y - k * .84)} 0 ${N(y - k)}C${N(w * .14)} ${N(y - k * .84)} ${N(w * .5)} ${N(y - k * .62)} ${N(w * .46)} ${N(y)}`;
    dyed(p, BLUE, () => p.fill(d + "Z", 1, .6, true));
    dyed(p, GOLD, () => {
      for (const x of [-.55, 0, .55])
        p.line(M(w * .46 * x, y)
            + `C${N(w * .5 * x)} ${N(y - k * .62)} ${N(w * .14 * x)} ${N(y - k * .84)} 0 ${N(y - k)}`,
            .9, .2);
      p.line(M(0, y - k) + L(0, y - k - h * .04), 1, .4);
      p.fill(oval(0, y - k - h * .02, w * .04), 1);
    });
    p.led(d, .55, .32);
    for (let i = 0; i < n; i++) {
      const v = y + k * .7 + (h / 2 - y - k * .8) * (i + .35) / Math.max(1, n),
          q = Math.min(w * .1, (h / 2 - y) * .1);
      p.g.save();
      p.g.translate(0, v);
      p.fill(round(q * 2.8, q * 4.6) + "Z", 1, .8);
      p.glass(round(q * 1.8, q * 3.8) + "Z", .7);
      p.g.restore();
    }
  }, {count: [0, 1, 6], base: true}),
  kiosk: kind("Pavilion", "build", .05, .1, (p, w, h, n) => {
    const y = -h * .08;
    p.dark(box(-w * .36, y, w * .72, h * .4), .6);
    for (let i = 0; i < n; i++) {
      const x = -w * .38 + w * .76 * i / (n - 1);
      p.fill(box(x - w * .03, y, w * .06, h * .42), 1, .6);
    }
    p.fill(box(-w * .46, h * .3, w * .92, h * .2), 1, .5).fill(box(-w / 2, h * .27, w, h * .05), 1).fill(
        box(-w * .45, y - h * .05, w * .9, h * .08),
        1, .8);
    const d = M(-w * .44, y - h * .04)
        + `C${N(-w * .42)} ${N(-h * .36)} ${N(-w * .14)} ${N(-h * .4)} 0 ${N(-h * .46)}C${N(w * .14)} ${N(-h * .4)} ${N(w * .42)} ${N(-h * .36)} ${N(w * .44)} ${N(y - h * .04)}`;
    dyed(p, BLUE, () => p.fill(d + "Z", 1, .6, true));
    dyed(p, GOLD,
        () =>
        p.line(M(-w * .2, y - h * .04) + Q(-w * .16, -h * .34, 0, -h * .46) + M(w * .2, y - h * .04)
        + Q(w * .16, -h * .34, 0, -h * .46) + M(0, y - h * .04) + L(0, -h / 2),
        .95, .24));
    p.led(d, .6, .34);
    for (let i = 0; i < n; i++)
      p.line(M(-w * .42 + w * .84 * i / (n - 1), h * .34) + `v${N(h * .13)}`, .3, .25);
  }, {count: [3, 5, 9], base: true}),
  canopy: kind("Round stage roof", "build", .17, .12, (p, w, h) => {
    const o = M(-w / 2, h / 2) + `A${N(w / 2)} ${N(h)} 0 0 1 ${N(w / 2)} ${N(h / 2)}`, k = .9,
        i = M(-w / 2 * k, h / 2) + `A${N(w / 2 * k)} ${N(h * k)} 0 0 1 ${N(w / 2 * k)} ${N(h / 2)}`;
    p.dark(o + "Z", .7);
    dyed(p, BLUE, () => p.fill(box(-w * .3, -h * .12, w * .6, h * .3), .5, .3));
    p.fill(o + "Z" + i + "Z", .7, .5);
    let d = "";
    for (let j = 0; j < 26; j++) {
      const a = (j / 26 - .5) * Math.PI, b = ((j + 1) / 26 - .5) * Math.PI, q = j % 2;
      d += M(...at(a, w / 2 * (q ? 1 : k), 0, h / 2, h * (q ? 1 : k)))
          + L(...at(b, w / 2 * (q ? k : 1), 0, h / 2, h * (q ? k : 1)));
    }
    p.line(o + i, 1, .3).line(d, .85, .2);
    p.led(i, .9, .45);
    for (let j = 1; j < 8; j++) {
      const [x, y] = at((j / 8 - .5) * Math.PI, w / 2 * .84, 0, h / 2, h * .84);
      p.led(M(x, y) + "h.01", 1, 1);
    }
  }, {base: true}),
  face: kind("Great face", "build", .106, .3, (p, w, h, n) => {
    const F = FACES[n - 1], {g} = p, o = flow(w, h, F.out, true);
    p.fill(o, 1.25, .8, true);
    g.save();
    g.clip(new Path2D(o));
    if (F.top)
      dyed(p, F.top[0], () => p.fill(flow(w, h, F.top.slice(1), true), 1, .7));
    if (!p.mask)
      g.filter = `blur(${(p.u * p.k * .5).toFixed(1)}px)`;
    else g.filter = `blur(${(p.u * p.k * .8).toFixed(1)}px)`;
    for (const [k, ...q] of F.soft)
      p.dark(flow(w, h, q, true), Math.min(.9, k * 1.45));
    g.globalCompositeOperation = "lighter";
    for (const q of F.shine) {
      g.fillStyle = p.mask ? "rgba(255,255,255,.34)" : "rgba(255,255,255,.07)";
      g.fill(new Path2D(flow(w, h, q, true)));
    }
    g.globalCompositeOperation = "source-over";
    g.strokeStyle = p.mask ? "rgba(0,0,0,.5)" : "rgba(5,5,10,.45)";
    g.lineWidth = Math.min(w, h) * .09;
    g.stroke(new Path2D(o));
    g.filter = "none";
    g.restore();
    for (const q of F.torn) {
      p.dark(pts(w, h, q), .85);
    }
    g.lineCap = "round";
    g.strokeStyle = p.mask ? "rgba(0,0,0,.72)" : "rgba(5,5,10,.8)";
    for (const q of F.line) {
      g.lineWidth = Math.max(.6, .3 * p.u);
      g.stroke(new Path2D(flow(w, h, q)));
    }
    dyed(p, GOLD, () => {
      for (const q of F.gold)
        p.line(flow(w, h, q), 1, .42);
      for (const q of F.torn)
        p.line(pts(w, h, q), 1, .5);
    });
    p.led(o, .5, .34);
    for (const q of F.gold)
      p.led(flow(w, h, q), .3, .22);
  }, {count: [1, 1, 5]}),
  statue: kind("Statue with a heart", "build", .034, .16, (p, w, h) => {
    p.fill(box(-w * .3, h * .44, w * .6, h * .06), .9, .6);
    p.fill(flow(w, h,
        [-10, -32, -14, -40, -8, -49, 8, -49, 14, -40, 10, -32, 36, -27, 48, -12, 44, 2, 22, 4, 24, 20, 17, 46, 3,
        46, 0, 24, -3, 46, -17, 46, -24, 20, -22, 4, -44, 2, -48, -12, -36, -27],
        true),
        1, .6, true);
    p.line(M(-w * .3, -h * .14) + L(-w * .24, 0) + M(w * .3, -h * .14) + L(w * .24, 0) + M(0, h * .1)
        + L(0, h * .44),
        .3, .3);
    const d = M(0, h * .02)
        + `C${N(-w * .34)} ${N(-h * .07)} ${N(-w * .2)} ${N(-h * .17)} 0 ${N(-h * .11)}C${N(w * .2)} ${N(-h * .17)} ${N(w * .34)} ${N(-h * .07)} 0 ${N(h * .02)}Z`;
    dyed(p, GOLD, () => p.fill(d, 1));
    p.glass(d, .8);
  }, {base: true}),
  dome: kind("Dome", "build", .18, .36, (p, w, h, n) => {
    const y = h * .16,
        d = M(-w * .36, y)
        + `C${N(-w * .72)} ${N(-h * .02)} ${N(-w * .2)} ${N(-h * .2)} 0 ${N(-h * .42)}C${N(w * .2)} ${N(-h * .2)} ${N(w * .72)} ${N(-h * .02)} ${N(w * .36)} ${N(y)}`;
    p.fill(box(-w * .4, y, w * .8, h / 2 - y), .3, .8, true);
    p.fill(d + "Z", .3, .9, true);
    for (let i = 1; i < n; i++) {
      const x = i / n * 2 - 1;
      p.led(M(w * .36 * x, y) + `C${N(w * .72 * x)} ${N(-h * .02)} ${N(w * .2 * x)} ${N(-h * .2)} 0 ${N(-h * .42)}`,
          .35, .35);
    }
    p.led(d);
    p.led(M(-w * .4, y) + L(w * .4, y), .8);
    for (const i of [-1, 0, 1]) {
      p.g.save();
      p.g.translate(i * w * .24, h * .345);
      p.glass(lancet(w * .11, h * .22) + "Z", .7);
      p.g.restore();
    }
    p.line(M(0, -h * .41) + L(0, -h / 2), .9, .4);
    p.glass(oval(0, -h * .47, w * .03), 1);
  }, {count: [2, 6, 12], base: true}),
  roof: kind("Wooden roof", "build", .5, .24, (p, w, h, n) => {
    const t = h * .16, o = M(-w / 2, h / 2) + Q(-w * .2, h * .18, 0, -h / 2, w * .2, h * .18, w / 2, h / 2);
    p.fill(o + L(w * .46, h / 2) + Q(w * .18, h * .3, 0, -h / 2 + t * 2.2, -w * .18, h * .3, -w * .46, h / 2) + "Z",
        .95, .5);
    p.dark(M(-w * .46, h / 2) + Q(-w * .18, h * .3, 0, -h / 2 + t * 2.2, w * .18, h * .3, w * .46, h / 2) + "Z", .55);
    p.line(M(0, -h / 2 + t) + L(0, h / 2) + M(-w * .3, h * .36) + L(w * .3, h * .36), .5, .8);
    p.led(o, .75);
    for (let i = 1; i < n; i++) {
      const x = i / n * 2 - 1;
      p.line(M(x * w * .48, h / 2 - (1 - Math.abs(x)) ** 1.7 * h * .92)
          + L(x * w * .455, h / 2 - (1 - Math.abs(x)) ** 1.7 * h * .8),
          .2, .3);
    }
  }, {count: [2, 14, 30]}),
  stairs: kind("Stairs", "build", .3, .16, (p, w, h, n) => {
    for (let i = 0; i < n; i++) {
      const a = w * (.62 + .38 * (i + 1) / n), y = -h / 2 + h * i / n, b = h / n;
      p.fill(box(-a / 2, y, a, b + .5), .26 + .3 * i / n, .1);
      p.fill(box(-a / 2, y, a, b * .3), .9);
      p.led(M(-a / 2, y + b * .34) + L(a / 2, y + b * .34), .65, .42);
    }
  }, {count: [2, 6, 16], base: true}),
  riser: kind("Platform", "build", .4, .1, (p, w, h, n) => {
    p.fill(box(-w / 2, -h / 2, w, h), .5, .16).fill(box(-w / 2, -h / 2, w, h * .14), 1);
    const b = w / n;
    for (let i = 0; i < n; i++) {
      const x = -w / 2 + b * (i + .5), r = Math.min(b * .3, h * .3);
      p.led(poly([[x, h * .07 - r], [x + r * 1.5, h * .07], [x, h * .07 + r], [x - r * 1.5, h * .07]]), .45, .4);
    }
    p.led(M(-w / 2, -h * .34) + L(w / 2, -h * .34));
    p.led(M(-w / 2, h * .46) + L(w / 2, h * .46), .5, .4);
  }, {count: [1, 6, 20], base: true}),
  book: kind("Open book", "build", .2, .4, (p, w, h, n) => {
    const page = s => M(0, -h * .43)
        + `C${N(s * w * .14)} ${N(-h * .54)} ${N(s * w * .36)} ${N(-h * .5)} ${N(s * w * .47)} ${N(-h * .42)}`
        + L(s * w * .47, h * .43)
        + `C${N(s * w * .36)} ${N(h * .35)} ${N(s * w * .14)} ${N(h * .33)} 0 ${N(h * .45)}Z`;
    for (const s of [-1, 1]) {
      p.fill(poly([[0, -h * .45], [s * w / 2, -h * .46], [s * w / 2, h * .48], [0, h / 2]]), .3, .2);
      p.fill(page(s), .95, .55);
      for (let i = 0; i < n; i++) {
        const y = -h * .3 + h * .56 * i / Math.max(1, n - 1), a = rnd(i + (s > 0 ? 9 : 1)) * .1;
        p.led(M(s * w * .08, y + h * .01) + Q(s * w * .2, y - h * .045, s * w * (.4 - a), y), .32, .3);
      }
      p.led(page(s).replace(/Z$/, ""), .85, .5);
    }
    p.dark(M(-w * .012, -h * .43) + L(w * .012, -h * .43, w * .012, h * .45, -w * .012, h * .45) + "Z", .6);
  }, {count: [0, 6, 14]}),
  panel: kind("Light panel", "build", .1, .34, (p, w, h, n) => {
    p.fill(box(-w / 2, -h / 2, w, h), .5, .24);
    for (let i = 0; i < n; i++) {
      const k = (i + 1) / (n + 1) * .5 * Math.min(w, h);
      p.led(box(-w / 2 + k, -h / 2 + k, w - 2 * k, h - 2 * k), 1 - .22 * i, .5);
    }
  }, {count: [1, 2, 5]}),
  balcony: kind("Balcony", "build", .2, .16, (p, w, h, n) => {
    p.dark(box(-w / 2, -h / 2, w, h * .55));
    for (let i = 0; i < n * 2; i++)
      p.fill(oval(-w / 2 + w * (i + .5) / n / 2, -h * .02 - h * .05 * rnd(i), h * .075, h * .1), .22);
    const f = M(-w / 2, 0) + Q(0, h * .12, w / 2, 0) + L(w / 2, h * .4) + Q(0, h * .56, -w / 2, h * .4) + "Z";
    p.fill(f, .85, .4);
    for (let i = 1; i < n; i++) {
      const x = -w / 2 + w * i / n, k = h * .06 * (1 - (2 * i / n - 1) ** 2);
      p.line(M(x, h * .06 + k) + L(x, h * .38 + k), .2, .35);
    }
    p.led(M(-w / 2, 0) + Q(0, h * .12, w / 2, 0), .8).led(M(-w / 2, h * .4) + Q(0, h * .56, w / 2, h * .4), .55, .4);
  }, {count: [2, 6, 14]}),

  // plants and nature
  // the side wall of a theatre, seen from the hall: rows of boxes that run away from you toward the stage. Near the
  // edge of the picture they are large, further on smaller and closer together.
  gallery: kind("Theatre boxes", "build", .2, .78, (p, w, h, n) => {
    const k = 1.7, s = d => 1 / (1 + k * d), X = d => -w / 2 + w * .8 * (1 - s(d)) / (1 - s(1)), eye = h * .3,
        Y = (y, d) => eye + (y - eye) * s(d), bays = 5, step = h * .86 / n, out = w * .2,
        quad = (a, b, x = 0, d0 = 0, d1 = 1) => poly([[X(d0) + x * s(d0), Y(a, d0)], [X(d1) + x * s(d1), Y(a, d1)],
          [X(d1) + x * s(d1), Y(b, d1)], [X(d0) + x * s(d0), Y(b, d0)]]);
    const red = p.mask ? [230, 70, 70] : [170, 34, 42];
    p.fill(quad(-h / 2, h / 2), .3, .16);
    for (let j = 0; j < n; j++) {
      const a = -h / 2 + h * .05 + step * j, rail = a + step * .52, foot = a + step * .86;
      p.dark(quad(a, rail + step * .1), .82);
      for (let i = bays - 1; i >= 0; i--) {          // from far to near: curtain, red seats and who sits there
        const d0 = i / bays, d1 = (i + 1) / bays;
        dyed(p, red, () => {
          p.fill(quad(a, a + step * .1, 0, d0, d1), .5, .3);
          for (const v of [.25, .7]) {
            const d = d0 + v / bays, r = step * .13 * s(d);
            p.fill(M(X(d) - r, Y(rail, d)) + Q(X(d) - r, Y(rail, d) - r * 3, X(d), Y(rail, d) - r * 3, X(d) + r,
                Y(rail, d) - r * 3, X(d) + r, Y(rail, d)) + "Z", .62, .3);
          }
        });
        for (const v of [.3, .74])
          if (rnd(i * 5 + j * 11 + v * 9) > .22) {
            const d = d0 + v / bays, r = step * .075 * s(d), y = Y(rail, d) - r * 2.6;
            p.dark(oval(X(d) + out * .3 * s(d), y, r, r * 1.2)
                + M(X(d) + out * .3 * s(d) - r * 2, y + r * 3.6)
                + Q(X(d) + out * .3 * s(d), y - r * .6, X(d) + out * .3 * s(d) + r * 2, y + r * 3.6) + "Z", .95);
          }
        const c = d0 + .01, t = w * .045 * s(c);      // the column that carries the row above
        p.fill(box(X(c) + out * .8 * s(c), Y(a - step * .1, c), t, Y(rail, c) - Y(a - step * .1, c)), .8, .45);
      }
      // the underside, in the shadow, and the front that sticks out into the hall
      p.dark(poly([[X(0), Y(foot, 0)], [X(1), Y(foot, 1)], [X(1) + out * s(1), Y(foot, 1)],
        [X(0) + out * s(0), Y(foot, 0)]]), .9);
      p.dark(quad(foot, foot + step * .16), .45);
      p.fill(quad(rail, foot, out), .95, .5);
      p.line(quad(rail + step * .07, foot - step * .07, out), .4, .25);
      for (let i = 0; i < bays; i++) {
        const d = (i + .5) / bays, r = step * .075 * s(d);
        p.fill(oval(X(d) + out * s(d), (Y(rail, d) + Y(foot, d)) / 2, r * 1.5, r), 1, .7);
        const e = i / bays;
        p.line(M(X(e) + out * s(e), Y(rail, e)) + L(X(e) + out * s(e), Y(foot, e)), .35, .25);
      }
      p.led(M(X(0) + out, Y(rail, 0)) + L(X(1) + out * s(1), Y(rail, 1)), .7, .4);
      p.line(M(X(0) + out, Y(foot, 0)) + L(X(1) + out * s(1), Y(foot, 1)), 1, .5);
    }
  }, {count: [1, 3, 5]}),
  tree: kind("Old tree", "nature", .22, .6, (p, w, h, n) => {
    const own = p.body, mix = (a, k) => own.map((v, i) => v * (1 - k) + a[i] * k), bark = () => {
      p.body = p.mask ? mix([235, 180, 120], .8) : mix([150, 92, 48], .9);
    }, green = () => {
      p.body = p.mask ? mix([190, 300, 130], .8) : mix([54, 170, 62], .86);
    };      // bark and leaves of their own, that gladly take the light
    const b = h / 2,
        limb = (x, y, s) => M(x - s * w * .02, y + h * .05)
        + Q(x + s * w * .06, y - h * .02, x + s * w * .26, y - h * .14)
        + Q(x + s * w * .1, y - h * .07, x + s * w * .03, y - h * .08) + "Z";
    const leaf = (i, m, r, k, dy = 0) => {
      const a = i / m * TAU + rnd(i * 3 + m) * .7, z = i ? r : 0;
      return [Math.sin(a) * z * w, -h * (.25 + dy) - Math.cos(a) * z * h * .46, k * (.8 + .4 * rnd(i + m))];
    };
    const crown = (m, r, k, dy, t0, t1) => {
      for (let i = 0; i < m; i++) {
        const [x, y, z] = leaf(i, m, r, k, dy);
        p.fill(clump(x, y, w * z, h * z * .42, i + m), t0, t1);
      }
    };
    green();
    crown(n, .3, .24, 0, .42, .16);
    bark();
    for (const s of [-1, 1]) p.fill(limb(0, -h * .02, s), .7, .4);
    p.fill(M(-w * .24, b) + Q(-w * .06, h * .4, -w * .07, h * .12) + Q(-w * .09, 0, -w * .03, -h * .2)
        + L(w * .03, -h * .2) + Q(w * .05, 0, w * .06, h * .12) + Q(w * .06, h * .4, w * .24, b)
        + L(w * .07, h * .47, 0, b, -w * .09, h * .47) + "Z",
        .4, .85, true);
    for (const x of [-.03, .01, .035])
      p.line(M(w * x, h * .44) + Q(w * x * 1.8, h * .1, w * x * .5, -h * .12), .2, .35);
    green();
    crown(n, .22, .15, .04, .85, .42);
    crown(Math.ceil(n / 2), .12, .12, .09, 1, .6);
    for (let i = 0; i < n * 3; i++) {
      const a = rnd(i) * TAU, r = .42 * Math.sqrt(rnd(i + 40));
      p.led(M(Math.sin(a) * r * w, -h * .26 - Math.cos(a) * r * h * .48) + "h.01", .9, .55);
    }
  }, {count: [4, 9, 16], base: true}),
  pine: kind("Pine tree", "nature", .12, .5, (p, w, h, n) => {
    p.fill(box(-w * .05, h * .36, w * .1, h * .14), .4);
    for (let i = n - 1; i >= 0; i--) {
      const y = -h / 2 + h * .8 * i / n, k = h * .8 / n * 1.75, a = w * .5 * (i + 1.1) / (n + .1),
          d = M(0, y) + Q(a * .3, y + k * .7, a, y + k)
          + Q(a * .5, y + k * .93, 0, y + k * 1.02, -a * .5, y + k * .93, -a, y + k) + Q(-a * .3, y + k * .7, 0, y)
          + "Z";
      p.fill(d, .2, .56, true);
      p.led(M(-a, y + k) + Q(-a * .5, y + k * .93, 0, y + k * 1.02, a * .5, y + k * .93, a, y + k), .3, .3);
    }
  }, {count: [2, 5, 9], base: true}),
  // a slender tree with a light trunk and loose, airy leaves
  birch: kind("Birch", "nature", .1, .7, (p, w, h, n) => {
    const seed = Math.round((p.o.x || 0) * 97), bend = (rnd(seed) - .5) * w * .5,
        at = v => bend * v * v, y = v => h / 2 - h * v, green = p.mask ? [150, 235, 130] : [66, 132, 74],
        bark = p.mask ? [225, 205, 180] : [186, 176, 160], t = w * .055, twigs = [];
    for (let i = 0; i < n * 4; i++) {
      const v = .34 + .6 * (i + rnd(i + seed)) / (n * 4), q = i % 2 ? 1 : -1,
          l = w * (.5 - .34 * Math.abs(v - .55) / .45) * (.6 + .5 * rnd(i * 7 + seed));
      twigs.push([v, q, l, at(v) + q * l, y(v) - l * .55]);
    }
    dyed(p, green, () => twigs.forEach(([, , l, x, z], i) => p.fill(clump(x * .75, z, l * .42, l * .32, i + seed), .34, .2)));
    dyed(p, bark, () => {
      p.fill(M(-t * 1.6, h / 2) + Q(-t, h * .3, at(.5) - t * .7, y(.5)) + L(at(1), y(.98)) + L(at(.5) + t * .7, y(.5))
          + Q(t, h * .3, t * 1.6, h / 2) + "Z", .5, .75, true);
      for (const [v, , , x, z] of twigs) p.line(M(at(v), y(v)) + Q(at(v) + (x - at(v)) * .4, z + w * .06, x, z), .5, .22);
    });
    for (let i = 0; i < 9; i++) {
      const v = .04 + .5 * i / 9, a = rnd(i + seed) * t - t * .7;
      p.dark(box(at(v) + a, y(v), t * .8, h * .004), .6);
    }
    dyed(p, green, () => twigs.forEach(([, q, l, x, z], i) => {
      for (let j = 0; j < 6; j++)
        p.fill(clump(x - q * l * .2 * j + (rnd(i + j * 5) - .5) * l * .4, z + (rnd(i * 3 + j) - .6) * l * .55,
            l * .14, l * .1, i * 5 + j + seed), .95 - .09 * j, .45);
    }));
  }, {count: [3, 7, 14], base: true}),
  // branches that hang into the picture above your head
  boughs: kind("Branches overhead", "nature", .4, .3, (p, w, h, n) => {
    const green = p.mask ? [120, 200, 110] : [52, 104, 60], arms = times(4, i => {
      const a = -h / 2 + h * .2 * i, l = w * (1 - .2 * i);
      return v => [-w / 2 + l * v, a + h * (.06 + .1 * i) * v + h * .22 * v * v + Math.sin(v * 6 + i) * h * .03];
    });
    dyed(p, [120, 84, 56], () => arms.forEach(f => p.line(M(...f(0)) + times(9, i => L(...f((i + 1) / 9))).join(""), .5, .7)));
    dyed(p, green, () => arms.forEach((f, i) => {
      for (let j = 0; j < n * 8; j++) {
        const v = (j + rnd(j + i * 31)) / (n * 8), [x, y] = f(v), r = h * (.03 + .035 * rnd(j * 3 + i)) * (1.2 - .5 * v);
        p.fill(clump(x + (rnd(j * 7 + i) - .5) * r * 2, y + (rnd(j * 5 + i) - .35) * h * .16, r * 1.3, r, j + i * 9),
            .4 + .4 * rnd(j + i), .3);
      }
    }));
  }, {count: [4, 9, 18]}),
  fern: kind("Fern", "nature", .09, .12, (p, w, h, n) => {
    dyed(p, p.mask ? [120, 220, 110] : [58, 128, 66], () => {
      for (let i = 0; i < n; i++) {
        const v = n > 1 ? i / (n - 1) * 2 - 1 : 0, x = v * w * .5, y = -h / 2 + h * (.05 + .62 * v * v + .1 * rnd(i)),
            c = [x * .45, y - h * .04], on = t => [2 * t * (1 - t) * c[0] + t * t * x,
              (1 - t) ** 2 * h / 2 + 2 * t * (1 - t) * c[1] + t * t * y];
        let d = "";
        for (let j = 2; j < 13; j++) {
          const [a, b] = on(j / 13), l = h * .16 * (1.15 - j / 13);
          for (const s of [-1, 1])
            d += M(a, b) + Q(a + s * l * .7, b - l * .5, a + s * l * 1.2, b + l * .1) + Q(a + s * l * .5, b + l * .2, a, b) + "Z";
        }
        p.fill(d, .85, .35, false, "nonzero");
        p.line(M(0, h / 2) + Q(...c, x, y), .5, .2);
      }
    });
  }, {count: [3, 7, 14], base: true}),
  // a bank of mist: hardly there in the dark, but it catches the light of every lamp
  mist: kind("Mist", "back", 1, .25, (p, w, h) => {
    const {g, mask} = p, c = mask ? "170,190,200" : "120,150,165";
    for (let i = 0; i < 16; i++) {
      const x = ((i + rnd(i)) / 16 - .5) * w, y = (rnd(i * 3 + 1) - .5) * h * .4, a = w * (.1 + .12 * rnd(i + 7)),
          b = h * (.22 + .24 * rnd(i + 4)), q = g.createRadialGradient(0, 0, 0, 0, 0, 1);
      q.addColorStop(0, `rgba(${c},${mask ? .3 : .1})`);
      q.addColorStop(1, `rgba(${c},0)`);
      g.save();
      g.translate(x, y);
      g.scale(a, b);
      g.fillStyle = q;
      g.fillRect(-1, -1, 2, 2);
      g.restore();
    }
  }, {wide: true}),
  petal: kind("Petal", "nature", .1, .4, (p, w, h) => {
    p.fill(blade(w, h), 1, .3);
    p.g.save();
    p.g.scale(.62, .8);
    p.g.translate(0, h * .09);
    p.fill(blade(w, h), .5, .12);
    p.g.restore();
    p.line(heart(h), .85, .35);
    for (const s of [-1, 1])
      for (const k of [.05, .2, .35])
        p.line(M(0, h * (.36 - k)) + Q(s * w * .12, h * (.2 - k), s * w * .2, h * (.02 - k)), .6, .22);
    p.led(blade(w, h));
  }, {base: true}),
  leaf: kind("Leaf", "nature", .08, .3, (p, w, h) => {
    p.fill(blade(w * .9, h, .3), .85, .3);
    p.line(heart(h, .3, w), .9, .4);
    for (const k of [-.24, -.1, .04, .18])
      for (const s of [-1, 1])
        p.line(M((.18 - k) * w * .3, h * (k + .06)) + L((.18 - k) * w * .3 + s * w * .26, h * (k - .07)), .65, .22);
    p.led(blade(w * .9, h, .3), .7, .5);
  }, {base: true}),
  flower: kind("Flower", "nature", .16, .28, (p, w, h, n) => {
    const {g} = p;
    for (const [k, off, a] of [[1, 0, .75], [.68, .5, 1]])
      for (let i = 0; i < n; i++) {
        g.save();
        g.scale(w / h, 1);
        g.rotate((i + off) / n * TAU);
        g.translate(0, -h * .25 * k);
        g.scale(k, k);
        const b = blade(h * Math.min(.34, 2.1 / n), h * .5);
        p.fill(b, a, .22);
        p.led(b, .75, .45);
        g.restore();
      }
    p.fill(oval(0, 0, w * .11, h * .11), 1, .6);
    p.glass(oval(0, 0, w * .07, h * .07), 1);
  }, {rigid: true, count: [4, 9, 18]}),
  vine: kind("Vine", "nature", .05, .4, (p, w, h, n) => {
    let d = M(0, -h / 2);
    const at = v => Math.sin(v * 7) * w * .22;
    for (let i = 1; i <= 24; i++)
      d += L(at(i / 24), h * (i / 24 - .5));
    p.line(d, .7, .5);
    for (let i = 0; i < n; i++) {
      const v = (i + .6) / n, s = i % 2 ? 1 : -1, x = at(v), y = h * (v - .5), l = Math.min(w * .5, h / n * 1.2);
      p.fill(M(x, y) + Q(x + s * l * .3, y - l * .5, x + s * l, y - l * .1) + Q(x + s * l * .5, y + l * .4, x, y)
          + "Z",
          .85, .4);
    }
    p.led(d, .45, .35);
  }, {count: [2, 9, 24], hang: true}),
  lily: kind("Lily", "nature", .05, .09, (p, w, h, n) => {
    const {g} = p;
    g.save();
    g.scale(w / h, 1);
    g.rotate(.3);
    for (const [k, off, a] of [[1, 0, 1.05], [.86, .5, 1.3]])
      for (let i = 0; i < n; i++) {
        g.save();
        g.rotate((i + off * 1) / n * TAU);
        g.scale(k, k);
        const b = M(0, 0)
            + `C${N(-h * .2)} ${N(-h * .12)} ${N(-h * .2)} ${N(-h * .34)} 0 ${N(-h / 2)}C${N(h * .2)} ${N(-h * .34)} ${N(h * .2)} ${N(-h * .12)} 0 0Z`;
        p.fill(b, a, .8);
        dyed(p, [255, 214, 120],
            () => p.fill(M(0, 0) + Q(-h * .09, -h * .16, 0, -h * .36) + Q(h * .09, -h * .16, 0, 0) + "Z", .7, 1.3));
        p.line(b, .3, .16);
        if (k === 1)
          p.led(b, .22, .2);
        g.restore();
      }
    g.restore();
    dyed(p, [255, 170, 40], () => p.fill(oval(0, 0, w * .06, h * .06), 1.3));
  }, {rigid: true, count: [3, 3, 8]}),
  mushroom: kind("Mushroom", "nature", .1, .16, (p, w, h, n) => {
    p.fill(M(-w * .1, h / 2) + Q(-w * .06, 0, -w * .09, -h * .1) + L(w * .09, -h * .1)
        + Q(w * .06, 0, w * .13, h / 2) + "Z",
        .35, .9, true);
    const c = M(-w / 2, -h * .02)
        + `C${N(-w * .44)} ${N(-h * .66)} ${N(w * .44)} ${N(-h * .66)} ${N(w / 2)} ${N(-h * .02)}`
        + Q(0, h * .1, -w / 2, -h * .02) + "Z";
    p.fill(c, .95, .5);
    for (let i = 0; i < n; i++)
      p.glass(oval((rnd(i * 3) - .5) * w * .62, -h * (.12 + .22 * rnd(i * 5 + 1)), w * .05 * (.6 + rnd(i)),
          h * .035 * (.6 + rnd(i))),
          .8);
    p.led(M(-w / 2, -h * .02) + Q(0, h * .1, w / 2, -h * .02), .8, .5);
  }, {rigid: true, count: [0, 5, 12], base: true}),
  cloud: kind("Curly cloud", "nature", .07, .08, (p, w, h, n) => {
    const b = w / (n + .6);
    for (let i = 0; i < n; i++) {
      const r = Math.min(b * .72, h * .5) * (.72 + .28 * rnd(i * 5 + 2)), x = -w / 2 + b * (i + .8),
          y = (i % 2 ? -.1 : .12) * h, s = i % 2 ? -1 : 1;
      p.fill(oval(x, y, r), 1, .62);
      let d = "";
      for (let j = 0; j <= 34; j++) {
        const a = j / 34 * TAU * 2.1, z = r * (.94 - .84 * j / 34);
        d += (j ? "L" : "M") + `${N(x + s * Math.cos(a) * z)} ${N(y + Math.sin(a) * z)}`;
      }
      p.line(d, .22, .34);
      p.led(oval(x, y, r), .34, .26);
    }
  }, {rigid: true, count: [1, 3, 8]}),
  cliff: kind("Cliff", "nature", .2, .16, (p, w, h, n) => {
    for (let j = 0; j < n; j++) {
      const y = -h / 2 + h * j / n, k = h / n;
      let d = M(-w / 2, h / 2), m = Math.max(5, Math.round(w / p.u / 4));
      for (let i = 0; i <= m; i++)
        d += L((i / m - .5) * w * (.72 + .28 * (j + rnd(j * 5 + 2)) / n), y + k * .75 * rnd(i * 3 + j * 19));
      p.fill(d + L(w / 2, h / 2) + "Z", .86 - .3 * rnd(j * 7 + 1), .34);
      let c = "";
      for (let i = 0; i < m; i++)
        if (rnd(i + j * 31) > .4) {
          const x = (rnd(i * 5 + j) - .5) * w * .94, z = y + k * (.8 + .4 * rnd(i));
          c += M(x, z) + L(x + 1.6 * p.u, z + .3 * p.u, x + 1.9 * p.u, z + k * .4);
        }
      if (c)
        p.line(c, .16, .26);
    }
    dyed(p, LEAF, () => {
      for (let i = 0; i < n; i++)
        if (rnd(i * 11 + 3) > .35) {
          const x = (rnd(i * 7 + 4) - .5) * w * .9, y = (rnd(i * 3 + 8) - .4) * h * .8;
          for (let q = 0; q < 7; q++)
            p.fill(oval(x + (rnd(q + i) - .5) * 4 * p.u, y + rnd(q * 3 + i) * 3 * p.u, .9 * p.u, .6 * p.u), .9, .5);
        }
    });
  }, {count: [2, 5, 10], base: true}),
  dove: kind("Stone dove", "nature", .05, .07, (p, w, h) => {
    p.fill(flow(w, h, [-14, 10, -4, -8, 20, -46, 47, -50, 34, -28, 18, 2, 30, 14, 14, 20], true), 1, .55);
    p.fill(flow(w, h, [-50, -8, -32, -4, -14, 6, 4, 2, 20, 12, 40, 22, 34, 36, 12, 30, -14, 26, -30, 10], true), 1,
        .7);
    p.fill(flow(w, h, [-10, 16, 2, 8, 24, 26, 36, 48, 10, 40], true), .8, .5);
    p.line(M(w * .06, -h * .02) + L(w * .36, -h * .4) + M(w * .1, h * .04) + L(w * .28, -h * .2), .4, .24);
    p.led(flow(w, h, [-14, 10, -4, -8, 20, -46, 47, -50], false), .3, .24);
  }, {rigid: true}),
  butterfly: kind("Butterfly", "nature", .026, .05, (p, w, h) => {
    for (const s of [-1, 1]) {
      const f = q => flow(w, h, q.map((v, i) => i % 2 ? v : v * s), true);
      p.fill(f([2, 0, 16, -40, 44, -48, 48, -20, 26, 2]), 1, .55);
      p.fill(f([2, 2, 26, 4, 38, 20, 28, 44, 10, 30]), .85, .45);
      p.tinge(f([2, 0, 16, -40, 44, -48, 48, -20, 26, 2]), .5);
      p.tinge(f([2, 2, 26, 4, 38, 20, 28, 44, 10, 30]), .32);
      p.line(M(s * w * .04, 0) + L(s * w * .4, -h * .38) + M(s * w * .04, h * .02) + L(s * w * .27, h * .34)
          + M(s * w * .04, 0) + L(s * w * .4, -h * .2),
          .2, .22);
      p.led(f([2, 0, 16, -40, 44, -48, 48, -20, 26, 2]), .5, .28);
    }
    p.dark(oval(0, 0, w * .035, h * .3), .9);
  }, {rigid: true}),
  balloon: kind("Hot-air balloon", "nature", .028, .075, (p, w, h) => {
    const o = flow(w, h, [0, -50, 34, -42, 49, -18, 34, 8, 9, 27, -9, 27, -34, 8, -49, -18, -34, -42], true);
    p.fill(o, 1, .7, true);
    for (const x of [-.5, 0, .5])
      p.line(M(0, -h / 2) + Q(w * x * 1.7, -h * .16, w * x * .3, h * .27), .4, .24);
    p.line(M(-w * .09, h * .27) + L(-w * .07, h * .4) + M(w * .09, h * .27) + L(w * .07, h * .4), .8, .2);
    dyed(p, [150, 100, 60], () => p.fill(box(-w * .09, h * .39, w * .18, h * .1), 1, .6));
    p.led(o, .55, .3);
  }, {rigid: true}),
  waterfall: kind("Waterfall", "nature", .06, .36, (p, w, h) => {
    p.fill(box(-w / 2, -h / 2, w, h), .34, .6);
  }, {flow: true, base: true}),
  tusk: kind("Arch of ice", "nature", .1, .3, (p, w, h) => {
    const d = flow(w, h,
        [-50, 50, -44, 0, -24, -36, 6, -50, 32, -40, 50, -8, 34, -26, 8, -33, -10, -18, -22, 14, -24, 50], true);
    p.fill(d, 1.2, .5, true);
    p.line(flow(w, h, [-42, 44, -34, -2, -14, -34, 10, -43, 30, -34], false), 1.3, .3);
    let c = "";
    for (let i = 0; i < 9; i++) {
      const y = h * (.44 - i * .075);
      c += M(-w * (.44 - i * .012), y) + L(-w * (.34 - i * .014), y - h * .03);
    }
    p.line(c, .3, .22);
    p.led(flow(w, h, [-47, 44, -42, 0, -22, -35, 6, -48.5, 32, -39], false), .5, .34);
  }, {base: true}),
  fountain: kind("Fountain", "nature", .1, .42, (p, w, h) => {
    p.fill(oval(0, h / 2 - h * .012, w * .2, h * .02), .8, .4);
  }, {flow: true, jet: "water", base: true}),
  rock: kind("Rocks", "nature", .16, .1, (p, w, h, n) => {
    for (let i = 0; i < n; i++) {
      const x = -w / 2 + w * (i + .5) / n, a = w / n * (.75 + .4 * rnd(i)), k = h * (.5 + .5 * rnd(i * 3 + 2)),
          b = h / 2;
      p.fill(poly([[x - a, b], [x - a * .7, b - k * .6], [x - a * .1, b - k], [x + a * .5, b - k * .8], [x + a, b]]),
          .5, .16);
      p.fill(
          poly([[x - a * .1, b - k], [x + a * .5, b - k * .8], [x + a * .3, b - k * .4], [x - a * .2, b - k * .5]]),
          .8, .5);
    }
  }, {count: [1, 4, 10], base: true}),

  // technique
  screen: kind("LED wall", "tech", .36, .4, (p, w, h) => p.dark(box(-w / 2, -h / 2, w, h)),
      {screen: true, path: (w, h) => box(-w / 2, -h / 2, w, h)}),
  archscreen: kind("LED wall with a round top", "tech", .2, .4, (p, w, h) => p.dark(round(w, h) + "Z"),
      {screen: true, path: (w, h) => round(w, h) + "Z"}),
  roundscreen: kind("Round LED wall", "tech", .2, .36, (p, w, h) => p.dark(oval(0, 0, w / 2, h / 2)),
      {screen: true, rigid: true, path: (w, h) => oval(0, 0, w / 2, h / 2)}),
  ledblock: kind("LED block seen from above", "tech", .57, .24, (p, w, h) => p.dark(outline(w, h)),
      {screen: true, block: true, path: outline}),
  truss: kind("Truss", "tech", 1, .025, (p, w, h) => {boom(p, w, h);}, {wide: true}),
  mast: kind("Truss tower", "tech", .02, .66, (p, w, h) => {
    p.g.save();
    p.g.rotate(Math.PI / 2);
    boom(p, h, w);
    p.g.restore();
    p.fill(box(-w, h / 2 - w * .3, w * 2, w * .3), .8);
    p.fill(box(-w * .7, -h / 2, w * 1.4, w * .35), .9, .5);
  }, {base: true}),
  // a motor on its chain: this is what a truss really hangs from
  hoist: kind("Chain hoist", "tech", .008, .1, (p, w, h) => {
    const m = Math.min(h * .4, w * 1.9), y = h / 2 - m;
    let d = "";
    const k = Math.max(1.2, .5 * p.u);
    for (let a = -h / 2; a < y - k; a += k * 1.5)
      d += oval(0, a + k * .5, k * .22, k * .5);
    dyed(p, [176, 184, 202], () => {
      p.line(d, .8, .12);
      p.line(M(-w * .5, h / 2 + w * .7) + L(0, h / 2 - m * .1, w * .5, h / 2 + w * .7), .75, .2);
    });
    dyed(p, [214, 158, 44], () => p.fill(box(-w * .42, y, w * .84, m * .74), .95, .5));
    p.dark(box(-w * .42, y + m * .22, w * .84, m * .1), .7);
    dyed(p, [70, 76, 92],
        () => p.fill(M(-w * .3, y + m * .74) + L(w * .3, y + m * .74, w * .16, y + m, -w * .16, y + m) + "Z", .8));
  }, {hang: true}),
  // a long column of flat boxes, straight down from its frame
  array: kind("Line array", "tech", .022, .42, (p, w, h, n) => {
    const t = Math.min(h * .07, w * .9), b = (h - t) / n, y0 = -h / 2 + t, steel = [150, 158, 178],
        black = [96, 102, 120];
    dyed(p, steel, () => {
      p.line(M(-w * .3, -h / 2) + L(-w * .42, y0) + M(w * .3, -h / 2) + L(w * .42, y0) + M(0, -h / 2) + L(0, y0), .9,
          .3);
      p.fill(box(-w * .56, y0 - t * .22, w * 1.12, t * .22), .9, .5);
    });
    dyed(p, black, () => {
      for (let i = 0; i < n; i++) {
        const y = y0 + b * i;
        p.fill(poly([[-w / 2, y], [w / 2, y], [w * .47, y + b * .9], [-w * .47, y + b * .9]]), .5, .16);
        p.fill(box(-w / 2, y, w, b * .14), .95, .7);
        p.dark(box(-w * .4, y + b * .26, w * .8, b * .5), .8);
        p.fill(box(-w * .05, y + b * .24, w * .1, b * .54), .7);
      }
    });
    p.line(M(-w * .52, y0) + L(-w * .5, h / 2) + M(w * .52, y0) + L(w * .5, h / 2), .7, .22);
  }, {count: [6, 18, 30], hang: true}),
  speakers: kind("Hanging speakers", "tech", .07, .36, (p, w, h, n) => {
    const b = h * .95 / n;
    p.line(M(-w * .3, -h / 2) + `v${N(h * .05)}` + M(w * .3, -h / 2) + `v${N(h * .05)}`, .9, .3);
    for (let i = 0; i < n; i++) {
      const y = -h * .45 + b * i;
      p.fill(box(-w / 2, y, w, b * .93), .34, .22);
      p.dark(box(-w * .42, y + b * .2, w * .32, b * .52) + box(w * .1, y + b * .2, w * .32, b * .52));
      p.fill(box(-w * .06, y + b * .12, w * .12, b * .68), .8);
    }
    p.led(M(-w / 2, -h * .45) + L(-w / 2, h / 2), .5, .35).led(M(w / 2, -h * .45) + L(w / 2, h / 2), .5, .35);
  }, {count: [2, 9, 16], hang: true}),
  // what a fire leaves of a stage: a long truss that fell over its own deck, in a tangle of bent tubes
  ruin: kind("Burnt scaffolding", "tech", .26, .4, (p, w, h, n) => {
    const P = (x, y) => [(x - 500) * w / 1000, (y - 385) * h / 770], S = Math.min(w / 1000, h / 770),
        wire = (a, b, q) => {
      const [x0, y0] = P(...a), [x1, y1] = P(...b), l = Math.hypot(x1 - x0, y1 - y0);
      return M(x0, y0)
          + Q((x0 + x1) / 2 + (rnd(q) - .5) * l * .5, (y0 + y1) / 2 + (rnd(q + 9) - .5) * l * .5, x1, y1);
    };
    const beam = (a, b, t, k = 1) => {                                    // a box truss from a to b, with its braces
      const [x0, y0] = P(...a), [x1, y1] = P(...b), l = Math.hypot(x1 - x0, y1 - y0),
          nx = -(y1 - y0) / l * t * S / 2, ny = (x1 - x0) / l * t * S / 2,
          m = Math.max(2, Math.round(l / (t * S) / 1.1)),
          at = (i, s) => [x0 + (x1 - x0) * i / m + nx * s, y0 + (y1 - y0) * i / m + ny * s];
      let d = "", r = "";
      for (let i = 0; i < m; i++) {
        d += M(...at(i, 1)) + L(...at(i + 1, -1)) + M(...at(i, -1)) + L(...at(i + 1, 1));
        r += M(...at(i, 1)) + L(...at(i, -1));
      }
      p.line(d, .55 * k, .16).line(r, .8 * k, .2);
      for (const s of [-1, 1])
        p.line(M(...at(0, s)) + L(...at(m, s)), 1 * k, .42);
    };
    const bar = (a, b, t) => {
      const [x0, y0] = P(...a), [x1, y1] = P(...b), l = Math.hypot(x1 - x0, y1 - y0),
          nx = -(y1 - y0) / l * t * S / 2, ny = (x1 - x0) / l * t * S / 2;
      p.fill(poly([[x0 + nx, y0 + ny], [x1 + nx, y1 + ny], [x1 - nx, y1 - ny], [x0 - nx, y0 - ny]]), .34, .2);
    };      // charred, solid
    let far = "", near = "";
    const slope = x => 640 - (x - 10) * .85;      // how high the fallen truss is there
    for (let i = 0; i < n * 13; i++) {
      const x = 90 + 620 * rnd(i * 3 + 1), x2 = 120 + 830 * rnd(i * 5 + 2), y2 = 300 + 130 * rnd(i * 7 + 4),
          d = wire([x, slope(x) + 20], [x2, Math.max(y2, slope(Math.min(x2, 700)) + 40)], i);
      if (i % 3)
        far += d;
      else near += d;
    }
    for (let i = 0; i < n * 4; i++) {
      const x = 60 + 330 * rnd(i * 4 + 3);
      far += wire([x, slope(x) + 30], [x + 160 * rnd(i + 8) - 30, 770], i + 70);
    }
    for (let i = 0; i < n * 3; i++) {
      const x = 120 + 580 * rnd(i * 9 + 5);
      near += wire([x, slope(x) - 20], [x - 20 - 60 * rnd(i + 2), slope(x) - 40 - 60 * rnd(i + 5)], i + 120);
    }           // tubes that stick out
    p.line(far, .5, .16);
    beam([740, 330], [800, 705], 26, .6);
    beam([780, 455], [910, 575], 34, .7);
    beam([865, 315], [865, 705], 24, .75);
    beam([460, 575], [640, 520], 36, .6);
    for (const x of [400, 665, 935]) {
      beam([x, 460], [x, 770], 46);
    }
    p.fill(box(...P(430, 603), 535 * w / 1000, 24 * h / 770), .7, .4);
    bar([315, 455], [325, 630], 32);
    bar([562, 335], [560, 565], 32);
    bar([540, 150], [712, 378], 26);
    bar([100, 545], [285, 740], 30);
    bar([440, 465], [495, 520], 30);
    bar([330, 320], [405, 380], 60);
    p.line(near + wire([690, 115], [800, 290], 5) + wire([700, 130], [905, 380], 6)
        + wire([800, 285], [930, 400], 12),
        .85, .2);
    beam([10, 640], [728, 28], 52);
    p.line(wire([20, 600], [540, 150], 31), .8, .2);
    p.fill(box(...P(280, 430), 720 * w / 1000, 30 * h / 770), .95, .5);
    p.led(M(...P(280, 430)) + L(...P(1000, 430)), .5, .3);
    p.led(M(...P(-8, 618)) + L(...P(710, 6)), .5, .26);
    bar([930, 395], [985, 405], 36);
  }, {count: [2, 4, 8], base: true}),
  // it came to clear the ruins, and stayed for the show: a long arm, bent over at the top
  digger: kind("Excavator", "tech", .2, .44, (p, w, h) => {
    const P = (x, y) => [(x - 385) * w / 770, (y - 352) * h / 705], S = Math.min(w / 770, h / 705),
        arm = (a, b, u, v) => {
      const [x0, y0] = P(...a), [x1, y1] = P(...b), l = Math.hypot(x1 - x0, y1 - y0), nx = -(y1 - y0) / l * S / 2,
          ny = (x1 - x0) / l * S / 2;
      p.fill(
          poly([[x0 + nx * u, y0 + ny * u], [x1 + nx * v, y1 + ny * v], [x1 - nx * v, y1 - ny * v],
          [x0 - nx * u, y0 - ny * u]]),
          1, .55);
      p.fill(poly([[x0, y0], [x1, y1], [x1 - nx * v, y1 - ny * v], [x0 - nx * u, y0 - ny * u]]), .66, .3);
      p.led(M(x0 + nx * u, y0 + ny * u) + L(x1 + nx * v, y1 + ny * v), .5, .3);
    };
    const dot = (x, y, r) => oval(...P(x, y), r * S),
        rod = (a, b, t) => p.line(M(...P(...a)) + L(...P(...b)), .85, t * S / p.u);
    dyed(p, [92, 98, 112], () => {
      rod([235, 95], [120, 190], 13);
      rod([440, 190], [545, 390], 15);
    });
    arm([720, 700], [515, 185], 106, 62);
    arm([522, 200], [300, 12], 66, 58);
    arm([312, 18], [215, 60], 50, 56);
    arm([232, 40], [40, 300], 62, 30);
    dyed(p, [92, 98, 112], () => {
      p.fill(dot(300, 22, 20) + dot(515, 190, 20) + dot(226, 52, 17), .85, .4);
      p.fill(poly([[2, 300], [46, 290], [58, 330], [40, 352], [52, 372], [-12, 372], [4, 345]].map(q => P(...q))),
          .8, .4);
    });
  }, {base: true}),
  // a light roof over the DJ, open at the front and the back, with a row of lamps under its edge
  shell: kind("White stage roof", "tech", .19, .2, (p, w, h) => {
    const out = [-50, -14, -44, -29, -30, -42, -12, -49, 0, -50, 12, -49, 30, -42, 44, -29, 50, -14],
        low = [48, 2, 36, -14, 20, -25, 0, -29, -20, -25, -36, -14, -48, 2], black = [70, 76, 92];
    dyed(p, [236, 240, 250], () => {
      p.fill(flow(w, h, out) + flow(w, h, low).replace(/^M/, "L") + "Z", 1, .8, true);
      let r = "";
      for (const [x, a, b] of [[-28, -42, -20], [0, -50, -29], [28, -42, -20]])
        r += M(x * w / 100, a * h / 100) + L(x * .82 * w / 100, b * h / 100);
      p.line(r, .5, .14);
    });
    dyed(p, black, () => {
      p.line(flow(w, h, out), 1, .8);
      for (const s of [-1, 1])
        p.fill(box(s * w * .5 - w * .008, -h * .15, w * .016, h * .65), .9, .5).fill(box(s * w * .478 - w * .004,
            -h * .02, w * .008, h * .52),
            .7, .4);
    });
    p.led(flow(w, h, out), .5, .34);
    for (const [x, y] of [[-45, -17], [-35.5, -28], [-22.5, -36], [-7.5, -41], [7.5, -41], [22.5, -36], [35.5, -28],
        [45, -17]]) {
      const a = x * w / 100, b = y * h / 100, z = Math.min(w * .022, h * .04);
      dyed(p, black, () => p.fill(box(a - z, b - z, 2 * z, 2 * z), .9, .5));
      p.led(M(a - z * .5, b + z * .4) + "h" + N(z), 1, .8);
    }
  }, {base: true}),
  // a low building with a bright roof, that you see between everything in front of it
  hall: kind("Long hall", "build", .5, .14, (p, w, h, n) => {
    const y = -h * .12, b = w / n;
    p.fill(box(-w * .485, y, w * .97, h * .62), .95, .4);
    dyed(p, [64, 176, 160], () => {
      p.fill(poly([[-w * .47, -h / 2], [w * .47, -h / 2], [w / 2, y], [-w / 2, y]]), 1, .5);
      let r = "";
      for (let i = 1; i < n * 2; i++)
        r += M(-w * .47 + w * .94 * i / n / 2, -h / 2) + L(-w / 2 + w * i / n / 2, y);
      p.line(r, .45, .14);
    });
    let d = "", c = "";
    for (let i = 0; i < n; i++) {
      const x = -w * .485 + w * .97 * (i + .5) / n;
      d += box(x - b * .2, y + h * .16, b * .4, h * .26);
      c += box(-w * .485 + w * .97 * i / n - b * .03, y, b * .06, h * .62);
    }
    p.dark(d, .6);
    p.led(d, .22, .14);
    p.fill(c, 1, .7);
    p.led(M(-w / 2, y) + L(w / 2, y), .35, .24);
  }, {count: [3, 14, 40], base: true}),
  // a big wheel at the fair next door, thin and light
  ferris: kind("Ferris wheel", "tech", .12, .24, (p, w, h, n) => {
    const r = Math.min(w / 2, h * .46), y = -h / 2 + r, on = (i, k) => at(i / n * TAU, r * k, 0, y);
    let d = "", c = "";
    for (let i = 0; i < n; i++) {
      d += M(0, y) + L(...on(i, .95));
      c += oval(...on(i, 1), r * .045);
    }
    p.line(d, .5, .1).line(oval(0, y, r) + oval(0, y, r * .9), .95, .22).line(M(-r * .5, h / 2)
        + L(0, y, r * .5, h / 2),
        .9, .34);
    p.fill(c, 1, .8).fill(oval(0, y, r * .09), 1);
    p.led(oval(0, y, r), .6, .26);
  }, {count: [8, 18, 36], base: true}),
  // a tall roof that runs up to a point, with ribs
  spire: kind("Pointed roof", "build", .16, .3, (p, w, h, n) => {
    const side = s => Q(s * w * .1, h * .02, s * w * .5, h * .5),
        rib = k => M(0, -h / 2) + Q(k * w * .1, h * .02, k * w * .5, h * .5);
    p.fill(M(0, -h / 2) + side(1) + L(-w / 2, h / 2) + Q(-w * .1, h * .02, 0, -h / 2) + "Z", 1, .5);
    p.fill(M(0, -h / 2) + side(1) + L(w * .1, h / 2) + Q(w * .02, h * .02, 0, -h / 2) + "Z", .62, .3);
    let d = "";
    for (let i = 1; i < n; i++)
      d += rib(2 * i / n - 1);
    p.line(d, .7, .2);
    p.led(rib(-1) + rib(1), .6, .32);
  }, {count: [2, 6, 14], base: true}),
  torch: kind("Flame", "tech", .03, .09, (p, w, h) => {
    p.fill(M(-w * .4, h / 2 - h * .16) + L(w * .4, h / 2 - h * .16, w * .22, h / 2, -w * .22, h / 2) + "Z", .9, .4);
  }, {flow: true, jet: "fire", base: true}),
  subs: kind("Bass speakers", "tech", .12, .09, (p, w, h, n) => {
    const b = w / n;
    for (const j of [0, 1])
      for (let i = 0; i < n; i++) {
        const x = -w / 2 + b * i, y = -h / 2 + h / 2 * j;
        p.fill(box(x, y, b * .97, h * .48), .4, .25);
        p.dark(box(x + b * .08, y + h * .08, b * .8, h * .28));
        p.led(M(x + b * .1, y + h * .42) + L(x + b * .86, y + h * .42), .5, .3);
      }
  }, {count: [1, 2, 8], base: true}),
  wheel: kind("Big wheel", "tech", .16, .284, (p, w, h, n) => {
    const r = h / 2 * .9, s = w / h, {g} = p;
    g.save();
    g.scale(s, 1);
    let c = "";
    for (let i = 0; i < n * 2; i++) {
      const a = i / n / 2 * TAU, b = TAU / n / 6;
      c += (i ? "L" : "M") + [a - b, a + b].map((q, j) => at(q, (i % 2 ? .93 : 1.1) * r).map(N).join(" ")).join("L");
    }
    p.fill(c + "Z" + oval(0, 0, r * .74), .8, .4);
    for (let i = 0; i < n; i++) {
      const a = i / n * TAU;
      p.line(M(...at(a, r * .16)) + L(...at(a, r * .76)), .8, .7);
    }
    p.fill(oval(0, 0, r * .2), 1, .6);
    p.led(oval(0, 0, r * .74), .9);
    p.led(oval(0, 0, r * .88), .5, .35);
    p.glass(oval(0, 0, r * .1), 1);
    g.restore();
  }, {rigid: true, count: [4, 10, 20]}),
  ring: kind("Ring of light", "tech", .16, .284, (p, w, h, n) => {
    for (let i = 0; i < n; i++)
      p.led(oval(0, 0, w / 2 * (1 - i * .16), h / 2 * (1 - i * .16)), 1 - .25 * i);
  }, {rigid: true, count: [1, 2, 5]}),

  // lights: these can stand for your lamps
  spot: kind("Moving spot", "light", .045, .08, () => {}, {rigid: true, spot: true, light: () => ""}),
  window: kind("Window", "light", .045, .16, (p, w, h) => {
    p.fill(lancet(w * 1.26, h * 1.12) + "Z", .85, .5);
    p.glass(lancet(w, h) + "Z");
    p.dark(box(-w * .035, -h * .44, w * .07, h * .94) + box(-w / 2, -h * .06, w, h * .025), .7);
  },
      {glow: true, light: (w, h) => lancet(w, h) + "Z",
      over: (w, h) => box(-w * .035, -h * .44, w * .07, h * .94) + box(-w / 2, -h * .06, w, h * .025)}),
  rose: kind("Rose window", "light", .12, .213, (p, w, h, n) => {
    p.fill(oval(0, 0, w / 2, h / 2) + oval(0, 0, w * .44, h * .44), .9, .5);
    p.glass(KINDS.rose.light(w, h, n));
    p.led(oval(0, 0, w / 2, h / 2), .6, .4);
  }, {
    glow: true, rigid: true, count: [5, 8, 16], light: (w, h, n) => times(n, i => {
      const a = i / n * TAU, b = TAU / n * .42, q = (z, r) => at(z, w * r, 0, 0, h * r);
      return M(...q(a, .13)) + Q(...q(a - b * 1.1, .24), ...q(a - b * .55, .4))
          + Q(...q(a, .47), ...q(a + b * .55, .4)) + Q(...q(a + b * 1.1, .24), ...q(a, .13)) + "Z";
    }).join("") + oval(0, 0, w * .09, h * .09)
  }),
  gem: kind("Gem", "light", .05, .12, (p, w, h) => {
    p.g.save();
    p.g.scale(1.22, 1.16);
    p.fill(KINDS.gem.light(w, h), .9, .35);
    p.g.restore();
    p.glass(KINDS.gem.light(w, h));
    p.line(KINDS.gem.facet(w, h), .35, .25);
  },
      {glow: true, rigid: true,
      light: (w, h) =>
      poly([[0, -h / 2], [w / 2, -h * .2], [w / 2, h * .2], [0, h / 2], [-w / 2, h * .2], [-w / 2, -h * .2]]),
      facet: (w, h) =>
      poly([[0, -h * .26], [w * .24, -h * .1], [w * .24, h * .1], [0, h * .26], [-w * .24, h * .1],
      [-w * .24, -h * .1]])}),
  crystal: kind("Crystals", "light", .1, .16, (p, w, h) => {
    p.glass(KINDS.crystal.light(w, h), .8);
  }, {
    glow: true, rigid: true, base: true,
        light: (w, h) =>
        [[-.32, .55, -.3], [-.14, .85, -.1], [.08, 1, .05], [.27, .7, .22], [.42, .42, .4]].map(([x, k, a]) => {
      const b = h / 2, q = w * .1, X = x * w * .8, Y = b - k * h, t = X + a * w * .3;
      return poly([[X - q, b], [t - q * 1.1, Y + k * h * .28], [t + q * .1, Y], [t + q * 1.1, Y + k * h * .24],
          [X + q, b]]);
    }).join("")
  }),
  // a wooden pole with an arm and a brace; a lantern hangs from the end of the arm
  post: kind("Lantern post", "build", .05, .35, (p, w, h) => {
    const t = Math.min(w * .16, h * .04), x = -w / 2 + t, y = -h / 2 + t;
    p.fill(box(x - t / 2, -h / 2, t, h) + box(x - t, h / 2 - t * 1.4, t * 2, t * 1.4), .85, .35);
    p.fill(box(x - t, y, w - t * .6, t * .7), .95, .45);
    p.line(M(x, y + w * .5) + L(x + w * .45, y + t * .5), .7, .3);
  }),
  // logs and flames in a ring of stones, with its warm light on the ground around it
  campfire: kind("Campfire", "light", .07, .1, (p, w, h) => {
    const {g} = p, q = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    q.addColorStop(0, p.mask ? "rgba(255,190,120,.3)" : "rgba(255,140,50,.34)");
    q.addColorStop(1, "rgba(255,120,40,0)");
    g.save();
    g.translate(0, h * .4);
    g.scale(w * 1.5, h * .42);
    g.fillStyle = q;
    g.fillRect(-1, -1, 2, 2);
    g.restore();
    dyed(p, [120, 80, 52], () => {
      for (const s of [-1, 1])
        p.fill(poly([[-s * w * .34, h * .42], [-s * w * .3, h * .3], [s * w * .2, h * .12], [s * w * .24, h * .2]]), .7, .4);
    });
    const was = p.tint;
    for (const [k, c] of [[1, [255, 120, 30]], [.66, [255, 180, 60]], [.36, [255, 236, 170]]]) {
      p.tint = c;
      g.save();
      g.translate(0, h * .34 * (1 - k));
      g.scale(k, k);
      p.glass(KINDS.campfire.light(w, h));
      g.restore();
    }
    p.tint = was;
    for (let i = 0; i < 7; i++)
      p.fill(oval((i / 6 - .5) * w * .92, h * (.4 + .05 * Math.sin(i / 6 * Math.PI)), w * .085, h * .06), .6, .25);
  }, {glow: true, rigid: true, base: true,
    light: (w, h) => M(-w * .24, h * .34) + Q(-w * .34, h * .08, -w * .13, -h * .1) + Q(-w * .1, h * .02, -w * .05, h * .02)
        + Q(-w * .08, -h * .28, w * .06, -h * .5) + Q(w * .02, -h * .22, w * .14, -h * .08)
        + Q(w * .17, -h * .14, w * .18, -h * .2) + Q(w * .34, h * .1, w * .22, h * .34) + "Z"}),
  lantern: kind("Lantern", "light", .04, .12, (p, w, h) => {
    p.line(M(0, -h / 2) + L(0, -h * .3), .8, .35);
    p.fill(poly([[-w * .2, -h * .3], [w * .2, -h * .3], [w * .42, -h * .16], [-w * .42, -h * .16]])
        + box(-w * .36, h * .36, w * .72, h * .06),
        .9, .5);
    p.glass(KINDS.lantern.light(w, h));
  },
      {glow: true, rigid: true, hang: true,
      light: (w, h) => M(-w * .36, -h * .15) + Q(-w * .52, h * .12, -w * .3, h * .36) + L(w * .3, h * .36)
      + Q(w * .52, h * .12, w * .36, -h * .15) + "Z",
      over: (w, h) => box(-w * .02, -h * .15, w * .04, h * .5)}),
  orb: kind("Glass ball", "light", .05, .089, (p, w, h) => {
    p.fill(oval(0, 0, w / 2, h / 2) + oval(0, 0, w * .44, h * .44), .9, .4);
    p.glass(oval(0, 0, w * .44, h * .44));
  }, {glow: true, rigid: true, light: (w, h) => oval(0, 0, w * .44, h * .44)}),
  star: kind("Star", "light", .07, .124, (p, w, h, n) => {
    p.glass(KINDS.star.light(w, h, n));
  }, {
    glow: true, rigid: true, count: [4, 5, 12], light: (w, h, n) => poly(times(2 * n, i => {
      const k = i % 2 ? n < 5 ? .16 : .21 : .5;
      return at(i / n * Math.PI, w * k, 0, 0, h * k);
    }))
  }),
  tube: kind("Light tube", "light", .012, .3, (p, w, h) => {
    p.fill(box(-w, -h / 2, w * 2, h), .4);
    p.glass(KINDS.tube.light(w, h));
  }, {glow: true, light: (w, h) => box(-w / 2, -h * .48, w, h * .96)}),
  bulbs: kind("String of lights", "light", .4, .1, (p, w, h, n) => {
    p.line(M(-w / 2, -h / 2) + Q(0, h * 1.4, w / 2, -h / 2), .7, .3);
    p.glass(KINDS.bulbs.light(w, h, n, p.u));
  }, {
    glow: true, hang: true, rig: true, count: [3, 12, 40], spots: (w, h, n, u = 4) => times(n, i => {
      const v = (i + .5) / n;
      return [(v - .5) * w, -h / 2 + 4 * v * (1 - v) * h * .95 + u * .55, u * .68];
    }), light: (w, h, n, u) => KINDS.bulbs.spots(w, h, n, u).map(([x, y, r]) => oval(x, y, r, r * 1.1)).join("")
  }),
  // Real lamps have a dark metal case with lighter edges, whatever the stage around them is made of.
  // a rail on two feet, with a row of little heads that each tilt in their own fork; the lenses move, see rig.js
  bar: kind("LED bar", "light", .15, .05, (p, w, h, n) => {
    const r = KINDS.bar.r(n, w, h), y = -h * .14, c = times(n, i => KINDS.bar.at(i, n, w));
    for (const s of [-1, 1])
      p.case(
          poly([[s * w * .3 - h * .42, h * .5], [s * w * .3 + h * .42, h * .5], [s * w * .3 + h * .2, h * .3],
          [s * w * .3 - h * .2, h * .3]]),
          0);
    p.case(box(-w / 2, h * .06, w, h * .28), 1).case(box(-w / 2, h * .06, w, h * .05), 2);
    p.case(c.map(x => box(x - r * 1.12, y, r * .24, h * .26) + box(x + r * .88, y, r * .24, h * .26)).join(""), 2);
    p.case(c.map(x => oval(x, y, r)).join(""), 0).edge(c.map(x => oval(x, y, r)).join(""));
  },
      {rig: true, rigid: true, base: true, count: [4, 10, 20], at: (i, n, w) => ((i + .5) / n - .5) * w * .97,
      r: (n, w, h) => Math.min(h * .32, w * .97 / n * .4)}),
  // a wide flat lamp in a bracket, with a tube and rows of LEDs behind a grille
  strobe: kind("Strobe", "light", .042, .046, (p, w, h) => {
    p.case(box(-w * .06, -h * .5, w * .12, h * .2), 2).case(box(-w * .47, -h * .33, w * .94, h * .06)
        + box(-w * .5, -h * .33, w * .05, h * .45) + box(w * .45, -h * .33, w * .05, h * .45),
        1);
    p.case(box(-w * .43, -h * .2, w * .86, h * .66), 0).edge(box(-w * .43, -h * .2, w * .86, h * .66));
    if (!p.mask) {
      p.g.fillStyle = "#39415a";
      p.g.fill(new Path2D(box(-w * .38, -h * .12, w * .76, h * .5)));
      p.g.fillStyle = "#8791ad";
      p.g.fill(new Path2D(box(-w * .36, h * .1, w * .72, h * .06)));
    }
    p.edge(times(7, i => M(w * (-.33 + .11 * i), -h * .12) + L(w * (-.33 + .11 * i), h * .38)).join(""), "#1a1e2a");
  }, {rig: true, rigid: true, hang: true}),
  blinder: kind("Blinder", "light", .04, .056, (p, w, h, n) => {   // big round lamps next to each other in a bracket
    p.case(box(-w * .05, -h * .5, w * .1, h * .18), 2).case(box(-w * .5, -h * .36, w, h * .05)
        + box(-w * .5, -h * .36, w * .045, h * .5) + box(w * .455, -h * .36, w * .045, h * .5),
        1);
    p.case(box(-w * .45, -h * .26, w * .9, h * .74), 0).edge(box(-w * .45, -h * .26, w * .9, h * .74));
    for (const [x, y, r] of KINDS.blinder.cells(w, h, n)) {
      p.dark(oval(x, y, r));
      if (!p.mask) {
        const g = p.g.createRadialGradient(x - r * .3, y - r * .3, 0, x, y, r);
        g.addColorStop(0, "#8d8678");
        g.addColorStop(.6, "#4d4a48");
        g.addColorStop(1, "#262529");
        p.g.fillStyle = g;
        p.g.fill(new Path2D(oval(x, y, r * .88)));
      }
      p.edge(oval(x, y, r));
    }
  }, {
    rig: true, rigid: true, hang: true, count: [1, 2, 8], cells: (w, h, n) => {
      const W = w * .86, H = h * .68, c = Math.max(1, Math.min(n, Math.round(Math.sqrt(n * W / H)))),
          k = Math.ceil(n / c), r = Math.min(W / c, H / k) * .46;
      return times(n, i => [((i % c + .5) / c - .5) * W, h * .11 + ((Math.floor(i / c) + .5) / k - .5) * H, r]);
    }
  }),
  // a cable from one side to the other, with big bulbs hanging from it on cords of their own length
  balls: kind("LED bulbs", "light", .3, .2, (p, w, h, n) => {
    p.line(M(-w / 2, -h / 2) + Q(0, h * .02, w / 2, -h / 2), .75, .28);
    for (const [x, y, r, tx, ty, s, c] of KINDS.balls.spots(w, h, n, 0, p.o)) {
      p.line(M(tx, ty) + L(x - s * r, y - c * r), .6, .18);
      const q =
          [[-.36, -1.5], [.36, -1.5], [.36, -.88], [-.36, -.88]].map(([a, b]) => [x + (a * c + b * s) * r,
          y + (b * c - a * s) * r]);
      p.case(M(...q[0]) + L(...q[1]) + L(...q[2]) + L(...q[3]) + "Z", 2);
      p.glass(oval(x, y, r), .5);
    }
  }, {
    rig: true, rigid: true, hang: true, count: [2, 8, 24], spots: (w, h, n, u, o = {}) => {
      const a = (o.turn || 0) * Math.PI / 180, s = Math.sin(a) * (o.flip ? -1 : 1), c = Math.cos(a);
      return times(n, i => {
        const r = Math.min(w / n * .2, h * .075), v = (i + .5) / n, x = (v - .5) * w,
            y = -h / 2 + 4 * v * (1 - v) * h * .26, l = r * 2 + (h * .5 - r * 3) * (.1 + .9 * rnd(i * 5 + 2));
        return [x + s * l, y + c * l, r, x, y, s, c];
      });
    }
  }),
  chandelier: kind("Chandelier", "light", .2, .24, (p, w, h, n) => {
    p.line(M(0, -h / 2) + L(0, h * .1), .9, .4);
    for (const [y, a] of [[.18, .48], [-.06, .3]]) {
      p.line(oval(0, h * y, w * a, h * .07), 1, .5);
      for (const s of [-1, 1])
        p.line(M(0, -h * .34) + Q(s * w * a * .3, h * (y - .06), s * w * a, h * y), .7, .28);
    }
    p.fill(oval(0, h * .3, w * .05, h * .1), .9, .5);
    p.glass(KINDS.chandelier.light(w, h, n));
  }, {
    glow: true, rigid: true, hang: true, count: [6, 14, 26], light: (w, h, n) => {
      const a = Math.round(n * .62), f = (m, y, r) => times(m, i => {
        const q = (i + .5) / m * TAU, x = Math.cos(q) * w * r, z = Math.sin(q) * h * .07;
        return M(x - w * .013, h * y + z)
            + Q(x - w * .018, h * (y - .07) + z, x, h * (y - .12) + z, x + w * .018, h * (y - .07) + z, x + w * .013,
            h * y + z)
            + "Z";
      }).join("");
      return f(a, .18, .48) + f(n - a, -.06, .3) + oval(0, h * .3, w * .03, h * .06);
    }
  }),
  moon: kind("Moon", "light", .14, .249, (p, w, h) => {
    p.glass(oval(0, 0, w / 2, h / 2), .9);
    if (!p.mask)
      for (const [x, y, r] of [[-.16, -.12, .1], [.14, .05, .14], [-.08, .2, .07], [.2, -.22, .06]]) {
        p.g.fillStyle = "rgba(0,0,0,.14)";
        p.g.fill(new Path2D(oval(x * w, y * h, r * w, r * h)));
      }
  }, {glow: true, rigid: true, light: (w, h) => oval(0, 0, w / 2, h / 2)}),
};
export const GROUPS = [["light", "Lights"], ["build", "Buildings"], ["nature", "Plants and nature"],
    ["tech", "Technique"], ["back", "Background"]];
// 0 at the back, 1 in the middle, 2 in front of whoever plays
export const depth = o => o.layer ?? (KINDS[o.type].group === "back" ? 0 : 1);
// How far away: 1 in the distance, 0 as sharp as the stage, -1 right in front of you. Without a choice of its own the
// place in the picture decides, so every stage gets a front, a middle and a back.
const FAR = {hills: .75, woods: .6, ferris: .6};
export const far = o => o.far ?? (KINDS[o.type].screen || KINDS[o.type].spot || KINDS[o.type].glow ? 0
    : FAR[o.type] ?? (o.layer > 1 && KINDS[o.type].group === "nature" ? -.5
      : o.layer === 0 && KINDS[o.type].group === "build" ? .3 : 0));
export const has = t => Object.hasOwn(KINDS, t), amount = o => {
  const c = KINDS[o.type].count;
  return c ? lim(o.count ?? c[1], c[0], c[2]) : 0;
};

export function paint(g, o, w, h, u, k, mask) {             // one part, with its middle at the origin of g
  const p = new Pen(g, mask, w, h, u, o, k);
  g.save();
  KINDS[o.type].draw(p, w, h, amount(o));
  g.restore();
}

export const lightOf = (o, w, h, u) => new Path2D(KINDS[o.type].light(w, h, amount(o), u));
