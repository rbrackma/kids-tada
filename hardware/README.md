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
| Screen | A **14-inch Android tablet, about 250 €** ([example on Amazon.de](https://www.amazon.de/dp/B09FL2MHQB)) | Landscape, on a stand or wall mount, always on its charger. Runs Fully Kiosk Browser on the kiosk page (`http://<NAS-IP>:12345`). Setup: [Android tablet kiosk](../docs/how-to/setup-android-tablet.md) |

Why a tablet rather than a Raspberry Pi and a separate touchscreen: the tablet is one device with
a touchscreen, Wi-Fi, a battery and a camera (Fully Kiosk can use it to wake the screen on
motion). There's no wiring and no SD card to look after.

## Other screens

- **Chromebook:** see [Set up on a Chromebook](../docs/how-to/setup-chromebook.md).
- **Raspberry Pi with a touchscreen:** the original V1 setup, below.

## Raspberry Pi kiosk (V1)

### Components

| Component | Recommended | Notes |
|-----------|-------------|-------|
| Raspberry Pi | RPi 4 (2 GB+) | RPi 5 also works |
| Screen | 10–13" HDMI or DSI touchscreen | Landscape orientation |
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
