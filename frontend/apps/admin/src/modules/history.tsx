import { useEffect, useRef, useState, type RefObject } from 'react'
import { useOnShown } from '../ui'
import { call, errorText } from '../request'
import { useT } from '../i18n'

// What the pages Mémoire and Données share: figures over a period, asked again every minute while the
// page is on screen.

const REFRESH_MS = 60_000
export const ALL = 0

export function useHistory<T>(address: string, days: number): {
  box: RefObject<HTMLDivElement | null>; data: T | null; setData: (change: (now: T | null) => T | null) => void
  error: string | null; loading: boolean
} {
  const t = useT()
  const box = useRef<HTMLDivElement>(null)
  const [shown, setShown] = useState(false)
  useOnShown(box, setShown)
  // With the period it answers: the charts keep the last one until the next has arrived.
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const words = useRef(t)
  words.current = t

  useEffect(() => {
    if (!shown) return
    let gone = false
    const load = () => call<T>(`${address}?days=${days}`)
      .then(h => { if (!gone) { setData(h); setError(null) } })
      .catch(e => { if (!gone) setError(errorText(e, words.current)) })
      .finally(() => { if (!gone) setLoading(false) })
    setLoading(true)
    load()
    const id = setInterval(load, REFRESH_MS)
    return () => { gone = true; clearInterval(id) }
  }, [shown, address, days])

  return { box, data, setData, error, loading }
}

/** The periods worth a button: none longer than what is kept, and « all » when that isn't one of them. */
export const periodsFor = (periods: number[], keepDays: number) =>
  [...periods.filter(p => p <= keepDays), ...(periods.includes(keepDays) ? [] : [ALL])]

export function Periods({ periods, days, onChange }: { periods: number[]; days: number; onChange: (days: number) => void }) {
  const t = useT()
  return (
    <div role="group" aria-label={t('memory.period.label')} className="grid gap-2 mb-4" style={{ gridTemplateColumns: `repeat(${periods.length}, minmax(0, 1fr))` }}>
      {periods.map(p => (
        <button
          key={p} type="button" onClick={() => onChange(p)} aria-pressed={days === p}
          className={`btn !px-1 ${days === p ? 'bg-white text-gray-900' : 'btn-glass'}`}
        >
          {p === ALL ? t('memory.period.all') : p === 1 ? t('memory.period.day') : p === 365 ? t('memory.period.year') : t('memory.period.days', { days: p })}
        </button>
      ))}
    </div>
  )
}
