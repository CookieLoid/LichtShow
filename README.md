# Licht Show

Makes your Philips Hue lights play along with your music: calm songs glow, dance music gets build-ups, drops and strobes. This app understands the music and shows it with light. You control it from a web page on your PC, tablet or phone, and choose how intense you want it.

![The Show page: a stage that plays what the lights do](docs/show.jpg)

**Flashing light:** quick flashes can trigger a seizure in people with photosensitive epilepsy. The setup guide asks about it, and you can switch all flashing off at any time. Read the [seizure warning](#1-seizure-warning) first.

## Contents

1. [Seizure warning](#1-seizure-warning)
2. [What it does](#2-what-it-does)
3. [What you need](#3-what-you-need)
4. [Installing](#4-installing): [Windows](#windows), [Docker](#a-server-with-docker), [TrueNAS](#truenas-with-dockge)
5. [The first start](#5-the-first-start)
6. [Letting it hear your music](#6-letting-it-hear-your-music)
7. [Spotify](#7-spotify-optional)
8. [Using it](#8-using-it)
9. [Updating, backing up and removing](#9-updating-backing-up-and-removing)
10. [If something doesn't work](#10-if-something-doesnt-work)
11. [Your privacy](#11-your-privacy)
12. [Disclaimers](#12-disclaimers)
13. [More to read, and the license](#13-more-to-read-and-the-license)

## 1. Seizure warning

A single light never flashes more than about 4 times per second, but that is not a medical guarantee: from about 3 flashes per second, light can trigger a seizure in people who are sensitive to it.

- **Nothing may flash?** Turn *Flashing lights* off under Look, or switch on *Focus mode* in Settings.
- **Stop at once:** *Stop show* on the Show page ends every effect.
- **Guests:** tell them that there will be flashing light, and ask whether that is all right.
- **Feeling dizzy, seeing oddly, twitching?** Stop the show, leave the room and get medical help.

Please be careful if you or immediate family have a history of seizures!

## 2. What it does

- **Listens to the music itself**: it hears build-ups, drops, calm parts and the genre, also in songs it doesn't know yet.
- **Suits every kind of music**: a ballad glows, pop moves along, techno gets the strobes. You choose how wild it may get.
- **Uses the colours of the album cover**, or your own.
- **Shows a stage on the page** that plays what your lights do. Pick one of five, or build your own.
- **Works with** the sound of your PC, a phone in the room, or Spotify.
- **Focus mode** for whoever wants no flashes at all.

## 3. What you need

- **Lights:** a Philips Hue Bridge and at least one colour light. One entertainment area holds up to 10 lights: that is a limit of Philips for the fast stream the show needs, not of this app.
- **An entertainment area:** make one in the Philips Hue app and put your lights in it.
- **Something to run it on:** a Windows 10 or 11 PC. Or a server that has Docker, such as a NAS, a mini PC or a Raspberry Pi 4 or newer. The server is not mandatory; everything can run on just the Windows PC.
- **A recent browser**, on the same network as the app.

## 4. Installing

### Windows

1. Download [install-lichtshow.bat](https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.bat). Right-click the link and choose *Save link as*; a normal click only shows the text.
2. Double-click it. Windows warns, because the file isn't signed. Choose *More info > Run anyway*. You can read what it does first: it is [plain text](install-lichtshow.bat), and so is [the installer it fetches](install-lichtshow.ps1).
3. It downloads the app into the folder `Licht Show` in your user folder (about 200 MB), makes shortcuts, and opens the page. If Python is missing, it asks before installing it. It needs no administrator rights.

Rather one line in PowerShell? This does the same:

```powershell
irm https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1 | iex
```

From then on, start *Licht Show* from the Start menu and keep its window open. *Licht Show with phone or tablet* also lets other devices in your home open the page.

### A server with Docker

1. Download this project (**Code > Download ZIP**, or `git clone https://github.com/CookieLoid/LichtShow.git`) and put the folder on your server.
2. In `docker-compose.yml`, change `./music` to your own music folder, or leave it if you have none. The app only reads it.
3. Start it in that folder, and read the access code in the log:

```
docker compose up -d --build
docker compose logs lichtshow
```

4. Open `https://<ip-of-your-server>:8443` and enter the code. Your browser warns about the certificate. That is normal: the app makes its own, for use at home.

**Don't open port 8443 to the internet.** The app is made for your home network.

### TrueNAS with Dockge

1. Copy the project folder into Dockge's stacks folder, for example `/mnt/tank/stacks/lichtshow`.
2. Build it through **System > Shell**, with your own path:

```
cd /mnt/tank/stacks/lichtshow
sudo docker compose up -d --build
sudo docker logs lichtshow
```

3. In Dockge, choose *Scan Stacks Folder*. Then open the page as in step 4 above.

## 5. The first start

A setup guide takes you through everything in about five minutes:

1. **Flashing light:** whether it is allowed.
2. **Your lights:** press the round button on the Hue Bridge when the page asks for it, and pick your entertainment area.
3. **The sound**, and if you like Spotify and your music folder.
4. **The style:** how wild, and which colours.

Run it again whenever you want, under Settings > Technical (in the Advanced view).

## 6. Letting it hear your music

Pick what suits you; you can use several.

| Where the music plays | What to do |
|---|---|
| The Windows PC the app runs on | Nothing, it listens by itself |
| A Windows PC, while the app runs on a server | Double-click `agent/install-sound.bat` on that PC (needs Python 3.11 or newer) and click *Allow* on the page |
| Any computer, without installing | On the page, choose *Sound of this computer* in Chrome or Edge and share the system audio. Keep the page open |
| Speakers in the room | Open the page on a phone and tap *Microphone* |

**Your own music files:** choose the folder under Settings > Music folder. Those songs are analysed before you play them, so the show knows every drop.

## 7. Spotify (optional)

**Spotify on your Windows PC needs no account here.** The app gets the title, cover and position from Windows.

Link an account if Spotify plays on another device, or to see every artist of a song and open it in Spotify with a click. This needs Spotify Premium:

1. Create an app at [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) and tick *Web API*.
2. Copy the *Redirect URI* from Settings > Spotify into that app, exactly as it is.
3. Paste the *Client ID* in Settings > Spotify and click *Connect*.

You sign in on Spotify's own page; this app never sees your password.

## 8. Using it

- **Show:** the stage, your lights and the player. Tap a light to switch it on or off. Click the title or an artist to look them up.
- **Songs:** everything the app has analysed, sorted by energy.
- **Look:** how wild, which colours, which stage. The four steps are *Calm*, *Soft*, *Default* and *High*.
- **Settings:** sound, lights, Spotify, language and backup.

Everything is explained in [the guide](docs/GUIDE.md).

## 9. Updating, backing up and removing

| | Windows | Docker |
|---|---|---|
| **Update** | *Update Licht Show* in the Start menu | Replace the files, keep your `data` folder and `docker-compose.yml`, then `docker compose up -d --build` |
| **Remove** | *Uninstall Licht Show* in the Start menu | `docker compose down`, then delete the folder |

Your settings and learned songs stay when you update. Make a backup under Settings > This app.
The sound program on a separate PC goes away with `install-sound.bat -Uninstall`.

## 10. If something doesn't work

| Problem | Try this |
|---|---|
| The bridge isn't found | Connect it to the same network, or type its IP address in the setup guide |
| The lights stay dark | Check the entertainment area, and close other apps that use it, such as Hue Sync |
| *I can't hear your music* | Pick the right output under Settings > Sound |
| The PC's Spotify stays silent | Turn off exclusive mode in Spotify: Settings > Playback |
| The lights are late | Set *Speaker delay*; Bluetooth speakers always play late |
| The stage stutters | Restart your browser, and check that hardware acceleration is on |
| The browser warns about the certificate | That is normal, see [the server steps](#a-server-with-docker) |
| The port is taken (Windows) | The app says so and uses 8543 that time |

Still stuck? Copy the details under Settings > Technical and [open an issue](https://github.com/CookieLoid/LichtShow/issues). There are no keys or passwords in them. Issues are public, so leave out anything personal.

## 11. Your privacy

Privacy is a personal priority, so it also is with this app.

- **The maker receives nothing.** No accounts, no statistics, no ads, no trackers.
- **Everything stays at home,** on your own PC or server. The app stores features of songs, never the sound itself.
- **Going online is your choice.** Spotify, genres and lyrics are off until you switch them on. They then get only what they need, such as a song title. Like every website, they also see your IP address.
- **Links are clean:** no tracking codes, and nothing is sent until you click.

The [Privacy Policy](PRIVACY.md) says exactly what goes where.

## 12. Disclaimers

- **Use it at your own risk.** The app comes as it is, without warranty. The full text is in the [Terms of Use](TERMS.md).
- **No medical advice.** The limits on flashing make it gentler, but nobody can promise that it is safe for you.
- **Not for safety lighting.** Don't use it for lights that people depend on, such as emergency lighting or lights on stairs.
- **Not an official product.** This is a hobby project, not made, endorsed or sponsored by Philips Hue, Signify, Spotify, Microsoft, Apple, MusicBrainz, LRCLIB or any festival. Their names and trademarks belong to them.
- **Your music:** use only music you may use. Playing music in public may need a licence.

## 13. More to read, and the license

- [The wiki](https://github.com/CookieLoid/LichtShow/wiki): what it does, how it works, and the roadmap to V1, V2 and V3
- [The guide](docs/GUIDE.md): everything on the page, and how the show follows the music
- [How the code works](docs/CODE.md): which file does what, and how to run the tests
- [Privacy Policy](PRIVACY.md), [Terms of Use](TERMS.md) and [Security Policy](SECURITY.md)

The code is free to use, change and share under the [MIT license](LICENSE).
