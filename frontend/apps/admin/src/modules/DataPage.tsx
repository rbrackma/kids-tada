import { useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { Note, Section } from '../ui'
import { DOCS_ORIGIN, formatBytes } from '../shared'
import { useT } from '../i18n'
import { MemoryChart, roundTop, type Point } from './chart'
import { Periods, periodsFor, useHistory } from './history'
import { KeepDays, containerTitle } from './ModulesPanel'

// Système → 💾 Données (ADR-0086): is the NAS's disk filling up, which database files are there and do
// they grow, and what does each part of Kids-TaDa take?

type Line = { container: string; item: string; points: [at: number, bytes: number][] }
type History = { start: number; end: number; step_seconds: number; measure_seconds: number; keep_days: number; lines: Line[] }

const NAS = 'nas'
const DAY = 86_400
const MIB = 1024 ** 2
const PERIODS = [7, 30, 90, 365]

// Where the documentation of the database describes each file. The main module's tables fill several
// of its parts, so it gets the overview.
const TABLES: Record<string, string> = {
  'kids-tada-backend': 'overview',
  'kids-tada-school-pronote': 'group-pronote',
  'kids-tada-school-schulmanager': 'group-schulmanager',
  'kids-tada-scanner-classifier': 'group-classify',
  'kids-tada-storage': 'group-storage',
  'kids-tada-familylink': 'group-familylink',
  'kids-tada-steam': 'group-steam',
  'kids-tada-familysafety': 'group-familysafety',
}

const inMib = (line: Line): Point[] => line.points.map(([at, bytes]) => [at, bytes / MIB, bytes / MIB, bytes / MIB])
const latest = (line: Line | undefined) => line?.points[line.points.length - 1]?.[1] ?? 0

/** How much more than at the start of the period. Null when that is next to nothing. */
function grown(line: Line): { bytes: number; days: number } | null {
  const [first, last] = [line.points[0], line.points[line.points.length - 1]]
  const days = Math.round((last[0] - first[0]) / DAY)
  const bytes = last[1] - first[1]
  return days >= 1 && bytes >= 50 * 1024 && bytes >= first[1] * 0.01 ? { bytes, days } : null
}

// What a parent can make smaller, with the way to where that is done.
function Tidy({ href, title, text }: { href: string; title: string; text: string }) {
  return (
    <a href={href} className="mt-1 flex items-center gap-2 min-h-[2.75rem] rounded-lg bg-gray-100 px-3 py-1.5 text-sm">
      <span className="flex-1 min-w-0">
        <span className="block font-semibold">{title}</span>
        <span className="block text-xs text-gray-600">{text}</span>
      </span>
      <span aria-hidden="true" className="text-lg text-gray-500">›</span>
    </a>
  )
}

export default function DataPage() {
  const t = useT()
  const locale = useLocale()
  const [days, setDays] = useState(90)
  const { box, data, setData, error, loading } = useHistory<History>('/disk/history', days)

  const size = (bytes: number) => formatBytes(bytes, t, locale)
  const lines = (data?.lines ?? []).filter(l => l.points.length > 0)
  const free = lines.find(l => l.container === NAS && l.item === 'free')
  const total = latest(lines.find(l => l.container === NAS && l.item === 'total'))
  const databases = lines.filter(l => l.item.endsWith('.db')).sort((a, b) => latest(b) - latest(a))
  const containers = [...new Set(lines.filter(l => l.container !== NAS).map(l => l.container))]
  const parts = containers
    .map(container => {
      const of = (keep: (item: string) => boolean) => lines.filter(l => l.container === container && keep(l.item)).reduce((sum, l) => sum + latest(l), 0)
      const program = of(i => i === 'program'), database = of(i => i.endsWith('.db')), files = of(i => i === 'files')
      const gifs = of(i => i === 'gifs'), exports = of(i => i === 'exports')
      return { container, title: containerTitle(container, t), program, database, files, gifs, exports, all: program + database + files + gifs + exports }
    })
    .sort((a, b) => b.all - a.all)
  const everything = parts.reduce((sum, p) => sum + p.all, 0)
  const biggest = Math.max(1, ...parts.map(p => p.all))
  const periods = periodsFor(PERIODS, data?.keep_days ?? 90)
  const frame = data && { start: data.start, end: data.end, step: data.step_seconds }

  return (
    <div ref={box}>
      <Periods periods={periods} days={days} onChange={setDays} />
      {error && <div className="mb-4"><Note>{error}</Note></div>}
      {data && lines.length === 0 && <p className="mb-4 text-sm text-white/85">{t('data.none')}</p>}

      <div className={`transition-opacity ${loading && data ? 'opacity-60' : ''}`}>
        {frame && free && total > 0 && (
          <Section icon="💽" title={t('data.nas')} help={t('data.nasHelp')}>
            <div className="card">
              <p className="mb-3">
                <span className="block text-2xl font-extrabold">{size(latest(free))}</span>
                <span className="block text-xs text-gray-600">{t('data.freeOf', { total: size(total) })}</span>
              </p>
              <MemoryChart title={t('data.nas')} points={inMib(free)} {...frame} top={total / MIB} height={170} />
            </div>
          </Section>
        )}

        {frame && databases.length > 0 && (
          <Section icon="🗄️" title={t('data.databases')} help={t('data.databasesHelp')}>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {databases.map(l => {
                const more = grown(l)
                const points = inMib(l)
                const title = containerTitle(l.container, t)
                return (
                  <div key={`${l.container}/${l.item}`} className="card min-w-0 flex flex-col">
                    <div className="flex items-baseline justify-between gap-2">
                      <h3 className="font-bold min-w-0">{title}</h3>
                      <span className="shrink-0 font-bold">{size(latest(l))}</span>
                    </div>
                    <p className="font-mono text-xs text-gray-600 [overflow-wrap:anywhere]">{l.item}</p>
                    <p className="min-h-[1.75rem] mt-1 mb-auto">
                      {more && (
                        <span className="chip bg-gray-100 text-gray-800">
                          <span aria-hidden="true">{'↗\uFE0E'}</span>{t('memory.grown', { size: size(more.bytes), days: more.days })}
                        </span>
                      )}
                    </p>
                    <MemoryChart title={title} points={points} {...frame} top={roundTop(Math.max(...points.map(p => p[3])))} height={130} />
                    {TABLES[l.container] && (
                      <a
                        href={`${DOCS_ORIGIN}/doc-as-code-database/#${TABLES[l.container]}`} target="_blank" rel="noreferrer"
                        className="mt-1 inline-flex items-center min-h-[44px] self-start text-sm font-semibold text-blue-700 underline"
                      >
                        {t('data.tables')}
                      </a>
                    )}
                  </div>
                )
              })}
            </div>
            <a
              href={`${DOCS_ORIGIN}/doc-as-code-database/`} target="_blank" rel="noreferrer"
              className="btn btn-glass mt-3 inline-flex"
            >
              🗄️ {t('data.documentation')}
            </a>
          </Section>
        )}

        {parts.length > 0 && (
          <Section icon="📦" title={t('data.parts')} help={t('data.partsHelp')}>
            <div className="card">
              <p className="mb-3">
                <span className="block text-2xl font-extrabold">{size(everything)}</span>
                <span className="block text-xs text-gray-600">{t('data.atMost')}</span>
              </p>
              <ul className="flex flex-col divide-y divide-gray-200">
                {parts.map(p => (
                  <li key={p.container} className="py-2">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="font-semibold min-w-0">{p.title}</span>
                      <span className="shrink-0 font-bold">{size(p.all)}</span>
                    </div>
                    <div aria-hidden="true" className="my-1 h-2 rounded-r bg-[#2a78d6]" style={{ width: `${Math.max(0.5, (p.all / biggest) * 100)}%` }} />
                    <p className="text-xs text-gray-600">
                      {[
                        p.program > 0 && t('data.program', { size: size(p.program) }),
                        p.database > 0 && t('data.database', { size: size(p.database) }),
                        p.files > 0 && t('data.files', { size: size(p.files) }),
                      ].filter(Boolean).join(' · ')}
                    </p>
                    {p.gifs > 0 && <Tidy href="#family/gifs" title={t('data.gifs', { size: size(p.gifs) })} text={t('data.gifsHow')} />}
                    {p.exports > 0 && <Tidy href="#system/offline" title={t('data.exports', { size: size(p.exports) })} text={t('data.exportsHow')} />}
                  </li>
                ))}
              </ul>
            </div>
          </Section>
        )}
      </div>

      {data && (
        <div className="mt-6 rounded-xl bg-white/10 text-white text-sm px-3 py-2 flex flex-col gap-2">
          <KeepDays what="disk" days={data.keep_days} onSaved={keep => { setData(d => d && { ...d, keep_days: keep }); if (!periodsFor(PERIODS, keep).includes(days)) setDays(periodsFor(PERIODS, keep).slice(-1)[0]) }} />
          <p>{t('data.notCounted')}</p>
          <p className="text-white/80">{data.measure_seconds > 0 ? t('data.measured', { hours: Math.round(data.measure_seconds / 3600) }) : t('memory.switchedOff')}</p>
        </div>
      )}
    </div>
  )
}
