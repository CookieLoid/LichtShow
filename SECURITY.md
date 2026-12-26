# Security Policy

**Licht Show** · Last updated: 26 December 2026

## In short

- **Found a security problem? Report it privately**, not in a public issue: [report a vulnerability](https://github.com/CookieLoid/LichtShow/security/advisories/new).
- Only the **newest version** gets security fixes, so keep the app up to date.
- The app is made for **your home network**. Never open it to the internet.

## 1. Which versions get fixes

| Version | Security fixes |
|---|---|
| The newest [release](https://github.com/CookieLoid/LichtShow/releases/latest) | Yes |
| Older versions | No, please update |

Licht Show is an alpha version and a hobby project. It has had no professional security audit.

## 2. Reporting a problem

1. Go to [report a vulnerability](https://github.com/CookieLoid/LichtShow/security/advisories/new). You need a GitHub account. Only you and the maker can read the report.
2. Tell us, if you can:
   - what somebody could do with it;
   - the steps to make it happen;
   - the version, and whether you use Windows or Docker.
3. **Leave out your own secrets**, such as your access code, keys or the `data` folder.

An ordinary mistake, such as lights that react wrongly, belongs in a [normal issue](https://github.com/CookieLoid/LichtShow/issues).

## 3. What happens next

- We read your report and tell you whether we can confirm it.
- If it is a real problem, we work on a fix, the most serious ones first.
- When the fix is out, we describe the problem publicly, so that everybody knows why to update. We name you if you like.

This is done in spare time, so we can't promise how fast. There is no reward in money. Please give us a fair chance to fix it before you make it public.

## 4. Testing fairly

You are welcome to look for problems **in your own copy of the app**, with your own lights and accounts. Please don't:

- try it on somebody else's network, lights or data;
- attack services that are not ours, such as Philips Hue, Spotify or GitHub;
- make lights flash where other people are. It can trigger a [seizure](README.md#1-seizure-warning).

If you act in good faith and follow this policy, we won't take legal steps against you. We can't speak for others, such as Spotify or Philips.

## 5. What we want to know about

**Yes, please:**

- getting in without the access code;
- reading or changing files, keys or settings that should be out of reach;
- running code through a song, a stage file, a backup or a message to the server;
- a website that can control the app through your browser;
- a way around the limits on flashing light, or around *Focus mode*;
- the installers fetching or running something they should not.

**Already known, and not a leak in itself:**

- The browser warns about the certificate on a server. The app makes its own.
- The keys in the `data` folder are stored in readable form. Who can open that folder can use them.
- Everybody with the access code can control the app. There are no separate users.
- Problems that only exist because the app was opened to the internet.

## 6. How the app protects you

- **An access code** is needed for everything beyond the sign-in page. It can't be read through the page before you sign in.
- **An encrypted connection** between a server and your phone or PC. On a single Windows PC, the page can only be reached from that PC, unless you choose *Licht Show with phone or tablet*.
- **The Windows sound program** connects only after you click *Allow*, and remembers the certificate of your server. If that changes, it refuses to connect.
- **Your browser** is told to load nothing from other websites.
- **Other websites** can't send commands to the app through your browser.
- **Stage files** are checked: only parts and numbers the app knows are kept.
- **Your music folder** is only read with the standard Docker setup, never changed.

No software is perfectly secure.

## 7. What you can do yourself

- Keep the app, Windows or Docker, and your browser up to date.
- Don't open port 8443 on your router. Away from home, use a VPN to your own network.
- Share the access code only with people you trust.
- Protect the `data` folder and full backups, and never put them online. Choose a strong PIN for a full backup.
- Download the app only from [this project](https://github.com/CookieLoid/LichtShow).
- Think a key has leaked? Unlink Spotify under Settings and remove the app at [spotify.com/account/apps](https://www.spotify.com/account/apps/).

## 8. More

[Privacy Policy](PRIVACY.md) · [Terms of Use](TERMS.md) · [Seizure warning](README.md#1-seizure-warning)
