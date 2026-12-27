# Licht Show: the guide

How to install it in detail, what everything on the page does, and how the show follows the music. In a hurry? The
[README](../README.md) is the short version.

- [Installing](#installing): Windows, Docker, TrueNAS
- [The page](#the-page): intensity, colours, the stage, Focus mode, backup, making your own stages
- [Sound](#sound), [Music folder](#music-folder), [Spotify](#spotify-optional-needs-premium), [Videos and DJ sets](#videos-and-dj-sets)
- [How the show follows the music](#how-the-show-follows-the-music)
- [Your data](#your-data)

## Installing

### On your Windows PC

Prefer one line? Paste this in PowerShell; it does exactly the same:

```powershell
irm https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1 | iex
```

- **What it does:** it downloads this project into a folder called `Licht Show` in your user folder (about 200 MB with its components), makes shortcuts in the Start menu and on your desktop, and asks whether to start with Windows. If Python is missing, it asks before installing it. It needs no administrator rights.
- **Windows warns about the file.** That is because it isn't signed: a certificate costs money every year, and this is a hobby project. In the blue window choose *More info > Run anyway*; in "Open file", choose *Run*. Your browser may ask whether to keep the file. The warning says nothing about what is in the file, so look for yourself: both [the small file](../install-lichtshow.bat) and [the installer it fetches](../install-lichtshow.ps1) are readable text. If Smart App Control blocks the file without a choice, you can try the PowerShell line; Smart App Control may still stop parts of the app.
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

- **Show:** a stage that plays what your lights do, with the player below it. Tap one of your lights to switch it on or off; the show spreads over the rest.
- **Songs:** everything the app has analysed, sorted the way the algorithm sees it: how energetic, how danceable, how many build-ups, how fast. Tap a song to see its course.
- **Look:** how wild, which colours and how bright, with moods to save that in, and which stage you see.
- **Settings:** sound, music folder, lights, Spotify, starting and stopping by itself, language and backup.

Look and Settings each have a **Simple** and an **Advanced** view. The page speaks English, Dutch, French and German.

### Intensity

| Step | What you see |
|---|---|
| Calm | A slow glow that breathes with the rhythm |
| Soft | Lights swell on the beat, nothing sudden |
| Default | The full show, with flashes and strobes where the music asks for them |
| High | One step further: more hits on every kick and bass, and bigger drops |

They are four stops on one slider, which you find under Advanced. A step is a ceiling, not an order: a ballad stays gentle in High too. The small pictures on the buttons show the real algorithm with the music of that moment.

How softly a flash rises and fades is up to the algorithm: a hard drop snaps, a warm groove swells. Under Advanced you can make that sharper or softer. There you also set how many flashes there are and how white, how much the beat, the voice, build-ups and drops count, and how much the genre may decide.

### Colours and style

The colours come from the cover of the song, or you choose them yourself. You can save up to twelve sets of your own.

**Camera** puts you in the crowd or high above it. From above the crowd runs on into the dark, and *LED block seen from above* shows a wall with a front, a top and an end, with shows of its own that fold over the edges.

**Style of the lights** decides how the same music looks:

- *Free* gives every light its own part, in all the colours of the song.
- *Festival* works like the main stage of a big festival at night. A song is one colour, with a neighbour beside it. Lights work in groups that hold a picture for a whole phrase, and quiet parts are nearly dark. Everything is held back for the drop, where nearly white light bursts out of the middle over a contrasting colour.

What happens when, and how wild it may get, comes from the same algorithm in both.

### The stage

The stage is a picture of your show. Its spots and LED wall take their colour and brightness from your real lights; whatever you change here changes only the picture, never your lights.

- **Which stage:** the club, a fairy-tale festival, a concert hall, a clearing in the forest, or only light. Each has its own style: flames and fireworks at the festival, warm slow light in the concert hall, where the audience sits in red plush seats and nods along, fireflies in the forest. These stages always stay in the list. You can lock your own, so that you don't delete one by accident.
- **What stands on it:** crowd, performers, lasers, LED wall, smoke, speakers and moving spots can each be switched off. *Still*, *Gentle* or *Full* sets how much it all moves.
- **Who performs** follows the music: a DJ for dance music, a band with the instruments that suit the genre, an orchestra, or one or two people with a guitar or a piano. The app hears whether there are drums; the other instruments are a guess from the genre.

The other lights on the stage each have a job of their own, just like on a real one. They are only in the picture, and with *Flashing lights* off none of them flashes:

- **LED bars**, whose heads shine and tilt one by one, make curtains, waves and running lights.
- **Strobes** work hardest at the peaks: in the last stretch of a build-up, the first one or two bars of a big drop, and a short burst at the end of a long phrase. A small drop gets none.
- **Blinders** open for a moment when a drop lands, or slowly and warmly when a chorus starts.
- **LED bulbs** glow when the music is quiet and sparkle along in a drop.

### Focus mode

For whoever finds all of this too much. You find it at the top of Settings. Nothing flashes, the colours turn pastel, every change is slow, the stage is quiet and the page shows less. It starts at Calm; a higher intensity moves more, but still never flashes. Flashes, lasers and the stage are locked as long as it is on, for every device and hotkey. Switch it off and everything is back as it was.

### Backup and technical

Under **This app** in Settings you make a backup and see how much space the saved analyses take. **Export** leaves out all keys. The arrow next to it makes a full copy with your Hue and Spotify connection, encrypted in your browser with a PIN you choose (AES-256). Learned songs are not part of either.

**Technical**, in the Advanced view, has the access code for your phone, the addresses and version of the app, and **Debug**, which shows everything the algorithm measures and decides, as it happens.

### Making and sharing stages

Choose a stage under **Look > Stage** and press **Build your own from this one**. The builder shows the real stage with your lights on it:

- Tap a part under **Add** (lights, buildings, plants, technique, backgrounds) and drag it to its place. The square handles change the size, the round one at the end of the line turns it. It works with a mouse and with a finger.
- **Part** has the rest: mirror it, show it on both sides, bring it forward, give it a colour, let it turn, sway or breathe. **Turn 90°** hangs a light on a mast, a wall or upside down. Lanterns, windows, gems and other lights can **show one of your lights**; so does every moving spot. The app shares your lights out over those places from left to right, whether you have 1 or 50.
- **Stage** has the floor, the edge of the stage and the dashed boxes for the performers and the lasers.
- **Play demo light** and **Try it with** show how it looks with music, with another number of lights, and with a DJ, a band, an orchestra or a singer.
- Keys: arrows move (with Shift in larger steps), Delete removes, Ctrl+Z and Ctrl+Y undo and redo, Ctrl+D duplicates, R turns a quarter, Ctrl+S saves.

You can keep 20 stages of your own. **Export** makes a small file that you can give to somebody else, and **Import a stage** adds theirs. A stage file is a plain list of parts and numbers. The server checks it and keeps only what the app itself can draw: no pictures, links or code can come along. Your stages are part of the backup under Settings. Please don't share stages with names, logos or artwork that are not yours.

## Sound

The app needs to hear the music, or know which song is playing. Pick what suits you; you can use several.

- **Windows PC, with the app on a server:** double-click `agent/install-sound.bat` (needs Python 3.11 or newer). The page asks whether the PC may connect; click Allow if both screens show the same code. The program follows whatever plays: Spotify, YouTube, games. It gets its own folder, *Licht Show Sound* in your user folder, starts with Windows and never shows a window. The key is stored in readable form in `pc-config.json` in that folder.
- **Any computer, without installing:** on the page, choose *Sound of this computer* in Chrome or Edge, pick *Entire screen* and turn on *Also share system audio*. It works while the page stays open.
- **Phone or tablet:** open the page and tap *Microphone*. It hears the room, not the sound inside other apps. Keep the screen on.

Under Settings > Sound you see which output the PC program listens to, and you can choose one yourself. Without a choice it follows the output that
really carries sound.

Bluetooth speakers play late. Set *Speaker delay*, or let the app measure it with your phone.

More for the PC program:

- Hotkeys with Ctrl+Alt: `1` to `9` for moods, `L` on or off, `0` plain light, hold `W` or `C` for a strobe.
- To remove it: `install-sound.bat -Uninstall`. Prefer a window that shows what it does? Use `agent/start.bat` instead.
- Line-in or another source: `start.bat --source "Line In"`. All names: `start.bat --list`.
- Spotify in exclusive mode, or Voicemeeter through ASIO: nobody else can hear that sound. Songs the app already knows still follow Spotify's clock. In Voicemeeter Potato you can also turn on a spare B output for the strip Spotify plays through, and pick it under Settings > Sound.

## Music folder

Songs in your music folder are analysed before you play them, so the show knows every build-up and drop. Loose songs and folders inside folders both work. New songs are picked up by themselves within about ten minutes.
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

**Titles and artists are links.** With an account linked, or when the song's Spotify id is known, they open Spotify: the app itself on the Windows PC where it is open, otherwise its website. In all other cases they look the name up at [MusicBrainz](https://musicbrainz.org), an open music encyclopedia. The links carry no tracking codes and nothing is sent until you click.
Windows only passes on the first artist of a song. The others come from your linked account, from the tags of your own music files, or from *Look up genres online*.

## Videos and DJ sets

When Spotify is paused, the PC program asks Windows what is playing. The page shows the title and picture, with pause and seek if the player allows it.
A song inside a DJ set that is also in your music folder is recognised by its sound. Nothing about videos is saved.

## How the show follows the music

**What it knows**

- **A song it knows** is mapped beforehand: intro, calm part, build-up, drop, groove and ending, each with its own energy. Music that returns gets its colours back.
- **A song it hears for the first time** starts calm. A small neural network listens to the last sixteen seconds, ten times per second, and estimates how hard the music is and whether a drop is coming. A drop is judged on the spot and again after 0.3 and 0.6 seconds, and taken back if it was a single hit.
- **Looking ahead:** other small networks estimate the next thirty seconds, from what they hear and from what this song did before. Build-ups and lasers use that to start in time. The play bar shows it in grey: how loud it will get, fainter where the app is less sure, and an open mark that counts down to the next drop or chorus. It is an estimate. It also looks for the exact beat: big moments like to fall 8, 16 or 32 beats after an earlier one. In 206 songs it had never heard, a bit more than half of the marks came true to within three seconds, and about four in ten to within one second.
- **What makes a song special:** a sudden gap, a fill that comes only once, everything coming in at the same time, a voice on its own, a rhythm that switches. The app looks for those moments and gives each one a chance: the rarer it is for this song and the stronger it is, the higher. What a song does all the time gets nothing extra. The page shows what stands out in a song it knows.
- **Genre and energy:** the sound itself decides how energetic a song is. A name (your folder, or *Look up genres online*) only corrects it a little. Looking up sends only the song, album and artist name to iTunes and [MusicBrainz](https://musicbrainz.org).

**What the lights do**

- **Calm music** never flashes. One light at a time slowly swells, and the room opens up when a voice or a long note takes over.
- **Floating, ethereal music** drifts: slow waves glide through the room and melt into each other. The more powerful the music, the higher the waves, but the room is never fully lit.
- **When the band drops out** and only a voice is left, the room dims: one light breathes with the voice and the rest nearly goes out. In dance music the same happens in a real gap before the drop.
- **Pop, rock and disco** don't flash either, but the livelier the song itself is, the more the lights move: one light per kick when the beat is danceable, quicker changes for loud guitars.
- **Dance music** flashes on the hits that matter. For every sixteenth note the app weighs kick, bass, snare, voice and hi-hat, and only what stands out counts. Fast rolls jump from light to light.
- **A riff or melody without a beat** in dance music plays the lights: each note gets its own light, and when the riff returns, so does the pattern.
- **Build-ups** start in colour, about once per beat, get faster and whiter, and use two lights at a time more and more often. Just before a known drop the room goes dark.
- **A moving picture** carries every part with a beat: a wave that sweeps along your lights, a runner with a tail, ripples from the middle, left and right answering each other, or the whole room pumping with the kick. It changes every eight bars and follows the mood. Flashes come on top of it, for the hits that matter. House gets far fewer of them than hardstyle, also in High.
- **Tempo changes** are followed: when a song gradually speeds up or slows down, the lights do too.
- **Drops** start with one or two bright lights, then strobes on the beat for one or two bars, then colour. During those strobes only one or two lights hit and the rest of the room is dark, so you really get light, dark, light, dark. How much a drop gets depends on how full it becomes: a drop where the music stays small only brings the beat back. After a strobe peak the room rests for at least 25 seconds.
- **Special moments** get a gesture of their own in colour: the room opens up, holds its breath just before, or leaves one light to carry a voice. The more special the moment, the bigger the gesture.
- **Quiet parts burn lower** than full parts, so you see how much power the music has.
- **Never everything at once:** a flash uses about a third of the lights, and never more than half.

- **Dubstep bounces:** there the light does not flash on the beat but hangs on a spring. Every stroke of the growling bass throws it across the room, it shoots past, bounces back and swings out, while the brightness follows the growl itself.
- **Before the build-up:** when a calm part of a dance track grows fuller, one colour per beat starts to travel through your lights. A truly quiet part stays quiet.

**On the stage**

- **Moving spots** turn with the speed and the braking of a real moving head. Every part of a song gets its own figures, which change on whole phrases: great sweeps, dominoes, scissors, wings, and many more. Two that look alike never follow each other. On High your real lights follow along, also when the picture doesn't show the spots: when one whips past or turns on the beat, its light takes the flash.
- **Lasers** join in at High, and also at Default if you switch that on under Look. They have a layer of their own in the algorithm, which weighs for every part of a song whether it asks for them. Build-ups, breakdowns and grooves get them most easily, a drop only when the song really calls for it, and the longer they have been on, the more reason it takes. The beams go over the heads of the crowd, never into them. While the lasers lead, the same movement rolls through your room. When the music holds its breath before a drop, every light and laser goes out.
- **Pictures from the lyrics:** when a song sings of rain, a train or a lion, the LED wall shows it for a moment. It knows 47 pictures. This uses a word list in five languages on your own server, not an AI service. The title always counts. Turn on *Pictures from the lyrics* to look up the lyrics at [LRCLIB](https://lrclib.net) too: only song, artist and length are sent, and only the moments and the names of the pictures are kept, never the lyrics themselves.

When an update changes how songs are analysed, the app goes over all stored songs again by itself.

## Your data

Everything stays in the `data` folder, on your own server or PC: settings, keys for your bridge and Spotify, and the features of your songs, never the sound itself. Outside your home
it only contacts Philips, to find your bridge while linking, and what you switch on: Spotify, looking up genres and looking up lyrics. Your browser is told to refuse every other address, so no tracker can load.
The [Privacy Policy](../PRIVACY.md) lists exactly what goes where. See [Backup and technical](#backup-and-technical) for copies.
