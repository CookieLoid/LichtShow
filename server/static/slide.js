// Text that is too long for its place slides slowly to its end and back, so you can still read all of it. Text that fits stands still.
const still = matchMedia("(prefers-reduced-motion: reduce)");      // then the text wraps instead, see style.css
const SPEED = 38, REST = 1.4, FADE = 18;                           // pixels per second, seconds at each end, soft right edge
const runs = new WeakMap();

// e holds one <span> with the text
export function slide(e) {
  stop(e);
  const text = e.firstElementChild, over = text ? text.getBoundingClientRect().width - e.clientWidth : 0;
  if (still.matches || !e.clientWidth || over < 1) return;
  e.classList.add("slides");
  const way = over + FADE, time = way / SPEED + 2 * REST, from = "translateX(0)", to = `translateX(${-way}px)`;
  runs.set(e, text.animate([{transform: from}, {transform: from, offset: REST / time},
    {transform: to, offset: 1 - REST / time}, {transform: to}],
  {duration: time * 1000, iterations: Infinity, direction: "alternate"}));
}

export function stop(e) {
  const run = runs.get(e);
  if (run) run.cancel();
  runs.delete(e);
  e.classList.remove("slides");
}

// for a text that stays on the page: starts again when the text or the room for it changes
export function keepSliding(e) {
  const again = () => slide(e);
  new MutationObserver(again).observe(e, {childList: true, characterData: true, subtree: true});
  new ResizeObserver(again).observe(e);
  still.addEventListener("change", again);
}
