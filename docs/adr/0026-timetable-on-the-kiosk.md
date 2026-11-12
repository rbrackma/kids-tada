# ADR-0026: Timetable (Emploi du Temps) — Today and the Next School Day, Above Homework

**Date:** 2026-09-14
**Status:** Accepted

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the module and contract this
extends) · [ADR-0023](0023-homework-on-the-kiosk.md) (the display policy this borrows its "no
calendar needed" trick from) · [Enable homework](../how-to/enable-homework.md) (configuration
reference) · [Homework & Timetable Modules diagram](../../doc-as-code-architecture/#homework-modules)
(the contract and this implementation, node by node)

## Context

ADR-0022/0023 gave the kiosk homework — work to tick off, with a due date and a coin value.
What a parent asked for next is a different question entirely: **what does the school day
actually look like**, so a child can pack the right books before leaving in the morning, and
the right ones for tomorrow before going to bed. A class schedule (*l'emploi du temps*) has no
due date, nothing to complete, and nothing that earns a coin — modelling it as homework would be
wrong on every axis. It is also a more time-pressured question than homework: it has to be
answered in the few seconds a child glances at the kiosk on the way out the door, which is why it
belongs **above** the homework strip, at the very top of the timeline — the first thing the
screen shows.

Pronote already has this data — the same session the module opens to read homework also carries
the class timetable (`pronotepy`'s `Client.lessons(date_from, date_to)`) — so the question is how
to add it without duplicating ADR-0022's blast-radius machinery or reinventing ADR-0023's display
rules.

## Decision

### Same module, new optional capability — not a new container

ADR-0022 split homework into its own container because the ENT/SAML login stack is fragile and
country-specific, and an outage there must not take chores and coins down with it. A timetable
read carries exactly the **same** risk, through the exact same login — a second container would
double that risk for no benefit. Timetable ships inside `modules/pronote`, as an additional,
**optional** capability on the existing contract:

- `GET /provider` advertises `read_timetable` in `capabilities` when the module can serve one.
  Exactly like `read_homework` / `write_completion` today, a module that never implements it is
  still a valid, honest implementation — the kiosk hides the strip rather than erroring.
- A new endpoint, `GET /timetable?child_id=&date_from=&date_to=`, returns lesson blocks:
  `{id, subject, color, day, start, end, room, teacher, canceled}`.
- **There is no write side.** A lesson has nothing for the kiosk to tick or push back — the
  school's timetable is the entire truth, end to end. That means none of homework's `done` /
  `remote_done` / `push_pending` triple and none of its kiosk-wins reconciliation exist here;
  there is simply nothing to conflict with.

### One login fills both tables

Sync piggybacks on the existing `sync_child()` run: same ENT login, same
`PRONOTE_SYNC_INTERVAL_SECONDS` cadence, same `pronote_lookahead_days` window, now also
populating a new `lessons` table. Because a lesson carries no local state worth protecting, the
sync does not do homework's per-row reconciliation — it **replaces the synced window wholesale**
(delete, then reinsert) on every run, which is simpler than the homework path and loses nothing,
since nothing local could have diverged from it in the first place.

### Colour is inherited, not reinvented

A lesson's subject resolves to the **same `Subject` row** — and any parent colour/display-name
override — that homework already uses. This is what makes "a small colour code to quickly grasp
which book to take" actually work in practice: the colour a parent sees on a homework card in the
evening is the same colour on tomorrow's timetable chip the next morning. No second palette, no
second admin screen.

### "Next school day" needs no calendar, exactly like ADR-0023

The backend endpoint, `GET /children/{child_id}/timetable`, returns two lists —
`today` and `next_school_day` (with its weekday label) — computed server-side so the kiosk has
nothing to work out. "Next school day" is **the first date after today that the synced window
actually has a lesson on**, not literally tomorrow: a Friday's tomorrow is an empty Saturday, and
a public holiday has no lessons either. Same trick ADR-0023 uses for homework's base cutoff, for
the same reason — it needs no school calendar, no holiday table, and it is correct even for a
fortnightly A/B timetable, since it reads what was actually synced rather than assuming a fixed
weekly pattern. Bounded by the sync window, so a summer-length gap with nothing to find simply
leaves the second column empty instead of scanning forever.

### The strip: two columns, no interaction

A new strip sits above the homework strip, above the chore sections — the first thing on the
kiosk. Two columns side by side, **"Aujourd'hui"** and the next school day's name (e.g.
**"Lundi"**), each a compact vertical stack of small chips — one per period, ordered by start
time, a short subject label plus its colour swatch. A cancelled lesson stays visible, struck
through, rather than disappearing — the same "never silently hide a change" principle already
used for a revoked bonus and an undone homework tick, and a cancelled first period is exactly the
kind of thing worth a child noticing, not losing.

It is deliberately **not tickable and has no detail panel**. Unlike homework, there is nothing to
incentivise or reveal further — the whole point is a form factor fast enough to read in the two
seconds a child actually spends looking at it, so there is nothing to tap.

### Degrades exactly like homework

`enabled` is resolved the same way as ADR-0023: per child, against the provider's own coverage
**and** its advertised `read_timetable` capability. A child the module does not cover, or a module
version that never added the capability, sees no timetable strip at all — not an empty one. An
unreachable module keeps the kiosk's last cached copy with the same staleness badge already used
for homework (ADR-0021), and the fetch is caught separately from homework's own poll so neither
can take the other down.

## Consequences

- The kiosk polls one more endpoint per child, folded into the existing poll cycle with its own
  try/catch — the same isolation discipline ADR-0023 already established for homework.
- A new `lessons` table in the module's own SQLite database. It is a new table, so plain
  `create_all()` handles it — [ADR-0025](0025-additive-schema-repair.md)'s repair path is not
  needed for this change.
- No new coin reasons and no new Admin write surface: the one per-subject control that matters
  (colour, display name) already exists for homework and now does double duty for the timetable.
- No "reveal more" control, unlike homework's work-ahead panel: a timetable is not something to
  get ahead on, so there is deliberately nothing to incentivise past "the next day that matters".
- If Pronote ever reports a lesson id that turns out to be stable (unlike homework's, which
  rotates per session — ADR-0022), it would not change anything here, since the wholesale
  replace-per-sync approach never relies on it being stable across runs.

## Addendum — the school day at a glance

Above the two columns, one bold line states the day's span: « Aujourd'hui : 8:00 – 17:00 »,
the first held lesson's start to the last held lesson's end (cancelled lessons are ignored, so a
cancelled first period shows the later start). With no class today it reads « Pas cours
aujourd'hui · lundi : 9:00 – 16:00 » for the next school day. Computed on the kiosk from the
lessons it already receives; no backend change.
