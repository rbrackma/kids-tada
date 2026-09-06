# ADR-0013: Configurable Coin Pooling (Shared vs. Per-Child Balance)

**Date:** 2026-09-06
**Status:** Accepted

## Context

Coin balances were always computed per child: `coin_transactions` filtered to that
child's own `child_id` (ADR-0005). Once more than one child is configured, that
means the kiosk and admin panel show separate, directly comparable numbers side by
side — inviting sibling rivalry ("who has more coins today") rather than the
cooperative, encouraging tone the system is meant to have. A family may prefer
their children's coins to work as one shared pool instead: whichever child
completes a task adds to a common total both children see, so an uneven day
(one child does more tasks than the other) isn't something to compare.

At the same time, families grow. A newly added child shouldn't be forced straight
into an existing shared pool — they may need to get used to completing tasks and
earning coins on their own footing first, before joining the shared economy.

## Decision

Pooling is **opt-in, resolved per child, with a family-wide default**:

- `COIN_MODE=individual|shared` in `.env` sets the default for the whole family
  (default: `individual` — no behavior change for existing setups).
- Each child can override that default with `CHILD_N_COIN_POOL=individual|shared`.
  A newly added child that omits this just follows `COIN_MODE`.

Both are resolved once, at config load time, into `ChildConfig.coin_pool: bool`
(`backend/app/core/config.py`).

Pooling is implemented as a **read-time aggregation change, not a schema or
write-path change**. `coin_transactions` still records exactly which child
completed each task (ADR-0003's audit trail is untouched, and idempotency —
`UNIQUE(child_id, task_occurrence_id)`, ADR-0005 — is unaffected). Only
`app/services/coins.py::get_balance()` changes: a pooled child's balance sums
every pooled child's rows; a non-pooled child's balance only ever sums their own,
and their rows are never included in anyone else's total.

`GET /children/{id}/tasks` and `POST .../complete` already compute their
`coins`/`balance` fields via `get_balance()`, so both endpoints return the correct
number automatically — no API contract change beyond exposing each child's
`coin_pool` flag on `GET /config`, so the frontends know how to display it (one
shared banner for pooled children, individual counters for the rest, rather than
guessing from the numbers).

## Consequences

- A family can turn on `COIN_MODE=shared` and both existing children immediately
  see one combined total, with no data migration — history already has the right
  shape.
- A child added later stays on their own individual balance by default unless the
  family has set `COIN_MODE=shared`, and can always be pinned to
  `CHILD_N_COIN_POOL=individual` regardless of the family default.
- Reward redemption, once built, reads balance through the same `get_balance()` —
  it will automatically respect each child's pool membership without further
  changes.
- A parent can still see exactly who completed what in the admin completion log;
  pooling only changes what balance number is *shown and spent*, not what's
  *recorded*.
