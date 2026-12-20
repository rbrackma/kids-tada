# ADR-0061: School Holidays on the Kiosk: One Small Line Until 3 Days Before School Restarts

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20)

**See also:** [ADR-0026](0026-timetable-on-the-kiosk.md) (timetable, the 21-day lookahead) ·
[ADR-0028](0028-grades-on-the-kiosk.md) (grades)

## Context

During the Christmas holidays the kiosk said "Pas cours aujourd'hui · lundi : 8:00 – 16:00".
That Monday was two weeks away, but "lundi" alone reads as tomorrow. For the whole holidays,
the timetable, homework and grades also filled the top of each child's column, though none of
it mattered until school restarted.

## Decision

1. **Holidays are worked out from the timetable, per child. There's no holiday calendar.** The
   backend already returns the next day with a lesson, up to 21 days ahead. No held lesson today,
   and the next one more than **3 days** away, means holidays. No lesson in the next 21 days
   (summer) means holidays too. Weekends and a single day off stay normal (at most 3 days).
   Each child follows their own school: a Pronote child in France and a Schulmanager child in
   Germany can have different holidays.
2. **During holidays the school area is one small line:** `🏖️ Vacances · reprise mardi 5 janvier`,
   with the full date, or just `🏖️ Vacances` when school is beyond the lookahead. The timetable,
   homework and new grades are hidden.
3. **Everything comes back 3 days before school restarts:** the timetable, homework due on the
   first day back, and any grade that arrived during the holidays (it waited, unacknowledged).
4. **What isn't school stays:** chores, bonuses, rewards, screen time, and scanned documents
   waiting to be filed.
5. **When we can't tell, nothing changes:** with no timetable, or the school site not answering,
   the kiosk shows what it showed before.

The rule is `schoolHoliday()` in `frontend/apps/screen/src/schoolHolidays.ts`. It reads only
the timetable already on the kiosk, so nothing new is fetched or cached.

## Verification

- The rule, against dates: the holidays from 20 December with school back on 5 January,
  1 January with school back on 4 January (normal), a weekend, a Friday off, summer, school
  today, the site down, no timetable, and the October clock change.
- In the browser, at 800 × 1280 portrait, with the demo faking a restart in 16 days:
  - the line `🏖️ Vacances · reprise mardi 5 janvier` shows;
  - the timetable, homework and grades are hidden;
  - with a restart in 3 days, everything is back.

## Consequences

- A child whose school publishes no timetable never gets the holiday line. Their homework and
  grades show as before.
- A homework set for the first day back is hidden until 3 days before. That's on purpose:
  three days is enough time to do it.
