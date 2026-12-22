# ADR-0028: Grades on the Kiosk ("Mes Notes") — Admin-Filtered, Coin-Earning, and Self-Clearing

**Date:** 2026-09-15
**Status:** Accepted, **amended** (2026-12-22) by [ADR-0067](0067-admin-phone-first.md): the scale has a worst and a best grade

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the module and contract this
extends) · [ADR-0023](0023-homework-on-the-kiosk.md) (the completion/coin bookkeeping this
borrows) · [ADR-0026](0026-timetable-on-the-kiosk.md) (the read-only sync pattern this borrows) ·
[Enable homework](../how-to/enable-homework.md) (configuration reference)

## Context

Pronote's "Mes notes" carries a third kind of school data, after homework (ADR-0022/0023) and the
timetable (ADR-0026): grades. Unlike either of those, a grade is not automatically something a
child should see the moment it exists — a 8/20 in maths is not a celebration, and a kiosk that
shows every grade unfiltered risks becoming exactly the kind of "too much focus on grades" a
parent explicitly did not want. What was asked for instead: a **new, good** grade shows up right
away, at the very top of the screen, worth a coin to acknowledge — and a parent decides what
"good" means, on a scale they configure (France's usual 0–20 by default), via a single slider.

A grade is also, structurally, simpler than either predecessor: it is **fully read-only**. Pronote
has no checkbox for a grade to write back to — there is nothing to push, no kiosk-wins conflict,
none of homework's `done`/`remote_done`/`push_pending` triple. It resembles the timetable's
read-only sync crossed with homework's local-acknowledgement-plus-coin bookkeeping.

## Decision

### Same module, third optional capability

Exactly ADR-0026's shape: no new container, no new login. `GET /provider` advertises
`read_grades` in `capabilities`; a module that never implements it is still a valid,
honest implementation and the kiosk simply shows no grades strip. A new endpoint,
`GET /grades?child_id=`, returns every grade for the current period (Pronote's own "Mes notes"
view — `client.current_period.grades`, no date-window math needed) as
`{id, subject, color, grade_value, out_of, date, comment}`. Grades reuse the same `Subject` row
(and any parent colour override) that homework and the timetable already use.

Sync piggybacks on the existing `sync_child()` run, its own `db.begin_nested()` savepoint so a
grades-fetch failure can never take homework's or the timetable's own already-flushed result down
with it — same isolation discipline ADR-0026 established for the timetable. A grade has no local
state either, so each sync **replaces the child's grades wholesale** rather than reconciling row
by row. A grade that cannot be parsed as a number at all ("Absent", "Dispensé", "Non noté" all come
back from Pronote as non-numeric strings) is simply never synced — there is nothing an admin
threshold could ever compare it against.

### One slider, serving two jobs at once

A `GradeSettings` row on the **backend** (not the module — this is coin/display policy, the
backend's domain, not Pronote data) holds `scale_max` (default 20) and a `[coin_threshold_min,
coin_threshold_max]` range (default 16–20), one shared setting for the whole household rather than
per child — simpler, and sufficient for this family. Admin exposes it as a plain number field
(the scale) plus two range sliders (the good-grade band).

That one range is deliberately **both** the display filter and the coin-eligible range: a grade
outside it is not shown at all, not shown-without-a-coin. A raw grade normalizes to the configured
scale before comparing (`grade_value / out_of * scale_max`), so a 9/10 test is correctly read
against a 0–20 threshold as 18/20.

### Acknowledging is local-only, and permanent

`acknowledge_grade` re-derives the grade from the *current* eligible list rather than trusting a
raw id — a grade the admin has since excluded (tightened the slider) or one already acknowledged
cannot be tapped for a second coin. A `GradeAcknowledgement` row (mirrors `HomeworkCompletion`,
keyed by the module's own stable grade id) records it and its coin, and once acknowledged a grade
never reappears — there is no "un-acknowledge" upstream to reconcile against, unlike homework's
kiosk-wins pull.

**Deliberately no undo**, unlike homework's ADR-0024. A grade has no upstream state to keep in
sync (nothing to un-tick in Pronote), and the feature's whole point is to be a low-friction,
occasional celebration rather than a second bookkeeping surface — a mistaken tap is corrected with
Admin's existing manual coin-adjustment tool instead.

### The strip: no persistent empty state, the very top of the screen

Unlike homework and the timetable, the grades strip has **no placeholder for "nothing to show"**.
It mounts only while `grades.items.length > 0`, above even the timetable — "the very top" was the
literal request, and a new good grade is a rarer, more celebratory event than either of the other
two. Tapping a row removes it from the list immediately (optimistic, same pattern as homework's
tick); once the list is empty, the whole strip is gone. That is what keeps grades from becoming a
permanent fixture: it exists only for the moment there is something new and good to see.

### Degrades exactly like homework and the timetable

`enabled` resolves per child against the provider's coverage **and** its advertised `read_grades`
capability. An unreachable module returns `available: false` and the kiosk keeps polling rather
than erroring — the same recoverable-state handling already used twice.

## Consequences

- A new `grades` table in the module's own SQLite database, and two new backend tables
  (`grade_acknowledgements`, `grade_settings`) — all new tables, so plain `create_all()` handles
  them without needing ADR-0025's additive-repair path.
- A new coin reason (`grade_acknowledgement`) in the ledger, auditable after the fact like every
  other reason.
- No per-child grade policy: tightening or loosening the threshold changes what every child sees.
  If a household ever needs different scales per child (different ages, different schools), this
  table would need a `child_id` — deliberately deferred as unneeded scope today.
- No undo means a mis-tap's coin has to be corrected by hand in Admin's coin-adjustment tool
  rather than a dedicated reversal button — an accepted trade for a smaller, simpler feature.
- If the admin narrows the range after a grade was already shown but not yet acknowledged, it
  simply stops appearing on the next poll — there is no "was shown, now hidden" transition the
  child is told about, matching how homework's own display window already behaves when its
  settings change.
