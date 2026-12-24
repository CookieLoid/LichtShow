// Little moving pictures that show what a setting does. They run on their own clock of 120 beats a minute, except the four Intensity
// buttons: those show the real algorithm, with the music that plays now.
import {fit} from "./stage.js";
import {live, MODES, t as say} from "./core.js";

const P = [[255, 72, 120], [255, 181, 71], [90, 150, 255], [63, 211, 176]],
    PERM = [0, 3, 5, 1, 4, 2, 5, 0, 3, 1, 4, 2];
const mix = (a, b, f) => a.map((v, i) => Math.round(v + (b[i] - v) * f)), WHITE = [255, 255, 255];
const lerp = (x, xs, ys) => {
  for (let i = 1; i < xs.length; i++)
    if (x <= xs[i])
      return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
  return ys[ys.length - 1];
};
const env = (a, up, down) => a < 0 ? 0 : a < up ? (1 - Math.cos(Math.PI * a / up)) / 2 : Math.exp(-(a - up) / down);

function lamp(g, x, y, r, c, a) {
  g.fillStyle = "#262a36";
  g.beginPath();
  g.arc(x, y, r * .52, 0, 7);
  g.fill();
  if (a < .01) return;
  const q = g.createRadialGradient(x, y, 0, x, y, r * 1.25);
  q.addColorStop(0, `rgba(${mix(c, WHITE, .35)},${a})`);
  q.addColorStop(.38, `rgba(${c},${a})`);
  q.addColorStop(1, `rgba(${c},0)`);
  g.fillStyle = q;
  g.beginPath();
  g.arc(x, y, r * 1.25, 0, 7);
  g.fill();
}

const row = (g, x0, w, y, r, n, f) => {
  for (let i = 0; i < n; i++) {
    const [c, a] = f(i);
    lamp(g, x0 + w * (i + .5) / n, y, r, c, Math.min(1, a));
  }
};

// one lamp after the other: every so many beats a hit, with the rise and fall that belong to this strength
function hits(t, i, n, v) {
  const A = [0, .1, .4, .7, 1], up = lerp(v, A, [.7, .55, .16, .05, .004]),
      down = lerp(v, A, [1.5, 1.2, .5, .22, .07]), every = lerp(v, A, [2, 2, 1, .5, .25]);
  const step = every * .5, k = Math.floor(t / step);
  let b = 0;
  for (let j = 0; j < 14; j++)
    if (k - j >= 0 && PERM[(k - j) % 12] % n === i)
      b = Math.max(b, env(t - (k - j) * step, up, down));
  return [lerp(v, A, [.14, .16, .14, .1, .03]) + b * lerp(v, A, [.3, .5, .75, .95, 1]), k];
}

function curve(g, w, h, f, n = 80) {
  g.beginPath();
  for (let i = 0; i <= n; i++)
    g.lineTo(w * i / n, h - 5 - (h - 12) * f(i / n));
  g.strokeStyle = "#ffb547";
  g.lineWidth = 2;
  g.stroke();
  g.lineTo(w, h - 4);
  g.lineTo(0, h - 4);
  g.fillStyle = "rgba(255,181,71,.14)";
  g.fill();
}

const mark = (g, x, y, h) => {
  g.strokeStyle = "rgba(255,255,255,.35)";
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(x, 3);
  g.lineTo(x, h - 4);
  g.stroke();
  g.fillStyle = "#fff";
  g.beginPath();
  g.arc(x, y, 3.2, 0, 7);
  g.fill();
};

// a graph on the left, and a lamp on the right that does what the graph says
function graph(g, w, h, u, f, c = P[1]) {
  const W = w - h - 10;
  curve(g, W, h, f);
  mark(g, u * W, h - 5 - (h - 12) * f(u), h);
  lamp(g, w - h * .5, h / 2, h * .42, typeof c === "function" ? c(u) : c, f(u));
}

const VIZ = {
  mode: (g, w, h, t, v) => {
    if (live.S && live.S.settings.focus)
      // Focus mode: a picture that stands still, in the colours of your lights
      return row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6,
          i => [mix(calm[i], WHITE, .15), .3 + .11 * v * (1 + Math.sin(i * 2.1))]);
    // the one you chose shows your own lights
    const s = live.S && live.S.settings,
        mine = s && s.running && Math.abs(MODES[v][1] - s.intensity) < .02 && live.now && live.now.length;
    let L = mine ? live.trial || live.now : live.modes && live.modes[v] || Array(6).fill([0, 0, 0]);
    if (L.length > 8) L = Array.from({length: 8}, (_, i) => L[Math.round(i * (L.length - 1) / 7)]);
    row(g, 0, w, h / 2, Math.min(h * .42, w / (2 * L.length)), L.length, i => {
      const m = Math.max(...L[i]) / 255;
      return [m ? L[i].map(x => Math.round(x / m)) : WHITE, Math.pow(m, .72)];
    });
  },
  energy: (g, w, h, t, v) => {
    const order = [0, 8, 4, 12, 6, 14, 10, 2, 7, 15, 3, 11, 5, 13, 1, 9], n = Math.round(2 + 13 * v),
        p = t / .125 % 16, bw = w / 16;
    for (let i = 0; i < 16; i++) {
      const on = order.indexOf(i) < n, a = on ? .28 + .72 * env((p - i + 16) % 16 * .125, .001, .12) : .08;
      g.fillStyle = on ? `rgba(255,181,71,${a})` : "rgba(255,255,255,.08)";
      g.beginPath();
      g.roundRect(i * bw + 2, on ? 6 : h * .36, bw - 4, on ? h - 12 : h * .28, 4);
      g.fill();
    }
  },
  strobe_level: (g, w, h, t, v) => row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6,
      i => [P[2], .06 + v * (Math.floor(t / .25) % 6 === PERM[i] ? env(t % .25, .001, .07) : 0)]),
  softness: (g, w, h, t, v) => {
    const up = .03 + .25 * v, down = .06 + .7 * v;
    graph(g, w, h, t / 2.4 % 1, x => {
      const a = x * 2.4 % 1.2 - .1;
      return .06 + .9 * env(a, up, down * .55);
    });
  },
  white: (g, w, h, t, v) => row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6, i => {
    const k = Math.floor(t / .25), on = PERM[k % 12] === i;
    return [mix(P[0], WHITE, v), .08 + (on ? env(t % .25, .001, .1) : 0)];
  }),
  beat: (g, w, h, t, v) => row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6, i => {
    const k = Math.floor(t / .5);
    let b = 0;
    for (let j = 0; j < 6; j++)
      if (k - j >= 0 && PERM[(k - j) % 12] === i)
        b = Math.max(b, env(t - (k - j) * .5, .03, .22));
    return [P[3], .22 + Math.min(.78, .5 * v * b)];
  }),
  flow: (g, w, h, t, v) => row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6, i => {
    const s = (Math.sin(t * 1.5 * v - i * 1.05) + 1) / 2;
    return [mix(P[2], P[0], s), .2 + .75 * s * s];
  }),
  builds: (g, w, h, t, v) => {
    const u = t / 4 % 1;
    graph(g, w, h, u, x => {
      const e = x * x * .5 * v, k = Math.floor(16 * Math.pow(x, 2.2));
      return Math.min(1, .08 + e * (.45 + .55 * (k % 2)));
    }, x => mix(P[1], WHITE, x * x));
  },
  drops: (g, w, h, t, v) => graph(g, w, h, t / 3 % 1,
      x => x < .3 ? .06 : Math.min(1, .1 + v * .5 * Math.exp(-(x - .3) * 2.2) * (.5 + .5 * Math.cos((x - .3) * 90))),
      P[0]),
  contrast: (g, w, h, t, v) => graph(g, w, h, t / 4 % 1, x => {
    const s = 1 / (1 + Math.exp(-(Math.sin(x * 6.283 - 1.57)) * 6));
    return .42 + (s - .45) * .5 * v * (1 + .12 * Math.sin(x * 120));
  }, P[3]),
  voice: (g, w, h, t, v) => graph(g, w, h, t / 4 % 1,
      x => .14 + .42 * v * Math.max(0, Math.sin(x * 6.283 * 1.5)) ** 1.4, P[2]),
  genre: (g, w, h, t, v) => {
    g.fillStyle = "#9ca2b1";
    g.font = "11px system-ui";
    g.textBaseline = "middle";
    [["Ballad", 1 - .9 * v, 0], ["Techno", 1, 2]].forEach(([n, s, c], r) => {
      const y = h * (r ? .74 : .27);
      g.fillText(say(n), 0, y);
      row(g, 48, w - 48, y, Math.min(h * .23, w / 14), 6, i => [P[(c + i) % 4], hits(t, i, 6, s)[0]]);
    });
  },
  saturation: (g, w, h, t, v) => row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6,
      i => [mix(WHITE, P[i % 4], v), .85]),
  bright: (g, w, h, t, v) => row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6,
      i => [P[1], Math.pow(v[0] + (v[1] - v[0]) * i / 5, .72)]),
  size: (g, w, h, t, v) => {
    const n = {auto: 1 + Math.floor(t / 2) % 3, 1: 1, 25: 2, 50: 3, 100: 6}[v], k = Math.floor(t / .5);
    row(g, 0, w, h / 2, Math.min(h * .42, w / 12), 6, i => {
      let on = n === 6;
      for (let j = 0; j < n; j++)
        on = on || PERM[(k * n + j) % 12] === i || PERM[(k * n + j + 6) % 12] === i && n > 1 && j === 0 && false;
      return [P[k % 3], .1 + (on ? .9 * env(t % .5, .02, .2) : 0)];
    });
  },
};

// The colours of your lights for Focus mode, without how bright they are: they flow along slowly, and a light that is dark keeps its last one
const calm = Array(6).fill([200, 205, 220]);
let calmT = 0;

function follow(now) {
  const L = live.now || [], k = calmT ? 1 - Math.exp(-Math.min(500, Math.max(0, now - calmT)) / 900) : 1;
  if (!L.length)
    return;
  calmT = now;
  calm.forEach((c, i) => {
    const p = L[Math.round(i * (L.length - 1) / 5)], m = Math.max(...p);
    if (m > 3)
      calm[i] = c.map((x, j) => x + (p[j] / m * 255 - x) * k);
  });
}

const seen = new Set(),
    io =
    new IntersectionObserver(es => es.forEach(e => e.isIntersecting ? seen.add(e.target) : seen.delete(e.target)));

export function show(canvas, kind, value) {            // value(): the current value of the setting
  canvas.viz = [VIZ[kind], value];
  canvas.setAttribute("aria-hidden", "true");
  io.observe(canvas);
  return canvas;
}

const still = matchMedia("(prefers-reduced-motion: reduce)");

export function tick(now) {
  const focus = live.S && live.S.settings.focus;
  if (focus)
    follow(now);
  for (const c of seen) {
    const [g, w, h] = fit(c);
    if (w)
      c.viz[0](g, w, h, still.matches || focus ? 1.3 : now / 1000, c.viz[1]());
  }
}
