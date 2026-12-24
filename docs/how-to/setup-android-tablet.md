# How-To: Set Up an Android Tablet Kiosk

The tablet is only a **kiosk display**: it shows the screen app full-screen. The backend and the
built frontends run on another always-on machine on your LAN (the NAS — see
[deploy-on-synology-nas.md](deploy-on-synology-nas.md)). The kiosk is served on port **12345**,
e.g. `http://192.168.1.42:12345`.

This page also covers **turning the screen off at night without the physical power button**:
the kiosk's 🌙 **Dodo** button, a schedule, motion wake, and an optional big USB button on the
dock.

---

## 1. Tablet settings

In Android **Settings**:

| Setting | Value | Why |
|---|---|---|
| Security → **Screen lock** | **None** | Waking the screen goes straight back to the kiosk, no lock screen |
| Display → **Screen timeout** | Longest available | Fully Kiosk (below) keeps the screen on anyway; this is the fallback |
| Developer options → **Stay awake** (while charging) | On | The tablet lives on its dock; only *you* decide when the screen goes dark |
| Battery → the kiosk browser | **Unrestricted** / not optimised | Stops Android from killing the browser in the background |
| Display → **Auto-rotate** | Off, with the tablet in **portrait** | The kiosk is laid out for a vertical screen ([ADR-0060](../adr/0060-portrait-kiosk-one-line-top-bar.md)). In Fully Kiosk, also set the screen orientation to portrait |

Developer options are hidden until you tap **Settings → About tablet → Build number** seven times.
Menu names vary a little between manufacturers.

---

## 2. Install Fully Kiosk Browser (recommended)

[Fully Kiosk Browser](https://www.fully-kiosk.com/) is an Android browser built for wall
displays. The free version works; the **PLUS licence** (one-time, per device) unlocks kiosk lock-down,
the JavaScript interface, motion detection and scheduled sleep — everything this page uses.

1. Install it from the Play Store and open it.
2. **Settings → Web Content Settings → Start URL**: `http://<NAS-IP>:12345`
3. **Settings → Advanced Web Settings → Enable JavaScript Interface**: **on** (PLUS). This is
   what lets the kiosk's 🌙 button switch the screen off for real.
4. **Settings → Kiosk Mode** (PLUS): on, with a PIN, so the kids can't leave the app.
5. Let Fully start on boot (it asks; accept).

If Fully asks for **Device Admin** rights when it first turns the screen off, accept: on some
tablets that's the only way an app can switch the screen fully off rather than just dimming it.

Without Fully (plain Chrome, or [installed as an app](../adr/0083-install-the-kiosk-and-admin-as-apps.md) from ❓ Aide), everything below still works except that the 🌙 button can only
show a black screen instead of turning the screen off — see the next section.

---

## 3. Turning the screen off (without the power button)

### 🌙 Dodo button on the kiosk

The kiosk's top bar has a **🌙 Dodo** button next to **🔄 Rafraîchir**.

| Browser | What 🌙 does | How the screen comes back |
|---|---|---|
| **Fully Kiosk** with the JavaScript interface on | Turns the screen **off** (`fully.turnScreenOff()`) | Power key, the USB button below, motion detection, or the morning schedule |
| Any other browser | Shows a **full-screen black page** | Tap anywhere |

The black page is a fallback: on an LCD tablet the backlight stays on behind it (on an OLED
screen black pixels really are off). With Fully, the screen is really off.

### Schedule (Fully, PLUS)

In Fully's **Device Management** / power settings, set a **sleep time** (e.g. 21:00) and a
**wake-up time** (e.g. 07:00). The screen then turns off and on by itself every day; 🌙 is
only for "off now".

### Wake on motion (Fully, PLUS)

**Settings → Motion Detection**: on. Fully watches the front camera and turns the screen on when
someone walks up — the tablet equivalent of the Raspberry Pi's PIR sensor
([ADR-0007](../adr/0007-pir-sensor-screen-wake.md)). Combine it with Fully's **screen-off timer**
if you also want the screen to go dark after a few minutes with nobody around. Tune the
sensitivity so a passing car's headlights at night don't wake it.

### A big physical button on the dock (optional)

Android understands the standard USB keyboard **Power** key: press once → screen off, press
again → screen on. Anything that plugs into the tablet's USB-C dock and sends that key works —
including a single arcade button the kids can't miss.

**Check your tablet first.** With USB debugging on, from a computer:

```bash
adb shell input keyevent 26    # Power: toggles the screen
adb shell input keyevent 223   # Sleep: screen off
adb shell input keyevent 224   # Wake:  screen on
```

Then plug any USB keyboard into the dock, turn the screen off, and press a key: most tablets wake,
but some manufacturers block wake-up from USB devices. If either test fails, use the schedule and
motion detection instead.

**Build the button** (~€10): a Raspberry Pi Pico (or any CircuitPython board with native USB), a
momentary push button wired between **GP15** and **GND**, and a USB cable to the dock.

1. Install [CircuitPython](https://circuitpython.org/board/raspberry_pi_pico/) on the Pico.
2. Copy the `adafruit_hid` folder from the
   [Adafruit CircuitPython bundle](https://circuitpython.org/libraries) into the Pico's `lib/`.
3. Save this as `code.py` on the Pico:

```python
import time

import board
import digitalio
import usb_hid
from adafruit_hid.consumer_control import ConsumerControl

# USB HID "Consumer" usage codes. Android (via Linux) maps 0x30 to its Power
# key and 0x32 to its Sleep key.
POWER = 0x30
SLEEP = 0x32

consumer = ConsumerControl(usb_hid.devices)
button = digitalio.DigitalInOut(board.GP15)
button.switch_to_input(pull=digitalio.Pull.UP)  # pressed = connected to GND

was_up = True
while True:
    is_up = button.value
    if was_up and not is_up:
        # A short press-and-release of Power: screen off, or back on.
        consumer.send(POWER)
        time.sleep(0.3)  # debounce
    was_up = is_up
    time.sleep(0.01)
```

To use **Sleep / Wake** (two buttons, or one that only turns the screen off) instead of the
Power toggle, send `SLEEP` instead of `POWER`.
A ready-made programmable one-key USB "macro pad" set to the *Power* media key does the same job
without soldering.

The dock must keep the button powered while the screen is off — any dock that also charges the
tablet does.

---

## 4. After the screen comes back

While the screen is off, Android may pause the kiosk page. It catches up on its next poll; if
anything still looks stale, press **🔄 Rafraîchir**.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| 🌙 shows a black page instead of turning the screen off, in Fully | Turn on **Advanced Web Settings → Enable JavaScript Interface** (PLUS), then press 🔄 Rafraîchir |
| Fully "turns off" the screen but it only dims | Give Fully **Device Admin** rights (Android Settings → Security → Device admin apps) |
| The USB button does nothing while the screen is off | Your tablet blocks wake-up from USB; rely on the schedule / motion detection, or the power key |
| Screen wakes on its own at night | Lower Fully's motion-detection sensitivity, or disable motion detection during the sleep schedule |
| A lock screen appears after waking | Set **Screen lock** to **None** |
| Kiosk can't reach the backend | Same as the Chromebook: check the NAS IP, and that ports 8000 and 12345 are reachable on the LAN |
