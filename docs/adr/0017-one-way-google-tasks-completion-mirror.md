# ADR-0017: One-Way Google Tasks Completion Mirror

**Date:** 2026-09-07
**Status:** Accepted

## Context

A parent configures their chores as recurring tasks directly in the Google
Tasks UI ("repeat every weekday") and expects Google Tasks to reflect what
the kids have already ticked off on the kiosk. In practice it never did:
`complete_task()` (`backend/app/services/tasks.py`) only ever wrote to the
local SQLite DB. `complete_google_task()` — a PATCH-to-`completed` helper —
already existed in `backend/app/services/gtasks_sync.py` with its own
passing unit test, but nothing called it. ADR-0012's decision text said "the
server marks that remote Google Task completed," but that was never wired
up; `docs/spec/functional-spec.md` ("Our system **never** writes to Google
Tasks") and this module's own docstring both described the as-built
(no-write-back) state instead of the originally intended one.

Before wiring it up, we checked whether Google Tasks' own recurrence engine
could be leveraged so kids-tada wouldn't have to manage "does this task come
back tomorrow" at all. It can't, as far as the public API is concerned:
the Google Tasks API v1 `Task` resource has no recurrence field —
`id`, `etag`, `title`, `notes`, `status`, `due`, `completed`, `deleted`,
`hidden`, `links`, `parent`, `updated` is the complete list (mirrored on
googleapis.dev). Google's own issue tracker has a standing feature request,
["Expose recurrence via the API"](https://issuetracker.google.com/issues/170131592),
confirming it isn't there; third-party tools (e.g. the `gogcli` project's
[issue #401](https://github.com/openclaw/gogcli/issues/401)) report the same
gap and resort to client-side workarounds. So a task's "repeat every
weekday" rule is only interpretable inside Google's own first-party apps —
kids-tada has no way to read it, and no verified way to know whether
completing a task via the API causes the same server-side "advance to
tomorrow" that tapping it in Google's own UI does. That's a real open
question we can't test from a sandboxed CI environment (no live Google
credentials, no network egress to Google's endpoints).

## Decision

Ship the mirror one-way, without guessing at the unverified part:

- `complete_task()` best-effort PATCHes the matching Google Task to
  `status: completed` after the local DB commit succeeds.
- `undo_task()` (ADR-0014's "↩ Annuler") best-effort PATCHes it back to
  `status: needsAction`, symmetrically.
- Both writes are non-blocking: any exception is caught and logged
  (`logger.exception`, same resilience pattern as
  `validate_google_tasks_access`) and never changes the local response —
  the local DB stays the sole source of truth for coins, undo, and "is this
  done today" (ADR-0003), unchanged.
- kids-tada does **not** attempt to reset the Google Task back to
  `needsAction` on its own the next day. Whether that happens automatically
  is left entirely to Google's own recurrence handling, which the household
  will observe for real (their tasks are genuinely configured to repeat).
  If it turns out Google doesn't reset it on its own, that's a deliberate,
  known gap for now — building auto-reset logic against an unverified
  assumption isn't worth the risk of writing to a parent's real Google
  account based on a guess. A follow-up ADR can add it once the real-world
  behavior is actually known.

Because the read side (`get_todays_tasks()`) previously assumed a Google
Task never leaves `needsAction`, mirroring completion required a change
there too. Rather than special-case "still needsAction, or completed-but-only-
if-completed-today" (an earlier draft of this ADR did exactly that, and it
was wrong — see below), `_all_google_tasks()` simply fetches **every** status
unconditionally and lets our own `task_occurrences` rows (scoped by date)
keep deciding "done today" end to end, exactly as before this ADR. Google's
`status` field is written to (one-way) but never read back into any
decision kids-tada makes. This keeps two existing behaviors intact once
Google's copy flips to `completed` mid-day:
1. A just-completed task keeps showing up with its checkmark for the rest of
   the day (`docs/spec/functional-spec.md`: "Completed tasks show a
   checkmark").
2. A same-day duplicate tap still resolves to `409 Already completed`, not a
   404/403 "task not found" — the same check feeds `complete_task()`'s
   ownership lookup.

It also fixes what would otherwise be a real regression: a task Google shows
`completed` from an *older*, unreset day (its recurrence — real via the
Google Tasks UI, but invisible to kids-tada per Context above — hasn't
advanced it back to `needsAction` on its own) must still show up, as
pending, on **both** the kiosk and the parent's Admin app, since both read
the same `GET /children/{id}/tasks` endpoint. An earlier version of this
change excluded that case ("stays invisible until Google resets it"), which
would have made both interfaces silently lose visibility into a task the
moment its Google-side status went stale — exactly the failure mode a
parent relies on the Admin app to catch. Fetching unconditionally, with our
own DB the sole authority on "done today," removes that gap entirely: it no
longer matters whether or when Google resets its own copy.

## Consequences

- A parent's Google Tasks view now matches what the kiosk shows for
  same-day completions and undos, addressing the original confusion.
- The kiosk and the parent's Admin app always show every mapped task —
  `needsAction` or `completed`, fresh or stale in Google — with completion
  decided purely by local `task_occurrences` rows. Whether or not Google's
  own recurrence ever resets a task's status on its own no longer affects
  what either interface can see or do; it only affects what a parent
  additionally sees checked off if they open the Google Tasks app itself.
- No schema change: `TaskOccurrence.google_task_id` (already stored) is
  enough to re-resolve a task's current Google-side list/status at undo
  time; no new columns, no Alembic migration.
- `fetch_tasks_for_children` now requests `showCompleted=True,
  showHidden=True` from `tasks.list`, since Google hides completed tasks by
  default — every task dict is also tagged with `_list_id` (needed for the
  completion/undo PATCH calls, alongside the existing `_list_time`/
  `_list_label` tags).
- All Google Tasks writes remain best-effort: a network blip or API error
  never blocks a coin award or an undo — only the local DB write matters for
  the response.
- Layers on top of the atomic single-write completion fix ("Make task
  completion a single atomic write"): the Google Tasks mirror call happens
  strictly *after* that local transaction commits successfully (or is caught
  as a duplicate), so a Google API failure can never leave the coin award
  and occurrence row split across two states — it can, at most, leave
  Google's own checkbox temporarily out of sync with an otherwise-fully-committed
  local completion.
