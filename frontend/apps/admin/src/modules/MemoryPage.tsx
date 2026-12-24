import { useEffect, useRef, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { Fold, Note, Section, useOnShown } from '../ui'
import { call, errorText } from '../request'
import { useT } from '../i18n'
import { MemoryChart, dateText, memorySize, roundTop, type Point } from './chart'
import { KeepDays, NAS_AVAILABLE, containerTitle } from './ModulesPanel'

// Système → 📈 Mémoire (ADR-0085): one question per chart. Is the NAS running out of memory? Since
// when? Which part of Kids-TaDa is growing?

type History = {
  start: number; end: number; step_seconds: number; sample_seconds: number; keep_days: number
  total_mib: number | null; containers: { container: string; points: Point[] }[]
}

const REFRESH_MS = 60_000
const PERIODS = [1, 7, 30, 90]
const ALL = 0
const DAY = 86_400

/** The periods worth a button: none longer than what is kept, and « all » when that isn't one of them. */
export const periodsFor = (keepDays: number) => [...PERIODS.filter(p => p <= keepDays), ...(PERIODS.includes(keepDays) ? [] : [ALL])]

const average = (points: Point[]) => points.reduce((sum, p) => sum + p[2], 0) / points.length

/** From the first fifth of the line to the last: how much more, and over how many days. Null when
 *  that is little (under 20 MB or 15 %) or too short to say. */
export function growth(points: Point[]): { mib: number; days: number } | null {
  if (points.length < 10) return null
  const days = Math.round((points[points.length - 1][0] - points[0][0]) / DAY)
  const fifth = Math.floor(points.length / 5)
  const before = average(points.slice(0, fifth))
  const mib = Math.round(average(points.slice(-fifth)) - before)
  return days >= 3 && mib >= 20 && mib >= before * 0.15 ? { mib, days } : null
}

const pick = (points: Point[], value: 1 | 3) =>
  points.reduce((best, p) => ((value === 1 ? p[1] < best[1] : p[3] > best[3]) ? p : best))

export default function MemoryPage() {
  const t = useT()
  const locale = useLocale()
  const box = useRef<HTMLDivElement>(null)
  const [shown, setShown] = useState(false)
  useOnShown(box, setShown)
  const [days, setDays] = useState(30)
  // With the period it answers: the charts keep the last one until the next has arrived.
  const [data, setData] = useState<History | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const words = useRef(t)
  words.current = t

  useEffect(() => {
    if (!shown) return
    let gone = false
    const load = () => call<History>(`/memory/history?days=${days}`)
      .then(h => { if (!gone) { setData(h); setError(null) } })
      .catch(e => { if (!gone) setError(errorText(e, words.current)) })
      .finally(() => { if (!gone) setLoading(false) })
    setLoading(true)
    load()
    const id = setInterval(load, REFRESH_MS)
    return () => { gone = true; clearInterval(id) }
  }, [shown, days])

  const size = (mib: number) => memorySize(mib, t, locale)
  const nas = data?.containers.find(c => c.container === NAS_AVAILABLE)?.points ?? []
  // The one that grows most comes first, then the biggest.
  const lines = (data?.containers ?? [])
    .filter(c => c.container !== NAS_AVAILABLE && c.points.length > 0)
    .map(c => ({ ...c, title: containerTitle(c.container, t), grown: growth(c.points) }))
    .sort((a, b) => (b.grown?.mib ?? 0) - (a.grown?.mib ?? 0) || average(b.points) - average(a.points))
  // One scale for all of them, so that a big one looks big.
  const top = roundTop(Math.max(1, ...lines.flatMap(l => l.points.map(p => p[3]))))
  const span = data ? data.end - data.start : 0
  const low = nas.length > 0 ? pick(nas, 1) : null
  const at = (p: Point) => dateText(p[0], locale, span)
  // Only a figure of now is called « now ».
  const fresh = (p: Point) => data !== null && data.end - p[0] < data.step_seconds + data.sample_seconds * 3
  const frame = data && { start: data.start, end: data.end, step: data.step_seconds }
  const periods = periodsFor(data?.keep_days ?? 90)

  const rows = [...(nas.length > 0 ? [{ container: NAS_AVAILABLE, title: t('memory.nas'), points: nas }] : []), ...lines]

  return (
    <div ref={box}>
      <div role="group" aria-label={t('memory.period.label')} className="grid gap-2 mb-4" style={{ gridTemplateColumns: `repeat(${periods.length}, minmax(0, 1fr))` }}>
        {periods.map(p => (
          <button
            key={p} type="button" onClick={() => setDays(p)} aria-pressed={days === p}
            className={`btn !px-1 ${days === p ? 'bg-white text-gray-900' : 'btn-glass'}`}
          >
            {p === ALL ? t('memory.period.all') : p === 1 ? t('memory.period.day') : t('memory.period.days', { days: p })}
          </button>
        ))}
      </div>
      {error && <div className="mb-4"><Note>{error}</Note></div>}
      {data && rows.length === 0 && <p className="mb-4 text-sm text-white/85">{t('memory.none')}</p>}

      <div className={`transition-opacity ${loading && data ? 'opacity-60' : ''}`}>
        {frame && low && (
          <Section icon="🧠" title={t('memory.nas')} help={t('memory.nasHelp')}>
            <div className="card">
              <div className="flex flex-wrap gap-x-8 gap-y-1 mb-3">
                {fresh(nas[nas.length - 1]) && (
                  <p>
                    <span className="block text-2xl font-extrabold">{size(nas[nas.length - 1][2])}</span>
                    <span className="block text-xs text-gray-600">
                      {data.total_mib ? t('memory.nowOf', { total: size(data.total_mib) }) : t('memory.now')}
                    </span>
                  </p>
                )}
                <p>
                  <span className="block text-2xl font-extrabold">{size(low[1])}</span>
                  <span className="block text-xs text-gray-600">{t('memory.lowestOn', { date: at(low) })}</span>
                </p>
              </div>
              <MemoryChart title={t('memory.nas')} points={nas} {...frame} top={data.total_mib ?? roundTop(pick(nas, 3)[3])} height={250} />
            </div>
          </Section>
        )}

        {frame && lines.length > 0 && (
          <Section icon="🧩" title={t('memory.parts')} help={t('memory.partsHelp')}>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {lines.map(l => (
                <div key={l.container} className="card min-w-0 flex flex-col">
                  <div className="flex items-baseline justify-between gap-2">
                    <h3 className="font-bold min-w-0">{l.title}</h3>
                    {fresh(l.points[l.points.length - 1]) && <span className="shrink-0 font-bold">{size(l.points[l.points.length - 1][2])}</span>}
                  </div>
                  <p className="min-h-[1.75rem] mb-auto">
                    {l.grown && (
                      <span className="chip bg-amber-100 text-amber-900">
                        <span aria-hidden="true">{'↗\uFE0E'}</span>{t('memory.grown', { size: size(l.grown.mib), days: l.grown.days })}
                      </span>
                    )}
                  </p>
                  <MemoryChart title={l.title} points={l.points} {...frame} top={top} height={140} />
                </div>
              ))}
            </div>
          </Section>
        )}

        {rows.length > 0 && (
          <Fold title={t('memory.table.title')}>
            <div className="card overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-gray-600">
                    <th scope="col" className="py-1 pr-3 font-semibold">{t('memory.table.part')}</th>
                    <th scope="col" className="py-1 pr-3 font-semibold">{t('memory.table.average')}</th>
                    <th scope="col" className="py-1 pr-3 font-semibold">{t('memory.table.lowest')}</th>
                    <th scope="col" className="py-1 font-semibold">{t('memory.table.highest')}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(r => {
                    const lowest = pick(r.points, 1), highest = pick(r.points, 3)
                    return (
                      <tr key={r.container} className="border-t border-gray-200 align-top">
                        <th scope="row" className="py-2 pr-3 text-left font-semibold">{r.title}</th>
                        <td className="py-2 pr-3 whitespace-nowrap">{size(average(r.points))}</td>
                        <td className="py-2 pr-3 whitespace-nowrap">{size(lowest[1])}<span className="block text-xs text-gray-600">{at(lowest)}</span></td>
                        <td className="py-2 whitespace-nowrap">{size(highest[3])}<span className="block text-xs text-gray-600">{at(highest)}</span></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Fold>
        )}
      </div>

      {data && (
        <div className="mt-6 rounded-xl bg-white/10 text-white text-sm px-3 py-2 flex flex-col gap-2">
          <KeepDays days={data.keep_days} onSaved={keep => { setData(d => d && { ...d, keep_days: keep }); if (!periodsFor(keep).includes(days)) setDays(periodsFor(keep).slice(-1)[0]) }} />
          <p className="text-white/80">{data.sample_seconds > 0 ? t('memory.measured', { minutes: Math.max(1, Math.round(data.sample_seconds / 60)) }) : t('memory.switchedOff')}</p>
        </div>
      )}
    </div>
  )
}
