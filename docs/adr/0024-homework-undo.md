# ADR-0024: Undoing a Mistaken Homework Tick

**Date:** 2026-09-11
**Status:** Accepted

**See also:** [ADR-0023](0023-homework-on-the-kiosk.md) (the display policy and coin
rules this reverses) · [ADR-0014](0014-task-undo.md) (the same problem solved for
chores) · [Enable homework](../how-to/enable-homework.md)

## Context

A kiosk is a touchscreen at child height. Taps land by accident, and with
[ADR-0023](0023-homework-on-the-kiosk.md) an accidental tap now does three things at
once: it awards coins, it marks the homework done so it disappears from the to-do list,
and it ticks the box in the school's own system.

Nothing undid any of that. The kiosk had no uncomplete endpoint, Admin had no control,
and — worse — un-ticking the item on the Pronote website got *halfway* and then stopped.
The module correctly adopted the change, but the backend treated its own completion row
as permanently authoritative:

```python
done = raw["done"] or raw["id"] in completed_ids   # local row wins, forever
```

So the kiosk kept showing it done and the coins stayed. A parent fixing the mistake in
the obvious place would see it appear to work upstream and silently not work at home,
which is worse than it plainly not working.

## Decision

Two ways back, both landing in the same place.

### A parent can undo from Admin

`POST /children/{id}/homework/{hwId}/uncomplete`, surfaced as a **Devoirs cochés** list
with an *Annuler* button. It tells the provider **first** (`done: false`) and only then
reverses locally — same ordering as completion, and for the same reason: never move
coins for something the upstream system did not accept. The school's checkbox and the
kiosk therefore agree afterwards.

Following [ADR-0014](0014-task-undo.md), the completion row is never deleted. `undone_at`
is set and the coins come back as a **new negative ledger row**, so the ledger stays
append-only and the whole episode is still readable afterwards. Reversals are tagged by
origin — `homework_undo` for a parent, `homework_undo_upstream` for the path below — so
the audit trail says *who* corrected it.

### An un-tick in the school's system flows back

Every poll reconciles: a completion whose provider item now reports `done: false` is
reversed automatically, coins included.

The trap this has to avoid is the moment right after a child's tick, when the provider
legitimately still reports `done: false` because its own push has not landed yet.
Reversing then would undo the tick seconds after it was made. The contract already
carries the signal that separates the two cases:

| Provider says | Meaning | Action |
|---|---|---|
| `done: true` | Agreed | nothing |
| `done: false`, `pending_sync: true` | Our tick is still queued — lag, not disagreement | **local wins** |
| `done: false`, `pending_sync: false` | Push landed, then someone un-ticked | **reverse** |

An item that has vanished from the window entirely (aged out, or withdrawn by a teacher)
is *not* treated as an un-tick — there is no evidence either way, so the child keeps what
they earned.

### Doing the work later still pays

An accidental tap should not cost a child the coins for actually doing the homework, so
an item pays out again after an undo. It caps at `MAX_AWARDS_PER_ITEM = 2`: without a
limit, undo/redo is an unlimited coin tap for any child who notices. Past the cap a
completion still marks the work done and ticks it upstream — it just stops paying.

This deliberately differs from chores, where [ADR-0014](0014-task-undo.md) cannot re-award
at all because idempotency there is a `UNIQUE(child_id, task_occurrence_id)` constraint on
the ledger itself. Homework coins carry a null `task_occurrence_id`, so the constraint
does not apply and idempotency comes from the `homework_completions` primary key instead —
which leaves room for a counted second award.

## Consequences

- Coins can now decrease without anyone touching the kiosk. That is the point, but it
  means a balance can change between a child looking away and looking back; the Admin
  list and the ledger reasons are what make it explicable.
- `homework_completions` gains `undone_at` and `times_awarded`. This project still has
  no migration tool — `create_all` adds tables but never columns — so on any database
  where the table already exists these must be added by hand:
  ```sql
  ALTER TABLE homework_completions ADD COLUMN undone_at DATETIME;
  ALTER TABLE homework_completions ADD COLUMN times_awarded INTEGER NOT NULL DEFAULT 0;
  ```
  (This bit during development on a dev database and is exactly the limitation
  node 7 of the [Technical Architecture](../../doc-as-code-architecture/#tech-architecture)
  table describes.) [ADR-0025](0025-additive-schema-repair.md) makes this
  self-service: Admin detects the missing columns and can add them.
- Undo needs the provider reachable, since it un-ticks upstream too. With the module
  down the Admin button reports that rather than silently reversing only locally — which
  would leave the school's system disagreeing with no record of why.
- The reconciliation runs inside the regular homework read rather than on a schedule.
  The kiosk already polls every 60s per child, so there is nothing to add; the write is
  guarded by `undone_at IS NULL` so two columns polling at once cannot both post a
  reversal.
