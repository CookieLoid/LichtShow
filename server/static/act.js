// Who plays on the stage: the DJ, a band, an orchestra, or one or two people with a guitar or a piano. The server
// says who (band.py); this draws
// them in the same simple style as the DJ and the crowd: dark shapes with an edge of light in the colours of your
// lamps. They move on the hits
// and the beat you hear. Everything is measured in units of about a hundredth of a person; (0, 0) is the floor
// between somebody's feet.
import {lim, frac, ease, PI, luck, mix, rgb, INK, WOOD, GOLD, IVORY, make, poly, oval, seg, ink, limb, stick, person,
    along} from "./pen.js";
import {seating, concert} from "./orchestra.js";

// --- shapes that never change ------------------------------------------------
const BODY = {
  electric: make(p => {
    p.moveTo(-13, -3);
    p.bezierCurveTo(-15, -11, -5, -11, -1, -7);
    p.bezierCurveTo(4, -5, 6, -12, 12, -10);
    p.bezierCurveTo(9, -5, 9, -2, 9, 0);
    p.bezierCurveTo(9, 3, 10, 6, 11, 8);
    p.bezierCurveTo(4, 10, 3, 6, -1, 7.5);
    p.bezierCurveTo(-8, 12, -16, 9, -13, -3);
  }),
  acoustic: make(p => {
    p.moveTo(-17, 0);
    p.bezierCurveTo(-17, -12, -6, -12, -1.5, -8);
    p.bezierCurveTo(4, -10.5, 11, -9, 11, 0);
    p.bezierCurveTo(11, 9, 4, 10.5, -1.5, 8);
    p.bezierCurveTo(-6, 12, -17, 12, -17, 0);
  }),
  fiddle: make(p => {
    p.moveTo(-8, 0);
    p.bezierCurveTo(-8, -5, -3, -5, -1, -3);
    p.bezierCurveTo(2, -4.4, 6, -4, 6, 0);
    p.bezierCurveTo(6, 4, 2, 4.4, -1, 3);
    p.bezierCurveTo(-3, 5, -8, 5, -8, 0);
  }),
};
const cello = (p, x, y, k) => {           // also the double bass, upright: (x, y) is the foot of its spike
  const q = (a, b) => [x + a * k, y + b * k],
      c = (...v) => p.bezierCurveTo(...q(v[0], v[1]), ...q(v[2], v[3]), ...q(v[4], v[5]));
  p.moveTo(...q(0, -4));
  c(-13, -4, -13, -17, -7.5, -21);
  c(-10, -27, -9, -35, 0, -35);
  c(9, -35, 10, -27, 7.5, -21);
  c(13, -17, 13, -4, 0, -4);
  p.closePath();
};

// Every player gets the pen, the colours c = {rim, ink, wood, gold, ivory, tint, lit}, how to move m and his own
// number for a little variety.
const PLAY = {
  vocals(g, c, m, id) {
    // the free arm swings up with the voice
    const wide = m.voice * (m.wild ? 1 : .35), up = id ? .2 * m.bob : m.wave,
        lean = 1.6 * m.sway + (id ? 0 : 1.2 * m.voice), q = 2.75 - 2.1 * lim(up * (.4 + wide));
    stick(g, c.steel, 1.5, 9, 0, -9, 0);
    stick(g, c.steel, 1.5, 0, 0, 0, -72, 0, -84);
    person(g, c,
        {hair: id ? 2 : m.hair % 2 ? 1 : 0, dip: m.dip, lean, L: [-1.5, -80 + m.dip * .4],
        R: id ? [6, -56 + 2 * m.bob] : [11 + lean + 30 * Math.sin(q), -77 + m.dip - 30 * Math.cos(q)]});
    stick(g, c.steel, 1.7, 0, -30, 0, -83);
    g.fillStyle = c.steel;
    g.beginPath();
    oval(g, 0, -86.4, 2.6, 3.2);
    g.fill();
  },
  strings(g, c, m, id, kind) {            // every guitar: a body, a neck and a head, on a strap
    const low = kind === "bass", box = kind === "acoustic", a = low ? -.5 : box ? -.2 : -.36, len = low ? 50 : 42,
        x = -4, y = (low ? -47 : -52) + m.dip, lean = m.sway * 1.5 + (box ? 0 : .8 * m.bob);
    const n = Math.floor(m.beat / 2) * 7 + id * 13, at = 20 + (len - 24) * luck(n + (frac(m.beat / 2) > .5 ? 1 : 0));
    m.keep.fret = (m.keep.fret || at) + (at - (m.keep.fret || at)) * m.glide;
    const hit = low ? m.pluck : m.strum, X = x + lean;
    person(g, c, {
      hair: id % 3 === 1 ? 1 : id % 3 === 2 ? 3 : 0, dip: m.dip, lean,
          L: along(X, y, a, -1 + (low ? 2 : 0), hit * (low ? 2.2 : 5.5)), R: along(X, y, a, m.keep.fret, 1.5),
          play: () => {
        stick(g, c.steel, 1.4, 8 + lean, -82 + m.dip, -14 + lean, y - 3);
        g.save();
        g.translate(X, y);
        g.rotate(a);
        g.lineJoin = "round";
        ink(g, c.rim, c.neck, make(p => {
          poly(p, 6, -1.6, len, -1.3, len, 1.3, 6, 1.6);
          poly(p, len, -2.6, len + 8, -3.4, len + 8, 1.4, len, 2.2);
        }));
        ink(g, c.rim, box ? c.wood : c.tint, BODY[box ? "acoustic" : "electric"]);
        if (box) {
          g.fillStyle = c.ink;
          g.beginPath();
          oval(g, 1, 0, 3.1);
          g.fill();
        } else {
          g.fillStyle = c.ink;
          g.fillRect(-5, -3, 1.8, 6);
          g.fillRect(0, -3, 1.8, 6);
        }
        stick(g, c.pale, .7, -9, 0, len + 2, 0);
        g.restore();
      }
    });
  },
  electric: (g, c, m, id) => PLAY.strings(g, c, m, id, "electric"),
      bass: (g, c, m, id) => PLAY.strings(g, c, m, id, "bass"),
  acoustic: (g, c, m, id) => PLAY.strings(g, c, m, id, "acoustic"),
  upright(g, c, m, id) {                  // double bass, plucked
    person(g, c, {
      hair: 3, dip: m.dip, lean: -6 + m.sway, L: [2 + m.pluck * 2, -50],
          R: [12, -84 + 5 * luck(Math.floor(m.beat) + id)], play: () => {
        const p = make(q => cello(q, 10, 0, 1.55));
        ink(g, c.rim, c.neck, make(q => poly(q, 8.6, -50, 9, -98, 12, -98, 12, -50)));
        stick(g, c.neck, 3.4, 10.4, -98, 12.4, -103);
        ink(g, c.rim, c.wood, p);
        stick(g, c.pale, .7, 10.4, -96, 10.4, -22);
      }
    });
  },
  keys(g, c, m, id, two) {
    const h = i => [(i ? 1 : -1) * (10 + 7 * luck(Math.floor(m.beat * 2) * 3 + i * 5 + id)) + m.sway,
        -52 - 2.6 * m.tap[i]];
    m.keep.a = m.keep.a || [h(0), h(1)];
    [0, 1].forEach(i => {
      const q = h(i);
      m.keep.a[i][0] += (q[0] - m.keep.a[i][0]) * m.glide * 2;
      m.keep.a[i][1] = q[1];
    });
    person(g, c, {hair: id % 2 ? 2 : 4, dip: m.dip * .8, lean: m.sway * 1.6, L: m.keep.a[0], R: m.keep.a[1]});
    stick(g, c.neck, 2.6, -20, -42, 16, 0);
    stick(g, c.neck, 2.6, 20, -42, -16, 0);
    const board = (y, w) => {
      ink(g, c.rim, c.dark, make(p => poly(p, -w, y - 5.5, w, y - 5.5, w + 2, y + 4, -w - 2, y + 4)));
      g.fillStyle = c.pale;
      g.fillRect(-w + 2, y - 4.4, 2 * w - 4, 3.4);
      g.fillStyle = c.ink;
      for (let x = -w + 5; x < w - 3; x += 3.6)
        g.fillRect(x, y - 4.4, 1.3, 2.1);
      stick(g, c.glow, 1.2, -w, y + 2, w, y + 2);
    };
    if (two) {
      stick(g, c.neck, 2.2, -22, -44, -22, -58);
      stick(g, c.neck, 2.2, 22, -44, 22, -58);
      board(-46, 31);
      g.save();
      g.translate(0, -14);
      board(-46, 23);
      g.restore();
    } else board(-46, 33);
  },
  synth: (g, c, m, id) => PLAY.keys(g, c, m, id, true),
  piano(g, c, m, id) {                    // a grand piano from the side, the lid up
    ink(g, c.rim, c.dark, make(p => {
      p.moveTo(-1, -47);
      p.lineTo(6, -88);
      p.bezierCurveTo(24, -90, 30, -70, 52, -64);
      p.lineTo(56, -47);
      p.closePath();
    }));
    stick(g, c.steel, 1.2, 34, -46, 27, -76);
    const n = Math.floor(m.beat * 2), arms = new Path2D(), body = new Path2D(), lean = m.sway * 1.5 + 2 * m.bob;
    g.save();
    g.translate(-34, 0);        // the pianist, seen from the side
    stick(g, c.neck, 2.4, -9, -26, -9, 0);
    stick(g, c.neck, 2.4, 6, -26, 6, 0);
    body.moveTo(-9, -29);
    body.bezierCurveTo(-13, -50, -8, -64, -1 + lean, -66);
    body.lineTo(4 + lean, -64);
    body.bezierCurveTo(8, -52, 7, -40, 6, -29);
    body.closePath();
    oval(body, 4 + lean * 1.4, -76, 6.2, 7.2, .15);
    oval(body, 1.6 + lean * 1.4, -78.5, 6.4, 6);
    const legs = make(p => seg(p, -3, -29, 17, -29, 17 + 2 * m.tap[0], -3, 23, -2));
    ink(g, c.rim, c.ink, body, [legs, 6.4]);
    ink(g, c.rim, c.neck, make(p => p.roundRect(-14, -28, 25, 4, 1.5)));
    [0, 1].forEach(i => {
      const to = 25 + 4 * luck(n * 3 + i),
          q = m.keep["h" + i] = (m.keep["h" + i] || to) + (to - (m.keep["h" + i] || to)) * m.glide * 2;
      limb(arms, 1 + lean, -60, q, -47.5 - 3 * m.tap[i], 15, -1);
    });
    ink(g, c.rim, c.ink, [arms, 4.6]);
    g.restore();
    ink(g, c.rim, c.dark, make(p => {
      poly(p, -12, -46, 56, -46, 56, -32, -2, -32, -12, -41);
      poly(p, 0, -33, 5, -33, 3.6, -1, 1.4, -1);
      poly(p, 47, -33, 52, -33, 50.6, -1, 48.4, -1);
    }));
    stick(g, c.pale, 2, -11, -46.4, -1, -46.4);
    stick(g, c.glow, 1.1, 0, -38, 54, -38);
    stick(g, c.steel, 1.4, 14, -32, 14, -6);
  },
  drums(g, c, m) {
    const h = m.hit, crash = m.crash, hat = m.fast,
        tip = [[-37 + 3 * hat, -47 - 17 * (1 - hat)], [-11 + 6 * (1 - h.s), -34 - 30 * (1 - h.s)]],
        big = crash > .05, k = m.k;
    const L = [-22, -50 - 9 * (1 - hat)],
        R = big ? [26, -66 - 6 * (1 - crash)] : [11 + 4 * (1 - h.s), -44 - 14 * (1 - h.s)];
    for (const q of [[-38, 0, -38, -46], [-46, 0, -38, -12, -30, 0], [-28, 0, -31, -78], [36, 0, 34, -80],
        [27, 0, 36, -12, 44, 0]])
      stick(g, c.steel, 1.3, ...q);
    person(g, c,
        {hair: 1, hide: true, dip: 9 - m.bob * 1.5 + 1.5 * h.s, lean: m.sway + 1.5 * (h.s - hat) * .6, L, R});
    stick(g, c.white, 1.7, ...L, ...tip[0]);
    stick(g, c.white, 1.7, ...R, ...(big ? [36, -80 - 5 * (1 - crash)] : tip[1]));
    const drum = (x, y, w, h, f = c.tint) => {
      ink(g, c.rim, f, make(p => {
        p.moveTo(x - w, y);
        p.lineTo(x - w * .94, y + h);
        p.quadraticCurveTo(x, y + h + w * .3, x + w * .94, y + h);
        p.lineTo(x + w, y);
        p.closePath();
      }));
      g.fillStyle = c.pale;
      g.beginPath();
      oval(g, x, y, w, w * .24);
      g.fill();
    };
    drum(-10.5, -42, 8.5, 9);
    drum(9.5, -42, 8.5, 9);
    drum(29, -27, 10.5, 17);
    stick(g, c.steel, 1.3, -21, -26, -27, 0);
    stick(g, c.steel, 1.3, -21, -26, -15, 0);
    drum(-21, -31, 9, 5.5, c.steel);
    ink(g, c.rim, c.tint, make(p => oval(p, 0, -17, 17.5)));
    g.fillStyle = c.dark;
    g.beginPath();
    oval(g, 0, -17, 14.6);
    g.fill();
    g.strokeStyle = c.glow;
    g.lineWidth = 1 + 2.4 * k;
    g.beginPath();
    oval(g, 0, -17, 9 + 2.6 * k);
    g.stroke();      // it glows on every kick
    const plate = (x, y, r, a) => {
      g.fillStyle = c.gold;
      g.beginPath();
      oval(g, x, y, r, 1.9, a);
      g.fill();
      g.strokeStyle = c.rim;
      g.lineWidth = .7;
      g.stroke();
    };
    plate(-38, -47.6 + 1.2 * hat, 10.5, .04);
    plate(-38, -45.6, 10.5, .04);
    plate(-31, -79, 14, -.16 + m.swing[0]);
    plate(34, -81, 15.5, .16 + m.swing[1]);
  },
  percussion(g, c, m) {                   // two congas and a pair of bongos: both hands take turns
    const [a, b] = m.turn;
    person(g, c,
        {hair: 3, dip: m.dip, lean: m.sway * 1.5, L: [-12, -47 - 11 * (1 - a)], R: [13, -47 - 11 * (1 - b)]});
    for (const x of [-12, 13]) {
      ink(g, c.rim, c.wood, make(p => {
        p.moveTo(x - 9.4, -44);
        p.bezierCurveTo(x - 14, -28, x - 9, -10, x - 6.6, -1);
        p.lineTo(x + 6.6, -1);
        p.bezierCurveTo(x + 9, -10, x + 14, -28, x + 9.4, -44);
        p.closePath();
      }));
      g.fillStyle = c.pale;
      g.beginPath();
      oval(g, x, -44, 9.4, 2.5);
      g.fill();
      stick(g, c.steel, 1.2, x - 10.6, -36, x + 10.6, -36);
    }
  },
  horn(g, c, m, id) {                     // a trumpet, or a trombone whose slide moves
    const lift = -5 * m.swell - (m.wild ? 3 : 0), y = -86 + m.dip + lift * .2, bone = id % 2,
        out = bone ? 40 + 9 * m.slide : 33, a = -.1 - .03 * m.swell * 8, e = along(4, y, a, out),
        hand = along(4, y, a, bone ? 19 + 9 * m.slide : 15, 2);
    person(g, c, {
      hair: bone ? 0 : 3, dip: m.dip, lean: m.sway, L: along(4, y, a, 8, 3), R: hand, arm: 16, play: () => {
        const q = make(p => {
          seg(p, ...along(4, y, a, 2), ...along(4, y, a, 30));
          if (bone)
            seg(p, ...along(4, y, a, 10, 5), ...along(4, y, a, 20 + 9 * m.slide + 9, 5),
                ...along(4, y, a, 20 + 9 * m.slide + 9, 0));
          else {
            seg(p, ...along(4, y, a, 11, 5), ...along(4, y, a, 22, 5));
            for (const d of [13, 16, 19])
              seg(p, ...along(4, y, a, d, -2.5), ...along(4, y, a, d, 5));
          }
        });
        g.lineCap = "round";
        g.strokeStyle = c.gold;
        g.lineWidth = 2;
        g.stroke(q);
        g.fillStyle = c.gold;
        g.beginPath();
        poly(g, ...along(4, y, a, 27, -1), ...along(4, y, a, 37, -6.5), ...along(4, y, a, 37, 6.5),
            ...along(4, y, a, 27, 1));
        g.fill();
      }
    });
  },
  brass(g, c, m, id) {
    g.save();
    g.translate(-15, 0);
    PLAY.horn(g, c, {...m, keep: m.keep}, 0);
    g.translate(29, 0);
    PLAY.horn(g, c, m, 1);
    g.restore();
  },
  sax(g, c, m, id) {
    const u = 3 * m.swell, y = m.dip;
    person(g, c, {
      hair: 0, dip: m.dip, lean: m.sway - 1.5 * m.swell, L: [4, -66 + y], R: [11, -53 + y - m.tap[0]], play: lean => {
        g.lineCap = "round";
        g.strokeStyle = c.gold;
        g.lineWidth = 2;
        g.beginPath();
        g.moveTo(1 + lean, -87 + y);
        g.quadraticCurveTo(6 + lean, -88 + y, 7, -80 + y);
        g.stroke();
        g.lineWidth = 4.4;
        g.beginPath();
        g.moveTo(7, -80 + y);
        g.lineTo(12, -50 + y);
        g.quadraticCurveTo(15, -39 + y, 21, -47 + y);
        g.stroke();
        g.fillStyle = c.gold;
        g.beginPath();
        poly(g, 18, -47 + y, 23.4, -44 + y, 29, -58 + y - u, 17, -59 + y - u);
        g.fill();
      }
    });
  },
  violin(g, c, m, id) {
    const y = -78 + m.dip, a = -.12, s = m.bow * 9, B = [15, y - 2], d = [.86, -.5],
        hand = [B[0] - d[0] * (22 + s), B[1] - d[1] * (22 + s)];
    person(g, c, {
      hair: 1, dip: m.dip, lean: m.sway * 2, L: hand, R: along(9, y, a, 21, 2), arm: 16, play: () => {
        g.save();
        g.translate(13, y);
        g.rotate(a);
        ink(g, c.rim, c.neck, make(p => poly(p, 5, -1, 17, -.8, 17, .8, 5, 1)));
        ink(g, c.rim, c.wood, BODY.fiddle);
        g.restore();
      }
    });
    stick(g, c.pale, 1.3, hand[0], hand[1], hand[0] + d[0] * 40, hand[1] + d[1] * 40);
  },
  accordion(g, c, m) {                    // the bellows open and close with the bars
    const w = 11 + 7 * (.5 + .5 * m.bow), y = -72 + m.dip, x = -1 + m.sway;
    person(g, c, {
      hair: 3, dip: m.dip, lean: m.sway * 1.5, L: [x - w - 6, y + 11 + m.tap[0]],
          R: [x + w + 5, y + 12 + 2 * m.tap[1]], play: () => {
        ink(g, c.rim, c.dark, make(p => p.rect(x - w, y + 1, 2 * w, 22)));
        g.strokeStyle = c.glow;
        g.lineWidth = .9;
        g.beginPath();
        for (let i = 1; i < 8; i++)
          seg(g, x - w + i * w / 4, y + 2, x - w + i * w / 4, y + 22);
        g.stroke();
        ink(g, c.rim, c.tint, make(p => {
          p.roundRect(x - w - 7, y - 1, 8, 26, 2);
          p.roundRect(x + w - 1, y - 1, 9, 26, 2);
        }));
        g.fillStyle = c.pale;
        g.fillRect(x + w + 4.4, y + 1, 2.8, 22);
      }
    });
  },
};
const WIDE = {vocals: 38, electric: 56, bass: 58, acoustic: 56, upright: 48, violin: 50, accordion: 52, sax: 44,
    drums: 100, keys: 72, synth: 68, piano: 112, percussion: 52, brass: 70};
const BACK = ["drums", "keys", "synth", "piano", "percussion", "brass"];

// Where everybody stands. With three or fewer they share one row; otherwise the drums and what stands still go on a
// riser behind the rest.
function seats(kind, kit, W) {
  let L = kit.filter(k => WIDE[k]);
  if (kind === "solo" && L.includes("vocals") && L.includes("acoustic"))
    L = ["troubadour", ...L.filter(k => k !== "vocals" && k !== "acoustic")];      // one person sings and plays
  const wide = k => WIDE[k] || 56, one = L.length < 4, n = {}, rows = [];
  // the first one in the middle, the others left and right of it in turn, as far apart as `far` allows
  const line = (q, y, k, far) => {
    const o = [];
    q.forEach((x, i) => i % 2 ? o.unshift(x) : o.push(x));
    const need = () => o.reduce((s, x) => s + wide(x), 0);
    while (o.length > 1 && need() * .84 > W / k)
      o.splice(o.lastIndexOf(q[q.length - 1]), 1), q.pop();        // too narrow: the last ones stay home
    const gap = o.length > 1 ? lim((Math.min(W, far) / k - need()) / (o.length - 1), -14, 170) : 0;
    let x = -(need() + gap * (o.length - 1)) / 2;
    for (const t of o) {
      rows.push({who: t, x: (x + wide(t) / 2) * k, y, k, id: n[t] = (n[t] ?? -1) + 1});
      x += wide(t) + gap;
    }
  };
  if (one) {
    line([...L].sort((a, b) => (a === "drums") - (b === "drums")), 0, 1,
        L.reduce((s, x) => s + wide(x), 0) + 46 * (L.length - 1));
    return {rows, riser: 0};
  }
  // A band shares one row as well, but the big instruments stand half a step back, in the gaps between the others, so
  // nobody hides anybody. Of all
  // ways to fill the gaps the best one has the singer in the middle, then the drummer, and the big instruments apart
  // and not at the end.
  const row = (q, first) =>
      q.sort((a, b) => (b === first) - (a === first)).reduce((o, x, i) => (i % 2 ? o.unshift(x) : o.push(x), o), []),
      far = t => BACK.includes(t), size = t => wide(t) * (far(t) ? .88 : 1);
  const back = row(L.filter(far), "drums"), deep = back.length ? 17 : 0;
  let best = null, w = 0;
  const fill = (q, rest) => {
    if (rest.length) {
      for (let i = 0; i <= q.length; i++)
        fill([...q.slice(0, i), rest[0], ...q.slice(i)], rest.slice(1));
      return;
    }
    const need = q.reduce((s, t) => s + size(t), 0), gap = Math.min(16, (W - need) / (q.length - 1));
    let x = -(need + gap * (q.length - 1)) / 2, bad = 0;
    const at = q.map((t, i) => {
      const m = x + size(t) / 2;
      x += size(t) + gap;
      if (far(t))
        bad += 40 * far(q[i + 1]) + 25 * (!i || i === q.length - 1);
      return m;
    }), off = (t, k) => q.includes(t) ? k * Math.abs(at[q.indexOf(t)]) : 0;
    bad += off("vocals", 1) + off("drums", .4);
    if (!best || bad < best.bad) best = {bad, q, at};
  };
  fill(row(L.filter(k => !far(k)), "vocals"), back);
  for (const y of [-deep, 0])
    best.q.forEach((t, i) => {
      if (y < 0 !== far(t))
        return;
      rows.push({who: t, x: best.at[i], y, k: far(t) ? .88 : 1, id: n[t] = (n[t] ?? -1) + 1});
      if (far(t))
        w = Math.max(w, Math.abs(best.at[i]) + wide(t) * .46);
    });
  return {rows, riser: w && w + 6, deep};
}

const ACTS = {
  orchestra: concert,
  band(g, set, c, m) {
    const {rows, riser, deep} = set.plan;
    if (riser) {
      g.fillStyle = c[0].dark;
      g.fillRect(-riser, -deep, riser * 2, deep);
      const e = g.createLinearGradient(-riser, 0, riser, 0);
      e.addColorStop(0, c[0].edge);
      e.addColorStop(1, c[1].edge);
      stick(g, e, 1.6, -riser, -deep + .8, riser, -deep + .8);
    }
    rows.forEach((o, i) => {
      const own = {...m, keep: set.keep[i] || (set.keep[i] = {}), dip: m.dips[i % 3],
          sway: m.sway * (i % 2 ? 1 : .8), hair: i},
          q = c[o.x < -4 ? 0 : o.x > 4 ? 1 : 2];
      g.save();
      g.translate(o.x, o.y);
      g.scale(o.k, o.k);
      if (o.who === "troubadour") {
        stick(g, q.steel, 1.5, 9, 0, 27, 0);
        PLAY.acoustic(g, q, own, 0);
        stick(g, q.steel, 1.6, 18, 0, 18, -76, 5, -85);
        g.fillStyle = q.steel;
        g.beginPath();
        oval(g, 4, -85.6, 3, 2.6);
        g.fill();
      }
      else PLAY[o.who](g, q, own, o.id);
      g.restore();
    });
  },
};
ACTS.solo = ACTS.band;

export const DJ = {kind: "dj", kit: []};

export class Act {
  constructor(dj) {
    Object.assign(this,
        {dj, set: null, want: DJ, up: 1, T: 0, last: 0, hit: {k: 0, s: 0, h: 0}, low: {s: 0, h: 0},
        prev: {s: 0, h: 0}, at: {s: -1, h: -1}, slow: {}, turn: [0, 0], who: 0, swing: [0, 0], push: [0, 0],
        crash: 0, haze: null, bow: 0, full: 0, struck: {k: [-9, -9], s: [-9, -9], h: [-9, -9], d: -9, c: -9},
        hand: 0});
  }

  // the hits in the spectrum: a jump in the top is a hi-hat, one in the middle and the top a snare
  hear(st, dt) {
    const b = st.levels || [], mean = (i, j) => {
      let s = 0;
      for (let k = i; k < j; k++)
        s += b[k] || 0;
      return s / (j - i) / 100;
    }, h = this.hit, f = Math.exp(-dt / 95);
    const was = h.k;
    h.k = Math.max(st.kick || 0, h.k * Math.exp(-dt / 130));
    h.s *= f;
    h.h *= f;
    this.turn[0] *= f;
    this.turn[1] *= f;
    this.crash *= Math.exp(-dt / 170);
    if (st.levels !== this.heard) {       // a new picture of the sound, 25 a second
      this.heard = st.levels;
      const v = {h: mean(41, 48), s: Math.min(mean(24, 34), mean(34, 44))};
      for (const k of ["s", "h"]) {
        const o = this.low[k] = Math.min(this.low[k] + .02, v[k], this.prev[k]);
        if (v[k] - o > (k === "s" ? .16 : .12) && v[k] > this.prev[k]
            && this.T - this.at[k] > (k === "s" ? .19 : .1)) {
          this.at[k] = this.T;
          h[k] = lim(.55 + 1.2 * (v[k] - o));
          this.low[k] = v[k];
          this.turn[this.who ^= 1] = h[k];
          if (k === "s" && v.s > .62 && st.kick > .5 && this.T - (this.big || 0) > 1.7) {
            this.big = this.T;
            this.crash = 1;
            this.push[1] += 2.6;
            if (this.full > .6)
              this.struck.c = this.T;
          }
          this.push[k === "s" ? 1 : 0] += k === "s" ? .5 : .35;
          if (this.full > (k === "s" ? .55 : .15))
            this.struck[k][this.who] = this.T;
        }
        this.prev[k] = v[k];
      }
      this.now = {voice: mean(22, 34), low: mean(6, 16), mid: mean(16, 40), all: mean(0, 48)};
    }
    for (const k in this.now)
      this.slow[k] = (this.slow[k] || 0) + (this.now[k] - (this.slow[k] || 0)) * (1 - Math.exp(-dt / 220));
    if (st.section === 3 && this.part !== 3 && st.move === 1) {
      this.crash = 1;
      this.push[1] += 2.6;
      this.big = this.struck.c = this.T;
    }
    this.part = st.section;
    if (h.k > was + .3) {
      this.push[0] += .3;
      if (this.full > .5)
        this.struck.k[this.hand ^= 1] = this.T;
      if (this.full > .7 && h.k > .75)
        this.struck.d = this.T;
    }
    for (const i of [0, 1]) {
      const s = dt / 1000, o = this.swing;
      o[i + 2] = ((o[i + 2] || 0) + this.push[i] * st.move * (i ? 1 : -1) - o[i] * 210 * s) * Math.exp(-s * 3.4);
      o[i] = lim(o[i] + o[i + 2] * s, -.5, .5);
      this.push[i] = 0;
    }      // a cymbal swings on its stand
  }

  moves(st, dt) {                         // one set of movements for everybody; each one adds a little of his own
    const h = this.hit, s = this.slow, gain = st.move, on = gain > 0 && st.section !== 4, b = st.beat,
        calm = st.section === 0 || st.heat < .3,
        much = on ? gain * (calm ? .3 : .55 + .55 * st.heat) * lim((s.all || 0) * 3) : 0,
        wave = (n, o = 0) => Math.sin(PI * b / n + o);
    this.much = (this.much || 0) + (much - (this.much || 0)) * (1 - Math.exp(-dt / 400));
    const e = this.much, bob = Math.abs(Math.sin(PI * b)) * e;
    const long = st.bpm > 150 ? 4 : 2,
        bow = on ? Math.sin(PI * b / long) * (.35 + .65 * lim((s.mid || 0) * 2)) * lim((s.all || 0) * 4) : 0;
    this.bow += (bow - this.bow) * (1 - Math.exp(-dt / 60));
    const beat = 1 - lim(frac(b * 2) * 2.2),
        fast = on ? gain * Math.max(h.h, .55 * beat * lim((s.all || 0) * 3) * (st.section === 0 ? .4 : 1)) : 0,
        k = on ? h.k : 0;
    const full = (st.loud || 0) ** 2.1 * lim((s.all || 0) * 6);
    this.full += (full - this.full) * (1 - Math.exp(-dt / (full > this.full || s.all < .05 ? 350 : 1200)));
    const ago = t => on ? this.T - t : 9, since = {};
    for (const n in this.struck) {
      const t = this.struck[n];
      since[n] = t.map ? t.map(ago) : ago(t);
    }
    this.keys =
        (this.keys || [0, 0]).map((v, i) => v
        + (luck(Math.floor(b * 2) * 3 + i) * 2 - 1 - v) * (on ? 1 - Math.exp(-dt / 90) : 0));
    return {
      beat: b, still: !on, frozen: !gain, gain, full: this.full, big: lim(this.full * 1.25 - .1), since,
          keys: this.keys, bob, dips: [0, .13, -.11].map(o => (1 - Math.abs(Math.sin(PI * (b + o)))) * 3.4 * e),
          dip: (1 - Math.abs(Math.sin(PI * b))) * 3 * e,
          sway: on ? gain * wave(calm ? 4 : 2) * (calm ? 1.7 : .8 + .8 * st.heat) * lim((s.all || 0) * 4) : 0,
      voice: on ? lim((s.voice || 0) * 1.7) : 0,
          wave: on
          ? lim(st.section === 3 || st.section === 1 && st.q > .6 ? .75 + .25 * wave(2) : .25 + .3 * wave(8)) : 0,
          wild: gain === 1 && on && (st.section === 3 || st.heat > .6 && !calm),
          force: lim(.2 + (s.all || 0) * 1.3) * gain,
      strum: on
          ? gain * Math.cos(2 * PI * b * (st.bpm > 135 || calm ? 1 : 2)) * lim((s.mid || 0) * 2.2) * (calm ? .7 : 1)
          : 0,
          pluck: on ? gain * Math.cos(2 * PI * b) * lim((s.low || 0) * 2) : 0,
          swell: on ? lim((s.mid || 0) * 1.6) : 0,
          slide: on
          ? luck(Math.floor(b)) * ease(lim(frac(b) * 3)) + luck(Math.floor(b) - 1) * (1 - ease(lim(frac(b) * 3)))
          : .3,
      tap: on ? [0, 1].map(i => Math.max(0, Math.sin(2 * PI * b + i * PI)) * lim((s.mid || 0) * 2)) : [0, 0],
          hit: on ? {k: h.k, s: h.s * gain, h: h.h * gain} : {k: 0, s: 0, h: 0}, k, fast,
          crash: on ? this.crash * gain : 0, swing: this.swing,
          turn: on
          ? this.turn.map((v, i) => gain * Math.max(v, .4 * lim(1 - frac(b + i * .5) * 3) * lim((s.all || 0) * 3)))
          : [0, 0],
          roll: on ? [k, Math.max(k > .8 ? 0 : k, h.s * .5 * gain)] : [0, 0],
      bow: this.bow, glide: 1 - Math.exp(-dt / 90)
    };
  }

  // the lamps colour the edges; wood, brass and keys keep a little of their own
  tones(col, lit) {
    const t = (own, k, tint = .35) => rgb(mix(INK, mix(own, col, tint), k));
    lit = lim(lit);
    return {col, lit, ink: rgb(INK), rim: t(col, .22 + .6 * lit), dark: rgb(mix([10, 12, 19], col, .05 * lit)),
        tint: t(col, .1 + .32 * lit), neck: rgb(mix([24, 27, 38], col, .12 * lit)), wood: t(WOOD, .3 + .5 * lit, .3),
        copper: t(WOOD, .3 + .55 * lit, .15), gold: t(GOLD, .28 + .62 * lit, .3), pale: t(IVORY, .3 + .6 * lit, .3),
        white: t(IVORY, .5 + .5 * lit, .15), steel: rgb(mix([58, 66, 88], col, .3 * lit)),
        glow: t(col, .2 + .75 * lit), edge: t(col, .3 + .65 * lit)};
  }

  // box: {x: middle, y: floor line, w, h}; look: {a, b: the two lamp colours, lit: 0..1, off}; st: {act, levels: 48
  // bars, kick, beat, bpm, section, q, heat, move, t: seconds}
  draw(g, box, look, st) {
    const dt = lim((st.t - this.last) * 1000, 0, 200) || 0, away = st.t - this.last > 1;
    this.last = st.t;
    this.T += dt / 1000;
    this.hear(st, dt);
    if (st.act) this.want = ACTS[st.act.kind] || st.act.kind === "dj" ? st.act : DJ;
    const key = this.want.kind + "," + this.want.kit, u = Math.min(box.h / 124, box.w / 330),
        W = Math.round(box.w / u / 20) * 20;
    if (!this.set || away) {
      this.set = {key, ...this.want};
      this.up = 1;
    }         // the page has just opened, or the artists were switched off: nothing to change from
    // Another act: the light goes down with the lift that carries the old set, the new set comes up. A change of mind
    // half-way just turns the lift round.
    const same = this.set.key === key;
    this.up = lim(this.up + (same ? dt / 800 : -dt / 700));
    if (!same && this.up <= 0) this.set = {key, ...this.want};
    const s = this.set, k = ease(this.up), lit = look.lit * (.15 + .85 * k);
    if (s.kind !== "dj" && s.W !== W) {
      s.W = W;
      s.plan = s.kind === "orchestra" ? seating(W, u) : seats(s.kind, s.kit, W);
      s.keep = [];
    }
    if (k <= 0) {
      this.mist(g, box, look, 1);
      return;
    }
    g.save();
    if (k < 1) {
      const e = 700 * u;
      g.beginPath();
      g.rect(box.x - e, box.y - 400 * u, 2 * e, 400 * u + 1);
      g.clip();
      if (st.move)
        g.translate(0, (1 - k) * 128 * u);
      else g.globalAlpha = k;
    }
    if (s.kind === "dj") this.dj(g, box, look.off, .15 + .85 * k);
    if (s.kind !== "dj" || s.kit.length) {
      const c = [look.a, look.b, mix(look.a, look.b, .5)].map(q => this.tones(q, lit)), m = this.moves(st, dt);
      g.translate(box.x, box.y);
      g.scale(u, u);
      g.lineCap = g.lineJoin = "round";
      if (s.kind !== "dj") ACTS[s.kind](g, s, c, m, dt);
      else {
        g.translate(-90, 0);
        s.keep = s.keep || [];
        PLAY.vocals(g, c[0], {...m, keep: {}, hair: 1}, 0);
      }          // hip-hop: somebody raps next to the DJ
    }
    g.restore();
    if (k < 1) this.mist(g, box, look, 1 - k);
  }

  mist(g, box, look, much) {              // a low bank of haze hides the hole in the floor
    if (!this.haze) {
      const c = this.haze = document.createElement("canvas");
      c.width = c.height = 64;
      const q = c.getContext("2d", {willReadFrequently: true}), r = q.createRadialGradient(32, 32, 0, 32, 32, 32);
      r.addColorStop(0, "#fffc");
      r.addColorStop(.5, "#fff4");
      r.addColorStop(1, "#fff0");
      q.fillStyle = r;
      q.fillRect(0, 0, 64, 64);
    }
    const u = Math.min(box.h / 124, box.w / 330), e = (this.set.kind === "dj" ? 120 : 260) * u,
        c = mix([120, 130, 155], mix(look.a, look.b, .5), .5);
    const q = this.haze.getContext("2d");
    q.globalCompositeOperation = "source-in";
    q.fillStyle = rgb(c);
    q.fillRect(0, 0, 64, 64);      // it takes the colour of the lamps
    g.save();
    g.globalAlpha = .3 * much;
    for (let i = 0; i < 16; i++) {
      const r = (22 + 20 * luck(i)) * u, x = box.x + ((i + .5) / 8 - 1) * e + 14 * u * Math.sin(this.T * .8 + i * 2),
          y = box.y - (4 + 14 * luck(i + 40)) * u;
      g.drawImage(this.haze, x - r * 2.2, y - r * .7, r * 4.4, r * 1.4);
    }
    g.restore();
  }
}
