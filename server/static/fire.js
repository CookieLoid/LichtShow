// Fireworks behind the festival stage: when a big drop lets go, shells climb up on the beat and burst in the sky
// above and beside it. Every spark follows from
// the time since its shell went up, so nothing has to be remembered but the shells themselves.
const TAU = Math.PI * 2, DROP = 3, SILENT = 4, GOLD = [255, 196, 104], WHITE = [255, 244, 224];
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), luck = i => {
  const v = Math.sin(i * 91.7 + 4.1) * 43758.5453;
  return v - Math.floor(v);
};
const ink = (c, a) => `rgba(${c.map(Math.round)},${lim(a).toFixed(3)})`, RISE = .62,
    KINDS = ["ball", "willow", "ring", "ball", "palm"];

export class Fireworks {
  constructor() {
    Object.assign(this, {shells: [], t: 0, n: 0, next: 0, left: 0, on: false});
  }

  step(dt, e, move) {
    const s = Math.min(dt, 50) / 1000, drop = e.part === DROP;
    this.t += s;
    this.shells = this.shells.filter(q => this.t - q.t < RISE + 2.6);
    if (!drop) {
      this.left = 0;
      this.on = false;
      if (e.part === SILENT)
        for (const q of this.shells)
          q.k *= Math.exp(-s * 7);
      return;
    }              // a silence is dark at once
    if (!this.on && e.since < 1.5 && e.big && e.heat > .6 && move === 1) {
      this.on = true;
      this.left = 18;
      this.next = this.t;
    }
    const beat = 60 / Math.max(60, e.tempo || 120);
    // the first salvo is a wide one, after that by turns left and right
    if (this.left > 0 && this.t >= this.next) {
      const first = this.left === 18, many = first ? 4 : 1 + (this.left % 3 === 0);
      for (let i = 0; i < many; i++)
        this.shell(e,
            first ? [-.43, .43, -.27, .27][i] : (this.left % 2 ? -1 : 1) * (.2 + .26 * luck(this.n * 3 + i)));
      this.left--;
      this.next = this.t + beat * (first ? 2 : 1 + (this.left % 3 === 0));
    }
  }

  shell(e, u) {
    const i = ++this.n, kind = KINDS[i % KINDS.length], c = e.col[i % e.col.length];
    this.shells.push({i, u, t: this.t, y: .07 + .15 * luck(i + 9) * (Math.abs(u) > .3 ? 1.3 : .35),
        r: .17 + .08 * luck(i + 5), kind, k: 1, a: kind === "willow" || kind === "palm" ? GOLD : [...c],
        b: i % 3 ? WHITE : [...c]});
  }

  draw(g, G, heart) {
    if (!this.shells.length)
      return;
    const H = G.H;
    g.save();
    g.globalCompositeOperation = "lighter";
    g.lineCap = "round";
    for (const q of this.shells) {
      const t = this.t - q.t, X = heart.x + q.u * G.W * 1.02, Y = q.y * H, base = G.H * .62;
      if (t < RISE) {                       // the climb: a spark that slows down, with a short tail
        const at = v => base + (Y - base) * (1 - (1 - lim(v / RISE)) ** 2),
            f = g.createLinearGradient(0, at(t - .16), 0, at(t));
        f.addColorStop(0, ink(GOLD, 0));
        f.addColorStop(1, ink(WHITE, .85 * q.k));
        g.strokeStyle = f;
        g.lineWidth = H * .0035;
        g.beginPath();
        g.moveTo(X + H * .004, at(t - .16));
        g.lineTo(X, at(t));
        g.stroke();
        continue;
      }
      const v = t - RISE, long = q.kind === "willow" ? 2.5 : q.kind === "palm" ? 2 : 1.5,
          fade = lim(1 - v / long) ** 1.5 * q.k;
      if (fade < .01)
        continue;
      const flash = Math.exp(-v * 9) * q.k, R = q.r * H;
      if (flash > .03) {
        const f = g.createRadialGradient(X, Y, 0, X, Y, R * 1.7);
        f.addColorStop(0, ink(WHITE, .55 * flash));
        f.addColorStop(.3, ink(q.a, .22 * flash));
        f.addColorStop(1, ink(q.a, 0));
        g.fillStyle = f;
        g.fillRect(X - R * 1.7, Y - R * 1.7, R * 3.4, R * 3.4);
      }
      const m = {ball: 120, willow: 90, ring: 56, palm: 17}[q.kind], drag = q.kind === "willow" ? 2.1 : 3.4,
          tail = q.kind === "willow" ? .3 : q.kind === "palm" ? .34 : .17,
          fall = H * (q.kind === "willow" ? .075 : .05);
      const out = v => (1 - Math.exp(-drag * Math.max(0, v))), sets = [new Path2D(), new Path2D()],
          tilt = luck(q.i) * 1.2 + .3;
      for (let j = 0; j < m; j++) {
        if (v > .7 && luck(q.i * 7 + j) < (v - .7) / long * .9) continue;       // they do not all go out together
        const a = q.kind === "ball" || q.kind === "willow" ? TAU * luck(q.i + j * 1.7) : TAU * j / m + q.i,
            z = q.kind === "ball" || q.kind === "willow" ? Math.sqrt(1 - (2 * luck(q.i * 3 + j) - 1) ** 2)
            : .9 + .1 * luck(j),
            dx = Math.cos(a) * z, dy = Math.sin(a) * z * (q.kind === "ring" ? .35 + .3 * tilt : 1);
        const p = v => [X + dx * R * out(v), Y + dy * R * out(v) + fall * Math.max(0, v) ** 2],
            [x0, y0] = p(v - tail), [x1, y1] = p(v), s = sets[j % 3 ? 0 : 1];
        s.moveTo(x0, y0);
        s.lineTo(x1, y1);
      }
      const w = H * (q.kind === "palm" ? .0046 : .003), hot = Math.exp(-v * 4);
      g.lineWidth = w * 2.6;
      g.strokeStyle = ink(q.a, .16 * fade);
      g.stroke(sets[0]);
      g.stroke(sets[1]);
      g.lineWidth = w;
      g.strokeStyle = ink(q.a.map((c, i) => c + (WHITE[i] - c) * hot), .95 * fade);
      g.stroke(sets[0]);
      g.strokeStyle = ink(q.b, .9 * fade);
      g.stroke(sets[1]);
    }
    g.restore();
  }
}
