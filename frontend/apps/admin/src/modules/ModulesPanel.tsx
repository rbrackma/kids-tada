import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, formatBytes, formatRelativeTime, formatVersion, shortSha } from '../shared'
import { Fold, Rich, WithFlags } from '../ui'
import { ask } from '../dialog'
import { call, errorText } from '../request'
import { useT, type T } from '../i18n'
import { fr } from '../i18n/fr'
import { repairAddress, repairedInAdmin } from './repair'

// Which containers are running and answering (ADR-0043). One card per container, so a new user
// sees at a glance what is part of the system, what is switched on, and what is not answering.
// The backend asks each container (GET /modules); this page only shows what it was told.

export type ModuleState = 'up' | 'down' | 'off' | 'unknown'

// What the backend says about a module, as a code to translate (ADR-0051).
type Note = { code: string; params: Record<string, string | number> }

export type ModuleInfo = {
  container: string; title: string; description: string; optional: boolean
  profile: string | null; state: ModuleState; detail: string; warning: string
  detailNotes: Note[]; warningNote: Note | null
  docs: string | null; version: string | null; gitSha: string | null; startedAt: string | null
}

type BackendModule = {
  container: string; title: string; description: string; optional: boolean
  profile: string | null; state: ModuleState; detail: string; warning: string
  detail_notes?: Note[]; warning_note?: Note | null
  docs: string | null; version: string | null; git_sha: string | null; started_at: string | null
}

const REFRESH_MS = 20_000

export function useModules(): {
  modules: ModuleInfo[]; checkedAt: Date | null; unreachable: boolean; refreshing: boolean; refresh: () => void
} {
  const [modules, setModules] = useState<ModuleInfo[]>([])
  const [checkedAt, setCheckedAt] = useState<Date | null>(null)
  const [unreachable, setUnreachable] = useState(false)
  const [refreshing, setRefreshing] = useState(false)

  const refresh = useCallback(() => {
    setRefreshing(true)
    fetch(`${API}/modules`)
      .then(r => {
        if (!r.ok) throw new Error(String(r.status))
        return r.json()
      })
      .then((data: { checked_at: string; modules: BackendModule[] }) => {
        setModules(data.modules.map(m => ({
          container: m.container, title: m.title, description: m.description, optional: m.optional,
          profile: m.profile, state: m.state, detail: m.detail, warning: m.warning,
          detailNotes: m.detail_notes ?? [], warningNote: m.warning_note ?? null, docs: m.docs,
          version: m.version, gitSha: m.git_sha, startedAt: m.started_at,
        })))
        setCheckedAt(new Date(data.checked_at))
        setUnreachable(false)
      })
      // Keep the last good list on screen rather than blanking it: a stale "up" is flagged by the
      // banner below, a vanished panel would just look like a bug.
      .catch(() => setUnreachable(true))
      .finally(() => setRefreshing(false))
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, REFRESH_MS)
    return () => clearInterval(id)
  }, [refresh])

  return { modules, checkedAt, unreachable, refreshing, refresh }
}

// ─── Memory (ADR-0054) ───────────────────────────────────────────────────────────
//
// The backend writes down every few minutes how much memory each container uses, and how much
// the NAS still has available; this shows it with its history. Measure only: nothing turns
// orange on memory yet — the figures are here so warning limits can later come from what this
// NAS really does.

export const NAS_AVAILABLE = 'nas-available'

export type MemoryInfo = {
  container: string; latestMib: number | null; typicalMib: number | null
  highestMib: number | null; lowestMib: number | null; dailyMax: [string, number][]
}

type BackendMemory = {
  container: string; latest_mib: number | null; typical_mib: number | null
  highest_mib: number | null; lowest_mib: number | null; daily_max: [string, number][]
}

type MemoryReport = { sampleSeconds: number; summaryDays: number; keepDays: number; byContainer: Map<string, MemoryInfo> }

const MEMORY_REFRESH_MS = 60_000

export function useMemory(): [MemoryReport | null, (days: number) => void] {
  const [report, setReport] = useState<MemoryReport | null>(null)
  useEffect(() => {
    const load = () => fetch(`${API}/memory`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data: { sample_seconds: number; summary_days: number; keep_days: number; containers: BackendMemory[] }) => {
        setReport({
          sampleSeconds: data.sample_seconds, summaryDays: data.summary_days, keepDays: data.keep_days,
          byContainer: new Map(data.containers.map(m => [m.container, {
            container: m.container, latestMib: m.latest_mib, typicalMib: m.typical_mib,
            highestMib: m.highest_mib, lowestMib: m.lowest_mib, dailyMax: m.daily_max,
          }])),
        })
      })
      .catch(() => {}) // an older backend has no /memory: show nothing rather than an error
    load()
    const id = setInterval(load, MEMORY_REFRESH_MS)
    return () => clearInterval(id)
  }, [])
  return [report, days => setReport(r => r && { ...r, keepDays: days })]
}

const KEEP_MIN = 7, KEEP_MAX = 3650 // as in backend/app/services/memory.py

// How many days of figures are kept: the parent's choice.
function KeepDays({ days, onSaved }: { days: number; onSaved: (days: number) => void }) {
  const t = useT()
  const [typed, setTyped] = useState(String(days))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { setTyped(String(days)) }, [days])
  const wanted = Number(typed)
  const usable = /^\d+$/.test(typed) && wanted >= KEEP_MIN && wanted <= KEEP_MAX

  const save = async () => {
    if (!usable || busy) return
    if (wanted < days && !await ask(t('modulePanel.keepLess', { days: wanted }), { yes: t('common.save'), danger: true })) return
    setBusy(true); setError(null)
    try {
      await call('/admin/memory/keep-days', 'PUT', { keep_days: wanted })
      onSaved(wanted)
    } catch (e) {
      setError(errorText(e, t))
    }
    setBusy(false)
  }

  return (
    <form className="flex flex-wrap items-center gap-2" onSubmit={e => { e.preventDefault(); save() }}>
      <label className="flex items-center gap-2">
        {t('modulePanel.keep')}
        <input
          className="field !w-20 text-center" inputMode="numeric" maxLength={4} value={typed}
          onChange={e => { setTyped(e.target.value.trim()); setError(null) }}
        />
        {t('modulePanel.keepDays')}
      </label>
      {typed !== String(days) && <button className="btn btn-glass" disabled={!usable || busy}>{t('common.save')}</button>}
      {typed !== String(days) && !usable && <span role="alert" className="w-full">{t('modulePanel.keepRange', { min: KEEP_MIN, max: KEEP_MAX })}</span>}
      {error && <span role="alert" className="w-full">⚠️ {error}</span>}
    </form>
  )
}

function mib(value: number | null, t: T, locale: string): string {
  return value === null ? '—' : formatBytes(value * 1024 ** 2, t, locale)
}

// The highest reading of each day, as a small line: a slow climb shows here long before it hurts.
function Sparkline({ points, title }: { points: [string, number][]; title: string }) {
  if (points.length < 2) return null
  const values = points.map(([, v]) => v)
  const top = Math.max(...values) * 1.1 || 1
  const w = 120, h = 24
  const step = w / (points.length - 1)
  const line = values.map((v, i) => `${(i * step).toFixed(1)},${(h - (v / top) * h).toFixed(1)}`).join(' ')
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={title} className="shrink-0">
      <title>{title}</title>
      <polyline points={line} fill="none" stroke="#6366f1" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  )
}

function MemoryLine({ memory, days }: { memory: MemoryInfo; days: number }) {
  const t = useT()
  const locale = useLocale()
  return (
    <div className="flex items-center gap-2 text-xs text-gray-600">
      <span className="flex-1">
        🧠 <span className="font-semibold">{mib(memory.latestMib, t, locale)}</span>
        <span className="text-gray-600"> · {t('modulePanel.memoryUsual', {
          typical: mib(memory.typicalMib, t, locale), days, highest: mib(memory.highestMib, t, locale),
        })}</span>
      </span>
      <Sparkline
        points={memory.dailyMax}
        title={t('modulePanel.memoryChart', {
          values: memory.dailyMax.map(([d, v]) => `${d.slice(5)} ${mib(v, t, locale)}`).join(', '),
        })}
      />
    </div>
  )
}

const STATE_STYLE: Record<ModuleState, { colour: string; ink: string }> = {
  up: { colour: '#16a34a', ink: 'text-green-700' },
  down: { colour: '#dc2626', ink: 'text-red-700' },
  off: { colour: '#9ca3af', ink: 'text-gray-600' },
  unknown: { colour: '#64748b', ink: 'text-slate-600' },
}
const WARNING_COLOUR = '#f59e0b'

// The dot on a main tab: only when one of its containers needs a look. A dot on every tab that
// works says nothing (ADR-0067).
export function problemColour(modules: ModuleInfo[], containers: string[]): string | undefined {
  const mine = modules.filter(m => containers.includes(m.container))
  if (mine.some(m => m.state === 'down')) return STATE_STYLE.down.colour
  if (mine.some(m => m.warning)) return WARNING_COLOUR
  return undefined
}

const REPO = 'https://github.com/rbrackma/kids-tada/blob/main/'

// ─── Texts by code ────────────────────────────────────────────────────────────────
//
// The backend names each container and what it noticed; the wording is here, in the household
// language. A container or a code this Admin doesn't know yet shows the backend's own text.

const ABOUT_BY_CONTAINER: Record<string, keyof typeof fr.modulePanel.about> = {
  'kids-tada-backend': 'backend',
  'kids-tada-kiosk-ui': 'kiosk',
  'kids-tada-admin-ui': 'admin',
  'kids-tada-watchtower': 'watchtower',
  'kids-tada-school-pronote': 'pronote',
  'kids-tada-school-schulmanager': 'schulmanager',
  'kids-tada-scanner-scansnap': 'scanner',
  'kids-tada-scanner-classifier': 'classifier',
  'kids-tada-storage': 'storage',
  'kids-tada-storage-onedrive-<id>': 'onedrive',
  'kids-tada-familylink': 'familylink',
  'kids-tada-steam': 'steam',
  'kids-tada-familysafety': 'familysafety',
}

function moduleTitle(m: ModuleInfo, t: T): string {
  const about = ABOUT_BY_CONTAINER[m.container]
  return about ? t(`modulePanel.about.${about}.title`) : m.title
}

function moduleDescription(m: ModuleInfo, t: T): string {
  const about = ABOUT_BY_CONTAINER[m.container]
  return about ? t(`modulePanel.about.${about}.text`) : m.description
}

const isOneOf = <O extends object>(options: O, key: unknown): key is keyof O & string =>
  typeof key === 'string' && key in options

function noteText({ code, params }: Note, t: T): string | null {
  if (!isOneOf(fr.modulePanel.note, code)) return null
  if (code === 'scanner_last_scan') {
    const result = isOneOf(fr.modulePanel.scanResult, params.result)
      ? t(`modulePanel.scanResult.${params.result}`, { count: Number(params.pages ?? 0) })
      : String(params.result ?? '')
    return t(`modulePanel.note.${code}`, { ...params, result })
  }
  if (code === 'scan_failed') {
    return t(`modulePanel.note.${code}`, { ...params, message: params.message || t('modulePanel.unknownReason') })
  }
  return t(`modulePanel.note.${code}`, { ...params, count: Number(params.days ?? 0) })
}

function moduleDetail(m: ModuleInfo, t: T): string {
  const texts = m.detailNotes.map(note => noteText(note, t))
  return texts.length > 0 && texts.every(text => text !== null) ? texts.join(' ') : m.detail
}

function moduleWarning(m: ModuleInfo, t: T): string {
  return (m.warningNote && noteText(m.warningNote, t)) ?? m.warning
}

function Commands({ module: m }: { module: ModuleInfo }) {
  const t = useT()
  const name = m.container
  return (
    <div className="mt-2 pt-2 border-t border-gray-100 flex flex-col gap-1.5 text-xs text-gray-600">
      {m.state === 'off' && (
        <p>
          {m.profile
            ? <Rich
                text={t('modulePanel.enable')}
                nodes={{
                  profile: <code className="font-mono">{m.profile}</code>,
                  variable: <code className="font-mono">COMPOSE_PROFILES</code>,
                  file: <code className="font-mono">.env</code>,
                  command: <code className="font-mono select-all">sudo docker compose up -d</code>,
                }}
              />
            : <Rich text={t('modulePanel.notConfigured')} nodes={{ file: <code className="font-mono">.env</code> }} />}
        </p>
      )}
      <p className="font-semibold text-gray-700">{t('modulePanel.onNas')}</p>
      {['stop', 'start', 'restart', 'logs --tail 50'].map(verb => (
        <code key={verb} className="block font-mono bg-gray-100 rounded px-2 py-1 select-all break-all">
          sudo docker compose {verb} {name}
        </code>
      ))}
      {m.docs && (
        <a
          href={`${REPO}${m.docs}`} target="_blank" rel="noreferrer"
          className="text-blue-600 hover:underline self-start"
        >
          {t('modulePanel.guide')} →
        </a>
      )}
    </div>
  )
}

function ModuleCard({ module: m, memory, memoryDays }: { module: ModuleInfo; memory?: MemoryInfo; memoryDays: number }) {
  // What is put right on the NAS (a container that is down, a folder it can't see) shows its commands
  // and its guide at once; the rest has a button to its place in Admin.
  const address = repairAddress(m.container)
  const toRepair = !!m.warning && repairedInAdmin(m.container, m.warningNote?.code)
  const [chosen, setOpen] = useState<boolean | null>(null)
  const open = chosen ?? (m.state === 'down' || (!!m.warning && !toRepair))
  const t = useT()
  const style = STATE_STYLE[m.state]
  const detail = moduleDetail(m, t)
  return (
    <div
      className={`card flex flex-col gap-1.5 ${m.state === 'off' ? 'opacity-70' : ''}`}
      style={{ borderLeft: `6px solid ${m.warning ? WARNING_COLOUR : style.colour}` }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="font-bold text-base"><WithFlags text={moduleTitle(m, t)} /></div>
          <div className="font-mono text-xs text-gray-600 break-all">{m.container}</div>
        </div>
        <span className={`shrink-0 text-xs font-semibold ${style.ink}`}>{t(`modulePanel.state.${m.state}`)}</span>
      </div>

      <div className="text-sm text-gray-700">{moduleDescription(m, t)}</div>

      {m.version && (
        <div className="text-xs text-gray-600">
          <span className="font-mono">{formatVersion(m.version, t)}</span>
          {shortSha(m.gitSha) && <span className="font-mono"> ({shortSha(m.gitSha)})</span>}
          {m.startedAt && <> · {t('version.started', { when: formatRelativeTime(m.startedAt, t) })}</>}
        </div>
      )}
      {memory && m.state !== 'off' && <MemoryLine memory={memory} days={memoryDays} />}
      {detail && <div className="text-xs text-gray-600">{detail}</div>}
      {m.warning && (
        <div className="text-xs rounded-md bg-amber-50 text-amber-900 px-3 py-2 break-words">⚠️ {moduleWarning(m, t)}</div>
      )}

      {address && m.state === 'up' && (
        <a href={address} className={`btn mt-1 ${toRepair ? 'btn-main' : 'btn-soft'}`}>
          {toRepair ? `🔧 ${t('modulePanel.repair')}` : t('modulePanel.settings')} →
        </a>
      )}
      <button
        onClick={() => setOpen(!open)}
        className="btn btn-soft mt-1"
        aria-expanded={open}
      >
        {open ? `▾ ${t('modulePanel.hide')}` : `▸ ${t(m.state === 'off' ? 'modulePanel.howToEnable' : 'modulePanel.stopStart')}`}
      </button>
      {open && <Commands module={m} />}
    </div>
  )
}

export default function ModulesPanel({ modules, checkedAt, unreachable, refreshing, onRefresh }: {
  modules: ModuleInfo[]; checkedAt: Date | null; unreachable: boolean; refreshing: boolean; onRefresh: () => void
}) {
  const running = modules.filter(m => m.state === 'up' && !m.warning).length
  const needsAttention = (m: ModuleInfo) => m.state === 'down' || !!m.warning
  const attention = modules.filter(needsAttention).length
  const off = modules.filter(m => m.state === 'off').length
  // What needs a parent comes first, open, wherever it would be otherwise (ADR-0078).
  const broken = modules.filter(needsAttention)
  const core = modules.filter(m => !m.optional && !needsAttention(m))
  // Optional modules that are switched off are folded away: most households never want them,
  // and a parent who does opens the fold (it says how to switch each one on).
  const optional = modules.filter(m => m.optional && m.state !== 'off' && !needsAttention(m))
  const optionalOff = modules.filter(m => m.optional && m.state === 'off')
  const t = useT()
  const locale = useLocale()
  const [memory, setKeepDays] = useMemory()
  const nas = memory?.byContainer.get(NAS_AVAILABLE)
  const card = (m: ModuleInfo) => (
    <ModuleCard key={m.container} module={m} memory={memory?.byContainer.get(m.container)} memoryDays={memory?.summaryDays ?? 7} />
  )

  // Plain information, not buttons: a coloured dot and a count, no background or border that a
  // finger would take for something to tap (ADR-0065).
  const counts: [number, string, string][] = [
    [running, STATE_STYLE.up.colour, t('modules.running', { count: running })],
    [attention, STATE_STYLE.down.colour, t('modules.attention', { count: attention })],
    [off, STATE_STYLE.off.colour, t('modules.off', { count: off })],
  ]

  return (
    <section className="mb-6" aria-label={t('modules.summary')}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mb-4">
        {modules.length > 0 && (
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-white/85">
            <span className="sr-only">{t('modules.summary')}</span>
            {counts.filter(([n], i) => n > 0 || i === 0).map(([, colour, text]) => (
              <span key={text} className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full" style={{ background: colour }} aria-hidden="true" />
                {text}
              </span>
            ))}
          </p>
        )}
        <div className="w-full flex items-center justify-between gap-2 text-sm text-white/80">
          {checkedAt && <span>{t('modules.checked', { when: formatRelativeTime(checkedAt.toISOString(), t) })}</span>}
          <button
            onClick={onRefresh} disabled={refreshing}
            className="btn btn-glass"
          >
            {refreshing ? '…' : `↻ ${t('modules.check')}`}
          </button>
        </div>
      </div>

      {unreachable && (
        <div className="mb-3 rounded-xl bg-red-100 text-red-800 text-sm px-3 py-2">
          <Rich text={t('modulePanel.backendDown')} nodes={{ backend: <code className="font-mono">kids-tada-backend</code> }} />
          {modules.length > 0 && ` ${t('modulePanel.lastKnown')}`}
          {' '}<code className="font-mono select-all">sudo docker compose logs --tail 50 kids-tada-backend</code>
        </div>
      )}

      {broken.length > 0 && (
        <>
          <div className="text-base font-bold text-white mb-2">🔧 {t('modules.broken')}</div>
          <div className="grid gap-3 xl:grid-cols-2 mb-6">{broken.map(card)}</div>
        </>
      )}

      {nas && (
        <div className="mb-3 rounded-xl bg-white/10 text-white text-sm px-3 py-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>
            🧠 {t('modulePanel.nasMemory')} <span className="font-semibold">{mib(nas.latestMib, t, locale)}</span>
            <span className="text-white/80"> · {t('modulePanel.nasLowest', { days: memory!.summaryDays, lowest: mib(nas.lowestMib, t, locale) })}</span>
          </span>
          <span className="text-white/80">
            <Rich
              text={t('modulePanel.measured', { minutes: Math.round(memory!.sampleSeconds / 60) })}
              nodes={{
                link: (
                  <a
                    href={`${REPO}docs/adr/0054-memory-measured-before-alerts.md`} target="_blank" rel="noreferrer"
                    className="underline hover:text-white"
                  >ADR-0054</a>
                ),
              }}
            />
          </span>
          <KeepDays days={memory!.keepDays} onSaved={setKeepDays} />
        </div>
      )}

      {modules.length === 0 && !unreachable && (
        <div className="text-sm text-white/85">{t('modules.checking')}</div>
      )}

      {core.length > 0 && (
        <>
          <div className="text-base font-bold text-white mb-2">{t('modules.core')}</div>
          <div className="grid gap-3 xl:grid-cols-2 mb-4">
            {core.map(card)}
          </div>
        </>
      )}
      {/* Optional modules fold away, the ones switched on as well: their state is in the title. */}
      <div className="flex flex-col gap-3">
        {optional.length > 0 && (
          <Fold
            title={t('modules.optional', { count: optional.length })}
            aside={<span className="flex gap-1">{optional.map(m => (
              <span key={m.container} title={moduleTitle(m, t)} className="w-2.5 h-2.5 rounded-full"
                style={{ background: m.warning ? WARNING_COLOUR : STATE_STYLE[m.state].colour }} />
            ))}</span>}
          >
            <div className="grid gap-3 xl:grid-cols-2">{optional.map(card)}</div>
          </Fold>
        )}
        {optionalOff.length > 0 && (
          <Fold title={t('modules.optionalOff', { count: optionalOff.length })}>
            <div className="grid gap-3 xl:grid-cols-2">{optionalOff.map(card)}</div>
          </Fold>
        )}
      </div>

      <p className="mt-3 text-xs text-white/80">
        <Rich
          text={t('modulePanel.noControl')}
          nodes={{
            link: (
              <a
                href={`${REPO}docs/adr/0043-admin-modules-panel-and-tabs.md`} target="_blank" rel="noreferrer"
                className="underline hover:text-white"
              >ADR-0043</a>
            ),
          }}
        />
      </p>
    </section>
  )
}
