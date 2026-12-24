// The Look page: every setting shows what it does, and a small stage on top shows it with your music or with a demo
// song.
import {$, $$, el, live, send, set, fresh, icon, t, raw, say, MODES} from "./core.js";
import {Stage, dress, view} from "./stage.js";
import {DJ} from "./act.js";
import {show as viz} from "./viz.js";
import * as pick from "./stagepick.js";

const pct = v => Math.round(v * 100) + "%", times = v => v === 1 ? "Normal" : Math.round(v * 100) + "%";
// key, title, explanation, words at both ends, [lowest, highest], text of the value, only under Advanced?
const RANGES = {
  intensity: ["Fine-tune the intensity", "The four modes are stops on this slider. Anything in between works too.",
      "Calm", "High", [0, 1.3], v => (MODES.find(m => Math.abs(m[1] - v) < .02) || [0, 0, pct(v)])[2]],
  energy: ["How many flashes", "The music decides when to flash. This sets how many it may use.",
      "Only the biggest hits", "Every beat and fill", [0, 1], pct],
  strobe_level: ["Flash brightness", "How bright a flash gets. Flashes grow brighter towards a drop.", "Soft",
      "Full", [.1, 1], pct],
  softness: ["Flash softness", "In the middle the algorithm chooses: a hard drop snaps, a warm groove swells.",
      "Sharper", "Softer", [0, 1], v => Math.abs(v - .5) < .02 ? "Automatic" : pct(v)],
  white: ["White flashes", "Build-ups and drops in dance music may turn white.", "Colour only", "Bright white",
      [0, 1], pct],
  beat: ["Pull of the beat", "How hard the lights push on every kick.", "Floating", "Pounding", [0, 2], times],
  flow: ["Speed of change", "How quickly colours and swells travel from light to light.", "Slow", "Quick", [.4, 2],
      times],
  voice: ["Vocals and long notes", "How far the lights open up with a voice or a held note.", "Ignore them",
      "Wide open", [0, 2], times],
  contrast: ["Quiet against loud", "How much dimmer a quiet part is than a loud one.", "All the same",
      "Big difference", [0, 2], times],
  builds: ["Build-ups", "How much the tension grows before a drop.", "Barely", "Huge", [0, 2], times],
  drops: ["Drops", "How hard and how long a drop hits.", "Subtle", "Massive", [0, 2], times],
  genre: ["Let the genre steer", "A ballad stays calm and techno goes wild. At zero every song gets the full show.",
      "Every song full on", "Fits the genre", [0, 1], pct],
  saturation: ["Colour strength", "Mixes white into the automatic colours.", "White", "Full colour", [0, 1], pct],
  lo: ["Darkest", "", "Off", "Full", [0, 1], pct],
  hi: ["Brightest", "", "Off", "Full", [0, 1], pct],
};
export const DEFAULT = {intensity: 1, energy: .7, strobe_level: .6, softness: .5, white: 1, beat: 1, flow: 1,
    voice: 1, contrast: 1, builds: 1, drops: 1, genre: 1, saturation: 1, lo: .05, hi: 1};
const val = k => {
  const s = live.S && live.S.settings;
  return s ? k === "lo" ? s.bright[0] : k === "hi" ? s.bright[1] : s[k] : DEFAULT[k];
};
const store = (k, v) =>
    set(k === "lo" ? {bright: [v, Math.max(v, val("hi"))]}
    : k === "hi" ? {bright: [Math.min(v, val("lo")), v]} : {[k]: v});

export function range(k, plain) {              // one slider with its moving picture
  const [title, text, low, high, [min, max], fmt] = RANGES[k];
  const i = el("input", {type: "range", id: "r-" + k, min, max, step: max > 1.5 ? .1 : .05}), out = el("output");
  i.dataset.k = k;
  i.oninput = () => {
    store(k, +i.value);
    paint(i);
  };
  i.show = () => {
    say(out, fmt(+i.value));
    i.setAttribute("aria-valuetext", t(fmt(+i.value)));
    i.style.setProperty("--p", (i.value - min) / (max - min));
    i.style.setProperty("--d", (DEFAULT[k] - min) / (max - min));
  };
  const back = el("button.reset", {
    type: "button", title: "Back to normal", "aria-label": t("Reset") + ": " + t(title), onclick: () => {
      i.value = DEFAULT[k];
      i.oninput();
    }
  }, "Reset");
  i.back = back;
  return el("div.ctl" + (plain ? ".plain" : ""), {},
    plain ? null : viz(el("canvas.viz"), k, () => val(k)),
    el("div.lab", {}, el("label", {for: "r-" + k}, title), el("span", {}, back, out)),
    text ? el("p.mut", {}, text) : null, i, el("div.ends", {}, el("span", {}, low), el("span", {}, high)));
}

const paint = i => {
  i.show();
  i.back.hidden = Math.abs(i.value - DEFAULT[i.dataset.k]) < .01;
};

export function modeButtons(box, withText) {   // the four modes; also used on the Show page and during setup
  box.replaceChildren(...MODES.map(([id, v, name, text], n) => el("button.mode", {
    type: "button", onclick: () => {
      set({intensity: v});
      marks();
    }
  }, viz(el("canvas"), "mode", () => n), el("b", {}, name), withText ? el("span", {}, text) : null)));
  box.dataset.modes = "1";
}

export function marks() {
  const s = live.S && live.S.settings;
  if (s)
    $$("[data-modes]").forEach(b =>
        [...b.children].forEach((q, i) => q.setAttribute("aria-pressed", Math.abs(MODES[i][1] - s.intensity) < .02)));
}

// What Focus mode locks: everything inside is switched off and says why
export const locked = (e, ...more) => {
  e.classList.add("lockable");
  e.append(el("p.locknote", {}, icon("lock"), "Focus mode locks this"), ...more);
  return e;
};
export const locks = on => $$(".lockable").forEach(b => {
  if (b.off !== on) {
    b.off = on;
    $$("input, button", b).forEach(q => q.disabled = on);
  }
});

const LIGHTING = [["own", "Free", "Every light plays its own part, in all the colours of the song."],
    ["festival", "Festival",
    "Like the main stage of a big festival at night: one colour for the whole song, lights that work in groups, and everything held back for the drop."]];
const ON_STAGE = [["crowd", "Crowd"], ["performers", "DJ, band or orchestra"], ["lasers", "Lasers in the picture"],
    ["wall", "LED wall"], ["smoke", "Smoke and haze"], ["decor", "Speakers and decor"], ["moving", "Moving spots"]];
const MOTION = [["still", "Still", "Nothing moves, and flashes look soft"],
    ["gentle", "Gentle", "Everything moves slowly"], ["full", "Full", "The whole show, as wild as the music"]];

function staging() {                           // the section Stage: what stands on it and how much it moves
  const put = v => {
    const s = live.S && live.S.settings;
    if (!s)
      return;
    set({stage: {...s.stage, ...v}});
    dress(live.S.settings);
    onstage();
  };
  return locked(el("div.ctl.wide", {id: "staging"},
    el("p.mut", {},
        "This only changes the picture on your screens, not your room. Your lights always stay in the picture."),
    el("div.stagegrid", {},
        ...ON_STAGE.map(([k, name]) => el("label.between", {}, el("span", {}, name),
        Object.assign(el("input.switch", {type: "checkbox", onchange: e => put({[k]: e.target.checked})}),
        {part: k})))),
    el("div.row", {},
        el("button.small",
        {type: "button", onclick: () => put(Object.fromEntries(ON_STAGE.map(([k]) => [k, false])))},
        "Only my lights"),
        el("button.small",
        {type: "button", onclick: () => put(Object.fromEntries(ON_STAGE.map(([k]) => [k, true])))},
        "Show everything")),
    el("div.lab", {}, el("b", {id: "motlab"}, "Motion"), el("span.mut", {id: "mottxt"})),
    el("div.seg", {role: "group", "aria-labelledby": "motlab", id: "motion"},
        ...MOTION.map(([v, name]) => Object.assign(el("button", {
      type: "button", onclick: () => {
        try {
          localStorage.setItem("motion", v);
        } catch {}
        put({motion: v});
      }
    }, name), {v})))));
}

function lit(v) {
  $$("#lighting button").forEach(b => b.setAttribute("aria-pressed", b.v === v));
  say($("#ligtxt"), LIGHTING.find(m => m[0] === v)[2]);
}

function onstage() {
  $$("#staging input").forEach(i => i.checked = view[i.part]);
  $$("#motion button").forEach(b => b.setAttribute("aria-pressed", b.v === view.motion));
  say($("#mottxt"), MOTION.find(m => m[0] === view.motion)[2]);
}

let stage, demo = false, colK = "", listK = "";

export function build(box) {
  const adv = (...k) => el("div.cards.adv", {}, ...k.map(q => range(q)));
  const seg = (k, opts) => el("div.seg", {role: "group"}, ...opts.map(([v, q]) => el("button", {
    type: "button", onclick: e => {
      set({[k]: v});
      [...e.target.parentNode.children].forEach(b => b.setAttribute("aria-pressed", b === e.target));
    }
  }, q)));
  const size = seg("size", [["auto", "Auto"], ["1", "1"], ["25", "1/4"], ["50", "1/2"], ["100", "All"]]);
  [...size.children].forEach((b, i) => b.dataset.v = ["auto", "1", "25", "50", "100"][i]);
  size.dataset.seg = "size";
  box.replaceChildren(
    el("div.head", {}, el("h1", {}, "Look"), advSwitch()),
    el("div", {id: "preview"}, el("canvas", {id: "mini"}),
        el("div.row", {}, el("span", {id: "premsg", className: "mut"}),
        el("button.small", {id: "demo", type: "button", onclick: () => play(!demo)}, "Play demo"))),
    el("h2", {}, "Intensity: how wild may it get?"),
        el("p.mut.nofocus", {},
        "The four pictures move with the music of the stage above. A calm song stays calm in every step."),
        el("p.mut.onlyfocus", {},
        "Focus mode keeps every step soft: a higher one only moves more, and nothing ever flashes."),
        el("div", {id: "lookmodes", className: "modes"}), el("div.adv", {}, range("intensity", true)),
    el("h2", {id: "liglab"}, "Style of the lights"),
        locked(el("div.ctl.wide", {},
        el("div.seg", {role: "group", "aria-labelledby": "liglab", id: "lighting"},
        ...LIGHTING.map(([v, name]) => Object.assign(el("button", {
      type: "button", onclick: () => {
        set({lighting: v});
        lit(v);
      }
    }, name), {v}))), el("p.mut", {id: "ligtxt"}))),
    locked(el("div.ctl.wide", {id: "laserbox"},
        el("label.between", {}, el("b", {}, "Lasers"),
        el("input.switch", {type: "checkbox", id: "lasers", onchange: e => set({lasers: e.target.checked})})),
      el("p.mut", {},
          "Only when the song asks for it: mostly in build-ups, breakdowns and grooves. The lasers follow the beat and the melody, and your lights move along with them."),
      el("label.between", {}, el("span", {}, "Also at Default"),
        el("input.switch", {type: "checkbox", id: "laserslow", onchange: e => set({lasers_default: e.target.checked})})),
      el("p.mut", {}, "Otherwise you only see them at High."))),
    el("h2", {}, "Stage"), locked(pick.picker(leave)), staging(),
    el("h2", {}, "Colours"), el("div", {id: "pals", role: "group", "aria-label": "Colours"}),
        el("div", {id: "customitem", className: "row"}),
    el("form.row", {
      id: "palform", onsubmit: e => {
        e.preventDefault();
        const i = $("#palname"), n = i.value.trim();
        if (n) {
          send({cmd: "save_palette", name: n});
          i.value = "";
        }
      }
    },
      el("input",
          {id: "palname", type: "text", maxLength: 30, placeholder: "Name, e.g. Sunset",
          "aria-label": "Name of these colours"}),
          el("button", {}, "Save these colours")),
    el("div", {id: "palsaved"}, el("p.mut", {id: "palcount"}),
        el("div", {id: "pallist", role: "group", "aria-label": "Saved colours"})),
        el("div", {id: "satitem"}, range("saturation")),
    el("h2", {}, "Brightness and flashes"),
    el("div.cards", {},
        el("div.ctl", {}, viz(el("canvas.viz"), "bright", () => [val("lo"), val("hi")]), range("lo", true),
        range("hi", true)),
      locked(el("div.ctl", {},
          el("label.between", {}, el("b", {}, "Flashing lights"),
          el("input.switch", {type: "checkbox", id: "strobe", onchange: e => set({strobe: e.target.checked})})),
        el("p.mut", {},
            "Turn this off if anyone is sensitive to flashing light: it can trigger a seizure. The show then never goes beyond Soft.")))),
    locked(el("div.adv", {}, el("h2", {}, "Fine-tune the flashes")),
        adv("energy", "strobe_level", "softness", "white"),
      el("div.cards.adv", {},
          el("div.ctl", {}, viz(el("canvas.viz"), "size", () => val("size")),
          el("div.lab", {}, el("b", {}, "Lights per flash")), size))),
    locked(el("div", {}, el("div.adv", {}, el("h2", {}, "Fine-tune how it follows the music")),
        adv("beat", "flow", "voice", "contrast", "builds", "drops", "genre"))),
    el("div.adv.row", {}, el("button", {
      type: "button", onclick: () => {
        live.touched = {};
        send({cmd: "defaults"});
      }
    }, "Set everything back to normal")),
    el("h2", {}, "Moods"),
        el("p.mut", {},
        "A mood remembers everything on this page except the stage. You start it with one tap on the Show page."),
    el("form.row", {
      onsubmit: e => {
        e.preventDefault();
        const i = $("#pname"), n = i.value.trim();
        if (n) {
          send({cmd: "save_preset", name: n});
          i.value = "";
        }
      }
    },
      el("input",
          {id: "pname", type: "text", maxLength: 30, placeholder: "Name, e.g. Friday night",
          "aria-label": "Name of your mood"}),
          el("button.main", {}, "Save this look")),
    el("ul", {id: "plist"}));
  modeButtons($("#lookmodes"), true);
  stage = new Stage($("#mini"));
}

export const advSwitch = () => el("div.seg.lvl", {role: "group", "aria-label": "How many settings to show"},
    ...[["Simple", false], ["Advanced", true]].map(([q, v]) =>
  el("button", {
    type: "button", onclick: () => {
      set({advanced: v});
      level(v);
    }
  }, q)));

export function level(on) {
  document.body.classList.toggle("simple", !on);
  $$(".lvl").forEach(g => [...g.children].forEach((b, i) => b.setAttribute("aria-pressed", !!i === on)));
}

function play(on) {
  demo = on;
  live.trial = null;
  send({cmd: "demo", on});
  stage.q = [];
  say($("#demo"), on ? "Back to my lights" : "Play demo");
}

export const leave = () => {if (demo) play(false);};
let kick = 0;

export function frame(m) {
  if (m.sp) kick = m.k;
  stage.set.cast = demo ? DJ : live.act || DJ;
  if (demo && m.demo) {
    live.trial = m.demo[m.demo.length - 1];
    if (m.demo_modes)
      live.modes = m.demo_modes;
  }       // the four pictures follow the demo song too
  if (demo ? m.demo : m.lamps)
    stage.push(demo ? m.demo : m.lamps, demo ? m.demo_fx : m.fx, m.sp, demo ? m.demo_lz : m.lz,
        (demo ? m.demo_mv : m.mv) || null);
  if (demo && m.demo_txt)
    $("#premsg").textContent = t("Demo song:") + " " + t(m.demo_txt);
}

export const draw = now => {
  if (stage) stage.draw(now, demo ? 0 : kick);
  pick.draw();
};

export function state(st) {
  const s = st.settings;
  level(s.advanced);
  marks();
  pick.state(st);
  locks(!!s.focus);
  onstage();
  if (!demo)
    say($("#premsg"),
        s.running && st.section !== "stil" ? "Your lights right now"
        : s.running ? "Waiting for music. Play the demo to see what a setting does."
        : "The show is off. Play the demo to see what a setting does.");
  $$("input[data-k]").forEach(i => {
    const k = i.dataset.k;
    if (fresh(k === "lo" || k === "hi" ? "bright" : k))
      i.value = val(k);
    paint(i);
  });
  if (fresh("strobe")) $("#strobe").checked = s.strobe;
  if (fresh("lasers")) {
    $("#lasers").checked = s.lasers !== false;
    $("#laserslow").disabled = s.lasers === false;
  }
  if (fresh("lasers_default")) $("#laserslow").checked = !!s.lasers_default;
  if (fresh("lighting")) lit(s.lighting);
  if (fresh("size") && !s.focus)
    $$("[data-seg=size] button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === s.size));
  colours(st);
  moods(st.presets);
}

function colours(st) {
  const s = st.settings, art = st.track && st.track.art,
      k = JSON.stringify([s.palette, s.custom, art, st.colours, st.palettes]);
  if (k === colK || !fresh("custom")
      || $("#customitem").contains(document.activeElement) && document.activeElement.type === "color")
    return;
  colK = k;
  const dots = c => el("span.dots", {}, ...c.map(q => el("i", {style: "background:" + q}))),
      rgb = (st.colours || []).map(c => `rgb(${c})`);
  const opt = (v, name, text, look) => el("button.pal",
      {type: "button", "aria-pressed": s.palette === v, onclick: () => set({palette: v})}, look, el("b", {}, name),
      el("span", {}, text));
  $("#pals").replaceChildren(
    opt("art", "Album cover", "The colours of what is playing",
        el("div.look", {}, art ? el("img", {src: art, alt: ""}) : null,
        dots(s.palette === "art" && rgb.length ? rgb : ["#ff4878", "#ffb547", "#5a96ff"]))),
    opt("auto", "Surprise me", "New colours that fit the music", el("div.look.rainbow")),
    opt("custom", "My own", "Pick up to six colours", el("div.look", {}, dots(s.custom))));
  $("#customitem").hidden = s.palette !== "custom";
  $("#satitem").hidden = s.palette !== "auto";
  const upd = () => set({custom: $$("#customitem input").map(i => i.value), palette: "custom"});
  $("#customitem").replaceChildren(
      ...s.custom.map((v, n) => el("input",
      {type: "color", value: v, "aria-label": t("Colour") + " " + (n + 1), onchange: upd})),
    ...s.custom.length < 6
        ? [el("button.small",
        {type: "button", onclick: () => send({cmd: "set", values: {custom: [...s.custom, "#ffffff"]}})},
        "Add colour")]
        : [],
    ...s.custom.length > 1
        ? [el("button.small",
        {type: "button", onclick: () => send({cmd: "set", values: {custom: s.custom.slice(0, -1)}})}, "Remove last")]
        : []);
  const P = st.palettes || [], max = st.palettes_max, full = P.length >= max;
  $("#palform").hidden = s.palette !== "custom" || full;
  $("#palsaved").hidden = !P.length;
  say($("#palcount"),
      full ? t(`All ${max} places are taken. Delete one to save another.`) : t(`${P.length} of ${max} saved`));
  $("#pallist").replaceChildren(...P.map(p => el("div.saved", {},
    el("button.pal",
        {type: "button",
        "aria-pressed": s.palette === "custom" && JSON.stringify(p.colors) === JSON.stringify(s.custom),
        onclick: () => set({custom: p.colors, palette: "custom"})},
      el("div.strip", {}, ...p.colors.map(c => el("i", {style: "background:" + c}))), el("b", {}, raw(p.name))),
    el("button.del", {
      type: "button", "aria-label": t("Delete") + " " + p.name, onclick: () => {
        if (confirm(t(`Delete "${p.name}"?`)))
          send({cmd: "del_palette", name: p.name});
      }
    }, "×"))));
}

function moods(P) {
  const k = JSON.stringify(P);
  if (k === listK) return;
  listK = k;
  const name = v => (MODES.find(m => Math.abs(m[1] - v) < .02) || [0, 0, pct(v)])[2];
  $("#presets").replaceChildren(...P.map(p => el("button", {
    type: "button", "aria-pressed": p.on, onclick: () => {
      live.touched = {};
      send({cmd: "preset", name: p.name});
    }
  }, p.name)));
  $("#plist")
      .replaceChildren(...P.map(p => el("li", {},
      el("div", {}, p.name,
      el("div.mut", {},
      raw(`${t(name(p.intensity))}, ${t({art: "album colours", auto: "surprise colours", custom: "own colours"}[p.palette])}`))),
    el("button.small", {
      type: "button", "aria-label": t("Delete") + " " + p.name, onclick: () => {
        if (confirm(t(`Delete "${p.name}"?`)))
          send({cmd: "del_preset", name: p.name});
      }
    }, "Delete"))));
}
