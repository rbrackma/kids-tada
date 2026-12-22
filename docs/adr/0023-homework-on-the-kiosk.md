# ADR-0023: Homework on the Kiosk — Display Policy and Work-Ahead Incentive

**Date:** 2026-09-11
**Status:** Accepted

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (why homework is a
module at all) · [ADR-0024](0024-homework-undo.md) (reversing a mistaken tick) · [Enable homework](../how-to/enable-homework.md) (configuration reference)
· [Homework Modules diagram](../../doc-as-code-architecture/#homework-modules) (how the
pieces connect)

## Context

ADR-0022 put homework behind a provider module. This decides what the kiosk
actually *does* with it.

Homework is not a chore. A chore is a recurring habit a parent invents and
schedules by day-code (ADR-0019); homework is set by someone outside the
household, has a real due date, and is already tracked in a system that owns
the truth. Two consequences shaped this:

- It needs its own surface, not a row mixed into the chore lists — but a
  surface that is *only* reachable through a button may as well not exist for
  a child glancing at the screen after school.
- Showing all of it is worse than showing none. A term's worth of homework on
  a kiosk is wallpaper; the child stops reading it.

The obvious rule — "always show tomorrow's homework" — breaks immediately in
practice. Asked on a Friday, "tomorrow" is a Saturday with nothing due, so the
screen would be empty precisely when Monday's work is what the evening is for.

## Decision

### Two surfaces, one source

A compact **strip sits inline in the child's timeline** (a tap opens an item; it is ticked from there —
see the amendment at the end), above the
chore sections, showing **every** outstanding item that is actually due — overdue,
today, and the next day that has homework. It is deliberately not truncated: homework
a child cannot see is homework they will not do, and a "+ 2 autres…" line reads as
optional detail rather than as two more pieces of real work. Only items the child has
revealed to work *ahead* are held back to the panel, since those are extra by
definition. It is
the whole feature for most days. A **"Tout voir" panel** opens the full view:
grouped by due day, full descriptions, subject colours from the school's own
system (the provider publishes them; a parent can override per subject in the
module's admin).

### What is visible: a base window that follows the school week

- Overdue-and-undone is always visible. Finished homework from before today is
  dropped — it is history, not a to-do list.
- The **base window** runs to `HOMEWORK_BASE_HORIZON_DAYS` (default 1), **but
  stretches to the next day that actually has homework** when nothing is due
  inside it. That is what makes "next day's homework is always shown" true on
  a Friday, and it needs no school calendar, no holiday table, and no
  weekday arithmetic — the homework itself says when the next school day is.
- A child can never collapse below the base window.

### Working ahead is opt-in, and paid for

Past the base window, the child reveals further days themselves, up to
`HOMEWORK_MAX_EXTRA_DAYS`. The reveal is measured in days *past the base
window*, not from today, so it means the same thing on a Friday as on a
Tuesday.

Completing homework beyond the base window pays
`HOMEWORK_COIN_VALUE` plus the extra coins a parent chose in Admin → École → Devoirs
(one by default; set in `.env` until 2026-12-23) instead of the plain value,
and the kiosk says so on the item and on the reveal button ("3 devoirs en
plus, +1 🪙 bonus par devoir fait en avance"). The incentive is the whole
reason the control exists: pulling work forward is exactly the habit worth
rewarding, and it is the child's choice rather than something imposed.
Setting the bonus to 0 disables the reward without hiding the control.

### Coins stay on the kiosk side

The module reports completion; the backend awards coins. Idempotency comes
from a new `homework_completions` table whose primary key is the provider's
own stable homework id — deliberately a new table rather than a column on
`coin_transactions`, because the schema is created with `create_all`, which
adds new tables to an existing database but never new columns to an existing
one. A column would simply not appear on the already-deployed NAS.

A tick tells the provider **first** and records locally second, so coins are
only ever awarded for a completion the provider accepted. Getting it from
there to the school's system (including queueing it while that system is
down) is the module's job, per ADR-0022.

### Degrading

`enabled` is per child, resolved against the provider's own child list: a
child the provider does not cover sees no homework section at all, rather than
an empty one reading "nothing to do". An unreachable module returns
`available: false` rather than an error — the kiosk keeps its cached copy and
shows a warning, exactly as it already does for a stale poll (ADR-0021), and
chores and coins are untouched.

## Consequences

- The kiosk polls one more endpoint per child per minute. It is deliberately
  folded into the existing poll and its failure is caught separately, so
  homework can never take chores down with it.
- Completing homework needs the module reachable; a tick while it is down
  returns 503 and the child is told to tap again. The alternative — a second
  queue on the kiosk side — would duplicate what the module already does.
- Two coin reasons now exist in the ledger (`homework_completion`,
  `homework_ahead`), so the work-ahead bonus is auditable after the fact.
- The base-window rule means a long holiday makes the next due day visible
  early. That is the correct reading of "the next day with homework", but it
  is worth watching in practice.

## Amendment (2026-09-21): a tap opens the homework, it does not tick it

**Before:** a tap on a homework row — in the strip or in the *Mes devoirs* panel — ticked it at
once, and paid the coin.

**Now:** a tap **opens that item large** (subject, due date and the **whole** description, in a size a
child can read; long notes scroll), with two buttons:

- **✕ Fermer** — goes back to wherever the child was (the strip, or the panel), and ticks nothing.
  Tapping outside the card, or Escape, does the same.
- **✅ Terminé  +N 🪙** — the only way to tick it. It ticks the item, pays the coin, plays the
  celebration, and returns to where the child was.

**Why.** The rows show the description on **one truncated line**, so a child could tick a piece of work
without ever having read what it was — and on a wall screen, a stray tap or a sibling's finger paid a
coin. Reading first and ticking on purpose costs one extra tap, which is the point.

**What did not change.** The tick itself: the same endpoint, the same coin, the same undo and the same
re-award cap ([ADR-0024](0024-homework-undo.md)). A done item is still not tappable. The detail is looked
up in the live list by id, so it closes by itself if that item is ticked elsewhere or drops out.
It is screen-only; no backend or module change.

**Cost.** Ticking a whole evening's homework is now two taps per item instead of one.
