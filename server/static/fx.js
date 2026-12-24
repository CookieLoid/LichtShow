// Moving graphics for the LED wall, drawn in white: the wall gives them the colours and the brightness of your
// lights. g is a canvas of w by h
// (h is always 30), s holds the music: run counts how far the picture has moved along with the beat, kick, jolt and
// light are 0..1, q is how
// far the build-up is, bars is the sound itself from low to high, dir and turn are 1 or -1 and differ per appearance.
const rnd = i => {
  const x = Math.sin(i * 78.2 + 5.3) * 43758.5453;
  return x - Math.floor(x);
};
const LOT = Float32Array.from({length: 2048}, (_, i) => rnd(i + 1)), luck = i => LOT[i & 2047],
    frac = x => x - Math.floor(x), TAU = Math.PI * 2, sin = Math.sin, cos = Math.cos,
    lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ink = (g, a) => {
  g.strokeStyle = g.fillStyle = `rgba(255,255,255,${lim(a).toFixed(3)})`;
};
const line = (g, x, y, a, b, l = .5) => {
  g.lineWidth = l;
  g.beginPath();
  g.moveTo(x, y);
  g.lineTo(a, b);
  g.stroke();
};
const ring = (g, x, y, r, l) => {
  g.lineWidth = l;
  g.beginPath();
  g.arc(x, y, Math.max(.1, r), 0, 7);
  g.stroke();
};
const ease = u => u * u * (3 - 2 * u);
const glow = (g, x, y, r, a) => {
  const q = g.createRadialGradient(x, y, 0, x, y, r);
  q.addColorStop(0, `rgba(255,255,255,${lim(a).toFixed(3)})`);
  q.addColorStop(.5, `rgba(255,255,255,${lim(a * .38).toFixed(3)})`);
  q.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = q;
  g.fillRect(x - r, y - r, r * 2, r * 2);
};
const wire = (g, x, y, size, a, b) => {   // a cube of lines, turned round two axes and seen in depth
  const P = [];
  for (let i = 0; i < 8; i++) {
    let X = i & 1 ? 1 : -1, Y = i & 2 ? 1 : -1, Z = i & 4 ? 1 : -1;
    [X, Z] = [X * cos(a) - Z * sin(a), X * sin(a) + Z * cos(a)];
    [Y, Z] = [Y * cos(b) - Z * sin(b), Y * sin(b) + Z * cos(b)];
    const k = 3.4 / (3.4 - Z);
    P.push([x + X * size * k, y + Y * size * k, Z]);
  }
  for (let i = 0; i < 8; i++)
    for (const j of [1, 2, 4])
      if (!(i & j)) {
        const p = P[i], q = P[i | j], z = (p[2] + q[2]) / 2;
        ink(g, .55 + .28 * z);
        line(g, p[0], p[1], q[0], q[1], .5 + .22 * (z + 1.4));
      }
};

export const FX = {
  warp(g, w, h, s) {                      // flying through the stars
    for (let i = 0; i < 110; i++) {
      const a = luck(i) * TAU, u = frac(luck(i + 400) + s.run * (.35 + .3 * luck(i + 90)) * s.dir),
          r = u ** 2.2 * w * .62 + .4, q = Math.max(0, u - .035 - .07 * s.jolt) ** 2.2 * w * .62 + .3;
      ink(g, u * 1.4);
      line(g, w / 2 + cos(a) * q, h / 2 + sin(a) * q * .8, w / 2 + cos(a) * r, h / 2 + sin(a) * r * .8,
          .25 + 1.1 * u);
    }
  },
  grid(g, w, h, s) {                      // the old computer landscape: a sun and a floor that rolls towards you
    const y0 = h * .52, r = h * (.3 + .03 * s.kick);
    g.save();
    g.beginPath();
    g.rect(0, 0, w, y0);
    g.clip();
    ink(g, .85);
    g.beginPath();
    g.arc(w / 2, y0, r * 1.25, 0, 7);
    g.fill();
    g.fillStyle = "#000";
    for (let i = 0; i < 6; i++)
      g.fillRect(0, y0 - (i + frac(s.run * 2)) * h * .062, w, h * (.03 - .004 * i));
    g.restore();
    for (let i = -16; i <= 16; i++) {
      ink(g, .55);
      line(g, w / 2 + i * w * .022, y0, w / 2 + i * w * .13, h, .35);
    }
    for (let k = 0; k < 9; k++) {
      const z = frac((k + s.run * 4) / 9) ** 2.3;
      ink(g, .25 + .75 * z);
      line(g, 0, y0 + (h - y0) * z, w, y0 + (h - y0) * z, .25 + .7 * z);
    }
    ink(g, .9);
    line(g, 0, y0, w, y0, .45);
    for (let i = 0; i < 26; i++) {
      ink(g, .3 + .5 * luck(i));
      g.fillRect(luck(i * 3) * w, luck(i * 5) * y0 * .8, .4, .4);
    }
  },
  cubes(g, w, h, s) {
    const k = 1 + .22 * s.kick;
    wire(g, w / 2, h / 2, h * .23 * k, s.run * 1.5 * s.turn, .5 + s.run * .8);
    for (const d of [-1, 1]) {
      wire(g, w / 2 + d * w * .25, h / 2, h * .13 * k, -s.run * 1.9 * d, 1 + s.run);
      wire(g, w / 2 + d * w * .42, h / 2, h * .08 * k, s.run * 2.3 * d, s.run * 1.3);
    }
  },
  orbit(g, w, h, s) {                     // the sound itself, bent into a circle
    const r = h * (.2 + .035 * s.kick), n = 72;
    g.lineCap = "round";
    for (const [x, m] of w > 50 ? [[.5, 1], [.17, .62], [.83, .62]] : [[.5, 1]])
      for (let i = 0; i < n; i++) {
        const b = s.bars[Math.min(47, Math.abs(i - n / 2) * 1.3 | 0)] / 100,
            a = i / n * TAU + Math.PI / 2 + s.run * .3 * s.turn, q = r * m, e = q + (.6 + b * h * .24) * m;
        ink(g, .35 + .65 * b);
        line(g, w * x + cos(a) * q, h / 2 + sin(a) * q, w * x + cos(a) * e, h / 2 + sin(a) * e, .8 * m);
      }
    glow(g, w / 2, h / 2, r * .95, .25 + .6 * s.kick);
  },
  speakers(g, w, h, s) {                  // big speakers that move with every kick
    const n = Math.max(1, Math.round(w / h / 1.05));
    for (let i = 0; i < n; i++) {
      const x = (i + .5) / n * w, y = h / 2, r = h * .42, p = s.kick;
      ink(g, .3);
      ring(g, x, y, r, .8);
      for (let k = 0; k < 6; k++) {
        ink(g, .12 + .16 * (k % 2) + .3 * p * (1 - k / 6));
        g.beginPath();
        g.arc(x, y, r * (.92 - .11 * k) * (1 + .05 * p * k), 0, 7);
        g.fill();
        g.fillStyle = "rgba(0,0,0,.5)";
        g.beginPath();
        g.arc(x, y, r * (.88 - .11 * k) * (1 + .05 * p * k), 0, 7);
        g.fill();
      }
      ink(g, .4 + .6 * p);
      g.beginPath();
      g.arc(x, y, r * (.2 + .06 * p), 0, 7);
      g.fill();
      for (let k = 0; k < 8; k++) {
        ink(g, .5);
        g.beginPath();
        g.arc(x + cos(k / 8 * TAU) * r * 1.06, y + sin(k / 8 * TAU) * r * 1.06, .4, 0, 7);
        g.fill();
      }
    }
  },
  arrows(g, w, h, s) {                    // arrows that run to the middle, faster and brighter towards the drop
    g.lineJoin = "miter";
    for (const d of [-1, 1])
      for (let i = 0; i < 9; i++) {
        const u = frac(i / 9 + s.run * .8), x = w / 2 + d * s.dir * -1 * (s.dir < 0 ? 1 - u : u) * w * .52 * -s.dir,
            z = d * h * .2;
        ink(g, sin(Math.PI * u) * (.35 + .65 * Math.max(s.q, s.light)));
        g.lineWidth = h * .075;
        g.beginPath();
        g.moveTo(x + z, h * .12);
        g.lineTo(x, h / 2);
        g.lineTo(x + z, h * .88);
        g.stroke();
      }
  },
  helix(g, w, h, s) {
    const n = 46;
    for (let i = 0; i < n; i++) {
      const x = (i + .5) / n * w, a = i * .32 + s.run * 3 * s.turn, y = h / 2, r = h * (.3 + .06 * s.kick),
          y1 = y + sin(a) * r, y2 = y - sin(a) * r;
      if (i % 2) {
        ink(g, .22);
        line(g, x, y1, x, y2, .3);
      }
      for (const [Y, z] of [[y1, cos(a)], [y2, -cos(a)]]) {
        ink(g, .55 + .45 * z);
        g.beginPath();
        g.arc(x, Y, .75 + .45 * z, 0, 7);
        g.fill();
      }
    }
  },
  ridges(g, w, h, s) {                    // mountains of sound, one behind the other
    for (let k = 0; k < 11; k++) {
      const y0 = h * (.2 + .078 * k), a = h * (.05 + .3 * s.light);
      g.beginPath();
      g.moveTo(-1, h + 1);
      for (let i = 0; i <= 60; i++) {
        const u = i / 60, c = Math.exp(-(((u - .5) / .23) ** 2)), b = s.bars[Math.abs(i - 30) * 1.5 | 0] / 100;
        g.lineTo(u * w,
            y0
            - c
            * (a * (.35 + .65 * b)
            * (.4 + .6 * Math.abs(sin(i * .7 + k * 2.1 + s.run * 2)) + .4 * sin(i * 1.9 - k + s.run))
            + .2));
      }
      g.lineTo(w + 1, h + 1);
      g.fillStyle = "#000";
      g.fill();
      ink(g, .3 + .065 * k);
      g.lineWidth = .5;
      g.stroke();
    }
  },
  kaleido(g, w, h, s) {                   // a kaleidoscope
    g.save();
    g.translate(w / 2, h / 2);
    g.rotate(s.run * .5 * s.turn);
    for (let k = 0; k < 12; k++) {
      g.save();
      g.rotate(k * TAU / 12);
      if (k % 2)
        g.scale(1, -1);
      for (let i = 0; i < 6; i++) {
        const d = (i + .6) * h * .17 + sin(s.run * 1.3 + i * 2) * h * .05,
            r = h * (.05 + .05 * luck(i + s.seed)) * (1 + .4 * s.kick), a = s.run * (luck(i * 3) - .5) * 5 + i;
        ink(g, .35 + .6 * (.5 + .5 * sin(s.run * 3 - i)));
        g.beginPath();
        for (let j = 0; j < 3; j++)
          g.lineTo(d + cos(a + j * 2.1) * r, d * .18 + sin(a + j * 2.1) * r);
        g.fill();
      }
      g.restore();
    }
    g.restore();
  },
  iris(g, w, h, s) {                      // a lens that closes towards the drop
    const R = w * .62, open = h * (.62 - .54 * ease(lim(s.q))) * (1 + .12 * s.kick), n = 9, t = s.run * .9 * s.turn;
    glow(g, w / 2, h / 2, open * 1.7, .9);
    g.save();
    g.translate(w / 2, h / 2);
    for (let i = 0; i < n; i++) {
      const a = i / n * TAU + t, b = a + TAU / n, c = a + TAU / n * 2.1;
      g.beginPath();
      g.moveTo(cos(a) * open, sin(a) * open);
      g.lineTo(cos(b) * open, sin(b) * open);
      g.lineTo(cos(c) * R, sin(c) * R);
      g.lineTo(cos(b) * R * 1.2, sin(b) * R * 1.2);
      g.lineTo(cos(a + .4) * R, sin(a + .4) * R);
      g.closePath();
      const v = 22 + 60 * (.5 + .5 * sin(a * 2 + 1));
      g.fillStyle = `rgb(${v},${v},${v})`;
      g.fill();
      ink(g, .55);
      g.lineWidth = .35;
      g.stroke();
    }
    g.restore();
  },
  code(g, w, h, s) {                      // falling signs
    const n = Math.floor(w / 2.6), tick = Math.floor(s.t * 7);
    for (let i = 0; i < n; i++) {
      const y = frac(luck(i * 3) + s.run * (.3 + .5 * luck(i))) * (h + 22) - 4;
      for (let k = 0; k < 9; k++) {
        const Y = Math.floor((y - k * 2.5) / 2.5) * 2.5;
        if (Y < -2 || Y > h)
          continue;
        const c = luck(i * 31 + (Y | 0) * 7 + (k ? 0 : tick)) * 16 | 0;
        ink(g, k ? .75 * (1 - k / 9) : 1);
        for (let b = 0; b < 4; b++)
          if (c & 1 << b)
            g.fillRect(i * 2.6 + (b % 2) * .95 + .3, Y + (b >> 1) * 1.05, .85, .9);
      }
    }
  },
  lava(g, w, h, s) {
    for (let i = 0; i < 9; i++) {
      const r = h * (.24 + .26 * luck(i)), x = w * (i + .5) / 9 + sin(s.t * .21 + i * 2) * w * .05,
          y = h * (.5 + .52 * sin(s.t * (.12 + .1 * luck(i * 3)) + i * 1.9));
      glow(g, x, y, r * 1.5, .75);
    }
  },
  aurora(g, w, h, s) {                    // northern lights
    for (let k = 0; k < 3; k++)
      for (let x = 0; x < w; x += .9) {
        const u = x / w * 5,
            y = h * (.42 + .1 * k) + h * .16 * sin(u * 1.1 + s.t * .16 + k * 2) + h * .06 * sin(u * 3.3 - s.t * .23),
            a = .5 * lim(.5 + .5 * sin(u * 2.1 - s.t * .3 + k * 3)) * (.6 + .4 * sin(x * 2.3 + s.t)),
            H = h * (.42 + .16 * sin(u * 1.7 + s.t * .2));
        const q = g.createLinearGradient(0, y - H, 0, y + h * .09);
        q.addColorStop(0, "rgba(255,255,255,0)");
        q.addColorStop(.75, `rgba(255,255,255,${lim(a * .7).toFixed(3)})`);
        q.addColorStop(.93, `rgba(255,255,255,${lim(a * 1.5).toFixed(3)})`);
        q.addColorStop(1, "rgba(255,255,255,0)");
        g.fillStyle = q;
        g.fillRect(x, y - H, .95, H + h * .09);
      }
  },
  bokeh(g, w, h, s) {
    for (let i = 0; i < 22; i++) {
      const r = h * (.06 + .15 * luck(i * 7)), x = frac(luck(i) + s.t * .006 * (luck(i * 3) - .5)) * (w + 8) - 4,
          y = frac(luck(i * 5) - s.t * (.008 + .012 * luck(i * 9))) * (h + 10) - 5,
          a = .12 + .34 * (.5 + .5 * sin(s.t * (.3 + .5 * luck(i)) + i * 2));
      ink(g, a);
      g.beginPath();
      g.arc(x, y, r, 0, 7);
      g.fill();
      ink(g, a * 1.3);
      ring(g, x, y, r, .3);
    }
  },
  pulse(g, w, h, s) {                     // a heartbeat across the wall: every kick leaves a peak
    const spike = u => u < .1 ? 0 : u < .16 ? -.18 : u < .24 ? 1 : u < .32 ? -.62 : u < .38 ? .16 : 0;
    for (const [o, l, a] of [[0, 2.2, .16], [0, .75, 1]]) {
      ink(g, a);
      g.lineWidth = l;
      g.lineJoin = "round";
      g.beginPath();
      for (let i = 0; i <= 160; i++) {
        const u = i / 160, z = frac(u * 4 - s.run * 2), y = spike(z) * (.32 + .1 * s.light);
        g.lineTo(u * w, h * (.52 - y));
      }
      g.stroke();
    }
    glow(g, w * .98, h * .52, h * .3, .4 + .5 * s.kick);
  },
  plus(g, w, h, s) {
    const b = s.run * 4, e = Math.floor(b) + ease(lim((b - Math.floor(b)) * 2.2)), d = h / 5;
    for (let j = 0; j < 5; j++)
      for (let i = 0; i < w / d; i++) {
        const x = (i + .5) * d, y = (j + .5) * d, o = (i + j) % 2 ? 1 : -1,
            r = d * (.24 + .13 * (o > 0 ? s.kick : s.light));
        g.save();
        g.translate(x, y);
        g.rotate(e * o * Math.PI / 4);
        ink(g, .35 + .65 * (o > 0 ? Math.max(.2, s.kick) : s.light));
        g.fillRect(-r, -r * .27, r * 2, r * .54);
        g.fillRect(-r * .27, -r, r * .54, r * 2);
        g.restore();
      }
  },
  honeycomb(g, w, h, s) {
    const r = h / 7.2, dx = r * 1.74, dy = r * 1.5, step = s.run * 2;
    for (let j = -1; j < h / dy + 1; j++)
      for (let i = -1; i < w / dx + 1; i++) {
        const x = (i + (j & 1 ? .5 : 0)) * dx, y = j * dy + r * .3, id = i * 13 + j * 57 + 900 + s.seed * 7,
            p = .5 + .5 * sin((luck(id) + step * .25) * TAU);
        g.beginPath();
        for (let k = 0; k < 6; k++)
          g.lineTo(x + cos(k * TAU / 6 + .5236) * r * .9, y + sin(k * TAU / 6 + .5236) * r * .9);
        g.closePath();
        ink(g, .05 + .85 * p ** 3);
        g.fill();
        ink(g, .28);
        g.lineWidth = .25;
        g.stroke();
      }
  },
  spiral(g, w, h, s) {
    g.lineCap = "round";
    for (let k = 0; k < 5; k++)
      for (let i = 0; i < 38; i++) {
        const u = i / 38, v = (i + 1) / 38, a = k / 5 * TAU + s.run * 1.6 * s.turn, f = q => {
          const r = q ** 1.35 * w * .58, z = a + q * 4.4 * s.turn;
          return [w / 2 + cos(z) * r, h / 2 + sin(z) * r * .85];
        }, p = f(u), q = f(v);
        ink(g, .25 + .75 * frac(u * 2 - s.run * 1.5) ** 2);
        line(g, ...p, ...q, .4 + 2.6 * u);
      }
  },
};
