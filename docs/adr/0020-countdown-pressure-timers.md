# ADR-0020 — Countdown Pressure Timers

**Status:** Accepted
**Date:** 2026-09-09

## Context

Tasks and bonuses reward good behaviour, but a parent had no in-app way to apply
time-boxed pressure for something that needs to stop or start right now
("put the tablet down", "get ready for bed") — only an out-of-band verbal
warning, with no visible countdown and no consequence tied to it.

## Decision

Add a **Countdown** (`backend/app/models.py::Countdown`), modeled on
CoinBonus/Reward's timestamp-derived status rather than an enum, for the same
reason: it can never drift out of sync, and every transition is its own audit
trail.

- An admin starts one from the Admin app: a target (one child, or the whole
  coin-pool at once — ADR-0013), a wording (`label`, e.g. "Arrête la
  tablette" — doubles as the coin ledger's `reason`), a duration in minutes,
  and how many coins are lost if it isn't acknowledged in time.
- A fixed grace window (`GRACE_SECONDS = 60`) is always appended server-side
  after the chosen duration before it counts as expired — the child watching
  it never sees the exact number the parent typed as the true deadline.
- The kiosk shows one big banner under the top bar (not per-child-column,
  even for an individual countdown) with a live, second-by-second countdown:
  a neutral phase, an "urgent" phase (color + font size escalate) in the
  final minute, and a "grace" phase (background-color flash, *not*
  opacity-based `animate-pulse` — that would dim the digits and the
  acknowledge button exactly when they matter most) once time is up. The
  child taps "J'ai compris, j'arrête" to acknowledge before it fully expires.
- If nobody acknowledges within duration + grace, an APScheduler job
  (`sweep_expired_countdowns`, every 5s) applies the penalty automatically —
  independent of any kiosk still being online to report the expiry.
- A parent can **force** the penalty at any time from the Admin app, even
  after the child already acknowledged — e.g. a tap made in anger without
  actually complying. This is the one case where a Countdown's resolution
  isn't "whichever timestamp got set first": `enforce_penalty()` is allowed
  to run again after `acknowledged_at`, specifically to override it.
- Starting a new countdown for the same target supersedes (not deletes) any
  other still-running one for that exact target, so a repeated nag just
  replaces the old banner instead of stacking a second one.

## Consequences

- Countdown state lives entirely server-side; the kiosk is a thin, disposable
  display of it (poll `/children/{id}/countdown` every 3s, tick a local
  1-second clock between polls) — closing the kiosk tab never cancels a
  pending penalty.
- A pool-wide countdown's penalty is posted against one representative pooled
  child's ledger row; `get_balance()`'s existing pooling scope (ADR-0013)
  means the family total moves by the right amount regardless of which one.
- No new Google Tasks interaction at all — this is purely local ledger state,
  same trust boundary as bonuses and manual coin adjustments.
