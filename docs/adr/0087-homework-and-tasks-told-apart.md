# ADR-0087: Homework and Tasks Told Apart, on Any Screen

**Date:** 2026-12-24
**Status:** **Accepted** (2026-12-24)

**See also:** [ADR-0027](0027-kiosk-auto-focus-scrolling.md) (homework and tasks each get half of the column) ·
[ADR-0060](0060-portrait-kiosk-one-line-top-bar.md) (the kiosk hangs in portrait)

## Context

The two halves of a child's column looked alike, so a child couldn't tell homework from the parents' own lists. On a PC in landscape
half of the height is next to nothing: with a Super j'écoute running, no homework was visible at all.

## Decision

- **Each half is an area of its own**, with a title and how much is left: « 📚 Devoirs » (with the grades, the timetable and the
  scans), on a lighter ground, and « ✅ Tâches », on a darker one. A child without school has only tasks, and no title.
- **The room a column really has decides**, measured in CSS pixels, not the kind of device:

| Room for the two areas | They stand |
|---|---|
| At least 600 wide and less than 700 high (a PC, two children) | side by side |
| Narrower, and less than 440 high (a PC, three children) | one at a time, with two buttons |
| Anything else (the tablet on the wall) | one above the other, as before |

- **Side by side or with buttons, homework comes first**, before the grades and the timetable: they would push it out of sight.
- **With buttons**, each one shows how much is left, so what is hidden isn't forgotten. Until someone taps, homework is shown while
  some is left, then the tasks. A choice lasts until midnight.

## Not chosen

- **Buttons on every screen:** the wall tablet would lose what it is for, seeing everything at a glance.
- **Buttons on every PC:** its columns are wide enough for both.
