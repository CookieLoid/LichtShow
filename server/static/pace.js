// Does this computer keep up? A slow one, without a graphics card for example, gets fewer layers in the soft light. The picture itself always stays as
// sharp as the screen.
const pace = {lite: false, slow: 0, fast: 0, tries: 0};

export const lite = () => pace.lite;

export const sharp = () => Math.min(devicePixelRatio || 1, 2);

export function keepUp(dt) {
  if (dt > 600) return;                   // a page that was hidden says nothing
  pace.slow = Math.max(0, pace.slow + (dt > 28 ? dt : -2 * dt));
  pace.fast = dt < 20 ? pace.fast + dt : 0;
  if (!pace.lite && pace.slow > 2000) {
    pace.lite = true;
    pace.slow = pace.fast = 0;
  } else if (pace.lite && pace.fast > 8000 * 2 ** pace.tries) {
    pace.lite = false;
    pace.tries++;                         // each time it waits longer, so it never keeps going back and forth
    pace.slow = pace.fast = 0;
  }
}
