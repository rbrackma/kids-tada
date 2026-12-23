# ADR-0057: The Kiosk Runs on Old Tablets — a Legacy Build and an On-Screen Start Error

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20). The supported minimum was raised by [ADR-0062](0062-too-old-screen-banner.md): the older-browser build still starts the page, but below iOS 14.5 / Chrome 84 the screen shows a "too old" banner

**See also:** [ADR-0050](0050-help-and-assistance-on-the-kiosk.md) (the ❓ Aide button) ·
[ADR-0051](0051-multi-language-ui.md) (texts in fr/en/de, `Intl.PluralRules`)

## Context

Old tablets make good wall screens. An old iPad loaded the kiosk's title and nothing else: a
black page. Vite's default build targets Safari 14+. Its bundle used `??` 76 times, and Safari
before iOS 13.4 can't parse that, so the whole script failed before React drew anything. The
dark `body` background was all that showed. Two built-ins would have failed next:
`Intl.PluralRules` (iOS 13+, called while rendering any plural text) and `ResizeObserver`
(iOS 13.4+, in the super-hero name fitting).

The failure was silent. No error reached the screen, and the parents had no way to tell
"too old" from "no network".

## Decision

1. **Two bundles** with `@vitejs/plugin-legacy`:
   - **Modern bundle:** for browsers of 2022 and later (Safari / iOS 16.4), with polyfills for
     missing built-ins (`modernPolyfills`). Until 2026-12-23 it went down to iOS 12.
   - **Legacy bundle:** ES5 with core-js polyfills and `whatwg-fetch`, for iOS 9 to 16.3, old
     Android WebViews and anything without ES modules. An inline check picks the bundle.
   - Recent browsers download the modern bundle only.
2. **Guards in our code** for web APIs that core-js doesn't cover:
   - `Intl.PluralRules` falls back to the fr/en/de singular rule.
   - `ResizeObserver` falls back to the window's `resize` event.
3. **A start error on screen.** A plain-ES5 script in `index.html` runs before the app. If
   the app's script throws, fails to download, or draws nothing within 20 s, it writes
   "The screen could not start on this browser". It adds the error and the browser's user
   agent, which tell a parent what to report.
4. CSS is lowered for the same old browsers.
5. **A check** ([`check-old-tablets.mjs`](../../frontend/scripts/check-old-tablets.mjs)) fails when the legacy bundle
   isn't ES5. Vite 8 broke that silently ([ADR-0072](0072-dependencies-update-themselves.md)).

## Verification

There is no real old Safari to automate. The legacy bundles parse as ES5 (acorn,
`ecmaVersion: 5`). The built kiosk was then run
with only its legacy scripts, after deleting `fetch`, `Intl.PluralRules`, `ResizeObserver`,
`AbortController`, `Array.prototype.flat`, `Object.fromEntries` and similar from the page.
It rendered at 1024×768 against the demo backend, and a task could be ticked (+1 coin).
Removing the app's script showed the start-error text.

## Consequences

- The build takes longer (about 20 s instead of 6 s). The image grows by the legacy bundle
  and its polyfills (~180 KB gzipped), which only old devices download.
- Layout on very old Safari (before 14.1) degrades but stays usable. Flexbox `gap` and
  `aspect-ratio` are missing there, so some spacing collapses.
- A new web API used by the kiosk needs a guard, or a check that core-js polyfills it.
  Language features are handled by the build.
