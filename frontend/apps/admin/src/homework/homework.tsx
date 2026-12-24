import { ReactNode, useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, formatRelativeTime, moduleApi, sendDelete, useRewardUnitIcon } from '../shared'
import { ChildPicker, DeleteButton, EVERYONE, Field, HistoryList, historyPage, type HistoryPage, Note, Rich, Section, useChildChoice } from '../ui'
import { useT, type T } from '../i18n'
import { HomeworkWindow } from '../main/values'
import { fetchLogins, SchoolLogin, SchoolLoginForm } from './logins'
import { tell } from '../dialog'

// Homework: the school module's own admin surface (Pronote or Schulmanager), and the grade rules the main module hosts for it.

// ─── Homework provider module (ADR-0022) ────────────────────────────────────
//
// The admin app speaks to the module itself, and the backend only passes it on:
// its admin surface is its own (another country's module is free to expose a
// different one), and the backend only ever speaks the country-agnostic
// provider contract.

// Pronote or Schulmanager (ADR-0055): the backend passes this on to the one in use, and says which it is.
export const HOMEWORK_API = moduleApi('school')
export let HOMEWORK_CONTAINER = 'kids-tada-school-pronote'
let located: Promise<void> | null = null

export function locateHomeworkModule(): Promise<void> {
  located ??= fetch(`${API}/homework/provider`)
    .then(res => (res.ok ? res.json() : null))
    .then((p: { container: string | null } | null) => { if (p?.container) HOMEWORK_CONTAINER = p.container })
    .catch(() => undefined)
  return located
}

export type SyncStatus = {
  childId: string; name: string; schoolClass: string; status: string; detail: string
  lastRunAt: string | null; lastSuccessAt: string | null
  homeworkTotal: number; pendingSync: number
}

export type ModuleSubject = {
  id: number; schoolYearId: number; name: string; displayName: string
  color: string; homeworkCount: number
}

export type SchoolYear = {
  id: number; label: string; startsOn: string; endsOn: string
  isActive: boolean; homeworkCount: number
}

export async function fetchModuleStatus(): Promise<SyncStatus[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/status`)
  if (!res.ok) throw new Error(`status ${res.status}`)
  return (await res.json()).map((s: Record<string, never>) => ({
    childId: s['child_id'], name: s['name'], schoolClass: s['school_class'],
    status: s['status'], detail: s['detail'],
    lastRunAt: s['last_run_at'], lastSuccessAt: s['last_success_at'],
    homeworkTotal: s['homework_total'], pendingSync: s['pending_sync'],
  }))
}

export async function fetchModuleSubjects(): Promise<ModuleSubject[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/subjects`)
  if (!res.ok) throw new Error(`subjects ${res.status}`)
  return (await res.json()).map((s: Record<string, never>) => ({
    id: s['id'], schoolYearId: s['school_year_id'], name: s['name'],
    displayName: s['display_name'], color: s['color'], homeworkCount: s['homework_count'],
  }))
}

export async function fetchSchoolYears(): Promise<SchoolYear[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/school-years`)
  if (!res.ok) throw new Error(`years ${res.status}`)
  return (await res.json()).map((y: Record<string, never>) => ({
    id: y['id'], label: y['label'], startsOn: y['starts_on'], endsOn: y['ends_on'],
    isActive: y['is_active'], homeworkCount: y['homework_count'],
  }))
}

// Completions live on the *backend*, not the module — that is where the coin
// ledger is, and undoing has to move coins as well as un-tick upstream.
export type HomeworkCompletion = {
  id: string; childId: string; subject: string; dueDate: string
  coinsAwarded: number; aheadOfHorizon: boolean; completedAt: string; undoneAt: string | null
}

// Today's ticks stay open in the card; older ones are paged behind « Historique » (ADR-0053),
// continuing from the last one shown (its time and id: homework ids are strings).
export async function fetchHomeworkCompletions(
  scope: 'current' | 'history' = 'current', limit = 200, last: HomeworkCompletion | null = null,
  childId?: string,
): Promise<HistoryPage<HomeworkCompletion>> {
  const params = new URLSearchParams({ scope, limit: String(limit) })
  if (childId) params.set('child_id', childId)
  if (last) { params.set('before', last.completedAt); params.set('before_id', last.id) }
  const res = await fetch(`${API}/homework/completions?${params}`)
  if (!res.ok) throw new Error(`completions ${res.status}`)
  return historyPage(res, (await res.json()).map((c: Record<string, never>) => ({
    id: c['id'], childId: c['child_id'], subject: c['subject'], dueDate: c['due_date'],
    coinsAwarded: c['coins_awarded'], aheadOfHorizon: c['ahead_of_horizon'],
    completedAt: c['completed_at'], undoneAt: c['undone_at'],
  })))
}

export function syncStatusLabel(status: string, t: T): { text: string; className: string } {
  if (status === 'ok') return { text: t('homework.status.ok'), className: 'bg-green-100 text-green-700' }
  if (status === 'error') return { text: t('homework.status.error'), className: 'bg-red-100 text-red-700' }
  return { text: t('homework.status.never'), className: 'bg-gray-100 text-gray-600' }
}

export function SubjectRow({ subject, onSave }: {
  subject: ModuleSubject
  onSave: (id: number, patch: { color?: string; display_name?: string }) => void
}) {
  const t = useT()
  const [color, setColor] = useState(subject.color)
  const [displayName, setDisplayName] = useState(subject.displayName)

  // The module seeds colours from what the school's own system publishes, so
  // an untouched row already looks right — this is an override, not a blank.
  const dirty = color !== subject.color || displayName !== subject.displayName

  return (
    <div className="py-3 flex flex-col gap-2">
      <div className="flex items-center gap-3">
        <input
          type="color" className="w-12 h-11 p-0.5 border shrink-0 cursor-pointer"
          value={color} onChange={e => setColor(e.target.value)}
          aria-label={t('homework.colourOf', { subject: subject.name })}
        />
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold">{subject.name}</p>
          <p className="text-xs text-gray-600">{t('homework.count', { count: subject.homeworkCount })}</p>
        </div>
      </div>
      <div className="flex gap-2">
        <input
          className="field flex-1" placeholder={t('homework.displayName')} aria-label={t('homework.displayName')}
          value={displayName} onChange={e => setDisplayName(e.target.value)}
        />
        {dirty && (
          <button onClick={() => onSave(subject.id, { color, display_name: displayName })} className="btn btn-main shrink-0">{t('common.save')}</button>
        )}
      </div>
    </div>
  )
}

export function HomeworkCompletionRow({ c, undoing, onUndo, remove }: {
  c: HomeworkCompletion; undoing: string | null; onUndo: (c: HomeworkCompletion) => void
  // The entry's own bin.
  remove?: ReactNode
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const locale = useLocale()
  return (
    <div className="flex items-center gap-2 min-h-[3rem] py-1.5">
      <div className="flex-1 min-w-0">
        <p className="text-sm">
          <span className={`font-semibold ${c.undoneAt ? 'line-through text-gray-600' : ''}`}>{c.subject}</span>
          {c.coinsAwarded > 0 && !c.undoneAt && ` · ${icon} ${c.coinsAwarded}${c.aheadOfHorizon ? ` ${t('homework.ahead')}` : ''}`}
        </p>
        <p className="text-xs text-gray-600">
          {t('homework.dueOn', {
            date: new Date(`${c.dueDate}T00:00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'short' }),
          })} · {formatRelativeTime(c.completedAt, t)}{c.undoneAt && ` · ${t('homework.undone')}`}
        </p>
      </div>
      {!c.undoneAt && (
        <button disabled={undoing === c.id} onClick={() => onUndo(c)} aria-label={t('common.undo')} className="btn btn-softwarn shrink-0 !px-3">↩<span className="hidden sm:inline">{t('common.undo')}</span></button>
      )}
      {remove}
    </div>
  )
}

const deleteCompletion = (c: HomeworkCompletion) => sendDelete(`/homework/completions/${encodeURIComponent(c.id)}`)

export function HomeworkCompletionsCard({ completions, undoing, onUndo, onDeleted, historyKey, childId }: {
  childId?: string
  completions: HomeworkCompletion[]; undoing: string | null
  onUndo: (c: HomeworkCompletion) => void
  onDeleted: () => void
  historyKey: number
}) {
  const t = useT()
  return (
    <Section icon="✅" title={t('homework.tickedToday')} help={t('homework.tickedHelp')}>
      <div className="card !py-2 divide-y divide-gray-200">
        {completions.length === 0 && <p className="text-sm py-2">{t('homework.noneTicked')}</p>}
        {completions.map(c => (
          <HomeworkCompletionRow
            key={c.id} c={c} undoing={undoing} onUndo={onUndo}
            remove={<DeleteButton onDelete={() => deleteCompletion(c).catch(() => {}).finally(onDeleted)} />}
          />
        ))}
      </div>
      <HistoryList<HomeworkCompletion>
        key={childId}
        label={t('homework.tickedBefore')}
        fetchPage={(_beforeId, limit, last) => fetchHomeworkCompletions('history', limit, last, childId)}
        getId={c => c.id}
        renderItem={(c, remove) => (
          <div className="card !py-1"><HomeworkCompletionRow c={c} undoing={undoing} onUndo={onUndo} remove={remove} /></div>
        )}
        deleteOne={deleteCompletion}
        deleteAll={() => sendDelete(`/homework/completions/history${childId ? `?child_id=${encodeURIComponent(childId)}` : ''}`)}
        reloadKey={historyKey}
      />
    </Section>
  )
}

const AHEAD_CHOICES = [0, 1, 2, 3, 5, 10]

// The extra coins for homework due later than what the kiosk shows by itself (ADR-0023).
export function AheadBonusSetting() {
  const t = useT()
  const icon = useRewardUnitIcon()
  const [coins, setCoins] = useState<number | null>(null)
  const [result, setResult] = useState<'saved' | 'failed' | null>(null)

  useEffect(() => {
    fetch(`${API}/homework/settings`)
      .then(res => { if (!res.ok) throw new Error(`homework settings ${res.status}`); return res.json() })
      .then(body => setCoins(body.ahead_bonus_coins))
      .catch(() => setResult('failed'))
  }, [])

  const save = (value: number) => {
    const before = coins
    setCoins(value)
    setResult(null)
    fetch(`${API}/homework/settings`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ahead_bonus_coins: value }),
    })
      .then(res => { if (!res.ok) throw new Error(`homework settings ${res.status}`); setResult('saved') })
      .catch(() => { setCoins(before); setResult('failed') })
  }

  const choices = coins === null || AHEAD_CHOICES.includes(coins) ? AHEAD_CHOICES : [...AHEAD_CHOICES, coins].sort((a, b) => a - b)
  return (
    <Section icon="🚀" title={t('homework.aheadBonus.title')} help={t('homework.aheadBonus.help')}>
      <div className="card flex flex-col gap-3">
        <Field label={t('homework.aheadBonus.label')}>
          <select className="field" value={coins ?? ''} disabled={coins === null} onChange={e => save(Number(e.target.value))}>
            {coins === null && <option value="">…</option>}
            {choices.map(n => <option key={n} value={n}>{n === 0 ? t('homework.aheadBonus.none') : `+${n} ${icon}`}</option>)}
          </select>
        </Field>
        {result && <Note ok={result === 'saved'}>{t(result === 'saved' ? 'homework.aheadBonus.saved' : 'common.failed')}</Note>}
      </div>
    </Section>
  )
}

// One child at a time, picked at the top: each has a login of their own (ADR-0071). What applies to every
// child comes under it.
export function HomeworkModuleManager({ children, choice }: {
  children: ChildSummary[]
  choice: ReactNode // Pronote or Schulmanager, when there is something to choose
}) {
  const t = useT()
  const [status, setStatus] = useState<SyncStatus[]>([])
  const [logins, setLogins] = useState<SchoolLogin[] | null>(null)
  // The child whose login is being typed.
  const [editing, setEditing] = useState<string | null>(null)
  const [subjects, setSubjects] = useState<ModuleSubject[]>([])
  const [years, setYears] = useState<SchoolYear[]>([])
  const [reachable, setReachable] = useState<'checking' | 'ok' | 'down'>('checking')
  const [syncing, setSyncing] = useState(false)
  const [yearFilter, setYearFilter] = useState<number | null>(null)
  const [completions, setCompletions] = useState<HomeworkCompletion[]>([])
  const [undoing, setUndoing] = useState<string | null>(null)
  const [historyKey, setHistoryKey] = useState(0)

  const reload = useCallback(() => {
    // Completions come from the backend and must not be lost just because the
    // module is unreachable — undo is exactly what a parent reaches for when
    // something has gone wrong.
    fetchHomeworkCompletions().then(page => setCompletions(page.items)).catch(() => setCompletions([]))
    locateHomeworkModule()
      .then(() => Promise.all([fetchModuleStatus(), fetchModuleSubjects(), fetchSchoolYears(), fetchLogins(HOMEWORK_API)]))
      .then(([s, subj, y, l]) => {
        setLogins(l)
        setStatus(s); setSubjects(subj); setYears(y); setReachable('ok')
        if (yearFilter === null) {
          setYearFilter(y.find(year => year.isActive)?.id ?? y[0]?.id ?? null)
        }
      })
      .catch(() => setReachable('down'))
  }, [yearFilter])

  useEffect(() => { reload() }, [reload])

  const runSync = async () => {
    setSyncing(true)
    try {
      await fetch(`${HOMEWORK_API}/sync`, { method: 'POST' })
      reload()
    } catch {
      setReachable('down')
    } finally {
      setSyncing(false)
    }
  }

  const undoCompletion = async (c: HomeworkCompletion) => {
    setUndoing(c.id)
    try {
      const res = await fetch(`${API}/children/${c.childId}/homework/${c.id}/uncomplete`, {
        method: 'POST',
      })
      if (!res.ok) {
        // 503 = module down, so the upstream tick could not be cleared. Saying
        // so is better than a silent no-op that looks like it worked.
        tell(t(res.status === 503 ? 'homework.undoDown' : 'homework.undoFailed'))
      }
      reload()
      setHistoryKey(k => k + 1)
    } finally {
      setUndoing(null)
    }
  }

  const saveSubject = async (id: number, patch: { color?: string; display_name?: string }) => {
    await fetch(`${HOMEWORK_API}/admin/subjects/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    })
    reload()
  }

  const patchYear = async (id: number, patch: { label?: string; is_active?: boolean }) => {
    await fetch(`${HOMEWORK_API}/admin/school-years/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    })
    reload()
  }

  // Every child of the kiosk, connected or not, then any the module alone knows.
  const rows = [
    ...children.map(c => ({ id: c.id, name: c.name, color: c.color })),
    ...status.filter(s => !children.some(c => c.id === s.childId)).map(s => ({ id: s.childId, name: s.name, color: '#64748b' })),
  ]
  const [picked, pick] = useChildChoice('homework/school', rows)
  const child = rows.find(r => r.id === picked) ?? rows[0]
  const connectionOf = (id: string) => {
    const s = status.find(x => x.childId === id)
    const login = logins?.find(l => l.childId === id)
    const connected = !!s && login?.state !== 'disconnected'
    const label = login?.state === 'broken'
      ? { text: t('homework.login.brokenShort'), className: 'bg-red-100 text-red-700' }
      : connected ? syncStatusLabel(s.status, t) : { text: t('homework.login.none'), className: 'bg-gray-100 text-gray-600' }
    return { s, login, connected, label }
  }
  const picker = rows.length > 1 && (
    <div className="mb-5">
      <ChildPicker
        children={rows.map(r => ({ ...r, note: reachable === 'ok' ? connectionOf(r.id).label.text : undefined }))}
        value={child?.id ?? EVERYONE} onChange={pick}
      />
    </div>
  )
  const ticked = (
    <HomeworkCompletionsCard
      childId={child?.id} completions={completions.filter(c => !child || c.childId === child.id)}
      undoing={undoing} onUndo={undoCompletion} onDeleted={reload} historyKey={historyKey}
    />
  )
  const forAll = rows.length > 1 && <h2 className="mt-9 mb-4 border-t border-white/20 pt-5 text-xl font-extrabold text-white">👨‍👩‍👧 {t('homework.everyChild')}</h2>

  // Nothing configured at all is the normal state for a household without a
  // school system the module supports — say so plainly instead of showing an
  // empty dashboard that reads as breakage.
  if (reachable === 'down') {
    return (
      <>
        <div className="card text-sm mb-7">
          <Rich
            text={t('homework.down')}
            nodes={{
              container: <code className="font-mono">{HOMEWORK_CONTAINER}</code>,
            }}
          />
        </div>
        {/* Still listed while the module is down: a parent looking for undo is
            usually here *because* something went wrong. The undo itself needs
            the module (it un-ticks upstream too) and will say so if it fails. */}
        {picker}
        {ticked}
        {forAll}
        {choice}
        <HomeworkWindow />
        <AheadBonusSetting />
      </>
    )
  }

  const german = HOMEWORK_CONTAINER.includes('schulmanager')
  // Only these can be read: a child without a working login has nothing to fetch.
  const synced = rows.filter(({ id }) => {
    const state = logins?.find(l => l.childId === id)?.state
    return status.some(s => s.childId === id) && state !== 'disconnected' && state !== 'broken'
  }).map(r => r.name)
  const shownSubjects = subjects.filter(s => yearFilter === null || s.schoolYearId === yearFilter)

  const { s, login, connected, label } = connectionOf(child?.id ?? '')
  const typing = !!child && editing === child.id

  return (
    <>
      {picker}
      {/* The child's login at the school, and how the last sync went */}
      <Section icon="🔌" title={t('homework.connection')} help={t('homework.help')}>
        {!child ? <p className="card text-sm">{t('homework.noChild')}</p> : (
          <div className="card text-sm" style={{ borderLeft: `8px solid ${child.color}` }}>
            <p className="flex items-center gap-2 flex-wrap">
              <span className="text-base font-bold">{child.name}</span>
              {s?.schoolClass && <span className="text-gray-700">{s.schoolClass}</span>}
              {reachable === 'ok' && <span className={`chip ml-auto ${label.className}`}>{label.text}</span>}
            </p>
            {s && (
              <p className="text-xs text-gray-600">
                {t('homework.count', { count: s.homeworkTotal })}
                {s.pendingSync > 0 && ` · ${t('homework.pendingSync', { count: s.pendingSync })}`}
                {' · '}{s.lastSuccessAt ? t('homework.lastSync', { when: formatRelativeTime(s.lastSuccessAt, t) }) : t('homework.neverSynced')}
              </p>
            )}
            {s?.status === 'error' && s.detail && <p className="text-xs text-red-700 font-mono break-words">{s.detail}</p>}
            {login?.state === 'broken' && <p className="mt-1">{t('homework.login.broken')}</p>}
            {logins && (
              <button
                type="button" aria-expanded={typing} onClick={() => setEditing(typing ? null : child.id)}
                className={`btn mt-2 w-full ${connected || typing ? 'btn-soft' : 'btn-main'}`}
              >
                {typing ? `▴ ${t('homework.login.close')}` : connected ? t('homework.login.change') : `🔌 ${t('homework.login.connect')}`}
              </button>
            )}
            {logins && typing && (
              <SchoolLoginForm
                key={child.id} api={HOMEWORK_API} german={german} childId={child.id} login={login}
                defaultUrl={logins.find(l => l.url)?.url ?? ''}
                onChanged={runSync} onClose={() => setEditing(null)}
              />
            )}
          </div>
        )}
      </Section>

      {ticked}

      {forAll}
      {choice}
      {synced.length > 0 && (
        <div className="card mb-7 flex flex-col gap-2">
          <p className="text-base font-bold">{t('homework.syncTitle', { names: synced.join(', ') })}</p>
          <p className="text-sm text-gray-700">{t('homework.syncHelp')}</p>
          <button disabled={syncing} onClick={runSync} className="btn btn-soft">
            {syncing ? t('homework.syncing') : `🔄 ${t('homework.sync')}`}
          </button>
        </div>
      )}

      <HomeworkWindow />
      <AheadBonusSetting />

      {/* Set once and rarely touched again: folded */}
      <Section fold="school.years" icon="📅" title={t('homework.years')}>
        <div className="card !py-2 divide-y divide-gray-200">
          {years.length === 0 && <p className="text-sm py-2">{t('homework.noYear')}</p>}
          {years.map(y => (
            <div key={y.id} className="py-3 flex flex-col gap-2">
              <input
                className="field" defaultValue={y.label} aria-label={t('homework.years')}
                onBlur={e => e.target.value !== y.label && patchYear(y.id, { label: e.target.value })}
              />
              <div className="flex items-center gap-2 flex-wrap">
                <span className="flex-1 text-xs text-gray-600">{t('homework.count', { count: y.homeworkCount })}</span>
                {y.isActive
                  ? <span className="chip bg-green-100 text-green-900">{t('homework.currentYear')}</span>
                  : <button onClick={() => patchYear(y.id, { is_active: true })} className="btn btn-soft">{t('homework.makeCurrent')}</button>}
              </div>
            </div>
          ))}
        </div>
      </Section>

      {/* Subject colours — what the kiosk renders on each homework card */}
      <Section
        fold="school.colours" icon="🎨" title={t('homework.colours')}
        aside={(
          <span className="hidden min-[420px]:flex gap-1" aria-hidden="true">
            {shownSubjects.slice(0, 6).map(s => <span key={s.id} className="w-3 h-3 rounded-full" style={{ backgroundColor: s.color }} />)}
          </span>
        )}
      >
        <div className="card !py-2">
          {years.length > 1 && (
            <select className="field mt-2" value={yearFilter ?? ''} aria-label={t('homework.years')} onChange={e => setYearFilter(Number(e.target.value))}>
              {years.map(y => <option key={y.id} value={y.id}>{y.label}</option>)}
            </select>
          )}
          {shownSubjects.length === 0 && <p className="text-sm py-2">{t('homework.noSubject')}</p>}
          <div className="divide-y divide-gray-200">
            {shownSubjects.map(s => <SubjectRow key={s.id} subject={s} onSave={saveSubject} />)}
          </div>
        </div>
      </Section>
    </>
  )
}

// ─── Grades on the kiosk (ADR-0028, ADR-0067) ───────────────────────────────
//
// One household-wide setting: the school's scale, from its worst grade to its best (France 0 to
// 20, Germany 6 to 1), and the part of it that is "good enough" — both to show a child at all,
// and to pay a coin for. Lives on the backend (it's coin/display policy, not school data), unlike
// the module-hosted subject colours above.

type GradeSettings = { worst: number; best: number; min: number; max: number }
type BackendGradeSettings = {
  scale_max: number; scale_worst?: number; coin_threshold_min: number; coin_threshold_max: number
}

const fromBackendGradeSettings = (d: BackendGradeSettings): GradeSettings => ({
  worst: d.scale_worst ?? 0, best: d.scale_max, min: d.coin_threshold_min, max: d.coin_threshold_max,
})

async function fetchGradeSettings(): Promise<GradeSettings> {
  const res = await fetch(`${API}/admin/grade-settings`)
  if (!res.ok) throw new Error(`grade-settings ${res.status}`)
  return fromBackendGradeSettings(await res.json())
}

const saveGradeSettings = (s: GradeSettings): Promise<Response> =>
  fetch(`${API}/admin/grade-settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      scale_worst: s.worst, scale_max: s.best, coin_threshold_min: s.min, coin_threshold_max: s.max,
    }),
  })

const GRADE_SCALES = [
  { country: 'fr', worst: 0, best: 20 },
  { country: 'de', worst: 6, best: 1 },
] as const

// The same part of another scale: 16 to 20 out of 20 is 2 to 1 on Germany's 6 to 1.
function onScale(from: GradeSettings, worst: number, best: number): GradeSettings {
  if (from.worst === worst && from.best === best) return from
  const [low, high] = [Math.min(worst, best), Math.max(worst, best)]
  const move = (x: number) => {
    const y = worst + ((x - from.worst) / (from.best - from.worst)) * (best - worst)
    return Math.min(high, Math.max(low, Math.round(y * 2) / 2))
  }
  const [a, b] = [move(from.min), move(from.max)]
  return { worst, best, min: Math.min(a, b), max: Math.max(a, b) }
}

export function GradeSettingsManager() {
  const t = useT()
  const locale = useLocale()
  const [saved, setSaved] = useState<GradeSettings | null>(null)
  // What the range was last set to, on the scale it was set for. The range shown follows from it
  // and from the scale as typed, so a half-typed « 1 » on the way to « 15 » loses nothing.
  const [base, setBase] = useState<GradeSettings | null>(null)
  const [worstText, setWorstText] = useState('')
  const [bestText, setBestText] = useState('')
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const load = (s: GradeSettings) => {
    setSaved(s); setBase(s); setWorstText(String(s.worst)); setBestText(String(s.best))
  }
  useEffect(() => { fetchGradeSettings().then(load).catch(() => {}) }, [])

  if (!base || !saved) return <p className="card text-sm">{t('common.loading')}</p>

  const worst = Number(worstText)
  const best = Number(bestText)
  const valid = worstText !== '' && bestText !== '' && worst >= 0 && best >= 0 && worst !== best
  const now = valid ? onScale(base, worst, best) : base
  const smallIsBest = now.best < now.worst
  const dirty = JSON.stringify(now) !== JSON.stringify(saved)
  // The two ends of the range by how good they are, not by which number is larger.
  const least = smallIsBest ? now.max : now.min
  const top = smallIsBest ? now.min : now.max
  const setEnds = (a: number, b: number) => setBase({ ...now, min: Math.min(a, b), max: Math.max(a, b) })
  const better = (a: number, b: number) => (smallIsBest ? Math.min(a, b) : Math.max(a, b))
  const worse = (a: number, b: number) => (smallIsBest ? Math.max(a, b) : Math.min(a, b))

  const [low, high] = [Math.min(now.worst, now.best), Math.max(now.worst, now.best)]
  // From the worst grade to the best one, whichever way the numbers go.
  const steps: number[] = []
  for (let g = low; g <= high; g += 0.5) steps.push(g)
  if (steps[steps.length - 1] !== high) steps.push(high)
  if (smallIsBest) steps.reverse()
  const options = (keep: number) => (steps.includes(keep) ? steps : [...steps, keep].sort((a, b) => (smallIsBest ? b - a : a - b)))
  const text = (g: number) => g.toLocaleString(locale)

  const save = async () => {
    setSaving(true)
    setMessage(null)
    try {
      const res = await saveGradeSettings(now)
      if (res.ok) {
        load(fromBackendGradeSettings(await res.json()))
        setMessage({ ok: true, text: t('grades.saved') })
      } else {
        setMessage({ ok: false, text: t('grades.invalid') })
      }
    } catch {
      setMessage({ ok: false, text: t('common.failed') })
    } finally {
      setSaving(false)
    }
  }

  return (
    <Section icon="🌟" title={t('grades.title')} help={t('grades.help')}>
      <div className="card flex flex-col gap-5">
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-bold">{t('grades.scale')}</h3>
          <div className="grid grid-cols-2 gap-2">
            {GRADE_SCALES.map(s => {
              const chosen = now.worst === s.worst && now.best === s.best
              return (
                <button
                  key={s.country} type="button" aria-pressed={chosen}
                  onClick={() => { setWorstText(String(s.worst)); setBestText(String(s.best)) }}
                  className={`py-2 rounded-xl border-2 text-sm font-semibold ${chosen ? 'border-indigo-600 bg-indigo-50' : 'border-gray-200'}`}
                >
                  {t(`common.flags.${s.country}`)}
                  <span className="block text-xs font-normal text-gray-600">{s.worst} → {s.best}</span>
                </button>
              )
            })}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Field label={`👎 ${t('grades.worst')}`}>
              <input type="number" inputMode="decimal" min={0} step="any" className="field" value={worstText} onChange={e => setWorstText(e.target.value)} />
            </Field>
            <Field label={`👍 ${t('grades.best')}`}>
              <input type="number" inputMode="decimal" min={0} step="any" className="field" value={bestText} onChange={e => setBestText(e.target.value)} />
            </Field>
          </div>
          {!valid && <Note>{t('grades.scaleInvalid')}</Note>}
        </div>

        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-bold">{t('grades.range')}</h3>
          <div className="grid grid-cols-2 gap-2">
            <Field label={t('grades.from')}>
              <select className="field" value={least} onChange={e => { const g = Number(e.target.value); setEnds(g, better(g, top)) }}>
                {options(least).map(g => <option key={g} value={g}>{text(g)}</option>)}
              </select>
            </Field>
            <Field label={t('grades.upTo')}>
              <select className="field" value={top} onChange={e => { const g = Number(e.target.value); setEnds(worse(g, least), g) }}>
                {options(top).map(g => <option key={g} value={g}>{text(g)}</option>)}
              </select>
            </Field>
          </div>
          <p className="text-sm text-gray-700">{t('grades.summary', { from: text(least), to: text(top), worst: text(now.worst), best: text(now.best) })}</p>
        </div>

        {message && <Note ok={message.ok}>{message.text}</Note>}
        <button disabled={!dirty || !valid || saving} onClick={save} className="btn btn-main">
          {saving ? t('common.saving') : t('common.save')}
        </button>
      </div>
    </Section>
  )
}
