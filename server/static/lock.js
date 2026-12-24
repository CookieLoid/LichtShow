// Locks a full copy with a PIN, here in the browser: the PIN never leaves this page.
// AES-256-GCM, with a key made from the PIN by PBKDF2-SHA256. A PIN has few combinations, so every guess is made slow
// on purpose.
// A wrong PIN or a changed file does not open.
import {$, el, say} from "./core.js";
const ROUNDS = 2000000, LEAST = 6, A = "licht-show locked copy v1";
const b64 = b => {
  let s = "";
  for (const x of new Uint8Array(b)) s += String.fromCharCode(x);
  return btoa(s);
};
const raw = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

async function key(word, salt, rounds) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(word.normalize("NFC")), "PBKDF2", false,
      ["deriveKey"]);
  return crypto.subtle.deriveKey({name: "PBKDF2", hash: "SHA-256", salt, iterations: rounds}, base,
      {name: "AES-GCM", length: 256}, false, ["encrypt", "decrypt"]);
}

const box = iv => ({name: "AES-GCM", iv, additionalData: new TextEncoder().encode(A)});

export async function lock(d, word) {
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt(box(iv), await key(word, salt, ROUNDS),
      new TextEncoder().encode(JSON.stringify(d)));
  return {app: "licht-show",
      locked: {method: "AES-256-GCM, PBKDF2-SHA256", rounds: ROUNDS, salt: b64(salt), iv: b64(iv), data: b64(data)}};
}

export async function unlock(d, word) {        // null when it does not open
  try {
    const q = d.locked, n = q.rounds;
    if (!Number.isInteger(n) || n < 100000 || n > 5000000)
      return null;       // a strange file must not freeze the page
    return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt(box(raw(q.iv)),
        await key(word, raw(q.salt), n), raw(q.data))));
  } catch {return null;}
}

// Asks for a PIN. work(word) returns a text when something is wrong; the window then stays open.
export function ask(title, text, twice, go, work) {
  return new Promise(done => {
    const field = (label, auto) => {
      const i = el("input.pin", {
        type: "password", inputMode: "numeric", autocomplete: auto, maxLength: 32, oninput: () => {
          i.value = i.value.replace(/\D/g, "");
        }
      });
      return [el("label.field", {}, label, i), i];
    };
    const [l1, one] = field("PIN", twice ? "new-password" : "off"),
        [l2, two] = twice ? field("PIN again", "new-password") : [null, null];
    const err = el("p.err", {role: "alert"}), ok = el("button.main", {type: "submit"}, go),
        no = el("button", {type: "button", onclick: () => w.close()}, "Cancel");
    const w = el("dialog", {"aria-label": title}, el("form", {
      onsubmit: async e => {
        e.preventDefault();
        say(err, "");
        if (twice && one.value.length < LEAST) {
          say(err, "Use at least 6 digits. A longer PIN is safer.");
          return one.focus();
        }
        if (twice && one.value !== two.value) {
          say(err, "The two PINs are not the same");
          return two.focus();
        }
        if (!one.value) return one.focus();
        ok.disabled = true;
        say(ok, "One moment");
        let bad;
        try {bad = await work(one.value);} catch (x) {bad = x.message || "That did not work";}
        ok.disabled = false;
        say(ok, go);
        if (bad) {
          say(err, bad);
          one.select();
        } else {
          w.result = true;
          w.close();
        }
      }
    }, el("h2", {}, title), el("p.mut", {}, text), l1, l2, err, el("div.row", {}, ok, no)));
    w.onclose = () => {
      one.value = "";
      if (two) two.value = "";
      w.remove();
      done(!!w.result);
    };
    document.body.append(w);
    w.showModal();
    one.focus();
  });
}
