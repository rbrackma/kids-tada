# Hardware Setup

## Components (V1)

| Component | Recommended | Notes |
|-----------|-------------|-------|
| Raspberry Pi | RPi 4 (2 GB+) | RPi 5 also works |
| Screen | 10–13" HDMI or DSI touchscreen | Landscape orientation |
| PIR sensor | HC-SR501 | GPIO pin 18 (BCM) |
| Power supply | Official RPi USB-C PSU | |
| MicroSD | 16 GB+ Class 10 | |

## PIR Wiring (HC-SR501)

```
HC-SR501     Raspberry Pi
VCC    →     Pin 2  (5V)
GND    →     Pin 6  (GND)
OUT    →     Pin 12 (GPIO 18, BCM)
```

## Setup

1. Flash Raspberry Pi OS (64-bit Lite + desktop, or full desktop).
2. Run setup scripts:

```bash
bash scripts/setup-kiosk.sh
python3 scripts/setup-pir.py --test   # verify PIR wiring
```

3. Set `SCREEN_URL` to your server's screen app URL before running `setup-kiosk.sh`.

## Screen Sleep

The backend serves PIR state at `GET /pir/status`. The screen app polls this and triggers DPMS blanking after `screen_sleep_after_seconds` (default: 60 s) of no motion.
