// The one dropdown of the app: every choice shows its name, and underneath what it means or what plays there.
// `label` is the id of the text next to it, or that text itself when nothing on the page says it yet.
import {el, raw} from "./core.js";

export function picklist(id, label, choose) {
  let rows = [], at = 0, val = "";
  const own = /[A-Z ]/.test(label) ? el("span.sr", {id: id + "-lab"}, label) : null, lab = own ? own.id : label;
  const now = el("span.what", {id: id + "-now"}),
      btn = el("button.pick",
      {type: "button", id, "aria-haspopup": "listbox", "aria-expanded": "false", "aria-controls": id + "-list",
      "aria-labelledby": lab + " " + now.id},
      now),
    list = el("ul.menu", {id: id + "-list", role: "listbox", tabIndex: -1, hidden: true, "aria-labelledby": lab}),
        box = el("div.picklist", {}, own, btn, list);
  const open = on => {
    list.hidden = !on;
    btn.setAttribute("aria-expanded", String(on));
    if (on) {
      at = Math.max(0, rows.findIndex(r => r.v === val));
      mark();
      list.focus();
    }
  };
  const mark = () => {
    [...list.children].forEach((e, i) => e.classList.toggle("at", i === at));
    const e = list.children[at];
    if (e) {
      list.setAttribute("aria-activedescendant", e.id);
      e.scrollIntoView({block: "nearest"});
    }
  };
  const pick = i => {
    const r = rows[i];
    open(false);
    btn.focus();
    if (r && r.v !== val) {
      box.fill(rows, r.v);
      choose(r.v);
    }
  };
  btn.onclick = () => open(list.hidden);
  btn.onkeydown = e => {
    if (/^Arrow(Up|Down)$/.test(e.key)) {
      e.preventDefault();
      open(true);
    }
  };
  list.onkeydown = e => {
    const n = {ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: rows.length - 1}[e.key];
    if (n !== undefined) {
      e.preventDefault();
      at = Math.min(rows.length - 1, Math.max(0, n));
      mark();
    }
    else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      pick(at);
    }
    else if (e.key === "Escape") {
      open(false);
      btn.focus();
    } else if (e.key === "Tab") open(false);
  };
  document.addEventListener("click", e => {if (!list.hidden && !box.contains(e.target)) open(false);});
  const show = r => [el("b", {}, r.own ? raw(r.name) : r.name), r.text && el("span.mut", {}, r.text),
      r.mark && el("em", {}, r.mark)];
  box.fill = (r, v) => {
    rows = r;
    val = v;
    now.replaceChildren(...show(rows.find(q => q.v === v) || rows[0] || {name: ""}).filter(Boolean));
    list.replaceChildren(...rows.map((q, i) => el("li", {
      id: id + "-" + i, role: "option", "aria-selected": String(q.v === v), onclick: () => pick(i),
          onpointermove: () => {
        if (at !== i) {
          at = i;
          mark();
        }
      }
    }, ...show(q).filter(Boolean))));
    if (!list.hidden) {
      at = Math.min(at, rows.length - 1);
      mark();
    }
  };
  box.off = no => {
    btn.disabled = no;
    if (no) open(false);
  };
  box.isOpen = () => !list.hidden;
  return box;
}

// The same dropdown behind a text on the same line, for short lists.
export function pickrow(id, title, rows, val, choose) {
  const p = picklist(id, id + "-lab", choose);
  p.classList.add("short");
  p.fill(rows, val);
  return el("div.item.between", {}, el("span", {id: id + "-lab"}, title), p);
}
