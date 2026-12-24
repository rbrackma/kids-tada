import { useRef, useState } from 'react'
import { Choice } from '../ui'
import { useT, type T } from '../i18n'
import { dayNames } from '../shared'

// One setting for the whole week, one for school days and one for the weekend, or one per day
// (ADR-0082). Only a way of editing: the services keep seven days, and saving sends seven.
//
// Days are counted from Monday here: 0 = Monday, 6 = Sunday.

export type WeekMode = 'same' | 'two' | 'day'

export const GROUPS: Record<WeekMode, number[][]> = {
  same: [[0, 1, 2, 3, 4, 5, 6]],
  two: [[0, 1, 2, 3, 4], [5, 6]],
  day: [[0], [1], [2], [3], [4], [5], [6]],
}

// `level(week, group)`: does every day of the group have the same setting?
// `flatten(week, group)`: the same week, with one setting for the whole group.
export function useWeekMode<W>(saved: W | null, draft: W | null, setDraft: (week: W) => void, rules: {
  level: (week: W, group: number[]) => boolean
  flatten: (week: W, group: number[]) => W
}) {
  const [chosen, setChosen] = useState<WeekMode | null>(null)
  // Looking at another way of setting and coming back changes nothing.
  const flattened = useRef<{ before: W; after: W } | null>(null)
  const fits = (week: W, mode: WeekMode) => GROUPS[mode].every(group => rules.level(week, group))

  let mode: WeekMode = 'day'
  if (saved && draft) {
    // Changed meanwhile in the service itself: a setting for the week would hide that the days differ.
    mode = chosen && fits(draft, chosen) ? chosen : (['same', 'two', 'day'] as const).find(m => fits(saved, m) && fits(draft, m)) ?? 'day'
  }
  const choose = (next: WeekMode) => {
    if (!draft || next === mode) return
    const before = flattened.current?.after === draft ? flattened.current.before : draft
    const after = GROUPS[next].reduce((week, group) => (rules.level(week, group) ? week : rules.flatten(week, group)), before)
    flattened.current = { before, after }
    setChosen(next)
    setDraft(after)
  }
  return { mode, choose, reset: () => { flattened.current = null; setChosen(null) } }
}

export function WeekChoice({ mode, onChange }: { mode: WeekMode; onChange: (mode: WeekMode) => void }) {
  const t = useT()
  return (
    <Choice<WeekMode>
      label={t('week.how')} value={mode} onChange={onChange}
      options={(['same', 'two', 'day'] as const).map(value => ({ value, label: t(`week.${value}`) }))}
    />
  )
}

// « Chaque jour », « Du lundi au vendredi », « Samedi et dimanche », or the day itself.
export function groupName(mode: WeekMode, group: number[], t: T): string {
  if (mode === 'same') return t('week.everyDay')
  if (mode === 'two') return t(group[0] === 0 ? 'week.schoolDays' : 'week.weekend')
  return dayNames(t)[group[0]]
}
