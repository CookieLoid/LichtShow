// The light stage and the spectrum. Eight spots and the LED wall show what the real lamps get, 50 pictures a second. With fewer than eight
// lamps some spots share one; with more, every lamp still lights up its part of the wall.
import {Scene} from "./scene.js";
import {Lasers} from "./laser.js";
import {Masses} from "./masses.js";
import {STYLES, styleOf} from "./style.js";
import {Podium} from "./podium.js";
import {design} from "./stages.js";
import {Blaze, SWAP, END} from "./blaze.js";
import {Rig, reach} from "./rig.js";

const calmMotion = matchMedia("(prefers-reduced-motion: reduce)");
// What stands on the stage: the switches under Look. They only change the picture; the light itself is always drawn. Focus mode has its own
// quiet stage. A device that asks for less motion never gets more than Gentle, unless somebody chooses Full on that very device.
const EMPTY = {crowd: false, performers: false, lasers: false, wall: false, smoke: false, decor: false,
    moving: false},
    own = () => {
  try {
    return localStorage.getItem("motion") === "full";
  } catch {
    return false;
  }
};
export let view = {crowd: true, performers: true, lasers: true, wall: true, smoke: true, decor: true, moving: true,
    motion: "full", set: "club"};
let dressed = JSON.stringify(view), clock = {age: 0, at: 0};
export const ages = age => {
  clock = {age, at: performance.now()};
};           // how long the show has been going, in seconds: a stage can have something in store

export function dress(s) {
  view = s.focus ? {...EMPTY, wall: true, motion: "still", focus: true, set: (s.stage || view).set}
      : {...view, focus: false, ...s.stage};
  if (calmMotion.matches && view.motion === "full" && !own()) view.motion = "gentle";
  const D = design(view.set, !!s.debug);
  dressed = JSON.stringify([view, D && D.rev]);
  view.design = D;      // which stage: the club that is built in here, or one made of parts
}

// A browser without its graphics card (switched off, or crashed) draws every picture with the processor. Then the big stage gets fewer pixels instead of
// falling behind: one notch down after a second of slow pictures, and one up again when there is plenty of time left.
const NOTCH = [1, .7, .5, .36], pace = {i: 0, slow: 0, fast: 0, tries: 0};

export const sharp = () => Math.min(devicePixelRatio || 1, 2) * NOTCH[pace.i];

export function keepUp(dt) {
  if (dt > 600) return;                   // a page that was hidden says nothing
  pace.slow = Math.max(0, pace.slow + (dt > 34 ? dt : -2 * dt));
  pace.fast = dt < 20 ? pace.fast + dt : 0;
  if (pace.slow > 1000 && pace.i < NOTCH.length - 1) {
    pace.i++;
    pace.slow = pace.fast = 0;
  } else if (pace.i && pace.fast > 8000 * 2 ** pace.tries) {
    pace.i--;
    pace.tries++;                         // each time it waits longer, so it never keeps going back and forth
    pace.slow = pace.fast = 0;
  }
}

export function fit(c, k = Math.min(devicePixelRatio || 1, 2)) {     // sharp on every screen; returns [context, width, height]
  const w = c.clientWidth, h = c.clientHeight, W = Math.round(w * k),
      H = Math.round(h * k);
  if (c.width !== W || c.height !== H) {
    c.width = W;
    c.height = H;
  }
  const g = c.getContext("2d");
  g.setTransform(k, 0, 0, k, 0, 0);
  g.clearRect(0, 0, w, h);
  return [g, w, h];
}

const make = (w, h) => Object.assign(document.createElement("canvas"),
    {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});
const SPOTS = 8;

export class Stage {
  // own: its own view, for a picture that does not follow the settings
  constructor(canvas, small = false, own = null) {
    Object.assign(this,
        {c: canvas, small, own, podium: null, q: [], cur: [], soft: [], acc: 0, last: performance.now(), on: [],
        set: new Scene(), lasers: new Lasers(), masses: new Masses(), rig: new Rig(), heads: [], to: undefined, from: null, toT: 0,
        meet: 0, zoom: 1});
  }

  // two pictures per message, 20 ms apart; mv: where the moving heads point, null when they hang still
  push(frames, fx, bars, lz, mv) {
    if (mv !== undefined)
      (frames[frames.length - 1] || {}).mv = mv;
    this.q.push(...frames);
    this.lasers.push(lz, frames.length);
    if (this.q.length > 8) {
      const mv = this.q.reduce((o, f) => f.mv || o, null);
      this.q.splice(0, this.q.length - 5);
      if (mv)
        this.q[this.q.length - 1].mv = mv;
    }
    this.set.hear(fx, bars);
  }

  // something came on or went off the stage: the old picture fades into the new one
  draw(now, kick = 0, off = false) {
    if (!this.own && this.look !== dressed) {
      const {width, height} = this.c;
      this.ghost = this.look && now - this.last < 500 && width && height ? make(width, height) : null;
      this.look = dressed;
      this.ghostT = now;
      if (this.ghost) this.ghost.getContext("2d").drawImage(this.c, 0, 0);
    }
    this.render(now, kick, off);
    const k = this.ghost ? 1 - (now - this.ghostT) / 400 : 0;
    if (k <= 0) {
      this.ghost = null;
      return;
    }
    const g = this.c.getContext("2d");
    g.save();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = k * k * (3 - 2 * k);
    g.drawImage(this.ghost, 0, 0, this.c.width, this.c.height);
    g.restore();
  }

  // Has the hour of this stage come? Then it burns (see blaze.js), and the stage that comes after it takes its place. Without decor or movement it just changes.
  fate(V, now) {
    const after = V.design && V.design.after;
    this.fire = -1;
    if (!after || this.small || V.focus || !V.decor || !(this.own || clock.at)) {
      this.blaze = null;
      return V;
    }
    const age = this.own ? this.own.age || 0 : clock.age + Math.min(1, (now - clock.at) / 1000),
        t = age - after.hours * 3600, last = this.fireT ?? t;
    this.fireT = t < last && last - t < 3 ? last : t;
    if (this.fireT <= 0 || this.fireT >= END || V.motion !== "full") this.blaze = null; else this.fire = this.fireT;
    return this.fireT >= SWAP ? {...V, design: after.stage}
        : this.fire > 0 ? {...V, performers: V.performers && this.fire < 5} : V;
  }

  // without a wall or a crowd the light itself takes the room: wider beams, a brighter curtain, a lower floor
  render(now, kick, off) {
    const V = this.fate(this.own || view, now), still = V.motion === "still", easy = V.motion === "gentle",
        move = still ? 0 : easy ? .4 : 1, hang = off || still || !V.moving, laser = V.lasers && !still;
    const past = now - this.last, dt = Math.max(0, Math.min(200, past));
    this.last = now;
    // a little faster or slower, so there are always a few pictures waiting: a late message then goes unnoticed
    this.acc += dt * Math.min(1.2, Math.max(.85, 1 + .06 * (this.q.length - 2.5)));
    while (this.acc >= 20) {
      this.acc -= 20;
      if (this.q.length) {
        this.cur = this.q.shift();
        this.lasers.next();
        if (this.cur.mv !== undefined) {
          this.from = this.to;
          this.to = this.cur.mv;
          this.toT = 0;
        }
      }
    }
    const n = this.cur.length;
    if (!n || !this.c.clientWidth) return;
    if (still || easy) {                  // whoever asks for less motion sees the same light without flashes
      const f = 1 - Math.exp(-dt / (still || calmMotion.matches ? 300 : 90));
      this.soft = this.cur.map((p, i) => p.map((v, j) => {
        const o = (this.soft[i] || p)[j];
        return o + (v - o) * f;
      }));
    } else this.soft = this.cur;
    const e = this.set, kind = this.small ? "club" : styleOf(V.design), look = STYLES[kind];
    e.view = V;
    e.pics = look.pics;
    e.step(dt, this.soft, kick * move, still, move);
    if (!this.small) keepUp(past);
    const [g, w, h] = fit(this.c, sharp()), small = this.small,
        P = !small && V.design ? (this.podium ||= new Podium()).lay(V.design, w, h, V, g.getTransform().a || 1)
        : null;
    const C = P ? P.spots.length : SPOTS, top = small ? 15 : Math.max(26, h * .1),
        back = P ? P.back : h * (small ? .7 : V.crowd ? .63 : .74),
        floor = P ? P.floor : h * (small ? .86 : V.crowd ? .76 : .89),
        edge = small ? 0 : V.decor ? Math.max(w * .1, 80 * Math.min(1.35, h / 400, w / 560)) : w * .03,
        gap = P ? P.G.W / Math.max(8, C) : (w - 2 * edge) / SPOTS,
        rx = Math.min(gap * .56, small ? 60 : 110) * (V.wall ? 1 : 1.3) * (look.beam || 1),
        s = Math.min(1.35, h / 400, w / 560);

    const hall = g.createLinearGradient(0, 0, 0, back);
    hall.addColorStop(0, "#07080d");
    hall.addColorStop(1, "#10131d");
    g.fillStyle = hall;
    g.fillRect(0, 0, w, back);
    const ground = g.createLinearGradient(0, back, 0, h);
    ground.addColorStop(0, "#161926");
    ground.addColorStop(.5, "#0c0e15");
    ground.addColorStop(1, "#05060a");
    g.fillStyle = ground;
    g.fillRect(0, back, w, h - back);
    // each spot takes its light from the lamp at its place
    const L = P ? P.share(this.soft, this.on) : Array.from({length: SPOTS}, (_, k) => {
      const i = Math.round(k * (n - 1) / (SPOTS - 1)), p = this.soft[i], v = Math.max(...p) / 255;
      return {v: Math.pow(v, .72), rgb: v > .003 ? p.map(x => Math.round(x / v)).join() : "0,0,0",
          dark: this.on[i] === false};
    });
    const fire = P && this.fire > 0
        ? this.blaze && (this.blaze.P === P && this.blaze.size === [w, h, P.floor].join() || this.fire >= SWAP)
        ? this.blaze : this.blaze = new Blaze(P)
        : null,
        gone = i => fire && this.fire < SWAP && fire.gone(P.spots[i].X, P.spots[i].Y, this.fire);
    if (fire) for (let i = 0; i < C; i++) if (gone(i)) L[i].v = 0;
    const X = i => P ? P.spots[i].X : edge + gap * (i + .5), size = small ? 4.4 : Math.min(13.5 * s, gap * .22),
        R = i => P ? P.spots[i].H * .36 : size, deep = i => P ? P.spots[i].Y + R(i) * 1.42 : top + size * 1.42,
        cx = P ? P.box.x : w / 2;
    // Every head hangs in its yoke and turns round two axes: the yoke pans, the head tilts from straight down to far over the crowd. The server decides
    // where they point, 25 times a second and never faster than real motors; here they glide from one message to the next. More or fewer heads than the
    // server knows share its eight, just like the lamps.
    const step = Math.min(dt, 50) / 1000, go = hang ? null : this.to, M = go ? (go.length - 2) / 2 : 1;
    this.toT += dt;
    const glide = (was, from, to, max) => was
        + Math.min(max * step, Math.max(-max * step, from + (to - from) * Math.min(1, this.toT / 40) - was)),
        most = go ? 240 : 45;
    this.meet = glide(this.meet, this.from ? this.from[1] / 100 : 0, go && !easy ? go[1] / 100 : 0, 2);
    this.zoom = glide(this.zoom, this.from ? this.from[0] / 100 : 1, go ? go[0] / 100 : 1, 2);
    // the heads that stand and shine up
    const roof = P ? P.spots.map((p, i) => Math.abs(p.R) > 1.6 ? i : -1).filter(i => i >= 0) : [];
    const dj = P ? P.box : {x: w / 2, y: floor - 6 * s, w: w - 160 * s};
    for (let i = 0; i < C; i++) {
      // on its side against a mast, or upside down: the whole lamp turns along
      const hr = R(i), lean = P ? P.spots[i].R : 0, up = Math.abs(lean) > 1.6,
          tip = up ? lean - Math.sign(lean) * Math.PI : lean, arm = hr * 1.42;
      const px = X(i) + (up ? 1 : -1) * Math.sin(tip) * arm,
          py = (P ? P.spots[i].Y : top) + (up ? -1 : 1) * Math.cos(tip) * arm, H = Math.max(20, floor - py),
          eye = floor - .4 * H;
      const o = this.heads[i] || (this.heads[i] = {pan: 0, tilt: 12, z: 1}), u = C > 1 ? (i + .5) / C * 2 - 1 : 0,
          m = go ? Math.round(C > 1 ? i * (M - 1) / (C - 1) : (M - 1) / 2) : 0;
      const at = (F, k) => F[2 + 2 * m + k] / 10, idle = hang || go === null;
      let pan = go ? at(go, 0) : u * 14,
          tilt = go ? at(go, 1) : idle ? 8 : 32 + 9 * Math.sin(e.sway * Math.PI / 16 + i * .7),
          p0 = go && this.from ? at(this.from, 0) : pan, t0 = go && this.from ? at(this.from, 1) : tilt;
      if (easy && go) {
        pan *= .4;
        p0 *= .4;
        tilt = 34 + (tilt - 34) * .4;
        t0 = 34 + (t0 - 34) * .4;
      }                                // Gentle: the same figure, small and slow
      o.pan = glide(o.pan, p0, pan, most);
      o.tilt = glide(o.tilt, t0, tilt, most);
      o.z = this.zoom;
      o.p = o.pan * Math.PI / 180;
      // in a build-up they all find the DJ, however wide the stage is
      const T = o.tilt * Math.PI / 180, v = (m + .5) / M * 2 - 1, find = !up && py < dj.y - h * .12,
          wide = this.meet > .01 && find ? 1 + ((cx - X(i)) / H / (-1.1 * v || 1) - 1) * this.meet : 1;
      let x = Math.sin(o.p) * Math.sin(T) * wide, y = Math.cos(T), z = Math.cos(o.p) * Math.sin(T);
      const l = Math.hypot(x, y, z);
      x /= l;
      y /= l;
      z /= l;
      if (lean && !up) {
        const q = -lean * (1 - this.meet), s = Math.sin(q), c = Math.cos(q);
        [x, y] = [x * c + y * s, y * c - x * s];
      }
      // where the light goes, seen from the crowd: from the lens to the spot where it lands
      const far = Math.min((1 + .14 * Math.min(1, z * 3)) / Math.max(y, .05), z > .02 ? 1.95 / z : 9,
          Math.abs(x) > .5 ? 2.2 / Math.abs(x) : 9),
          k = 2.4 / (2.4 - z * far), X0 = (px - cx) / H;
      if (!up) o.over = 0;
      Object.assign(o,
          {dx: x, dy: y, dz: z, px, py, tip, lx: px + x * hr, ly: py + y * hr, ex: cx + (X0 + x * far) * k * H,
          ey: eye - (1 - y * far - .4) * k * H, k, out: Math.min(1, Math.max(0, z * far - .12) / .4), up});
      // together they end at the feet of the DJ, side by side: never in one bright circle in the middle of the crowd
      if (find && this.meet > .001) {
        const m = this.meet;
        o.ex += (dj.x + u * dj.w * .3 - o.ex) * m;
        o.ey += (dj.y - o.ey) * m;
        o.k += (1 - o.k) * m;
        o.out *= 1 - m;
      }
      if (!up) continue;                  // a spot that stands on the ground throws its light into the air
      const A = Math.atan2(Math.sin(lean), -Math.cos(lean)) + Math.atan2(x, y) * 1.15,
          len = h * (1.02 - .35 * Math.abs(Math.asin(z))), Y = py;
      const slow = e.heat < .5 || move < 1 || e.part === 0,
          goal = hang || !look.over ? 0 : P.style.over(e, roof.indexOf(i), roof.length, move) ?? o.goal ?? 0,
          acc = slow ? .35 : 5, d = goal - (o.over || 0);
      o.goal = goal;       // the same motors: they start slowly, have a top speed and brake in time
      const want = Math.sign(d) * Math.min(slow ? .3 : 1.25, Math.sqrt(1.6 * acc * Math.abs(d)));
      o.ov = (o.ov || 0) + Math.min(acc * step, Math.max(-acc * step, want - (o.ov || 0)));
      o.over = Math.min(1, Math.max(0, (o.over || 0) + o.ov * step));
      // on its way from the sky to the crowd, or there: a real turn towards whoever is watching
      if (o.over > .002) {
        const f = o.over, B = (60 + (o.tilt - 38) * .45) * Math.PI / 180, W = o.p * .55 * (1 - this.meet) + u * .3;
        let a = Math.sin(A) * (1 - f) + Math.sin(W) * Math.sin(B) * f, b = -Math.cos(A) * (1 - f) + Math.cos(B) * f,
            c = Math.cos(W) * Math.sin(B) * f;
        const l = Math.hypot(a, b, c);
        a /= l;
        b /= l;
        c /= l;
        const high = Math.max(20, floor - Y), eye2 = floor - .4 * high,
            r = Math.min(len / high * (1 + 2 * f), b > .02 ? 1.5 / b : 9, c > .02 ? 2.02 / c : 9),
            k = 2.4 / (2.4 - c * r);
        Object.assign(o,
            {dx: a, dy: -b, dz: Math.max(.25, c),
            lx: px + a * hr, ly: Y + b * hr, ex: cx + ((px - cx) / high + a * r) * k * high,
            ey: eye2 - (.6 - b * r) * k * high, k: Math.min(2, Math.max(k, 1.25 * (1 - f))), out: 1});
        continue;
      }
      Object.assign(o,
          {dx: Math.sin(A), dy: Math.max(.1, Math.cos(A)), dz: .25, lx: px + Math.sin(A) * hr,
          ly: Y - Math.cos(A) * hr, ex: px + Math.sin(A) * len, ey: Y - Math.cos(A) * len, k: 1.25, out: 1});
    }
    for (let i = 0; i < C; i++) this.face(this.heads[i], R(i));
    const F = i => this.heads[i].ex;
    const rig = small || V.focus || !V.decor || P && this.fire > 0 ? null : this.rig;
    if (rig) {
      if (P)
        rig.of(P);
      else rig.inClub(w, h, top, back, floor, edge, gap, s, sharp());
      rig.step(dt, e, move, hang, !off);
    }
    const la = this.lasers;
    la.step(dt, !laser);
    la.sharp = small ? 1 : NOTCH[pace.i];
    const sizes = P ? P.spots.map((_, i) => R(i)).sort((a, b) => a - b) : [];
    la.place(w, top, floor, edge, gap, s, small, sizes.length ? sizes[sizes.length >> 1] : size);
    if (P) {
      P.beams(la, s, V.crowd);
      P.lz = laser ? la : null;
      P.lamps = L;
      P.step(dt, e, this.soft, hang && !still ? .4 : move);
      g.fillStyle = "#05060a";
      g.fillRect(0, 0, w, h);
      if (P.wall)
        e.wall(g, w, 0, 0, s, false, P.wall);
      P.draw(g, e, false);
      if (fire && this.fire < SWAP)
        fire.under(g, this.fire);
    } else e.decor(g, w, top - (small ? 10 : 16), back,
        L.map((q, i) => ({...q, v: Math.min(1, q.v * (1 - .75 * this.heads[i].out) * (V.wall ? 1 : 1.7))})), F,
        gap * (V.wall ? 1 : 1.6), !small && V.decor);
    if (!P && !small) this.room(g, w, h, edge, back);
    if (V.wall && !P) e.wall(g, w, top + (small ? 5 : 15 * s), back - (small ? 2 : 4 * s), s, small);
    if (V.focus) {
      g.fillStyle = "rgba(5,6,10,.42)";
      g.fillRect(0, 0, w, P ? floor : back);
    }
    if (la.lead > .02) {
      g.fillStyle = `rgba(4,5,9,${.72 * la.lead})`;
      g.fillRect(0, 0, w, P ? floor : back);
    }       // the lasers lead: the rest of the stage goes dark
    if (!P) {
      g.save();
      g.globalAlpha = .3;
      g.beginPath();
      g.rect(0, back, w, floor - back);
      g.clip();         // mirrored in the shiny floor
      g.translate(0, back * 2);
      g.scale(1, -1);
      g.drawImage(e.wash, 0, back - (floor - back) * 1.6, w, (floor - back) * 1.6);
      if (V.wall)
        g.globalAlpha = V.focus ? .12 : .22,
            g.drawImage(e.led, e.wx, back - (floor - back) * 1.9, e.ww, (floor - back) * 1.9);
      g.restore();
      if (!small && V.decor) e.speakers(g, w, floor, s, top);
    }
    if (rig) {
      rig.bodies(g);
      rig.draw(g, false, .72 * la.lead);
    }
    const bw = Math.ceil(w / 2), bh = Math.ceil(h / 2);
    if (!this.layer || this.layer.width !== bw || this.layer.height !== bh) this.layer = make(bw, bh);
    const b = this.layer.getContext("2d");
    b.setTransform(1, 0, 0, 1, 0, 0);
    b.globalCompositeOperation = "source-over";
    b.clearRect(0, 0, bw, bh);
    b.setTransform(.5, 0, 0, .5, 0, 0);
    b.globalCompositeOperation = "lighter";
    L.forEach(({v, rgb}, i) => {
      if (v < .01) return;
      // thin cones on top of each other give a soft edge
      const {lx, ly, z, out, up, over, ...o} = this.heads[i], hr = R(i),
          // what lands on the stage ends there, all the rest goes on to the edge of the picture
          t = 1 + (reach(lx, ly, o.ex, o.ey, w, h) - 1) * (up ? 1 : out), ex = lx + (o.ex - lx) * t,
          ey = ly + (o.ey - ly) * t, k = o.k * t,
          l = Math.max(1, Math.hypot(ex - lx, ey - ly)), ux = -(ey - ly) / l, uy = (ex - lx) / l, flat = 1 - out,
          a = .13 * v * (1 - .3 * out) * (look.soft || 1) * (1 + .7 * (over || 0));
      const beam = b.createLinearGradient(lx, ly, ex, ey);
      beam.addColorStop(0, `rgba(${rgb},${a * 1.9})`);
      beam.addColorStop(.45 / t, `rgba(${rgb},${a * .85})`);
      if (over)
        beam.addColorStop(.75 / t, `rgba(${rgb},${a * (.38 + .3 * over)})`);
      // over the crowd it goes on until it leaves the picture
      beam.addColorStop(1, `rgba(${rgb},${up ? a * (.2 + .35 * (over || 0)) : a * (.22 + .22 * out)})`);
      b.fillStyle = beam;
      for (let j = 1; j < 9; j++) {
        const half = rx * .95 * z * k * j / 8, m = hr * .5 * j / 8,
            hx = half * (ux * out + (ux < 0 ? -1 : 1) * flat), hy = half * uy * out;
        b.beginPath();
        b.moveTo(lx - ux * m, ly - uy * m);
        b.lineTo(lx + ux * m, ly + uy * m);
        b.lineTo(ex + hx, ey + hy);
        b.lineTo(ex - hx, ey - hy);
        b.fill();
      }
    });
    if (rig) rig.beams(b, cx, floor, w, h);
    if (V.smoke) e.smoke(b, w, h);
    g.globalCompositeOperation = "lighter";
    // the pools of light on the floor
    L.forEach(({v, rgb}, i) => {
      const {ex, ey, k, z, out, up} = this.heads[i], a = v * (1 - .8 * out);
      if (up || v < .01 || ey > h + 20) return;
      g.save();
      g.translate(ex, ey - (small ? 1 : 4) * (1 - out));
      g.scale(z * k, .2 * k);
      const pool = g.createRadialGradient(0, 0, 0, 0, 0, rx * 1.4);
      pool.addColorStop(0, `rgba(${rgb},${.85 * a})`);
      pool.addColorStop(.45, `rgba(${rgb},${.36 * a})`);
      pool.addColorStop(1, `rgba(${rgb},0)`);
      g.fillStyle = pool;
      g.beginPath();
      g.arc(0, 0, rx * 1.4, 0, 7);
      g.fill();
      g.restore();
    });
    g.globalCompositeOperation = "source-over";
    if (!small && V.performers)
      // x: the middle, y: the floor they stand on
      e.performers(g, P ? P.box : {x: w / 2, y: floor - 6 * s, w: w - 160 * s, h: 148 * s}, off);
    // the beams behind the edge of the stage; what goes over the crowd comes later
    const low = small ? h : floor + 6 * s, half = Math.round(low / 2);
    g.globalCompositeOperation = "lighter";
    g.drawImage(this.layer, 0, 0, bw, half, 0, 0, bw * 2, half * 2);
    g.globalCompositeOperation = "source-over";

    if (!small && (!P || P.lip)) {        // the edge of the stage, with a strip of light
      const lip = g.createLinearGradient(0, floor, 0, floor + 24 * s);
      lip.addColorStop(0, "#171b28");
      lip.addColorStop(1, "#06070b");
      g.fillStyle = lip;
      g.fillRect(0, floor + 6 * s, w, h - floor);
      const c = e.col[0], d = e.col[1], strip = g.createLinearGradient(0, 0, w, 0),
          a = off ? .12 : .35 + .6 * e.light;
      strip.addColorStop(0, `rgba(${c.map(Math.round)},${a})`);
      strip.addColorStop(1, `rgba(${d.map(Math.round)},${a})`);
      g.fillStyle = strip;
      g.fillRect(0, floor + 6 * s, w, 2.4 * s);
    }
    if (P)
      P.draw(g, e, true, Math.max(V.focus ? .42 : 0, .72 * la.lead));
    if (P && rig)
      rig.draw(g, true, .72 * la.lead);
    const y = top - (small ? 9 : 15), q = small ? 5 : 9;                                             // the truss
    if (!P) {
      g.strokeStyle = "#3b4256";
      g.lineWidth = small ? 1 : 1.5;
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(w, y);
      g.moveTo(0, y - q);
      g.lineTo(w, y - q);
      for (let x = 0; x < w; x += q * 2) {
        g.moveTo(x, y);
        g.lineTo(x + q, y - q);
        g.lineTo(x + q * 2, y);
      }
      g.stroke();
    }
    L.forEach(({v, rgb, dark}, i) => {
      if (gone(i))
        return;
      const o = this.heads[i], hr = R(i), Y = P ? P.spots[i].Y : y;
      if (!o.up && !o.tip)
        return this.head(g, X(i), Y, deep(i), hr, o.at, v, rgb, dark, small);
      g.save();
      g.translate(X(i), Y);
      g.rotate(o.tip);
      if (o.up)
        g.scale(1, -1);
      g.translate(-X(i), -Y);
      this.head(g, X(i), Y, Y + hr * 1.42, hr, o.at, v, rgb, dark, small);
      g.restore();
    });
    if (V.lasers && !fire) la.housings(g, small);
    const beams = laser && la.beams(w, h, s, small, Math.min(1, this.acc / 20), small || !V.smoke ? null : q => {
      q.globalAlpha = 1;
      e.smoke(q, w, h, 137, .55);
    });
    if (beams) {
      g.globalCompositeOperation = "lighter";
      g.fillStyle = `rgba(${la.c},${.05 * la.level})`;
      g.fillRect(0, 0, w, h);                       // the haze takes on their colour
      const c = beams.height * low / h;
      g.drawImage(beams, 0, 0, beams.width, c, 0, 0, w, low);
      g.globalCompositeOperation = "source-over";
      la.sparks(g, s, small);
    }
    if (small) return;
    // a white flash lights up the whole hall
    const white = move < 1 ? 0
        : this.soft.reduce((m, p) => m + (Math.min(...p) > 90 ? Math.min(...p) / 255 : 0), 0) / n;
    if (white > .02) {
      g.fillStyle = `rgba(225,232,255,${Math.min(.2, white * .32)})`;
      g.fillRect(0, 0, w, h);
    }
    if (rig) rig.hall(g, w, h);
    if (V.smoke && !look.quiet) e.jets(g, w, floor + 6 * s, s);
    if (V.decor && !look.quiet && look.air !== "fire")
      e.confetti(g, w, h, s);          // a festival has fireworks instead, see fire.js
    if (P && V.decor && !V.focus && !off)
      P.style.air(kind, g, e, w, h, floor, s, move);        // what floats through the air of this stage
    if (fire) fire.over(g, this.fire);
    if (V.crowd && P && P.field) this.masses.draw(g, e, w, h, P.field);
    else if (V.crowd) e.crowd(g, w, h, s, !!look.seats);
    g.globalCompositeOperation = "lighter";
    if (V.crowd)
      // the light reaches the first heads softly, not at one straight line
      for (let j = 0, d = Math.max(2, Math.round(h * .005)); j < 8; j++) {
        const y = half - (8 - j) * d;
        g.globalAlpha = .85 * (j + .5) / 8;
        g.drawImage(this.layer, 0, y, bw, d, 0, y * 2, bw * 2, d * 2);
        if (beams) {
          const c = beams.height / h;
          g.drawImage(beams, 0, y * 2 * c, beams.width, 2 * d * c, 0, y * 2, w, 2 * d);
        }
      }
    g.globalAlpha = .85;
    g.drawImage(this.layer, 0, half, bw, bh - half, 0, half * 2, bw * 2, (bh - half) * 2);
    g.globalAlpha = 1;
    if (beams) {
      const c = beams.height * low / h;
      g.drawImage(beams, 0, c, beams.width, beams.height - c, 0, low, w, h - low);
    }       // laser light over the heads of the crowd
    g.globalCompositeOperation = "source-over";
    if (off) {
      g.fillStyle = "rgba(5,6,10,.45)";
      g.fillRect(0, 0, w, h);
    }
  }

  // a moving head: a flat base on the truss, a short yoke, and a round-backed head with one big lens
  // the club itself: walls with pillars and a ceiling with beams that come towards you from behind the stage. What is
  // near you is dark and out of focus. Drawn once for every size of the window.
  room(g, w, h, edge, back) {
    const k = g.getTransform().a || 1, key = [w, h, edge, back, k].join(), side = Math.max(edge * .82, 12);
    if (this.roomKey !== key) {
      this.roomKey = key;
      const c = this.hall = make(Math.round(w * k), Math.round(h * k)), b = c.getContext("2d"),
          x0 = side, y0 = h * .06, D = 1.6, at = d => 1 / (1 + D * d), end = at(1),
          near = d => (at(d) - end) / (1 - end),       // 1 right next to you, 0 at the wall behind the stage
          X = d => x0 * (1 - near(d)) - 2 * near(d), T = d => y0 * (1 - near(d)) - h * .1 * near(d),
          B = d => back + (h * .98 - back) * near(d);
      b.scale(k, k);
      const quad = (q, tone) => {
        b.fillStyle = tone;
        for (const s of [0, 1]) {
          b.beginPath();
          q.forEach(([x, y]) => b.lineTo(s ? w - x : x, y));
          b.fill();
        }
      };
      for (let i = 0; i < 6; i++) {
        const d0 = 1 - i / 6, d1 = 1 - (i + 1) / 6, m = d0 - .045, tone = v => `rgb(${v},${v + 3},${v + 12})`,
            lit = 40 - 5 * i;
        b.filter = i > 2 ? `blur(${((i - 2) * h * .0022 * k).toFixed(2)}px)` : "none";
        quad([[X(d0), T(d0)], [X(d1), T(d1)], [X(d1), B(d1)], [X(d0), B(d0)]], tone(lit - 6));
        quad([[X(d0), T(d0)], [X(m), T(m)], [X(m), B(m)], [X(d0), B(d0)]], tone(lit + 20));   // a pillar
        const u = (d0 + d1) / 2 - .02, z = f => T(f) + (B(f) - T(f)) * .3, y = f => T(f) + (B(f) - T(f)) * .36;
        quad([[X(u + .04), z(u + .04)], [X(u - .04), z(u - .04)], [X(u - .04), y(u - .04)], [X(u + .04), y(u + .04)]],
            "rgba(255,176,96,.6)");                    // a small lamp on the wall between them
        b.fillStyle = tone(lit + 10);                  // the beam above it, from one wall to the other
        b.fillRect(X(d0), T(d0), w - 2 * X(d0), Math.max(1.5, h * .013 * (.5 + near(d0))));
      }
    }
    g.save();
    g.beginPath();                    // the curtain behind the stage hangs between the walls
    g.rect(0, 0, side, h);
    g.rect(w - side, 0, side, h);
    g.rect(0, 0, w, h * .065);
    g.clip();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(this.hall, 0, 0);
    g.restore();
  }

  // The lamp looks where its light goes. Seen from the hall a beam also shifts because it comes towards you; the head gets exactly that direction, so the
  // light can never move without the lamp. `at`: the direction within its own yoke, which may hang at an angle or stand upside down
  face(o, r) {
    const l = Math.max(1, Math.hypot(o.ex - o.px, o.ey - o.py)), f = Math.hypot(o.dx, o.dy), x = (o.ex - o.px) / l * f,
        y = (o.ey - o.py) / l * f, c = Math.cos(o.tip), s = Math.sin(o.tip), down = y * c - x * s;
    o.lx = o.px + x * r * 1.02;
    o.ly = o.py + y * r * 1.02;
    o.at = {...o, dx: x * c + y * s, dy: o.up ? -down : down};
  }

  head(g, x, y, py, r, o, v, rgb, dark, small) {
    const body = dark ? "#151821" : "#252a38", lit = dark ? "#1e222e" : "#343b4e",
        rim = dark ? "#3a4152" : "#566078", c = Math.abs(Math.cos(o.p)), q = Math.abs(Math.sin(o.p)),
        f = Math.hypot(o.dx, o.dy), tip = r * 1.02 * f, open = Math.max(.2, o.dz);
    g.fillStyle = "#1c202b";
    g.fillRect(x - r * .5, y - r * .45, r * .26, r * .5);
    g.fillRect(x + r * .24, y - r * .45, r * .26, r * .5);       // two clamps
    g.fillStyle = body;
    g.beginPath();
    g.roundRect(x - r * .92, y - r * .02, r * 1.84, r * .46, r * .12);
    g.fill();
    g.fillStyle = lit;
    g.fillRect(x - r * .88, y, r * 1.76, r * .09);
    if (!small) {
      g.fillStyle = dark ? "#2a3040" : "#7fa6ff";
      g.fillRect(x - r * .3, y + r * .17, r * .4, r * .2);
      g.fillStyle = rim;
      for (const k of [.24, .4])
        g.fillRect(x + r * k, y + r * .23, r * .09, r * .09);
    }      // its little display and buttons
    g.fillStyle = "#0f121a";
    g.fillRect(x - r * .34, y + r * .42, r * .68, r * .12);                             // the turning joint
    const wide = r * (.7 * c + .26 + .16 * q), arm = r * (.3 + .24 * q), low = py + r * .34, side = r * .76 * c;
    const limb = d => {
      const X = x + d * side;
      g.fillStyle = body;
      g.beginPath();
      g.moveTo(X - arm / 2, y + r * .62);
      g.lineTo(X + arm / 2, y + r * .62);
      g.lineTo(X + arm * .46, low - r * .12);
      g.quadraticCurveTo(X, low + r * .12, X - arm * .46, low - r * .12);
      g.closePath();
      g.fill();
      g.strokeStyle = rim;
      g.lineWidth = Math.max(.5, r * .07);
      g.stroke();
      g.fillStyle = rim;
      g.beginPath();
      g.arc(X, py, r * .1, 0, 7);
      g.fill();
    };
    const near = Math.sin(o.p) * Math.cos(o.p) >= 0 ? 1 : -1;
    if (q > .4)
      limb(-near);                          // seen from the side, one arm hides behind the head
    g.save();
    g.translate(x, py);
    g.rotate(-Math.atan2(o.dx, o.dy));
    g.fillStyle = body;
    g.beginPath();
    g.moveTo(-r * .62, tip);
    g.bezierCurveTo(-r * .76, tip * .25, -r * .74, -r * .66, 0, -r * .68);
    g.bezierCurveTo(r * .74, -r * .66, r * .76, tip * .25, r * .62, tip);
    g.closePath();
    g.fill();
    g.strokeStyle = rim;
    g.lineWidth = Math.max(.5, r * .07);
    g.stroke();
    if (!small && f > .5) {
      g.strokeStyle = "#0e1119";
      g.lineWidth = r * .07;
      g.beginPath();
      for (const k of [-.28, -.12, .04]) {
        g.moveTo(-r * .2, r * k * f);
        g.lineTo(r * .3, r * k * f);
      }
      g.stroke();
    }     // cooling slits
    g.fillStyle = lit;
    g.beginPath();
    g.ellipse(0, tip, r * .64, r * .64 * open, 0, 0, 7);
    g.fill();
    g.stroke();             // the ring round the lens: round when it looks at you
    g.fillStyle = "#06070c";
    g.beginPath();
    g.ellipse(0, tip, r * .52, r * .52 * open, 0, 0, 7);
    g.fill();
    if (v > .01 && !dark) {
      g.fillStyle = `rgba(${rgb},${.4 + .6 * v})`;
      g.fill();
      g.fillStyle = `rgba(255,255,255,${.9 * v})`;
      g.beginPath();
      g.ellipse(0, tip, r * .3, r * .3 * open, 0, 0, 7);
      g.fill();
    }
    else if (!small) {
      g.strokeStyle = "rgba(150,170,220,.35)";
      g.lineWidth = r * .06;
      g.beginPath();
      g.ellipse(0, tip, r * .3, r * .3 * open, 0, 3.4, 4.8);
      g.stroke();
    }      // a glint in the glass
    g.restore();
    g.fillStyle = body;
    g.beginPath();
    g.roundRect(x - wide, y + r * .5, wide * 2, r * .24, r * .1);
    g.fill();
    g.fillStyle = lit;
    g.fillRect(x - wide + r * .06, y + r * .52, wide * 2 - r * .12, r * .06);
    if (q > .4) limb(near); else {
      limb(-1);
      limb(1);
    }
    if (v < .01 || dark) return;
    // the glare grows when a head looks at you
    const lx = x + o.dx * r * 1.02, ly = py + o.dy * r * 1.02, R = r * (2.6 + 3.2 * o.dz),
        k = g.createRadialGradient(lx, ly, 0, lx, ly, R);
    k.addColorStop(0, `rgba(255,255,255,${(.7 + .25 * o.dz) * v})`);
    k.addColorStop(.22, `rgba(${rgb},${.58 * v})`);
    k.addColorStop(1, `rgba(${rgb},0)`);
    g.globalCompositeOperation = "lighter";
    g.fillStyle = k;
    g.beginPath();
    g.arc(lx, ly, R, 0, 7);
    g.fill();
    g.globalCompositeOperation = "source-over";
  }
}

// 48 bars from 36 Hz to 10.5 kHz, in four groups
export const BANDS = [["Kick", 9, "#ff6a5c"], ["Bass", 7, "#ffb547"], ["Mids", 24, "#3fd3b0"],
    ["Highs", 8, "#79aaff"]];
const TINT = BANDS.flatMap(([, n, c], b) => Array(n).fill([b, c]));

export class Spectrum {
  constructor(canvas) {
    Object.assign(this,
        {c: canvas, to: Array(48).fill(0), v: Array(48).fill(0), cap: Array(48).fill(0), kick: 0,
        last: performance.now()});
  }

  set(bars, kick) {
    this.to = bars;
    this.kick = Math.max(this.kick, kick / 100);
  }

  draw(now) {
    const dt = Math.min(200, now - this.last);
    this.last = now;
    if (!this.c.clientWidth) return;
    const [g, w, h] = fit(this.c), n = this.to.length, gap = 3, bw = (w - gap * (n - 1)) / n, base = h * .84;
    this.kick *= Math.exp(-dt / 110);
    for (let i = 0; i < n; i++) {
      const t = this.to[i] / 100;
      this.v[i] = t > this.v[i] ? t : this.v[i] + (t - this.v[i]) * (1 - Math.exp(-dt / 90));
      this.cap[i] = Math.max(this.v[i], this.cap[i] - dt / 1400);
      const [band, col] = TINT[i], x = i * (bw + gap), a = Math.max(3, this.v[i] * (base - 6));
      g.globalAlpha = 1;
      g.fillStyle = col;
      g.beginPath();
      g.roundRect(x, base - a, bw, a, Math.min(bw / 2, 4));
      g.fill();
      if (!band && this.kick > .05) {
        g.globalAlpha = .8 * this.kick;
        g.fillStyle = "#fff";
        g.fill();
      }              // each hit lights up; a held bass note does not
      g.globalAlpha = .16;
      g.fillStyle = col;
      g.beginPath();
      g.roundRect(x, base + 3, bw, a * .19, 2);
      g.fill();     // reflection
      g.globalAlpha = .7;
      g.fillRect(x, base - Math.max(3, this.cap[i] * (base - 6)) - 3, bw, 1.5);
    }
    g.globalAlpha = 1;
  }
}
