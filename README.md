# Licht Show

Makes your Philips Hue lights play along with your music: calm songs glow, dance music gets build-ups, drops and strobes. A small server at
home does the work. You control it from a web page on your PC, tablet or phone.

![The Show page: a stage that plays what the lights do](docs/show.jpg)

**Flashing light:** quick flashes can trigger a seizure in people with photosensitive epilepsy. The setup guide asks about it, and you can
switch all flashing off at any time. See [Flashing light](#flashing-light).

## Install

**Windows:** download [install-lichtshow.bat](https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.bat) (right-click the link and choose *Save link as*; a normal click only shows the text) and double-click it. It does the rest and opens the page.

**NAS or server:** with Docker, `docker compose up -d --build`. See [On a server with Docker](#on-a-server-with-docker).

On your own PC is the easiest. On a server the show is always ready, also when your PC is off.

## What you need

- A Philips Hue Bridge and at least one colour light. One entertainment area holds up to 10 lights: that is a limit of Philips for the fast stream the show needs, not of this app.
- A Windows 10 or 11 PC, or a computer that stays on and runs Docker, such as a NAS, a mini PC or a Raspberry Pi 4 or newer.
- Music: from your PC, from Spotify, or simply playing in the room.

## More about installing

### On your Windows PC

Prefer one line? Paste this in PowerShell; it does exactly the same:

```powershell
irm https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1 | iex
```

- **What it does:** it downloads this project into a folder called `Licht Show` in your user folder (about 200 MB with its components), makes shortcuts in the Start menu and on your desktop, and asks whether to start with Windows. If Python is missing, it asks before installing it. It needs no administrator rights.
- **Windows warns about the file.** That is because it isn't signed: a certificate costs money every year, and this is a hobby project. In the blue window choose *More info > Run anyway*; in "Open file", choose *Run*. Your browser may ask whether to keep the file. The warning says nothing about what is in the file, so look for yourself: both [the small file](install-lichtshow.bat) and [the installer it fetches](install-lichtshow.ps1) are readable text. If Smart App Control blocks the file without a choice, you can try the PowerShell line; Smart App Control may still stop parts of the app.
- **Use:** start *Licht Show* from the Start menu and keep its window open; closing it stops the show. *Licht Show with phone or tablet* also lets other devices on your network open the page; without it, only this PC can.
- **Update:** *Update Licht Show* in the Start menu. Your settings and learned songs stay. If the download fails, the version you have keeps working.
- **Remove:** *Uninstall Licht Show* in the Start menu. It asks whether your settings and learned songs go too.
- **Start with Windows** off again: Windows Settings > Apps > Startup.
- **Problems?** Look in the `log` folder inside `Licht Show`. If port 8443 is taken, the app says so and uses 8543 for that time; `start-windows.bat -Port 9443` chooses another.

Rather not install anything? Choose **Code > Download ZIP** on GitHub, unpack it and double-click `start-windows.bat`. Everything then stays in that folder, and `start-windows.bat -Update` updates it.

### On a server with Docker

1. Put this folder on your server.
2. In `docker-compose.yml`, point the `/music` line to your own music folder, or leave it as it is if you have none. It is only read, never changed.
3. Start it, and read the access code in the log:

```
docker compose up -d --build
docker compose logs lichtshow
```

4. Open `https://<ip-of-your-server>:8443` and enter the code. The browser warns about the home-made certificate; that is normal here.

A setup guide then takes you through the lights, the sound, Spotify, your music folder and the style. It takes about five minutes, and you can
run it again under Settings.

Don't open port 8443 to the internet.

### TrueNAS with Dockge

1. Find Dockge's stacks folder (setting `DOCKGE_STACKS_DIR`, for example `/mnt/tank/stacks`) and copy this folder into it as `lichtshow`.
2. Build it through System > Shell, with your own path:

```
cd /mnt/tank/stacks/lichtshow
sudo docker compose up -d --build
sudo docker logs lichtshow
```

3. In Dockge, choose "Scan Stacks Folder". From then on you can start, stop and read the log there.

Repeat step 2 after every update of the code. Dockge's Update button only fetches images from the internet.

## The page

- **Show:** a stage that plays what your lights do. The spots and the LED wall take their colour and brightness from your real lights. Below it is a list of your lights; tap one to switch it on or off, and the show spreads over the rest. It works with one light and with twenty.
- **Songs:** everything the app has analysed, sorted the way the algorithm sees it: how energetic, how danceable, how many build-ups, how fast. Tap a song to see its course.
- **Look:** the intensity, which colours (you can save up to twelve sets of your own), how bright, and moods to save. Small pictures show what each setting does; the four intensity buttons show the real algorithm with the music of that moment.
- **Settings:** sound, music folder, lights, Spotify, automatic start and stop, and a backup: **Export** leaves out all keys, and the arrow next to it makes a full copy with your Hue and Spotify connection, encrypted in your browser with a PIN you choose (AES-256). Learned songs are not part of it.

**Style of the lights** decides how the same music looks. *Free* gives every light its own part, in all the colours of the song. *Festival* works like the main stage
of a big festival at night: a song is one colour, with a neighbour beside it. Lights work in groups that hold a picture for a whole phrase, quiet parts are nearly dark,
and everything is held back for the drop, where nearly white light bursts out of the middle over a contrasting colour. What happens when, and how wild it may get, still comes from the
same algorithm. You can save the style in a mood.

**The other lights on the stage** each have a job of their own, just like on a real one. LED bars, whose heads shine and tilt one by one, make curtains, waves and
running lights. Strobes only join at the end of a build-up, in the first beats of a drop and for a short burst at the end of a phrase. Blinders open for a moment when a
drop lands, or slowly and warmly when a chorus starts. LED bulbs glow when the music is quiet and sparkle along in a drop. They are only in the picture; with *Flashing
lights* off none of them flashes. You can add them to a stage of your own in the builder.

Under **Stage** on the Look page you choose what stands on the stage in the picture: the crowd, the performers, lasers, LED wall, smoke, speakers and moving spots, and how much it all moves (*Still*, *Gentle* or *Full*). The server decides where the spots point: every part of a song gets its own figures, they change on whole phrases, and they never move faster than real moving heads can. On High your own lights feel that movement too: a light pulses when its spot whips past on the beat, and swells while it turns towards the room.
This changes only the picture; your lights always stay in it.

Who performs follows the music: a DJ for dance music, a band with the instruments that suit the genre, an orchestra, or one or two people with a guitar or a piano. The app hears whether there are drums; the other
instruments are a guess from the genre.

**Which stage** is up to you: the club, a fairy-tale festival stage, a concert hall, a clearing in the forest, or only light. Every stage has its own style of light: flames, fireworks and roof lights that swing out over the crowd on a festival, petals and light that opens like a flower, warm slow light in a concert hall, fireflies in the forest. The energy and the timing always come from the music. See *Making and sharing stages* below.

**Focus mode**, at the top of Settings, is for whoever finds all of this too much. Nothing flashes, the colours turn pastel, every change is slow, the stage is quiet and the page shows less. It starts at Calm; you may raise
the intensity, which moves more but still never flashes. Flashes, lasers and the stage are locked as long as it is on, for every device and hotkey. Switch it off and everything is back as it was.

Look and Settings each have a **Simple** and an **Advanced** view. Under **This app** in Settings you choose the language (English, Dutch, French or German), clear saved analyses and
make a backup. **Technical**, in the Advanced view, has the access code for your phone, the addresses and version of the app, and **Debug**: it shows everything the algorithm measures and decides, as it happens. With Debug on, a stage that takes over after another one has burnt down is also in the list of stages.

### Making and sharing stages

Choose a stage under **Look > Stage** and press **Build your own from this one**. The builder shows the real stage with your lights on it:

- Tap a part under **Add** (lights, buildings, plants, technique, backgrounds) and drag it to its place. The square handles change the size, the round one at the end of the line turns it. It works with a mouse and with a finger.
- **Part** has the rest: mirror it, show it on both sides, bring it forward, give it a colour, let it turn, sway or breathe. Lanterns, windows, gems and other lights can **show one of your lights**; so does every moving spot. The app shares your lights out over those places from left to right, whether you have 1 or 50.
- **Stage** has the floor, the edge of the stage and the dashed boxes for the performers and the lasers.
- **Play demo light** and **Try it with** show how it looks with music, with another number of lights, and with a DJ, a band, an orchestra or a singer.
- Keys: arrows move (with Shift in larger steps), Delete removes, Ctrl+Z and Ctrl+Y undo and redo, Ctrl+D duplicates, R turns a quarter, Ctrl+S saves.

You can keep 20 stages of your own. **Export** makes a small file that you can give to somebody else, and **Import a stage** adds theirs. A stage file is a plain list of parts and numbers. The server checks it and
keeps only what the app itself can draw: no pictures, links or code can come along. Your stages are part of the backup under Settings. Please don't share stages with names, logos or artwork that are not yours.

### Intensity

| Step | What you see |
|---|---|
| Calm | A slow glow that breathes with the rhythm |
| Soft | Lights swell on the beat, nothing sudden |
| Default | The full show, with flashes and strobes where the music asks for them |
| High | One step further: more hits on every kick and bass, and bigger drops |

They are four stops on one slider, which you find under Advanced. A step is a ceiling, not an order: a ballad stays gentle in High too.
How softly a flash rises and fades is up to the algorithm: a hard drop snaps, a warm groove swells. Under Advanced you can make that sharper or softer, and set how many flashes there are and how white, how much the beat, the voice,
build-ups and drops count, and how much the genre may decide.

## Sound

The app needs to hear the music, or know which song is playing. Pick what suits you; you can use several.

- **Windows PC, with the app on a server:** start `agent/start.bat` (needs Python 3.11 or newer). The page asks whether the PC may connect; click Allow if both screens show the same code. The program follows whatever plays: Spotify, YouTube, games. The key is stored in readable form in `agent/pc-config.json`.
- **Any computer, without installing:** on the page, choose *Sound of this computer* in Chrome or Edge, pick *Entire screen* and turn on *Also share system audio*. It works while the page stays open.
- **Phone or tablet:** open the page and tap *Microphone*. It hears the room, not the sound inside other apps. Keep the screen on.

Under Settings > Sound you see which output the PC program listens to, and you can choose one yourself. Without a choice it follows the output that
really carries sound.

Bluetooth speakers play late. Set *Speaker delay*, or let the app measure it with your phone.

More for the PC program:

- Hotkeys with Ctrl+Alt: `1` to `9` for moods, `L` on or off, `0` plain light, hold `W` or `C` for a strobe.
- Line-in or another source: `start.bat --source "Line In"`. All names: `start.bat --list`.
- Spotify in exclusive mode, or Voicemeeter through ASIO: nobody else can hear that sound. Songs the app already knows still follow Spotify's clock. In Voicemeeter Potato you can also turn on a spare B output for the strip Spotify plays through, and pick it under Settings > Sound.

## Music folder

Songs in your music folder are analysed before you play them, so the show knows every build-up and drop. Loose songs and folders inside folders both work.
A folder named after a genre helps, but isn't needed.

Choose the folder under Settings > Music folder. The app runs in a container, so it only sees folders you give it. For more than one, add lines in
`docker-compose.yml` and start again:

```
    volumes:
      - ./data:/data
      - /mnt/tank/music:/music:ro
      - /mnt/tank/dj:/music/dj:ro
```

## Spotify (optional, needs Premium)

**Spotify on your Windows PC needs no account here.** The PC program asks Windows for the title, cover and position, and the player buttons work through Windows too. Connect an account only when Spotify plays on your phone or another device.

1. Create an app at https://developer.spotify.com/dashboard and tick Web API.
2. Copy the Redirect URI from the page into that app. It has to match exactly.
3. Paste the Client ID under Settings > Spotify and click Connect.

You then get the player with the waveform of the song, and songs are recognised by name. Once the app has heard at least 90% of a song, it plans the whole show in advance.

Only features are stored, never audio. Spotify's terms forbid analysing their content; with *Remember songs* off, nothing is kept.

**Spicetify (optional, PC only).** With [Spicetify](https://spicetify.app), Spotify itself passes on the exact position. Its own analysis stays unused, unless you turn on *Use Spotify's own analysis* under Advanced.
Copy `spicetify/lichtshow.js` to `%APPDATA%\spicetify\Extensions`, then run `spicetify config extensions lichtshow.js` and `spicetify apply`.
The app doesn't depend on it.

## Videos and DJ sets

When Spotify is paused, the PC program asks Windows what is playing. The page shows the title and picture, with pause and seek if the player allows it.
A song inside a DJ set that is also in your music folder is recognised by its sound. Nothing about videos is saved.

## How the show follows the music

- **A song it knows** is mapped beforehand: intro, calm part, build-up, drop, groove and ending, each with its own energy. Music that returns gets its colours back.
- **A song it hears for the first time** starts calm. A small neural network listens to the last sixteen seconds, ten times per second, and estimates how hard the music is and whether a drop is coming. It can't know the future: a drop is judged on the spot and again after 0.3 and 0.6 seconds, and taken back if it was a single hit.
- **Looking ahead:** a second small network estimates what the next thirty seconds will bring, from what it hears and from what this song did before. Build-ups and lasers use it to start in time. A third one draws the grey piece on the play bar: how loud the next half minute will be, fainter where it is less sure. A fourth one expects the next big moment, a drop or a chorus. Its open mark stays put and counts down; in songs it had never heard, about half of those marks came true to within three seconds. When it expects a song to get louder or quieter, that direction is right about four times in five; the exact height more than ten seconds away stays a guess. It is an estimate, not a certainty. While the app does not know a song yet, the play bar shows it in grey: how strong the next half minute will be, with an open mark where a drop is expected.
- **Calm music** never flashes. One light at a time slowly swells, and the room opens up when a voice or a long note takes over.
- **Floating, ethereal music** drifts: slow waves glide through the room and melt into each other. The more powerful the music, the higher the waves, but the room is never fully lit.
- **A riff or melody without a beat** in dance music plays the lights: each note gets its own light, and when the riff returns, so does the pattern.
- **When the band drops out** and only a voice is left, the room dims: one light breathes with the voice and the rest nearly goes out. In dance music the same happens in a real gap before the drop.
- **Pop, rock and disco** don't flash either, but the livelier the song itself is, the more the lights move: one light per kick when the beat is danceable, quicker changes for loud guitars.
- **Dance music** flashes on the hits that matter. For every sixteenth note the app weighs kick, bass, snare, voice and hi-hat, and only what stands out counts. Fast rolls jump from light to light.
- **Build-ups** start in colour, about once per beat, get faster and whiter, and use two lights at a time more and more often. Just before a known drop the room goes dark.
- **Drops** start with one or two bright lights, then white strobes on the beat for a few seconds, then colour.
- **Lasers (High only):** five lasers on the stage and five up high, whose beams come over the heads of the crowd and never into them, with a layer of their own in the algorithm. For every part of a song it weighs what the music asks for: a riff, a flowing melody, floating sounds, a roll or a climb. Build-ups, breakdowns and grooves get lasers most easily, a drop only when the song really calls for it, and the longer they have been on, the more reason it takes. Floating parts get wide, thin, slow fans. When the music holds its breath before a drop, every light and laser goes out. While the lasers lead, the same movement rolls through your room. You can switch them off under Look.
- **Moving spots:** the server decides where every spot points, with the speed and the braking of a real moving head. On High your lights follow along: when a spot whips past or turns on the beat, its light takes the flash.
- **Never everything at once:** a flash uses about a third of the lights, and never more than half.
- **Genre and energy:** the sound itself decides how energetic a song is. A name (your folder, or *Look up genres online*) only corrects it a little. Looking up sends only the song, album and artist name to iTunes and [MusicBrainz](https://musicbrainz.org).

- **Pictures from the lyrics:** when a song sings of rain, a train or a lion, the LED wall on the page shows it for a moment. It knows 47 pictures. This uses a word list in five languages on your own server, not an AI service. The title always counts. Turn on *Pictures from the lyrics* to look up the lyrics at [LRCLIB](https://lrclib.net) too: only song, artist and length are sent, and only the moments and the names of the pictures are kept, never the lyrics themselves.

Every new version of the algorithm is applied to all stored songs, automatically after an update.

## Flashing light

A single light never flashes more than about 4 times per second, but that is not a medical guarantee: from about 3 flashes per second, light can
trigger a seizure in people who are sensitive to it. Turn *Flashing lights* off under Look, or switch on *Focus mode* in Settings, and nothing flashes any more. *Stop show* on the Show page ends every effect at once.

## Your data

Everything stays in the `data` folder, on your own server or PC: settings, keys for your bridge and Spotify, and the features of your songs. *Export*
under Settings makes a file with your settings and moods, without keys or passwords.

## Changing the code

[How the code works](docs/CODE.md) shows the road from sound to light and which file to open for what.

## Tests

With the packages from `server/requirements.txt` (on Windows `server/requirements-windows.txt`) and `openssl`: run `python -m unittest` in the `tests` folder.

## License

[MIT](LICENSE). Not made or endorsed by Philips Hue (Signify) or Spotify.
