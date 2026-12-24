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

The idea of the superheroes came from the input of the Centre Médico-Psychologique (CMP) in France,
which helps neurodivergent children with difficulties.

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

Each child's header on the kiosk gets a 🦸 button (it was one « Appeler un super-héros »
button in the top bar until 2026-12-13): the dialog opens already aimed at that child, and only a
pooled child's dialog offers « Toute la fratrie » instead. Then penalty −1…−10 (default −3), time limit (default 15 min),
mindset, then the Stop choice (admin-curated per-child list, `super_stop_options`, plus free text)
or the Listen tasks. Only penalties can be set from the kiosk — nothing a child could use in its
own favour. There is no PIN: a child starting one only challenges itself.

**Several countdowns run side by side.** Starting one never supersedes another;
`GET /children/{id}/countdowns` returns all of them and the kiosk shows one banner each.
`superseded_at` stays in the schema for old rows only.

The admin section is renamed « Super stop & Super j'écoute ». It manages the per-child stop list,
can start a Super stop or a Super j'écoute, and for each countdown (kiosk-started ones included) can change the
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
The Admin page can still start either one for anyone. Stored in the new
`super_hero_disabled_children` table (a row = disabled), created on start-up.

## Addendum — picture per child, or text only

Each child's Super stop and Super j'écoute now has an **image** parameter, chosen in Admin
under « Image des super-héros sur le kiosque » (`PUT /children/{id}/super-hero-image
{"mode": "stop"|"listen", "image": <id>|"none"}`). The choices are fixed in
`SUPER_HERO_IMAGES` (backend/app/services/countdowns.py): `super-stop` for Super stop;
`super-listen` and the new `super-elephant` for Super j'écoute. The first one is the default.
`"none"` means text only — handy when one child likes the pictures and an older one finds them
babyish.

- `/config` carries `super_hero_images: {"stop": …, "listen": …}` per child (defaults filled
  in). The kiosk already re-reads `/config` every minute, so a change shows up without a reload.
- Kiosk: the banner and the « Quel super-héros ? » cards use the targeted child's picture. With
  text only, the banner drops the picture and puts ✋ / 👂 in front of a bigger title, and the
  picker card shows the emoji instead. A pool-wide countdown shows a picture if at least one
  pooled child has one (the first such choice). An id the kiosk doesn't know yet falls back to
  the mode's default.
- The kiosk normalises a cached `/config` that has no `superHeroImages` (written by an older
  kiosk version), so a deploy can't black out the screen.
- The pictures are SVG files drawn for this project (ADR-0059), the same in `frontend/apps/screen/public/` and in
  `frontend/apps/admin/public/super-heroes/`. Adding an image means updating
  `SUPER_HERO_IMAGES` plus the two frontend catalogues (`IMAGE_FILES` in `SuperHero.tsx`,
  `SUPER_HERO_IMAGE_CHOICES` in `heroes.tsx`).
- Stored in the new `super_hero_image_choices` table (one row per child and mode, no row =
  default), created on start-up. No schema update is needed.

## Addendum (2026-12-24): the tasks under their lists

The tasks of a Super j'écoute stand under the name of their list, in the pop-up that starts it and on the running banner, as in the
child's own column. The free-text ones come last, under « En plus ». The name is copied into `listen_tasks` when it starts; one that
was already running shows its tasks without a title.

The running banner is **low**, about half its first height: the picture, the countdown, the title and what is at stake share one row, and
the lists follow under it, side by side when they fit. The children's columns get the rest.
