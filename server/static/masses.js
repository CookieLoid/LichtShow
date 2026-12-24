// The crowd seen from high up: thousands of small heads round the stage, larger as they come closer, that fade away into the dark at the edges.
// They are drawn once, in strips; each picture only moves the strips and lays the light of the stage over them.
import {CALM, BUILD, GROOVE, DROP, SILENT} from "./scene.js";
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), frac = x => x - Math.floor(x);
const rnd = i => frac(Math.sin(i * 91.7 + 4.1) * 43758.5453), rgba = (c, a) => `rgba(${c.map(Math.round)},${a})`;
const make = (w, h) => Object.assign(document.createElement("canvas"),
    {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});
const ROWS = 3;                            // so many rows move as one strip, every other head half a beat later

export class Masses {
  lay(w, h, F, z) {
    const key = [w, h, z, F.key].join();
    if (this.key === key) return;
    const u = h / 525, deep = h + 8 * u - F.y0, size = y => u * (1.7 + 4.6 * (y - F.y0) / deep);
    Object.assign(this, {key, strips: [], phones: [], lit: make(w * z, deep * z)});
    let y = F.y0, row = 0;
    while (y < h + 9 * u) {
      const top = y - size(y) * 5, list = [];
      for (let k = 0; k < ROWS; k++, row++) {
        const r = size(y), n = Math.ceil(w / (r * 2.5));
        for (let i = -1; i <= n; i++) {
          const id = i * 7 + row * 613, x = (i + (row % 2) / 2 + (rnd(id) - .5) * .6) * w / n, Y = y + (rnd(id + 1) - .5) * r * (row ? 1 : 3);
          // nobody stands inside the block
          if (Y > F.y1 + r * 1.4 || x < F.x0 - r * 2 || x > F.x1 + r * 2) list.push([x, Y, r * (.85 + .3 * rnd(id + 2)), id]);
          if (rnd(id + 3) > .985) this.phones.push([x, Y - r * 1.6, r, id]);
        }
        y += r * 1.55;
      }
      for (const half of [0, 1])
        this.strips.push(this.strip(list.filter(q => q[3] % 2 ? half : !half), w, top, y - top + size(y) * 2, z, half));
    }
  }

  strip(list, w, y, H, z, half) {
    const S = {y, h: H, half, r: list.length ? list[0][2] : 1};
    for (const name of ["body", "mask", "arms"]) {
      const c = S[name] = make(w * z, H * z), g = c.getContext("2d");
      g.scale(z, z);
      g.translate(0, -y);
      g.lineCap = "round";
      for (const [X, Y, r, id] of list) {
        const cloth = [rnd(id + 4), rnd(id + 5), rnd(id + 6)];
        if (name === "arms") {
          if (rnd(id + 7) < .55) continue;
          g.strokeStyle = "#6f6a82";
          g.lineWidth = r * .5;
          g.beginPath();
          for (const d of rnd(id + 8) > .5 ? [-1, 1] : [1]) {
            g.moveTo(X + d * r * .9, Y + r * .4);
            g.lineTo(X + d * r * (1.1 + .5 * rnd(id + 9)), Y - r * (1.7 + rnd(id + 3)));
          }
          g.stroke();
          continue;
        }
        const lit = name === "mask";
        g.fillStyle = rgba(cloth.map(v => lit ? 6 + 34 * v ** 2 : 8 + 15 * v), 1);
        g.beginPath();
        g.ellipse(X, Y + r * 1.25, r * 1.2, r * .95, 0, 0, 7);
        g.fill();
        g.fillStyle = rgba([24, 20, 23].map(v => v * (.6 + .8 * cloth[0])), 1);
        g.beginPath();
        g.arc(X, Y, r * .74, 0, 7);
        g.fill();
        if (lit) {                         // the stage shines on their faces; from behind only a rim of light shows
          g.strokeStyle = `rgba(255,248,240,${.14 + .7 * rnd(id + 10) ** 1.5 * (.4 + .6 * Math.sin(X / w * 23 + S.y) ** 2)})`;
          g.lineWidth = r * .28;
          g.beginPath();
          g.arc(X, Y, r * .74, Math.PI * 1.1, Math.PI * 1.9);
          g.stroke();
        }
      }
    }
    return S;
  }

  draw(g, e, w, h, F) {
    const z = Math.min(1.5, devicePixelRatio || 1);
    this.lay(w, h, F, z);
    const {part, heat} = e, still = e.still || part === SILENT, l = this.lit, k = l.getContext("2d"), y0 = F.y0, H = l.height / z;
    const amp = still ? 0 : (part === DROP ? 1.5 : part === GROOVE ? 1.1 : part === BUILD ? .2 + .6 * e.q : .12) * (.15 + heat) * e.move,
        hands = still ? 0 : lim((part === DROP ? .5 + .5 * heat : part === BUILD ? .15 + .7 * e.q * heat : part === GROOVE ? .5 * heat : .06) * e.move);
    k.setTransform(1, 0, 0, 1, 0, 0);
    k.globalCompositeOperation = "source-over";
    k.globalAlpha = 1;
    k.clearRect(0, 0, l.width, l.height);
    k.setTransform(z, 0, 0, z, 0, -y0 * z);
    this.strips.forEach((S, i) => {
      const y = S.y - Math.abs(Math.sin(Math.PI * (e.sway + S.half * .12 - i * .02))) * amp * S.r;
      g.drawImage(S.body, 0, y, w, S.h);
      // what stands behind them must not shine through
      k.globalCompositeOperation = "destination-out";
      k.drawImage(S.body, 0, y, w, S.h);
      k.globalCompositeOperation = "source-over";
      k.drawImage(S.mask, 0, y, w, S.h);
      if (hands > .02) {
        k.globalAlpha = hands;
        k.drawImage(S.arms, 0, y, w, S.h);
        k.globalAlpha = 1;
      }
    });
    // the light of the stage: strongest right at the block, gone at the edges of the picture
    k.globalCompositeOperation = "source-atop";
    const across = k.createLinearGradient(0, 0, w, 0), [a, b] = e.col, on = .25 + .75 * lim(e.light * 1.2);
    across.addColorStop(0, rgba(a, .7));
    across.addColorStop(1, rgba(b, .7));
    k.fillStyle = across;
    k.fillRect(0, y0, w, H);
    k.globalCompositeOperation = "destination-in";
    k.save();
    const mx = F.x1 > F.x0 ? (F.x0 + F.x1) / 2 : w / 2, R = w * .56;
    k.translate(mx, F.y1);
    k.scale(1, .3);
    const far = k.createRadialGradient(0, 0, R * .2, 0, 0, R);
    far.addColorStop(0, `rgba(0,0,0,${on})`);
    far.addColorStop(.55, `rgba(0,0,0,${on * .4})`);
    far.addColorStop(1, `rgba(0,0,0,${on * .05})`);
    k.fillStyle = far;
    k.fillRect(-w * 2, -h * 4, w * 4, h * 8);
    k.restore();
    g.save();
    g.globalCompositeOperation = "lighter";
    g.drawImage(l, 0, y0, w, H);
    if (part === CALM && !still)           // in a quiet part phones light up here and there
      for (const [x, y, r, id] of this.phones) {
        g.fillStyle = `rgba(235,240,255,${.75 * Math.max(0, Math.sin(e.t * .5 + id))})`;
        g.fillRect(x, y, r * .7, r * .7);
      }
    g.restore();
    const dusk = g.createLinearGradient(0, F.y1, 0, h);
    dusk.addColorStop(0, "rgba(3,4,8,0)");
    dusk.addColorStop(1, "rgba(3,4,8,.72)");
    g.fillStyle = dusk;
    g.fillRect(0, F.y1, w, h - F.y1);
  }
}
