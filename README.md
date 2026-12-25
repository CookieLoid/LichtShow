# Licht Show

Makes your Philips Hue lights play along with your music: calm songs glow, dance music gets build-ups, drops and strobes. This app understands the music and shows it with light. You control it from a web page on your PC, tablet or phone, and choose how intense you want it.

![The Show page: a stage that plays what the lights do](docs/show.jpg)

**Flashing light:** quick flashes can trigger a seizure in people with photosensitive epilepsy. The setup guide asks about it, and you can
switch all flashing off at any time. See [Seizure warning](#seizure-warning).

## Install

**Windows:** download [install-lichtshow.bat](https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.bat) (right-click the link and choose *Save link as*; a normal click only shows the text) and double-click it. It does the rest and opens the page.

**On a server:** with Docker, `docker compose up -d --build`. See [On a server with Docker](docs/GUIDE.md#on-a-server-with-docker).
_not mandatory, it can run locally on only windows_

## What it does

- **Listens to the music itself**: it hears build-ups, drops, calm parts and the genre, also in songs it doesn't know yet.
- **Suits every kind of music**: a ballad glows, pop moves along, techno gets the strobes. You choose how wild it may get.
- **Uses the colours of the album cover**, or your own.
- **Shows a stage on the page** that plays what your lights do. Pick one of five, or build your own.
- **Works with** the sound of your PC, a phone in the room, or Spotify.
- **Focus mode** for whoever wants no flashes at all.

## What you need

- A Philips Hue Bridge and at least one colour light. One entertainment area holds up to 10 lights: that is a limit of Philips for the fast stream the show needs, not of this app.
- A Windows 10 or 11 PC. Or a server that has Docker such as: a NAS, a mini PC or a Raspberry Pi 4 or newer.

## More

- [The guide](docs/GUIDE.md): installing step by step, everything on the page, sound, Spotify and how the show follows the music
- [How the code works](docs/CODE.md): which file does what, and how to run the tests

## Seizure warning:

A single light never flashes more than about 4 times per second, but that is not a medical guarantee: from about 3 flashes per second, light can
trigger a seizure in people who are sensitive to it. Turn *Flashing lights* off under Look, or switch on *Focus mode* in Settings, and nothing flashes any more. *Stop show* on the Show page ends every effect at once.
Please be careful if you or immediate family have a history of seizures!

## Your data
Privacy is a personal priority, so it also is with this app.
Everything stays at home, on your own PC or server. The app stores features of songs, never the sound itself. [More about your data](docs/GUIDE.md#your-data). No data is shared that can be directly linked back to you.

## License

[MIT](LICENSE). Not made or endorsed by Philips Hue (Signify) or Spotify.
