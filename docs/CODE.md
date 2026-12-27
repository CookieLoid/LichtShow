# How the code works

For anyone who wants to change something. Python runs the server, plain JavaScript the page; there is no build step. Every
file starts with a line that says what it does, and lines are at most 120 characters long.

## The road from sound to light

```
sound (PC program or phone) ──> features.py   21 numbers, 50 times a second
                                    │
         known song ────────────────┼──────────────── unknown song
   library.py: what the analysis    │         hearing.py: tempo, build-ups and
   of the whole song says about now │         drops by ear, moment by moment
                                    ▼
                    a Cue (tuning.py): everything about this moment
                     genre.py adds how wild the show may be (heat)
                                    ▼
                    show.py: one colour per lamp, 50 times a second
              glow.py (calm)  ·  flashes.py (hits)  ·  builds.py (build-up, drop)
                                    ▼
              lamps.py: limits that protect eyes and lamps ──> hue.py
```

`core.py` runs this loop. `following.py` works out which song plays and where in it we are, `page.py` talks to the page.

## Where do I change...?

| I want to change | Look in |
|---|---|
| a default setting, a mood, or what values a setting may have | `server/config.py` |
| how wild each mode is, and all sliders under Advanced | `MODES`, `TUNE` and `allowed` in `server/tuning.py` |
| how strong a hit must be before a lamp flashes | `CHOOSE_W` and `CHOOSE_C` in `server/tuning.py`, `scores` in `server/flashes.py` |
| how calm music glows | `server/glow.py` |
| what a build-up, the hush before a drop, or the drop itself looks like | `server/builds.py` |
| the highest flash rate | `LAMP_HZ` and `FlashLimiter` in `server/lamps.py` |
| how energetic a genre is, or which names belong to it | `server/genre.py` |
| when something counts as calm, build-up or drop in a known song | `server/structure.py` |
| the same for a song nobody knows yet | `server/hearing.py`, `server/klap.py` (is this really the drop?) |
| the forecast: roughly when something big comes, and on which beat | `server/ahead.py` and `server/turns.py`, `server/coming.py` |
| what counts as special in a song, and how special | `server/marks.py` |
| the moving picture under the hits, and the dark around a strobe | `server/picture.py` |
| music that speeds up or slows down | `server/drift.py` (whole song), `_sliding` in `server/hearing.py` (by ear) |
| how many flashes a part gets | `sparse` in `server/flashes.py` |
| from which weight a drop is a big one | `SMALL` in `server/tuning.py`, `weights` in `server/marks.py` |
| what the lights do with such a special moment | `server/accents.py` |
| how much darker a quiet part burns than a full one | `shape` in `server/show.py` |
| how dubstep bounces | `server/bounce.py` |
| how a song nobody can name is recognised as dubstep | `Sniff` in `server/bounce.py` |
| calm, full and dropping parts of dubstep | `server/surge.py` |
| how much memory the server keeps | `server/memory.py`, and `tidy` and `RECENT` in `server/library.py` |
| why the same sums cost less work here than in numpy | `quantile` in `server/maths.py`; `tests/test_quick.py` guards that the answer stays the same |
| when lasers join in, and which figure they draw | `server/laserist.py` (when), `server/laser.py` (figures) |
| how the spots on the stage move | `server/motion.py` |
| who plays on the stage | `server/band.py` (who), `server/static/act.js` and `orchestra.js` (drawing) |
| the LED block and the crowd of a stage seen from above | `server/static/block.js` and `masses.js` |
| a stage, or a part to build stages from | `server/static/stages.js`, `decor.js`, and `KINDS` in `server/stages.py` |
| the pictures on the LED wall | `server/static/fx.js` and `pics.js`, words in `server/lyrics.py` |
| a text or a translation | `server/static/words.js` |
| what the PC program listens to | `agent/pc.py` (`sound.pyw` runs it without a window, `install-sound.ps1` installs it) |
| how a long title slides | `server/static/slide.js` |
| who the artists of a song are, and what a title or artist links to | `server/credits.py`, `server/static/links.js` |

### Add a laser figure

Write a method `f_yourname(self, cue, at)` in `server/laser.py`, next to the others, and give it a place in the menus of
`server/laserist.py`. The tests check that a real scanner could draw it. A movement for the spots works the same way in
`server/motion.py`.

### Add a setting

1. Give it a default in `config.py` (`LOOK` if a mood should remember it, otherwise `DEFAULTS`) and allow it in `clean`.
2. Use it on the server as `s["yourname"]`.
3. Put it on the page in `static/look.js` or `static/settings.js`, and add its text to `words.js`.

## Good to know

- **Songs are analysed once.** Did you change `analysis.py`, `rhythm.py`, `structure.py` or `genre.py` in a way that gives
  other results? Then raise `REV` in `library.py`: the server analyses every stored song again. `tests/test_code.py` reminds you.
- **`heat`** (0 to 1) decides how wild the show may be. Below `GENTLE` nothing flashes at all.
- **Chance has a seed.** Give `Show(1)` the same cues twice and you get the same light twice; the tests lean on that.
- The `.npz` files hold small trained networks and numbers learned from songs, never music.

## Trying it out

`SIMULATE=1` runs the server without lamps: the stage on the page shows what they would do. `PLAIN_HTTP=1` and
`DATA_DIR=some-folder` make that easy on your own computer:

```powershell
$env:SIMULATE = 1; $env:PLAIN_HTTP = 1; $env:DATA_DIR = "$PWD\try"; python server/app.py
```

Then run the tests: `python -m unittest` in the `tests` folder. They need the packages from `server/requirements.txt` (on Windows
`server/requirements-windows.txt`) and `openssl`.
