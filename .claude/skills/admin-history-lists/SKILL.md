---
name: admin-history-lists
description: Use whenever an Admin section (frontend/apps/admin) shows, or a backend endpoint returns, a list that keeps growing over time — countdowns, bonuses, claims, grants, completions, GIFs, logs, any "history". Keeps today's items open and folds the rest behind a paged "Historique" (10, then 100 more), per ADR-0053, so Admin never loads a whole table, and gives every history a delete button for one entry and for all (ADR-0067).
---

# History lists in Admin (ADR-0053, ADR-0067)

## The rule

- **Current items** (what a parent can still act on, usually "today" or "running") stay open.
- **Everything older** goes in `<HistoryList>` (`frontend/apps/admin/src/ui.tsx`): folded,
  10 most recent on opening, then « Afficher 100 de plus ».
- **The title shows the real number**, never "10+", also while it is folded.
- **Every history has a « ? »** that says deleting it changes neither the statistics nor the coins. `HistoryList` has
  that text built in; a `help` of your own must say it too.
- **Finished items of a working list are history too.** A list parents edit (rewards to win) keeps only
  what is still open, plus today's; used, done or bought ones from before go to a `<HistoryList>` under it,
  one per child or family pot. Never leave them struck through in the list.
- **The backend never returns a whole history table.**
- **Every history can be deleted**: a 🗑 on each entry, and « Tout supprimer » for all of it, beside the
  title so it works while the history is folded (`HistoryList` draws it). Both ask once more. `deleteOne` and `deleteAll` are required props, so leaving them out is a
  TypeScript error.
- **Today's entries have the 🗑 too** (`<DeleteButton>` on the row). If the entry is still going on, deleting
  ends it first without costing anything, and `question` says so (« Arrêter et supprimer ? »). If ending it
  would take something from a child, show no 🗑 until it is settled (screen time).
- **« Tout supprimer » never touches today or what is still running, and no deletion changes a coin
  balance or the stats.**

## Backend: a history endpoint

1. Accept `limit: int | None = Query(default=None, ge=1, le=500)` and `before_id: int | None`.
2. Order newest first, with `id` as the tie-breaker; filter `id < before_id` when given;
   apply `limit` in SQL (`.limit(limit)`), never by slicing a full `.all()`.
3. Without `limit`, keep the endpoint's previous behaviour (an Admin tab open across a deploy).
4. If the list has a "current" part, offer it separately (`?scope=current` / `?scope=history`,
   or a dedicated endpoint) so the open part doesn't page.
5. Add `DELETE …/history` (all: only what the history lists, with its filters) and `DELETE …/{id}`
   (one, today's included: end it first, or answer 409).
   - If coins, stats or "already done" checks read the row, **don't delete the row**: hide it with
     `services/history.py` (table `hidden_history`) and filter hidden ids out of the history query.
   - If nothing else reads it (a log), delete the row.
   - Declare the `/history` route before `/{id}`.
6. Test: after deleting all, balance and stats are the same as before, and current entries are still there
   (`backend/tests/unit/test_history_delete.py`).
7. Send the whole number in the `X-Total-Count` header (`TOTAL_HEADER` in `services/history.py`), counted in SQL with the
   same filters and without `before_id`.
8. Test: limit respected, `before_id` continues where the last page stopped, newest first.

## Frontend

```tsx
<HistoryList<Countdown>
  fetchPage={(beforeId, limit) => fetchCountdownHistory(beforeId, limit)}   // returns historyPage(res, items)
  getId={c => c.id}
  renderItem={(c, remove) => <CountdownRow countdown={c} remove={remove} />}
  deleteOne={c => sendDelete(`/countdowns/${c.id}`)}
  deleteAll={() => sendDelete('/countdowns/history')}
  reloadKey={version}   // bump after a change on the page
/>
```

`fetchPage` must pass `limit` through: `HistoryList` asks for one more than it shows, to know
whether a « plus » button is needed.

A list that is not a log but the things themselves (scans, kept GIFs) has a delete button per
item and no "delete all": there, one tap would throw away real papers. Offline packs are only copies: the newest stays
open, the older ones are a `HistoryList` with "delete all" (`confirmAll` says that files really go).

## Don't

- Don't fetch everything and hide it with CSS or `.slice()` — that's the cost this avoids.
- Don't poll the history part; only the current part polls.
