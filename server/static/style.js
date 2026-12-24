// Every stage has a style of its own: which pictures its screens show, how the light runs over the decor, how wide the beams are and what floats
// through the air. The style only gives it a shape. When something happens, how fast and how bright still comes from the music and from your lamps:
// all of this shines as bright as they do, and goes dark with them.
import {Fireworks} from "./fire.js";

const CALM = 0, BUILD = 1, GROOVE = 2, DROP = 3, SILENT = 4;
const frac = x => x - Math.floor(x), lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)),
    luck = i => frac(Math.sin(i * 91.7 + 4.1) * 43758.5453);
const ink = (c, a) => `rgba(${c.map(Math.round)},${lim(a).toFixed(3)})`;

// --- shapes of light, drawn on the small map that colours the decor. x, y: the heart of the stage; R: from there to the far end --------------------
function ring(g, x, y, r, wide, c, a) {
  if (a < .01 || r + wide <= 0)
    return;
  const q = g.createRadialGradient(x, y, Math.max(0, r - wide), x, y, r + wide);
  q.addColorStop(0, ink(c, 0));
  q.addColorStop(.5, ink(c, a));
  q.addColorStop(1, ink(c, 0));
  g.fillStyle = q;
  g.fillRect(x - r - wide, y - r - wide, 2 * (r + wide), 2 * (r + wide));
}

function glow(g, x, y, r, c, a) {
  if (a < .01)
    return;
  const q = g.createRadialGradient(x, y, 0, x, y, r);
  q.addColorStop(0, ink(c, a));
  q.addColorStop(.5, ink(c, a * .4));
  q.addColorStop(1, ink(c, 0));
  g.fillStyle = q;
  g.fillRect(x - r, y - r, 2 * r, 2 * r);
}

// arms of light that turn round the heart, by turns in the one colour and the other
function rays(g, x, y, R, turn, n, [c, d], a) {
  if (a < .01 || !g.createConicGradient)
    return;
  const q = g.createConicGradient(turn, x, y);
  for (let i = 0; i < n; i++) {
    const k = i % 2 ? d : c;
    q.addColorStop(i / n, ink(k, 0));
    q.addColorStop((i + .5) / n, ink(k, a));
  }
  q.addColorStop(1, ink(c, 0));
  g.fillStyle = q;
  g.fillRect(x - R, y - R, 2 * R, 2 * R);
}

function band(g, x, wide, h, c, a) {
  if (a < .01)
    return;
  const q = g.createLinearGradient(x - wide, 0, x + wide, 0);
  q.addColorStop(0, ink(c, 0));
  q.addColorStop(.5, ink(c, a));
  q.addColorStop(1, ink(c, 0));
  g.fillStyle = q;
  g.fillRect(x - wide, 0, 2 * wide, h);
}

const LIGHT = {
  // The flower: everything starts in its heart. It breathes, its petals light up one after another, a build-up draws the light in and a drop bursts it open.
  bloom(g, e, s, x, y, R, a, h) {
    const r = R * .62;
    glow(g, x, y, r * (.5 + .5 * s.open), e.col[1], a * (s.is(CALM) * .75 + .16));
    rays(g, x, y, r, s.turn, 6, e.col, a * .85 * (s.is(GROOVE) + s.is(DROP)));
    rays(g, x, y, r * .8, -s.turn * .7, 10, [e.col[1], e.col[0]], a * .45 * s.is(GROOVE));
    for (const k of [0, .5]) {
      const z = frac(s.run + k);
      ring(g, x, y, r * (1 - z), r * .16, e.col[k ? 1 : 0], a * s.is(BUILD) * z * 1.1);
      ring(g, x, y, r * 1.3 * z, r * .2, e.col[k ? 0 : 1], a * s.is(DROP) * (1 - z) * 1.2);
    }
  },
  // The great festival stage: the arches light up one by one from the middle, a build-up gathers them again, and a drop throws rays over the whole front.
  festival(g, e, s, x, y, R, a, h) {
    const up = g.createLinearGradient(0, h * .8, 0, 0);
    up.addColorStop(0, ink(e.col[0], a * (.34 * s.is(CALM) + .12)));
    up.addColorStop(1, ink(e.col[1], 0));
    g.fillStyle = up;
    g.fillRect(x - R * 1.3, 0, R * 2.6, h);
    const z = frac(s.run), wide = R * .2;
    for (const d of [-1, 1]) {
      band(g, x + d * R * 1.1 * z, wide, h, e.col[d < 0 ? 0 : 1],
          a * .8 * (s.is(GROOVE) + s.is(DROP)) * (1 - .6 * z));
      band(g, x + d * R * 1.1 * (1 - z), wide, h, e.col[d < 0 ? 0 : 1], a * .8 * s.is(BUILD));
      band(g, x + d * R * (.5 + .35 * Math.sin(s.t * .22)), wide * 1.8, h, e.col[d < 0 ? 1 : 0], a * .4 * s.is(CALM));
    }
    rays(g, x, y, R * 1.2, s.turn, 12, e.col, a * .8 * s.is(DROP));
  },
  // The concert hall: broad warm light from above that slowly moves from one side of the platform to the other, and swells with the music.
  concert(g, e, s, x, y, R, a, h) {
    const warm = c => c.map((v, i) => v * .55 + [255, 186, 112][i] * .45), z = Math.sin(s.t * .16);
    glow(g, x + R * .42 * z, h * .34, R * .6, warm(e.col[0]), a * .62);
    glow(g, x - R * .42 * z, h * .3, R * .55, warm(e.col[1]), a * .5);
    glow(g, x, h * .66, R * (.5 + .1 * s.open), [255, 196, 132], a * .3);
  },
  // The clearing: light that falls through leaves, in patches that wander.
  forest(g, e, s, x, y, R, a, h) {
    for (let i = 0; i < 9; i++) {
      const t = s.t * (.09 + .07 * luck(i)) + i * 2.4;
      glow(g, x + R * (1.5 * luck(i + 20) - .75 + .16 * Math.sin(t)),
          h * (.12 + .6 * luck(i + 40) + .07 * Math.cos(t * 1.3)), R * (.13 + .1 * luck(i + 60)), e.col[i % 2],
          a * .62 * (.55 + .45 * Math.sin(t * 2.1)));
    }
  },
  // Only light: a clean edge that runs along the tubes.
  lines(g, e, s, x, y, R, a, h) {
    const z = frac(s.run), q = Math.abs(2 * z - 1);
    band(g, x + R * (2 * q - 1), R * .13, h, e.col[0], a * .8 * (1 - s.is(CALM)));
    band(g, x - R * (2 * q - 1), R * .13, h, e.col[1], a * .8 * (1 - s.is(CALM)));
    band(g, x + R * .7 * Math.sin(s.t * .2), R * .4, h, e.col[1], a * .4 * s.is(CALM));
  },
};

// which pictures suit which part: calm, build-up, groove, drop, silence; beam: how wide the beams are; soft: how much light they keep in the air
export const STYLES = {
  club: {},
  festival: {beam: .8, soft: 1.15, air: "fire", over: true,
      pics: [["aurora", "silk", "lava", "waves"], ["tunnel", "warp", "iris", "arrows", "spiral"],
      ["columns", "bars", "ridges", "kaleido", "honeycomb", "rings", "orbit", "helix", "stripes", "pulse"],
      ["burst", "kaleido", "warp", "stripes", "tunnel", "spiral"], ["aurora", "silk"]]},
  bloom: {beam: 1, soft: 1, air: "petals",
      pics: [["silk", "aurora", "bokeh"], ["iris", "spiral", "rings"],
      ["kaleido", "spiral", "rings", "orbit", "honeycomb", "helix", "dots"], ["kaleido", "burst", "spiral", "rings"],
      ["silk", "bokeh"]]},
  concert: {beam: 1.5, soft: .8, air: "dust", quiet: true, seats: true,
      pics: [["silk", "aurora", "bokeh"], ["silk", "waves", "lava"], ["silk", "waves", "bokeh", "ridges", "lines"],
      ["aurora", "waves", "lava", "lines"], ["silk", "bokeh"]]},
  forest: {beam: 1.3, soft: .85, air: "fireflies", quiet: true,
      pics: [["aurora", "bokeh", "silk"], ["aurora", "waves", "helix"],
      ["bokeh", "waves", "aurora", "ridges", "orbit"], ["aurora", "helix", "orbit", "lava"], ["bokeh", "aurora"]]},
  lines: {beam: .55, soft: 1.2,
      pics: [["lines", "waves"], ["arrows", "tunnel", "lines"],
      ["lines", "columns", "bars", "grid", "plus", "stripes", "ridges"],
      ["stripes", "columns", "plus", "lines", "warp"], ["lines"]]},
};
export const styleOf = D => Object.hasOwn(STYLES, D && D.style || "") ? D.style : "club";

// Keeps the clock of a style: soft steps from one part to the next, and everything on the beat.
export class Style {
  constructor() {
    Object.assign(this,
        {t: 0, turn: 0, run: 0, spin: 0, dir: 1, open: .5, parts: [1, 0, 0, 0, 0], beat: 0, works: new Fireworks()});
  }

  is(k) {return this.parts[k];}

  step(dt, e, open, move) {
    const s = Math.min(dt, 50) / 1000, beats = s * e.tempo / 60 * move;
    this.t += s * move;
    this.open = lim(open);
    this.beat += beats;
    this.dir = Math.floor(this.beat / 32) % 2 ? -1 : 1;
    this.parts =
        this.parts.map((v, i) => v
        + ((i === (e.part === SILENT ? CALM : e.part) ? 1 : 0) - v)
        * (1 - Math.exp(-s / (e.part === DROP ? .12 : .7))));
    this.works.step(dt, e, move);
    const goal = {[GROOVE]: .1 + .12 * e.heat, [DROP]: .3 + .4 * e.heat, [BUILD]: .1}[e.part] || .03;
    this.spin += (goal * this.dir - this.spin) * (1 - Math.exp(-s / .8));
    this.turn += beats * this.spin;
    this.run += beats
        * ({[DROP]: e.heat > .5 ? 1 : .5, [GROOVE]: e.heat > .5 ? .5 : .25,
        [BUILD]: .25 + .75 * e.q * (e.heat > .4 ? 1 : .4)}[e.part]
        || .06);
  }

  paint(name, g, e, x, y, R, h) {
    const f = LIGHT[name], a = e.light * (.3 + .5 * lim(e.heat + .25));
    if (f && a > .01)
      f(g, e, this, x, y, R, a, h);
  }

  // The heads on the roof of a festival stage are not only for the sky. A drop throws them forward over the crowd; then they take turns, half of them out
  // and half of them up, and now and then all of them point at the sky again, so that the next throw is one. In a build-up they stay up and wait for it.
  // Slow music does the same, but in long breaths and never with everything at once. 0: up, 1: over the crowd. i: which head out of n.
  over(e, i, n, move) {
    if (e.part !== this.was) {
      if (e.part !== SILENT) this.mark = e.sway;
      this.was = e.part;
    }
    const mid = Math.abs(i - (n - 1) / 2), pair = Math.floor(mid), outer = mid > (n - 1) / 4,
        hard = e.heat > .5 && move === 1, b0 = e.sway - (this.mark || 0),
        b = b0 - .25 * pair + (b0 > 5 ? e.tempo / 66 : 0);
    if (e.part === SILENT) return null;                       // it stays where it was
    if (e.part === BUILD) return 0;       // however long it takes: coming down is for the drop
    const turn = every => (Math.floor(b / every) + i) % 2,
        show = {all: 1, sky: 0, turns: turn(4), outer: +outer,
        sides: +((i < n / 2) === (Math.floor(b / 4) % 2 === 0)), half: i % 2, inner: +!outer};
    const plan = !hard || e.part === CALM ? ["sky", "half", "sky", "outer", "inner"]
        : e.part === DROP ? ["all", "turns", "sky", "outer", "all", "sides", "sky", "turns"]
        : ["sky", "turns", "sky", "all", "outer", "sky", "half"];
    return show[plan[Math.max(0,
        Math.floor(b / (!hard || e.part === CALM ? 32 : e.part === DROP ? 8 : 16))) % plan.length]];
  }

  // Behind the festival stage stands a second row of lights. They stay out of the way in calm parts, sweep along in a groove, lean to the middle in a
  // build-up and open wide at the drop. When the lasers join in, a few thin rays rise from behind the arches too.
  behind(name, g, e, P) {
    if (name !== "festival")
      return;
    const {G, lamps, lz} = P, n = 11, high = P.D.above,
        base = high ? G.Y(.45) : G.H * .7, wide = high ? .24 : .4, H = G.H, on = lamps && lamps.length;
    if (!on)
      return;
    this.works.draw(g, G, P.heart);
    g.save();
    g.globalCompositeOperation = "lighter";
    g.lineCap = "round";
    const wave = this.beat * Math.PI / 8, near = this.is(BUILD), wild = this.is(DROP) + .45 * this.is(GROOVE);
    for (let i = 0; i < n; i++) {
      const u = i / (n - 1) * 2 - 1, q = lamps[Math.min(lamps.length - 1, Math.floor((i + .5) * lamps.length / n))],
          v = q.v * (.4 + .6 * lim(this.is(GROOVE) + this.is(DROP) + .6 * near + .35 * this.is(CALM)));
      if (v < .02)
        continue;
      const x = P.heart.x + u * G.W * wide,
          a = u * (.5 + .22 * wild) * (1 - 1.5 * near * e.q)
          + (.1 + .2 * wild) * Math.sin(wave + i * (i % 2 ? 1.1 : .6)),
          l = H * (.72 + .12 * Math.sin(i * 2.3)), ex = x + Math.sin(a) * l, ey = base - Math.cos(a) * l,
          nx = Math.cos(a), ny = Math.sin(a), f = g.createLinearGradient(x, base, ex, ey);
      f.addColorStop(0, `rgba(${q.rgb},${(.34 * v).toFixed(3)})`);
      f.addColorStop(.5, `rgba(${q.rgb},${(.16 * v).toFixed(3)})`);
      f.addColorStop(1, `rgba(${q.rgb},0)`);
      g.fillStyle = f;
      for (const [b0, b1] of [[.006, .05], [.004, .028], [.002, .012]]) {
        g.beginPath();
        g.moveTo(x - nx * b0 * H, base - ny * b0 * H);
        g.lineTo(ex - nx * b1 * H, ey - ny * b1 * H);
        g.lineTo(ex + nx * b1 * H, ey + ny * b1 * H);
        g.lineTo(x + nx * b0 * H, base + ny * b0 * H);
        g.fill();
      }
    }
    if (lz && lz.level > .03)
      for (const s of [-1, 0, 1])
        for (let j = 0; j < 9; j++) {              // straight, thin and slow, as real ones
          const x = P.heart.x + s * G.W * wide * .75,
              a = s * .25 + (j - 4) * (.05 + .05 * this.is(DROP) + .035 * Math.sin(this.beat * Math.PI / 16 + s))
              + .12 * Math.sin(this.beat * Math.PI / 24 + s),
              l = H * 1.2, ex = x + Math.sin(a) * l, ey = base - Math.cos(a) * l,
              f = g.createLinearGradient(x, base, ex, ey);
          f.addColorStop(0, ink(lz.c, .5 * lz.level));
          f.addColorStop(1, ink(lz.c, .1 * lz.level));
          g.strokeStyle = f;
          g.lineWidth = Math.max(.8, H / 620);
          g.beginPath();
          g.moveTo(x, base);
          g.lineTo(ex, ey);
          g.stroke();
        }
    g.restore();
  }

  // People stroll through the gates: small dark shapes against the light at the far end, each at its own pace, some along the front and some in or out.
  walk(g, e, P, dim) {
    const t = this.t + 40;
    for (const {p, i, path} of P.gates) {
      const {W, H} = p;
      g.save();
      P.put(g, p);
      g.clip(path);
      const who = Array.from({length: 9}, (_, j) => {
        const k = i * 20 + j, deep = j % 3 === 2, v = (.028 + .022 * luck(k)) * (luck(k + 3) < .5 ? -1 : 1),
            z = frac(luck(k + 9) + t * v * (deep ? .8 : 1));
        return deep ? {x: (luck(k + 5) - .5) * .5 * (.25 + .75 * z), z, k, v}
            : {x: z * 1.3 - .65, z: .7 + .3 * luck(k + 7), k, v};
      }).sort((a, b) => a.z - b.z);
      for (const {x, z, k, v} of who) {
        const s = H * (.12 + .27 * z), y = H * (.2 + .29 * z), X = x * W * .86,
            step = Math.sin(t * (5.2 + 2 * luck(k)) + k), bob = Math.abs(step) * s * .03;
        g.fillStyle = g.strokeStyle = `rgba(7,8,14,${(.62 + .33 * z).toFixed(2)})`;
        g.lineCap = "round";
        g.lineWidth = s * .11;
        g.beginPath();
        for (const d of [-1, 1]) {
          g.moveTo(X, y - s * .46 - bob);
          g.lineTo(X + d * step * s * .15, y - (d * step * v > 0 ? s * .04 : 0));
        }
        g.stroke();
        g.lineWidth = s * .075;
        g.beginPath();
        for (const d of [-1, 1]) {
          g.moveTo(X, y - s * .76 - bob);
          g.lineTo(X - d * step * s * .13, y - s * .47 - bob);
        }
        g.stroke();
        g.beginPath();
        g.ellipse(X, y - s * .63 - bob, s * .105, s * .2, 0, 0, 7);
        g.fill();
        g.beginPath();
        g.arc(X, y - s * .92 - bob, s * .085, 0, 7);
        g.fill();
        g.globalAlpha = .5 * (1 - dim);
        g.strokeStyle = "rgba(255,214,150,.5)";
        g.lineWidth = Math.max(.5, s * .025);
        g.beginPath();
        g.arc(X, y - s * .92 - bob, s * .085, Math.PI * 1.1, Math.PI * 1.9);
        g.stroke();
        g.globalAlpha = 1;
      }
      g.restore();
    }
  }

  air(name, g, e, w, h, floor, s, move) {            // what floats in front of the stage
    const kind = STYLES[name].air, t = this.t, li = .2 + .8 * e.light;
    if (!kind)
      return;
    g.save();
    g.globalCompositeOperation = "lighter";
    if (kind === "fireflies" || kind === "dust") for (let i = 0; i < 34; i++) {
      const fly = kind === "fireflies", v = .05 + .08 * luck(i),
          x = w
          * frac(luck(i + 9) + .05 * Math.sin(t * v * 6 + i * 3) + (fly ? .03 * Math.sin(t * .9 + i) : t * .004)),
          y = floor * (.25 + .72 * luck(i + 33)) + h * .03 * Math.sin(t * (.3 + v * 4) + i * 1.7),
          b = fly ? Math.max(0, Math.sin(t * (.7 + luck(i + 5)) + i * 2.1)) ** 2 : .25 + .2 * Math.sin(t * .4 + i),
          r = (fly ? 7 : 3.4) * s;
      if (b < .03)
        continue;
      const c = fly ? [214, 255, 120] : [255, 224, 180], q = g.createRadialGradient(x, y, 0, x, y, r);
      q.addColorStop(0, ink(c.map(v => v * .5 + 127), .9 * b * li));
      q.addColorStop(.25, ink(c, .4 * b * li));
      q.addColorStop(1, ink(c, 0));
      g.fillStyle = q;
      g.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    if (kind === "petals") {
      g.globalCompositeOperation = "source-over";
      for (let i = 0; i < 26; i++) {
        const v = .02 + .025 * luck(i), y = h * frac(luck(i + 7) + t * v) * .86,
            x = w * luck(i + 13) + 26 * s * Math.sin(t * .8 + i * 2.6), a = t * (.5 + luck(i + 3)) + i,
            k = (4 + 3.4 * luck(i + 21)) * s;
        g.save();
        g.translate(x, y);
        g.rotate(a);
        g.scale(1, .35 + .65 * Math.abs(Math.sin(a * 1.3)));
        g.fillStyle = ink(e.col[i % 2].map(v => v * .7 + 70), .75 * li);
        g.beginPath();
        g.moveTo(0, -k);
        g.bezierCurveTo(k * .9, -k * .5, k * .7, k * .6, 0, k);
        g.bezierCurveTo(-k * .7, k * .6, -k * .9, -k * .5, 0, -k);
        g.fill();
        g.restore();
      }
    }
    // flames on the first beat of every eight, only when a drop really lets go
    if (kind === "fire" && move === 1 && e.part === DROP && e.heat > .62) {
      const z = this.beat - (this.from ?? (this.from = this.beat)),
          k = z % 8 < 1.5 ? Math.sin(Math.PI * (z % 8) / 1.5) ** .6 : 0;
      if (k > .03)
        for (let i = 0; i < 8; i++) {
          const x = w / 2 + (i < 4 ? -1 : 1) * w * (.17 + .085 * (i % 4)),
              H = h * .2 * k * (.85 + .15 * Math.sin(t * 31 + i * 2));
          for (const [m, c, a] of [[1, [255, 74, 12], .5], [.72, [255, 150, 30], .6], [.4, [255, 236, 170], .8]]) {
            const b = 11 * s * m * k, y = H * m, lean = 5 * s * Math.sin(t * 17 + i),
                q = g.createLinearGradient(0, floor, 0, floor - y);
            q.addColorStop(0, ink(c, a));
            q.addColorStop(.6, ink(c, a * .7));
            q.addColorStop(1, ink(c, 0));
            g.fillStyle = q;
            g.beginPath();
            g.moveTo(x - b * .4, floor);
            g.bezierCurveTo(x - b * 1.5, floor - y * .4, x - b * .5 + lean, floor - y * .7, x + lean, floor - y);
            g.bezierCurveTo(x + b * .5 + lean, floor - y * .7, x + b * 1.5, floor - y * .4, x + b * .4, floor);
            g.fill();
          }
        }
    } else if (e.part !== DROP) this.from = undefined;
    g.restore();
  }
}
