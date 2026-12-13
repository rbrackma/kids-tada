---
name: admin-history-lists
description: Use whenever an Admin section (frontend/apps/admin) shows, or a backend endpoint returns, a list that keeps growing over time — countdowns, bonuses, claims, grants, completions, GIFs, logs, any "history". Keeps today's items open and folds the rest behind a paged "Historique" (10, then 100 more), per ADR-0053, so Admin never loads a whole table.
---

# History lists in Admin (ADR-0053)

## The rule

- **Current items** (what a parent can still act on, usually "today" or "running") stay open.
- **Everything older** goes in `<HistoryList>` (`frontend/apps/admin/src/ui.tsx`): folded,
  10 most recent on opening, then « Afficher 100 de plus ».
- **The backend never returns a whole history table.**

## Backend: a history endpoint

1. Accept `limit: int | None = Query(default=None, ge=1, le=500)` and `before_id: int | None`.
2. Order newest first, with `id` as the tie-breaker; filter `id < before_id` when given;
   apply `limit` in SQL (`.limit(limit)`), never by slicing a full `.all()`.
3. Without `limit`, keep the endpoint's previous behaviour (an Admin tab open across a deploy).
4. If the list has a "current" part, offer it separately (`?scope=current` / `?scope=history`,
   or a dedicated endpoint) so the open part doesn't page.
5. Test: limit respected, `before_id` continues where the last page stopped, newest first.

## Frontend

```tsx
<HistoryList<Countdown>
  fetchPage={(beforeId, limit) => fetchCountdownHistory(beforeId, limit)}
  getId={c => c.id}
  renderItem={c => <CountdownRow countdown={c} />}
  reloadKey={version}   // bump after a change on the page
/>
```

`fetchPage` must pass `limit` through: `HistoryList` asks for one more than it shows, to know
whether a « plus » button is needed.

## Don't

- Don't fetch everything and hide it with CSS or `.slice()` — that's the cost this avoids.
- Don't poll the history part; only the current part polls.
