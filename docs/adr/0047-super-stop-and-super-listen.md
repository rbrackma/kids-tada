# ADR-0047: Super stop & Super j'écoute — Superhero Countdowns Started from the Kiosk

**Date:** 2026-11-11
**Status:** Accepted, implemented.

**See also:** [ADR-0013](0013-configurable-coin-pooling.md) (the family coin pool) ·
[ADR-0025](0025-additive-schema-repair.md) (new columns need the one-click schema update)

## Context

The admin's « Comptes à rebours » let a parent start an on-screen countdown that costs coins if the
child doesn't tap « j'ai compris » in time. Two problems in practice:

- Starting one meant going to the admin page — too slow in the moment. Parents want to start it
  right from the kiosk, in a few clicks.
- A child could tap « j'ai compris » immediately, without actually stopping. And starting a
  second countdown for the same child silently **replaced** (superseded) the first one.

We also want the countdowns to feel like a game: a superhero helps the child listen.

## Decision

Every countdown gets a `mode`:

- **Super stop** (`stop`) — "stop doing X". The countdown cannot be acknowledged while it runs.
  Once it reaches zero the kiosk asks « As-tu vraiment arrêté X pendant tout ce temps ? »:
  - « Oui » → no penalty (`acknowledged_at`);
  - « Non » → the normal penalty (`penalty_source="admitted"`);
  - no answer within `STOP_ANSWER_SECONDS` (5 min) → the normal penalty (`timeout`).
  The banner warns from the start that a cheat costs double. If a parent later finds out the child
  lied, the admin's « Triche ! » button applies `CHEAT_MULTIPLIER` (2) × the penalty
  (`penalty_source="cheat"`).
- **Super j'écoute** (`listen`) — "do these tasks before the end". The parent picks any of today's
  remaining tasks (stored as their occurrence ids) plus optional free-text tasks. Real tasks are
  ticked in the child's normal task list; free-text ones are ticked on the banner. As soon as
  everything is ticked the countdown succeeds on its own (the sweep, or the last free-text tick);
  otherwise the penalty applies at the deadline (+ the usual 60 s grace).
- `None` — a classic countdown from before this ADR, unchanged (acknowledge any time). It stays
  the API default so a kiosk that hasn't reloaded yet keeps working.

The kiosk's top bar gets an « Appeler un super-héros » button: who (each child, showing which
cagnotte pays, or the whole pool), penalty −1…−10 (default −3), time limit (default 15 min),
mindset, then the Stop choice (admin-curated per-child list, `super_stop_options`, plus free text)
or the Listen tasks. Only penalties can be set from the kiosk — nothing a child could use in its
own favour. There is no PIN: a child starting one only challenges itself.

**Several countdowns run side by side.** Starting one never supersedes another;
`GET /children/{id}/countdowns` returns all of them and the kiosk shows one banner each.
`superseded_at` stays in the schema for old rows only.

The admin section is renamed « Super stop & Super j'écoute ». It manages the per-child stop list,
can still start a Super stop, and for each countdown (kiosk-started ones included) can change the
duration and penalty while it runs, cancel it, force the penalty, or apply the cheat penalty.

## Consequences

- New nullable columns on `countdowns` (`mode`, `source`, `listen_tasks`, `extra_tasks`,
  `applied_penalty_coins`): after deploying, apply the pending schema update in Admin's
  🗄 Base de données section (ADR-0025). The new `super_stop_options` table is created on start-up.
- The free-text Listen tasks are honour-system ticks, like the Super stop answer — the doubled
  cheat penalty is the deterrent.
- `CHEAT_MULTIPLIER` is duplicated in the kiosk (`SuperHero.tsx`) for the warning text.

## Addendum — taking a child off the kiosk picker

A parent can untick a child under « Qui peut être choisi sur le kiosque ? » in the Admin
section (`PUT /children/{id}/super-hero {"enabled": false}`). That child is no longer offered
under « Pour qui ? » on the kiosk (`/config` now carries `super_hero_enabled`, and the kiosk
re-reads `/config` every minute), and the backend refuses a kiosk-sourced countdown for them
(403). « Toute la fratrie » stays available while at least one pooled child is still enabled.
The Admin page can still start a Super stop for anyone. Stored in the new
`super_hero_disabled_children` table (a row = disabled), created on start-up.
