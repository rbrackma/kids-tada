// School holidays on the kiosk (ADR-0061): no calendar needed. The timetable already says
// when the next lesson is (the backend looks 21 days ahead, ADR-0026). No lesson today and
// none in the next 3 days means holidays: the child's column then shows one small line
// instead of the timetable, homework and grades, and everything comes back 3 days before
// school restarts.

/** School comes back on the screen this many days before the first day back. */
export const HOLIDAY_RETURN_DAYS = 3

export type HolidayTimetable = {
  enabled: boolean
  available: boolean
  /** Whether any lesson today is held (not cancelled). */
  hasLessonToday: boolean
  /** The next school day after today, `YYYY-MM-DD`, or null when none within the lookahead. */
  nextSchoolDayDate: string | null
}

/** Holidays: `{ returnDate }` (null when school is further than the lookahead). Not holidays: null. */
export type Holiday = { returnDate: string | null }

function localIsoDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** Whole days from `fromIso` to `toIso` (both `YYYY-MM-DD`), immune to daylight-saving shifts. */
function daysBetween(fromIso: string, toIso: string): number {
  const utc = (iso: string) => {
    const [y, m, d] = iso.split('-').map(Number)
    return Date.UTC(y, m - 1, d)
  }
  return Math.round((utc(toIso) - utc(fromIso)) / 86_400_000)
}

export function schoolHoliday(timetable: HolidayTimetable, now: Date = new Date()): Holiday | null {
  // No timetable, or the school site didn't answer: we can't tell, so the screen stays as it was.
  if (!timetable.enabled || !timetable.available) return null
  if (timetable.hasLessonToday) return null
  if (timetable.nextSchoolDayDate === null) return { returnDate: null }
  const days = daysBetween(localIsoDate(now), timetable.nextSchoolDayDate)
  return days > HOLIDAY_RETURN_DAYS ? { returnDate: timetable.nextSchoolDayDate } : null
}
