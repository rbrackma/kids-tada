# ADR-0027: Kiosk Auto-Focus Scrolling and a Fixed Homework Half

**Date:** 2026-09-14
**Status:** Accepted

**See also:** [ADR-0019](0019-weekday-coded-task-list-titles.md) (why a list itself carries no
time, only a task's own title can) · [ADR-0023](0023-homework-on-the-kiosk.md) (homework's own
strip) · [ADR-0026](0026-timetable-on-the-kiosk.md) (the timetable strip above it)

## Context

Each child's kiosk column is one tall, hand-scrolled list: bonuses, the timetable strip, the
homework strip, then every chore section stacked underneath. A child who has cleared this
morning's list has to scroll past it by hand to reach what's next, and nothing on screen nudges
them there — the screen is as static as a printed chart, on a device whose whole point is that
it's live. Two things followed from watching it in use:

1. **Nobody scrolls a wall-mounted screen for a household member.** The list a child needs is
   whichever one is relevant *right now*, and "right now" moves forward through the day
   unattended — the screen has to move with it.
2. **Homework has a real deadline outside the household's control; a chore list is the parent's
   own routine.** Sharing one scroll column meant homework could end up scrolled out of view
   behind a long chore list, exactly the surface ADR-0023 built to keep it from being "reachable
   only through a button."

## Decision

### The chore column ratchets its scroll focus forward, never back

A per-child `focusIndex` tracks which chore section (in the same order `buildSections` already
produces — see ADR-0019, keyed by the list's own id) should be scrolled to the top of the
column. It advances from one section to the next when either is true:

- **Every task in the current section is ticked** — the list is done, so keep it in place
  (nothing un-scrolls a finished list back into view) and bring the next one's title up.
- **The *next* section's own earliest task time has arrived** — a list itself has no time of day
  any more (ADR-0019 removed that), but an individual task's own title-derived `HH:MM` still
  does, exactly what already drives that task's `active`/`upcoming` styling. The earliest such
  time across a section's tasks stands in for "this list's moment has started." A section with no
  timed task at all never triggers this path — only the all-ticked one applies to it.

The check chains: if both the current and next section clear at once (e.g. the screen wasn't
glanced at for a while), the focus walks forward through all of them in one pass rather than
stopping after the first. It only ever moves forward — a task being un-ticked (parent undo, or a
mis-tap) does not pull focus backward, since re-surfacing a list the child has moved on from would
be more disruptive than leaving it one scroll away.

Advancing calls `scrollIntoView({ behavior: 'smooth', block: 'start' })` on the newly-focused
section's own DOM node, collected into a `Map` keyed by section id as each `TaskSection` mounts.
No scroll-snap, no timer-driven carousel, no library — the ratchet only fires on a real state
change (a tick lands, or the once-a-minute clock tick crosses a task's time), so it never fights a
child's own in-progress scrolling.

The ratchet resets to the first section at midnight (detected the same once-a-minute tick already
driving `nowMinutes`), so a new day's lists start back at the top rather than inheriting wherever
yesterday's focus ended up.

### Homework and the timetable get a fixed half of the screen, not a place in the scroll

The child column splits into two independently-scrolling halves of equal height: the timetable
and homework strips on top, every chore section below. The top half never disappears behind the
chore list — it has its own `overflow-y-auto` for the rare case its own content overflows, but
its *position* on screen is fixed, not part of the ratchet above. When neither timetable nor
homework is enabled for a child, the split collapses away entirely and the chore column takes the
full height, exactly as before this change.

Bonuses stay in the chore column, not the fixed half: a bonus is a tap-to-claim reward like the
chores around it, not an externally-deadlined item like homework.

## Consequences

- A child no longer has to scroll to find the relevant chore list; the screen brings it to them.
- Homework can never be scrolled out of view by a long chore list, regardless of how the ratchet
  above it is behaving.
- The focus-forward rule is a client-side, per-render computation over data the kiosk already
  polls (`tasks`, hence `sections`) and already ticks (`nowMinutes`) — no new endpoint, no new
  poll.
- A household whose task titles never carry an `HH:MM` only ever sees the all-ticked trigger —
  behaviourally unchanged from a plain top-to-bottom read, just auto-scrolled as each list clears.
- Undoing a tick (a parent's correction) does not pull the on-screen focus backward to the
  now-reopened list; the parent or child can still scroll up to it by hand.
