import { ReactNode, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { POOL_TARGET } from './coins'
import { API, ChildSummary, SuperHeroImages, sendDelete, useRewardUnitIcon } from '../shared'
import { Choice, DeleteButton, Field, Fold, HistoryList, historyPage, type HistoryPage, Note, Section } from '../ui'
import { useT, type T } from '../i18n'
import type { Task } from './tasks'

// The superheroes: Super stop and Super j'écoute. Their own place in Family since ADR-0067; they
// used to be the last block of a very long « Incitations » page.

// ─── Super stop & Super j'écoute (superhero countdowns, ADR-0047) ──────────
//
// Countdowns are mostly started from the kiosk's « Appeler un super-héros »
// button now; this page lets a parent adjust them (penalty, duration), call
// them off, force the penalty, or apply the doubled cheat penalty when a child
// answered « oui, j'ai arrêté » without really stopping. It also keeps each
// child's list of « choses à arrêter » the kiosk offers as one-tap choices.
// A parent can start either one from here too.
//
// Several countdowns can run at once — starting one never replaces another.

export type ListenTask = { childId: string; taskId: string; summary: string; done: boolean }
export type ExtraTask = { label: string; done: boolean }

export type Countdown = {
  id: number
  childId: string | null
  pool: boolean
  label: string
  durationSeconds: number
  graceSeconds: number
  penaltyCoins: number
  startedAt: string
  acknowledged: boolean
  penaltyApplied: boolean
  penaltySource: string | null
  cancelled: boolean
  superseded: boolean
  mode: 'stop' | 'listen' | null
  source: string | null
  listenTasks: ListenTask[]
  extraTasks: ExtraTask[]
  appliedPenaltyCoins: number | null
}

// GET /countdowns response shape (see backend/app/schemas/__init__.py)
export type BackendCountdown = {
  id: number; child_id: string | null; pool: boolean; label: string
  duration_seconds: number; grace_seconds: number; penalty_coins: number; started_at: string
  acknowledged: boolean; penalty_applied: boolean; penalty_source: string | null
  cancelled: boolean; superseded: boolean
  mode?: 'stop' | 'listen' | null; source?: string | null
  listen_tasks?: { child_id: string; task_id: string; summary: string; done: boolean }[]
  extra_tasks?: { label: string; done: boolean }[]
  applied_penalty_coins?: number | null
}

export function fromBackendCountdown(c: BackendCountdown): Countdown {
  return {
    id: c.id, childId: c.child_id, pool: c.pool, label: c.label,
    durationSeconds: c.duration_seconds, graceSeconds: c.grace_seconds, penaltyCoins: c.penalty_coins,
    startedAt: c.started_at, acknowledged: c.acknowledged, penaltyApplied: c.penalty_applied,
    penaltySource: c.penalty_source, cancelled: c.cancelled, superseded: c.superseded,
    mode: c.mode ?? null, source: c.source ?? null,
    listenTasks: (c.listen_tasks ?? []).map(t => ({ childId: t.child_id, taskId: t.task_id, summary: t.summary, done: t.done })),
    extraTasks: c.extra_tasks ?? [],
    appliedPenaltyCoins: c.applied_penalty_coins ?? null,
  }
}

// Running or started today (ADR-0053); older ones come page by page through
// fetchCountdownHistory.
export async function fetchCountdowns(): Promise<Countdown[]> {
  const res = await fetch(`${API}/countdowns?scope=current`)
  if (!res.ok) throw new Error(`GET countdowns failed: ${res.status}`)
  const data: BackendCountdown[] = await res.json()
  return data.map(fromBackendCountdown)
}

export async function fetchCountdownHistory(beforeId: number | null, limit: number): Promise<HistoryPage<Countdown>> {
  const params = new URLSearchParams({ scope: 'history', limit: String(limit) })
  if (beforeId !== null) params.set('before_id', String(beforeId))
  const res = await fetch(`${API}/countdowns?${params}`)
  if (!res.ok) throw new Error(`GET countdowns history failed: ${res.status}`)
  const data: BackendCountdown[] = await res.json()
  return historyPage(res, data.map(fromBackendCountdown))
}

export type SuperStopOption = { id: number; childId: string; label: string }

export async function fetchSuperStopOptions(): Promise<SuperStopOption[]> {
  const res = await fetch(`${API}/super-stop-options`)
  if (!res.ok) throw new Error(`GET super-stop-options failed: ${res.status}`)
  const data: { id: number; child_id: string; label: string }[] = await res.json()
  return data.map(o => ({ id: o.id, childId: o.child_id, label: o.label }))
}

export const COUNTDOWN_MINUTE_OPTIONS = [1, 2, 3, 5, 10, 15, 20, 30]
export const DEFAULT_COUNTDOWN_MINUTES = 15
export const PENALTY_OPTIONS = Array.from({ length: 10 }, (_, i) => i + 1)
export const DEFAULT_PENALTY = 3

export function countdownStatusLabel(c: Countdown, t: T): { text: string; className: string } {
  if (c.penaltyApplied) {
    const coins = c.appliedPenaltyCoins ?? c.penaltyCoins
    const why = (['enforced', 'cheat', 'admitted'] as const).find(s => s === c.penaltySource) ?? 'timeout'
    return { text: t(`superHeroes.status.${why}`, { coins }), className: 'bg-red-50 text-red-700' }
  }
  if (c.cancelled) return { text: t('superHeroes.status.cancelled'), className: 'bg-gray-100 text-gray-700' }
  if (c.superseded) return { text: t('superHeroes.status.superseded'), className: 'bg-gray-100 text-gray-700' }
  if (c.acknowledged) {
    return {
      text: t(`superHeroes.status.${c.mode === 'stop' ? 'saidStopped' : c.mode === 'listen' ? 'tasksDone' : 'acknowledged'}`),
      className: 'bg-green-50 text-green-700',
    }
  }
  return { text: t('superHeroes.status.running'), className: 'bg-amber-100 text-amber-900' }
}

const MODE_ICON = { stop: '✋', listen: '👂' } as const

// What a parent types is a few words; the backend cuts at the same length (ADR-0067).
export const MAX_TYPED_LENGTH = 100

export const isRunning = (c: Countdown) => !c.acknowledged && !c.penaltyApplied && !c.cancelled && !c.superseded

// Which children get a 🦸 in their kiosk header. A child switched off here has no 🦸 and can't
// be targeted from the kiosk (and the backend refuses a kiosk request for them); this page can
// still start one.
function SuperHeroChildrenEditor({ children, onToggle }: {
  children: ChildSummary[]
  onToggle: (childId: string, enabled: boolean) => void
}) {
  const t = useT()
  return (
    <div className="card flex flex-col divide-y divide-gray-200 !py-1">
      {children.map(c => (
        <label key={c.id} className="flex items-center gap-3 min-h-[3.25rem] cursor-pointer">
          <span className="flex-1 text-sm font-semibold" style={{ color: c.color }}>{c.name}</span>
          {!c.superHeroEnabled && <span className="text-xs text-gray-600">{t('superHeroes.disabled')}</span>}
          <input type="checkbox" checked={c.superHeroEnabled} onChange={e => onToggle(c.id, e.target.checked)} />
        </label>
      ))}
    </div>
  )
}

// Which picture each child's superheroes show on the kiosk — or none at all
// (text-only banner), e.g. for an older child who finds the pictures babyish.
const SUPER_HERO_IMAGE_CHOICES: Record<keyof SuperHeroImages, { id: string; file: string; name: 'stop' | 'listen' | 'elephant' }[]> = {
  stop: [{ id: 'super-stop', file: '/super-heroes/super-stop.jpg', name: 'stop' }],
  listen: [
    { id: 'super-listen', file: '/super-heroes/super-listen.jpg', name: 'listen' },
    { id: 'super-elephant', file: '/super-heroes/super-elephant.png', name: 'elephant' },
  ],
}

function SuperHeroImagesEditor({ children, onSet }: {
  children: ChildSummary[]
  onSet: (childId: string, mode: keyof SuperHeroImages, image: string, previous: string) => void
}) {
  const t = useT()
  const tile = (active: boolean) =>
    `flex flex-col items-center justify-center gap-1 h-28 p-1.5 rounded-xl border-2 text-xs leading-4 ${
      active ? 'border-indigo-600 bg-indigo-50 font-semibold text-indigo-900' : 'border-gray-200 text-gray-700'
    }`
  return (
    <div className="flex flex-col gap-3">
      {children.map(c => (
        <div key={c.id} className="card flex flex-col gap-3">
          <h3 className="text-base font-bold" style={{ color: c.color }}>{c.name}</h3>
          {(Object.keys(SUPER_HERO_IMAGE_CHOICES) as (keyof SuperHeroImages)[]).map(mode => {
            const current = c.superHeroImages[mode]
            return (
              <div key={mode} className="flex flex-col gap-1.5">
                <span className="text-sm text-gray-700">{MODE_ICON[mode]} {t(`superHeroes.${mode}`)}</span>
                <div className="grid grid-cols-3 gap-2">
                  {SUPER_HERO_IMAGE_CHOICES[mode].map(img => (
                    <button
                      key={img.id} type="button" aria-pressed={current === img.id}
                      onClick={() => current !== img.id && onSet(c.id, mode, img.id, current)}
                      className={tile(current === img.id)}
                    >
                      <img src={img.file} alt="" className="max-h-16 max-w-full object-contain" />
                      {t(`superHeroes.${img.name}`)}
                    </button>
                  ))}
                  <button
                    type="button" aria-pressed={current === 'none'}
                    onClick={() => current !== 'none' && onSet(c.id, mode, 'none', current)}
                    className={tile(current === 'none')}
                  >
                    <span aria-hidden="true" className="h-16 grid place-items-center text-2xl font-black text-gray-500">Aa</span>
                    {t('superHeroes.textOnly')}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      ))}
    </div>
  )
}

function StopOptionsEditor({ children, options, onAdd, onDelete }: {
  children: ChildSummary[]
  options: SuperStopOption[]
  onAdd: (childId: string, label: string) => void
  onDelete: (id: number) => void
}) {
  const t = useT()
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const add = (childId: string) => {
    const label = (drafts[childId] ?? '').trim()
    if (!label) return
    onAdd(childId, label)
    setDrafts(d => ({ ...d, [childId]: '' }))
  }
  return (
    <div className="flex flex-col gap-3">
      {children.map(child => (
        <div key={child.id} className="card flex flex-col gap-2">
          <h3 className="text-base font-bold" style={{ color: child.color }}>{child.name}</h3>
          <ul className="flex flex-col divide-y divide-gray-200">
            {options.filter(o => o.childId === child.id).map(o => (
              <li key={o.id} className="flex items-center gap-2">
                <span className="flex-1 min-w-0 text-sm">{o.label}</span>
                <button
                  onClick={() => onDelete(o.id)} aria-label={`${t('common.remove')} — ${o.label}`}
                  className="w-11 text-gray-600 hover:text-red-700"
                >✕</button>
              </li>
            ))}
          </ul>
          <div className="flex gap-2">
            <input
              type="text" className="field flex-1" maxLength={MAX_TYPED_LENGTH}
              placeholder={t('superHeroes.optionPlaceholder')} aria-label={t('superHeroes.optionPlaceholder')}
              value={drafts[child.id] ?? ''}
              onChange={e => setDrafts(d => ({ ...d, [child.id]: e.target.value }))}
              onKeyDown={e => e.key === 'Enter' && add(child.id)}
            />
            <button onClick={() => add(child.id)} className="btn btn-main shrink-0">{t('common.add')}</button>
          </div>
        </div>
      ))}
    </div>
  )
}

function CountdownCard({ c, children, onCancel, onEnforce, onUpdate, remove, dated }: {
  c: Countdown
  children: ChildSummary[]
  onCancel: (id: number) => void
  onEnforce: (id: number, cheat: boolean) => void
  onUpdate: (id: number, changes: { minutes?: number; penaltyCoins?: number }) => void
  // The entry's own bin.
  remove?: ReactNode
  // Show the day too: in the history, « 15:20 » alone says nothing.
  dated?: boolean
}) {
  const t = useT()
  const locale = useLocale()
  const icon = useRewardUnitIcon()
  const child = children.find(x => x.id === c.childId)
  const status = countdownStatusLabel(c, t)
  const running = isRunning(c)
  const canEnforce = !c.penaltyApplied && !c.cancelled && !c.superseded
  const currentMinutes = Math.round(c.durationSeconds / 60)
  const minuteChoices = [...new Set([...COUNTDOWN_MINUTE_OPTIONS, currentMinutes])].sort((a, b) => a - b)
  const penaltyChoices = [...new Set([...PENALTY_OPTIONS, c.penaltyCoins])].sort((a, b) => a - b)
  const steps = [...c.listenTasks.map(l => ({ label: l.summary, done: l.done })), ...c.extraTasks]
  // A Super j'écoute's title only repeats its tasks: with the list just under it, its name is enough.
  const title = c.mode === 'listen' && steps.length > 0 ? t('superHeroes.listen') : c.label
  const when = new Date(c.startedAt).toLocaleString(locale, {
    ...(dated && { weekday: 'short', day: 'numeric', month: 'short' }), hour: '2-digit', minute: '2-digit',
  })

  return (
    <div className="card flex flex-col gap-2">
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0">
          <p className="text-xs text-gray-600">
            <span className="font-bold" style={{ color: c.pool ? '#7e22ce' : child?.color }}>
              {c.pool ? `👨‍👩‍👧‍👦 ${children.filter(x => x.coinPool).map(x => x.name).join(' + ') || t('common.familyPot')}` : child?.name ?? c.childId}
            </span>
            {' · '}{when}{c.source === 'kiosk' && ` · ${t('superHeroes.fromKiosk')}`}
          </p>
          <p className="text-sm font-semibold">{c.mode && <span aria-label={t(`superHeroes.${c.mode}`)}>{MODE_ICON[c.mode]} </span>}{title}</p>
          {!running && <p className="text-xs text-gray-600">{currentMinutes} min · −{c.penaltyCoins} {icon}</p>}
        </div>
        {remove}
      </div>

      {steps.length > 0 && (
        <ul className="flex flex-col gap-0.5 text-sm">
          {steps.map((item, i) => <li key={i} className={item.done ? 'text-green-800' : ''}>{item.done ? '✅' : '⬜'} {item.label}</li>)}
        </ul>
      )}
      <span className={`chip self-start ${status.className}`}>{status.text}</span>

      {running && (
        <>
          <div className="grid grid-cols-2 gap-2">
            <Field label={t('superHeroes.duration')}>
              <select className="field" value={currentMinutes} onChange={e => onUpdate(c.id, { minutes: Number(e.target.value) })}>
                {minuteChoices.map(m => <option key={m} value={m}>{m} min</option>)}
              </select>
            </Field>
            <Field label={t('superHeroes.penalty')}>
              <select className="field" value={c.penaltyCoins} onChange={e => onUpdate(c.id, { penaltyCoins: Number(e.target.value) })}>
                {penaltyChoices.map(p => <option key={p} value={p}>−{p} {icon}</option>)}
              </select>
            </Field>
          </div>
          <button onClick={() => onCancel(c.id)} className="btn btn-soft">✕ {t('superHeroes.callOff')}</button>
        </>
      )}
      {canEnforce && (
        <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-2">
          <button onClick={() => onEnforce(c.id, false)} className="btn btn-softbad">
            ⚡ {t('superHeroes.enforce', { coins: c.penaltyCoins })}
          </button>
          {c.mode && (
            <button onClick={() => onEnforce(c.id, true)} className="btn btn-bad">
              🚨 {t('superHeroes.cheat', { coins: c.penaltyCoins * 2 })}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

// What a parent asks for: something to stop, or things to do before the end.
export type NewMission = {
  mode: 'stop' | 'listen'; label: string; minutes: number; penaltyCoins: number
  tasks: Task[]; extras: string[]
}

// Starts a superhero, as the kiosk's 🦸 does.
function StartMission({ children, tasks, stopOptions, onStart }: {
  children: ChildSummary[]; tasks: Task[]; stopOptions: SuperStopOption[]
  onStart: (target: string, mission: NewMission) => Promise<void>
}) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const pooled = children.filter(c => c.coinPool)
  const together = pooled.map(c => c.name).join(' + ')
  // Every child, whoever holds the coins. Several who share a pot can also get one mission for all.
  const targets = [
    ...children.map(c => ({ value: c.id, label: c.name, colour: c.color })),
    ...(pooled.length > 1 ? [{ value: POOL_TARGET, label: `👨‍👩‍👧‍👦 ${t('superHeroes.together', { names: together })}`, colour: '#7e22ce' }] : []),
  ]
  const [mode, setMode] = useState<'stop' | 'listen'>('stop')
  const [chosen, setChosen] = useState('')
  // The children arrive after the first render.
  const target = targets.some(x => x.value === chosen) ? chosen : targets[0]?.value ?? ''
  const [label, setLabel] = useState('')
  const [picked, setPicked] = useState<string[]>([])
  const [extras, setExtras] = useState<string[]>([])
  const [draft, setDraft] = useState('')
  const [minutes, setMinutes] = useState(DEFAULT_COUNTDOWN_MINUTES)
  const [penaltyCoins, setPenaltyCoins] = useState(DEFAULT_PENALTY)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [started, setStarted] = useState(false)

  const targetChildIds = target === POOL_TARGET ? pooled.map(c => c.id) : [target]
  // A mission nobody sees would only end by taking coins.
  const unseen = !!target && !children.some(c => targetChildIds.includes(c.id) && c.onMainScreen)
  const suggestions = [...new Set(stopOptions.filter(o => targetChildIds.includes(o.childId)).map(o => o.label))]
  const pending = tasks.filter(task => targetChildIds.includes(task.childId) && !task.completed)

  const chooseTarget = (value: string) => { setChosen(value); setPicked([]) }
  const addExtra = () => {
    if (!draft.trim()) return
    setExtras([...extras, draft.trim()])
    setDraft('')
  }

  const submit = () => {
    // What is typed but not added yet counts too.
    const allExtras = draft.trim() ? [...extras, draft.trim()] : extras
    const chosenTasks = pending.filter(task => picked.includes(task.id))
    setStarted(false)
    if (!target) { setError(t('common.chooseTarget')); return }
    if (mode === 'stop' && !label.trim()) { setError(t('superHeroes.whatMissing')); return }
    if (mode === 'listen' && chosenTasks.length + allExtras.length === 0) { setError(t('superHeroes.tasksMissing')); return }
    setError('')
    setSending(true)
    onStart(target, {
      mode, minutes, penaltyCoins, label: mode === 'stop' ? label.trim() : '',
      tasks: mode === 'listen' ? chosenTasks : [], extras: mode === 'listen' ? allExtras : [],
    })
      .then(() => {
        setLabel(''); setPicked([]); setExtras([]); setDraft(''); setStarted(true)
        window.setTimeout(() => setStarted(false), 4000)
      })
      .catch(() => setError(t('common.failed')))
      .finally(() => setSending(false))
  }

  return (
    <Section icon="🚀" title={t('superHeroes.startTitle')}>
      <div className="card flex flex-col gap-3">
        <Choice
          options={[{ value: 'stop', label: `✋ ${t('superHeroes.stop')}` }, { value: 'listen', label: `👂 ${t('superHeroes.listen')}` }]}
          value={mode} onChange={value => { setMode(value as 'stop' | 'listen'); setError('') }} label={t('superHeroes.startTitle')}
        />
        <p className="text-sm text-gray-700">{t(mode === 'stop' ? 'superHeroes.stopHint' : 'superHeroes.listenHint')}</p>
        <div className="flex flex-col gap-1.5">
          <p className="text-xs font-semibold text-gray-600">{t('common.who')}</p>
          <Choice options={targets} value={target} onChange={chooseTarget} label={t('common.who')} />
          {target === POOL_TARGET && <p className="text-xs text-gray-600">{t('superHeroes.togetherHint')}</p>}
          {pooled.length > 1 && (target === POOL_TARGET || pooled.some(c => c.id === target)) && (
            <p className="text-xs text-gray-600">{icon} {t('superHeroes.potPays', { names: together })}</p>
          )}
        </div>
        {mode === 'stop' ? (
          <>
            <Field label={t('superHeroes.what')}>
              <input
                type="text" className="field" maxLength={MAX_TYPED_LENGTH}
                placeholder={t('superHeroes.optionPlaceholder')}
                value={label} onChange={e => setLabel(e.target.value)} onKeyDown={e => e.key === 'Enter' && submit()}
              />
            </Field>
            {suggestions.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {suggestions.map(s => <button key={s} type="button" onClick={() => setLabel(s)} className="btn btn-soft !px-3">{s}</button>)}
              </div>
            )}
          </>
        ) : (
          <>
            <div role="group" aria-label={t('superHeroes.whichTasks')} className="flex flex-col">
              <p className="text-sm text-gray-700">{t(pending.length > 0 ? 'superHeroes.whichTasks' : 'superHeroes.noPending')}</p>
              {pending.map(task => (
                <label key={task.id} className="flex items-center gap-3 min-h-[2.75rem] cursor-pointer">
                  <input
                    type="checkbox" checked={picked.includes(task.id)}
                    onChange={e => setPicked(e.target.checked ? [...picked, task.id] : picked.filter(id => id !== task.id))}
                  />
                  <span className="flex-1 min-w-0 text-sm">
                    {task.title}
                    {targetChildIds.length > 1 && <span className="text-gray-600"> · {children.find(c => c.id === task.childId)?.name}</span>}
                  </span>
                </label>
              ))}
              {extras.map((extra, i) => (
                <p key={i} className="flex items-center gap-3 min-h-[2.75rem] text-sm">
                  <span aria-hidden="true">✅</span><span className="flex-1 min-w-0">{extra}</span>
                  <button type="button" onClick={() => setExtras(extras.filter((_, j) => j !== i))} aria-label={`${t('common.remove')} — ${extra}`} className="w-11 min-h-[2.75rem] text-gray-600">✕</button>
                </p>
              ))}
            </div>
            <Field label={t('superHeroes.extraTask')}>
              <div className="flex gap-2">
                <input
                  type="text" className="field flex-1 min-w-0" maxLength={MAX_TYPED_LENGTH}
                  value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={e => e.key === 'Enter' && addExtra()}
                />
                <button type="button" onClick={addExtra} disabled={!draft.trim()} className="btn btn-soft shrink-0">{t('common.add')}</button>
              </div>
            </Field>
          </>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Field label={t('superHeroes.duration')}>
            <select className="field" value={minutes} onChange={e => setMinutes(Number(e.target.value))}>
              {COUNTDOWN_MINUTE_OPTIONS.map(m => <option key={m} value={m}>{m} min</option>)}
            </select>
          </Field>
          <Field label={t('superHeroes.penalty')}>
            <select className="field" value={penaltyCoins} onChange={e => setPenaltyCoins(Number(e.target.value))}>
              {PENALTY_OPTIONS.map(p => <option key={p} value={p}>−{p} {icon}</option>)}
            </select>
          </Field>
        </div>
        {unseen && (
          <Note>
            {t('superHeroes.unseen')}{' '}
            <a href="#system/children" className="font-semibold underline">{t('superHeroes.unseenLink')} ›</a>
          </Note>
        )}
        {error && <Note>{error}</Note>}
        {started && <Note ok>{t('superHeroes.started')}</Note>}
        <button onClick={submit} disabled={sending || unseen} className="btn btn-main">▶ {t('superHeroes.start')}</button>
      </div>
    </Section>
  )
}

export function SuperHeroesPage({
  children, tasks, countdowns, stopOptions, onStart, onCancel, onEnforce, onUpdate, onAddOption, onDeleteOption,
  onToggleSuperHero, onSetSuperHeroImage, onDelete,
}: {
  children: ChildSummary[]
  tasks: Task[]
  countdowns: Countdown[]
  stopOptions: SuperStopOption[]
  onStart: (target: string, mission: NewMission) => Promise<void>
  onCancel: (id: number) => void | Promise<unknown>
  onEnforce: (id: number, cheat: boolean) => void | Promise<unknown>
  onUpdate: (id: number, changes: { minutes?: number; penaltyCoins?: number }) => void | Promise<unknown>
  // Off the list for good; one still running is called off first.
  onDelete: (id: number) => void
  onAddOption: (childId: string, label: string) => void
  onDeleteOption: (id: number) => void
  onToggleSuperHero: (childId: string, enabled: boolean) => void
  onSetSuperHeroImage: (childId: string, mode: keyof SuperHeroImages, image: string, previous: string) => void
}) {
  const t = useT()

  const sorted = [...countdowns].sort((a, b) => b.id - a.id)
  // The folded history reloads after a change made here, and when a countdown leaves (or
  // joins) today's list (ADR-0053). Not on every poll.
  const [historyVersion, setHistoryVersion] = useState(0)
  const historyKey = `${historyVersion}|${sorted.map(c => c.id).join(',')}`
  const then = (result: void | Promise<unknown>) => Promise.resolve(result).then(() => setHistoryVersion(v => v + 1))
  const actions = {
    children,
    onCancel: (id: number) => then(onCancel(id)),
    onEnforce: (id: number, cheat: boolean) => then(onEnforce(id, cheat)),
    onUpdate: (id: number, changes: { minutes?: number; penaltyCoins?: number }) => then(onUpdate(id, changes)),
  }

  const heroesHelp = (
    <>
      {t('superHeroes.help')}
      <span className="block mt-3 font-bold">💡 {t('superHeroes.storyTitle')}</span>
      <span className="block mt-1">{t('superHeroes.story')}</span>
    </>
  )

  return (
    <>
      <Section icon="🦸" title={t('superHeroes.todayTitle')} help={heroesHelp} count={sorted.filter(isRunning).length}>
        {sorted.length === 0
          ? <p className="text-sm text-white/80">{t('superHeroes.noneToday')}</p>
          : (
            <div className="flex flex-col gap-2">
              {sorted.map(c => (
                <CountdownCard
                  key={c.id} c={c} {...actions}
                  remove={<DeleteButton onDelete={() => onDelete(c.id)} question={isRunning(c) ? t('history.stopAndDelete') : undefined} />}
                />
              ))}
            </div>
          )}

        {/* Finished before today: folded, 10 then 100 at a time (ADR-0053) */}
        <HistoryList<Countdown>
          fetchPage={fetchCountdownHistory} getId={c => c.id}
          renderItem={(c, remove) => <CountdownCard c={c} {...actions} remove={remove} dated />}
          deleteOne={c => sendDelete(`/countdowns/${c.id}`)}
          deleteAll={() => sendDelete('/countdowns/history')}
          reloadKey={historyKey}
        />
      </Section>

      <StartMission children={children} tasks={tasks} stopOptions={stopOptions} onStart={onStart} />

      {/* Set once, rarely changed: one closed block */}
      <Section fold="heroes.settings" icon="⚙️" title={t('superHeroes.settingsTitle')}>
        <div className="flex flex-col gap-2 pb-2">
          <Fold title={`📝 ${t('superHeroes.optionsTitle')}`}>
            <p className="mb-3 text-sm text-white/90">{t('superHeroes.optionsHelp')}</p>
            <StopOptionsEditor children={children} options={stopOptions} onAdd={onAddOption} onDelete={onDeleteOption} />
          </Fold>
          <Fold title={`📺 ${t('superHeroes.whoTitle')}`}>
            <SuperHeroChildrenEditor children={children} onToggle={onToggleSuperHero} />
          </Fold>
          <Fold title={`🖼️ ${t('superHeroes.imagesTitle')}`}>
            <p className="mb-3 text-sm text-white/90">{t('superHeroes.imagesHelp')}</p>
            <SuperHeroImagesEditor children={children} onSet={onSetSuperHeroImage} />
          </Fold>
        </div>
      </Section>
    </>
  )
}
