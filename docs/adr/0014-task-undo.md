# ADR-0014: Task Undo (Parent Correction)

**Date:** 2026-09-06
**Status:** Accepted

**Amended 2026-09-21:** completing a task again after an undo now earns a fresh coin — see
[Completing again after an undo](#completing-again-after-an-undo). The "known limitation" this
ADR first shipped with is gone.

## Context

Flow 5 ("Parent Corrections & Incentives") has always been documented as not
implemented — the admin panel's "↩ Annuler" button on a completed task was
disabled with a tooltip saying so. Parents need a way to reverse a mistaken
task completion (a child tapped the wrong task, or lied about doing it) —
both the task's completed state and the coin it earned need to be undone.

The reward/redemption economy is the other half of Flow 5, but it's a
separate, much larger piece of work (a new catalog, a brand-new kiosk screen
for requesting a reward, and hold/release coin semantics) — deliberately out
of scope here.

## Decision

Undo reuses the exact pattern already established for coin bonus revocation
(`CoinBonus.revoked_at`): mark state on a nullable timestamp rather than
deleting anything, and reverse coins with a new negative ledger row rather
than touching the original.

`task_occurrences` gains `undone_at: datetime | None` — mirrors
`coin_bonuses.revoked_at`. A row still means "this was completed" for audit
purposes (who, when), but `get_todays_tasks()` only counts it as currently
completed when `undone_at IS NULL`, so the kiosk shows the task as pending
again immediately.

`POST /children/{id}/tasks/{occurrence_id}/uncomplete`:
1. Look up the occurrence; 404 if it doesn't exist.
2. Ownership check — 403 if it belongs to a different child (ADR-0008 style).
3. 409 if already undone.
4. Find the original award row (`CoinTransaction` with that
   `task_occurrence_id` and a positive `amount`) and reverse **that exact
   amount** — not the current `DEFAULT_COIN_VALUE` — so it stays correct even
   if the coin value has changed since the original completion.
5. Set `undone_at`, commit.

## Consequences

- A parent's mistake is fully correctable: the task reappears as pending, and
  the coin comes back out of the balance (or the family pool, if pooled —
  ADR-0013 — since it reads through the same `get_balance()`).
- ~~**Known limitation, accepted as a trade-off:** the same occurrence can't be
  completed for a fresh coin again the same day after being undone.~~ **Fixed
  — see the section below.** This was accepted as "a rare case", and it was not:
  a parent undoes a tick the moment a child claims something they have not done,
  and the child then does it and ticks again. What they saw was the celebration
  animation with no coin, and a few seconds later the task back to not-done, so
  they tapped it again, indefinitely.
- Nothing is ever deleted — `task_occurrences` keeps the full history of every
  completion and every undo, same as the coin ledger keeps every award and
  reversal.

## Completing again after an undo

**Decision.** Ticking a task whose occurrence was undone **revives that same row** and pays
a **fresh coin**. No new occurrence id, no versioning scheme — the id stays
`{google_task_id}_{date}`, so nothing that reads it changes.

In one transaction (`_revive_undone` in `services/tasks.py`):

1. `UPDATE task_occurrences SET undone_at = NULL, completed_at = now WHERE id = ? AND undone_at IS NOT NULL`.
2. **Release the unique key**: the coin row from the earlier tick is detached
   (`task_occurrence_id` set to `NULL`). It keeps its amount, reason and date, and the reversal
   that cancelled it is untouched, so the ledger still reads **+1, −1, +1**. Only the *latest*
   award stays attached to the occurrence, which is what a later undo looks up.
3. Insert the new award, which now owns the key.

**The gate.** Step 1's `undone_at IS NOT NULL` filter is what makes two taps landing right
after an undo pay **once**. Whichever `UPDATE` matches no row loses and gets the ordinary `409`.
Without it, the second tap would detach the *first tap's* new coin and pay again.
A tap on a task that is *not* undone still hits the unique constraint as before (ADR-0005),
so a plain double tap is unchanged.

**No cap.** Homework caps re-payouts at two (ADR-0024) because *the child* can untick there.
Here only a parent can undo, so a loop needs a parent taking part in it. The child cannot farm it.

**Why not just relax the constraint?** The unique constraint is the real idempotency gate for a
tap (ADR-0005); it stays exactly as it was. Releasing the key by detaching the *old* coin keeps
that guarantee while letting a legitimate second completion through.

**Google Tasks** is completed again on the second tick, like the first (ADR-0018).

**Cost.** The old coin row no longer points at its occurrence, so "which coin belonged to
this task, first time round?" is answered by amount and date rather than by key. Nothing reads
that today.
