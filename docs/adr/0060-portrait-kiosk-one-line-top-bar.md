# ADR-0060: The Kiosk Is a Portrait Screen, and Its Top Bar Stays on One Line

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20)

**See also:** [ADR-0056](0056-first-run-onboarding.md) (❓ Help at the top right) ·
[ADR-0057](0057-old-tablets-legacy-kiosk-build.md) (old tablets) · the project skill
`.claude/skills/kiosk-portrait-layout`

## Context

The kiosk hangs **vertically** (portrait) on a 10–14-inch tablet. In CSS pixels that's about
768–1024 wide. The top bar holds:
- the clock;
- the family pot ("Cagnotte familiale", its coins, and today's gains);
- ⚙️ with its alerts;
- 🔄 Rafraîchir, 🌙 Dodo, the network warning;
- ❓ Help.

With all of them, it wrapped onto two or three lines, even on the 14-inch tablet, and pushed
the children's columns down. Some docs also called the screen *landscape* (hardware
requirements, Raspberry Pi notes), which was wrong.

## Decision

1. **The kiosk is designed, tested and documented for portrait, 10–14 inches**, about
   768–1024 CSS px wide.
2. **The top bar is one line**: `flex-nowrap`, from 768 px up, even in the worst case (pot on,
   four-digit coins, every ⚙️ alert, the network warning). What makes it fit:
   - the pot's label is short: **Cagnotte** / **Pot** / **Kasse** (was *Cagnotte familiale* /
     *Family pot* / *Familienkasse*);
   - 🔄, 🌙 and the network ⚠️ show their words only from `xl` (1280 px). Below that they're
     icons, with the words in `title` and `aria-label`;
   - the word *aujourd'hui* after today's gains shows from `lg` (1024 px);
   - text is `text-lg`, `text-xl` from `lg`;
   - ❓ Help is a normal last item rather than absolutely positioned. It's still at the top
     right.
   Below it, a child's name, buttons and coins share one line. From three children on, the name moves to a line of its
   own only in a column too narrow for all of it (a 10-inch tablet), no longer on every screen.
3. **Anything that would put the top bar on a second line is asked first**, never done by
   default, and it never goes beyond two lines. The skill `kiosk-portrait-layout` makes this
   part of every kiosk design change.

## Verification

Measured in the browser with the demo's data, the pot turned on and every alert forced:

| Width | Height of the bar | Overflow |
|---|---|---|
| 768 px | 52 px (one line) | none |
| 800 px | 52 px | none |
| 1024 px | 52 px | none |

## Consequences

- On portrait tablets, 🔄 and 🌙 are icon buttons. Their meaning is in the tooltip and for
  screen readers. Children know them by the icon already.
- The docs now say portrait: hardware requirements, the Android tablet setup (turn off
  auto-rotate, set Fully Kiosk to portrait), and the Raspberry Pi notes.
