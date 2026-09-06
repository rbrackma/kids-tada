# ADR-0014: Task Undo (Parent Correction)

**Date:** 2026-09-06
**Status:** Accepted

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
- **Known limitation, accepted as a trade-off:** because coin-award
  idempotency is a real `UNIQUE(child_id, task_occurrence_id)` constraint
  (ADR-0005), the *same* occurrence can't be completed for a fresh coin again
  the same day after being undone — Google Tasks shows it pending and it's
  tappable, but a second completion attempt gets a silent `409`, identical to
  any other duplicate tap. Solving this properly would need a
  generation/versioning scheme on the occurrence id, which is real added
  complexity for a rare case (undo, then a genuine same-day redo). If a
  parent wants to reward a real same-day redo, a coin bonus (ADR-0016) is the
  workaround — it isn't tied to a Google Tasks occurrence at all.
- Nothing is ever deleted — `task_occurrences` keeps the full history of every
  completion and every undo, same as the coin ledger keeps every award and
  reversal.
