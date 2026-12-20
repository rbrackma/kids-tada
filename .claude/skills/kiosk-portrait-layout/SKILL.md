---
name: kiosk-portrait-layout
description: Use whenever you design, add or move anything on the screen kiosk (frontend/apps/screen) — the top bar, banners, child columns, cards, dialogs, buttons — or write docs, screenshots or requirements about the kiosk's screen. The kiosk hangs in PORTRAIT on a 10–14-inch tablet (about 768–1024 CSS px wide); the top bar stays on one line (ADR-0060), and any layout that would wrap it must be asked about first.
---

# Kiosk layout: portrait, 10–14 inches, a one-line top bar

The kiosk is a tablet **hanging vertically** (portrait) on the wall, 10 to 14 inches. In CSS
pixels that's roughly **768 to 1024 wide** and 1024 to 1366 tall (a 10" Android tablet is
800 × 1280, an iPad 768–834 × 1024–1194, a 13" iPad 1024 × 1366). It's never landscape.
Design, test and screenshot for that.

## Rules

1. **Top bar: one line.** It never wraps (`flex-nowrap whitespace-nowrap`). From 768 px up,
   everything fits on one line, even with every alert showing. If something new doesn't fit:
   - shorten the label (`Cagnotte`, not `Cagnotte familiale`);
   - show the icon only below `lg`/`xl`, and keep the words in `title` and `aria-label`;
   - move it out of the top bar (⚙️, ❓ Help, Admin).
2. **More than one line in the top bar is the household's decision, never a default.** If a
   design would need a second line, stop and ask the parent first, in plain words: "This would
   put the top bar on two lines on a 10-inch screen. Is that OK, or should it move elsewhere?"
   Never more than two lines.
3. **❓ Help stays the last item, at the very top right** (ADR-0056): the one-time pointer
   points there.
4. **Child columns side by side in portrait** get narrow: about 380 px each for two children
   at 768 px. Check long task titles, the 🎮 card and banners at that width.

## Check before you open the PR

Open the kiosk at **768 × 1024** and **800 × 1280**, and **1024 × 1366** when text sizes change at
`lg`, with the worst case visible: the family pot on, big numbers, every ⚙️ alert, the network
warning. In the browser pane:

```js
const bar = [...document.querySelectorAll('div')].find(d => d.className.includes('flex-nowrap') && d.className.includes('bg-black/50'))
;({ height: bar.getBoundingClientRect().height, fits: bar.firstElementChild.scrollWidth <= bar.firstElementChild.clientWidth })
```

One line is about 52 px high, and `fits` must be `true`. The demo (`pnpm --filter screen dev:demo`)
has data without a backend. Turn the pot on in `src/demo/fakeBackend.ts` (`coin_pool: true`)
for the test only, and revert it before committing.

Screenshots for docs are taken in portrait too.
