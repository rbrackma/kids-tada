# ADR-0062: Screens Too Old for the Kiosk Get a Banner, Not a Fix

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20)

**See also:** [ADR-0057](0057-old-tablets-legacy-kiosk-build.md) (the older-browser build) ·
[hardware/README.md, Software requirements](../../hardware/README.md#software-requirements-which-devices-can-show-the-kiosk)

## Context

ADR-0057 made the kiosk start on old iPads (iOS 9–11) instead of staying black. On a real
iPad 2-era Safari it now starts, but it looks broken:
- no spacing between elements;
- colours and transparent backgrounds missing;
- buttons spread over several lines;
- the children's columns half empty.

The styling (Tailwind 3) leans on CSS these browsers don't have, above all flexbox `gap`.
Making every screen look right there would mean maintaining a second layout forever, for
tablets that get no updates. The project's effort should go to new features.

## Decision

1. **The supported minimum is a browser with flexbox `gap`**: Safari / iOS 14.5, Chrome and
   Edge 84, Firefox 63. In devices:
   - iPad Air 2, iPad 5th generation, iPad mini 4 and newer;
   - Android 7+ with a current WebView;
   - Windows with a current Chrome, Edge or Firefox.
2. **Below it, the kiosk says so** with a big red banner at the very top: "This screen is too
   old: the display may be broken", with the browser's version and a **QR code to the software
   requirements**, so a parent knows what to get instead.
3. **The banner doesn't depend on what's broken.** It's plain HTML with inline styles in
   `index.html`, shown by an ES5 check that measures a flex column with a 1 px `row-gap`. The QR
   code is an inline SVG drawn at build time (`vite.config.ts`, from `qrcode-generator`), so the
   old browser loads no script library.
   - The banner's language follows the browser's language (fr, de, otherwise en): it runs
     before the household's settings are loaded.
   - `?too-old` in the address shows it on any browser, for screenshots and checks.
4. **The older-browser build from ADR-0057 stays for now.** It's what lets the page start,
   so the children still see their columns behind the banner. No more fixes go into how
   the kiosk looks below the minimum.

## Consequences

- An old iPad still shows the kiosk, roughly, under a permanent red banner. That's on purpose:
  it's a nudge to change the screen.
- The QR code points to the GitHub page, which only works for others once the repository is
  public (ADR-0059). After the switch to kidstada.fr, change `REQUIREMENTS_URL`.
- The older-browser build can be removed later (smaller build, no legacy polyfills). Then the
  page wouldn't start at all on these browsers, and the start-error text in `index.html` would
  be all they get. The banner would need to move into that text.
