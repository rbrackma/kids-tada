import { useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { Fold, Note, Section } from '../ui'
import { useT } from '../i18n'
import { LINE, MemoryChart, PART, dateText, memorySize, roundTop, type Point } from './chart'
import { Periods, periodsFor, useHistory } from './history'
import { KeepDays, NAS_AVAILABLE, containerTitle } from './ModulesPanel'

// Système → 📈 Mémoire (ADR-0085): one question per chart. How full is the NAS's memory, and how much of that is
// Kids-TaDa? Since when? Which part of Kids-TaDa is growing?

type History = {
  start: number; end: number; step_seconds: number; sample_seconds: number; keep_days: number
  total_mib: number | null; containers: { container: string; points: Point[] }[]
}

const PERIODS = [1, 7, 30, 90]
const DAY = 86_400
const DETAIL_DAYS = 90 // as in backend/app/services/memory.py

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

/** What was measured is what is still available: in use is all the rest, so its highest is the other's lowest. */
const inUse = (available: Point[], total: number): Point[] =>
  available.map(([at, lowest, average, highest]) => [at, Math.max(0, total - highest), Math.max(0, total - average), Math.max(0, total - lowest)])

/** Everything Kids-TaDa uses, step by step. The parts don't peak together, so only their averages can be added up. */
function together(parts: Point[][]): Point[] {
  const sums = new Map<number, number>()
  for (const p of parts.flat()) sums.set(p[0], (sums.get(p[0]) ?? 0) + p[2])
  return [...sums].sort((a, b) => a[0] - b[0]).map(([at, sum]) => [at, sum, sum, sum])
}

/** One figure in large, with the colour of its line. */
function Figure({ colour, value, children }: { colour?: string; value: string; children: string }) {
  return (
    <p>
      <span className="flex items-center gap-2 text-2xl font-extrabold">
        {colour && <span aria-hidden="true" className="w-3.5 h-3.5 rounded" style={{ background: colour }} />}{value}
      </span>
      <span className="block text-xs text-gray-600">{children}</span>
    </p>
  )
}

export default function MemoryPage() {
  const t = useT()
  const locale = useLocale()
  const [days, setDays] = useState(30)
  const { box, data, setData, error, loading } = useHistory<History>('/memory/history', days)

  const size = (mib: number) => memorySize(mib, t, locale)
  const total = data?.total_mib ?? null
  const nas = total ? inUse(data?.containers.find(c => c.container === NAS_AVAILABLE)?.points ?? [], total) : []
  const ours = together((data?.containers ?? []).filter(c => c.container !== NAS_AVAILABLE).map(c => c.points))
  // The one that grows most comes first, then the biggest.
  const lines = (data?.containers ?? [])
    .filter(c => c.container !== NAS_AVAILABLE && c.points.length > 0)
    .map(c => ({ ...c, title: containerTitle(c.container, t), grown: growth(c.points) }))
    .sort((a, b) => (b.grown?.mib ?? 0) - (a.grown?.mib ?? 0) || average(b.points) - average(a.points))
  // One scale for all of them, so that a big one looks big.
  const top = roundTop(Math.max(1, ...lines.flatMap(l => l.points.map(p => p[3]))))
  const span = data ? data.end - data.start : 0
  const high = nas.length > 0 ? pick(nas, 3) : null
  const [nasNow, oursNow] = [nas[nas.length - 1], ours[ours.length - 1]]
  const at = (p: Point) => dateText(p[0], locale, span)
  // Only a figure of now is called « now ».
  const fresh = (p: Point) => data !== null && data.end - p[0] < data.step_seconds + data.sample_seconds * 3
  const frame = data && { start: data.start, end: data.end, step: data.step_seconds }
  const periods = periodsFor(PERIODS, data?.keep_days ?? 90)

  const rows = [
    ...(nas.length > 0 ? [{ container: NAS_AVAILABLE, title: t('memory.inUse'), points: nas }] : []),
    ...(ours.length > 0 ? [{ container: 'kids-tada', title: 'Kids-TaDa', points: ours }] : []), ...lines,
  ]

  return (
    <div ref={box}>
      <Periods periods={periods} days={days} onChange={setDays} />
      {error && <div className="mb-4"><Note>{error}</Note></div>}
      {data && rows.length === 0 && <p className="mb-4 text-sm text-white/85">{t('memory.none')}</p>}

      <div className={`transition-opacity ${loading && data ? 'opacity-60' : ''}`}>
        {frame && total && high && (
          <Section icon="🧠" title={t('memory.nas')} help={t('memory.nasHelp')}>
            <div className="card">
              <div className="flex flex-wrap gap-x-8 gap-y-1 mb-3">
                {fresh(nasNow) && <Figure colour={LINE} value={size(nasNow[2])}>{t('memory.nowOf', { total: size(total) })}</Figure>}
                {oursNow && fresh(oursNow) && <Figure colour={PART} value={size(oursNow[2])}>{t('memory.oursNow')}</Figure>}
                <Figure value={size(high[3])}>{t('memory.highestOn', { date: at(high) })}</Figure>
              </div>
              <MemoryChart
                title={t('memory.nas')} points={nas} {...frame} top={total} height={270}
                ceiling={t('memory.ceiling', { total: size(total) })} part={{ name: 'Kids-TaDa', whole: t('memory.inUse'), points: ours }}
              />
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
          <KeepDays what="memory" days={data.keep_days} onSaved={keep => { setData(d => d && { ...d, keep_days: keep }); if (!periodsFor(PERIODS, keep).includes(days)) setDays(periodsFor(PERIODS, keep).slice(-1)[0]) }} />
          <p className="text-white/80">{data.sample_seconds > 0
            ? [
                t('memory.measured', { minutes: Math.max(1, Math.round(data.sample_seconds / 60)) }),
                data.keep_days > DETAIL_DAYS && t('memory.thinned', { days: DETAIL_DAYS }),
                t('memory.noAlert'),
              ].filter(Boolean).join(' ')
            : t('memory.switchedOff')}</p>
        </div>
      )}
    </div>
  )
}
