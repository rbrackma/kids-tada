import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from 'react'
import { useT, type T } from '../i18n'

// Columns of time, phone below and computer above (ADR-0088). Drawn here, like the memory chart:
// touch one, point at it or use the arrow keys to read it. « Voir les chiffres » gives the same as a table.

export const PHONE = '#2a78d6'
export const COMPUTER = '#eb6834'

export type Column = { id: string; axis: string; title: string; phone: number | null; computer: number | null; more: string[] }

/** « 1 h 05 », « 12 min », « moins d'1 min ». */
export function duration(seconds: number, t: T): string {
  const minutes = Math.round(seconds / 60)
  if (minutes < 1) return seconds > 0 ? t('usage.lessThanAMinute') : t('usage.minutes', { minutes: 0 })
  if (minutes < 60) return t('usage.minutes', { minutes })
  return t('usage.hoursMinutes', { hours: Math.floor(minutes / 60), minutes: String(minutes % 60).padStart(2, '0') })
}

const BUBBLE = 200 // px: on a phone it stays inside the card, over a column if it must
const STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 180, 240, 360].map(m => m * 60)

export function UsageChart({ label, columns, everyAxis, average }: {
  label: string; columns: Column[]; everyAxis: number; average?: number | null
}) {
  const t = useT()
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (!box.current) return
    const seen = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    seen.observe(box.current)
    return () => seen.disconnect()
  }, [])
  const [read, setRead] = useState<number | null>(null)

  const height = 190, left = 48, right = 6, above = 8, below = 22
  const w = Math.max(width - left - right, 1), h = height - above - below
  const total = (c: Column) => (c.phone ?? 0) + (c.computer ?? 0)
  const highest = Math.max(60, ...columns.map(total), average ?? 0)
  const step = STEPS.find(s => highest / s <= 4) ?? 6 * 3600
  const top = Math.ceil(highest / step) * step
  const y = (seconds: number) => above + h - (seconds / top) * h
  const band = w / columns.length
  const thick = Math.min(24, Math.max(3, band * 0.68))
  const middle = (i: number) => left + band * (i + 0.5)

  const point = (e: PointerEvent<SVGSVGElement>) => {
    const i = Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - left) / band)
    setRead(Math.min(Math.max(i, 0), columns.length - 1))
  }
  const key = (e: KeyboardEvent) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (e.key === 'Escape') setRead(null)
    if (!by) return
    e.preventDefault()
    setRead(r => Math.min(Math.max(r === null ? (by > 0 ? 0 : columns.length - 1) : r + by, 0), columns.length - 1))
  }

  const chosen = read === null ? undefined : columns[read]
  const parts = (c: Column) => [
    ...(c.phone ? [{ name: t('usage.phone'), colour: PHONE, value: c.phone }] : []),
    ...(c.computer ? [{ name: t('usage.computer'), colour: COMPUTER, value: c.computer }] : []),
  ]
  const known = (c: Column) => c.phone !== null

  return (
    <div>
      <div ref={box} className="relative" style={{ height }}>
        {width > 0 && (
          <svg
            width={width} height={height} role="img" tabIndex={0} aria-label={t('usage.chart', { title: label })}
            className="block rounded-lg" style={{ touchAction: 'pan-y' }}
            onPointerMove={point} onPointerDown={point} onPointerLeave={e => { if (e.pointerType === 'mouse') setRead(null) }}
            onKeyDown={key} onBlur={() => setRead(null)}
          >
            {Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step).map(v => (
              <g key={v}>
                <line x1={left} x2={left + w} y1={y(v)} y2={y(v)} stroke={v ? '#e5e7eb' : '#9ca3af'} />
                <text x={left - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="#4b5563">
                  {!v ? '0' : v % 3600 ? duration(v, t) : t('usage.wholeHours', { hours: v / 3600 })}
                </text>
              </g>
            ))}
            {read !== null && <rect x={left + band * read} y={above} width={band} height={h} fill="#111827" fillOpacity="0.06" />}
            {columns.map((c, i) => {
              const x = middle(i) - thick / 2
              const phone = c.phone ?? 0, computer = c.computer ?? 0
              return (
                <g key={c.id}>
                  {phone > 0 && <Bar x={x} width={thick} from={y(0)} to={y(phone)} colour={PHONE} round={!computer} />}
                  {computer > 0 && <Bar x={x} width={thick} from={y(phone) - (phone ? 2 : 0)} to={y(phone + computer)} colour={COMPUTER} round />}
                  {(i % everyAxis === 0) && (
                    <text x={middle(i)} y={height - 5} fontSize="11" fill="#4b5563" textAnchor="middle">{c.axis}</text>
                  )}
                </g>
              )
            })}
            {!!average && <line x1={left} x2={left + w} y1={y(average)} y2={y(average)} stroke="#4b5563" strokeWidth="1.5" strokeDasharray="6 4" />}
          </svg>
        )}
        {chosen && read !== null && (
          <div
            className="absolute top-1 z-10 pointer-events-none rounded-lg bg-gray-900 text-white text-xs px-2.5 py-1.5 shadow w-max"
            style={{ maxWidth: BUBBLE, ...(middle(read) > left + w / 2
              ? { right: Math.min(width - middle(read) + band / 2 + 4, Math.max(width - BUBBLE, 0)) }
              : { left: Math.min(middle(read) + band / 2 + 4, Math.max(width - BUBBLE, 0)) }) }}
          >
            <div className="text-white/80 first-letter:uppercase">{chosen.title}</div>
            {known(chosen) && <div className="text-sm font-bold">{duration(total(chosen), t)}</div>}
            {parts(chosen).length > 1 && parts(chosen).map(p => (
              <div key={p.name} className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm shrink-0" style={{ background: p.colour }} />{p.name} {duration(p.value, t)}</div>
            ))}
            {chosen.more.map(m => <div key={m} className="text-white/80">{m}</div>)}
          </div>
        )}
        <span className="sr-only" aria-live="polite">
          {chosen && [chosen.title, known(chosen) ? duration(total(chosen), t) : '', ...chosen.more].filter(Boolean).join(', ')}
        </span>
      </div>
      {!!average && <p className="text-xs text-gray-600 flex items-center gap-1.5"><span aria-hidden="true" className="w-5 border-t-2 border-dashed border-gray-600" />{t('usage.averageLine', { time: duration(average, t) })}</p>}
      <details className="text-sm mt-1">
        <summary className="cursor-pointer min-h-[2.75rem] flex items-center underline text-gray-700">{t('usage.table')}</summary>
        <table className="w-full text-left">
          <thead><tr className="text-xs text-gray-600"><th className="font-semibold" aria-label={label} /><th className="font-semibold">{t('usage.phone')}</th><th className="font-semibold">{t('usage.computer')}</th></tr></thead>
          <tbody>
            {columns.filter(c => total(c) > 0).map(c => (
              <tr key={c.id} className="border-t"><th className="font-normal py-1 pr-2">{c.title}</th><td>{duration(c.phone ?? 0, t)}</td><td>{duration(c.computer ?? 0, t)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

/** Rounded at its end, square where it stands. */
function Bar({ x, width, from, to, colour, round }: { x: number; width: number; from: number; to: number; colour: string; round: boolean }) {
  const height = Math.max(from - to, 1)
  const r = round ? Math.min(4, width / 2, height) : 0
  return <path fill={colour} d={`M${x},${from} v${-(height - r)} q0,${-r} ${r},${-r} h${width - 2 * r} q${r},0 ${r},${r} v${height - r} z`} />
}
