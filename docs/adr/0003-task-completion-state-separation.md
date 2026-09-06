# ADR-0003: Task Completion State Separation

**Date:** 2026-08-31
**Status:** Accepted
**Source:** [01-initial-architecture.md](../mindmap/01-initial-architecture.md)

## Context

When a child marks a task as done, that state must be persisted locally and reflected in Google Tasks. The server must keep the local completion and remote task update consistent.

## Decision

Task definition (what and list-based ownership) lives in Google Tasks. Task **state** (completed, timestamp, coin awarded) lives in our SQLite database as a `task_occurrence` record keyed by `(google_task_id, occurrence_date)`.

| Concern | Owned by |
|---------|----------|
| Task title and list ownership | Google Tasks |
| Completion timestamp | Our DB |
| Coin transaction | Our DB |
| Reward history | Our DB |

## Consequences

- Completion history is durable and independent of the task list.
- If a Google Task is deleted, historical completion records remain (orphaned but intact).
- The `task_occurrence_id` must be deterministic and stable: `{google_task_id}_{YYYY-MM-DD}`.
