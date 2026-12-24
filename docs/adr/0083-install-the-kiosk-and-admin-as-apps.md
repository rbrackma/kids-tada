# ADR-0083: Install the Kiosk and Admin as Apps

**Date:** 2026-12-24
**Status:** Accepted, built. Not yet tried on a real iPhone, iPad or Android device.

**See also:** [ADR-0056](0056-first-run-onboarding.md) (the one-time pointer), [ADR-0060](0060-portrait-kiosk-one-line-top-bar.md)
(the top bar), [ADR-0075](0075-no-https-at-home-a-tunnel-instead.md) (no https at home).

## Context

Both pages are opened by typing an address, and the browser's bars take room from the wall screen. Phones and
tablets can put a page on the home screen like an app, but few people know where that is.

## Decision

1. **Each page describes itself as an app** (`public/manifest.json`, the tags in `index.html`): its own name (« Kids-TaDa Kiosk »,
   « Kids-TaDa Admin »), its own icon, opened without the browser's bars. The icon shows two children on
   their screen; Admin's is the same in dark, with a lock in front.
2. **The steps are said once, where they are useful:** on a phone or tablet that shows the page in a browser. On the
   kiosk, a strip under the top bar, after the pointer to ❓ Help; in Admin, a card on « Aujourd'hui ». Closed once, it
   stays away. Not on a computer, not in the demo, not in the installed app or Fully Kiosk Browser.
3. **They can always be found again:** kiosk ❓ Help → « Bien démarrer »; Admin → the links on the left (☰ on a phone).
4. **Four steps, for iPhone / iPad (Safari) and Android (Chrome)**, opening on the device in hand.

## Consequences

- **At home the pages use http.** An iPhone or iPad should still open them without bars; Android only installs a real app
  over https, so it may keep the address bar. The steps say so. Fully Kiosk Browser remains the better choice for an
  Android wall screen ([guide](../how-to/setup-android-tablet.md)).
- On an iPhone or iPad the installed app keeps its own storage, apart from Safari's.
- The icons are drawn in `icon.svg`; the `.png` files are made from it. `icon-maskable-512.png`
  has more margin, because Android may cut it to a circle. A device keeps
  the icon it was installed with.
