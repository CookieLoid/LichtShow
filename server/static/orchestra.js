// The symphony orchestra, seated as you see it from the hall: the strings in a fan around the conductor, the
// woodwinds behind them, then the brass, and
// the percussion (with a choir, when there is room) at the top. What stands still is drawn once per size, in three
// layers: the dark shapes, their edges
// and what has a colour of its own. Each picture only gives the last two the light of the lamps; just hands, bows and
// instruments are drawn live.
import {lim, frac, ease, PI, luck, rgb, INK, WOOD, GOLD, IVORY, make, poly, oval, seg, TORSO, ink, limb, stick,
    person, along} from "./pen.js";
const mid = (a, b, k) => a + (b - a) * k, COPPER = [176, 92, 52], SILVER = [190, 202, 226], PLUM = [104, 34, 44],
    WARM = [128, 60, 30], DUSK = [24, 27, 38], STEP = [12, 14, 22];
const put = (p, shape, x, y, a = 0, k = 1) => p.addPath(shape,
    {a: Math.cos(a) * k, b: Math.sin(a) * k, c: -Math.sin(a) * k, d: Math.cos(a) * k, e: x, f: y});

// --- shapes: a player on a chair or on his feet, and what he plays. A wind instrument lies along the x-axis, from
// the mouth to the bell -----------------
const HEAD = p => {
  TORSO(p);
  oval(p, 0, -93, 6.1, 7.4);
  oval(p, 0, -95.2, 6.6, 6.2);
};
const MAN = make(HEAD),
    CHAIR =
    new Path2D("M-14 0L-11.5-3L-13.5-22Q-14.5-32-8-34L8-34Q14.5-32 13.5-22L11.5-3L14 0L6.5 0L7-17Q6-21 0-21Q-6-21-7-17L-6.5 0Z");
const LEGS = make(p => poly(p, -9, -46, 9, -46, 9.5, 0, 1.5, 0, 0, -36, -1.5, 0, -9.5, 0)),
    ROBE = make(p => poly(p, -10, -50, 10, -50, 13, 0, -13, 0));
const DESK = make(p => {
  poly(p, -11, -45, 11, -45, 9.5, -33, -9.5, -33);
  p.rect(-.8, -33, 1.6, 31);
  poly(p, -7, 0, 0, -4, 7, 0);
});
const FIDDLE = make(p => {
  p.moveTo(-9, 0);
  p.bezierCurveTo(-9, -6, -3, -6, -1, -3);
  p.bezierCurveTo(2, -5, 7, -4.6, 7, -1);
  p.lineTo(18, -1);
  p.arc(19.4, 0, 1.9, -2.4, 2.4);
  p.lineTo(18, 1);
  p.lineTo(7, 1);
  p.bezierCurveTo(7, 4.6, 2, 5, -1, 3);
  p.bezierCurveTo(-3, 6, -9, 6, -9, 0);
  p.closePath();
});
const BODY = make(p => {
  p.moveTo(0, -3);
  p.bezierCurveTo(-15, -3, -15, -16, -7.4, -19.5);
  p.bezierCurveTo(-6, -22, -11, -24, -9.6, -30);
  p.bezierCurveTo(-8, -36, -3, -36, -1.6, -39);
  p.lineTo(1.6, -39);
  p.bezierCurveTo(3, -36, 8, -36, 9.6, -30);
  p.bezierCurveTo(11, -24, 6, -22, 7.4, -19.5);
  p.bezierCurveTo(15, -16, 15, -3, 0, -3);
  p.closePath();
});        // cello and double bass
const NECK = make(p => {
  poly(p, -1.5, -37, 1.5, -37, 1.1, -62, -1.1, -62);
  oval(p, 0, -64, 2.3, 2.6);
}), HOLES = make(p => {
  seg(p, -4.6, -17, -3.6, -23);
  seg(p, 4.6, -17, 3.6, -23);
  seg(p, 0, -8, 0, -60);
  seg(p, -2.4, -15.5, 2.4, -15.5);
});
const flare = (p, x, y, l, w) => {
  p.moveTo(x, y - 1);
  p.quadraticCurveTo(x + l * .7, y - 1.4, x + l, y - w);
  p.lineTo(x + l, y + w);
  p.quadraticCurveTo(x + l * .7, y + 1.4, x, y + 1);
  p.closePath();
};
// kind: [colour, the lines, the solid parts, [x, y, angle] when he plays, the same when he rests, where both hands
// hold it, how much it lifts]
const WIND = {
  fl: ["silver", make(p => seg(p, -3, 0, 31, 0)), null, [2, -70.5, PI - .13], [-6, -29, 4.35], [[8, 1], [20, 1]],
      .06],
  ob: ["black", null, make(p => {
    poly(p, 1, -.8, 24, -1.7, 24, 1.7, 1, .8);
    oval(p, 26, 0, 3.2, 2.7);
  }), [1, -69, 1.02], [2, -56, 1.45], [[9, 1], [18, 1]], -.14],
  cl: ["black", null, make(p => {
    poly(p, 0, -1.3, 28, -1.8, 33, -4.2, 33, 4.2, 28, 1.8, 0, 1.3);
  }), [-1, -69, PI - 1], [-2, -56, 1.7], [[10, -1], [20, -1]], .16],
  bn: ["wood", make(p => {
    p.moveTo(33, -1);
    p.quadraticCurveTo(35, -9, 26, -10.5);
  }), make(p => {
    p.roundRect(-2, -3.4, 26, 6.8, 2.5);
    poly(p, 24, -2.6, 66, -2, 68, -3, 68, 3, 66, 2, 24, 2.6);
  }), [-15, -19, -1.13], [-11, -14, -1.32], [[17, 3], [33, 3]], -.05],
  hn: ["gold", make(p => {
    oval(p, 0, 0, 9.6);
    oval(p, 0, 0, 5.6);
    p.moveTo(-9, -3);
    p.quadraticCurveTo(-13, 6, -9, 12);
    p.moveTo(4, -8.8);
    p.quadraticCurveTo(9, -13, 12.5, -22);
  }), make(p => {
    p.ellipse(-10, 13, 9, 6.4, -.7, 0, 7);
  }), [-13, -48.5, 0], [-9, -40, .35], [[3, 5], [-7, 8]], 0],
  tp: ["gold", make(p => {
    seg(p, 0, 0, 26, 0);
    p.roundRect(8, 0, 13, 6, 3);
    for (const x of [11.5, 14.5, 17.5])
      seg(p, x, -3, x, 6);
  }), make(p => flare(p, 23, 0, 11, 7)), [2, -70, -.05], [6, -30, -1.25], [[11, 2], [15, 3]], -.16],
  tb: ["gold", make(p => {
    seg(p, 0, 0, 20, 0);
    seg(p, 2, -6.5, 20, -6.5);
    p.moveTo(2, -6.5);
    p.quadraticCurveTo(-3, -3.5, 2, 0);
  }), make(p => flare(p, 18, -6.5, 17, 8.5)), [2, -70, .03], [5, -27, -1.3], [[6, 0], [19, 0]], -.13],
  tu: ["gold", make(p => {
    oval(p, -1, -14, 6, 10);
    p.moveTo(-5, -28);
    p.quadraticCurveTo(-7, -38, -3, -40);
  }), make(p => {
    p.roundRect(-10.5, -29, 20, 30, 9);
    p.moveTo(5, -20);
    p.lineTo(8.5, -46);
    p.quadraticCurveTo(9, -56, 1, -61);
    p.lineTo(26, -61);
    p.quadraticCurveTo(17.5, -56, 17, -46);
    p.lineTo(10, -10);
    p.closePath();
  }), [2, -31, .05], [2, -28, .05], [[-6, -20], [8, -14]], .02],
};
const SLIDE = make(p => {
  p.moveTo(8, 0);
  p.lineTo(33, 0);
  p.arc(33, 3, 3, -PI / 2, PI / 2);
  p.lineTo(8, 6);
});
const FOLDER = make(p => {
  poly(p, 0, 0, -9, -3.4, -9, 6, 0, 9.4);
  poly(p, 0, 0, 9, -3.4, 9, 6, 0, 9.4);
});

// --- who sits where --------------------------------------------------------------
// kind: [the room he needs, how full the music must be before he joins in]
const SEAT = {
  v1: [49, .06], v2: [50, .2], va: [54, .16], vc: [50, .1], db: [48, .26], fl: [42, .3], ob: [31, .36],
      cl: [41, .33], bn: [36, .42], hn: [42, .44], tp: [46, .62], tb: [46, .66], tu: [44, .7],
  hp: [74, 0], pf: [112, 0], tm: [106, 0], bd: [62, 0], cy: [46, 0], sn: [42, 0], xy: [66, 0], gg: [44, 0],
      ch: [23, .78], gap: [104, 9]
};
// From the front to the back, each row from left to right: [kind, at least, at most, the first to go when it gets
// narrow]. Small pictures get fewer and larger players.
const ROWS = {
  5: [[["v1", 2, 7], ["gap", 1, 1], ["vc", 2, 6]], [["v2", 3, 9], ["va", 3, 8]],
      [["pf", 1, 1, 2], ["hp", 1, 1], ["fl", 2, 4], ["ob", 1, 2], ["cl", 2, 4], ["bn", 1, 3], ["db", 2, 5]],
      [["hn", 3, 6], ["tp", 2, 4], ["tb", 2, 4], ["tu", 1, 1]],
      [["ch", 4, 10, 3], ["gg", 1, 1, 2], ["xy", 1, 1, 1], ["bd", 1, 1], ["cy", 1, 1], ["sn", 1, 1], ["tm", 1, 1],
      ["ch", 4, 10, 3]]],
  4: [[["v1", 2, 6], ["gap", 1, 1], ["vc", 2, 5]], [["v2", 3, 7], ["va", 2, 6], ["db", 1, 3, 1]],
      [["hp", 1, 1], ["fl", 2, 3], ["ob", 1, 2], ["cl", 1, 3], ["bn", 1, 2], ["tb", 1, 3]],
      [["bd", 1, 1, 2], ["cy", 1, 1, 3], ["hn", 2, 4], ["tp", 2, 3], ["tu", 1, 1], ["tm", 1, 1]]],
  3: [[["v1", 1, 4], ["gap", 1, 1], ["vc", 1, 4]],
      [["hp", 1, 1], ["v2", 1, 3], ["fl", 1, 2], ["cl", 1, 2], ["db", 1, 2]],
      [["hn", 1, 3], ["tp", 1, 2], ["tb", 1, 2], ["tu", 1, 1], ["tm", 1, 1]]],
  2: [[["v1", 1, 3], ["gap", 1, 1], ["vc", 1, 3]],
      [["hp", 1, 1], ["cl", 1, 2], ["hn", 1, 2], ["tu", 1, 1], ["tm", 1, 1]]],
};
const DEEP = {5: [[0, .66], [-16, .6], [-39, .56], [-57, .53], [-71, .47]],
    4: [[0, .74], [-19, .68], [-44, .62], [-64, .55]], 3: [[0, .84], [-27, .74], [-52, .64]],
    2: [[0, .98], [-37, .82]]},
    BOW = 5;

export function seating(W, u) {            // W: the room in units; u: how many points a unit is
  const w = lim(W, 300, 760) / 2, n = u > .85 && W > 410 ? 5 : u > .6 ? 4 : u > .42 ? 3 : 2, rows = [];
  ROWS[n].forEach((L, r) => {
    const [y, k] = DEEP[n][r], room = 2 * (w - 12) / k,
        G = L.map(([t, a, b, last = 0]) => ({t, n: a, max: b, last, wide: SEAT[t][0]})),
        need = () => G.reduce((s, q) => s + q.n * q.wide, 0);
    for (let last = 3; last && need() > room; last--)
      for (let i = G.length; i--;)
        if (G[i].last === last)
          G.splice(i, 1);
    while (need() > room && G.some(q => q.n > 1)) G.reduce((a, b) => b.n > a.n ? b : a).n--;
    for (let more = true; more;) {
      more = false;
      for (const q of G)
        if (q.n < q.max && need() + q.wide <= room) {
          q.n++;
          more = true;
        }
    }
    // the middle of a row sits a little further back
    const fan = x => BOW * (1 - (x * k / w) ** 2) / -k, o = {y, k, r, fan, parts: [], desks: []},
        air = lim((room - need()) / G.reduce((s, q) => s + q.n, 0), -8, 9);
    let x = -(need() + air * (G.reduce((s, q) => s + q.n, 0))) / 2, id = 0;
    for (const q of G) {
      const P = {t: q.t, a: x, men: [], on: false, v: 0, need: SEAT[q.t][1]};
      for (let i = 0; i < q.n; i++) {
        const X = x + (q.wide + air) / 2;
        P.men.push([X, fan(X), id++]);
        x += q.wide + air;
      }
      P.b = x;
      if (q.t !== "gap") o.parts.push(P);
      if (["v1", "v2", "va"].includes(q.t))
        for (let i = 1; i < q.n; i += 2) {
          const X = (P.men[i - 1][0] + P.men[i][0]) / 2;
          o.desks.push([X, fan(X) + 5]);
        }
    }
    if (r) {
      const e = o.parts, a = e[0].a, b = e[e.length - 1].b;
      o.wide = Math.min(w + 4, Math.max(-a, b) * k + 6);
    }
    rows.push(o);
  });
  return {rows, w, n, bar: -1, was: 0, ready: 1};
}

// --- what stands still -----------------------------------------------------------
const canvas = (w, h, calm) => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, w);
  c.height = Math.max(1, h);
  return [c, c.getContext("2d", calm && {willReadFrequently: true})];
};

// three layers of the same picture: what covers something in one of them covers it in all of them
class Print {
  constructor(w, h) {
    [this.a, this.dark] = canvas(w, h, true);
    [this.b, this.rim] = canvas(w, h, true);
    [this.c, this.own] = canvas(w, h, true);
    this.all = [this.dark, this.rim, this.own];
    for (const g of this.all)
      g.lineCap = g.lineJoin = "round";
  }

  at(k, x, y) {for (const g of this.all) g.setTransform(k, 0, 0, k, x, y);}

  move(x, y, a = 0, k = 1) {
    for (const g of this.all) {
      g.save();
      g.translate(x, y);
      g.rotate(a);
      g.scale(k, k);
    }
  }

  back() {for (const g of this.all) g.restore();}

  clear(p, w) {
    for (const g of [this.rim, this.own]) {
      g.globalCompositeOperation = "destination-out";
      if (w) {
        g.lineWidth = w;
        g.stroke(p);
      } else g.fill(p);
      g.globalCompositeOperation = "source-over";
    }
  }

  edge(p, w = 2) {
    this.clear(p, w);
    this.dark.strokeStyle = rgb(INK);
    this.rim.strokeStyle = "#fff";
    for (const g of [this.dark, this.rim]) {
      g.lineWidth = w;
      g.stroke(p);
    }
  }

  shape(p, tone = INK, w = 2) {
    if (w)
      this.edge(p, w);
    this.dark.fillStyle = rgb(tone);
    this.dark.fill(p);
    this.clear(p);
  }       // dark, with an edge of light

  paint(p, c, w = 1.6) {
    this.shape(p, INK, w);
    this.own.fillStyle = rgb(c);
    this.own.fill(p);
  }                                     // something with its own colour

  line(p, c, w) {
    this.clear(p, w);
    this.dark.strokeStyle = rgb(INK);
    this.own.strokeStyle = rgb(c);
    for (const g of [this.dark, this.own]) {
      g.lineWidth = w;
      g.stroke(p);
    }
  }
}

const STAND = {                            // the large instruments; under: what stands behind the player
  vc(s) {
    s.paint(NECK, DUSK, 1.4);
    s.paint(BODY, WOOD);
    s.line(HOLES, WARM, 1);
  },
  db(s) {STAND.vc(s);},
  // the harp: a pillar, a curved neck, a slanting sound box, and the strings between them
  hp(s) {
    const p = make(q => {
      for (let i = 0; i < 10; i++) {
        const f = i / 9;
        seg(q, mid(-15, 13, f), mid(-83, -77, f) + 5 * Math.sin(f * 5.4), mid(-11.5, 13, f), mid(-8, -68, f));
      }
    });
    s.line(p, IVORY, .7);
    s.line(make(q => {
      q.moveTo(-14, -3);
      q.lineTo(-18, -86);
      q.bezierCurveTo(-8, -99, 0, -66, 16, -80);
    }), GOLD, 4);
    s.line(make(q => seg(q, 16, -78, -9, -5)), GOLD, 6.5);
    s.line(make(q => seg(q, -17, -2, -4, -2)), GOLD, 4);
  },
  pf(s) {                                  // the grand piano from the side, the lid up
    s.shape(make(p => {
      p.moveTo(-1, -47);
      p.lineTo(6, -86);
      p.bezierCurveTo(24, -88, 30, -70, 50, -64);
      p.lineTo(54, -47);
      p.closePath();
    }), DUSK);
    s.line(make(p => seg(p, 34, -46, 27, -75)), SILVER, 1.3);
    const m = make(p => {
      p.moveTo(-43, -29);
      p.bezierCurveTo(-47, -50, -42, -64, -35, -66);
      p.lineTo(-30, -64);
      p.bezierCurveTo(-26, -52, -27, -40, -28, -29);
      p.closePath();
      oval(p, -30, -76, 6.2, 7.2, .15);
      oval(p, -32.4, -78.5, 6.4, 6);
      p.rect(-46, -30, 26, 4);
    });
    s.edge(make(p => seg(p, -34, -28, -17, -28, -16, -3, -10, -2)), 8);
    s.shape(m);
    s.shape(make(p => seg(p, -34, -28, -17, -28, -16, -3, -10, -2)), INK, 0);
    s.dark.lineWidth = 6;
    s.dark.stroke(make(p => seg(p, -34, -28, -17, -28, -16, -3, -10, -2)));
    s.shape(make(p => {
      poly(p, -12, -46, 54, -46, 54, -32, -2, -32, -12, -41);
      poly(p, 0, -33, 5, -33, 3.6, -1, 1.4, -1);
      poly(p, 45, -33, 50, -33, 48.6, -1, 46.4, -1);
    }), DUSK);
    s.line(make(p => seg(p, -11, -46.6, 0, -46.6)), IVORY, 2.4);
  },
  tm(s) {
    for (const [x, r] of [[-39, 15], [39, 13], [-13, 15], [13, 14]]) {
      s.line(make(p => {
        seg(p, x - r * .7, -30, x - r * .6, 0);
        seg(p, x + r * .7, -30, x + r * .6, 0);
      }), SILVER, 1.4);
      s.paint(make(p => {
        p.moveTo(x - r, -44);
        p.bezierCurveTo(x - r, -16, x + r, -16, x + r, -44);
        p.closePath();
      }), COPPER);
      s.paint(make(p => oval(p, x, -44, r, 3)), IVORY, 1);
    }
  },
  bd(s) {
    s.line(make(p => {
      seg(p, -24, 0, -12, -26, 0, 0);
    }), SILVER, 2);
    s.paint(make(p => oval(p, -12, -40, 23)), PLUM);
    s.paint(make(p => oval(p, -12, -40, 18.5)), IVORY.map(v => v * .62), 1);
  },
  sn(s) {
    s.line(make(p => {
      seg(p, 0, -34, -8, 0);
      seg(p, 0, -34, 8, 0);
    }), SILVER, 1.4);
    s.paint(make(p => p.rect(-12, -45, 24, 9)), PLUM);
    s.paint(make(p => oval(p, 0, -45, 12, 2.8)), IVORY, 1);
  },
  xy(s) {
    s.line(make(p => {
      seg(p, -24, -42, -24, 0);
      seg(p, 22, -42, 22, 0);
      seg(p, -24, -14, 22, -14);
    }), SILVER, 1.6);
    s.shape(make(p => poly(p, -31, -50, 30, -48, 30, -40, -31, -38)), DUSK, 1.4);
    s.line(make(p => {
      for (let i = 0; i < 12; i++)
        seg(p, -28 + i * 5, -50 + i * .3, -28 + i * 5, -38 - i * .3);
    }), WOOD, 3.2);
  },
  gg(s) {
    s.line(make(p => seg(p, -19, 0, -19, -84, 19, -84, 19, 0)), SILVER, 2.2);
    s.line(make(p => {
      seg(p, -8, -84, -8, -62);
      seg(p, 8, -84, 8, -62);
    }), IVORY, .8);
    s.paint(make(p => oval(p, 0, -52, 16.5)), GOLD.map(v => v * .8));
    s.line(make(p => oval(p, 0, -52, 10)), WARM, 1.2);
  },
};
// who sits or stands beside his instrument, and who stands
const PLACE = {db: [-5, 0], hp: [13, 1], bd: [16, 0], ch: [0, 0]},
    UP = new Set(["db", "tm", "bd", "cy", "sn", "xy", "ch"]);
const TOP = 112, FOOT = 26;                // how far a row reaches above and below its own floor

// q: pixels in a unit. Every row has two pictures under each other: what stands on the step, and the people
// themselves
function print(plan, q) {
  const x0 = Math.ceil((plan.w + 10) * q), wide = 2 * x0;
  for (const o of plan.rows) {
    const {k, fan} = o, sit = new Path2D(), men = new Path2D(), over = (o.r ? 52 : 40) * k + BOW,
        H = o.high = [Math.ceil(over * q), Math.ceil((over + (o.r ? FOOT : 4)) * q), Math.ceil((TOP * k + BOW) * q)];
    H[3] = H[1] + H[2] + Math.ceil(4 * q);
    const s = o.s = new Print(wide, H[3]);
    o.tint = [canvas(wide, H[3])[1], canvas(wide, H[3])[1]];
    o.g = canvas(wide, H[2] + Math.ceil(FOOT * q))[1];
    o.due = 9;
    o.n = 0;        // [the floor in the first picture, its end, how far the people reach up, the end]
    if (o.r) {                             // the step they sit on, curved like the row
      s.at(q, x0, H[0]);
      const a = o.wide, y = fan(a / k) * k, m = 2 * fan(0) * k - y, top = p => {
        p.moveTo(-a, y + 1);
        p.quadraticCurveTo(0, m + 1, a, y + 1);
      };
      s.shape(make(p => {
        top(p);
        p.lineTo(a, FOOT);
        p.lineTo(-a, FOOT);
        p.closePath();
      }), STEP, 0);
      s.edge(make(top), 1.1);
    }
    s.at(q * k, x0, H[0]);
    for (const P of o.parts)
      for (const [x, y] of P.men) {
        const d = PLACE[P.t] || [0, 0];
        if (P.t === "gg" || P.t === "pf")
          continue;
        if (UP.has(P.t)) {
          put(sit, P.t === "ch" ? ROBE : LEGS, x + d[0], y);
          put(men, MAN, x + d[0], y + (P.t === "db" ? 3 : P.t === "ch" ? 3 * luck(x) : 0));
        } else {
          put(sit, CHAIR, x + d[0], y);
          put(men, MAN, x + d[0], y + 19);
        }
      }
    s.shape(sit);
    s.at(q * k, x0, H[1] + H[2]);
    s.shape(men);
    for (const P of o.parts)
      if (STAND[P.t])
        for (const [x, y] of P.men) {
          const c = P.t === "vc", b = P.t === "db";
          s.move(x + (c ? 1 : b ? 7 : 0), y, c || b ? .06 : 0, c ? 1.12 : b ? 1.55 : 1);
          STAND[P.t](s);
          s.back();
        }
  }
  Object.assign(plan, {q, x0, wide});
}

// the edges and the colours take the light of the lamps, from left to right
function shine(plan, o, c) {
  const {s, tint: [r, w]} = o, h = o.high[3], f = r.createLinearGradient(0, 0, plan.wide, 0);
  [0, 2, 1].forEach((n, i) => f.addColorStop(i / 2, rgb(c[n].col)));
  r.globalCompositeOperation = "copy";
  r.fillStyle = f;
  r.fillRect(0, 0, plan.wide, h);
  r.globalCompositeOperation = "destination-in";
  r.drawImage(s.b, 0, 0);
  w.globalCompositeOperation = "copy";
  w.globalAlpha = 1;
  w.drawImage(s.c, 0, 0);
  w.globalCompositeOperation = "source-atop";
  w.globalAlpha = .3;
  w.fillStyle = f;
  w.fillRect(0, 0, plan.wide, h);
}

// --- the music -------------------------------------------------------------------
// A section comes in at the start of a bar when the music is full enough for it, and lays its instrument down when it
// is not. In a quiet part one of the
// winds has a solo; a sudden burst brings everybody in at once.
const SOLO = ["fl", "cl", "ob", "hn", "bn"];

export function cue(plan, m, dt) {
  const bar = Math.floor(m.beat / 4), f = m.full, hush = m.still || f < .03,
      solo = SOLO[Math.floor(bar / 4) % 5 + (Math.floor(bar / 4) < 0 ? 5 : 0)];
  if (bar !== plan.bar || f > plan.was + .2 || hush !== plan.hush || m.frozen) {
    Object.assign(plan, {bar, hush, was: f});
    for (const o of plan.rows) for (const P of o.parts) {
      // nobody stops within two bars
      const on = m.frozen ? P.need < .5
          : !hush
          && (f > (P.t === solo && f < .45 ? .05 : P.need) - (P.on ? .09 : 0) || P.on && Math.abs(bar - P.from) < 2);
      if (on && !P.on) P.from = bar;
      P.on = on;
    }
  }
  for (const o of plan.rows)
    for (const P of o.parts)
      P.v = m.frozen ? +P.on : lim(P.v + (P.on ? dt / 420 : -dt / 700));
}

// a stick: on the skin, up again, and back to where it waits
const rise = t => t < .15 ? Math.sin(t / .15 * PI / 2) : .3 + .7 * Math.exp((.15 - t) / .22);

// --- one picture -----------------------------------------------------------------
const CUE = [[4, 6], [-8, 1], [15, 0], [6, -17]];        // where the baton lands: down, in, out, up
const PLAY = {
  bowed(o, P, e, v, m, big) {              // violins and violas: on the knee, or under the chin with the bow across
    const s = m.bow * 9, z = big ? 1.5 : 1.3;
    for (const [x, y] of P.men) {
      const a = mid(-1.5, -.24, e), cx = x + mid(9, 14.5, e), cy = y + mid(-37, -60.5, e),
          X = x + mid(-9, -4.5 - .87 * s, e), Y = y + mid(-31, -48 + .5 * s, e), b = mid(-1.25, -.523, e);
      put(big ? o.dim : o.wood, FIDDLE, cx, cy, a, z);
      limb(o.arms, x + 11, y - 57, ...along(cx, cy, a, 12.5 * z, 2), 13, -1);
      limb(o.arms, x - 11, y - 57, X, Y, 13, 1);
      seg(o.bows, X, Y, ...along(X, Y, b, 39));
    }
  },
  v1: (...q) => PLAY.bowed(...q), v2: (...q) => PLAY.bowed(...q),
      va: (o, P, e, v, m) => PLAY.bowed(o, P, e, v, {...m, bow: -m.bow}, true),
  vc(o, P, e, v, m) {
    for (const [x, y, id] of P.men) {
      const s = -m.bow * 9, X = x + mid(-13, -16 - s, e), Y = y + mid(-30, -25, e);
      limb(o.arms, x + 11, y - 57, x + mid(7, 5, e), y + mid(-47, -62 + 7 * luck(Math.floor(m.beat / 2) + id), e),
          13, -1);
      limb(o.arms, x - 11, y - 57, X, Y, 17, 1);
      seg(o.bows, X, Y, ...along(X, Y, mid(.95, .1, e), 38));
    }
  },
  db(o, P, e, v, m) {
    for (const [x, y, id] of P.men) {
      const s = m.bow * 8, X = x + mid(-12, -11 - s, e), Y = y + mid(-40, -39, e);
      limb(o.arms, x + 6, y - 73, x + mid(11, 9.5, e), y + mid(-62, -86 + 8 * luck(Math.floor(m.beat / 2) + id), e),
          15, -1);
      limb(o.arms, x - 16, y - 73, X, Y, 18, 1);
      seg(o.bows, X, Y, ...along(X, Y, mid(1.2, .1, e), 38));
    }
  },
  wind(o, P, e, v, m) {
    const [ink, line, solid, A, B, [h1, h2], lift] = WIND[P.t], up = lift * e * m.swell, a = mid(B[2], A[2], e) + up;
    for (const [x, y, id] of P.men) {
      const X = x + mid(B[0], A[0], e), Y = y + mid(B[1], A[1], e), slide = P.t === "tb" ? 11 * m.slide * e : 0;
      if (line)
        put(ink === "gold" ? o.brass : ink === "silver" ? o.silver : o.pale, line, X, Y, a);
      if (solid)
        put(ink === "gold" ? o.gold : ink === "wood" ? o.dim : o.black, solid, X, Y, a);
      if (P.t === "tb")
        put(o.brass, SLIDE, ...along(X, Y, a, slide), a);
      if (P.t === "cl" || P.t === "ob")
        for (const d of [6, 14, 21])
          seg(o.pale, ...along(X, Y, a, d), ...along(X, Y, a, d + 2.5));
      const L = along(X, Y, a, ...h1), R = along(X, Y, a, h2[0] + slide, h2[1]), swap = L[0] > R[0];
      limb(o.arms, x - 11, y - 57, ...(swap ? R : L), 14, 1);
      limb(o.arms, x + 11, y - 57, ...(swap ? L : R), 14, -1);
    }
  },
  ch(o, P, e, v) {
    for (const [x, y] of P.men) {
      const Y = y + mid(-52, -61, e);
      put(o.sheet, FOLDER, x, Y);
      limb(o.arms, x - 11, y - 75, x - 8, Y + 5, 12, 1);
      limb(o.arms, x + 11, y - 75, x + 8, Y + 5, 12, -1);
    }
  },
  hp(o, P, e, v, m) {
    for (const [x, y] of P.men) {
      const p = m.full > .03 && m.full < .72 ? m.pick : 0;
      limb(o.arms, x + 2, y - 57, x + 1 + 5 * p, y - 51 + 6 * p, 14, 1);
      limb(o.arms, x + 24, y - 57, x + 6 - 5 * p, y - 38 - 6 * p, 18, -1);
    }
  },
  pf(o, P, e, v, m) {
    for (const [x, y] of P.men)
      [0, 1].forEach(i => {
        const on = m.full > .03 && m.full < .85, X = -8 + 4 * m.keys[i];
        limb(o.arms, x - 33, y - 60, x + X, y - 48 - (on ? 3.4 * m.tap[i] : 0), 15, -1);
      });
  },
  tm(o, P, e, v, m) {
    for (const [x, y] of P.men)
      [0, 1].forEach(i => {
        const d = i ? 1 : -1, r = rise(m.since.k[i]) * (.35 + .65 * m.big), X = x + d * 17, Y = y - 55 - 17 * r;
        limb(o.arms, x + d * 11, y - 77, X, Y, 15, -d);
        seg(o.bows, X, Y, x + d * 14, y - 46.5 - 27 * r);
        oval(o.felt, x + d * 14, y - 47 - 27 * r, 2.7);
      });
  },
  sn(o, P, e, v, m) {
    for (const [x, y] of P.men)
      [0, 1].forEach(i => {
        const d = i ? 1 : -1, r = rise(m.since.s[i]) * (.3 + .5 * m.big), X = x + d * 11, Y = y - 53 - 7 * r;
        limb(o.arms, x + d * 11, y - 77, X, Y, 15, -d);
        seg(o.bows, X, Y, x + d * 2, y - 46 - 18 * r);
      });
  },
  xy(o, P, e, v, m) {
    for (const [x, y] of P.men)
      [0, 1].forEach(i => {
        const d = i ? 1 : -1, r = rise(m.since.h[i]) * .6, X = x + d * 13 + 5 * m.keys[i], Y = y - 58 - 6 * r;
        limb(o.arms, x + d * 11, y - 77, X, Y, 14, -d);
        seg(o.bows, X, Y, X - d * 3, y - 50 - 14 * r);
        oval(o.felt, X - d * 3, y - 50 - 14 * r, 1.8);
      });
  },
  bd(o, P, e, v, m) {
    for (const [x, y] of P.men) {
      const r = rise(m.since.d) * (.4 + .6 * m.big), X = x + mid(9, 25, r), Y = y - 52 - 10 * r;
      limb(o.arms, x + 27, y - 77, X, Y, 16, -1);
      limb(o.arms, x + 5, y - 77, x - 3, y - 62, 14, 1);
      seg(o.bows, X, Y, X - 11, Y + 10);
      oval(o.felt, X - 11, Y + 10, 4.2);
    }
  },
  cy(o, P, e, v, m) {                      // a pair of cymbals: they clash on a real crash, then ring wide open
    const t = m.since.c, open = t < .06 ? 0 : t < .5 ? ease((t - .06) / .44) : mid(1, .3, ease(lim((t - .9) / .9))),
        high = t < 1.8 ? lim(open * 1.4) * lim((1.8 - t) * 2) : 0;
    for (const [x, y] of P.men)
      for (const d of [-1, 1]) {
        const X = x + d * (3 + 17 * open), Y = y - 59 - 15 * high;
        limb(o.arms, x + d * 11, y - 77, X + d * 3, Y, 14, -d);
        put(o.gold, PLATE, X, Y, d * .3 * open);
      }
  },
};
for (const t in WIND) PLAY[t] = PLAY.wind;
const PLATE = make(p => oval(p, 0, 0, 2.6, 14));

function draw(plan, o, c, m) {             // one row, on its own canvas
  if (o.n++ % 3 === 0) shine(plan, o, c);
  const {x0, wide, w, q} = plan, {g, k, s, tint: [rim, own]} = o, [foot, end, up, high] = o.high, L = o.parts,
      lit = c[0].lit, live = {};
  for (const n of ["wood", "dim", "black", "gold", "brass", "silver", "pale", "sheet", "arms", "bows", "felt"])
    live[n] = new Path2D();
  const lay = (x, y, w, h, X, Y) => {
    [[s.a, 1], [rim.canvas, .22 + .6 * lit], [own.canvas, .3 + .55 * lit]].forEach(([p, a]) => {
      g.globalAlpha = a;
      g.drawImage(p, x, y, w, h, X, Y, w, h);
    });
    g.globalAlpha = 1;
  };
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, wide, g.canvas.height);
  lay(0, 0, wide, end, 0, up - foot);
  L.forEach((P, i) => {                    // who plays moves along a little, who rests sits still
    const a = i ? Math.round(P.a * k * q + x0) : 0,
        b = i < L.length - 1 ? Math.round(L[i + 1].a * k * q + x0) : wide, e = ease(P.v),
        dx = P.need ? m.sway * .75 * e : 0;
    lay(a, end, b - a, high - end, a + dx * q, 0);
    if (PLAY[P.t]) PLAY[P.t](live, dx ? {...P, men: P.men.map(([x, y, i]) => [x + dx / k, y, i])} : P, e, P.v, m);
  });
  g.setTransform(q * k, 0, 0, q * k, x0, up);
  g.lineCap = g.lineJoin = "round";
  const pen = n => {
    const f = g.createLinearGradient(-w / k, 0, w / k, 0);
    [0, 2, 1].forEach((j, i) => f.addColorStop(i / 2, c[j][n]));
    return f;
  }, edge = pen("rim"), pale = pen("pale"), gold = pen("gold"), dark = c[0].ink;
  const line = (p, f, n) => {
    g.strokeStyle = f;
    g.lineWidth = n;
    g.stroke(p);
  }, solid = (p, f, r = edge) => {
    line(p, r, 1.6);
    g.fillStyle = f;
    g.fill(p);
  };
  if (o.r < 2) solid(live.wood, pen("wood"));
  solid(live.dim, pen("copper"));
  if (o.r) {
    solid(live.black, c[0].neck, pale);
    line(live.brass, gold, 2.2);
    solid(live.gold, gold, dark);
    line(live.silver, pale, 2.4);
    solid(live.sheet, pale, dark);
  }
  line(live.arms, edge, 6.4);
  line(live.arms, dark, 4.4);
  line(live.pale, pale, 1.1);
  line(live.bows, pale, 1.3);
  g.fillStyle = pale;
  g.fill(live.felt);
  if (o.desks.length) solid(make(p => o.desks.forEach(([x, y]) => put(p, DESK, x, y))), c[0].dark);
}

export function concert(g, set, c, m, dt) {
  const plan = set.plan, at = g.getTransform(), q = Math.min(2.2, Math.round(at.a * 100) / 100);
  cue(plan, m, dt);
  if (plan.q !== q)
    print(plan, q);
  const {rows, x0, wide} = plan, now = {...m, pick: m.tap[0] - m.tap[1]};
  // Slow bows need no sixty pictures a second: the rows take turns, the strings thirty times and what sits behind
  // them twenty times a second.
  for (const o of rows)
    o.due += Math.max(dt, 1) / (o.r < 2 ? 33 : 50);
  [...rows].sort((a, b) => b.due - a.due).forEach((o, i) => {
    if (o.due > 8 || o.due > .8 && i < (dt < 22 ? 2 : 3)) {
      draw(plan, o, c, now);
      o.due = 0;
    }
  });
  // whole pixels: what stands still stays sharp
  g.translate((Math.round(at.e) - at.e) / at.a, (Math.round(at.f) - at.f) / at.a);
  for (const o of [...rows].reverse())
    g.drawImage(o.g.canvas, -x0 / q, (Math.round(o.y * q) - o.high[2]) / q, wide / q, o.g.canvas.height / q);
  // the conductor stands with his back to the hall: a clear four-beat pattern, larger when the music grows
  const b = c[2], i = Math.floor(m.beat) & 3, f = ease(lim(frac(m.beat) * 1.25)), p = CUE[i], n = CUE[(i + 1) & 3],
      much = m.still ? 0 : (.35 + 1.05 * m.big) * m.gain, X = mid(p[0], n[0], f) * much,
      H = (mid(p[1], n[1], f) - 6 * Math.sin(PI * f)) * much,
      z = plan.n === 5 ? .74 : plan.n === 4 ? .8 : plan.n === 3 ? .88 : 1;
  ink(g, b.rim, b.dark, make(p => p.rect(-22, -8, 44, 8)));
  stick(g, b.edge, 1.2, -22, -7.6, 22, -7.6);
  g.save();
  g.translate(0, -8);
  g.scale(z, z);
  // in a silence his hands go down
  const up = 9 * m.big * (m.still ? 0 : 1),
      r = 1 - (plan.ready = lim(plan.ready + (m.still && !m.frozen || m.full < .02 ? -dt : dt) / 600)),
      hang = (v, to) => mid(v, to, ease(r)), R = [hang(26 + X * .7 + up * .3, 15), hang(-72 + H - up * .6, -48)];
  person(g, b,
      {hair: 0, dip: m.dip * .5, lean: m.sway * .8 + X * .08,
      L: [hang(-24 - X * .7 - up * .5, -15), hang(-68 + H * .7 - up, -48)], R,
      play: (l, d) => ink(g, b.ink, b.ink,
      make(p => poly(p, -9 + l, -48 + d, 9 + l, -48 + d, 10 + l, -26 + d, 2 + l, -28 + d, l, -44 + d, -2 + l,
      -28 + d, -10 + l, -26 + d)))});
  stick(g, b.pale, 1.4, ...R, hang(42 + X * 1.1 + up * .3, 21), hang(-83 + H * 1.5 - up * .8, -32));
  g.restore();
}
