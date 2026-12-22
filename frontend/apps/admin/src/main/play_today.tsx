import { useCallback, useEffect, useRef, useState } from 'react'
import { API, ChildSummary } from '../shared'
import { Note, Section, useOnShown } from '../ui'
import { useT, type T } from '../i18n'
import type { Task } from './tasks'

// What a child sees behind 🎮 on the kiosk, for every child at once (ADR-0067 §7): how much time
// today in each place they play, what is left, and what a finished list would still give.
//
// Same data as the kiosk, GET /kiosk/children/{id}/playtime. Each answer asks Steam, Microsoft and
// Google live, so it is read when the page is opened and on ↻, never on a timer.

type Hours = { mode: 'all' } | { mode: 'none' } | { mode: 'range'; from: string; to: string } | { mode: 'custom'; ranges: string[][] }
type Place = {
  provider: string; label: string; state: 'ok' | 'offline'
  limit_minutes?: number | null; remaining_minutes?: number | null
  played_minutes?: number | null; used_minutes?: number | null
  hours?: Hours | null; playable?: boolean; locked?: boolean
}
type Earn = { provider: string; minutes: number; bundle_id?: string | null; task_lists: { id: string; label: string }[]; status: string }
type PlayToday = { providers: Place[]; earn: Earn[] }

const FRESH_MS = 60_000 // back on the page within a minute: the answers are still good

const ICONS: Record<string, string> = { steam: '🎮', family_safety: '💻' }
export const placeIcon = (provider: string) => ICONS[provider] ?? '📱'

function mins(m: number): string {
  const h = Math.floor(m / 60), r = m % 60
  if (!h) return `${r} min`
  return r ? `${h} h ${String(r).padStart(2, '0')}` : `${h} h`
}

function hoursText(h: Hours | null | undefined, t: T): string | null {
  if (!h || h.mode === 'none') return null
  if (h.mode === 'all') return t('steam.hoursAll')
  if (h.mode === 'range') return t('steam.hoursRange', { from: h.from, to: h.to })
  return h.ranges.map(([a, b]) => `${a}–${b}`).join(', ')
}

function PlaceRow({ place }: { place: Place }) {
  const t = useT()
  const closed = place.playable === false || place.hours?.mode === 'none'
  const limit = place.limit_minutes ?? null
  const used = place.used_minutes ?? place.played_minutes ?? null
  const left = place.remaining_minutes ?? null
  const headline = place.state === 'offline' ? t('playToday.offline')
    : closed ? t('playToday.closed')
      : limit === null ? t('steam.noLimit')
        : left === null ? mins(limit) : t('playToday.left', { time: mins(left) })
  const details = place.state === 'offline' || closed ? [] : [
    used === null ? null : limit === null ? t('playToday.used', { time: mins(used) }) : t('playToday.usedOf', { time: mins(used), limit: mins(limit) }),
    hoursText(place.hours, t),
  ].filter(Boolean)
  const known = place.state === 'ok' && !closed

  return (
    <div className="py-2.5 flex flex-col gap-1.5">
      <div className="flex items-baseline gap-2 text-sm">
        <span className="flex-1 min-w-0 font-semibold"><span aria-hidden="true">{placeIcon(place.provider)}</span> {place.label}</span>
        <span className={`text-right ${known ? 'font-bold' : 'text-gray-600'}`}>{headline}</span>
      </div>
      {known && limit !== null && limit > 0 && used !== null && (
        <span className="h-2 rounded-full bg-gray-200 overflow-hidden" aria-hidden="true">
          <span className="block h-full rounded-full bg-indigo-600" style={{ width: `${Math.min(100, (used / limit) * 100)}%` }} />
        </span>
      )}
      {details.length > 0 && <p className="text-xs text-gray-600">{details.join(' · ')}</p>}
      {place.locked && <p className="text-xs text-amber-800">🔒 {t('playToday.locked')}</p>}
    </div>
  )
}

const EARNED = ['pending', 'claimed', 'on_hold', 'granted', 'declined'] as const

// What one tap on the kiosk gives in several places is one line (ADR-0066).
function byReward(earn: Earn[]): Earn[][] {
  const groups: Earn[][] = []
  for (const e of earn) {
    const same = e.bundle_id == null ? undefined : groups.find(g => g[0].bundle_id === e.bundle_id && g[0].status === e.status)
    if (same) same.push(e)
    else groups.push([e])
  }
  return groups
}

function EarnRow({ parts, labels }: { parts: Earn[]; labels: Record<string, string> }) {
  const t = useT()
  const [first] = parts
  const status = EARNED.find(s => s === first.status)
  const lists = first.task_lists.map(l => t('screenTime.quoted', { name: l.label })).join(' + ')
  return (
    <p className="text-sm">
      <span className="font-semibold">
        {status ? '✔️' : '⭐'} {parts.map(e => `+${mins(e.minutes)} ${labels[e.provider] ?? e.provider}`).join(' · ')}
      </span>
      <span className="block text-xs text-gray-600">
        {t('screenTime.ruleWhen', { count: Math.max(1, first.task_lists.length), lists })}
        {status && ` — ${t(`playToday.earned.${status}`)}`}
      </span>
    </p>
  )
}

const PLACE_NAMES: Record<string, string> = { steam: 'Steam', family_safety: 'Windows', family_link: 'Family Link' }

function ChildPlay({ child, data, tasks }: { child: ChildSummary; data: PlayToday | 'failed' | undefined; tasks: Task[] }) {
  const t = useT()
  // Like the kiosk: a list that isn't on screen today can't earn anything today.
  const onScreen = new Set(tasks.filter(task => task.childId === child.id).map(task => task.sectionId))
  const earn = typeof data === 'object' ? data.earn.filter(e => e.task_lists.some(l => onScreen.has(l.id))) : []
  return (
    <div className="card !py-3 border-l-[6px]" style={{ borderColor: child.color }}>
      <p className="text-base font-bold">{child.name}</p>
      {data === undefined && <p className="text-sm text-gray-600">{t('common.loading')}</p>}
      {data === 'failed' && <Note>{t('playToday.failed')}</Note>}
      {typeof data === 'object' && (
        <>
          {data.providers.length === 0 && <p className="text-sm text-gray-600">{t('playToday.notLinked')}</p>}
          <div className="divide-y divide-gray-200">
            {data.providers.map(p => <PlaceRow key={p.provider} place={p} />)}
          </div>
          {earn.length > 0 && (
            <div className="mt-1 rounded-xl bg-amber-50 px-3 py-2 flex flex-col gap-2">
              <p className="text-xs font-semibold text-amber-900">{t('playToday.byLists')}</p>
              {byReward(earn).map((parts, i) => <EarnRow key={i} parts={parts} labels={PLACE_NAMES} />)}
            </div>
          )}
        </>
      )}
    </div>
  )
}

export function PlayTodayOverview({ children, tasks, reloadKey }: {
  children: ChildSummary[]; tasks: Task[]
  // Changes when a rule or a reward does: the answers are then read again.
  reloadKey: string
}) {
  const t = useT()
  const [data, setData] = useState<Record<string, PlayToday | 'failed'>>({})
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const loaded = useRef({ at: 0, key: '' })
  const visible = useRef(false)
  const ids = children.map(c => c.id).join(',')
  const key = `${ids}|${reloadKey}`

  const load = useCallback(() => {
    if (!ids) return
    loaded.current = { at: Date.now(), key }
    setBusy(true)
    Promise.all(ids.split(',').map(id =>
      fetch(`${API}/kiosk/children/${id}/playtime`)
        .then(res => { if (!res.ok) throw new Error(`GET playtime failed: ${res.status}`); return res.json() })
        .catch(() => 'failed' as const)
        .then(answer => setData(prev => ({ ...prev, [id]: answer }))),
    )).finally(() => setBusy(false))
  }, [ids, key])

  const loadIfOld = () => {
    if (loaded.current.key !== key || Date.now() - loaded.current.at > FRESH_MS) load()
  }
  useOnShown(box, shown => { visible.current = shown; if (shown) loadIfOld() })
  useEffect(() => { if (visible.current) loadIfOld() }, [key])

  return (
    <Section
      icon="🎮" title={t('playToday.title')} help={t('playToday.help')}
      aside={(
        <button type="button" onClick={load} disabled={busy} aria-label={t('common.refresh')} className="w-11 h-11 rounded-full text-white text-lg hover:bg-white/15 disabled:opacity-40">
          <span aria-hidden="true">↻</span>
        </button>
      )}
    >
      <div ref={box} className="flex flex-col gap-2">
        {children.map(child => <ChildPlay key={child.id} child={child} data={data[child.id]} tasks={tasks} />)}
      </div>
    </Section>
  )
}
