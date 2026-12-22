# ADR-0068: Giphy Is Connected from Admin, Nothing in .env

**Date:** 2026-12-23
**Status:** Accepted

**Supersedes:** [ADR-0017](0017-admin-editable-giphy-keywords.md) (keywords in `.env`, changed in Admin) ·
**See also:** [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (what a child's screen may show) ·
[ADR-0067](0067-admin-phone-first.md) (the numbers of GIFs, set in Admin)

## Context

The Giphy key and each child's first keywords were lines in `.env`: edit a file on the NAS over SSH, then
recreate the backend. A mistyped key showed only as a line in the logs. Nothing told a parent that Giphy was
missing, or that it is optional.

## Decision

- **The key is pasted in Admin** (Famille → GIFs). The backend tries it with one search and keeps it only if
  Giphy accepts it. A key that fails never replaces one that works.
- **It is never given back.** Every endpoint says `not_set`, `ok` or `refused`, nothing more. It is stored as
  plain text in the database (table `giphy_connection`), like the module tokens on their volumes: whoever can
  read the NAS's files could read `.env` as well.
- **A refusal is remembered.** When Giphy answers 401 or 403, downloads stop at once and the state turns
  `refused`. The next night tries again, and one good answer clears it.
- **Keywords live only in the database.** Until a parent chooses, every child has one search, `cute cats`. No
  word at all is a choice too: no GIF for that child.
- **The kiosk's ⚙️ has a Giphy card** like the other connections: state, steps, QR code to
  [the guide](../how-to/connect-giphy.md). The key is not typed there: it is a child's screen.
- **It blinks once.** Giphy is optional, so a household that never connected it sees ⚙️ 🎞️ blink until it is
  opened once on that screen. A key that stops working blinks until fixed, like the others.

## Consequences

- Connecting takes a phone and 3 minutes, with an answer on the spot.
- The old `.env` lines are ignored and not imported: a household that used them pastes its key and retypes its
  keywords once. GIFs already kept stay.
- The ⚙️ is now always in the kiosk's top bar.
- "Blinked once" is remembered per screen, not per household: a second tablet blinks once too.
- Anyone on the home Wi-Fi can replace or remove the key, as with everything in Admin, until the parent lock of
  ADR-0049 exists.
