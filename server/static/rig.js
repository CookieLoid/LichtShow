// The other lights on the stage: LED bars whose little heads all shine and tilt on their own, strobes, blinders and LED bulbs. The server decides what
// every kind does (see fixtures.py); here they are drawn. Their colours come from your lamps, their brightness from the show.
import {KINDS, amount, paint} from "./decor.js";
import {lite} from "./pace.js";
const TAU = Math.PI * 2, lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), frac = x => x - Math.floor(x),
    rnd = i => {
  const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
const soft = p => .5 + .5 * Math.cos(TAU * p),
    NAMES = ["tide", "breath", "rise", "run", "swap", "wave", "meter", "fan", "split", "solo"], WARM = "255,196,128";
const NOTHING = [0, 0, 20, 0, 0, 0, 0, 0, 0, 0];

// One little head: how bright (0 to 1) and how far it leans off its place (-1 to 1). u: its place on its own bar, U: on the whole stage, b: beats, q: how far a build-up is.
const FIGURES = {
  tide: (u, U, i, b) => [.2 + .8 * soft(b / 16 - U) ** 1.5, .3 * Math.sin(TAU * (b / 16 - U))],
  breath: (u, U, i, b) => {
    const m = Math.abs(U - .5);
    return [.3 + .7 * soft(b / 8 - m), .25 * Math.sin(TAU * (b / 16 - m))];
  },
  rise: (u, U, i, b, q) => {
    const m = Math.abs(u - .5) * 2;
    return [m <= q ** .8 ? .55 + .45 * (1 - frac(b)) : .06, .3 * (1 - q) * Math.sin(TAU * (b / 8 - U))];
  },
  run: (u, U, i, b) => [.1 + .9 * (1 - frac(b / 2 - U)) ** 3, .22 * Math.sin(TAU * (b / 8 - U))],
  swap: (u, U, i, b) => (Math.floor(b) + i) % 2 ? [.12, -.22] : [.35 + .65 * (1 - frac(b)) ** 1.5, .22],
  wave: (u, U, i, b) => [.65 + .2 * (1 - frac(b)), .5 * Math.sin(TAU * (b / 4 - 1.5 * U))],
  meter: (u, U, i, b) => [Math.abs(u - .5) * 2 < .15 + (1 - frac(b)) ** 1.6 ? .9 : .08, .15 * Math.sin(TAU * b / 8)],
  fan: (u, U, i, b) => [.6 + .4 * (1 - frac(b)) ** 2, .55 * Math.sin(TAU * b / 8) * Math.cos(Math.PI * u)],
  solo: (u, U, i, b) => {
    const m = Math.floor(b / 4), f = frac(b / 4), g = Math.min(1, Math.min(f, 1 - f) * 5),
        w = j => rnd(j * 17 + i * 5.3) * 2 - 1;
    return [.3 + .7 * (1 - frac(b / 2 + rnd(i * 3 + m))) ** 2,
        .62 * g * w(m) + .18 * (1 - g) * Math.sin(TAU * (b / 8 - U))];
  },
  split: (u, U, i, b) => (U < .5) === (Math.floor(b / 2) % 2 === 0) ? [.35 + .65 * (1 - frac(b)), .3] : [.1, -.2],
};

// A beam does not stop in the middle of the air: how many times as long it must be to leave the picture. Three times at most, for a beam that points
// straight at you has hardly any length.
export function reach(x, y, ex, ey, w, h) {
  const a = ex - x, b = ey - y, t = Math.min(a ? ((a > 0 ? w : 0) - x) / a : 9, b ? ((b > 0 ? h : 0) - y) / b : 9);
  return Math.min(3, Math.max(1, t * 1.04));
}

export class Rig {
  constructor() {
    Object.assign(this,
        {v: NOTHING, to: null, k: 0, t: 0, b: 0, heads: new Map(), list: [], blind: 0, flash: 0, club: null});
  }

  step(dt, e, move, hang, fresh) {         // fresh: is the show on?
    const s = Math.min(dt, 60) / 1000, to = fresh && e.rig || null;
    this.t += s * (move || .15);
    this.b = e.sway;
    this.move = move;
    const near = (a, b, t) => a + (b - a) * (1 - Math.exp(-s / t)), T = to || NOTHING;
    this.v = T.map((x, i) => [1, 2, 8, 9].includes(i) ? near(this.v[i], x, .05) : x);
    const calm = move < 1;
    // whoever asks for less motion gets no strobes, and blinders that open slowly
    this.blind = near(this.blind, T[6] / 100 * (calm ? .4 : 1), calm ? .3 : T[7] ? .06 : .012);
    // the strobes run on the real beat, not on the smooth clock of the movements
    const beat = (e.beat || 0) + Math.min(.4, (performance.now() - (e.at || 0)) / 1000) * (e.bpm || 120) / 60;
    this.n = Math.floor(beat * T[3]);
    this.on = !calm && T[3] ? Math.exp(-frac(beat * T[3]) / T[3] * 60 / (e.bpm || 120) / .045) * T[4] / 100 : 0;
    this.q = e.q;
    this.gain = lim(.3 + 2.2 * e.calm);
    this.cols = e.was.length ? e.was.map(o => o.c) : [[255, 255, 255]];
    const N = this.cols.length, at = U => {
      const c = this.cols[lim(Math.floor(U * N), 0, N - 1)], m = Math.max(...c, 1);
      return c.map(x => Math.round(x / m * 255)).join();
    };
    this.flash = 0;
    let j = 0;
    const strobes = this.list.filter(p => p.o.type === "strobe").length;
    for (const p of this.list) {
      const U = p.U, type = p.o.type;
      if (type === "bar") {
        const n = p.n, f = FIGURES[NAMES[this.v[0]]] || FIGURES.tide, id = p.id,
            h = this.heads.get(id) || this.heads.set(id, []).get(id), wide = p.W / p.span;
        p.c = [at(U - wide * .25), at(U + wide * .25)];
        p.L = h;
        h.length = n;
        for (let i = 0; i < n; i++) {
          const u = (i + .5) / n, V = lim(U + (u - .5) * wide), [l, d] = f(u, V, i, this.b, this.q),
              o = h[i] || (h[i] = {v: 0, a: .2}),
              want = hang ? .25 : lim(this.v[2] / 100 + d * (calm ? .4 : 1), -.12, 1);
          o.v = near(o.v, l * this.v[1] / 100 * this.gain, calm ? .25 : l > o.v ? .012 : .05);
          o.a += lim(want - o.a, -1.6 * s, 1.6 * s);          // little motors with a top speed
        }
      } else if (type === "strobe") {
        const mine = T[5] ? rnd(this.n * 7 + j * 3) > .4 : strobes < 2 || (this.n + j) % 2 === 0;
        p.v = mine ? this.on : 0;
        this.flash = Math.max(this.flash, p.v);
        j++;
      } else if (type === "blinder") p.v = this.blind;
      else p.c = at(U);
    }
  }

  // --- what you see of the lamps themselves ----------------------------------------
  put(g, p) {
    if (p.run && p.pose)
      p.pose(g);
    else {
      g.translate(p.X, p.Y);
      g.rotate(p.R);
      if (p.flip)
        g.scale(-1, 1);
    }
  }

  glare(g, x, y, r, c, a, core = .5) {
    if (a < .012 || r < 1)
      return;
    const q = g.createRadialGradient(x, y, 0, x, y, r);
    q.addColorStop(0, `rgba(255,255,255,${Math.min(1, core * a)})`);
    q.addColorStop(.16, `rgba(${c},${Math.min(1, .55 * a)})`);
    q.addColorStop(.5, `rgba(${c},${.14 * a})`);
    q.addColorStop(1, `rgba(${c},0)`);
    g.fillStyle = q;
    g.fillRect(x - r, y - r, 2 * r, 2 * r);
  }

  draw(g, front, dim = 0) {
    for (const p of this.list) {
      if (p.layer > 1 !== front)
        continue;
      const {W, H, n} = p, type = p.o.type, k = 1 - dim;
      g.save();
      this.put(g, p);
      g.globalCompositeOperation = "lighter";
      if (type === "bar" && p.L) {
        const r = KINDS.bar.r(n, W, H), y = -H * .14;
        g.globalCompositeOperation = "source-over";
        // a head that looks up shows the edge of its lens; one that leans over the crowd shows all of it
        p.L.forEach((o, i) => {
          const v = o.v * k, T = Math.max(0, o.a) * 1.15, x = KINDS.bar.at(i, n, W), Y = y - r * .5 * Math.cos(T),
              q = r * (.24 + .56 * Math.sin(T)), c = p.c[i * 2 < n ? 0 : 1];
          g.fillStyle = "#0a0c13";
          g.beginPath();
          g.ellipse(x, Y, r * .84, q, 0, 0, TAU);
          g.fill();
          if (v < .02)
            return;
          g.fillStyle = `rgba(${c},${.3 + .7 * v})`;
          g.beginPath();
          g.ellipse(x, Y, r * .74, q * .88, 0, 0, TAU);
          g.fill();
          g.fillStyle = `rgba(255,255,255,${.85 * v})`;
          g.beginPath();
          g.ellipse(x, Y, r * .4, q * .46, 0, 0, TAU);
          g.fill();
        });
        g.globalCompositeOperation = "lighter";
        for (const s of [0, 1]) {
          let v = 0, a = 0;
          for (let i = 0; i < n; i++)
            if ((i * 2 < n ? 0 : 1) === s) {
              v += p.L[i].v / n * 2;
              a += Math.max(0, p.L[i].a) / n * 2;
            }
          v *= k;
          if (v < .02)
            continue;
          g.save();
          g.translate((s - .5) * W / 2, y - r * .5);
          g.scale(1, lim(H * 2.4 / W, .15, 1));
          this.glare(g, 0, 0, W * .4 * (.7 + .7 * a), p.c[s], v * (.3 + .6 * a), .1);
          g.restore();
        }          // the more it looks at you, the more it glares
      } else if (type === "strobe" && p.v > .02) {
        const v = p.v * k;
        g.fillStyle = `rgba(236,242,255,${v})`;
        g.fillRect(-W * .38, -H * .12, W * .76, H * .5);
        g.save();
        g.translate(0, H * .13);
        g.scale(1, .7);
        this.glare(g, 0, 0, W * 1.5, "214,228,255", v, .9);
        g.restore();
      } else if (type === "blinder" && p.v > .01) {
        // a filament that is not fully open is more orange
        const v = p.v * k, warm = v > .6 ? "255,222,178" : v > .25 ? WARM : "255,150,70";
        for (const [x, y, r] of KINDS.blinder.cells(W, H, n)) {
          g.fillStyle = `rgba(${warm},${lim(.25 + v)})`;
          g.beginPath();
          g.arc(x, y, r * .86, 0, TAU);
          g.fill();
          g.fillStyle = `rgba(255,250,240,${v})`;
          g.beginPath();
          g.arc(x, y, r * .55, 0, TAU);
          g.fill();
        }
        this.glare(g, 0, H * .11, Math.max(W, H) * (1.2 + 2 * v), WARM, v, .6);
      } else if (type === "balls" || type === "bulbs") {
        const on = this.v[8] / 100 * this.gain, sp = this.v[9] / 100 * this.gain * (this.move < 1 ? 0 : 1),
            tick = Math.floor(this.b * 4);
        KINDS[type].spots(W, H, n, p.u, p.o).forEach(([x, y, r], i) => {
          const own = .6 + .4 * Math.sin(this.t * (.5 + .5 * rnd(i + p.id)) + 9 * rnd(i * 3 + p.id)),
              hit = rnd(tick * 13 + i * 7 + p.id) > .72 ? (1 - frac(this.b * 4)) * sp : 0,
              v = lim(Math.max(on * own, hit)) * k;
          if (v < .02)
            return;         // every bulb has its own quiet breath
          const c = hit > on * own ? "240,244,255" : i % 3 ? WARM : p.c;
          g.fillStyle = `rgba(${c},${.2 + .8 * v})`;
          g.beginPath();
          g.arc(x, y, r, 0, TAU);
          g.fill();
          g.fillStyle = `rgba(255,248,232,${.7 * v})`;
          g.beginPath();
          g.arc(x, y, r * .5, 0, TAU);
          g.fill();
          this.glare(g, x, y, r * 4.2, c, v * .6, .15);
        });
      }
      g.restore();
    }
  }

  // --- the beams of the bars: up into the smoke, or leaning over the crowd ----------------
  // every head has a narrow beam of its own, bright in the middle and soft at the sides, that thins out in the smoke
  beams(b, cx, floor, w, h) {
    const eye = floor - .34 * h, S = h * .78;
    for (const p of this.list) {
      if (p.o.type !== "bar" || !p.L)
        continue;
      const C = Math.cos(p.R), D = Math.sin(p.R), n = p.n, r = KINDS.bar.r(n, p.W, p.H), hw = r * .62,
          bins = new Map();
      for (let i = 0; i < n; i++) {
        const o = p.L[i];
        if (o.v < .03)
          continue;
        const T = Math.max(-.12, o.a * 1.15), up = Math.cos(T), z = Math.max(0, Math.sin(T)),
            x = KINDS.bar.at(i, n, p.W), y = -p.H * .14 - r * .5 * up, X = p.X + C * x - D * y,
            Y = p.Y + D * x + C * y, k = 2.4 / (2.4 - Math.min(1.6, z * 1.75));
        let ex = cx + (X - cx + D * up * S) * k, ey = eye + (Y - eye - C * up * S) * k, wide = (hw + h * .011) * k;
        const t = reach(X, Y, ex, ey, w, h);
        ex = X + (ex - X) * t;
        ey = Y + (ey - Y) * t;
        wide = hw + (wide - hw) * t;
        const l = Math.hypot(ex - X, ey - Y) || 1, nx = -(ey - Y) / l, ny = (ex - X) / l;
        const key = (i * 2 < n ? 0 : 3) + (o.v > .66 ? 2 : o.v > .3 ? 1 : 0),
            q = bins.get(key)
            || bins.set(key,
            {d: [new Path2D(), new Path2D(), new Path2D(), new Path2D()], x: 0, y: 0, X: 0, Y: 0, v: 0, m: 0})
            .get(key);
        q.d.forEach((d, j) => {
          const f = [1, .7, .42, .18][j], a = hw * (.5 + .5 * f), e = wide * f;
          d.moveTo(X - nx * a, Y - ny * a);
          d.lineTo(X + nx * a, Y + ny * a);
          d.lineTo(ex + nx * e, ey + ny * e);
          d.lineTo(ex - nx * e, ey - ny * e);
          d.closePath();
        });
        q.m++;
        q.v += o.v;
        q.x += ex;
        q.y += ey;
        q.X += X;
        q.Y += Y;
      }
      for (const [key, q] of bins) {
        const m = q.m, c = p.c[key < 3 ? 0 : 1], few = lite(), a = q.v / m * (few ? .38 : .2),
            G = b.createLinearGradient(q.X / m, q.Y / m, q.x / m, q.y / m);
        G.addColorStop(0, `rgba(${c},${a})`);
        G.addColorStop(.25, `rgba(${c},${a * .6})`);
        G.addColorStop(.65, `rgba(${c},${a * .2})`);
        G.addColorStop(1, `rgba(${c},${a * .08})`);
        b.fillStyle = G;
        for (const d of few ? [q.d[1], q.d[3]] : q.d)
          b.fill(d);
      }
    }
  }

  hall(g, w, h, dim = 0) {                 // what a blinder and a strobe do to the whole hall
    const has = t => this.list.some(p => p.o.type === t), v = has("blinder") ? this.blind * (1 - dim) : 0;
    if (v > .02) {
      const q = g.createLinearGradient(0, h * .62, 0, h);
      q.addColorStop(0, `rgba(${WARM},0)`);
      q.addColorStop(1, `rgba(${WARM},${.13 * v})`);
      g.save();
      g.globalCompositeOperation = "lighter";
      g.fillStyle = q;
      g.fillRect(0, h * .62, w, h * .38);
      g.restore();
    }       // it lights up the crowd, not the stage behind it
    if (this.flash > .05) {
      g.fillStyle = `rgba(225,232,255,${.07 * this.flash * (1 - dim)})`;
      g.fillRect(0, 0, w, h);
    }
  }

  // --- where they are ---------------------------------------------------------------
  of(P) {                                  // the lights among the parts of a stage
    if (this.key === P.all) return;
    this.key = P.all;
    this.list =
        P.all.filter(p => p.K.rig && !p.o.lamp).map(p => Object.assign(p,
        {n: amount(p.o), id: p.i * 2 + (p.m ? 1 : 0), U: lim((p.X - P.G.X(0)) / P.G.W), span: P.G.W, u: P.G.H / 100,
        pose: p.run ? g => P.pose(g, p.run) : null}))
        .sort((a, b) => a.X - b.X);
  }

  // the club is built in: its lights hang between the spots, and the bars stand at the back of the stage
  inClub(w, h, top, back, floor, edge, gap, s, k) {
    const key = [w, h, top, back, floor, k].join();
    if (this.key === key)
      return;
    this.key = key;
    this.list = [];
    let id = 900;
    const add = (type, x, y, W, H, R = 0, count) => {
      const o = {type, w: 1, h: 1, count}, K = KINDS[type],
          p = {o, K, X: x, Y: y, W, H, R, flip: false, layer: 1, n: amount(o), id: id++, U: x / w, span: w,
          u: h / 100},
          m = Math.ceil(W * .3),
          c = Object.assign(document.createElement("canvas"),
          {width: Math.ceil((W + 2 * m) * k), height: Math.ceil((H + 2 * m) * k)}),
          g = c.getContext("2d");
      g.scale(k, k);
      g.translate(W / 2 + m, H / 2 + m);
      paint(g, o, W, H, h / 100, k, false);
      p.pic = c;
      p.m = m;
      this.list.push(p);
    };
    const z = Math.min(gap * .44, 38 * s), at = i => edge + gap * i, y = top - 16 * s;
    for (const i of [1, 7]) add("blinder", at(i), y + z * .4, z, z * .8, 0, 2);
    for (const i of [3, 5]) add("strobe", at(i), y + z * .33, z, z * .66);
    const W = Math.min(w * .15, 175 * s), H = W * .19;
    for (const x of [.2, .35, .65, .8])
      add("bar", w * x, back + (floor - back) * .3 - H / 2, W, H, 0, w < 520 ? 7 : 10);
    this.list.sort((a, b) => a.X - b.X);
  }

  bodies(g) {
    for (const p of this.list)
      if (p.pic)
        g.drawImage(p.pic, p.X - p.W / 2 - p.m, p.Y - p.H / 2 - p.m, p.W + 2 * p.m, p.H + 2 * p.m);
  }
}
