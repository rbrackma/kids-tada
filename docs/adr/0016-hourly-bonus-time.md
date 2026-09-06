# ADR-0016: Hourly Bonus Time Instead of Fixed Bands

**Date:** 2026-09-06
**Status:** Accepted

## Context

A `CoinBonus` carries a `time_band` field so the screen kiosk can slot a manually-granted
bonus into its chronological timeline alongside real Google Tasks-derived sections. Until
now that field was one of four fixed band words — `matin` / `apres_midi` / `soir` / `nuit`
— inherited from the original task-highlighting design in ADR-0009 (since superseded: real
tasks now carry an actual `HH:MM` from their Google Tasks list title, not a coarse band).
Bonuses never followed that migration, so they were the last place still using the old
4-bucket vocabulary.

This was reported directly as a usability problem: a parent granting a bonus could only
say "sometime in the morning," not the specific hour a task section actually starts, so a
bonus routinely landed in its own synthetic timeline slot instead of next to the task it
was actually about. Separately, the Admin dropdown offering these bands was missing
`nuit` entirely (a pre-existing bug — the admin's `TimeBand` type only had 3 of the 4
values), so a night-time bonus couldn't even be created through the UI.

No ADR previously documented the bonus/`time_band` design itself; two existing references
to "ADR-0013" for bonus behavior (a comment in `frontend/apps/screen/src/App.tsx`, and
ADR-0014's own text) actually point at the coin-*pooling* ADR by mistake, unrelated to
bonuses — a pre-existing citation mix-up, fixed alongside this change.

## Decision

`time_band` becomes an actual on-the-hour clock time, `"06:00"` through `"22:00"`
(17 values, matching the household's realistic waking hours), instead of a band word.

- **Backend** (`backend/app/schemas/__init__.py`): `TimeBand` is now a `Literal` of the
  17 exact `"HH:00"` strings — still self-documenting/OpenAPI-visible like the old 4-word
  enum, just longer. `CoinBonus.time_band` (`backend/app/models/__init__.py`) needed no
  schema change at all — it was already a plain, unconstrained `String` column; only its
  comment changed. The service layer (`services/bonuses.py`) was already a fully opaque
  pass-through and needed no change.
- **Admin** (`frontend/apps/admin/src/App.tsx`): the bonus form's band dropdown becomes an
  hourly one, 06:00–22:00, generated from a plain array rather than a label map (the value
  *is* the display text now).
- **Screen kiosk** (`frontend/apps/screen/src/App.tsx`): the `Band`/`BAND_ANCHOR`/
  `BAND_LABEL` indirection that mapped each band word to one fixed representative clock
  time is deleted outright — a bonus's `time_band` is already a real `"HH:MM"`, so it can
  be used directly. A bonus now joins an existing task section at the same clock hour if
  one exists (e.g. an `08:00` bonus lands right alongside an `08:00 · Matin` task section
  from Google Tasks), rather than always generating its own separate section.

## Consequences

- A bonus can be positioned exactly where it's meaningful on the kiosk timeline, and can
  share a section with the task it's actually praising, instead of always floating in its
  own coarse-band slot.
- The admin dropdown covers the full day (06:00–22:00) instead of 4 buckets, and the
  previously-missing "night" option is gone by construction — there's no longer a
  privileged subset of hours that needs separate enum entries.
- **Not addressed:** existing `CoinBonus` rows created before this change still hold the
  old band words (`"matin"`, etc.) in their `time_band` column — no migration was run,
  since the column was never constrained at the DB level. Historical/revoked/claimed
  bonuses from before this change display their raw legacy value as-is; this only affects
  already-resolved bonuses, not anything actionable going forward.
- No day-granularity finer than one hour is supported (e.g. "08:30") — matches the
  household's actual need (task lists are themselves scheduled on the hour or half-hour
  via their own list title, per the list-driven timeline design) without over-engineering
  bonus scheduling to arbitrary minute precision.
