// The choice of a stage under Look: the stages of the app and your own, each with a picture of it, and what you can do with them.
import {$, el, icon, api, live, msg, raw, say, set, t} from "./core.js";
import {Stage, dress, view} from "./stage.js";
import {STAGES, PARTS, mine, design, later} from "./stages.js";
import * as builder from "./builder.js";

const BUILT = [["club", "Club"], ...Object.entries(STAGES).map(([id, d]) => [id, d.name])];
const LOOKS =
    [[255, 72, 120], [255, 130, 60], [255, 190, 90], [120, 120, 255], [80, 170, 255], [190, 90, 255]].map((c, i) =>
    c.map(v => v * [.8, .95, .6, .9, .7, .9][i]));
let grid, acts, rev = "", max = 20, debug = false, line = [], shotStage = null;

// A picture of a stage, drawn by the stage itself with six fixed lights
function shot(D, c) {
  const box = shotStage ? shotStage.c
      : Object.defineProperties(document.createElement("canvas"),
      {clientWidth: {value: 320}, clientHeight: {value: 190}});
  const s = shotStage = new Stage(box, false,
      {crowd: true, performers: true, lasers: false, wall: true, smoke: true, decor: true, moving: true,
      motion: "full", design: D});
  let now = 1e6;
  s.last = now;
  for (let i = 0; i < 26; i++) {
    s.push([LOOKS], [2, 0, i * .2, 9, 60, 120, 0], Array(48).fill(40));
    s.draw(now += 100);
  }
  const k = Math.min(devicePixelRatio || 1, 2);
  c.width = 320 * k;
  c.height = 190 * k;
  c.getContext("2d").drawImage(box, 0, 0, c.width, c.height);
}

export function draw() {
  if (line.length && grid.offsetParent) {
    const [D, c] = line.shift();
    if (c.isConnected)
      shot(D, c);
    if (!line.length)
      shotStage = null;
  }
}      // one picture at a time, so the page never stutters

const choose = id => {
  const s = live.S && live.S.settings;
  if (!s || s.focus)
    return;
  set({stage: {...s.stage, set: id}});
  dress(live.S.settings);
  mark();
};
const now = () => design(view.set) ? view.set : "club", own = () => mine.has(now());

function mark() {
  const id = now(), D = design(id);
  [...grid.children].filter(b => b.id2).forEach(b => b.setAttribute("aria-pressed",
      b.id2 === (debug ? id : id.replace(/later$/, ""))));
  $("#stgedit").textContent = t(own() ? "Edit this stage" : "Build your own from this one");
  ["#stgout", "#stgkeep"].forEach(q => $(q).hidden = !own());
  $("#stgdel").hidden = !own() || !!D.keep;
  $("#stgkeep").textContent = t(own() && D.keep ? "Unlock" : "Lock");
  $("#stgby").textContent = own() && D.author ? t(`Made by ${D.author}`) : "";
}

function fill() {
  const card = (id, name, D) => {
    const c = el("canvas"),
        b = el("button.pal.stg", {type: "button", onclick: () => choose(id)}, c, el("b", {}, name),
        id in STAGES || id === "club" || D && D.keep ? el("i.stglock", {}, icon("lock")) : "");
    b.id2 = id;
    line.push([D, c]);
    return b;
  };
  const head = (name, text) => el("div.stghead", {}, el("b", {}, name), el("span.mut", {}, text));
  line = [];
  grid.replaceChildren(head("Default stages", "Always here, they cannot be deleted"),
      ...BUILT.map(([id, name]) => card(id, name, design(id))),
    head("Your stages",
        mine.size ? "Built or imported by you" : "Nothing here yet. Build one from a stage above, or import a file"),
        ...[...mine].map(([id, d]) => card(id, raw(d.name), d)),
    ...(debug
        ? [...Object.entries(STAGES), ...mine].map(([id, d]) => later(id, d)).filter(Boolean).map(([id, d]) =>
        card(id, raw(d.name), d))
        : []));
  mark();       // Debug also shows what comes out of the fire
}

export async function state(st) {          // the server tells when the own stages changed, on this device or another
  if (debug !== !!st.settings.debug) {
    debug = !!st.settings.debug;
    if (grid.children.length) fill();
  }
  if (grid.children.length && st.stages === rev) return mark();
  if (!grid.children.length) fill();
  if (!st.stages || st.stages === rev) return;
  rev = st.stages;
  const d = await api("/api/stages").catch(() => {
    rev = "";
    return null;
  });
  if (d) take(d);
}

function take(d) {
  rev = d.rev;
  max = d.max;
  mine.clear();
  for (const [id, q] of Object.entries(d.stages)) mine.set(id, {...q, rev});
  if (live.S) dress(live.S.settings);
  fill();
}

export const reload = async () => take(await api("/api/stages"));

// --- files ------------------------------------------------------------------------
// a file that somebody else can import; what the app does not know does not go in
export function save(D, id) {
  const {rev, keep, ...stage} = D,
      a = el("a",
      {
      href: URL.createObjectURL(new Blob([JSON.stringify({app: "licht-show-stage", v: 1, stage}, null, 1)],
      {type: "application/json"})),
      download: "licht-show-stage-"
      + (D.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || id) + ".json"});
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

async function load(e) {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  if (f.size > 60000) return msg("This file is too large for a stage");
  let d;
  try {d = JSON.parse(await f.text());} catch {return msg("This is not a stage file of this app");}
  const r = await api("/api/stages", d).catch(() => null);
  if (!r) return;
  await reload();
  choose(r.id);
  msg("The stage is added and on right away");
}

export function picker(leave) {
  grid = el("div", {id: "stages", role: "group", "aria-label": "Which stage"});
  const edit = () => {
    const id = now(),
        D = own() ? design(id)
        : id === "club" ? {...PARTS, name: "", author: ""} : {...design(id), name: "", author: ""};
    if (!own() && mine.size >= max)
      return msg(`All ${max} places are taken. Delete a stage first`);
    leave();
    builder.open(D, own() ? id : null, async r => {
      await reload();
      choose(r);
    });
  };
  acts = el("div.row", {}, el("button.small", {type: "button", id: "stgedit", onclick: edit}),
      el("button.small", {type: "button", id: "stgout", onclick: () => save(design(now()), now())}, "Export"),
    el("button.small", {
      type: "button", id: "stgkeep", onclick: async () => {
        const id = now(), {rev, ...D} = design(id);
        await api("/api/stages?id=" + id, {...D, keep: !D.keep});
        await reload();
      }
    }, "Lock"),
    el("button.small", {
      type: "button", id: "stgdel", onclick: async () => {
        const id = now(), D = design(id);
        if (!confirm(t(`Delete "${D.name}"?`)))
          return;
        await api("/api/stages/remove", {id});
        choose("club");
        await reload();
      }
    }, "Delete"),
    el("label.button.small", {}, "Import a stage",
        el("input", {type: "file", accept: ".json,application/json", className: "hide", onchange: load})));
  return el("div.ctl.wide", {id: "stagebox2"},
      el("div.lab", {}, el("b", {}, "Which stage"), el("span.mut", {id: "stgby"})), grid, acts,
      el("p.mut", {},
      "Every stage follows your own lights. Build one yourself, share it as a file, or import one from somebody else."));
}
