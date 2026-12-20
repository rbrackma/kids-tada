# Hardware

kids-tada has two parts: a **server** that runs the containers, and a **screen** on the wall that
shows the kiosk. The screen is only a display. It opens the kiosk page served by the server, so
anything with a full-screen browser can be the screen.

## The setup that works well

This is what runs every day at the author's home.

| Part | What | Notes |
|------|------|-------|
| Network | A **local Wi-Fi network with internet access** | The screen reaches the server over the home network. The server needs internet for Google Tasks, the school module (Pronote or Schulmanager), GIFs and automatic updates |
| Server | A **Synology NAS with at least 4 GB of RAM** (here a DS925+, [example on Amazon.fr](https://www.amazon.fr/dp/B0F43SZHWV)) | The whole stack uses about 0.6 GB of RAM and a few percent of one CPU core. See *What it costs to run* in the [main README](../README.md#what-it-costs-to-run). Setup: [deploy on a Synology NAS](../docs/how-to/deploy-on-synology-nas.md) |
| Screen | A **14-inch Android tablet, about 250 €** ([example on Amazon.de](https://www.amazon.de/dp/B09FL2MHQB)) | **Portrait** (vertical), on a stand or wall mount, always on its charger. Runs Fully Kiosk Browser on the kiosk page (`http://<NAS-IP>:12345`). Setup: [Android tablet kiosk](../docs/how-to/setup-android-tablet.md) |

Why a tablet rather than a Raspberry Pi and a separate touchscreen: the tablet is one device with
a touchscreen, Wi-Fi, a battery and a camera (Fully Kiosk can use it to wake the screen on
motion). There's no wiring and no SD card to look after.

## Other screens

- **Chromebook:** see [Set up on a Chromebook](../docs/how-to/setup-chromebook.md).
- **Raspberry Pi with a touchscreen:** the original V1 setup, below.

## Software requirements: which devices can show the kiosk

The kiosk is a web page, so the screen only needs a browser. The build ships two versions of
the page, and each browser picks the right one by itself
([ADR-0057](../docs/adr/0057-old-tablets-legacy-kiosk-build.md)):

- a **modern** version for Safari / iOS 12+, Chrome 64+, Edge 79+ and Firefox 67+;
- an **older-browser** version (plain ES5 plus polyfills) for anything older.

**The minimum is a browser with flexbox `gap`**: Safari / iOS 14.5, Chrome / Edge 84,
Firefox 63. Older browsers still open the page, but the layout breaks (spacing, colours,
columns), and the kiosk isn't maintained for them. They get a red banner at the top: "This
screen is too old", with a QR code to this section
([ADR-0062](../docs/adr/0062-too-old-screen-banner.md)).

| Device | Minimum | Recommended | Notes |
|---|---|---|---|
| **iPad** | iOS 14.5 (iPad Air 2, iPad 5th generation, iPad mini 4 and newer) | iOS 16 or later | Use Safari, or a kiosk app. Lock the iPad to the page with **Guided Access** (Settings → Accessibility). An iPad 2, 3 or 4, iPad mini 1–3 or iPad Air 1 can't reach iOS 14.5: too old |
| **Android tablet** | Android 7 with Android System WebView or Chrome 84 or later | Android 9 or later | Fully Kiosk Browser is the tested setup ([guide](../docs/how-to/setup-android-tablet.md)). Check its current minimum Android version before buying an old tablet |
| **Windows tablet or PC** | Windows 7 or later, with Chrome or Edge 84+, or Firefox 63+ | Windows 10/11 with Edge or Chrome | Full screen with F11, or Edge kiosk mode. **Internet Explorer is not supported** |
| **Chromebook** | Any ChromeOS still receiving updates | — | [Guide](../docs/how-to/setup-chromebook.md) |
| **Raspberry Pi / Linux** | Chromium or Firefox from the last few years | Raspberry Pi OS with Chromium | [V1 setup](#raspberry-pi-kiosk-v1) below |
| **Mac** | Safari 14.1+, or Chrome / Firefox | — | Rarely a wall screen, but it works |

**Screen:** **portrait** (vertical), on a 10–14-inch tablet: about 768 to 1024 CSS pixels wide.
The kiosk is laid out for that; the top bar stays on one line from 768 px up
([ADR-0060](../docs/adr/0060-portrait-kiosk-one-line-top-bar.md)). A phone can open it but isn't a
target: the child columns get too narrow.

**Network:** the screen must reach the server on the home network over plain HTTP, on
**port 12345** (the kiosk page) and **port 8000** (the backend, called from the screen's browser).
No HTTPS and no internet access are needed on the screen itself. Port 9999 is only used for the
documentation tiles on the welcome screen.

**Known limitations:**

| Where | What changes |
|---|---|
| Below the minimum (Safari / iOS 14.5, Chrome 84, Firefox 63) | The red "too old" banner. The layout breaks and isn't fixed for these browsers |
| Any browser except Fully Kiosk | 🌙 **Dodo** shows a black screen instead of switching the screen off |

If the page can't start at all, it says so on screen, with the error and the browser's version,
instead of staying black. That text is what to put in a [GitHub issue](https://github.com/rbrackma/kids-tada/issues).

**Admin** (the parents' page on port 9999) isn't built for old browsers. Open it on a current
phone or computer: Safari 14+, Chrome 87+, Edge 88+ or Firefox 78+.

## Raspberry Pi kiosk (V1)

### Components

| Component | Recommended | Notes |
|-----------|-------------|-------|
| Raspberry Pi | RPi 4 (2 GB+) | RPi 5 also works |
| Screen | 10–13" HDMI or DSI touchscreen | Portrait orientation (rotate the display in the OS) |
| PIR sensor | HC-SR501 | GPIO pin 18 (BCM) |
| Power supply | Official RPi USB-C PSU | |
| MicroSD | 16 GB+ Class 10 | |

### PIR wiring (HC-SR501)

```
HC-SR501     Raspberry Pi
VCC    →     Pin 2  (5V)
GND    →     Pin 6  (GND)
OUT    →     Pin 12 (GPIO 18, BCM)
```

### Setup

1. Flash Raspberry Pi OS (64-bit Lite + desktop, or full desktop).
2. Run setup scripts:

```bash
bash scripts/setup-kiosk.sh
python3 scripts/setup-pir.py --test   # verify PIR wiring
```

3. Set `SCREEN_URL` to your server's screen app URL before running `setup-kiosk.sh`.

### Screen sleep

The backend serves PIR state at `GET /pir/status`. The screen app polls this and triggers DPMS
blanking after `screen_sleep_after_seconds` (default: 60 s) of no motion.
