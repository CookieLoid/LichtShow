// The pen for everybody on the stage (act.js, orchestra.js): dark shapes with an edge of light, and one person to
// hang an instrument on.
// Everything is measured in units of about a hundredth of a person; (0, 0) is the floor between somebody's feet.
export const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), frac = x => x - Math.floor(x),
    ease = x => x * x * (3 - 2 * x), PI = Math.PI;
export const luck = i => {
  const x = Math.sin(i * 91.7 + 4.1) * 43758.5453;
  return x - Math.floor(x);
};
export const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k)), rgb = c => `rgb(${c})`;
export const INK = [6, 7, 11], WOOD = [150, 84, 40], GOLD = [214, 168, 78], IVORY = [206, 212, 226];
export const make = f => {
  const p = new Path2D();
  f(p);
  return p;
};
export const poly = (p, ...q) => {
  for (let i = 0; i < q.length; i += 2)
    i ? p.lineTo(q[i], q[i + 1]) : p.moveTo(q[i], q[i + 1]);
  p.closePath();
};
export const oval = (p, x, y, a, b = a, r = 0) => {
  p.moveTo(x + a * Math.cos(r), y + a * Math.sin(r));
  p.ellipse(x, y, a, b, r, 0, 7);
};
export const seg = (p, ...q) => {
  for (let i = 0; i < q.length; i += 2)
    i ? p.lineTo(q[i], q[i + 1]) : p.moveTo(q[i], q[i + 1]);
};

export const TORSO = p => {
  p.moveTo(-12.6, -75);
  p.quadraticCurveTo(-13.5, -81, -5, -82.5);
  p.lineTo(-2.8, -84);
  p.lineTo(-2.8, -88);
  p.lineTo(2.8, -88);
  p.lineTo(2.8, -84);
  p.lineTo(5, -82.5);
  p.quadraticCurveTo(13.5, -81, 12.6, -75);
  p.lineTo(9, -44);
  p.lineTo(-9, -44);
  p.closePath();
};
export const HAIR = [p => oval(p, 0, -95.5, 6.8, 6.6), p => {
  p.moveTo(-7, -96);
  p.bezierCurveTo(-8, -105, 8, -105, 7, -96);
  p.bezierCurveTo(9, -88, 9, -82, 7, -77);
  p.lineTo(3, -80);
  p.lineTo(-3, -80);
  p.lineTo(-7, -77);
  p.bezierCurveTo(-9, -82, -9, -88, -7, -96);
}, p => {
  oval(p, 0, -103.5, 3.4, 3);
  oval(p, 0, -95, 6.7, 6.4);
}, p => {
  p.moveTo(-6.4, -97);
  p.bezierCurveTo(-6.6, -108, 6.6, -108, 6.4, -97);
  p.closePath();
  poly(p, -10, -98.4, 10, -98.4, 10.6, -96.8, -10.6, -96.8);
}, () => {}];
export const TOP = HAIR.map(h => make(p => {
  TORSO(p);
  oval(p, 0, -93, 6.1, 7.4);
  h(p);
}));

// --- drawing -----------------------------------------------------------------
// Two parts that overlap read as one shape: first all outlines in the light of the lamps, then all shapes in the dark
// colour on top.
export function ink(g, rim, fill, ...parts) {    // parts: a path to fill, or [path, width] for limbs
  g.lineCap = g.lineJoin = "round";
  g.strokeStyle = rim;
  for (const q of parts) {
    const w = q[1];
    g.lineWidth = (w || 0) + 2;
    g.stroke(w ? q[0] : q);
  }
  g.fillStyle = g.strokeStyle = fill;
  for (const q of parts) if (q[1]) {
    g.lineWidth = q[1];
    g.stroke(q[0]);
  } else g.fill(q);
}

export function limb(p, x, y, X, Y, l, side) {   // shoulder to hand, with an elbow: side says which way it bends
  const dx = X - x, dy = Y - y, n = Math.hypot(dx, dy) || 1, d = Math.min(n, 2 * l - .05),
      a = Math.sqrt(l * l - d * d / 4);
  p.moveTo(x, y);
  p.lineTo(x + dx / n * d / 2 - dy / n * a * side, y + dy / n * d / 2 + dx / n * a * side);
  p.lineTo(x + dx / n * d, y + dy / n * d);
}

export const stick = (g, c, w, ...q) => {
  g.strokeStyle = c;
  g.lineWidth = w;
  g.beginPath();
  seg(g, ...q);
  g.stroke();
};

// One player: legs, torso and head, then what he plays, then the arms over it. o: {hair, dip, lean, sit, L: hand, R:
// hand, play}
export function person(g, c, o) {
  const dip = o.dip || 0, lean = o.lean || 0, low = o.sit ? 17 : dip, legs = new Path2D(), arms = new Path2D();
  if (o.sit) for (const d of [-1, 1]) seg(legs, d * 5, -29, d * 11, -27, d * 11, -2, d * 14, -1.5);
  else if (!o.hide)
    for (const d of [-1, 1]) {
      seg(legs, d * 4.6 + lean * .5, -46 + dip, d * (6.6 + dip * .7) + lean * .3, -25 + dip * .4, d * 8, -3);
      seg(legs, d * 8, -2.4, d * 11.5, -2.2);
    }
  g.save();
  g.translate(lean, low);
  const at = g.getTransform();
  g.restore();
  g.lineCap = g.lineJoin = "round";
  const top = TOP[o.hair || 0], both = (w, s, f) => {
    g.lineWidth = 6.6 + w;
    g.strokeStyle = s;
    g.stroke(legs);
    g.save();
    g.setTransform(at);
    g.lineWidth = w;
    if (w)
      g.stroke(top);
    if (f) {
      g.fillStyle = f;
      g.fill(top);
    }
    g.restore();
  };
  both(2, c.rim);
  both(0, c.ink, c.ink);
  if (o.play) o.play(lean, low);
  if (o.L) {
    limb(arms, -11 + lean, -77 + low, o.L[0], o.L[1], o.arm || 17.5, 1);
    seg(arms, o.L[0], o.L[1], o.L[0] + .1, o.L[1]);
  }
  if (o.R) {
    limb(arms, 11 + lean, -77 + low, o.R[0], o.R[1], o.arm || 17.5, -1);
    seg(arms, o.R[0], o.R[1], o.R[0] + .1, o.R[1]);
  }
  ink(g, c.rim, c.ink, [arms, 4.8]);
}

export const along = (x, y, a, d, off = 0) => [x + Math.cos(a) * d - Math.sin(a) * off,
    y + Math.sin(a) * d + Math.cos(a) * off];
