// The Settings page, plus the parts the first-time setup shares with it: the bridge, Spotify and the music folder.
import {$, $$, el, api, live, send, set, fresh, msg, cap, icon, t, raw, say, lang, LANGS} from "./core.js";
import {advSwitch} from "./look.js";
import {ask, lock, unlock} from "./lock.js";
import {picklist, pickrow} from "./pick.js";
import * as sound from "./sound.js";

const seg = (k, opts, label) => el("div.seg", {role: "group", "aria-label": label}, ...opts.map(([v, name]) => {
  const b = el("button", {
    type: "button", onclick: e => {
      set({[k]: v});
      [...e.target.parentNode.children].forEach(q => q.setAttribute("aria-pressed", q === e.target));
    }
  }, name);
  b.dataset.k = k;
  b.v = v;
  return b;
}));
const toggle = (k, title, text) => el("label.item.between", {},
    el("span", {}, title, text ? el("span.mut.block", {}, text) : null), Object.assign(el("input.switch", {
  type: "checkbox", onchange: e => {
    if (k === "focus")
      live.touched = {};
    set({[k]: e.target.checked});
  }
}), {sw: k}));
const focusCard = () => el("div.card", {id: "focuscard"},
    toggle("focus", "Focus mode",
    "Everything calm: nothing flashes, soft pastel colours, slow changes and a quiet stage. Turn it off and everything is back as it was."),
  el("p.mut.onlyfocus", {},
      "It starts at Calm. You may choose a higher intensity on the Show page: that moves more, but still never flashes."));
const slider = (k, title, text, min, max, step, fmt, ends) => {
  const o = el("output"), i = el("input", {
    type: "range", id: "s-" + k, min, max, step, oninput: () => {
      i.show();
      set({[k]: +i.value});
    }
  });
  i.sl = k;
  i.show = () => {
    say(o, fmt(+i.value));
    i.setAttribute("aria-valuetext", t(fmt(+i.value)));
    i.style.setProperty("--p", (i.value - min) / (max - min));
    i.style.setProperty("--d", (0 - min) / (max - min));
  };
  return el("div.item", {}, el("div.lab", {}, el("label", {for: "s-" + k}, title), o), i,
      el("div.ends", {}, ...ends.map(q => el("span", {}, q))), el("p.mut", {}, text));
};

// --- parts shared with the setup -------------------------------------------
export function bridge(done) {                 // find, press the button, pair
  const ip = el("input",
      {type: "text", placeholder: "IP address of the bridge", "aria-label": "IP address of the bridge",
      inputMode: "decimal"}),
      found = el("div.row"), note = el("p.mut", {role: "status"});
  const pair = el("button.main", {type: "submit"}, "Pair");
  const search = async () => {
    say(note, "Looking for a bridge on your network…");
    const l = await api("/api/hue/discover").catch(() => []);
    found.replaceChildren(...l.map(a => el("button.small", {type: "button", onclick: () => ip.value = a},
        "Bridge at " + a)));
    if (l.length)
      ip.value = ip.value || l[0];
    say(note,
        l.length ? "Found it. Now press the round button on the bridge, and click Pair within 30 seconds."
        : "No bridge found. You can find its IP address in the Hue app: Settings > My Hue system > your bridge.");
  };
  const f = el("form", {
    onsubmit: async e => {
      e.preventDefault();
      pair.disabled = true;
      say(note, "Pairing…");
      try {
        await api("/api/hue/pair", {ip: ip.value});
        say(note, "Paired!");
        if (done)
          done();
      } catch (x) {
        say(note, x.message || "That did not work");
      }
      pair.disabled = false;
    }
  }, found, el("div.row", {}, ip, el("button", {type: "button", onclick: search}, "Search"), pair), note);
  f.search = search;
  return f;
}

export function area() {                       // which entertainment area; explains how to make one
  const s = picklist("hue-area", "Entertainment area", v => api("/api/hue/area", {id: v}).catch(() => {}));
  const help = el("details", {}, el("summary", {}, "How do I make an entertainment area?"),
      el("ol", {}, el("li", {}, "Open the Hue app on your phone and go to Settings > Entertainment areas."),
      el("li", {},
      "Add an area, choose a room and tick the colour lights you want in the show. Philips allows up to 10 lights in one area, because every light gets its colour up to 50 times a second."),
      el("li", {}, "Drag every light to where it hangs in the room and save."),
      el("li", {}, "Come back here and click Check again.")));
  const box = el("div", {}, s, el("p.mut"), help,
      el("button.small",
      {type: "button", onclick: () => api("/api/hue/area", {id: (live.S.hue.area || "")}).catch(() => {})},
      "Check again"));
  let k = "";
  box.state = h => {
    const q = JSON.stringify([h.areas, h.area]);
    if (q === k)
      return;
    k = q;
    s.fill(h.areas.map(a => ({v: a.id, own: true, name: a.name, text: a.n + " lights"})), h.area);
    s.hidden = !h.areas.length;
    say($("p", box),
        h.areas.length
        ? "The show uses the lights of this area. On the Show page you can switch every light on or off."
        : "The bridge has no entertainment area yet. The show needs one to reach the lights fast enough.");
    help.open = !h.areas.length;
  };
  return box;
}

// step by step, because Spotify wants everybody to register their own app
export function spotify() {
  const uri = location.origin + "/spotify/callback",
      id = el("input",
      {type: "text", placeholder: "Client ID", "aria-label": "Spotify Client ID", maxLength: 32,
      autocomplete: "off"});
  id.value = live.S && live.S.spotify.client_id || "";
  const copy = el("button.small", {
    type: "button", onclick: async () => {
      try {
        await navigator.clipboard.writeText(uri);
        say(copy, "Copied");
      } catch {
        getSelection().selectAllChildren($("code", box));
      }
      setTimeout(() => say(copy, "Copy"), 2000);
    }
  }, "Copy");
  const box = el("form", {
    onsubmit: async e => {
      e.preventDefault();
      location.href = (await api("/api/spotify/login", {client_id: id.value})).url;
    }
  },
    el("ol.steps", {},
      el("li", {}, "Open the ",
          el("a", {href: "https://developer.spotify.com/dashboard", target: "_blank", rel: "noopener"},
          "Spotify developer dashboard"),
          " and sign in with your own Spotify account. You need Spotify Premium."),
      el("li", {}, "Click Create app. Name and description can be anything, for example Licht Show."),
      el("li", {}, "Paste this at Redirect URI and click Add: ", el("span.row", {}, el("code", {}, uri), copy)),
      el("li", {}, "Tick Web API, accept the terms and click Save."),
      el("li", {}, "Copy the Client ID of your new app and paste it here:")),
    el("div.row", {}, id, el("button.main", {}, "Connect")),
    el("p.mut", {},
        "Spotify then asks for your permission. After that your browser may warn about the certificate once more: that is this page itself, on your own network."),
    live.S && live.S.spotify.linked ? el("button.small", {
      type: "button", onclick: async e => {
        const b = e.currentTarget;
        await api("/api/spotify/forget", {});
        id.value = "";
        say(b, "Disconnected");
        b.disabled = true;
      }
    }, "Disconnect the account") : null);
  return box;
}

export function folder(done) {                 // choose the music folder on the server
  const list = el("ul.folders"), at = el("code"), count = el("span.mut");
  let cur = "";
  const go = async p => {
    const d = await api("/api/folders" + (p ? "?path=" + encodeURIComponent(p) : "")).catch(() => null);
    if (!d)
      return;
    cur = d.path;
    at.textContent = d.path;
    say(count,
        d.songs ? `${d.songs} songs right here`
        : d.folders.length ? "Music in the folders below counts too" : "Empty folder");
    list.replaceChildren(...[d.parent !== null
        && el("li", {}, el("button", {type: "button", onclick: () => go(d.parent)}, icon("up"), "Up one folder")),
        ...d.folders.map(f => el("li", {},
        el("button",
        {type: "button",
        onclick: () => go(d.path + (/[\\/]$/.test(d.path) ? "" : d.path.includes("\\") ? "\\" : "/") + f)},
        icon("folder"), raw(f))))].filter(Boolean));
  };
  const box = el("div.picker", {}, el("p", {}, at, " ", count), list, el("div.row", {}, el("button.main", {
    type: "button", onclick: async () => {
      await api("/api/music", {path: cur});
      msg("Got it. I am looking for songs now; you can keep using the show.");
      if (done)
        done();
    }
  }, "Use this folder")));
  box.go = go;
  return box;
}

// --- the page itself --------------------------------------------------------
const advanced = k => k.map(e => (e.classList.add("adv"), e));       // a whole card that Simple leaves out
const card = (title, ...k) => [el("h2", {}, title), el("div.card", {}, ...k)];
const STOP =
    [[0, "Never", "The show keeps waiting for music"], [5, "5 minutes"], [15, "15 minutes"], [30, "30 minutes"],
    [60, "1 hour"]].map(([v, name, text]) => ({v, name, text}));
let theOut, theArea, picker, again, stopAfter;

// Export without keys is the plain button; the arrow next to it holds the rest
const save = (d, name) => {
  const a = el("a",
      {href: URL.createObjectURL(new Blob([JSON.stringify(d, null, 1)], {type: "application/json"})),
      download: name});
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
};

function backup() {
  const close = () => {
    menu.hidden = true;
    more.setAttribute("aria-expanded", "false");
  };
  const pick = (title, text, f) => el("button", {
    type: "button", onclick: () => {
      close();
      f();
    }
  }, el("b", {}, title), el("span.mut", {}, text));
  const menu = el("div.menu", {hidden: true},
    pick("Export with keys",
        "A full copy with your Hue and Spotify connection and the access code, locked with a PIN", () =>
      ask("Export with keys",
          "This file holds the keys to your lights, your Spotify connection and this app, so it is locked with a PIN. Remember it: a lost PIN cannot be recovered. A longer PIN is safer, and still keep the file to yourself.",
          true, "Export",
        async word => save(await lock(await api("/api/export", {what: "keys"}), word), "licht-show-full-copy.json"))),
    pick("Export moods and colours", "To share with someone else",
        async () => save(await api("/api/export", {what: "looks"}), "licht-show-moods.json")));
  const more = el("button.small.more", {
    type: "button", "aria-label": "More ways to export", "aria-expanded": "false", onclick: () => {
      menu.hidden = !menu.hidden;
      more.setAttribute("aria-expanded", String(!menu.hidden));
    }
  }, "▾");
  const load = async e => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    let d;
    try {d = JSON.parse(await f.text());} catch {return msg("This is not a settings file of this app");}
    if (d && d.locked) {
      const file = d;
      d = null;
      await ask("Open the full copy", "This file is locked. Type the PIN you chose when you exported it.", false,
          "Open", async word => {
        d = await unlock(file, word);
        return d ? "" : "That PIN does not open this file";
      });
      if (!d) return;
    }
    if (d && d.keys
        && !confirm(t("This file also holds keys. Your Hue connection and access code will be replaced by the ones in the file. Continue?")))
      return;
    await api("/api/backup", d).then(r =>
        msg(r && r.lost ? "Your settings are back, but some of your own stages did not fit"
        : "Your settings are back"))
        .catch(() => {});
  };
  const box = el("div.row", {},
      el("div.split", {},
      el("a.button.small", {href: "/api/backup", download: "licht-show-settings.json"}, "Export"), more, menu),
    el("label.button.small", {}, "Import",
        el("input", {type: "file", accept: ".json,application/json", className: "hide", onchange: load})));
  box.onkeydown = e => {
    if (e.key === "Escape" && !menu.hidden) {
      close();
      more.focus();
    }
  };
  document.addEventListener("click", e => {if (!box.contains(e.target)) close();});
  return box;
}

export function build(box, rerun) {
  const stopRow = pickrow("stop_after", "Stop the show after silence", STOP, 0, v => set({stop_after: v}));
  stopAfter = $(".picklist", stopRow);
  again = rerun;
  theArea = area();
  picker = folder(() => {
    picker.hidden = true;
    say($("#pick"), "Change folder");
  });
  picker.hidden = true;
  const br = bridge(), code = el("code", {hidden: true});
  const dot = id => el("span.dot", {id});
  box.replaceChildren(el("div.head", {}, el("h1", {}, "Settings"), advSwitch()), focusCard(),
    el("div.columns", {},
      el("div", {},
        ...card("Sound",
          el("div.item", {}, dot("d-snd"), el("span", {id: "srcs"}),
              el("div.row", {}, el("button.cap", {type: "button"}, "Sound of this computer"),
              el("button.mic", {type: "button"}, "Microphone")),
            el("p.mut.capnote", {},
                'For the sound of this computer, choose "Entire screen" and turn on "Also share system audio". No picture is sent.')),
          el("div.item", {id: "outbox"},
              el("div.lab", {}, el("b", {id: "devlab"}, "Listen to this output of your PC")),
              theOut = picklist("device", "devlab", v => set({device: v})),
              el("p", {id: "outline"}, dot("d-out"), el("span", {id: "outnow", role: "status"})),
              el("p.mut", {}, "If you pick an output yourself, it only listens there.")),
          slider("delay_ms", "Speaker delay",
              "Bluetooth speakers play a little late. Play music on your PC, open this page on your phone, hold it near the speaker and press the button.",
              0, 1500, 10, v => v + " ms", ["None", "1.5 seconds"]),
          el("div.item.flush", {},
              el("button", {type: "button", id: "calib", onclick: calibrate}, "Measure it for me"),
              el("p.mut", {id: "calibtxt", role: "status", hidden: true})),
          el("div.adv", {},
              slider("latency_ms", "Light earlier or later",
              "If the light comes after the beat, slide to the right.", -300, 600, 10,
              v => v ? Math.abs(v) + " ms " + (v > 0 ? "earlier" : "later") : "Right on the beat",
              ["Later", "Earlier"])),
          el("div.item.adv", {}, el("div.lab", {}, el("b", {}, "Listen to first, when both are on")),
              seg("source", [["auto", "Auto"], ["pc", "PC"], ["gsm", "Microphone"]], "Preferred sound"))),
        ...card("Music folder",
          el("div.item", {},
              el("p.mut", {},
              "Songs in this folder are analysed before you play them, so the show knows every build-up and drop. Folders inside it count too. A folder named after a genre helps, but it is not needed."),
            el("p", {}, icon("folder"), " ", el("code", {id: "music"})), el("p", {id: "libstat", role: "status"}),
            el("div.row", {}, el("button", {
              type: "button", id: "pick", onclick: e => {
                picker.hidden = !picker.hidden;
                say(e.target, picker.hidden ? "Change folder" : "Close");
                if (!picker.hidden)
                  picker.go();
              }
            }, "Change folder"),
                el("button", {type: "button", onclick: () => api("/api/library/scan", {}).catch(() => {})},
                "Look for new songs")),
                picker))),
      el("div", {},
        ...card("Philips Hue", el("div.item", {}, dot("d-hue"), el("span", {id: "hstat", role: "status"})),
            el("div.item", {id: "harea"}, theArea), el("details.item", {
          id: "pairitem", ontoggle: e => {
            if (e.target.open)
              br.search();
          }
        }, el("summary", {}, "Pair a bridge"), br)),
        ...card("Spotify", el("div.item", {}, dot("d-sp"), el("span", {id: "spstat", role: "status"})),
          toggle("remember", "Remember songs", "What I hear is saved and gets better every time you play the song."),
          toggle("lookup", "Look up genres online",
              "Finds the exact genre, such as progressive rock. Sends only song, album and artist to iTunes and MusicBrainz."),
          toggle("lyrics", "Pictures from the lyrics",
              "When a song sings of rain, stars or a waterfall, the LED wall shows it for a moment. The title always counts; turn this on to look up the lyrics too. Sends only song, artist and length to LRCLIB, and keeps only which picture comes when, never the words."),
          el("details.item", {
            id: "splink", ontoggle: e => {
              if (e.target.open && e.target.children.length < 3)
                e.target.append(spotify());
            }
          }, el("summary", {}, "Connect an account"),
              el("p.mut", {},
              "Only needed when Spotify plays on your phone or another device. On your PC, Windows already tells the app which song plays.")),
          el("div.adv", {},
              toggle("spotify_data", "Use Spotify's own analysis",
              "Only with Spicetify, and only for songs the app has not heard yet. Off means the app relies on what it hears itself."))),
        ...card("Automatic",
          toggle("autostart", "Start when music plays",
              "Stop the show yourself and it stays off until the music has stopped too."),
          stopRow,
          el("div.item", {}, el("div.lab", {}, el("b", {}, "When no music plays")),
              seg("idle", [["glow", "Soft glow"], ["dim", "Very dim"], ["off", "Dark"]], "When no music plays"))),
        ...card("This app",
          language("lang"),
          el("div.item", {}, el("b", {}, "Saved analyses"), el("p.mut", {id: "store"}),
            el("div.row", {},
                wipe("files", "Clear my music files",
                "Clear the analyses of your own music files? Your music stays where it is, and the app starts analysing it again right away. With many songs that takes a while."),
              wipe("heard", "Clear learned songs",
                  "Clear everything the app learned while you listened? It learns a song again the next time you play it."))),
          el("div.item", {}, el("b", {}, "Back up"),
              el("p.mut", {},
              "Export saves your settings, moods and colours in one file, without keys or passwords. Import puts them back."),
              backup()),
          el("div.item", {}, el("b", {}, "Privacy"),
              el("p.mut", {}, "Everything stays on your own device. The maker of this app receives nothing: no account, no statistics, no trackers."),
              el("p.row", {}, paper("PRIVACY.md", "Privacy Policy"), paper("TERMS.md", "Terms of Use")))))),
    ...advanced(card("Technical",
      el("div.tech", {},
        el("div", {},
          toggle("debug", "Debug",
              "Shows everything the algorithm measures and decides on the Show page, as it happens. Handy to find out why the lights do something."),
          el("div.item.between", {},
              el("span", {}, "Setup guide",
              el("span.mut.block", {}, "Walks you through the lights, the sound and Spotify again.")),
              el("button.small", {type: "button", onclick: () => again()}, "Run it again")),
          el("div.item", {}, el("b", {}, "Use it on your phone"),
              el("p.mut", {}, "Open ", el("code", {}, location.origin),
              " on the same network, accept the warning about the certificate, and enter the access code. Add the page to your home screen to use it like an app."),
            el("div.row", {}, el("button.small", {
              type: "button", onclick: async e => {
                if (code.hidden)
                  code.textContent = (await api("/api/access")).code;
                code.hidden = !code.hidden;
                say(e.target, code.hidden ? "Show access code" : "Hide access code");
              }
            }, "Show access code"), code))),
        el("div", {},
            el("div.item", {}, el("dl", {id: "about"}),
            el("div.row", {}, el("button.small", {type: "button", onclick: copyAbout}, "Copy these details")),
            el("p.mut", {}, "Handy when you report a problem. There are no keys or passwords in it.")))))));
}

const paper = (file, name) => el("a", {href: "https://github.com/CookieLoid/LichtShow/blob/main/" + file,
  target: "_blank", rel: "noopener noreferrer", referrerPolicy: "no-referrer"}, name);

export const language = id => pickrow(id, "Language", LANGS.map(([v, name]) => ({v, own: true, name})), lang,
    v => set({lang: v}));
const wipe = (what, title, ask) => el("button.small", {
  type: "button", onclick: async e => {
    if (!confirm(t(ask))) return;
    const b = e.currentTarget;
    b.disabled = true;
    try {
      await api("/api/clear", {what});
      msg("Cleared");
    } catch {}
    b.disabled = false;
    about();
  }
}, title);

// --- technical details ------------------------------------------------------
let facts = [];
const span = s => s < 3600 ? Math.round(s / 60) + " min"
    : s < 172800 ? Math.floor(s / 3600) + " h " + Math.round(s % 3600 / 60) + " min"
    : Math.round(s / 86400) + " " + t("days");
const size = b => b >= 5e6 ? (b / 1e9).toFixed(2) + " GB" : (b / 1e6).toFixed(1) + " MB";

export async function about() {
  const a = await api("/api/about").catch(() => null), st = live.S;
  if (!a || !st) return;
  $("#store").textContent =
      [`${t(a.files + " music files")} (${size(a.size.files)})`,
      `${t(a.heard + " learned songs")} (${size(a.size.heard)})`, t(a.genres + " genres looked up"),
      t((a.lyrics || 0) + " songs with lyric pictures")].join(", ")
      + ". " + t(`Everything together takes up ${size(a.size.all)}.`);
  facts = [["Version", a.version], ["Analysis", a.analysis], ["Address", location.origin],
      ["Server IP", location.hostname], ["Hue Bridge IP", a.bridge || "-"],
      ["Lights in the show", st.hue.lamps.filter(l => l.on).length + " / " + st.hue.lamps.length],
  ["PC program", st.agent ? st.agent.dev || t("connected") : t("not running")], ["Running for", span(a.uptime)],
      ["Data folder", a.data], ["Python", a.python]];
  $("#about").replaceChildren(...facts.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, raw(v)))));
}

async function copyAbout() {
  try {
    await navigator.clipboard.writeText("Licht Show\n" + facts.map(f => f.join(": ")).join("\n") + "\n"
        + navigator.userAgent);
    msg("Copied");
  } catch {
    getSelection().selectAllChildren($("#about"));
  }
}

let calibMic = false, calibOn = false, outK = "";

async function calibrate() {
  if (!sound.has("mic")) {
    await sound.start("mic");
    if (!sound.has("mic")) return;
    calibMic = true;
  }
  send({cmd: "calibrate"});
  setTimeout(() => calibOn = true, 1000);
}

const PROG = a => /^voicemeeter/.test(a) ? t("Voicemeeter (everything mixed)") : cap(a);
export const HUE = h =>
    ({streamt: "Connected, your lights follow the show", klaar: "Connected, the show is off",
    simulatie: "Simulation, no real lights"}[h.status]
    || cap(h.status));
export const heard = st => st.source
    ? t("Listening to "
    + (st.source === "pc"
    ? (st.agent && st.agent.app && st.agent.app !== "mix" ? cap(st.agent.app) + " on your PC" : "your PC")
    : "the microphone"))
    + (st.source === "pc" && st.agent && st.agent.dev ? ` (${st.agent.dev.split(" (")[0]})` : "")
  : t(st.connected.pc || st.connected.gsm ? "Connected, but it is silent" : "No sound coming in");

export function state(st) {
  const s = st.settings, L = st.library, c = st.calib, busy = !!c && c.state === "bezig",
      dot = (id, on) => $(id).classList.toggle("on", !!on);
  $$("button[data-k]").forEach(b => {
    if (fresh(b.dataset.k))
      b.setAttribute("aria-pressed", s[b.dataset.k] === b.v);
  });
  $$("#p-set input").forEach(i => {
    if (i.sw && fresh(i.sw))
      i.checked = !!s[i.sw];
    if (i.sl) {
      if (fresh(i.sl))
        i.value = s[i.sl];
      i.show();
    }
  });
  if (fresh("stop_after") && !stopAfter.isOpen()) stopAfter.fill(STOP, s.stop_after);
  $("#srcs").textContent = heard(st);
  say($("#hstat"), HUE(st.hue));
  say($("#spstat"),
      st.spotify.pc ? "Following Spotify on your PC, through Windows"
      : {gekoppeld: "Connected"}[st.spotify.status] || cap(st.spotify.status));
  dot("#d-snd", st.source);
  dot("#d-hue", /^(streamt|klaar|simulatie)$/.test(st.hue.status));
  dot("#d-sp", st.spotify.pc || st.spotify.linked && st.spotify.status === "gekoppeld");
  $("#harea").hidden = !st.hue.paired && !st.hue.areas.length;
  theArea.state(st.hue);
  // done once during setup: after that these live under Advanced, unless something still has to be connected
  $("#pairitem").classList.toggle("adv", st.hue.paired);
  $("details", theArea).classList.toggle("adv", st.hue.areas.length > 0);
  $("#splink").classList.toggle("adv", st.spotify.linked && $("#relink").hidden);
  $("#music").textContent = st.music.path || t("No folder chosen");
  $("#libstat").textContent = (st.music.path && !st.music.ok ? t("I can't open this folder.") + " " : "")
      + t(L.count + (L.count === 1 ? " song analysed" : " songs analysed")) + (L.busy ? ", " + t(L.busy) : "");
  $("#calibtxt").hidden = !c;
  if (c) say($("#calibtxt"), c.text);
  $("#calib").disabled = busy;
  if (calibOn && c && !busy) {
    calibOn = false;
    if (calibMic) {
      calibMic = false;
      sound.stop("mic");
    }
  }          // switch the microphone off again if we switched it on
  outputs(st);
}

function outputs(st) {
  const a = st.agent, pick = st.settings.device;
  say($("#outnow"),
      !a
      ? "The PC program is not running. Start agent\\start.bat on your Windows PC and it sends the sound of that PC, also when this page is closed."
      :
    a.state === "bezet" ? `Another program has exclusive use of ${a.dev}, so I hear nothing.`
        : a.state === "weg" ? `${a.dev} was not found. Is the device turned on?` :
      a.app === "mix" ? `Listening now: ${a.dev}, several programs together`
          : a.app ? `Listening now: ${a.dev}, ${cap(a.app)}` : `Listening now: ${a.dev}`);
  $("#d-out").classList.toggle("on", !!a && a.state === "ok");
  const outs = a ? [...a.outs].sort((x, y) => !!y.apps.length - !!x.apps.length) : [];
  if (pick && !outs.some(o => o.name === pick))
    outs.push({name: pick, apps: []});       // your choice stays visible, also while the PC is off
  theOut.off(!a);
  if (theOut.isOpen() || !fresh("device"))
    return;       // an open list must not change under your hands
  const live = a && a.state === "ok" ? a.dev : "", k = JSON.stringify([outs, pick, live]);
  if (k === outK)
    return;
  outK = k;
  theOut.fill([{v: "", name: "Automatic (recommended)", text: "Follows Spotify, or whichever program is playing"},
  ...outs.map(o =>
      ({v: o.name, name: o.name,
      text: o.apps.length ? o.apps.map(PROG).join(", ") : a ? "No sound right now" : "Your PC is not connected",
      mark: o.name === live && "Listening"}))],
      pick);
}
