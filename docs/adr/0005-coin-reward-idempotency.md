# ADR-0005: Coin Reward Idempotency

**Date:** 2026-08-31
**Status:** Accepted
**Source:** [02-identification-rewards.md](../mindmap/02-identification-rewards.md)

## Context

When a child taps a task, the screen sends a completion request to the server. Network retries, double-taps, or UI bugs could send the same request multiple times. The coin ledger must remain accurate regardless of duplicates.

## Decision

Each `(child_id, task_occurrence_id)` pair is unique in the `coin_transaction` table. Before inserting a new award, the server checks for an existing record. Duplicate requests return a `409 Already completed` response — no coins are added.

The `task_occurrence_id` is derived deterministically from the Google Tasks task ID and occurrence date: `{task_id}_{YYYY-MM-DD}` (see ADR-0003).

## Consequences

- Network retries are safe by design.
- A child tapping a task multiple times gets exactly one coin.
- The server is the single authority on the coin ledger — the screen never self-awards.
- The `409` response allows the screen to update its UI (show as completed) without confusion.
