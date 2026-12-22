# ADR-0053: History Lists in Admin — Today Open, the Rest Folded, Loaded 10 Then 100 at a Time

**Date:** 2026-12-13
**Status:** **Accepted**, **amended** (2026-12-22) by [ADR-0067](0067-admin-phone-first.md): every history can be deleted

**See also:** [ADR-0047](0047-super-stop-and-super-listen.md) (superhero countdowns) ·
[ADR-0024](0024-homework-undo.md) (homework completions) ·
[ADR-0046](0046-screen-time-rewards-and-family-link.md) (screen-time rewards)

## Context

Several Admin sections show a list that only ever grows: every superhero countdown ever started,
every coin bonus ever given, every approved GIF. Admin fetches the **whole table** each time and
renders all of it, so the useful part — what is happening today — ends up buried under months of
finished items, and each page load (and each poll) costs more as the household uses Kids-TaDa.

## Decision

**A list that grows with time is split in two:**

1. **Current items stay open on the page** — what a parent may still act on: a running
   countdown, today's bonuses, a pending decision. Their own definition lives with each list
   (table below).
2. **Everything else is history, folded** under a *🕘 Historique* row, closed by default.
   - Opening it loads the **10 most recent** items, newest first.
   - **« Afficher 100 de plus »** loads the next 100 older ones, as long as there are any.
   - Closing and reopening keeps what was loaded; a change made on the page (a new bonus, a
     cancelled countdown) reloads it from the top.

**The backend never sends a whole history.** A history endpoint takes `limit` (capped at 500)
and `before_id` (the oldest id the page already has), and answers newest first. Admin asks for
one more than it shows (`limit=11`, then `101`): getting the extra row is how it knows there is
more, so the response shape doesn't change. Without `limit`, an endpoint keeps its old answer,
so an Admin that hasn't reloaded after a deploy keeps working.

**One shared piece of UI**, `HistoryList` in `frontend/apps/admin/src/ui.tsx`, does the folding,
the counts and the buttons; a section only says how to fetch a page and how to draw one item.

| List | Current (always open) | History | State |
|---|---|---|---|
| 🦸 Super stop & Super j'écoute | Running, or started today | Older ones | Built (`GET /countdowns?scope=…`) |
| 🎁 Coin bonuses | Given today | Older ones | Built (`GET /bonuses?scope=…`) |
| 📚 Homework completions (undo list) | — | Last 30 today | Bounded already; to move to `HistoryList` |
| 🎞️ Approved GIFs | — | — | Bounded by the limit set in Admin (ADR-0067); not a history |
| ⏱️ Screen-time grants | — | Last 14 days | Bounded already |

New lists of this kind follow the same rule; the `admin-history-lists` skill is the checklist.

## Consequences

- Admin's page loads and polls stop growing with the household's history.
- Finding something old takes one tap per 100 items; there is no search. If that becomes a
  need, a date filter on the same endpoints is the next step.
