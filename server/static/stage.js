// The light stage and the spectrum. Eight spots and the LED wall show what the real lamps get, 50 pictures a second. With fewer than eight
// lamps some spots share one; with more, every lamp still lights up its part of the wall.
import {Scene} from "./scene.js";
import {Lasers} from "./laser.js";
import {Podium} from "./podium.js";
import {design} from "./stages.js";
const luck = i => { const x = Math.sin(i * 53.7 + 8.3) * 43758.5453; return x - Math.floor(x); };

const calmMotion = matchMedia("(prefers-reduced-motion: reduce)");
// What stands on the stage: the switches under Look. They only change the picture; the light itself is always drawn. Focus mode has its own
// quiet stage. A device that asks for less motion never gets more than Gentle, unless somebody chooses Full on that very device.
const EMPTY = {crowd: false, performers: false, lasers: false, wall: false, smoke: false, decor: false, moving: false}, own = () => { try { return localStorage.getItem("motion") === "full"; } catch { return false; } };
export let view = {crowd: true, performers: true, lasers: true, wall: true, smoke: true, decor: true, moving: true, motion: "full", set: "club"};
let dressed = JSON.stringify(view);
export function dress(s) {
  view = s.focus ? {...EMPTY, wall: true, motion: "still", focus: true, set: (s.stage || view).set} : {...view, focus: false, ...s.stage};
  if (calmMotion.matches && view.motion === "full" && !own()) view.motion = "gentle";
  const D = design(view.set); dressed = JSON.stringify([view, D && D.rev]); view.design = D;      // which stage: the club that is built in here, or one made of parts
}

export function fit(c) {                  // sharp on every screen; returns [context, width, height]
  const k = Math.min(devicePixelRatio || 1, 2), w = c.clientWidth, h = c.clientHeight, W = Math.round(w * k), H = Math.round(h * k);
  if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
  const g = c.getContext("2d");
  g.setTransform(k, 0, 0, k, 0, 0);
  g.clearRect(0, 0, w, h);
  return [g, w, h];
}

const make = (w, h) => Object.assign(document.createElement("canvas"), {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))});
const SPOTS = 8;
const mix = (a, b, k) => a + (b - a) * k;

export class Stage {
  constructor(canvas, small = false, own = null) {      // own: its own view, for a picture that does not follow the settings
    Object.assign(this, {c: canvas, small, own, podium: null, q: [], cur: [], soft: [], acc: 0, last: performance.now(), on: [], set: new Scene(), lasers: new Lasers(), heads: [], aim: 0, spread: 0});
  }
  push(frames, fx, bars, lz) {            // two pictures per message, 20 ms apart
    this.q.push(...frames); this.lasers.push(lz, frames.length);
    if (this.q.length > 8) this.q.splice(0, this.q.length - 5);
    this.set.hear(fx, bars);
  }
  draw(now, kick = 0, off = false) {        // something came on or went off the stage: the old picture fades into the new one
    if (!this.own && this.look !== dressed) {
      const {width, height} = this.c;
      this.ghost = this.look && now - this.last < 500 && width && height ? make(width, height) : null; this.look = dressed; this.ghostT = now;
      if (this.ghost) this.ghost.getContext("2d").drawImage(this.c, 0, 0);
    }
    this.render(now, kick, off);
    const k = this.ghost ? 1 - (now - this.ghostT) / 400 : 0; if (k <= 0) { this.ghost = null; return; }
    const g = this.c.getContext("2d"); g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = k * k * (3 - 2 * k); g.drawImage(this.ghost, 0, 0, this.c.width, this.c.height); g.restore();
  }
  render(now, kick, off) {                 // without a wall or a crowd the light itself takes the room: wider beams, a brighter curtain, a lower floor
    const V = this.own || view, still = V.motion === "still", easy = V.motion === "gentle", move = still ? 0 : easy ? .4 : 1, hang = off || still || !V.moving, laser = V.lasers && !still;
    const dt = Math.max(0, Math.min(200, now - this.last));
    this.last = now; this.acc += dt;
    while (this.acc >= 20) { this.acc -= 20; if (this.q.length) { this.cur = this.q.shift(); this.lasers.next(); } }
    const n = this.cur.length;
    if (!n || !this.c.clientWidth) return;
    if (still || easy) {                  // whoever asks for less motion sees the same light without flashes
      const f = 1 - Math.exp(-dt / (still || calmMotion.matches ? 300 : 90));
      this.soft = this.cur.map((p, i) => p.map((v, j) => { const o = (this.soft[i] || p)[j]; return o + (v - o) * f; }));
    } else this.soft = this.cur;
    const e = this.set; e.view = V; e.step(dt, this.soft, kick * move, still, move);
    const [g, w, h] = fit(this.c), small = this.small, P = !small && V.design ? (this.podium ||= new Podium()).lay(V.design, w, h, V, g.getTransform().a || 1) : null;
    const C = P ? P.spots.length : SPOTS, top = small ? 15 : Math.max(26, h * .1), back = P ? P.back : h * (small ? .7 : V.crowd ? .63 : .74), floor = P ? P.floor : h * (small ? .86 : V.crowd ? .76 : .89), edge = small ? 0 : V.decor ? Math.max(w * .1, 80 * Math.min(1.35, h / 400, w / 560)) : w * .03, gap = P ? P.G.W / Math.max(8, C) : (w - 2 * edge) / SPOTS, rx = Math.min(gap * .56, small ? 60 : 110) * (V.wall ? 1 : 1.3), s = Math.min(1.35, h / 400, w / 560);

    const hall = g.createLinearGradient(0, 0, 0, back); hall.addColorStop(0, "#07080d"); hall.addColorStop(1, "#10131d");
    g.fillStyle = hall; g.fillRect(0, 0, w, back);
    const ground = g.createLinearGradient(0, back, 0, h); ground.addColorStop(0, "#161926"); ground.addColorStop(.5, "#0c0e15"); ground.addColorStop(1, "#05060a");
    g.fillStyle = ground; g.fillRect(0, back, w, h - back);
    // the beams: they lean to the DJ during a build-up, fan out at the drop and wander along with the bars
    const L = P ? P.share(this.soft, this.on) : Array.from({length: SPOTS}, (_, k) => { const i = Math.round(k * (n - 1) / (SPOTS - 1)), p = this.soft[i], v = Math.max(...p) / 255; return {v: Math.pow(v, .72), rgb: v > .003 ? p.map(x => Math.round(x / v)).join() : "0,0,0", dark: this.on[i] === false}; });
    const t = e.sway, want = hang ? 0 : e.part === 1 ? .62 * e.q : e.part === 3 ? -.3 * Math.exp(-e.since / 6) - .06 : 0;
    this.aim += (want - this.aim) * (1 - Math.exp(-dt / (e.part === 3 ? 160 : 900)));
    this.spread += ((hang ? 0 : .12 + .4 * e.heat) - this.spread) * (1 - Math.exp(-dt / 800));
    const X = i => P ? P.spots[i].X : edge + gap * (i + .5), size = small ? 4.4 : Math.min(13.5 * s, gap * .22), R = i => P ? P.spots[i].H * .36 : size, deep = i => P ? P.spots[i].Y + R(i) * 1.42 : top + size * 1.42, cx = P ? P.box.x : w / 2;
    // Every head hangs in its yoke and turns round two axes, each with its own motor: slow to start, a top speed, and braking before it arrives.
    // a leans to the left or right, b tilts towards you: from straight down on the stage to far over the crowd.
    const step = Math.min(dt, 50) / 1000, set4 = Math.floor(t / 4), hot = Math.min(1, this.spread * 2);
    for (let i = 0; i < C; i++) {
      const hr = R(i), py = deep(i), H = Math.max(20, floor - py), eye = floor - .4 * H, lean = P ? P.spots[i].R : 0, up = Math.abs(lean) > 1.6;
      const o = this.heads[i] || (this.heads[i] = {a: 0, v: 0, b: 0, u: 0, p: 0, z: 1}), u = C > 1 ? (P ? Math.min(1, Math.max(-1, (X(i) - cx) / P.G.W * 2.2)) : (i + .5) / C * 2 - 1) : 0, odd = i % 2 ? 1 : -1;
      let a = u * .1 + Math.sin(t * Math.PI / 8 + i * 1.7) * odd * this.spread * .5, b = 0;
      if (hang) a = u * .06;
      else if (easy || e.part === 0 || e.part === 4) b = .34 + .26 * Math.sin(t * Math.PI / 16 + i * .7);                                  // calm: a slow wave over stage and crowd
      else if (e.part === 1) b = .5 * (1 - e.q) * (.5 + .5 * Math.sin(t * Math.PI / 8 + i * .8));                                 // a build-up: everything comes together at the DJ
      else {                                                                                                                 // every four beats another position, for all heads together
        const k = luck(set4 * 7 + e.part) * 5 | 0, c = t * Math.PI / 4 + i * .785;
        if (k === 0) { a = u * .5; b = .75; }                                                                                    // a wide fan over the crowd
        else if (k === 1) { b = odd > 0 ? .85 : .05; a *= .8; }                                                                  // half to the stage, half to the crowd
        else if (k === 2) { a = .42 * Math.sin(c); b = .5 + .4 * Math.cos(c); }                                                 // circles, one head after the other
        else if (k === 3) { a = -u * .62; b = .3; }                                                                              // crossing
        else b = .1 + .8 * Math.abs(((t / 4) % 2) - 1);                                                                          // from the stage out over your head, and back
        b *= .45 + .55 * hot;
      }
      a = mix(a, up ? 0 : Math.atan2(cx - X(i), H), Math.max(0, this.aim)); if (!up) a -= lean * (1 - Math.max(0, this.aim)); if (this.aim < 0) a -= u * this.aim * 1.2;
      const motor = (at, to, v, k, top) => Math.min(top, Math.max(-top, v + Math.min(30, Math.max(-30, (to - at) * k - v * 2 * Math.sqrt(k) * .9)) * step));
      const fast = easy ? .35 : 1; o.v = motor(o.a, a, o.v, 80 * fast, 3 * fast); o.a += o.v * step; o.u = motor(o.b, b, o.u, 70 * fast, 2.6 * fast); o.b += o.u * step;
      const x = Math.sin(o.a) * Math.cos(o.b), z = Math.sin(o.b);
      if (Math.hypot(x, z) > .1) { let d = Math.atan2(x, z) - o.p; d -= Math.PI * Math.round(d / Math.PI); o.p += Math.min(4 * step, Math.max(-4 * step, d * (1 - Math.exp(-step * 7)))); }      // the yoke turns along, the short way round
      o.z += ((hang ? 1 : e.part === 1 ? 1 - .5 * e.q : e.part === 3 ? 1.12 : 1) - o.z) * (1 - Math.exp(-step * (e.part === 3 ? 9 : 2)));      // and the zoom narrows towards a drop
      // where the light goes, seen from the crowd: from the lens to the spot where it lands
      const y = Math.cos(o.a) * Math.cos(o.b), far = Math.min((1 + .14 * Math.min(1, z * 3)) / Math.max(y, .05), z > .02 ? 1.95 / z : 9), k = 2.4 / (2.4 - z * far), X0 = (X(i) - cx) / H;
      Object.assign(o, {dx: x, dy: y, dz: z, lx: X(i) + x * hr, ly: py + y * hr, ex: cx + (X0 + x * far) * k * H, ey: eye - (1 - y * far - .4) * k * H, k, out: Math.min(1, Math.max(0, z * far - .12) / .4), up});
      if (!up) continue;                  // a spot that stands on the ground throws its light into the air
      const A = Math.atan2(Math.sin(lean), -Math.cos(lean)) + o.a * 1.15, len = h * (1.02 - .35 * Math.abs(o.b)), Y = P.spots[i].Y - hr * 1.42;
      Object.assign(o, {dx: Math.sin(A), dy: Math.max(.1, Math.cos(A)), dz: .25, lx: X(i) + Math.sin(A) * hr, ly: Y - Math.cos(A) * hr, ex: X(i) + Math.sin(A) * len, ey: Y - Math.cos(A) * len, k: 1.25, out: 1});
    }
    const F = i => this.heads[i].ex;
    const la = this.lasers; la.step(dt, !laser); la.place(w, top, floor, edge, gap, s, small);
    if (P) {
      P.beams(la, s); P.step(dt, e, this.soft, hang && !still ? .4 : move);
      g.fillStyle = "#05060a"; g.fillRect(0, 0, w, h); if (P.wall) e.wall(g, w, 0, 0, s, false, P.wall); P.draw(g, e, false);
    } else e.decor(g, w, top - (small ? 10 : 16), back, L.map((q, i) => ({...q, v: Math.min(1, q.v * (1 - .75 * this.heads[i].out) * (V.wall ? 1 : 1.7))})), F, gap * (V.wall ? 1 : 1.6), !small && V.decor);
    if (V.wall && !P) e.wall(g, w, top + (small ? 5 : 15 * s), back - (small ? 2 : 4 * s), s, small);
    if (V.focus) { g.fillStyle = "rgba(5,6,10,.42)"; g.fillRect(0, 0, w, P ? floor : back); }
    if (la.lead > .02) { g.fillStyle = `rgba(4,5,9,${.72 * la.lead})`; g.fillRect(0, 0, w, P ? floor : back); }       // the lasers lead: the rest of the stage goes dark
    if (!P) {
    g.save(); g.globalAlpha = .3; g.beginPath(); g.rect(0, back, w, floor - back); g.clip();         // mirrored in the shiny floor
    g.translate(0, back * 2); g.scale(1, -1); g.drawImage(e.wash, 0, back - (floor - back) * 1.6, w, (floor - back) * 1.6);
    if (V.wall) g.globalAlpha = V.focus ? .12 : .22, g.drawImage(e.led, e.wx, back - (floor - back) * 1.9, e.ww, (floor - back) * 1.9); g.restore();
    if (!small && V.decor) e.speakers(g, w, floor, s, top);
    }
    const bw = Math.ceil(w / 2), bh = Math.ceil(h / 2);
    if (!this.layer || this.layer.width !== bw || this.layer.height !== bh) this.layer = make(bw, bh);
    const b = this.layer.getContext("2d"); b.setTransform(1, 0, 0, 1, 0, 0); b.globalCompositeOperation = "source-over"; b.clearRect(0, 0, bw, bh); b.setTransform(.5, 0, 0, .5, 0, 0);
    b.globalCompositeOperation = "lighter";
    L.forEach(({v, rgb}, i) => {
      if (v < .01) return;
      const {lx, ly, ex, ey, k, z, out, up} = this.heads[i], hr = R(i), l = Math.max(1, Math.hypot(ex - lx, ey - ly)), ux = -(ey - ly) / l, uy = (ex - lx) / l, flat = 1 - out, a = .13 * v * (1 - .3 * out);       // thin cones on top of each other give a soft edge
      const beam = b.createLinearGradient(lx, ly, ex, ey); beam.addColorStop(0, `rgba(${rgb},${a * 1.9})`); beam.addColorStop(.45, `rgba(${rgb},${a * .85})`); beam.addColorStop(1, `rgba(${rgb},${up ? 0 : a * .22 * (1 - .6 * out)})`);
      b.fillStyle = beam;
      for (let j = 1; j < 9; j++) { const half = rx * .95 * z * k * j / 8, m = hr * .5 * j / 8, hx = half * (ux * out + (ux < 0 ? -1 : 1) * flat), hy = half * uy * out; b.beginPath(); b.moveTo(lx - ux * m, ly - uy * m); b.lineTo(lx + ux * m, ly + uy * m); b.lineTo(ex + hx, ey + hy); b.lineTo(ex - hx, ey - hy); b.fill(); }
    });
    if (V.smoke) e.smoke(b, w, h);
    g.globalCompositeOperation = "lighter";
    L.forEach(({v, rgb}, i) => {                                                                     // the pools of light on the floor
      const {ex, ey, k, z, out, up} = this.heads[i], a = v * (1 - .8 * out); if (up || v < .01 || ey > h + 20) return;
      g.save(); g.translate(ex, ey - (small ? 1 : 4) * (1 - out)); g.scale(z * k, .2 * k);
      const pool = g.createRadialGradient(0, 0, 0, 0, 0, rx * 1.4);
      pool.addColorStop(0, `rgba(${rgb},${.85 * a})`); pool.addColorStop(.45, `rgba(${rgb},${.36 * a})`); pool.addColorStop(1, `rgba(${rgb},0)`);
      g.fillStyle = pool; g.beginPath(); g.arc(0, 0, rx * 1.4, 0, 7); g.fill(); g.restore();
    });
    g.globalCompositeOperation = "source-over";
    if (!small && V.performers) e.performers(g, P ? P.box : {x: w / 2, y: floor - 6 * s, w: w - 160 * s, h: 148 * s}, off);      // x: the middle, y: the floor they stand on
    const low = small ? h : floor + 6 * s, half = Math.round(low / 2);      // the beams behind the edge of the stage; what goes over the crowd comes later
    g.globalCompositeOperation = "lighter"; g.drawImage(this.layer, 0, 0, bw, half, 0, 0, bw * 2, half * 2); g.globalCompositeOperation = "source-over";

    if (!small && (!P || P.lip)) {        // the edge of the stage, with a strip of light
      const lip = g.createLinearGradient(0, floor, 0, floor + 24 * s); lip.addColorStop(0, "#171b28"); lip.addColorStop(1, "#06070b");
      g.fillStyle = lip; g.fillRect(0, floor + 6 * s, w, h - floor);
      const c = e.col[0], d = e.col[1], strip = g.createLinearGradient(0, 0, w, 0), a = off ? .12 : .35 + .6 * e.light;
      strip.addColorStop(0, `rgba(${c.map(Math.round)},${a})`); strip.addColorStop(1, `rgba(${d.map(Math.round)},${a})`); g.fillStyle = strip; g.fillRect(0, floor + 6 * s, w, 2.4 * s);
    }
    if (P) P.draw(g, e, true, Math.max(V.focus ? .42 : 0, .72 * la.lead));
    const y = top - (small ? 9 : 15), q = small ? 5 : 9;                                             // the truss
    if (!P) {
    g.strokeStyle = "#3b4256"; g.lineWidth = small ? 1 : 1.5; g.beginPath();
    g.moveTo(0, y); g.lineTo(w, y); g.moveTo(0, y - q); g.lineTo(w, y - q);
    for (let x = 0; x < w; x += q * 2) { g.moveTo(x, y); g.lineTo(x + q, y - q); g.lineTo(x + q * 2, y); }
    g.stroke();
    }
    L.forEach(({v, rgb, dark}, i) => {
      const o = this.heads[i], hr = R(i), Y = P ? P.spots[i].Y : y; if (!o.up) return this.head(g, X(i), Y, deep(i), hr, o, v, rgb, dark, small);
      g.save(); g.translate(0, 2 * Y); g.scale(1, -1); this.head(g, X(i), Y, Y + hr * 1.42, hr, o, v, rgb, dark, small); g.restore();
    });
    if (V.lasers) la.housings(g, s, small);
    const beams = laser && la.beams(w, h, s, small, Math.min(1, this.acc / 20), small || !V.smoke ? null : q => { q.globalAlpha = 1; e.smoke(q, w, h, 137, .55); });
    if (beams) {
      g.globalCompositeOperation = "lighter"; g.fillStyle = `rgba(${la.c},${.05 * la.level})`; g.fillRect(0, 0, w, h);                       // the haze takes on their colour
      const c = beams.height * low / h; g.drawImage(beams, 0, 0, beams.width, c, 0, 0, w, low); g.globalCompositeOperation = "source-over"; la.sparks(g, s, small);
    }
    if (small) return;
    const white = move < 1 ? 0 : this.soft.reduce((m, p) => m + (Math.min(...p) > 90 ? Math.min(...p) / 255 : 0), 0) / n;       // a white flash lights up the whole hall
    if (white > .02) { g.fillStyle = `rgba(225,232,255,${Math.min(.2, white * .32)})`; g.fillRect(0, 0, w, h); }
    if (V.smoke) e.jets(g, w, floor + 6 * s, s);
    if (V.decor) e.confetti(g, w, h, s);
    if (V.crowd) e.crowd(g, w, h, s);
    g.globalCompositeOperation = "lighter"; g.globalAlpha = .85; g.drawImage(this.layer, 0, half, bw, bh - half, 0, half * 2, bw * 2, (bh - half) * 2); g.globalAlpha = 1;
    if (beams) { const c = beams.height * low / h; g.drawImage(beams, 0, c, beams.width, beams.height - c, 0, low, w, h - low); }       // laser light over the heads of the crowd
    g.globalCompositeOperation = "source-over";
    if (off) { g.fillStyle = "rgba(5,6,10,.45)"; g.fillRect(0, 0, w, h); }
  }
  head(g, x, y, py, r, o, v, rgb, dark, small) {      // a moving head: a flat base on the truss, a short yoke, and a round-backed head with one big lens
    const body = dark ? "#151821" : "#252a38", lit = dark ? "#1e222e" : "#343b4e", rim = dark ? "#3a4152" : "#566078", c = Math.abs(Math.cos(o.p)), q = Math.abs(Math.sin(o.p)), f = Math.hypot(o.dx, o.dy), tip = r * 1.02 * f, open = Math.max(.2, o.dz);
    g.fillStyle = "#1c202b"; g.fillRect(x - r * .5, y - r * .45, r * .26, r * .5); g.fillRect(x + r * .24, y - r * .45, r * .26, r * .5);       // two clamps
    g.fillStyle = body; g.beginPath(); g.roundRect(x - r * .92, y - r * .02, r * 1.84, r * .46, r * .12); g.fill();
    g.fillStyle = lit; g.fillRect(x - r * .88, y, r * 1.76, r * .09);
    if (!small) { g.fillStyle = dark ? "#2a3040" : "#7fa6ff"; g.fillRect(x - r * .3, y + r * .17, r * .4, r * .2); g.fillStyle = rim; for (const k of [.24, .4]) g.fillRect(x + r * k, y + r * .23, r * .09, r * .09); }      // its little display and buttons
    g.fillStyle = "#0f121a"; g.fillRect(x - r * .34, y + r * .42, r * .68, r * .12);                             // the turning joint
    const wide = r * (.7 * c + .26 + .16 * q), arm = r * (.3 + .24 * q), low = py + r * .34, side = r * .76 * c;
    const limb = d => { const X = x + d * side; g.fillStyle = body; g.beginPath(); g.moveTo(X - arm / 2, y + r * .62); g.lineTo(X + arm / 2, y + r * .62); g.lineTo(X + arm * .46, low - r * .12); g.quadraticCurveTo(X, low + r * .12, X - arm * .46, low - r * .12); g.closePath(); g.fill();
      g.strokeStyle = rim; g.lineWidth = Math.max(.5, r * .07); g.stroke(); g.fillStyle = rim; g.beginPath(); g.arc(X, py, r * .1, 0, 7); g.fill(); };
    const near = Math.sin(o.p) * Math.cos(o.p) >= 0 ? 1 : -1; if (q > .4) limb(-near);                          // seen from the side, one arm hides behind the head
    g.save(); g.translate(x, py); g.rotate(-Math.atan2(o.dx, o.dy));
    g.fillStyle = body; g.beginPath(); g.moveTo(-r * .62, tip); g.bezierCurveTo(-r * .76, tip * .25, -r * .74, -r * .66, 0, -r * .68); g.bezierCurveTo(r * .74, -r * .66, r * .76, tip * .25, r * .62, tip); g.closePath(); g.fill();
    g.strokeStyle = rim; g.lineWidth = Math.max(.5, r * .07); g.stroke();
    if (!small && f > .5) { g.strokeStyle = "#0e1119"; g.lineWidth = r * .07; g.beginPath(); for (const k of [-.28, -.12, .04]) { g.moveTo(-r * .2, r * k * f); g.lineTo(r * .3, r * k * f); } g.stroke(); }     // cooling slits
    g.fillStyle = lit; g.beginPath(); g.ellipse(0, tip, r * .64, r * .64 * open, 0, 0, 7); g.fill(); g.stroke();             // the ring round the lens: round when it looks at you
    g.fillStyle = "#06070c"; g.beginPath(); g.ellipse(0, tip, r * .52, r * .52 * open, 0, 0, 7); g.fill();
    if (v > .01 && !dark) { g.fillStyle = `rgba(${rgb},${.4 + .6 * v})`; g.fill(); g.fillStyle = `rgba(255,255,255,${.9 * v})`; g.beginPath(); g.ellipse(0, tip, r * .3, r * .3 * open, 0, 0, 7); g.fill(); }
    else if (!small) { g.strokeStyle = "rgba(150,170,220,.35)"; g.lineWidth = r * .06; g.beginPath(); g.ellipse(0, tip, r * .3, r * .3 * open, 0, 3.4, 4.8); g.stroke(); }      // a glint in the glass
    g.restore();
    g.fillStyle = body; g.beginPath(); g.roundRect(x - wide, y + r * .5, wide * 2, r * .24, r * .1); g.fill(); g.fillStyle = lit; g.fillRect(x - wide + r * .06, y + r * .52, wide * 2 - r * .12, r * .06);
    if (q > .4) limb(near); else { limb(-1); limb(1); }
    if (v < .01 || dark) return;
    const lx = x + o.dx * r * 1.02, ly = py + o.dy * r * 1.02, R = r * (2.6 + 3.2 * o.dz), k = g.createRadialGradient(lx, ly, 0, lx, ly, R);      // the glare grows when a head looks at you
    k.addColorStop(0, `rgba(255,255,255,${(.7 + .25 * o.dz) * v})`); k.addColorStop(.22, `rgba(${rgb},${.58 * v})`); k.addColorStop(1, `rgba(${rgb},0)`);
    g.globalCompositeOperation = "lighter"; g.fillStyle = k; g.beginPath(); g.arc(lx, ly, R, 0, 7); g.fill(); g.globalCompositeOperation = "source-over";
  }
}

// 48 bars from 36 Hz to 10.5 kHz, in four groups
export const BANDS = [["Kick", 9, "#ff6a5c"], ["Bass", 7, "#ffb547"], ["Mids", 24, "#3fd3b0"], ["Highs", 8, "#79aaff"]];
const TINT = BANDS.flatMap(([, n, c], b) => Array(n).fill([b, c]));

export class Spectrum {
  constructor(canvas) { Object.assign(this, {c: canvas, to: Array(48).fill(0), v: Array(48).fill(0), cap: Array(48).fill(0), kick: 0, last: performance.now()}); }
  set(bars, kick) { this.to = bars; this.kick = Math.max(this.kick, kick / 100); }
  draw(now) {
    const dt = Math.min(200, now - this.last); this.last = now;
    if (!this.c.clientWidth) return;
    const [g, w, h] = fit(this.c), n = this.to.length, gap = 3, bw = (w - gap * (n - 1)) / n, base = h * .84;
    this.kick *= Math.exp(-dt / 110);
    for (let i = 0; i < n; i++) {
      const t = this.to[i] / 100;
      this.v[i] = t > this.v[i] ? t : this.v[i] + (t - this.v[i]) * (1 - Math.exp(-dt / 90));
      this.cap[i] = Math.max(this.v[i], this.cap[i] - dt / 1400);
      const [band, col] = TINT[i], x = i * (bw + gap), a = Math.max(3, this.v[i] * (base - 6));
      g.globalAlpha = 1; g.fillStyle = col; g.beginPath(); g.roundRect(x, base - a, bw, a, Math.min(bw / 2, 4)); g.fill();
      if (!band && this.kick > .05) { g.globalAlpha = .8 * this.kick; g.fillStyle = "#fff"; g.fill(); }              // each hit lights up; a held bass note does not
      g.globalAlpha = .16; g.fillStyle = col; g.beginPath(); g.roundRect(x, base + 3, bw, a * .19, 2); g.fill();     // reflection
      g.globalAlpha = .7; g.fillRect(x, base - Math.max(3, this.cap[i] * (base - 6)) - 3, bw, 1.5);
    }
    g.globalAlpha = 1;
  }
}
