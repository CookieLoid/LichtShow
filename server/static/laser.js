// The lasers of High: five on the stage and five on the truss. The server decides what they do and sends every picture; this file only
// draws it. The boxes stand in two simple rows; all the depth is in the light, as you see it from the crowd: a fan leaves the stage thin and
// far away, comes towards you just above everyone's heads, grows, and leaves the picture beside, above or below you. It never ends halfway.
// Nor does it ever shine in anyone's eyes: a laser that stands lower than the heads aims up steeply, one that stands higher may shoot flat.
// HEADS: how high the crowd reaches; FIRST: how far away the first of them stand
const SIDE = 5, N = SIDE * 2, HEAD = 13, EYE = .45, FAR = 1.9, NEAR = .16, HEADS = .25, FIRST = .45;
const FLOOR = [1, 2.5, 4, 5.5, 7], TRUSS = [0, 2, 4, 6, 8];        // the place in the row, beside the blinders and strobes
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), TAU = Math.PI * 2;
const make = (w, h) => Object.assign(document.createElement("canvas"),
    {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});

export class Lasers {
  constructor() {
    Object.assign(this,
        {q: [], now: null, was: null, out: 0, v: 0, armed: false, lead: 0, level: 0, c: [120, 255, 160]});
  }

  // the pictures since the previous message; none at all means dark, an empty list that there is nothing new yet
  push(list, n) {
    this.q.push(...list || Array(n).fill(null));
    if (this.q.length > 8)
      this.q.splice(0, this.q.length - 5);
  }

  next() {
    if (this.q.length) {
      this.was = this.now;
      this.now = this.q.shift();
    } else this.was = this.now;             // a picture is late: hold still, do not play the last step again
  }

  step(dt, still) {
    // the housings slide out by motor when High is on, and back in when it is not
    const goal = (this.armed || this.now) && !still ? 1 : 0, a = lim((goal - this.out) * 40 - this.v * 11, -16, 16);
    this.v += a * dt / 1000;
    this.out = lim(this.out + this.v * dt / 1000, 0, 1.02);
    const f = still ? null : this.now;
    this.level = f ? f[0] / 100 : 0;
    this.lead += ((f ? f[1] / 100 * Math.min(1, this.level * 1.5) : 0) - this.lead) * (1 - Math.exp(-dt / 70));
    if (f)
      // the colour they show right now
      this.c = f[5] < 10 && f[3] <= 50 && f[6] > 250 ? [f[10], f[11], f[12]] : [f[7], f[8], f[9]];
  }

  see(X, Y, Z) {
    const e = FAR / (FAR - Z);
    return [this.cx + X * e * this.H, this.eye - (Y - EYE) * e * this.H, e];
  }      // a point in the room, seen from the crowd: x, y and how large things are there

  // r is the radius of a moving head on this stage: a laser is a bit narrower than one of those, never larger
  place(w, top, floor, edge, gap, s, small, r) {
    const H = this.H = floor - top, u = this.u = Math.min(.72 * s, r * .052);
    this.cx = w / 2;
    this.eye = floor - EYE * H;
    this.at = Array.from({length: N}, (_, i) => {
      // the light leaves through the window at the open side of the box
      const up = i < SIDE, x = edge + gap * (up ? FLOOR[i] : TRUSS[i - SIDE]),
          y = up ? floor + (small ? 0 : 6 * s) : top + (small ? 2 : -14.5),
          oy = small ? y : up ? y - 9.5 * u : y + 9.5 * u;
      return {x, y, up, ox: x, oy, X: (x - this.cx) / H, Y: EYE + (this.eye - oy) / H};
    });
  }

  // how steeply a fan leaves the box: d says how far it leans over the crowd, 0 to 1
  aim(i, d, wide) {
    // where it passes you: over your head, or for one that hangs high just over the heads around you
    const {Y} = this.at[i], down = i >= SIDE && Y > .62, off = down ? HEADS - EYE + .1 * d : 1.02 - .98 * d;
    const k = (EYE + off - Y) / FAR, low = Math.atan(down ? (HEADS - Y) / FAR : Math.max((HEADS - Y) / FIRST, -.06));
    // and the lowest any ray may go
    return [wide ? Math.max(Math.atan(k), low + .55 * wide) : Math.max(Math.atan(k), low), low];
  }

  // one picture on its own layer, so the haze can eat into it
  beams(w, h, s, small, mix, smoke) {
    const f = this.now, p = this.was || f;
    if (!f || f[0] < 2) return null;
    const k = small ? 1 : Math.min(1.5, devicePixelRatio || 1) * (this.sharp || 1), W = Math.round(w * k), Hh = Math.round(h * k);
    if (!this.layer || this.layer.width !== W || this.layer.height !== Hh) this.layer = make(W, Hh);
    const g = this.layer.getContext("2d");
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = "source-over";
    g.clearRect(0, 0, W, Hh);
    g.setTransform(k, 0, 0, k, 0, 0);
    g.globalCompositeOperation = "lighter";
    g.lineCap = g.lineJoin = "round";
    // smooth between two pictures, but a real jump stays a jump
    const v = (i, near) => Math.abs(f[i] - p[i]) > near * 10 ? f[i] : p[i] + (f[i] - p[i]) * mix;
    const level = f[0] / 100, lines = f[2], round = f[3] > 50, sheet = f[4] / 100, grad = f[5] / 100,
        turn = ((f[6] - p[6]) / 1000 + 1.5) % 1 - .5,
        flow = Math.abs(turn) > .1 ? f[6] / 1000 : (f[6] / 1000 - turn * (1 - mix) + 1) % 1, A = [f[7], f[8], f[9]], B = [f[10], f[11], f[12]], H = this.H;
    const show = small ? Math.max(3, Math.round(lines * .6)) : lines, bins = grad < .1 ? 1 : 8,
        thick = (small ? .8 : lines > 5 ? 1.15 : 1.8) * (small ? 1 : Math.max(.75, s));
    const tone = t => {
      const m = bins === 1 ? (!round && flow > .25 ? 1 : 0) : lim(.5 + 3 * Math.sin(TAU * (flow + .42 * t * grad)));
      return A.map((c, z) => c + (B[z] - c) * m);
    };
    for (let i = 0; i < N; i++) {
      if (this.at[i].off) continue;
      // on a stage with only a few lasers each of them also takes over the figure of the one below it
      const e = this.few && f[HEAD + 2 * N + i - SIDE] > f[HEAD + 2 * N + i] ? i - SIDE : i;
      const gate = f[HEAD + 2 * N + e] / 100 * level;
      if (gate < .03) continue;
      const {ox, oy, X, Y} = this.at[i], a = v(HEAD + e, 30) / 1000 * 1.3, wide = v(HEAD + N + e, 30) / 1000 * 1.5,
          lean = v(HEAD + 3 * N + e, 30) / 1000, [rise, least] = this.aim(i, lean, round ? wide : 0), rays = [];
      for (let j = 0; j < show; j++) {
        const u = show > 1 ? j / (show - 1) * 2 - 1 : 0, psi = TAU * (j / show + flow),
            th = a + (round ? wide * Math.cos(psi) : wide * u), el = rise + (round ? wide * Math.sin(psi) : 0);
        if (el < least - .001)
          continue;      // the part of a cone that would hit people is masked, as it is in a real show
        // all the way to just beside you, where things are twelve times as large
        const z = Math.cos(th) * Math.cos(el), len = (FAR - NEAR) / Math.max(z, .2);
        let [ex, ey, ee] = this.see(X + Math.sin(th) * len, Y + Math.cos(th) * Math.sin(el) * len, z * len);
        const l = Math.max(1, Math.hypot(ex - ox, ey - oy));
        if (l < w + h) {
          ex = ox + (ex - ox) * (w + h) / l;
          ey = oy + (ey - oy) * (w + h) / l;
        }      // a ray that comes almost straight at you is still in the picture there: it goes on in the same line
        rays.push({j, ex, ey, ee, nx: -(ey - oy) / l, ny: (ex - ox) / l});
      }
      // Light that comes your way looks brighter than light that crosses your view, and it stays bright until it has passed you.
      const ahead = lim(.35 + .75 * lean), reach = Math.max(H * 1.7, 120), power = gate * (.72 + .3 * ahead);
      const shade = (c, k0) => {
        const q = g.createRadialGradient(ox, oy, 0, ox, oy, reach),
            z = x => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${lim(x).toFixed(3)})`;
        q.addColorStop(0, `rgba(${c.map(x => Math.round(x * .35 + 165))},${lim(k0).toFixed(3)})`);
        q.addColorStop(.1, z(k0));
        q.addColorStop(.3, z(k0 * (.62 + .14 * ahead)));
        q.addColorStop(1, z(k0 * (.56 + .24 * ahead)));
        return q;
      };
      // a beam: a straight line, thin where it starts and wider the closer it comes to you
      const strip = (r, m) => {
        const b = thick * m * .36, q = thick * m * .5 * (1 + .5 * (r.ee - 1));
        g.moveTo(ox + r.nx * b, oy + r.ny * b);
        g.lineTo(r.ex + r.nx * q, r.ey + r.ny * q);
        g.lineTo(r.ex - r.nx * q, r.ey - r.ny * q);
        g.lineTo(ox - r.nx * b, oy - r.ny * b);
        g.closePath();
      };
      // a hollow cone: its skin of lit haze, with the rays drawn over it
      if (round) {
        const c = tone(0);
        rays.forEach((r, j) => {
          const o = rays[(j + 1) % rays.length];
          if ((o.j - r.j + show) % show !== 1)
            return;
          g.beginPath();
          g.moveTo(ox, oy);
          g.lineTo(r.ex, r.ey);
          g.lineTo(o.ex, o.ey);
          g.closePath();
          g.fillStyle = shade(c, power * .1);
          g.fill();
        });
      }
      // a thin plane of light, in pieces, each with sharp edges and fine rays that show its depth
      if (sheet > .5) {
        // or one unbroken plane, like the surface of water
        const whole = sheet > .95;
        for (let j = 0; j < rays.length; j += whole ? 2 : 4) {
          const part = rays.slice(j, j + 3), first = !whole || !j, last = !whole || j + 3 >= rays.length;
          if (part.length < 2)
            continue;
          const c = tone((j + 2) / rays.length * 2 - 1);
          g.beginPath();
          g.moveTo(ox, oy);
          part.forEach(r => g.lineTo(r.ex, r.ey));
          g.closePath();
          g.fillStyle = shade(c, power * .34 * sheet);
          g.fill();
          g.beginPath();
          if (first)
            strip(part[0], .9);
          if (last)
            strip(part[part.length - 1], .9);
          g.fillStyle = shade(c.map(q => q * .75 + 60), power * .8);
          g.fill();
          if (!small && part[1] && part.length > 2) {
            g.beginPath();
            strip(part[1], .8);
            g.fillStyle = shade(c, power * .35);
            g.fill();
          }
        }
      } else {
        // the haze between the rays shows that they are one flat fan, lying over the crowd
        if (!round && rays.length > 4) {
          const e = rays[0], z = rays[rays.length - 1];
          g.beginPath();
          g.moveTo(ox, oy);
          for (const r of rays)
            g.lineTo(r.ex, r.ey);
          g.closePath();
          g.fillStyle = shade(tone(0), power * .11);
          if (e !== z)
            g.fill();
        }
        for (let b = 0; b < bins; b++) {
          const from = Math.floor(b * rays.length / bins), to = Math.floor((b + 1) * rays.length / bins);
          if (from === to)
            continue;
          const c = tone((from + to) / rays.length - 1), part = rays.slice(from, to), dim = round ? .55 : 1;
          if (!small) {
            g.beginPath();
            part.forEach(r => strip(r, 4.4));
            g.fillStyle = shade(c, power * .17 * dim);
            g.fill();
          }
          g.beginPath();
          part.forEach(r => strip(r, 1));
          g.fillStyle = shade(c.map(q => q * .84 + 40), power * .95 * dim);
          g.fill();
        }
      }
    }
    if (smoke) smoke(g);
    return this.layer;
  }

  // plain boxes with a window: clearly not the round moving heads
  housings(g, small) {
    if (this.out < .02 || small) return;
    const f = this.now, u = this.u, hw = 12 * u, hh = 14 * u;
    this.at.forEach(({x, y, up, off}, i) => {
      if (off) return;
      const lit = f ? f[HEAD + 2 * N + i] / 100 * this.level : 0;
      g.save();
      g.translate(x, y);
      if (!up) g.scale(1, -1);
      g.beginPath();
      g.rect(-hw * 1.6, -hh * 1.6, hw * 3.2, hh * 1.6 + 1);
      g.clip();
      g.translate(0, (1 - this.out) * hh * 1.2);
      g.strokeStyle = "#4a5268";
      g.lineWidth = 1.6 * u;
      g.beginPath();
      g.moveTo(-hw - 2.4 * u, 0);
      g.lineTo(-hw - 2.4 * u, -hh * .55);
      g.moveTo(hw + 2.4 * u, 0);
      g.lineTo(hw + 2.4 * u, -hh * .55);
      g.stroke();      // the bracket it hangs in
      g.fillStyle = "#3f475d";
      g.beginPath();
      g.roundRect(-hw, -hh, hw * 2, hh, 2 * u);
      g.fill();
      g.fillStyle = "#5c6680";
      g.fillRect(-hw + 1.5 * u, -hh, hw * 2 - 3 * u, 1.2 * u);
      g.fillStyle = "#07080d";
      // the window
      g.fillRect(-hw * .62, -hh + 2.2 * u, hw * 1.24, 4.8 * u);
      if (lit > .03) {
        g.fillStyle = `rgba(${this.c},${lim(.4 + .6 * lit)})`;
        g.fillRect(-hw * .5, -hh + 3.4 * u, hw, 2.4 * u);
      }
      g.strokeStyle = "#2c3347";
      g.lineWidth = .9 * u;
      g.beginPath();
      for (let k = 0; k < 3; k++) {
        g.moveTo(hw * (.3 + k * .2), -hh * .36);
        g.lineTo(hw * (.3 + k * .2), -hh * .12);
      }
      g.stroke();      // cooling
      g.fillStyle = lit > .03 ? "#ff5a4d" : "#57e08a";
      g.beginPath();
      g.arc(-hw * .66, -hh * .24, 1.1 * u, 0, 7);
      g.fill();                           // red while it shines, green when it waits
      g.restore();
    });
  }

  // the glare of the slot: small and coloured, and larger when it looks your way
  sparks(g, s, small) {
    const f = this.now;
    if (!f) return;
    g.save();
    g.globalCompositeOperation = "lighter";
    this.at.forEach(({ox, oy, off}, i) => {
      if (off) return;
      const lit = f[HEAD + 2 * N + i] / 100 * this.level;
      if (lit < .05) return;
      const r = (small ? 4 * s : 11 * Math.max(this.u, .45 * s)) * (.7 + .5 * lit) * (.7 + 1.5 * (f[HEAD + 3 * N + i] / 1000) ** 2),
          q = g.createRadialGradient(ox, oy, 0, ox, oy, r), c = this.c;
      q.addColorStop(0, `rgba(${c.map(v => Math.round(v * .4 + 153))},${.95 * lit})`);
      q.addColorStop(.16, `rgba(${c},${.62 * lit})`);
      q.addColorStop(.5, `rgba(${c},${.16 * lit})`);
      q.addColorStop(1, `rgba(${c},0)`);
      g.fillStyle = q;
      g.beginPath();
      g.arc(ox, oy, r, 0, 7);
      g.fill();
    });
    g.restore();
  }
}
