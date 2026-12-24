import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { formatBytes } from '../shared'
import { useT, type T } from '../i18n'

// A line over time with its axes (ADR-0085): the average, in a pale band from the lowest to the
// highest. Drawn here, without a chart library. Touch it, point at it or use the arrow keys to read
// a moment.

/** Start of the step (seconds since 1970), lowest, average, highest: in MiB. */
export type Point = [at: number, lowest: number, average: number, highest: number]

export const LINE = '#2a78d6'
export const PART = '#eb6834'
const DAY = 86_400

export function memorySize(mib: number, t: T, locale: string): string {
  // Whole megabytes for memory; a small database file is less than one.
  return formatBytes(Math.round((mib < 10 ? mib : Math.round(mib)) * 1024 ** 2), t, locale)
}

/** Where the lines across go: 0, then round figures up to `top`. */
function heights(top: number): number[] {
  const step = [0.025, 0.05, 0.125, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 128, 256, ...Array.from({ length: 16 }, (_, i) => 512 * 2 ** i)].find(s => top / s <= 4) ?? top / 4
  return Array.from({ length: Math.floor(top / step + 1e-6) + 1 }, (_, i) => i * step)
}

/** A round figure at or above the highest value, for charts that share one scale. */
export function roundTop(highest: number): number {
  return [0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 150, 200, 250, 300, 400, 512, 768, 1024, 1536, 2048, 3072, 4096, 6144, 8192, 16384, 32768].find(v => v >= highest) ?? highest
}

/** The dates below, or round hours over a day or two: `most` of them at most. */
function dates(start: number, end: number, most: number): number[] {
  const out: number[] = []
  const at = new Date(start * 1000)
  if (end - start <= 2 * DAY) {
    const hours = [3, 6, 12, 24].find(h => (end - start) / (h * 3600) <= most) ?? 24
    at.setMinutes(0, 0, 0)
    at.setHours(Math.ceil(at.getHours() / hours) * hours)
    for (; at.getTime() / 1000 <= end; at.setHours(at.getHours() + hours)) if (at.getTime() / 1000 >= start) out.push(at.getTime() / 1000)
    return out
  }
  if (most <= 2) return [start, end]
  // Back from today, always the same number of days apart.
  const days = Math.max(1, Math.ceil((end - start) / DAY / (most - 1)))
  for (let day = end; day >= start; day -= days * DAY) out.unshift(day)
  return out
}

export function dateText(at: number, locale: string, span: number): string {
  const long = span > 300 * DAY
  return new Date(at * 1000).toLocaleDateString(locale, { day: 'numeric', month: 'short', ...(long && { year: '2-digit' }) })
}
const timeText = (at: number, locale: string) => new Date(at * 1000).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })

/** « 17 nov., 12:00 – 16:00 », or the day alone when a point stands for a day or more. */
function momentText(at: number, step: number, locale: string, span: number): string {
  if (step > DAY) return `${dateText(at, locale, span)} – ${dateText(at + step - 1, locale, span)}`
  if (step === DAY) return dateText(at, locale, span)
  return `${dateText(at, locale, span)}, ${timeText(at, locale)}${step > 600 ? ` – ${timeText(at + step, locale)}` : ''}`
}

export function MemoryChart({ title, points, start, end, step, top, height, part, ceiling }: {
  // A share of the line, filled from 0 up. Both names are then said beside the figures being read.
  part?: { name: string; whole: string; points: Point[] }
  ceiling?: string // what `top` is, written on its own line
  title: string; points: Point[]; start: number; end: number; step: number; top: number; height: number
}) {
  const t = useT()
  const locale = useLocale()
  const box = useRef<HTMLDivElement>(null)
  // Its real width, so that the writing keeps its size on a phone and on a computer.
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (!box.current) return
    const seen = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    seen.observe(box.current)
    return () => seen.disconnect()
  }, [])
  // The moment being read, by its time: the points change under it every minute.
  const [read, setRead] = useState<number | null>(null)

  const left = 52, right = 10, above = 10, below = 24
  const w = Math.max(width - left - right, 1), h = height - above - below
  // A point stands for its whole step: it sits in the middle of it.
  const middle = (at: number) => Math.min(Math.max(at + step / 2, start), end)
  const x = (at: number) => left + ((at - start) / (end - start)) * w
  const y = (mib: number) => above + h - (Math.min(mib, top) / top) * h

  // Nothing measured for a while (switched off, or the NAS was): the line stops and starts again.
  const inRuns = (all: Point[]) => {
    const runs: Point[][] = []
    for (const p of all) {
      const run = runs[runs.length - 1]
      if (run && p[0] - run[run.length - 1][0] <= step * 3) run.push(p)
      else runs.push([p])
    }
    return runs
  }
  const path = (run: Point[], value: 1 | 2 | 3) => run.map(p => `${x(middle(p[0])).toFixed(1)},${y(p[value]).toFixed(1)}`)

  const chosen = read === null ? undefined : points.find(p => p[0] === read)
  const last = points[points.length - 1]
  const marked = chosen ?? last
  const partAt = marked && part?.points.find(p => p[0] === marked[0])

  const point = (e: PointerEvent<SVGSVGElement>) => {
    if (!points.length) return
    const at = start + ((e.clientX - e.currentTarget.getBoundingClientRect().left - left) / w) * (end - start)
    setRead(points.reduce((best, p) => (Math.abs(middle(p[0]) - at) < Math.abs(middle(best[0]) - at) ? p : best))[0])
  }
  const key = (e: KeyboardEvent) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (e.key === 'Escape') setRead(null)
    if (!by || !points.length) return
    e.preventDefault()
    const now = chosen ? points.indexOf(chosen) : points.length - (by < 0 ? 0 : 1)
    setRead(points[Math.min(Math.max(now + by, 0), points.length - 1)][0])
  }

  const span = end - start
  const size = (mib: number) => memorySize(mib, t, locale)
  const said = chosen && {
    when: momentText(chosen[0], step, locale, span), average: size(chosen[2]), lowest: size(chosen[1]), highest: size(chosen[3]),
  }
  const onRight = chosen && x(middle(chosen[0])) > left + w / 2

  return (
    <div ref={box} className="relative" style={{ height }}>
      {width > 0 && (
        <svg
          width={width} height={height} role="img" tabIndex={0} aria-label={t('memory.chart', { title })}
          className="block rounded-lg" style={{ touchAction: 'pan-y' }}
          onPointerMove={point} onPointerDown={point} onPointerLeave={e => { if (e.pointerType === 'mouse') setRead(null) }}
          onKeyDown={key} onBlur={() => setRead(null)}
        >
          {heights(top).map(v => (
            <g key={v}>
              <line x1={left} x2={left + w} y1={y(v)} y2={y(v)} stroke={v ? '#e5e7eb' : '#9ca3af'} />
              <text x={left - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="#4b5563">{v ? size(v) : '0'}</text>
            </g>
          ))}
          {dates(start, end, Math.max(2, Math.floor(w / 85))).map(at => (
            <g key={at}>
              <line x1={x(at)} x2={x(at)} y1={above + h} y2={above + h + 4} stroke="#9ca3af" />
              <text
                x={x(at)} y={height - 5} fontSize="11" fill="#4b5563"
                textAnchor={x(at) < left + 20 ? 'start' : x(at) > left + w - 20 ? 'end' : 'middle'}
              >
                {span <= 2 * DAY ? timeText(at, locale) : dateText(at, locale, span)}
              </text>
            </g>
          ))}
          {ceiling && (
            <g>
              <line x1={left} x2={left + w} y1={y(top)} y2={y(top)} stroke="#374151" strokeWidth="2" />
              <text x={left + 4} y={y(top) + 15} fontSize="12" fontWeight="700" fill="#374151">{ceiling}</text>
            </g>
          )}
          {inRuns(part?.points ?? []).map(run => (
            <g key={run[0][0]}>
              <polygon
                points={[...path(run, 2), `${x(middle(run[run.length - 1][0])).toFixed(1)},${y(0)}`, `${x(middle(run[0][0])).toFixed(1)},${y(0)}`].join(' ')}
                fill={PART} fillOpacity="0.25"
              />
              <polyline points={path(run, 2).join(' ')} fill="none" stroke={PART} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            </g>
          ))}
          {inRuns(points).map(run => (
            <g key={run[0][0]}>
              <polygon points={[...path(run, 3), ...path(run, 1).reverse()].join(' ')} fill={LINE} fillOpacity="0.18" />
              {run.length > 1
                ? <polyline points={path(run, 2).join(' ')} fill="none" stroke={LINE} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
                : <circle cx={x(middle(run[0][0]))} cy={y(run[0][2])} r="1.5" fill={LINE} />}
            </g>
          ))}
          {chosen && <line x1={x(middle(chosen[0]))} x2={x(middle(chosen[0]))} y1={above} y2={above + h} stroke="#6b7280" />}
          {marked && <circle cx={x(middle(marked[0]))} cy={y(marked[2])} r="4" fill={LINE} stroke="#fff" strokeWidth="2" />}
          {partAt && <circle cx={x(middle(partAt[0]))} cy={y(partAt[2])} r="4" fill={PART} stroke="#fff" strokeWidth="2" />}
        </svg>
      )}
      {chosen && said && (
        <div
          className="absolute top-1 pointer-events-none rounded-lg bg-gray-900 text-white text-xs px-2.5 py-1.5 whitespace-nowrap shadow"
          style={onRight ? { right: width - x(middle(chosen[0])) + 10 } : { left: x(middle(chosen[0])) + 10 }}
        >
          <div className="text-white/80">{said.when}</div>
          <div className="text-sm font-bold">{said.average}{part && <span className="font-normal"> {part.whole}</span>}</div>
          {part && partAt && <div className="text-sm font-bold">{size(partAt[2])} <span className="font-normal">{part.name}</span></div>}
          {!part && chosen[1] !== chosen[3] && <div className="text-white/80">{t('memory.between', said)}</div>}
        </div>
      )}
      <span className="sr-only" aria-live="polite">{said && t(chosen![1] === chosen![3] ? 'memory.readOne' : 'memory.read', said)}{said && part && partAt && `, ${part.name} ${size(partAt[2])}`}</span>
    </div>
  )
}
