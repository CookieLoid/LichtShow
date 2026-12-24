// What nobody expects: after some hours of show a stage can catch fire. It starts small, eats its way from part to part, leaves a skeleton of scaffolding and
// ends in thick smoke. When that clears, the stage that comes after it stands there. Only the picture burns; your lamps just follow the music.
// Everything follows from the seconds since the first flame, so every screen in the house shows the same fire.
import {paint} from "./decor.js";

export const SWAP = 47, END = 62;
const FULL = 43, TAU = Math.PI * 2, MW = 256, MH = 144;
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), luck = i => {
  const v = Math.sin(i * 91.7 + 4.1) * 43758.5453;
  return v - Math.floor(v);
}, ease = x => {
  x = lim(x);
  return x * x * (3 - 2 * x);
};
const make = (w, h) => Object.assign(document.createElement("canvas"),
    {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});

let tongue = null, puff = null;

function sprites() {
  if (tongue) return;
  tongue = make(72, 168);
  let g = tongue.getContext("2d");
  for (const [m, c, b] of [[1, "rgba(255,74,10,.55)", 7], [.7, "rgba(255,140,26,.75)", 5],
      [.42, "rgba(255,226,140,.95)", 4]]) {
    const H = 140 * m, W = 22 * m;
    g.filter = `blur(${b}px)`;
    g.fillStyle = c;
    g.beginPath();
    g.moveTo(36, 156 - H);
    g.bezierCurveTo(36 + W * .3, 156 - H * .66, 36 + W * 1.25, 156 - H * .42, 36 + W * .8, 156 - H * .1);
    g.quadraticCurveTo(36, 156 + 6 * m, 36 - W * .8, 156 - H * .1);
    g.bezierCurveTo(36 - W * 1.25, 156 - H * .42, 36 - W * .1, 156 - H * .6, 36, 156 - H);
    g.fill();
  }
  g.filter = "none";
  g.globalCompositeOperation = "destination-out";
  const low = g.createLinearGradient(0, 118, 0, 164);
  low.addColorStop(0, "rgba(0,0,0,0)");
  low.addColorStop(1, "#000");
  g.fillStyle = low;
  g.fillRect(0, 118, 72, 50);          // no hard foot: a flame grows out of what burns
  puff = make(128, 128);
  g = puff.getContext("2d");
  for (let i = 0; i < 9; i++) {
    const a = i * 2.4, r = i ? 20 : 0, x = 64 + Math.cos(a) * r, y = 64 + Math.sin(a) * r,
        q = g.createRadialGradient(x, y, 0, x, y, 42);
    q.addColorStop(0, "rgba(255,255,255,.2)");
    q.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = q;
    g.fillRect(0, 0, 128, 128);
  }
}

let smokes = {};
const smoke = c => {
  if (smokes[c])
    return smokes[c];
  sprites();
  const k = smokes[c] = make(128, 128), g = k.getContext("2d");
  g.drawImage(puff, 0, 0);
  g.globalCompositeOperation = "source-in";
  g.fillStyle = c;
  g.fillRect(0, 0, 128, 128);
  return k;
};

// One flame that stands at x, y; t: the clock, seed: so that no two move alike
export function flame(g, x, y, h, t, seed = 0, a = 1) {
  sprites();
  const f = .82 + .1 * Math.sin(t * 11 + seed * 7) + .08 * Math.sin(t * 17.3 + seed * 3), H = h * f * 1.2,
      W = h * .52 * (1.1 - .2 * f);
  g.save();
  g.globalCompositeOperation = "lighter";
  g.globalAlpha = lim(a);
  g.translate(x, y);
  g.transform(1, 0, .13 * Math.sin(t * 5.1 + seed * 5) + .06 * Math.sin(t * 13 + seed), 1, 0, 0);
  g.drawImage(tongue, -W / 2, -H * .93, W, H);
  g.restore();
}

export class Blaze {
  // P: the podium as it stands; every part gets the moment at which the fire reaches it
  constructor(P) {
    sprites();
    const {w, h, floor} = P, m = make(MW, MH), g = m.getContext("2d", {willReadFrequently: true}), c = make(MW, MH),
        k = c.getContext("2d"), kx = MW / w, ky = MH / h, ox = .69, oy = .5;
    this.P = P;
    this.size = [w, h, floor].join();
    for (const p of P.all) {
      if (p.K.group === "back")
        continue;
      const far = Math.min(1, Math.hypot((p.X / w - ox) * 1.15, (p.Y / h - oy) * .8) / .85),
          v = Math.round(255 * lim(.86 * far + .14 * luck(p.i + 3)));
      k.setTransform(1, 0, 0, 1, 0, 0);
      k.globalCompositeOperation = "source-over";
      k.clearRect(0, 0, MW, MH);
      k.setTransform(kx, 0, 0, ky, 0, 0);
      k.save();
      P.put(k, p);
      if (p.K.path) {
        k.fillStyle = "#fff";
        k.fill(new Path2D(p.K.path(p.W, p.H)));
      } else paint(k, p.o, p.W, p.H, P.G.H / 100, kx, true);
      k.restore();
      k.setTransform(1, 0, 0, 1, 0, 0);
      k.globalCompositeOperation = "source-in";
      k.fillStyle = `rgb(${v},${v},${v})`;
      k.fillRect(0, 0, MW, MH);
      g.drawImage(c, 0, 0);
    }
    const D = g.getImageData(0, 0, MW, MH).data, F = this.at = new Float32Array(MW * MH),
        on = this.on = new Uint8Array(MW * MH), row = Math.min(MH, Math.round(floor * ky)),
        grid = Array.from({length: 40 * 30}, (_, i) => luck(i * 3 + 1));
    const noise = (x, y) => {
      const i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j, u = a * a * (3 - 2 * a),
          v = b * b * (3 - 2 * b), q = (i, j) => grid[(j % 30) * 40 + i % 40];
      return (q(i, j) * (1 - u) + q(i + 1, j) * u) * (1 - v) + (q(i, j + 1) * (1 - u) + q(i + 1, j + 1) * u) * v;
    };
    for (let y = 0; y < MH; y++) for (let x = 0; x < MW; x++) {
      const i = y * MW + x, a = D[4 * i + 3] / 255,
          far = Math.min(1, Math.hypot((x / MW - ox) * 1.15, (y / MH - oy) * .8) / .85),
          v = a > .2 ? D[4 * i] / 255 : far;
      on[i] = a > .35 && y < row ? 1 : 0;
      F[i] = .04 + .62 * v + .12 * noise(x / 13, y / 11) + .07 * noise(x / 4.5 + 9, y / 4 + 5)
          + .13 * lim(1 - y / row);
    }
    this.pts = [];
    for (let n = 0; n < 5200 && this.pts.length < 900; n++) {
      const x = Math.floor(luck(n) * MW), y = Math.floor(luck(n + 7000) * row), i = y * MW + x;
      if (on[i])
        this.pts.push({x: (x + .5) / kx, y: (y + 1) / ky, v: F[i], s: n});
    }
    this.pts.sort((a, b) => a.v - b.v);
    this.veil = make(MW, MH);
    this.hot = make(MW, MH);
    this.raw = make(MW, MH);
    this.iv = new ImageData(MW, MH);
    this.ih = new ImageData(MW, MH);
    this.row = row;
    // the skeleton that stays behind: poles as high as the stage was there, with planks and braces in between
    const b = this.bones = make(w, h), z = b.getContext("2d"), top = x => {
      const X = lim(Math.round(x * kx), 0, MW - 1);
      for (let y = 0; y < row; y++)
        if (on[y * MW + X])
          return y / ky;
      return floor;
    }, n = Math.round(P.G.W / P.G.H * 26), step = w / n, lift = P.G.H * .062;
    z.lineCap = "round";
    const T = Array.from({length: n + 1}, (_, i) => {
      const y = top(i * step);
      return floor - (floor - y) * (.45 + .5 * luck(i + 60));
    });
    for (let i = 0; i <= n; i++) {
      const x = i * step;
      z.strokeStyle = "rgba(96,80,76,.85)";
      z.lineWidth = Math.max(1, h / 380);
      z.beginPath();
      z.moveTo(x, floor);
      z.lineTo(x + (luck(i) - .5) * step * .25, T[i]);
      z.stroke();
      z.lineWidth = Math.max(.7, h / 640);
      z.beginPath();
      for (let y = floor - lift; i < n && y > Math.max(T[i], T[i + 1]); y -= lift) {
        z.moveTo(x, y);
        z.lineTo(x + step, y + (luck(i * 9 + y) - .5) * lift * .3);
        if (luck(i * 5 + Math.round(y)) > .55) {
          z.moveTo(x, y + lift);
          z.lineTo(x + step, y);
        }
      }
      z.stroke();
    }
    this.skin = make(w, h);
  }

  front(t) {return t < 0 ? -1 : .98 * Math.pow(Math.min(1, t / FULL), 1.2);}

  gone(x, y, t) {
    const P = this.P, X = lim(Math.floor(x / P.w * MW), 0, MW - 1), Y = lim(Math.floor(y / P.h * MH), 0, MH - 1);
    return this.front(t) > this.at[Y * MW + X];
  }

  // over the stage, under whoever stands in front of it: black where it scorched, the night where it is gone
  under(g, t) {
    const {P, at, iv, ih, row} = this, {w, h, floor} = P, p = this.front(t), V = iv.data, H = ih.data,
        dim = 1 - ease((t - FULL) / 6) * .7;
    for (let i = 0; i < row * MW; i++) {
      const d = p - at[i], j = 4 * i, open = d > 0 ? Math.min(1, d / .02) : 0,
          burn = d < 0 ? (d > -.11 ? (1 + d / .11) ** 1.4 * .86 : 0) : 1, y = (i / MW | 0) / row;
      V[j] = open * (8 + 40 * y * y * dim);
      V[j + 1] = open * (9 + 16 * y * y * dim);
      V[j + 2] = open * (15 + 3 * y);
      V[j + 3] = 255 * Math.max(open, burn);
      const q = d > -.045 && d < .05 ? (d < 0 ? 1 + d / .045 : 1 - d / .05) ** 2 : 0;
      H[j] = 255;
      H[j + 1] = 70 + 100 * q;
      H[j + 2] = 14 + 40 * q * q;
      H[j + 3] = this.on[i] ? 215 * q : 0;
    }
    this.veil.getContext("2d").putImageData(iv, 0, 0);
    const z = this.hot.getContext("2d"), z0 = this.raw.getContext("2d");
    z0.putImageData(ih, 0, 0);
    z.clearRect(0, 0, MW, MH);
    z.filter = "blur(1.1px)";
    z.drawImage(this.raw, 0, 0);
    z.filter = "none";
    g.save();
    g.beginPath();
    g.rect(0, 0, w, floor);
    g.clip();
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = "high";
    g.drawImage(this.veil, 0, 0, w, h);
    const k = this.skin.getContext("2d");
    k.globalCompositeOperation = "source-over";
    k.clearRect(0, 0, w, h);
    k.drawImage(this.bones, 0, 0);
    k.globalCompositeOperation = "destination-in";
    k.drawImage(this.veil, 0, 0, w, h);
    g.drawImage(this.skin, 0, 0, w, h);
    g.globalCompositeOperation = "lighter";
    g.globalAlpha = .8;
    g.drawImage(this.hot, 0, 0, w, h);
    g.restore();
  }

  // in front of everything on the stage: flames, sparks and smoke, and their light over the crowd
  over(g, t) {
    const {P, pts} = this, {w, h, floor} = P, p = this.front(t), size = P.G.H,
        big = ease(t / 9) * (1 - ease((t - FULL) / 9)), clear = 1 - ease((t - SWAP - 1) / (END - SWAP - 1));
    g.save();
    let a = pts.length, b = 0;
    for (let i = 0; i < pts.length; i++) {
      const d = p - pts[i].v;
      if (d < .24 && d > -.02) {
        a = Math.min(a, i);
        b = i + 1;
      }
    }
    const hot = pts.slice(a, b), n = hot.length, every = Math.max(1, Math.ceil(n / 110));
    let X = 0;
    for (const q of hot)
      X += q.x / Math.max(1, n);
    // smoke: every puff leaves a place that burns, or has just burned, and drifts up and to the left
    const birth = i => {
      const T = 7 + 3 * luck(i + 5), c = (t / T + luck(i)) % 1, s = t - c * T, f = this.front(s),
          k = Math.floor(s / T + 50) * 37 + i * 101,
          near = pts.filter((q, j) => (j + k) % 23 === 0 && f - q.v > -.01 && f - q.v < .3);
      return s > 0 && s < SWAP + 1 && near.length ? {c, q: near[k % near.length]} : null;
    };
    for (let i = 0; i < 46; i++) {
      const o = birth(i);
      if (!o)
        continue;
      const {c, q} = o, r = size * (.07 + .3 * c) * (.7 + .6 * luck(i + 20)),
          x = q.x - size * (.1 + .22 * luck(i + 30)) * c * c + size * .02 * Math.sin(t + i),
          y = q.y - size * (.12 + .75 * c), lit = c < .3;
      g.globalAlpha = .85 * Math.min(1, c * 6) * (1 - c) * (t > SWAP ? clear : 1);
      g.drawImage(smoke(lit ? "#5a3524" : i % 2 ? "#2b2628" : "#383234"), x - r, y - r, 2 * r, 2 * r);
    }
    if (n && t < SWAP) {
      g.globalCompositeOperation = "lighter";
      const f = big * (.85 + .1 * Math.sin(t * 3.1) + .05 * Math.sin(t * 7.3)),
          l = g.createRadialGradient(X, floor * .75, 0, X, floor * .75, w * .62);
      l.addColorStop(0, `rgba(255,120,30,${.24 * f})`);
      l.addColorStop(.5, `rgba(255,80,16,${.09 * f})`);
      l.addColorStop(1, "rgba(255,70,10,0)");
      g.fillStyle = l;
      g.fillRect(0, 0, w, h);
      g.globalCompositeOperation = "source-over";
      const F = [];
      for (let i = 0; i < n; i += every) {
        const q = hot[i], d = p - q.v, k = lim((d + .02) / .035) * lim((.24 - d) / .2);
        if (k > .03)
          F.push([q, k]);
      }
      F.sort((a, b) => a[0].y - b[0].y);
      for (const [q, k] of F) {
        const H = size * (.07 + .17 * luck(q.s + 2) ** 2) * k * (.6 + .4 * big), a = .85 * Math.min(1, k * 1.6);
        flame(g, q.x, q.y + size * .015, H, t, q.s % 50, a);
        flame(g, q.x - H * .17, q.y + size * .02, H * .62, t + 1.7, q.s % 47, a * .8);
        flame(g, q.x + H * .19, q.y + size * .018, H * .55, t + 3.1, q.s % 43, a * .8);
      }
    }
    // sparks that whirl up, and a shower of them when the heart of the stage gives way
    g.globalCompositeOperation = "lighter";
    const many = 90, burst = lim(1 - Math.abs(t - FULL * .8) / 4);
    for (let s = 0; s < 2; s++) {
      g.beginPath();
      for (let i = s; i < many; i += 2) {
        const T = 2.6 + 2.4 * luck(i + 8), c = (t / T + luck(i + 2)) % 1, s0 = t - c * T;
        if (s0 < 1 || s0 > SWAP + 2 || luck(i + 90) > .45 + .3 * big + .5 * burst)
          continue;
        const k = pts[Math.floor(lim(this.front(s0) * .9 + .1 * luck(i)) * (pts.length - 1))];
        if (!k)
          continue;
        const x = k.x + size * (.12 * Math.sin(c * 5 + i) - .16 * c),
            y = k.y - size * (.62 + .3 * burst) * c * (1.4 - .4 * c), r = size * .0024 * (1 - c) + .4;
        g.moveTo(x + r, y);
        g.arc(x, y, r, 0, TAU);
      }
      g.fillStyle = s ? "rgba(255,190,90,.9)" : "rgba(255,120,40,.85)";
      g.fill();
    }
    // at the end the smoke takes the whole picture, and gives it back
    g.globalCompositeOperation = "source-over";
    const wall = ease((t - 36) / 9) * clear;
    if (wall > .01) {
      g.globalAlpha = .94 * wall ** .8;
      const l = g.createLinearGradient(0, 0, 0, h);
      l.addColorStop(0, "#1c1a1f");
      l.addColorStop(.6, "#3a302e");
      l.addColorStop(.8, "#2a2322");
      l.addColorStop(1, "rgba(16,13,14,.6)");
      g.fillStyle = l;
      g.fillRect(0, 0, w, h);
      for (let i = 0; i < 26; i++) {
        const r = size * (.3 + .25 * luck(i)), x = ((luck(i + 4) + t * (.012 + .014 * luck(i + 6))) % 1.3 - .15) * w,
            y = h * (.05 + .75 * luck(i + 9)) - (1 - clear) * size * .35;
        g.globalAlpha = .9 * wall;
        g.drawImage(smoke(i % 3 ? "#5b4f4b" : "#1b181b"), x - r, y - r, 2 * r, 2 * r);
      }
    }
    g.restore();
  }
}
