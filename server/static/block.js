// A long block of LED seen from above and a little from the left: its front, its top and one end carry one picture that runs on over the edges.
// The picture is drawn flat and small, one point per LED, and then folded round the block. It has shows of its own; in between it plays along with
// the normal LED wall.
import {CALM, BUILD, GROOVE, DROP, SILENT} from "./scene.js";
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), TAU = Math.PI * 2, frac = x => x - Math.floor(x);
const rnd = i => frac(Math.sin(i * 91.7 + 4.1) * 43758.5453);
const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k));
const rgba = (c, a) => `rgba(${c.map(Math.round)},${a})`;
// END and LID: how much of the width the end takes and of the height the top; SLIP: how far the far right corner moves in
const END = .035, LID = .27, SLIP = .155, SIDE = 8, TOP = 10;

export const faces = (w, h) => {
  const x0 = -w / 2, x1 = w / 2, y0 = -h / 2, y1 = h / 2, a = w * END, t = h * LID;
  return {front: [x0 + a, y0 + t, w - a, h - t], back: [x0, x1 - w * SLIP, y0], a, t,
      outline: [[x0, y0], [x1 - w * SLIP, y0], [x1, y0 + t], [x1, y1], [x0 + a, y1], [x0, y1 - t * .9]]};
};
export const outline = (w, h) => faces(w, h).outline.map((p, i) => (i ? "L" : "M") + p).join("") + "Z";

// Every show draws in points of LED: x from -SIDE (round the corner) to w, y from -TOP (the far edge of the top) to h.
const SHOWS = {
  embers(g, b, e) {                        // glowing ash that rises, bends over the edge and dies away
    const n = Math.round(b.w * .9), go = b.run * .16;
    for (let i = 0; i < n; i++) {
      const life = frac(rnd(i) + go * (.35 + .65 * rnd(i + 200))), x = rnd(i + 400) * (b.w + SIDE) - SIDE
          + Math.sin(b.run * .5 + i) * 2.5, y = b.h - life * (b.h + TOP);
      g.fillStyle = rgba(mix(b.at(x), [255, 246, 226], rnd(i + 7) ** 3), Math.sin(life * Math.PI) * (.35 + .65 * rnd(i + 9)));
      g.fillRect(x, y, 1 + (rnd(i + 5) > .8), 1);
    }
    b.fade(g, .5);
  },
  molten(g, b) {                           // slow cracks of light, as in cooling lava
    b.fade(g, .2);
    g.lineWidth = 1.1;
    for (let k = 0; k < 9; k++) {
      const o = k * b.w / 8.3 - 4, a = .35 + .65 * Math.sin(b.run * .35 + k * 1.9) ** 2;
      g.beginPath();
      for (let y = b.h + 1; y >= -TOP; y -= 2)
        g.lineTo(o + Math.sin(y * .5 + k * 2.4) * 4 + Math.sin(y * .21 + b.run * .22 + k) * 5, y);
      g.strokeStyle = rgba(b.at(o), .25 * a);
      g.lineWidth = 5;
      g.stroke();
      g.strokeStyle = rgba(mix(b.at(o), [255, 255, 255], .45), a);
      g.lineWidth = 1.2;
      g.stroke();
    }
  },
  tiles(g, b, e) {                         // blocks of LED that jump on every half beat
    const z = Math.max(3, Math.round(b.h / 4)), step = Math.floor(e.sway * 2), k = 1 - .5 * frac(e.sway * 2);
    for (let x = -Math.ceil(SIDE / z) * z; x < b.w; x += z)
      for (let y = -Math.ceil(TOP / z) * z; y < b.h; y += z) {
        const i = (x + 99) * 17 + (y + 99) * 131;
        if (rnd(i + step * 7.3) < b.power * .42) {
          g.fillStyle = rgba(mix(b.at(x), [255, 255, 255], rnd(i + step) > .86 ? .8 : 0), k);
          g.fillRect(x, y, z - 1, z - 1);
        } else if (rnd(i) > .7) {
          g.strokeStyle = rgba(b.at(x), .3);
          g.lineWidth = 1;
          g.strokeRect(x + .5, y + .5, z - 2, z - 2);
        }
      }
  },
  run(g, b, e) {                           // bars that chase each other round the corner, and every other bar over the top
    const bar = Math.floor(e.sway / 4), p = frac(e.sway / 4);
    if (bar % 2) {
      for (let k = 0; k < 4; k++) {
        const y = b.h - frac(p * 2 + k / 4) * (b.h + TOP), q = g.createLinearGradient(-SIDE, 0, b.w, 0);
        for (let i = 0; i <= 6; i++) q.addColorStop(i / 6, rgba(b.at(-SIDE + i / 6 * (b.w + SIDE)), 1));
        g.fillStyle = q;
        for (const [d, a] of [[0, 1], [1, .5], [2, .22]]) {
          g.globalAlpha = a;
          g.fillRect(-SIDE, y + d, b.w + SIDE, 1);
        }
      }
      g.globalAlpha = 1;
    } else
      for (let k = 0; k < 7; k++) {
        const L = b.w + SIDE, x = frac(p + k / 7) * L - SIDE, far = b.w * .09;
        for (let d = 0; d < far; d++) {
          g.fillStyle = rgba(mix(b.at(x), [255, 255, 255], d < 2 ? .7 : 0), (1 - d / far) ** 2);
          g.fillRect(frac((x - d + SIDE) / L) * L - SIDE, -TOP, 1, b.h + TOP);
        }
      }
  },
  shock(g, b, e) {                         // every kick rolls out from the DJ and over the edge
    b.fade(g, .16);
    for (let k = 0; k < 3; k++) {
      const age = frac(e.sway) + k, r = age * b.w * .24;
      for (const d of [-1, 1]) {
        g.strokeStyle = rgba(mix(b.at(b.w / 2 + d * r), [255, 255, 255], .5 - age * .17), (1 - age / 3) ** 1.4);
        g.lineWidth = 3.4 - age;
        g.beginPath();
        for (let y = b.h; y >= -TOP; y -= 2)
          g.lineTo(b.w / 2 + d * Math.sqrt(Math.max(0, r * r - (b.h - y) ** 2 * .5)), y);
        g.stroke();
      }
    }
  },
  wings(g, b, e) {                         // two great wings beat along with the music, their feathers fold over the edge
    const beat = Math.sin(e.sway * Math.PI) * (.35 + .65 * b.power), all = b.h + TOP;
    b.fade(g, .16);
    for (const d of [-1, 1]) {
      const bone = u => [b.w / 2 + d * b.w * (.06 + .27 * u),
          b.h - all * (.42 + (.36 + .22 * beat) * Math.sin(u * 2.1))];
      for (let k = 0; k <= 11; k++) {
        const u = k / 11, [x, y] = bone(u), out = b.w * (.05 + .1 * u), drop = all * (.5 - .34 * u + .1 * beat);
        g.strokeStyle = rgba(mix(b.at(x + d * out), [255, 255, 255], k % 3 ? .05 : .45), .95);
        g.lineWidth = 1.1;
        g.beginPath();
        g.moveTo(x, y);
        g.quadraticCurveTo(x + d * out * .55, y + drop * .15, x + d * out, y + drop);
        g.stroke();
      }
      g.strokeStyle = rgba(mix(b.at(b.w / 2 + d * b.w * .2), [255, 255, 255], .8), 1);
      g.lineWidth = 1.6;
      g.beginPath();
      for (let u = 0; u <= 1.01; u += .1) g.lineTo(...bone(u));
      g.stroke();
    }
  },
  shut(g, b, e) {                          // the run-up: light closes in from both ends, faster and faster, until all is lit
    const q = lim(e.q), half = (b.w + SIDE) / 2, z = 3, fast = q > .75 ? 4 : q > .45 ? 2 : 1,
        on = 1 - .55 * frac(e.sway * fast), mid = b.w / 2 - SIDE / 2;
    for (let x = -SIDE; x < b.w; x += z) {
      const f = Math.abs(x - mid) / half;
      for (let y = -TOP; y < b.h; y += z)
        if (f + .16 * rnd(x * 3 + y * 17) > 1.12 - 1.1 * q) {
          g.fillStyle = rgba(mix(b.at(x), [255, 255, 255], q ** 3), on * (.45 + .55 * f));
          g.fillRect(x, y, z - 1, z - 1);
        }
    }
  },
};
export const PLAN = {[CALM]: ["embers", "molten", "", "embers"], [GROOVE]: ["tiles", "run", "", "wings", "shock", ""],
    [BUILD]: ["shut"], [DROP]: ["shock", "wings", "tiles", "run"], [SILENT]: ["dark"]};

export class Block {
  constructor() {
    this.c = document.createElement("canvas");
    this.run = this.seen = this.power = 0;
    this.show = this.was = "";
    this.since = 1;
  }

  at(x) {                                  // the colour of your lamps at this place along the block
    const L = this.lamps, k = lim(x / this.w) * (L.length - 1), i = Math.min(L.length - 1, Math.floor(k));
    return mix(L[i], L[Math.min(L.length - 1, i + 1)], k - i);
  }

  fade(g, a) {                             // a soft glow from below, so the block never looks switched off
    const q = g.createLinearGradient(0, this.h, 0, -TOP), c = this.at(this.w / 2);
    q.addColorStop(0, rgba(c, a));
    q.addColorStop(1, rgba(c, a * .12));
    g.fillStyle = q;
    g.fillRect(-SIDE, -TOP, this.w + SIDE, this.h + TOP);
  }

  paint(e, fw, fh) {
    const w = this.w = Math.round(lim(fw / 4.2, 70, 170)), h = this.h = Math.max(8, Math.round(w * fh / fw)), c = this.c,
        dt = lim(e.t - this.seen, 0, .1), list = PLAN[e.part] || PLAN[GROOVE],
        next = e.song ? "" : list[Math.floor(e.sway / 32 + .01) % list.length];   // a word in the song shows its own picture
    this.seen = e.t;
    if (next !== this.show) {
      this.was = this.show;
      this.show = next;
      this.since = 0;
    }
    this.since += dt;
    this.run += dt * (.5 + 1.4 * e.heat);
    this.power = lim(.35 + .75 * e.heat);
    if (c.width !== w + SIDE || c.height !== h + TOP) Object.assign(c, {width: w + SIDE, height: h + TOP});
    const g = c.getContext("2d");
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.fillStyle = "#04050a";
    g.fillRect(0, 0, c.width, c.height);
    g.translate(SIDE, TOP);
    const k = e.part === DROP || e.part === BUILD ? 1 : lim(this.since / .8);
    if (e.led && (!this.show || k < 1 && !this.was)) {     // along with the normal wall: the front as it is, mirrored on the other faces
      const v = e.views[0].led;
      g.globalAlpha = this.show ? 1 - k : k;
      g.drawImage(v, 0, 0, v.width, v.height, 0, 0, w, h);
      g.save();
      g.scale(1, -1);
      g.drawImage(v, 0, 0, v.width, v.height * TOP / h, 0, 0, w, TOP);
      g.restore();
      g.scale(-1, 1);
      g.drawImage(v, 0, 0, v.width * SIDE / w, v.height, 0, 0, SIDE, h);
      g.scale(-1, 1);
    }
    for (const [name, a] of [[this.was, 1 - k], [this.show, k]]) {
      if (!SHOWS[name] || a <= 0) continue;
      g.save();
      g.globalAlpha = a;
      if (a < 1) g.globalCompositeOperation = "lighter";
      SHOWS[name](g, this, e);
      g.restore();
    }
  }

  draw(g, p, e, lamps) {
    const {front: [x, y, W, H], back: [bx0, bx1, by], a, t} = faces(p.W, p.H), light = .3 + .7 * lim(e.light * 1.25);
    // each lamp keeps its colour here, however softly it shines
    this.lamps = (lamps || []).map(q => String(q.rgb).split(",").map(Number)).filter(q => Math.max(...q) > 8);
    if (!this.lamps.length) this.lamps = e.col;
    this.paint(e, W, H);
    const c = this.c, {w, h} = this;
    g.save();
    g.translate(p.X, p.Y);
    g.rotate(p.R);
    g.fillStyle = "#04050a";
    g.fill(new Path2D(outline(p.W, p.H)));
    g.imageSmoothingEnabled = false;
    g.globalAlpha = light;
    g.drawImage(c, SIDE, TOP, w, h, x, y, W, H);
    g.globalAlpha = light * .8;            // the top lies flatter to the eye and so looks a little dimmer
    for (let r = 0; r < TOP; r++) {
      const k0 = 1 - r / TOP, k1 = 1 - (r + 1) / TOP, l = x + (bx0 - x) * k1, q = x + W + (bx1 - x - W) * k1;
      g.drawImage(c, SIDE, r, w, 1, l, y - t * k0, q - l, t * (k0 - k1) + .4);
    }
    g.globalAlpha = light * .6;
    for (let i = 0; i < SIDE; i++) {
      const k = 1 - (i + .5) / SIDE, up = y - t * k, low = y + H - t * .9 * k;
      g.drawImage(c, i, TOP, 1, h, x - a * (1 - i / SIDE), up, a / SIDE + .4, low - up);
    }
    g.globalAlpha = 1;
    // the dark lines between the panels, folded along with the picture
    const n = Math.round(w / 8), lines = new Path2D();
    for (let i = 0; i <= n; i++) {
      const k = i / n, X = x + W * k;
      lines.moveTo(bx0 + (bx1 - bx0) * k, by);
      lines.lineTo(X, y);
      lines.lineTo(X, y + H);
    }
    for (const k of [1 / 3, 2 / 3]) {
      lines.moveTo(x - a, by + (H + t * .1) * k);
      lines.lineTo(x, y + H * k);
      lines.lineTo(x + W, y + H * k);
    }
    lines.moveTo(x + (bx0 - x) / 2, y - t / 2);
    lines.lineTo(x + W + (bx1 - x - W) / 2, y - t / 2);
    g.strokeStyle = "rgba(4,5,10,.55)";
    g.lineWidth = Math.max(.6, H / 90);
    g.stroke(lines);
    g.strokeStyle = "#4a5470";
    g.lineWidth = Math.max(.8, H / 60);
    g.stroke(new Path2D(outline(p.W, p.H) + `M${[x - a, by]}L${[x, y]}L${[x + W, y]}M${[x, y]}L${[x, y + H]}`));
    g.restore();
  }
}
