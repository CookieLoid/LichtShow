// First-time setup: one question at a time. Everything here can also be changed later under Settings.
import {$, el, live, send, set, icon, t as tr, say, lang, LANGS} from "./core.js";
import {modeButtons, marks} from "./look.js";
import {Spectrum, Stage} from "./stage.js";
import {bridge, area, spotify, folder, heard, language, HUE} from "./settings.js";

let step = -1, theArea, spec, show, auto = false;
const PIC =
    '<svg viewBox="0 0 120 120" aria-hidden="true"><rect x="8" y="8" width="104" height="104" rx="22" fill="#e8eaf0"/><g fill="#5a96ff"><circle cx="42" cy="27" r="2.6"/><circle cx="54" cy="27" r="2.6"/><circle cx="66" cy="27" r="2.6"/><circle cx="78" cy="27" r="2.6"/></g><circle cx="60" cy="66" r="20" fill="#dde1e9" stroke="#b4bbc9" stroke-width="2"/><circle class="beat" cx="60" cy="66" r="20" fill="none" stroke="#f0a020" stroke-width="4"/></svg>';
const STEPS = [
  ["Start", () => [
    language("wlang"),
    el("h1", {}, "Let's make your lights dance"),
    el("p", {},
        "This app listens to your music, works out where it is heading, and plays your Philips Hue lights to it. Setting it up takes about five minutes."),
    el("ul.need", {}, el("li", {}, icon("check"), "A Philips Hue Bridge with a few colour lights"),
        el("li", {}, icon("check"), "Music: on your PC, on Spotify, or simply in the room"),
        el("li", {}, icon("check"), "Your phone with the Hue app, for one step")),
    el("div.note", {}, el("b", {}, "Is anyone sensitive to flashing light?"),
        el("p", {},
        "Quick flashes can trigger a seizure in people with photosensitive epilepsy. You can switch all flashing off, now or later."),
      el("label.between", {}, "Allow flashing lights",
          el("input.switch",
          {type: "checkbox", id: "wstrobe", checked: live.S ? live.S.settings.strobe : true,
          disabled: !!(live.S && live.S.settings.focus), onchange: e => set({strobe: e.target.checked})})))]],
  ["Lights", () => {
    const b = bridge(), pic = el("div", {id: "wpic"});
    pic.innerHTML = PIC;
    theArea = area();
    if (!live.S.hue.paired)
      b.search();
    return [el("h1", {}, "Connect your Hue Bridge"),
        el("p", {},
        "Make sure the bridge is switched on and on the same network as this server. You will need its round button in a moment."),
        pic, b, el("p", {id: "whue", role: "status"}),
        el("div", {id: "warea"}, el("h2", {}, "Which lights join in?"), theArea)];
  }],
  ["Sound", () => {
    const c = el("canvas.spec");
    spec = new Spectrum(c);
    return [el("h1", {}, "How can I hear your music?"),
        el("p", {}, "Pick one. You can use another one any time. Play some music and watch the bars."), c,
        el("p", {id: "wsound", role: "status"}),
    el("div.choices", {},
      el("div", {}, el("b", {}, "Music on a Windows PC"),
          el("p.mut", {},
          "Best choice. Copy the agent folder to that PC and start start.bat. It keeps working when this page is closed.")),
      !navigator.mediaDevices?.getDisplayMedia ? null
          : el("div", {}, el("b", {}, "Music on this computer"),
          el("p.mut", {},
          "Works in Chrome or Edge while this page is open. Choose Entire screen and turn on Also share system audio."),
          el("button.cap", {type: "button"}, "Share sound")),
      el("div", {}, el("b", {}, "Music in the room"),
          el("p.mut", {}, "Uses the microphone of this phone or laptop. Put it near the speaker."),
          el("button.mic", {type: "button"}, "Use microphone")))];
  }],
  ["Spotify",
      () => [el("h1", {}, "Connect Spotify"),
      el("p", {},
      "Optional, and only needed when Spotify plays on your phone or another device. On a Windows PC with the PC program running, the title, cover and player buttons work without it."),
  live.S.spotify.linked ? el("p.ok", {}, icon("check"), "Spotify is connected") : spotify()]],
  ["Music", () => {
    const f = folder(() => go(step + 1));
    f.go();
    return [el("h1", {}, "Do you have your own music files?"),
        el("p", {},
        "Optional. Songs in this folder are analysed ahead of time, so the show knows every build-up and drop before it comes. The folder must be on the server."),
        f];
  }],
  ["Style", () => {
    const m = el("div.modes");
    modeButtons(m, true);
    marks();
    return [el("h1", {}, "Choose the intensity"),
        el("p", {}, "The music always leads: a ballad stays calm in every step. This sets how far the show may go."),
        m];
  }],
  ["Ready", () => {
    const c = el("canvas.stage");
    show = new Stage(c, true);
    return [el("h1", {}, "You're all set"), c,
        el("p", {},
        "Play some music and start the show. A song I have never heard gets better the more you play it."),
    el("label.between.card", {}, el("span", {}, "Start by itself when music plays"),
        el("input.switch",
        {type: "checkbox", checked: live.S.settings.autostart, onchange: e => set({autostart: e.target.checked})})),
    el("button.big", {
      type: "button", onclick: () => {
        close();
        set({running: true});
      }
    }, "Start the show")];
  }],
];

export function go(n) {
  const box = $("#setup");
  step = n;
  spec = theArea = show = null;
  sessionStorage.setItem("setup", n);
  box.hidden = false;
  $("#app").inert = $("#bar").inert = true;
  const last = n === STEPS.length - 1, body = el("div.page", {}, ...STEPS[n][1]());
  box.replaceChildren(el("div.sheet", {},
    el("ol.dots", {"aria-label": tr(`Step ${n + 1} of ${STEPS.length}`)},
        ...STEPS.map(([q], i) => el(i < n ? "li.done" : i === n ? "li.now" : "li", {}, q))),
        body,
    el("div.foot", {},
        n ? el("button", {type: "button", onclick: () => go(n - 1)}, "Back")
        : el("button", {type: "button", onclick: close}, "Skip setup"),
        last ? null : el("button.main", {type: "button", id: "wnext", onclick: () => go(n + 1)}, "Next"))));
  box.scrollTo(0, 0);
  state(live.S);
  const h = $("h1", body);
  h.tabIndex = -1;
  h.focus({preventScroll: true});
}

function close() {
  step = -1;
  spec = show = null;
  sessionStorage.removeItem("setup");
  send({cmd: "setup", done: true});
  $("#setup").hidden = true;
  $("#app").inert = $("#bar").inert = false;
}

export function state(st) {
  if (!st) return;
  if (step < 0) {
    if (auto || st.setup && sessionStorage.getItem("setup") === null) return;
    auto = true;
    // also continues here after the visit to Spotify
    return go(Math.min(+sessionStorage.getItem("setup") || 0, STEPS.length - 1));
  }
  const name = STEPS[step][0], next = $("#wnext");
  let ok = true;
  if (name === "Lights") {
    $("#wpic").hidden = st.hue.paired;
    say($("#whue"), st.hue.paired ? HUE(st.hue) : "");
    $("#warea").hidden = !st.hue.paired;
    theArea.state(st.hue);
    ok = st.hue.paired && st.hue.areas.length;
  } else if (name === "Sound") {
    $("#wsound").textContent = (st.source ? tr("I can hear it!") + " " : "") + heard(st);
    ok = !!st.source;
  }
  else if (name === "Spotify") ok = st.spotify.linked;
  else if (name === "Music") ok = !!st.library.count;
  if (next) {
    say(next, ok ? "Next" : "Skip for now");
    next.classList.toggle("main", ok);
  }         // skipping is fine, but it is not the main road
}

export const frame = m => {
  if (spec && m.sp)
    spec.set(m.sp, m.k);
  if (show && m.lamps)
    show.push(m.lamps, m.fx, m.sp);
};
export const draw = now => {
  if (spec) spec.draw(now);
  if (show) show.draw(now);
};
