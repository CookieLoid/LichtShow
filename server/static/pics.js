// Moving pictures for the LED wall: when a song sings of a waterfall, the wall shows one for a moment. The wall is
// always 30
// high and as wide as it gets, however many LEDs it has: big and simple shapes read best. t is the seconds since the
// picture came up.
const rnd = i => {
  const x = Math.sin(i * 91.7 + 3.1) * 43758.5453;
  return x - Math.floor(x);
};
const LOT = Float32Array.from({length: 2048}, (_, i) => rnd(i + 1)), luck = i => LOT[i & 2047],
    frac = x => x - Math.floor(x), TAU = Math.PI * 2, sin = Math.sin, cos = Math.cos;
const sky = (g, w, h, ...c) => {
  const q = g.createLinearGradient(0, 0, 0, h);
  c.forEach((x, i) => q.addColorStop(i / (c.length - 1), x));
  g.fillStyle = q;
  g.fillRect(0, 0, w, h);
};
const disc = (g, x, y, r, c) => {
  g.fillStyle = c;
  g.beginPath();
  g.arc(x, y, Math.max(.4, r), 0, 7);
  g.fill();
};
const shape = (g, pts, c) => {
  g.fillStyle = c;
  g.beginPath();
  pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
  g.closePath();
  g.fill();
};
const line = (g, x, y, a, b, c, l = 1) => {
  g.strokeStyle = c;
  g.lineWidth = l;
  g.beginPath();
  g.moveTo(x, y);
  g.lineTo(a, b);
  g.stroke();
};
const night = (g, w, h, t, n = 46) => {
  for (let i = 0; i < n; i++) {
    g.globalAlpha = .25 + .75 * (.5 + .5 * sin(t * (1 + 2 * luck(i)) + i * 2.4)) ** 2;
    g.fillStyle = i % 5 ? "#fff" : "#ffe2a0";
    const s = i % 7 ? 1 : 2;
    g.fillRect(luck(i * 3) * w | 0, luck(i * 3 + 1) * h | 0, s, s);
  }
  g.globalAlpha = 1;
};
const heart = (g, x, y, s, c) => {
  g.fillStyle = c;
  g.beginPath();
  for (let a = 0; a < TAU; a += .16) {
    const X = 16 * sin(a) ** 3, Y = -(13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a));
    g.lineTo(x + X * s / 16, y + Y * s / 16);
  }
  g.fill();
};
const hills = (g, w, h, base, high, seed, c) => {
  const p = [[0, h]];
  for (let x = 0; x <= w + 4; x += 4)
    p.push([x, base - high * (.5 + .32 * sin(x * .045 + seed) + .22 * sin(x * .11 + seed * 3))]);
  p.push([w + 4, h]);
  shape(g, p, c);
};
const cloud = (g, x, y, s, c) => {
  for (const [a, b, r] of [[-1, .1, .5], [-.4, -.25, .62], [.3, -.35, .72], [.95, .05, .52], [0, .2, .6]])
    disc(g, x + a * s, y + b * s, r * s, c);
};

export const PICS = {
  waterfall(g, w, h, t) {
    sky(g, w, h, "#0b4a7a", "#0a6aa6", "#0d3b66");
    for (let x = 0; x < w; x++)
      for (let k = 0; k < 3; k++) {
        const p = luck(x * 3 + k), y = frac(p + t * (.55 + .5 * luck(x + k * 77))) * (h * 1.4) - h * .3;
        g.fillStyle = `rgba(${170 + 70 * p},${225 + 20 * p},255,${.25 + .5 * luck(x * 7 + k)})`;
        g.fillRect(x, y, 1, h * (.14 + .22 * p));
      }
    for (let i = 0; i < w / 4; i++)
      disc(g, luck(i * 5) * w, h - luck(i) * h * .16 * (1 + .5 * sin(t * 5 + i * 2)), h * (.05 + .07 * luck(i * 9)),
          "rgba(230,248,255,.4)");
    for (const s of [0, 1])
      for (let i = 0; i < 9; i++)
        disc(g, s ? w - luck(i + 9) * w * .1 : luck(i) * w * .1, i / 8 * h, h * .13, i % 2 ? "#123026" : "#0c2119");
  },
  rain(g, w, h, t) {
    sky(g, w, h, "#0a1424", "#142a45");
    for (let i = 0; i < w * .9; i++) {
      const p = luck(i * 2), y = frac(p + t * (1.1 + .6 * luck(i))) * h * 1.2 - 3,
          x = luck(i * 5) * (w + 10) - y * .18;
      line(g, x, y, x - h * .03, y + h * .2, `rgba(150,195,255,${.35 + .5 * p})`);
    }
    for (let i = 0; i < w / 7; i++) {
      const z = frac(luck(i) + t * 1.4);
      g.strokeStyle = `rgba(170,210,255,${.8 * (1 - z)})`;
      g.beginPath();
      g.ellipse(luck(i * 11) * w, h - 1.5, 4 * z, 1.2 * z, 0, 0, 7);
      g.stroke();
    }
  },
  ocean(g, w, h, t) {
    sky(g, w, h, "#07203f", "#0c4c7d", "#0b5f8f");
    ["#0e6ea0", "#0b5a8a", "#083f6b"].forEach((c, k) => {
      const y0 = h * (.42 + .19 * k), p = [[0, h]];
      for (let x = 0; x <= w; x += 2)
        p.push([x,
            y0 + h * .09 * sin(x * (.06 + .014 * k) - t * (1.3 + .4 * k) + k * 2)
            + h * .04 * sin(x * .17 + t * 2 + k)]);
      p.push([w, h]);
      shape(g, p, c);
      g.strokeStyle = "rgba(205,240,255,.75)";
      g.lineWidth = 1;
      g.beginPath();
      p.slice(1, -1).forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
      g.stroke();
    });
  },
  fire(g, w, h, t) {
    sky(g, w, h, "#120303", "#3a0a02");
    for (const [c, k, o] of [["#c71f05", 1, 0], ["#ff6a00", .74, 9], ["#ffd23c", .42, 21]]) {
      const p = [[0, h]];
      for (let x = 0; x <= w; x += 2) {
        const n = .5 + .3 * sin(x * .21 + t * 5.1 + o) + .2 * sin(x * .5 - t * 7.3 + o * 2),
            q = .55 + .45 * sin(x * .07 + t * 1.7 + o);
        p.push([x, h - h * k * (.25 + .8 * n * q)]);
      }
      p.push([w, h]);
      shape(g, p, c);
    }
    for (let i = 0; i < 26; i++) {
      const z = frac(luck(i) + t * (.35 + .3 * luck(i + 5)));
      g.fillStyle = `rgba(255,190,80,${1 - z})`;
      g.fillRect(luck(i * 3) * w + 3 * sin(t * 3 + i), h - z * h * 1.1, 1, 1);
    }
  },
  stars(g, w, h, t) {
    sky(g, w, h, "#03040f", "#0c1236");
    night(g, w, h, t, 90);
    const z = frac(t / 2.6), k = Math.floor(t / 2.6), x = w * (.1 + .7 * luck(k * 7)) + z * w * .35,
        y = h * .1 * luck(k) + z * h * .8;
    if (z < .55)
      for (let i = 0; i < 12; i++) {
        g.fillStyle = `rgba(255,255,255,${(1 - i / 12) * (1 - z)})`;
        g.fillRect(x - i * 1.5, y - i * h / w * 3.4, 2, 1);
      }
  },
  clouds(g, w, h, t) {
    sky(g, w, h, "#2f86d6", "#8ec9f2");
    for (let i = 0; i < 7; i++) {
      const s = h * (.13 + .13 * luck(i));
      cloud(g, frac(luck(i * 3) + t * (.012 + .012 * luck(i))) * (w + s * 4) - s * 2, h * (.2 + .6 * luck(i * 5)), s,
          i % 2 ? "rgba(255,255,255,.95)" : "rgba(226,240,252,.9)");
    }
  },
  sun(g, w, h, t) {
    sky(g, w, h, "#e2571b", "#ff9d2e", "#ffcf5c");
    const x = w / 2, y = h * .55;
    for (let i = 0; i < 14; i++) {
      const a = i / 14 * TAU + t * .22, b = .1;
      shape(g, [[x, y], [x + cos(a - b) * w, y + sin(a - b) * w], [x + cos(a + b) * w, y + sin(a + b) * w]],
          "rgba(255,240,170,.35)");
    }
    disc(g, x, y, h * (.31 + .02 * sin(t * 2)), "#fff2b0");
    disc(g, x, y, h * .25, "#fffbe6");
  },
  moon(g, w, h, t) {
    sky(g, w, h, "#050a1f", "#16244f");
    night(g, w, h, t, 40);
    const x = w * .5, y = h * .46, r = h * .34;
    disc(g, x, y, r * 1.35, "rgba(200,215,255,.13)");
    disc(g, x, y, r, "#e9edf8");
    for (const [a, b, q] of [[-.35, -.2, .2], [.25, .3, .26], [.35, -.35, .13], [-.15, .45, .12]])
      disc(g, x + a * r, y + b * r, q * r, "#c3cbe0");
    cloud(g, frac(t * .02 + .3) * (w + 40) - 20, h * .72, h * .13, "rgba(70,86,130,.75)");
  },
  heart(g, w, h, t) {
    sky(g, w, h, "#1f0512", "#4a0a26");
    const b = Math.exp(-frac(t * 1.15) * 5) * .16 + Math.exp(-frac(t * 1.15 - .22) * 6) * .1;
    for (let i = 0; i < 9; i++) {
      const z = frac(luck(i) + t * .16);
      g.globalAlpha = 1 - z;
      heart(g, luck(i * 3) * w, h * (1.1 - 1.2 * z), h * .08, "#ff6f9d");
    }
    g.globalAlpha = 1;
    heart(g, w / 2, h * .47, h * (.36 + b * .7), "#ff2d5f");
    heart(g, w / 2 - h * .03, h * .43, h * (.22 + b * .5), "#ff6488");
  },
  lightning(g, w, h, t) {
    const T = 1.7, k = Math.floor(t / T), z = t / T - k, on = Math.exp(-z * 7);
    sky(g, w, h, `rgb(${22 + 60 * on},${20 + 60 * on},${46 + 80 * on})`, "#0b0b1c");
    let x = w * (.15 + .7 * luck(k * 3)), y = 0;
    if (z < .4)
      for (let i = 0; y < h; i++) {
        const a = x + (luck(k * 17 + i) - .5) * w * .07, b = y + h * .16;
        line(g, x, y, a, b, `rgba(225,230,255,${on})`, 2);
        if (i === 2)
          line(g, x, y, x + w * .05, y + h * .3, `rgba(180,190,255,${on})`);
        x = a;
        y = b;
      }
    for (let i = 0; i < 8; i++)
      cloud(g, (i + .5) / 8 * w + 3 * sin(t * .4 + i), h * .06, h * .15, i % 2 ? "#2a2c48" : "#363a5c");
  },
  snow(g, w, h, t) {
    sky(g, w, h, "#16263f", "#3a5b84");
    for (let i = 0; i < 90; i++) {
      const p = luck(i), y = frac(p + t * (.1 + .12 * luck(i + 3))) * (h + 3) - 2;
      g.fillStyle = `rgba(255,255,255,${.5 + .5 * p})`;
      const s = i % 4 ? 1 : 2;
      g.fillRect(luck(i * 7) * w + 3 * sin(t * .9 + i), y, s, s);
    }
    hills(g, w, h, h * 1.02, h * .2, 1, "#e8f1fb");
  },
  petals(g, w, h, t) {
    sky(g, w, h, "#143322", "#285c3a");
    const C = ["#ff7eb0", "#ffd166", "#f4f1ff", "#ff5f6d", "#b78cff"];
    for (let i = 0; i < 9; i++) {
      const x = (i + .5) / 9 * w, y = h * (.42 + .3 * luck(i)),
          r = h * (.11 + .05 * luck(i * 3)) * Math.min(1, .3 + t * .8), a = sin(t * .8 + i) * .5;
      line(g, x, y, x + 2 * sin(t + i), h, "#4fae62");
      for (let k = 0; k < 6; k++)
        disc(g, x + cos(a + k / 6 * TAU) * r, y + sin(a + k / 6 * TAU) * r, r * .62, C[i % 5]);
      disc(g, x, y, r * .55, i % 5 === 1 ? "#a85b1d" : "#ffd84a");
    }
  },
  eyes(g, w, h, t) {
    sky(g, w, h, "#0c0a18", "#1d1533");
    const z = frac(t / 3.1), open = z > .93 ? Math.abs(z - .965) / .035 : 1, look = sin(t * .9) * .45;
    for (const s of [-1, 1]) {
      const x = w / 2 + s * h * .95, y = h / 2, r = h * .6;
      g.save();
      g.beginPath();
      g.moveTo(x - r, y);
      g.quadraticCurveTo(x, y - h * .62 * open, x + r, y);
      g.quadraticCurveTo(x, y + h * .62 * open, x - r, y);
      g.clip();
      g.fillStyle = "#f4f6ff";
      g.fillRect(x - r, 0, r * 2, h);
      disc(g, x + look * r * .5, y, h * .24, "#2aa7d8");
      disc(g, x + look * r * .5, y, h * .12, "#05070d");
      disc(g, x + look * r * .5 + h * .07, y - h * .08, h * .05, "#fff");
      g.restore();
      g.strokeStyle = "#b99cff";
      g.lineWidth = 1.4;
      g.beginPath();
      g.moveTo(x - r, y);
      g.quadraticCurveTo(x, y - h * .62 * open, x + r, y);
      g.stroke();
    }
  },
  diamonds(g, w, h, t) {
    sky(g, w, h, "#050a18", "#101c3c");
    for (let i = 0; i < 5; i++) {
      const x = (i + .5) / 5 * w, y = h * (.5 + .06 * sin(t * 1.3 + i * 2)), s = h * (i === 2 ? .36 : .22),
          q = s * (.72 + .28 * cos(t * .9 + i));
      shape(g, [[x - q, y - s * .35], [x - q * .55, y - s * .8], [x, y - s * .35]], "#bfeaff");
      shape(g, [[x - q * .55, y - s * .8], [x + q * .55, y - s * .8], [x, y - s * .35]], "#f2fcff");
      shape(g, [[x + q * .55, y - s * .8], [x + q, y - s * .35], [x, y - s * .35]], "#8fd2f7");
      shape(g, [[x - q, y - s * .35], [x, y - s * .35], [x, y + s]], "#5cb6ea");
      shape(g, [[x + q, y - s * .35], [x, y - s * .35], [x, y + s]], "#2f86c9");
      const f = Math.max(0, sin(t * 2.1 + i * 1.9)) ** 8;
      g.globalAlpha = f;
      line(g, x - s * .6, y - s * .6, x + s * .2, y - s * .6, "#fff");
      line(g, x - s * .2, y - s, x - s * .2, y - s * .2, "#fff");
      g.globalAlpha = 1;
    }
  },
  money(g, w, h, t) {
    sky(g, w, h, "#04170c", "#0c3a1f");
    for (let i = 0; i < 16; i++) {
      const y = frac(luck(i) + t * (.2 + .15 * luck(i * 3))) * h * 1.5 - h * .25,
          x = luck(i * 7) * w + 4 * sin(t * 1.5 + i), a = sin(t * 1.8 + i * 2), W = h * .34,
          H = h * .17 * (.35 + .65 * Math.abs(cos(t * 1.4 + i)));
      g.save();
      g.translate(x, y);
      g.rotate(a * .5);
      g.fillStyle = i % 2 ? "#5fcf7f" : "#3fae62";
      g.fillRect(-W / 2, -H / 2, W, H);
      g.fillStyle = "#d9f7dd";
      g.beginPath();
      g.ellipse(0, 0, H * .32, H * .32, 0, 0, 7);
      g.fill();
      g.restore();
    }
    for (let i = 0; i < 7; i++) {
      const y = frac(luck(i + 50) + t * .45) * h * 1.3 - 3;
      g.fillStyle = "#ffd447";
      g.beginPath();
      g.ellipse(luck(i * 13 + 4) * w, y, h * .07 * Math.abs(cos(t * 4 + i)) + .6, h * .07, 0, 0, 7);
      g.fill();
    }
  },
  city(g, w, h, t) {
    sky(g, w, h, "#0a0b26", "#3b1d52", "#a63d5e");
    for (const [c, sp, k, hi] of [["#1d1838", 1.2, 0, .8], ["#0b0a1a", 3, 40, .62]]) {
      const W = 9, off = t * sp, n0 = Math.floor(off / W);
      for (let i = -1; i <= w / W + 1; i++) {
        const id = n0 + i + 500 + k, H = h * hi * (.35 + .65 * luck(id)), x = i * W - (off - n0 * W);
        g.fillStyle = c;
        g.fillRect(x, h - H, W - 1, H);
        for (let y = h - H + 2; y < h - 1; y += 3)
          for (let q = 1; q < W - 2; q += 2)
            if (luck(id * 31 + y * 7 + q | 0) > .52) {
              g.fillStyle = luck(id + q) > .3 ? "#ffd27a" : "#8fd0ff";
              g.fillRect(Math.round(x + q), y | 0, 1, 1);
            }
      }
    }
  },
  road(g, w, h, t) {
    sky(g, w, h, "#120a2c", "#5b2350");
    disc(g, w / 2, h * .42, h * .2, "#ffb45e");
    g.fillStyle = "#0b0d14";
    g.fillRect(0, h * .42, w, h);
    hills(g, w, h * .5, h * .46, h * .16, 4, "#1c1330");
    g.fillStyle = "#0b0d14";
    g.fillRect(0, h * .45, w, h);
    const y0 = h * .45, x = w / 2 + 5 * sin(t * .5);
    shape(g, [[x - 1, y0], [x + 1, y0], [w / 2 + h * 1.15, h], [w / 2 - h * 1.15, h]], "#2a2d3a");
    for (let i = 0; i < 7; i++) {
      const z = frac(i / 7 + t * .7) ** 2.4, a = Math.min(1, z * 1.35 + .02), X = q => x + (w / 2 - x) * q,
          Y = q => y0 + (h - y0) * q;
      shape(g, [[X(z) - z, Y(z)], [X(z) + z, Y(z)], [X(a) + a * 1.6, Y(a)], [X(a) - a * 1.6, Y(a)]], "#ffe28a");
      for (const s of [-1, 1])
        disc(g, X(z) + s * h * 1.3 * z, Y(z), 1.4 * z + .4, s < 0 ? "#ff5a4d" : "#fff");
    }
  },
  butterflies(g, w, h, t) {
    sky(g, w, h, "#0f2a3d", "#1d5a56");
    const C = ["#ff9f45", "#6fb6ff", "#ff72b6", "#ffe066", "#a78bff"];
    for (let i = 0; i < 8; i++) {
      const x = frac(luck(i) + t * (.03 + .03 * luck(i * 3))) * (w + 20) - 10,
          y = h * (.5 + .32 * sin(t * (.7 + .5 * luck(i)) + i * 2)), s = h * (.1 + .08 * luck(i * 5)),
          f = .25 + .75 * Math.abs(sin(t * 6 + i));
      g.fillStyle = C[i % 5];
      for (const q of [-1, 1]) {
        g.beginPath();
        g.ellipse(x + q * s * f * .75, y - s * .4, s * f * .8, s * .75, q * .5, 0, 7);
        g.fill();
        g.beginPath();
        g.ellipse(x + q * s * f * .55, y + s * .5, s * f * .55, s * .5, -q * .4, 0, 7);
        g.fill();
      }
      line(g, x, y - s * .7, x, y + s * .8, "#1a1020", 1.2);
    }
  },
  birds(g, w, h, t) {
    sky(g, w, h, "#2c2a5c", "#d9617a", "#ffb870");
    disc(g, w * .5, h * .8, h * .24, "#fff0b8");
    for (let i = 0; i < 12; i++) {
      const k = i - 5.5, x = frac(t * .055 + .42 + luck(i) * .03 - Math.abs(k) * .055) * (w + 30) - 15,
          y = h * (.4 + k * .06) + sin(t * 2 + i) * .8, s = h * .11, f = sin(t * 7 + i * 1.3) * s * .8;
      g.strokeStyle = "#160f26";
      g.lineWidth = 1.5;
      g.beginPath();
      g.moveTo(x - s, y - f);
      g.quadraticCurveTo(x - s * .4, y - s * .3, x, y);
      g.quadraticCurveTo(x + s * .4, y - s * .3, x + s, y - f);
      g.stroke();
    }
  },
  rainbow(g, w, h, t) {
    sky(g, w, h, "#3f8fd2", "#a9dcf5");
    const n = Math.min(1, t / 1.6);
    ["#ff4040", "#ff9a2e", "#ffe14a", "#44d06a", "#3f8cff", "#9a5bff"].forEach((c, i) => {
      g.strokeStyle = c;
      g.lineWidth = h * .075;
      g.beginPath();
      g.ellipse(w / 2, h * 1.1, w * .4 - i * h * .075, h * .98 - i * h * .075, 0, Math.PI, Math.PI * (1 + n));
      g.stroke();
    });
    cloud(g, w * .11, h * .82, h * .17, "#fff");
    cloud(g, w * .89, h * .82, h * .17, "#fff");
  },
  clock(g, w, h, t) {
    sky(g, w, h, "#0e1020", "#262a4d");
    const x = w / 2, y = h / 2, r = h * .44;
    disc(g, x, y, r, "#e8ddb8");
    disc(g, x, y, r * .88, "#171a30");
    for (let i = 0; i < 12; i++) {
      const a = i / 12 * TAU;
      line(g, x + cos(a) * r * .68, y + sin(a) * r * .68, x + cos(a) * r * .82, y + sin(a) * r * .82, "#ffe9a8",
          i % 3 ? 1 : 1.8);
    }
    const k = Math.floor(t * 2) + 1 - Math.exp(-frac(t * 2) * 9), a = k / 12 * TAU - TAU / 4, b = k / 144 * TAU - 1;
    line(g, x, y, x + cos(a) * r * .66, y + sin(a) * r * .66, "#fff", 1.5);
    line(g, x, y, x + cos(b) * r * .42, y + sin(b) * r * .42, "#ffb84a", 2);
    disc(g, x, y, 1.3, "#fff");
    for (const s of [-1, 1])
      for (let i = 1; i < 6; i++) {
        g.strokeStyle = `rgba(255,220,150,${.5 - .08 * i})`;
        g.lineWidth = 1;
        g.beginPath();
        g.ellipse(x, y, r + (i + frac(t)) * h * .22, r + (i + frac(t)) * h * .22, 0, s > 0 ? -.7 : Math.PI - .7,
            s > 0 ? .7 : Math.PI + .7);
        g.stroke();
      }
  },
  glass(g, w, h, t) {
    sky(g, w, h, "#071018", "#12283a");
    const u = 1 - Math.exp(-(t % 5) * .9);
    for (let i = 0; i < 34; i++) {
      const a = luck(i) * TAU, d = (.12 + luck(i * 3)) * w * .55 * (.15 + .85 * u), x = w / 2 + cos(a) * d,
          y = h / 2 + sin(a) * d * .5, s = h * (.07 + .16 * luck(i * 5)), r = t * (luck(i * 7) - .5) * 2 + i;
      shape(g, [0, 2.2, 4.1].map(q => [x + cos(r + q) * s, y + sin(r + q) * s]),
          `rgba(${150 + 100 * luck(i * 9)},225,255,${.35 + .6 * Math.abs(sin(t * 1.4 + i))})`);
    }
  },
  bubbles(g, w, h, t) {
    sky(g, w, h, "#0b2b45", "#12617f");
    for (let i = 0; i < 26; i++) {
      const r = h * (.03 + .11 * luck(i * 3)),
          y = h * 1.15 - frac(luck(i) + t * (.09 + .16 * luck(i + 9))) * h * 1.35,
          x = luck(i * 7) * w + 3 * sin(t * 1.3 + i);
      disc(g, x, y, r, "rgba(170,230,255,.22)");
      g.strokeStyle = "rgba(220,248,255,.9)";
      g.lineWidth = 1;
      g.beginPath();
      g.arc(x, y, r, 0, 7);
      g.stroke();
      g.fillStyle = "#fff";
      g.fillRect(x - r * .5, y - r * .55, 1, 1);
    }
  },
  planets(g, w, h, t) {
    sky(g, w, h, "#02030c", "#150f33");
    night(g, w, h, t, 60);
    const x = w * (.56 - .012 * t), y = h * .48, r = h * .3;
    g.save();
    g.translate(x, y);
    g.rotate(-.32);
    const ring = (a, b) => {
      g.strokeStyle = "#f0d7a2";
      g.lineWidth = 2;
      g.beginPath();
      g.ellipse(0, 0, r * 1.75, r * .42, 0, a, b);
      g.stroke();
    };
    ring(Math.PI, TAU);
    disc(g, 0, 0, r, "#e0914e");
    g.save();
    g.beginPath();
    g.arc(0, 0, r, 0, 7);
    g.clip();
    g.fillStyle = "#c26f39";
    for (const q of [-.5, -.05, .42])
      g.fillRect(-r, q * r, r * 2, r * .2);
    g.fillStyle = "rgba(0,0,20,.4)";
    g.beginPath();
    g.arc(r * .55, r * .2, r, 0, 7);
    g.fill();
    g.restore();
    ring(0, Math.PI);
    g.restore();
    disc(g, w * .2 + t * .6, h * .3, h * .1, "#6fb3ff");
    disc(g, w * .85 + t * .3, h * .72, h * .06, "#ff7e8c");
  },
  fireworks(g, w, h, t) {
    sky(g, w, h, "#04040e", "#0d0a24");
    const C = [[255, 90, 90], [255, 210, 90], [110, 200, 255], [190, 130, 255], [120, 255, 170]];
    for (let k = 0; k < 4; k++) {
      const q = t * .55 + k * .27, n = Math.floor(q), z = q - n, id = n * 11 + k * 37,
          x = w * (.12 + .76 * luck(id)), y = h * (.22 + .32 * luck(id + 1)), c = C[id % 5];
      if (z < .22) {
        g.fillStyle = "#ffe9b0";
        g.fillRect(x, h - (h - y) * z / .22, 1, 2);
        continue;
      }
      const u = (z - .22) / .78, r = h * .5 * (1 - (1 - u) ** 3);
      for (let i = 0; i < 22; i++) {
        const a = i / 22 * TAU, R = r * (i % 2 ? 1 : .62);
        g.fillStyle = `rgba(${c},${(1 - u) ** 1.4})`;
        g.fillRect(x + cos(a) * R, y + sin(a) * R + u * u * h * .16, 1.6, 1.6);
      }
    }
  },
  mountains(g, w, h, t) {
    sky(g, w, h, "#20325e", "#e38a6a", "#ffd9a0");
    disc(g, w * .62, h * (.62 - Math.min(.2, t * .02)), h * .16, "#fff3cf");
    [["#6b6f9c", 13, .72, 0], ["#434a78", 10, .82, 5], ["#1e2547", 14, .95, 9]].forEach(([c, n, b, s], k) => {
      const p = [[-5, h]];
      for (let i = 0; i <= n; i++)
        p.push([(i / n) * (w + 24) - 12 - (t * (k + 1) * .25) % 4,
            h * b - h * (i % 2 ? .42 - .1 * k : .06) * (.7 + .5 * luck(i + s))]);
      p.push([w + 20, h]);
      shape(g, p, c);
      if (!k)
        for (let i = 2; i < p.length - 2; i += 2) {
          const [x, y] = p[i];
          shape(g, [[x, y], [x - 2.4, y + h * .09], [x + 2.4, y + h * .09]], "#fff");
        }
    });
  },
  wings(g, w, h, t) {
    sky(g, w, h, "#0a1230", "#25356e");
    disc(g, w / 2, h * .5, h * .5, "rgba(190,215,255,.16)");
    disc(g, w / 2, h * .5, h * .28, "rgba(225,238,255,.22)");
    const f = .16 * sin(t * 2.2);
    for (const s of [-1, 1])
      for (let i = 9; i >= 0; i--) {
        const a = -1.02 + i * .19 - f * (1 - i / 12), L = h * (1.28 - .085 * i), W = h * .075;
        g.save();
        g.translate(w / 2 + s * 1.4, h * .62);
        g.scale(s, 1);
        g.rotate(a);
        g.fillStyle = i % 2 ? "#ffffff" : "#c9dcff";
        g.beginPath();
        g.ellipse(L * .5, 0, L * .5, W, 0, 0, 7);
        g.fill();
        g.restore();
      }
    for (let i = 0; i < 9; i++) {
      const y = frac(luck(i) + t * .1) * h * 1.2 - 2;
      g.fillStyle = "rgba(235,243,255,.8)";
      g.beginPath();
      g.ellipse(luck(i * 3) * w + 3 * sin(t + i), y, 1.3, .5, sin(t * 1.4 + i), 0, 7);
      g.fill();
    }
  },
  crown(g, w, h, t) {
    sky(g, w, h, "#2a0a3a", "#5a1547");
    for (let i = 0; i < 16; i++) {
      const a = i / 16 * TAU + t * .15;
      shape(g,
          [[w / 2, h / 2], [w / 2 + cos(a - .06) * w, h / 2 + sin(a - .06) * w],
          [w / 2 + cos(a + .06) * w, h / 2 + sin(a + .06) * w]],
          "rgba(255,205,110,.14)");
    }
    const x = w / 2, y = h * .78, s = h * .62, P = [[-1, 0]];
    for (let i = 0; i < 5; i++) {
      P.push([-1.12 + i * .56, -(i % 2 ? .62 : i === 2 ? 1.08 : .8)]);
      if (i < 4)
        P.push([-.84 + i * .56, -.36]);
    }
    P.push([1, 0]);
    shape(g, P.map(([a, b]) => [x + a * s, y + b * s]), "#ffc93c");
    g.fillStyle = "#e09b1a";
    g.fillRect(x - s, y - s * .16, s * 2, s * .2);
    P.forEach(([a, b], i) => {
      if (i % 2)
        disc(g, x + a * s, y + b * s, h * .042, ["#ff5470", "#7fe0ff", "#fff1b8"][i % 3]);
    });
    for (let i = 0; i < 5; i++)
      disc(g, x + (i - 2) * s * .42, y - s * .06, h * .032, ["#ff4d6d", "#5ec8ff", "#7dff9b"][i % 3]);
    for (let i = 0; i < 10; i++) {
      const a = Math.max(0, sin(t * 3 + i * 2.1)) ** 6, X = x + (luck(i) - .5) * s * 2.4,
          Y = h * (.1 + .6 * luck(i * 3));
      g.globalAlpha = a;
      line(g, X - 1.6, Y, X + 1.6, Y, "#fff", .6);
      line(g, X, Y - 1.6, X, Y + 1.6, "#fff", .6);
    }
    g.globalAlpha = 1;
  },
  disco(g, w, h, t) {
    sky(g, w, h, "#0a0718", "#1b0f33");
    const C = ["#ff5fa8", "#5fd0ff", "#ffe066", "#9dff8a", "#c08bff"], x = w / 2, y = h * .52, r = h * .36;
    for (let i = 0; i < 60; i++) {
      const a = luck(i) * TAU + t * .45, d = h * (.5 + luck(i * 3) * 1.5), X = x + cos(a) * d * 1.15,
          Y = y + sin(a) * d * .55;
      g.globalAlpha = .35 + .5 * luck(i * 5);
      g.fillStyle = C[i % 5];
      g.beginPath();
      g.ellipse(X, Y, 1.5, .8, a, 0, 7);
      g.fill();
    }
    g.globalAlpha = 1;
    line(g, x, 0, x, y - r, "#8f97b3", .7);
    disc(g, x, y, r, "#39405c");
    for (let j = 0; j < 9; j++) {
      const v = (j + .5) / 9 * Math.PI, R = sin(v) * r, Y = y - cos(v) * r, n = Math.max(3, Math.round(R / r * 9));
      for (let i = 0; i < n; i++) {
        const u = frac(i / n + t * .06), X = x - cos(u * Math.PI) * R, W = sin(u * Math.PI) * R * 2.6 / n,
            b = .5 + .5 * sin(i * 5.1 + j * 7.7 + t * 5);
        g.fillStyle = b > .86 ? "#ffffff"
            : b > .66 ? C[(i + j) % 5] : `rgb(${70 + 110 * b},${80 + 115 * b},${120 + 120 * b})`;
        g.fillRect(X - W / 2, Y - r * .13, W, r * .23);
      }
    }
  },
  ghost(g, w, h, t) {
    sky(g, w, h, "#07101c", "#182a3c");
    disc(g, w * .85, h * .24, h * .14, "#dfe8f5");
    for (const [u, s, k] of [[.5, .4, 0], [.2, .27, 2], [.8, .25, 4]]) {
      const x = w * u + 3 * sin(t * .8 + k), y = h * (.5 + .08 * sin(t * 1.5 + k)), r = h * s * .72, p = [];
      for (let a = Math.PI; a <= TAU + .01; a += .3)
        p.push([x + cos(a) * r, y + sin(a) * r * 1.05]);
      for (let i = 0; i <= 12; i++)
        p.push([x + r - i / 12 * r * 2, y + r * 1.15 + r * .16 * sin(i * 1.6 + t * 4)]);
      shape(g, p, "#eef4ff");
      for (const q of [-1, 1]) {
        g.fillStyle = "#0b1420";
        g.beginPath();
        g.ellipse(x + q * r * .36, y - r * .15, r * .15, r * .23, 0, 0, 7);
        g.fill();
      }
      g.beginPath();
      g.ellipse(x, y + r * .4, r * .17, r * (.12 + .12 * Math.abs(sin(t * 1.7 + k))), 0, 0, 7);
      g.fill();
    }
  },
  train(g, w, h, t) {
    sky(g, w, h, "#0a1028", "#2b2350", "#7a3b57");
    night(g, w, h * .4, t, 16);
    hills(g, w, h, h * .72, h * .3, 2 + t * .05, "#171633");
    const y = h * .36, H = h * .4, v = t * 34, x0 = w + 6 - v, L = 27;
    g.fillStyle = "#0c0d18";
    g.fillRect(0, h * .86, w, h);
    for (let i = 0; i < w / 5 + 2; i++) {
      g.fillStyle = "#4a4660";
      g.fillRect(i * 5 - (v % 5), h * .9, 2, 1.2);
    }
    g.fillStyle = "#8d8aa5";
    g.fillRect(0, h * .86, w, .8);
    const n0 = Math.max(0, Math.floor(-x0 / L));
    for (let n = n0; n < n0 + w / L + 2; n++) {
      const x = x0 + n * L;
      if (x > w)
        break;
      g.fillStyle = "#c8413b";
      if (n)
        g.fillRect(x, y, L - 1, H);
      else {
        shape(g, [[x, y + H], [x + 1, y + H * .55], [x + 7, y], [x + L - 1, y], [x + L - 1, y + H]], "#c8413b");
        disc(g, x + 1.5, y + H * .8, 1.1, "#fff7c8");
        shape(g, [[x + 1, y + H * .8], [x - 34, y + H * .35], [x - 34, y + H * 1.3]], "rgba(255,240,180,.22)");
      }
      g.fillStyle = "#f3e9da";
      g.fillRect(x + (n ? 0 : 3), y + H * .66, L - 1 - (n ? 0 : 3), H * .1);
      for (let q = n ? 0 : 1; q < 5; q++) {
        g.fillStyle = luck(n * 7 + q) > .15 ? "#ffe39a" : "#33406b";
        g.fillRect(x + 2 + q * 5, y + H * .2, 3.4, H * .32);
      }
      for (const q of [4, L - 6])
        disc(g, x + q, y + H + 1.6, 1.8, "#22222e");
    }
  },
  plane(g, w, h, t) {
    sky(g, w, h, "#2a7fd0", "#9ad0f3");
    for (let i = 0; i < 6; i++) {
      const s = h * (.1 + .1 * luck(i));
      cloud(g, w + s * 3 - frac(luck(i * 3) + t * (.09 + .07 * luck(i))) * (w + s * 6), h * (.12 + .8 * luck(i * 5)),
          s, "rgba(255,255,255,.85)");
    }
    const x = w * .5 + 3 * sin(t * .6), y = h * .5 + h * .05 * sin(t * 1.1), s = h * .62;
    for (const q of [-.05, .1]) {
      const z = g.createLinearGradient(0, 0, x - s, 0);
      z.addColorStop(0, "rgba(255,255,255,0)");
      z.addColorStop(1, "rgba(255,255,255,.7)");
      g.fillStyle = z;
      g.fillRect(0, y + q * s, x - s * .4, 1);
    }
    shape(g, [[x - s * .1, y], [x - s * .5, y - s * .42], [x - s * .32, y - s * .42], [x + s * .28, y]], "#c5d2e2");
    shape(g, [[x - s * .98, y - s * .5], [x - s * .78, y - s * .5], [x - s * .5, y], [x - s * .86, y]], "#e5484d");
    g.fillStyle = "#ffffff";
    g.beginPath();
    g.ellipse(x, y, s, s * .15, 0, 0, 7);
    g.fill();
    g.fillStyle = "#3c78b5";
    for (let i = 0; i < 11; i++)
      g.fillRect(x - s * .55 + i * s * .115, y - s * .06, .9, .9);
    shape(g, [[x + s * .74, y - s * .08], [x + s * .9, y - s * .03], [x + s * .74, y - s * .01]], "#23476b");
    shape(g,
        [[x - s * .05, y + s * .03], [x - s * .52, y + s * .55], [x - s * .32, y + s * .55],
        [x + s * .34, y + s * .05]],
        "#dfe8f2");
    g.fillStyle = "#8fa3ba";
    g.fillRect(x - s * .16, y + s * .22, s * .26, s * .09);
  },
  wolf(g, w, h, t) {
    sky(g, w, h, "#060a1c", "#1b2650");
    night(g, w, h * .7, t, 44);
    const X = w * .55, m = h * .4;
    disc(g, X, h * .45, m * 1.2, "rgba(205,220,255,.14)");
    disc(g, X, h * .45, m, "#eef1fb");
    for (const [a, b, q] of [[-.4, -.3, .2], [.4, .1, .16], [-.1, .5, .14]])
      disc(g, X + a * m, h * .45 + b * m, q * m, "#cdd5e8");
    hills(g, w, h, h * 1.02, h * .3, 3, "#05070f");
    const s = h * .56, x = X - s * .12, y = h * .9, u = .05 * sin(t * 1.2),
        P = [[-.42, 0], [-.4, .22], [-.26, .5], [-.06, .7], [.02 + u, .86], [-.05 + u, 1], [.11 + u, .94],
        [.36 + u, 1.17], [.41 + u, 1.08], [.25 + u, .86], [.2, .68], [.22, .4], [.2, 0], [.1, 0], [.08, .3],
        [-.05, .22], [-.05, 0]];
    shape(g, P.map(([a, b]) => [x + a * s, y - b * s]), "#05070f");
    shape(g, [[-.4, 0], [-.62, .06], [-.74, .28], [-.58, .2], [-.38, .16]].map(([a, b]) => [x + a * s, y - b * s]),
        "#05070f");
    for (let i = 0; i < 3; i++) {
      const z = frac(t * .5 + i / 3);
      g.strokeStyle = `rgba(150,170,220,${.8 * (1 - z)})`;
      g.lineWidth = .8;
      g.beginPath();
      g.arc(x + .4 * s, y - 1.12 * s, h * (.05 + .4 * z), -1.4, .2);
      g.stroke();
    }
  },
  music(g, w, h, t) {
    sky(g, w, h, "#140a2e", "#3a1656");
    const Y = (x, k) => h * (.28 + .11 * k) + h * .09 * sin(x * .07 - t * 1.6),
        C = ["#ffd166", "#ff6fa3", "#6fd3ff", "#9dff8a", "#ffffff"];
    for (let k = 0; k < 5; k++) {
      g.strokeStyle = "rgba(230,215,255,.45)";
      g.lineWidth = .5;
      g.beginPath();
      for (let x = 0; x <= w; x += 3)
        g.lineTo(x, Y(x, k));
      g.stroke();
    }
    for (let i = 0; i < 9; i++) {
      const x = w + 8 - frac(i / 9 + t * .09) * (w + 16), k = Math.floor(luck(i * 3) * 5), y = Y(x, k), r = h * .062,
          c = C[i % 5], up = k > 1 ? -1 : 1, X = x + (up < 0 ? 1 : -1) * r * 1.05;
      g.save();
      g.translate(x, y);
      g.rotate(-.35);
      g.fillStyle = c;
      g.beginPath();
      g.ellipse(0, 0, r * 1.25, r * .9, 0, 0, 7);
      g.fill();
      g.restore();
      line(g, X, y, X, y + up * h * .34, c, .9);
      if (i % 3) {
        g.strokeStyle = c;
        g.lineWidth = 1.1;
        g.beginPath();
        g.moveTo(X, y + up * h * .34);
        g.quadraticCurveTo(X + h * .13, y + up * h * .26, X + h * .1, y + up * h * .13);
        g.stroke();
      } else {
        line(g, X, y + up * h * .34, X + 6, y + up * h * .3, c, 1.6);
        line(g, X + 6, y + up * h * .3, X + 6, y + up * .5, c, .9);
        disc(g, X + 6 - (up < 0 ? r : -r), y, r, c);
      }
    }
  },
  robot(g, w, h, t) {
    sky(g, w, h, "#061018", "#0f2c3a");
    for (const s of [-1, 1])
      for (const [d, r, k] of [[1.35, .3, 1], [2.05, .22, -1.36]]) {
        const x = w / 2 + s * h * d, y = h * (d > 2 ? .34 : .62), R = h * r, a0 = t * .8 * k * s;
        g.fillStyle = "#24516a";
        g.beginPath();
        for (let i = 0; i < 40; i++) {
          const a = i / 40 * TAU + a0, q = i % 4 < 2 ? R : R * .78;
          g.lineTo(x + cos(a) * q, y + sin(a) * q);
        }
        g.fill();
        disc(g, x, y, R * .32, "#0a1c27");
      }
    const x = w / 2, y = h * .56, s = h * .37;
    line(g, x, y - s, x, h * .08, "#9fb4c4", 1);
    disc(g, x, h * .1, h * .055, frac(t * 1.2) < .5 ? "#ff5a4d" : "#7a2520");
    g.fillStyle = "#6f8799";
    g.fillRect(x - s * 1.4, y - s * .3, s * 2.8, s * .6);
    g.fillStyle = "#b9cbd8";
    g.fillRect(x - s * 1.18, y - s * .95, s * 2.36, s * 1.95);
    g.fillStyle = "#13212c";
    g.fillRect(x - s * .98, y - s * .72, s * 1.96, s * .75);
    const wink = frac(t / 2.7) > .94;
    for (const q of [-1, 1]) {
      if (wink) {
        g.fillStyle = "#54f0ff";
        g.fillRect(x + q * s * .5 - s * .25, y - s * .38, s * .5, .8);
      } else {
        disc(g, x + q * s * .5, y - s * .34, s * .27, "#54f0ff");
        disc(g, x + q * s * .5 + s * .09 * sin(t * 1.3), y - s * .34, s * .11, "#062430");
      }
    }
    for (let i = 0; i < 7; i++) {
      const H = s * (.1 + .34 * Math.abs(sin(t * 7 + i * 1.7)));
      g.fillStyle = "#ff9f3d";
      g.fillRect(x - s * .72 + i * s * .21, y + s * .5 - H / 2, s * .14, H);
    }
  },
  balloons(g, w, h, t) {
    sky(g, w, h, "#4aa3e0", "#c4e6f7");
    const C = ["#ff4d5e", "#ffc93c", "#7b5cff", "#2fc98a", "#ff7ac0", "#ff8a3c"];
    for (let i = 0; i < 3; i++)
      cloud(g, frac(luck(i * 9) + t * .01) * (w + 30) - 15, h * (.25 + .5 * luck(i)), h * .12,
          "rgba(255,255,255,.8)");
    for (let i = 0; i < 15; i++) {
      const r = h * (.1 + .08 * luck(i * 3)), y = h * 1.5 - frac(luck(i) + t * (.07 + .05 * luck(i * 5))) * h * 2,
          x = (i + .5) / 15 * w + 2 * sin(t * .9 + i * 2), c = C[i % 6];
      g.strokeStyle = "rgba(255,255,255,.8)";
      g.lineWidth = .4;
      g.beginPath();
      g.moveTo(x, y + r);
      g.quadraticCurveTo(x + 2 * sin(t * 2 + i), y + r * 1.9, x, y + r * 2.9);
      g.stroke();
      g.fillStyle = c;
      g.beginPath();
      g.ellipse(x, y, r * .84, r, 0, 0, 7);
      g.fill();
      shape(g, [[x - 1, y + r * 1.13], [x + 1, y + r * 1.13], [x, y + r * .9]], c);
      g.fillStyle = "rgba(255,255,255,.6)";
      g.beginPath();
      g.ellipse(x - r * .3, y - r * .4, r * .15, r * .28, .5, 0, 7);
      g.fill();
    }
  },
  forest(g, w, h, t) {
    sky(g, w, h, "#0b2430", "#2d6a5e", "#8fc9a0");
    disc(g, w * .68, h * .3, h * .15, "#f2f7dc");
    g.fillStyle = "#0a2a24";
    g.fillRect(0, h * .9, w, h);
    [["#3d7d68", .55, 4.5, .9], ["#1f5245", .75, 6.5, 2.2], ["#0a2a24", 1.02, 9.5, 5]].forEach(([c, H, d, v], k) => {
      const off = t * v, n0 = Math.floor(off / d);
      for (let i = -1; i < w / d + 2; i++) {
        const id = n0 + i + 300 * (k + 1), x = i * d - (off - n0 * d), y = h * (1.04 - .04 * (2 - k)),
            s = h * H * (.62 + .4 * luck(id));
        for (let q = 0; q < 4; q++) {
          const Y = y - s * (.12 + q * .22), W = s * (.3 - .062 * q);
          shape(g, [[x - W, Y], [x + W, Y], [x, Y - s * .36]], c);
        }
        g.fillStyle = c;
        g.fillRect(x - .5, y - s * .14, 1, s * .2);
      }
      if (k < 2) {
        g.fillStyle = "rgba(200,235,215,.13)";
        g.fillRect(0, h * (.62 + .14 * k), w, h * .2);
      }
    });
    for (let i = 0; i < 14; i++) {
      g.globalAlpha = Math.max(0, sin(t * 1.7 + i * 2.3));
      disc(g, luck(i) * w + 4 * sin(t * .5 + i), h * (.45 + .45 * luck(i * 3)) + 2 * sin(t * .8 + i * 2), .6,
          "#f6ff9a");
    }
    g.globalAlpha = 1;
  },
  desert(g, w, h, t) {
    sky(g, w, h, "#4a2a63", "#e0683f", "#ffc266");
    disc(g, w * .5, h * .5, h * .23, "#fff0b0");
    for (const [u, s] of [[.27, .5], [.42, .3], [.76, .58]]) {
      const x = w * u, y = h * .74, H = h * s;
      shape(g, [[x - H * 1.05, y], [x, y - H], [x + H * 1.05, y]], "#b56a35");
      shape(g, [[x + H * .28, y], [x, y - H], [x + H * 1.05, y]], "#7a3f2a");
    }
    hills(g, w, h, h * .88, h * .22, 1.5, "#d98a45");
    hills(g, w, h, h * 1.02, h * .28, 4, "#a85a2c");
    for (let i = 0; i < 24; i++) {
      const x = frac(luck(i) + t * .22) * w;
      g.fillStyle = `rgba(255,225,170,${.2 + .4 * luck(i * 3)})`;
      g.fillRect(x, h * (.62 + .36 * luck(i * 5)) + sin(x * .2 + t), 2.4, .5);
    }
    for (const [u, s] of [[.08, .42], [.92, .36]]) {
      const x = w * u, y = h * .97, H = h * s;
      g.lineCap = "round";
      line(g, x, y, x, y - H, "#1f3b2a", 2.4);
      for (const q of [-1, 1]) {
        line(g, x, y - H * (.45 + .1 * q), x + q * 3.4, y - H * (.45 + .1 * q), "#1f3b2a", 1.8);
        line(g, x + q * 3.4, y - H * (.45 + .1 * q), x + q * 3.4, y - H * (.76 + .1 * q), "#1f3b2a", 1.8);
      }
      g.lineCap = "butt";
    }
  },
  hands(g, w, h, t) {
    sky(g, w, h, "#14061f", "#5b1450", "#ff7a45");
    for (let i = 0; i < 6; i++) {
      const a = -Math.PI / 2 + (i - 2.5) * .33 + .12 * sin(t * 1.1 + i);
      shape(g,
          [[w / 2, h * 1.05], [w / 2 + cos(a - .05) * w, h * 1.05 + sin(a - .05) * w],
          [w / 2 + cos(a + .05) * w, h * 1.05 + sin(a + .05) * w]],
          "rgba(255,225,160,.17)");
    }
    g.lineCap = "round";
    for (const [n, s, y0, c] of [[17, .8, .56, "#5a1a4a"], [12, 1.1, .5, "#160815"]])
      for (let i = 0; i < n; i++) {
        const x = (i + .5 + (luck(i + n) - .5) * .6) / n * w, u = Math.abs(sin(t * 3.4 + (i % 3) * .35)) * .1,
            y = h * (y0 - u + .2 * luck(i * 3 + n)), l = sin(t * 1.7 + i) * 1.1, r = h * .06 * s;
        line(g, x - l * .4, h + 2, x + l, y, c, r * 1.35);
        disc(g, x + l, y, r, c);
        for (let f = 0; f < 4; f++) {
          const a = -Math.PI / 2 + (f - 1.5) * .34 + l * .1;
          line(g, x + l + cos(a) * r * .6, y + sin(a) * r * .6, x + l + cos(a) * r * 2.5, y + sin(a) * r * 2.5, c,
              r * .5);
        }
        line(g, x + l, y, x + l + (i % 2 ? 1 : -1) * r * 1.9, y - r * .5, c, r * .5);
      }
    g.lineCap = "butt";
  },
  boat(g, w, h, t) {
    sky(g, w, h, "#24305e", "#e5806a", "#ffd08a");
    disc(g, w * .3, h * .56, h * .19, "#fff1c2");
    const sea = (x, k) => h * (.66 + .13 * k) + h * .045 * sin(x * .09 + t * (1.4 + .3 * k) + k * 2),
        fill = (k, c) => {
      const p = [[0, h]];
      for (let x = 0; x <= w + 2; x += 2)
        p.push([x, sea(x, k)]);
      p.push([w + 2, h]);
      shape(g, p, c);
    };
    fill(0, "#2b6b95");
    const x = w * .3 + frac(t * .02 + .15) * w * .55, y = sea(x, .4), s = h * .5;
    g.save();
    g.translate(x, y);
    g.rotate(.1 * sin(t * 1.4));
    shape(g, [[-s * .8, -s * .12], [s * .85, -s * .16], [s * .5, s * .2], [-s * .58, s * .2]], "#7a3b2a");
    g.fillStyle = "#ffffff";
    g.fillRect(-s * .74, -s * .12, s * 1.5, .7);
    line(g, 0, 0, 0, -s * 1.22, "#3a2018", .9);
    shape(g, [[-s * .06, -s * 1.15], [-s * .06, -s * .2], [-s * .68, -s * .2]], "#f6efe2");
    shape(g, [[s * .07, -s * 1.05], [s * .07, -s * .2], [s * .6, -s * .22]], "#ff6b5a");
    g.restore();
    fill(1, "#1d5078");
    fill(2, "#123a5a");
    for (let i = 0; i < 12; i++) {
      g.fillStyle = `rgba(255,230,180,${.3 + .5 * Math.abs(sin(t * 2 + i))})`;
      g.fillRect(w * .3 + (luck(i) - .5) * h * .5, h * (.7 + .28 * luck(i * 3)), 2.6 * luck(i * 5) + .8, .5);
    }
  },
  lips(g, w, h, t) {
    sky(g, w, h, "#2a0418", "#6b0f36");
    const mouth = (x, y, s, o, c, d, k) => {
      g.fillStyle = "#20030d";
      g.beginPath();
      g.moveTo(x - s * .9, y);
      g.quadraticCurveTo(x, y - s * o, x + s * .9, y);
      g.quadraticCurveTo(x, y + s * o * 1.3, x - s * .9, y);
      g.fill();
      if (o > .1 && k) {
        g.fillStyle = "#fff";
        g.beginPath();
        g.moveTo(x - s * .5, y - s * o * .28);
        g.quadraticCurveTo(x, y - s * o * .75, x + s * .5, y - s * o * .28);
        g.quadraticCurveTo(x, y - s * o * .1, x - s * .5, y - s * o * .28);
        g.fill();
      }
      g.fillStyle = c;
      g.beginPath();
      g.moveTo(x - s, y);
      g.bezierCurveTo(x - s * .55, y - s * .3, x - s * .3, y - s * .55, x - s * .14, y - s * .5);
      g.quadraticCurveTo(x, y - s * .38, x + s * .14, y - s * .5);
      g.bezierCurveTo(x + s * .3, y - s * .55, x + s * .55, y - s * .3, x + s, y);
      g.quadraticCurveTo(x, y - s * o * 1.1, x - s, y);
      g.fill();
      g.fillStyle = d;
      g.beginPath();
      g.moveTo(x - s, y);
      g.quadraticCurveTo(x, y + s * o * 1.3, x + s, y);
      g.bezierCurveTo(x + s * .5, y + s * .55 + s * o * .5, x - s * .5, y + s * .55 + s * o * .5, x - s, y);
      g.fill();
    };
    for (let i = 0; i < 6; i++) {
      const z = frac(luck(i * 3) + t * .14);
      g.globalAlpha = (1 - z) * .8;
      mouth(w * (i % 2 ? .82 : .18) + (luck(i) - .5) * w * .22, h * (1.1 - 1.2 * z), h * .14, .02, "#ff6f95",
          "#ff5580");
    }
    g.globalAlpha = 1;
    mouth(w / 2, h * .5, h * .72, .12 + .14 * Math.abs(sin(t * 1.5)), "#e0123f", "#ff2f57", 1);
    g.fillStyle = "rgba(255,255,255,.55)";
    g.beginPath();
    g.ellipse(w / 2 - h * .2, h * .74, h * .13, h * .025, .12, 0, 7);
    g.fill();
  },
  volcano(g, w, h, t) {
    sky(g, w, h, "#12060c", "#4a0f14", "#a5301a");
    const x = w / 2, y = h * .42;
    for (let i = 0; i < 12; i++) {
      const z = frac(i / 12 + t * .1);
      disc(g, x + (luck(i) - .5) * w * .5 * z + 3 * sin(t * .4 + i), y - z * h * .6, h * (.06 + .16 * z),
          `rgba(70,45,55,${.6 * (1 - z)})`);
    }
    disc(g, x, y, h * .3, "rgba(255,120,40,.3)");
    for (let i = 0; i < 46; i++) {
      const z = frac(luck(i) + t * (.5 + .25 * luck(i * 3))), a = (luck(i * 5) - .5) * 1.5,
          v = h * (1.1 + .7 * luck(i * 7)), X = x + sin(a) * v * z * 1.5, Y = y - cos(a) * v * z + h * 1.5 * z * z;
      disc(g, X, Y, .5 + .8 * (1 - z), z < .3 ? "#fff0a0" : z < .6 ? "#ffa133" : "#ff4a1c");
    }
    const P = [[-1.7, .62], [-1, .36], [-.5, .1], [-.26, -.02], [.26, -.02], [.5, .12], [1.1, .38], [1.7, .62]];
    shape(g, P.map(([a, b]) => [x + a * h, y + b * h]), "#24131a");
    for (const [a, k] of [[-.12, 0], [.05, 3], [.17, 5]]) {
      g.lineCap = "round";
      for (let i = 0; i < 9; i++) {
        const u = i / 9, X = q => x + (a + a * 2.6 * q + .05 * sin(q * 9 + k)) * h;
        line(g, X(u), y + u * h * .62, X(u + .11), y + (u + .11) * h * .62,
            sin(u * 12 - t * 5 + k) > 0 ? "#ffc23d" : "#ff5a1c", 1.7 - u * .6);
      }
      g.lineCap = "butt";
    }
  },
  party(g, w, h, t) {
    sky(g, w, h, "#2a1060", "#7a2a8c");
    const C = ["#ff4d6d", "#ffd23f", "#3ddc97", "#4cc9ff", "#ff8fd0", "#ffffff"];
    for (let i = 0; i < 90; i++) {
      const y = frac(luck(i) + t * (.16 + .16 * luck(i * 3))) * (h + 4) - 2,
          x = luck(i * 7) * w + 2.5 * sin(t * 1.6 + i), a = Math.abs(cos(t * 4 + i));
      g.save();
      g.translate(x, y);
      g.rotate(i + t * 1.5);
      g.fillStyle = C[i % 6];
      g.fillRect(-.8, -.55 * a - .1, 1.6, 1.1 * a + .2);
      g.restore();
    }
    for (const k of [0, 1]) {
      const Y = u => h * (.05 + .14 * k) + h * .2 * sin(frac(u * 2 + k * .5) * Math.PI) + .6 * sin(t * 2 + u * 9),
          n = 18;
      g.strokeStyle = "#efe6ff";
      g.lineWidth = .5;
      g.beginPath();
      for (let i = 0; i <= 60; i++)
        g.lineTo(i / 60 * w, Y(i / 60));
      g.stroke();
      for (let i = 0; i < n; i++) {
        const u = (i + .5) / n;
        shape(g,
            [[u * w - 1.9, Y(u - .02)], [u * w + 1.9, Y(u + .02)], [u * w + .5 * sin(t * 3 + i), Y(u) + h * .13]],
            C[(i + k * 2) % 5]);
      }
    }
    for (const s of [-1, 1]) {
      g.strokeStyle = C[s > 0 ? 0 : 3];
      g.lineWidth = 1.1;
      g.beginPath();
      const L = Math.min(1, t * .8);
      for (let i = 0; i <= 60 * L; i++) {
        const u = i / 60;
        g.lineTo((s > 0 ? 0 : w) + s * u * w * .42, h * (1 - 1.2 * u + .9 * u * u) + 2.4 * sin(i * .9 + t * 2));
      }
      g.stroke();
    }
  },
  skull(g, w, h, t) {
    sky(g, w, h, "#08030a", "#2b0614");
    for (let i = 0; i < 12; i++)
      disc(g, frac(luck(i) + t * .02) * (w + 24) - 12, h * (.85 + .2 * luck(i * 3)), h * (.14 + .12 * luck(i * 5)),
          "rgba(150,20,50,.25)");
    const x = w / 2, y = h * .4, r = h * .33, o = r * .16 * Math.max(0, sin(t * 4)) ** 2, e = .6 + .4 * sin(t * 3);
    for (const s of [-1, 1]) {
      g.save();
      g.translate(x, h * .66);
      g.rotate(s * .42);
      g.fillStyle = "#cfc7bb";
      g.fillRect(-h * 1.15, -h * .035, h * 2.3, h * .07);
      for (const q of [-1, 1])
        for (const p of [-1, 1])
          disc(g, q * h * 1.15, p * h * .04, h * .05, "#cfc7bb");
      g.restore();
    }
    g.fillStyle = "#e9e3d6";
    g.fillRect(x - r * .56, y + r * .86 + o, r * 1.12, r * .52);
    g.beginPath();
    g.ellipse(x, y, r * 1.08, r, 0, 0, 7);
    g.fill();
    g.fillRect(x - r * .66, y + r * .4, r * 1.32, r * .55);
    for (const q of [-1, 1]) {
      g.fillStyle = "#0a0408";
      g.beginPath();
      g.ellipse(x + q * r * .44, y + r * .12, r * .29, r * .31, q * .2, 0, 7);
      g.fill();
      disc(g, x + q * r * .44, y + r * .14, r * .12, `rgba(255,60,50,${e})`);
    }
    shape(g, [[x, y + r * .4], [x - r * .13, y + r * .68], [x + r * .13, y + r * .68]], "#0a0408");
    for (let i = -2; i <= 2; i++) {
      line(g, x + i * r * .22, y + r * .8, x + i * r * .22, y + r * .96, "#3a2a2a", .5);
      line(g, x + i * r * .22, y + r * .9 + o, x + i * r * .22, y + r * 1.1 + o, "#3a2a2a", .5);
    }
    if (o > .3) {
      g.fillStyle = "#0a0408";
      g.fillRect(x - r * .54, y + r * .94, r * 1.08, o * .9);
    }
  },
  rocket(g, w, h, t) {
    sky(g, w, h, "#03040f", "#1a1446");
    for (let i = 0; i < 60; i++) {
      const v = .15 + .5 * luck(i * 3), x = w - frac(luck(i) + t * v) * (w + 8), y = luck(i * 5) * h;
      g.fillStyle = `rgba(255,255,255,${.35 + .6 * v})`;
      g.fillRect(x, y, 1 + 6 * v, .6);
    }
    disc(g, w * .86, h * .2, h * .12, "#8fb7ff");
    disc(g, w * .885, h * .17, h * .1, "#1a1a48");
    const s = h * .42;
    g.save();
    g.translate(w * .5 + 2 * sin(t * .8), h * .52 + h * .04 * sin(t * 2));
    g.rotate(-.14);
    for (const [L, W, c] of [[1.5, .3, "#ff5a1c"], [1.05, .21, "#ffb02e"], [.6, .11, "#fff3b0"]]) {
      const q = L * (.8 + .25 * Math.abs(sin(t * 17 + L * 9))) * s;
      shape(g, [[-s * .9, -W * s], [-s * .9 - q, 0], [-s * .9, W * s]], c);
    }
    shape(g, [[-s * .5, -s * .2], [-s * 1.12, -s * .72], [-s * .95, -s * .1]], "#e33e4a");
    shape(g, [[-s * .5, s * .2], [-s * 1.12, s * .72], [-s * .95, s * .1]], "#b8283a");
    g.fillStyle = "#eef2f8";
    g.beginPath();
    g.moveTo(-s * .95, -s * .27);
    g.quadraticCurveTo(s * .5, -s * .5, s * 1.25, 0);
    g.quadraticCurveTo(s * .5, s * .5, -s * .95, s * .27);
    g.fill();
    g.save();
    g.clip();
    g.fillStyle = "#e33e4a";
    g.fillRect(s * .72, -s, s, s * 2);
    g.restore();
    disc(g, s * .22, -s * .02, s * .19, "#30415f");
    disc(g, s * .22, -s * .02, s * .13, "#74d3ff");
    g.restore();
  },
  phone(g, w, h, t) {
    sky(g, w, h, "#071826", "#123f56");
    const on = frac(t * .5) < .6, a = on ? .13 * sin(t * 38) : 0, H = h * .8, W = H * .52, x = w / 2, y = h / 2;
    if (on)
      for (const s of [-1, 1])
        for (let i = 0; i < 4; i++) {
          const z = frac(i / 4 + t * 1.1);
          g.strokeStyle = `rgba(120,240,190,${1 - z})`;
          g.lineWidth = 1.2;
          g.beginPath();
          g.arc(x, y, W * .8 + z * h * 1.1, s > 0 ? -.6 : Math.PI - .6, s > 0 ? .6 : Math.PI + .6);
          g.stroke();
        }
    g.save();
    g.translate(x, y);
    g.rotate(a);
    g.fillStyle = "#e8eef5";
    g.beginPath();
    g.roundRect(-W / 2, -H / 2, W, H, 2.4);
    g.fill();
    g.fillStyle = "#0e1a2b";
    g.beginPath();
    g.roundRect(-W / 2 + .9, -H / 2 + .9, W - 1.8, H - 1.8, 1.8);
    g.fill();
    disc(g, 0, -H * .17, H * .13, "#ff8fb0");
    disc(g, 0, -H * .2, H * .055, "#fff");
    g.fillStyle = "#fff";
    g.beginPath();
    g.ellipse(0, -H * .085, H * .09, H * .045, 0, 0, 7);
    g.fill();
    disc(g, -W * .24, H * .28, H * .08, "#ff4d5e");
    disc(g, W * .24, H * .28, H * (.08 + (on ? .02 * sin(t * 12) : 0)), "#37d67a");
    g.restore();
  },
  lion(g, w, h, t) {
    sky(g, w, h, "#3a1206", "#a8450f", "#f0a63a");
    const x = w / 2, y = h * .5, r = h * .29, o = Math.max(0, sin(t * 1.3)) ** 2, mane = (R, n, c, k) => {
      g.fillStyle = c;
      g.beginPath();
      for (let i = 0; i < n * 2; i++) {
        const a = i / n * Math.PI + k + .05 * sin(t * 1.6 + i), q = i % 2 ? R * .8 : R * (1 + .06 * sin(t * 2 + i));
        g.lineTo(x + cos(a) * q * 1.12, y + sin(a) * q);
      }
      g.fill();
    };
    mane(h * .54, 17, "#6e2a0c", 0);
    mane(h * .46, 15, "#a6480f", .1);
    mane(h * .39, 13, "#d5701c", .2);
    for (const s of [-1, 1]) {
      disc(g, x + s * r * .82, y - r * .8, r * .27, "#c9822f");
      disc(g, x + s * r * .82, y - r * .8, r * .14, "#6e2a0c");
    }
    g.fillStyle = "#f0b457";
    g.beginPath();
    g.ellipse(x, y, r * .98, r * 1.02, 0, 0, 7);
    g.fill();
    g.fillStyle = "#4a0f10";
    g.beginPath();
    g.ellipse(x, y + r * .72, r * .34, r * (.05 + .36 * o), 0, 0, 7);
    g.fill();
    if (o > .4)
      for (const s of [-1, 1])
        shape(g,
            [[x + s * r * .2, y + r * (.72 - .3 * o)], [x + s * r * .08, y + r * (.72 - .3 * o)],
            [x + s * r * .14, y + r * .72]],
            "#fff");
    for (const s of [-1, 1]) {
      g.fillStyle = "#fbe0a8";
      g.beginPath();
      g.ellipse(x + s * r * .21, y + r * (.44 - .06 * o), r * .27, r * .2, 0, 0, 7);
      g.fill();
      g.fillStyle = "#fff4c8";
      g.beginPath();
      g.ellipse(x + s * r * .4, y - r * .2, r * .18, r * .13, s * .25, 0, 7);
      g.fill();
      disc(g, x + s * r * .38, y - r * .19, r * .09, "#26140a");
      line(g, x + s * r * .64, y - r * .44, x + s * r * .2, y - r * .34, "#6e2a0c", 1);
    }
    shape(g, [[x - r * .19, y + r * .14], [x + r * .19, y + r * .14], [x, y + r * .36]], "#3a1a10");
  },
};
