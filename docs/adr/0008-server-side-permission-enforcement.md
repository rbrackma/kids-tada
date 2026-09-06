# ADR-0008: Server-Side Permission Enforcement

**Date:** 2026-08-31
**Status:** Accepted
**Source:** [03-functional-spec.md](../mindmap/03-functional-spec.md)

## Context

The screen UI splits tasks by column and visually communicates ownership (ADR-0006). However, a child could interact with the wrong column — accidentally or deliberately. UI-only enforcement is not a security boundary.

## Decision

The server enforces all permission checks independently of the client. Before marking a task complete or awarding coins, the server verifies:

1. The task occurrence exists for today's date.
2. The `child_id` in the request matches the task's calendar owner (from ADR-0004 mapping).
3. The task has not already been completed for this occurrence.
4. The coin has not already been awarded (idempotency check, ADR-0005).

Any violation returns `403 Forbidden` or `409 Conflict` — no state is changed.

## Consequences

- The UI is a convenience layer, not a security boundary.
- Direct API calls, client bugs, or deliberate manipulation cannot corrupt the coin ledger.
- The admin app benefits from the same enforcement without additional code.
- Both children interacting simultaneously is handled correctly without race conditions (DB-level unique constraint on the `(child_id, task_occurrence_id)` pair).
