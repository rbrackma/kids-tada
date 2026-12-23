# ADR-0077: Extra Time Today, From the Overview of Every Child

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [ADR-0048](0048-steam-playtime-rewards.md) (Steam) ·
[ADR-0066](0066-microsoft-family-safety-and-combined-rewards.md) (Family Safety) ·
[ADR-0070](0070-hand-a-screen-time-system-back-to-its-own-app.md) (who decides the limits)

## Context

« Temps d'écran aujourd'hui » shows what each child has left in Steam, on Windows and in Family Link. To act on
it, a parent had to scroll down to that system's own section and find the child again. In the evening it
was worse: extra minutes in Steam after its hours were over changed nothing the child could use.

## Decision

- **A « Temps en plus » button under each system of each child**, with the same choices as elsewhere:
  +15 min, +30 min, +1 h, or any number up to 12 hours.
- **It is a grant like a finished list's** (`POST /grant` of the module). So it adds up with rewards, counts for
  today only, and ends by itself. Family Link keeps its bonus time per device, with the device to choose.
- **When it is closed, the time also opens it**, and the text says so before the tap:

  | System | What opens |
  |---|---|
  | Steam | The rest of today, until midnight. Only in Steam's one-day override: the week stays as it is |
  | Windows | From now, for the minutes given |
  | Family Link | From now, for the minutes given (Google's bonus time) |

- **If the module still asks for a parent's yes** (a PC locked since the page was read), nothing is given until the
  parent confirms.
- **No button** when there is no limit to add to, when the system doesn't answer, or when it was handed back to its
  own app (ADR-0070).

## Consequences

- Steam can't open for N minutes only. A child with unused time left can use that too, until midnight.
- Rewards from lists don't change: after the hours, they still raise the limit without opening anything in Steam.
- That bonus time unlocks a device at bedtime comes from
  [Google's help](https://support.google.com/families/answer/7103340?hl=en). It was not tried on a real account here.
