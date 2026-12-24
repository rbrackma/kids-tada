import { type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useT } from './i18n'
import { OWN_SCREEN } from './ownScreen'

// ─── Super stop & Super j'écoute (superhero countdowns, ADR-0047) ──────────
//
// A parent taps the 🦸 in a child's header, picks the penalty, the time
// limit and the mindset, then starts it — all clicks, a free text only when
// the proposed choices aren't enough. A child could tap the button too, but
// all it can do is start a challenge, never anything in its own favour.
//
// - Super stop: the countdown can't be stopped. When it runs out the child
//   answers « did you really stop the whole time? » — a lie caught later by a
//   parent costs double, and the banner says so from the start.
// - Super j'écoute: the chosen tasks must be ticked before the end; it
//   succeeds on its own as soon as they all are.
//
// The backend is the clock and applies every penalty itself (see
// backend/app/services/countdowns.py); this only displays and reports taps.
// Several can run at once — each gets its own banner.

export type CountdownMode = 'stop' | 'listen'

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
  mode: CountdownMode | null
  listenTasks: { childId: string; taskId: string; summary: string; listLabel: string; done: boolean }[]
  extraTasks: { label: string; done: boolean }[]
  appliedPenaltyCoins: number | null
  tasksElsewhere?: number // still to do by children who aren't on this screen
}

type BackendCountdown = {
  id: number; child_id: string | null; pool: boolean; label: string
  duration_seconds: number; grace_seconds: number; penalty_coins: number; started_at: string
  acknowledged: boolean; penalty_applied: boolean; penalty_source: string | null; cancelled: boolean
  mode?: CountdownMode | null
  listen_tasks?: { child_id: string; task_id: string; summary: string; list_label?: string; done: boolean }[]
  extra_tasks?: { label: string; done: boolean }[]
  applied_penalty_coins?: number | null
  tasks_elsewhere?: number
}

function fromBackendCountdown(c: BackendCountdown): Countdown {
  return {
    id: c.id, childId: c.child_id, pool: c.pool, label: c.label,
    durationSeconds: c.duration_seconds, graceSeconds: c.grace_seconds, penaltyCoins: c.penalty_coins,
    startedAt: c.started_at, acknowledged: c.acknowledged, penaltyApplied: c.penalty_applied,
    penaltySource: c.penalty_source, cancelled: c.cancelled, mode: c.mode ?? null,
    listenTasks: (c.listen_tasks ?? []).map(t => ({ childId: t.child_id, taskId: t.task_id, summary: t.summary, listLabel: t.list_label ?? '', done: t.done })),
    extraTasks: c.extra_tasks ?? [],
    appliedPenaltyCoins: c.applied_penalty_coins ?? null,
    tasksElsewhere: c.tasks_elsewhere ?? 0,
  }
}

export async function fetchCountdownsForChild(api: string, childId: string): Promise<Countdown[]> {
  const res = await fetch(`${api}/children/${childId}/countdowns`)
  if (!res.ok) throw new Error(`GET countdowns failed: ${res.status}`)
  const data: BackendCountdown[] = await res.json()
  return data.map(fromBackendCountdown)
}

export function countdownFromActionResponse(data: { countdown: BackendCountdown }): Countdown {
  return fromBackendCountdown(data.countdown)
}

// ─── Which picture each child's superheroes show (ADR-0047 addendum) ──────
//
// Admin picks one per child and mode, or "none" for a text-only banner; it
// comes in on /config as `super_hero_images`. Ids must match the backend's
// SUPER_HERO_IMAGES (backend/app/services/countdowns.py).

export type SuperHeroImages = { stop: string; listen: string }
export const DEFAULT_SUPER_HERO_IMAGES: SuperHeroImages = { stop: 'super-stop', listen: 'super-listen' }
const NO_IMAGE = 'none'
// Under the site's base path: `/` on a kiosk, `/kids-tada/` in the public demo (ADR-0058).
const IMAGE_FILES: Record<string, string> = {
  'super-stop': `${import.meta.env.BASE_URL}super-stop.svg`,
  'super-listen': `${import.meta.env.BASE_URL}super-listen.svg`,
  'super-elephant': `${import.meta.env.BASE_URL}super-elephant.svg`,
}

// Tolerates a config cached before this field existed (or a partial one).
export function normalizeSuperHeroImages(raw: unknown): SuperHeroImages {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Partial<Record<string, unknown>>
  return {
    stop: typeof r.stop === 'string' ? r.stop : DEFAULT_SUPER_HERO_IMAGES.stop,
    listen: typeof r.listen === 'string' ? r.listen : DEFAULT_SUPER_HERO_IMAGES.listen,
  }
}

// The picture for `mode` given the targeted children's choices, or null for
// text only. A pool-wide countdown shows a picture as soon as one pooled child
// has one (the first such choice); text only when they all chose none. An id
// this kiosk doesn't know yet (newer backend) falls back to the mode default.
export function superHeroImageUrl(mode: CountdownMode, choices: (SuperHeroImages | undefined)[]): string | null {
  const ids = choices.map(c => normalizeSuperHeroImages(c)[mode])
  const id = ids.length === 0 ? DEFAULT_SUPER_HERO_IMAGES[mode] : ids.find(i => i !== NO_IMAGE)
  if (id === undefined) return null
  return IMAGE_FILES[id] ?? IMAGE_FILES[DEFAULT_SUPER_HERO_IMAGES[mode]]
}

const MODE_EMOJI: Record<CountdownMode, string> = { stop: '✋', listen: '👂' }
const CHEAT_MULTIPLIER = 2 // must match backend/app/services/countdowns.py CHEAT_MULTIPLIER
const MINUTE_OPTIONS = [1, 2, 3, 5, 10, 15, 20, 30]
const DEFAULT_MINUTES = 15
const PENALTY_OPTIONS = Array.from({ length: 10 }, (_, i) => i + 1)
const DEFAULT_PENALTY = 3
const URGENT_SECONDS = 60

function formatMMSS(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

function useNow(): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1_000)
    return () => clearInterval(id)
  }, [])
  return now
}

// Text that grows to fill its box's width on one line (between minPx and
// maxPx) — the Super stop « Arrête : … » must be readable from across the room.
function FitText({ text, minPx = 24, maxPx = 160, className = '' }: {
  text: string
  minPx?: number
  maxPx?: number
  className?: string
}) {
  const boxRef = useRef<HTMLDivElement>(null)
  const textRef = useRef<HTMLSpanElement>(null)
  const [size, setSize] = useState(minPx)

  useLayoutEffect(() => {
    const box = boxRef.current
    const span = textRef.current
    if (!box || !span) return
    const fit = () => {
      const REF = 100
      span.style.fontSize = `${REF}px`
      const natural = span.scrollWidth
      const available = box.clientWidth
      const next = natural > 0 ? Math.floor(REF * available / natural * 0.97) : minPx
      const clamped = Math.max(minPx, Math.min(maxPx, next))
      span.style.fontSize = `${clamped}px`
      setSize(clamped)
    }
    fit()
    // ResizeObserver arrived in iOS 13.4; older iPads refit on window resize instead.
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', fit)
      return () => window.removeEventListener('resize', fit)
    }
    const ro = new ResizeObserver(fit)
    ro.observe(box)
    return () => ro.disconnect()
  }, [text, minPx, maxPx])

  return (
    <div ref={boxRef} className="w-full min-w-0 overflow-hidden">
      <span
        ref={textRef}
        className={`block whitespace-nowrap leading-tight ${className}`}
        style={{ fontSize: `${size}px` }}
      >
        {text}
      </span>
    </div>
  )
}

// ─── Banner (one per running superhero countdown) ──────────────────────────

export function SuperHeroBanner({ countdown, childLabel, childNames, icon, image = null, onAcknowledge, onAdmit, onTickExtra }: {
  countdown: Countdown
  childLabel: string
  childNames: Record<string, string>
  icon: string
  image?: string | null // null = text only (Admin's choice for this child)
  onAcknowledge: () => void
  onAdmit: () => void
  onTickExtra: (index: number) => void
}) {
  const now = useNow()
  const t = useT()
  const [busy, setBusy] = useState(false)
  const isStop = countdown.mode === 'stop'
  const penalty = countdown.penaltyCoins
  const cheatPenalty = penalty * CHEAT_MULTIPLIER
  const title = isStop ? t('kiosk.superHero.titleStop') : t('kiosk.superHero.titleListen')

  const elapsed = (now - new Date(countdown.startedAt).getTime()) / 1000
  const mainRemaining = countdown.durationSeconds - elapsed
  const timeUp = mainRemaining <= 0
  const answerRemaining = countdown.graceSeconds + mainRemaining
  const resolved = countdown.acknowledged || countdown.penaltyApplied || countdown.cancelled

  // Re-enable the buttons once the server's answer arrives with the next poll.
  useEffect(() => { setBusy(false) }, [countdown.acknowledged, countdown.penaltyApplied, countdown.extraTasks])

  if (resolved) {
    if (countdown.cancelled) return null
    const lost = countdown.appliedPenaltyCoins ?? penalty
    const params = { child: childLabel, lost, icon, cheat: cheatPenalty }
    const source = countdown.penaltySource
    const outcome = countdown.acknowledged
      ? {
          className: 'bg-green-600',
          text: isStop ? t('kiosk.superHero.wonStop', params) : t('kiosk.superHero.wonListen', params),
        }
      : {
          className: 'bg-red-700',
          text: source === 'admitted' || source === 'cheat' || source === 'enforced'
            ? t(`kiosk.superHero.${source}`, params)
            : isStop ? t('kiosk.superHero.noAnswer', params) : t('kiosk.superHero.timeUp', params),
        }
    return (
      <div className={`flex items-center justify-center gap-3 px-4 py-3 text-center text-white font-bold ${outcome.className}`}>
        {image && <img src={image} alt="" className="h-12 w-12 object-cover rounded-full bg-white" />}
        <span>{outcome.text}</span>
      </div>
    )
  }

  const bg = timeUp
    ? 'countdown-flash'
    : mainRemaining <= URGENT_SECONDS ? 'bg-orange-600/90' : isStop ? 'bg-red-900/80' : 'bg-teal-900/80'

  const press = (fn: () => void) => { setBusy(true); fn() }

  const lists = [
    ...byList(countdown.listenTasks, childNames).map(l => ({
      ...l, tasks: l.tasks.map(t => ({ label: t.summary, done: t.done, extraIndex: null as number | null })),
    })),
    ...(countdown.extraTasks.length > 0 ? [{
      key: 'extra', title: t('kiosk.superHero.extraTitle'),
      tasks: countdown.extraTasks.map((t, i) => ({ label: t.label, done: t.done, extraIndex: i as number | null })),
    }] : []),
  ]

  // Low on purpose: the children's columns need the height (ADR-0047). One row says who, what and how
  // long; the lists follow under it, side by side when they fit.
  return (
    <div className={`flex flex-col gap-1.5 px-4 py-2 text-white transition-colors ${bg}`}>
      <div className="flex items-center gap-4">
        {image && <img src={image} alt={title} className="h-20 w-auto max-w-[6rem] object-contain rounded-2xl bg-white p-1 shrink-0" />}
        {!(isStop && timeUp) && (
          <span className={`shrink-0 font-extrabold tabular-nums leading-none ${mainRemaining <= URGENT_SECONDS ? 'text-7xl' : 'text-6xl'}`}>
            {timeUp ? `-${formatMMSS(-mainRemaining)}` : formatMMSS(mainRemaining)}
          </span>
        )}
        <div className="flex-1 min-w-0 leading-tight">
          <span className="block font-black tracking-wide text-2xl leading-tight">
            {!image && `${MODE_EMOJI[isStop ? 'stop' : 'listen']} `}{title} — {childLabel}
          </span>
          {isStop ? (
            <FitText text={t('kiosk.superHero.stopWhat', { label: countdown.label })} maxPx={56} className="font-black" />
          ) : (
            <>
              <span className="block text-base font-bold leading-tight">{t('kiosk.superHero.tickThese')}</span>
              <span className="block text-sm text-white/85">
                {timeUp ? t('kiosk.superHero.lastChance', { penalty, icon }) : t('kiosk.superHero.ifNotAll', { penalty, icon })}
              </span>
            </>
          )}
        </div>
      </div>

      {!isStop && (
        <div className="flex flex-wrap gap-x-4 gap-y-1.5">
          {lists.map(list => (
            <div key={list.key} className="flex-auto max-w-full flex flex-col gap-1">
              {list.title && <ListTitle className="!py-0.5 bg-black/20 text-white/90">{list.title}</ListTitle>}
              <div className="flex flex-wrap gap-2">
                {list.tasks.map((t, i) => t.extraIndex !== null && !t.done ? (
                  <button
                    key={i}
                    disabled={busy}
                    onClick={() => press(() => onTickExtra(t.extraIndex as number))}
                    className="px-3 py-1.5 rounded-xl bg-white text-gray-900 text-left font-semibold shadow active:scale-95 transition-all"
                  >
                    ⬜ {t.label}
                  </button>
                ) : (
                  <span
                    key={i}
                    className={`px-3 py-1.5 rounded-xl font-semibold ${t.done ? 'bg-green-500 text-white' : 'bg-white/20 text-white'}`}
                  >
                    {t.done ? '✅' : '⬜'} {t.label}
                  </span>
                ))}
              </div>
            </div>
          ))}
          {!!countdown.tasksElsewhere && (
            <span className="self-end px-3 py-1.5 rounded-xl bg-white/20 font-semibold">👨‍👩‍👧‍👦 {t('kiosk.superHero.elsewhere', { count: countdown.tasksElsewhere })}</span>
          )}
        </div>
      )}

      {isStop && timeUp && (
        <div className="flex flex-col items-center gap-2 text-center">
          <span className="text-xl font-bold">
            {t('kiosk.superHero.reallyStopped', { label: countdown.label })}
          </span>
          <div className="flex flex-wrap justify-center gap-3">
            <button
              disabled={busy}
              onClick={() => press(onAcknowledge)}
              className="px-6 py-3 rounded-2xl bg-white text-green-700 font-black text-lg shadow-lg active:scale-95 transition-all disabled:opacity-60"
            >
              {t('kiosk.superHero.yes')}
            </button>
            <button
              disabled={busy}
              onClick={() => press(onAdmit)}
              className="px-6 py-3 rounded-2xl bg-white/20 text-white font-bold text-lg border-2 border-white active:scale-95 transition-all disabled:opacity-60"
            >
              {t('kiosk.superHero.no', { penalty, icon })}
            </button>
          </div>
          <span className="text-sm text-white/85 tabular-nums">
            {t('kiosk.superHero.answerWithin', { time: formatMMSS(answerRemaining), penalty, icon })}
          </span>
        </div>
      )}

      {isStop && (
        <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm text-center">
          {!timeUp && <span className="text-white/85">{t('kiosk.superHero.holdOn')}</span>}
          <span className="font-bold px-3 py-0.5 rounded-full bg-yellow-300 text-red-800">
            {t('kiosk.superHero.cheatWarning', { cheat: cheatPenalty, icon })}
          </span>
        </div>
      )}
    </div>
  )
}

// ─── Launcher (button + pop-up) ─────────────────────────────────────────────

export type SuperHeroChild = { id: string; name: string; color: string; coinPool: boolean; images?: SuperHeroImages }

type PendingTask = { childId: string; taskId: string; summary: string; listLabel: string }

// Tasks under the name of their list, as in the child's column. With several children, their name too.
function byList<T extends { childId: string; listLabel: string }>(tasks: T[], names: Record<string, string>): { key: string; title: string; tasks: T[] }[] {
  const several = new Set(tasks.map(t => t.childId)).size > 1
  const lists = new Map<string, { key: string; title: string; tasks: T[] }>()
  for (const t of tasks) {
    const key = `${t.childId}/${t.listLabel}`
    if (!lists.has(key)) lists.set(key, { key, title: [several && names[t.childId], t.listLabel].filter(Boolean).join(' · '), tasks: [] })
    lists.get(key)!.tasks.push(t)
  }
  return [...lists.values()]
}

function ListTitle({ className, children }: { className: string; children: ReactNode }) {
  return <div className={`px-2 py-1 rounded-lg text-sm font-semibold text-left ${className}`}>{children}</div>
}

const POOL = '__pool__'

// One 🦸 per child, in that child's header: the dialog opens already aimed at them, so the
// parent doesn't pick "for whom" first. A pooled child's dialog can still widen it to all
// the siblings sharing the cagnotte.
// What is typed here is a few words. Letters and icons count the same; the backend cuts at the
// same length (MAX_TYPED_LENGTH in services/countdowns.py, ADR-0067).
const MAX_TYPED_LENGTH = 100
const shortText = (text: string) => [...text].slice(0, MAX_TYPED_LENGTH).join('')

function TextLength({ text }: { text: string }) {
  const length = [...text].length
  if (length === 0) return null
  return <span className={`text-sm self-end ${length >= MAX_TYPED_LENGTH ? 'font-bold text-red-600' : 'text-gray-500'}`}>{length}/{MAX_TYPED_LENGTH}</span>
}

export function SuperHeroLauncher({ api, child, children, icon, onStarted }: {
  api: string
  child: SuperHeroChild
  children: SuperHeroChild[]
  icon: string
  onStarted: () => void
}) {
  const [open, setOpen] = useState(false)
  const t = useT()
  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="w-10 h-10 md:w-12 md:h-12 shrink-0 flex items-center justify-center text-xl md:text-2xl leading-none rounded-full bg-white/15 hover:bg-white/25 active:scale-95"
        title={t('kiosk.superHero.launcherTitle', { name: child.name })}
        aria-label={t('kiosk.superHero.launcherLabel', { name: child.name })}
      >
        🦸
      </button>
      {open && (
        <SuperHeroDialog
          api={api} child={child} children={children} icon={icon}
          onClose={() => setOpen(false)}
          onStarted={() => { setOpen(false); onStarted() }}
        />
      )}
    </>
  )
}

function SuperHeroDialog({ api, child, children, icon, onClose, onStarted }: {
  api: string
  child: SuperHeroChild
  children: SuperHeroChild[]
  icon: string
  onClose: () => void
  onStarted: () => void
}) {
  // Only a pooled child can be widened to "all the siblings": their coins are shared anyway.
  const canWiden = child.coinPool && children.filter(c => c.coinPool).length > 1
  const t = useT()
  const [target, setTarget] = useState<string>(child.id)
  const [penalty, setPenalty] = useState(DEFAULT_PENALTY)
  const [minutes, setMinutes] = useState(DEFAULT_MINUTES)
  const [mode, setMode] = useState<CountdownMode | null>(null)
  const [stopChoice, setStopChoice] = useState('')
  const [stopFreeText, setStopFreeText] = useState('')
  const [stopOptions, setStopOptions] = useState<{ childId: string; label: string }[]>([])
  const [tasks, setTasks] = useState<PendingTask[] | null>(null)
  const [pickedTaskIds, setPickedTaskIds] = useState<Set<string>>(new Set())
  const [extras, setExtras] = useState<string[]>([])
  const [extraDraft, setExtraDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  // Keyed on the ids' *content*, not the `children` array: the kiosk re-renders
  // every countdown poll (3 s) and may hand a fresh array each time — depending
  // on its identity re-ran the task fetch below, so the Super j'écoute list
  // blinked "Chargement…" ↔ tasks and lost the ticks every few seconds.
  const targetKey = target === POOL ? children.filter(c => c.coinPool).map(c => c.id).join('\n') : target
  const targetChildIds = useMemo(() => targetKey.split('\n').filter(Boolean), [targetKey])

  useEffect(() => {
    fetch(`${api}/super-stop-options`)
      .then(r => r.ok ? r.json() : [])
      .then((data: { child_id: string; label: string }[]) => setStopOptions(data.map(o => ({ childId: o.child_id, label: o.label }))))
      .catch(() => {})
  }, [api])

  // Today's not-yet-ticked tasks of whoever is targeted, for Super j'écoute.
  useEffect(() => {
    if (mode !== 'listen') return
    let cancelled = false
    setTasks(null)
    setPickedTaskIds(new Set())
    Promise.all(targetChildIds.map(id =>
      fetch(`${api}/children/${id}/tasks`)
        .then(r => r.ok ? r.json() : { tasks: [] })
        .then((data: { tasks: { id: string; summary: string; completed: boolean; section_label?: string | null }[] }) =>
          data.tasks.filter(t => !t.completed).map(t => ({ childId: id, taskId: t.id, summary: t.summary, listLabel: t.section_label ?? '' })))
        .catch(() => [] as PendingTask[])
    )).then(lists => { if (!cancelled) setTasks(lists.flat()) })
    return () => { cancelled = true }
  }, [api, mode, targetChildIds])

  const targetImages = targetChildIds.map(id => children.find(c => c.id === id)?.images)
  const stopLabels = [...new Set(stopOptions.filter(o => targetChildIds.includes(o.childId)).map(o => o.label))]
  useEffect(() => { setStopChoice('') }, [target])

  const stopLabel = stopChoice === '__free__' ? stopFreeText.trim() : stopChoice
  const listenCount = pickedTaskIds.size + extras.length
  const ready = mode === 'stop' ? stopLabel !== '' : mode === 'listen' ? listenCount > 0 : false

  const addExtra = () => {
    const v = extraDraft.trim()
    if (!v) return
    setExtras(e => [...e, v])
    setExtraDraft('')
  }

  const toggleTask = (taskId: string) => setPickedTaskIds(prev => {
    const next = new Set(prev)
    if (next.has(taskId)) next.delete(taskId); else next.add(taskId)
    return next
  })

  const start = async () => {
    if (!ready || !mode) return
    setSending(true)
    setError('')
    const isPool = target === POOL
    try {
      const res = await fetch(`${api}/countdowns`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          child_id: isPool ? null : target, pool: isPool,
          label: mode === 'stop' ? stopLabel : '',
          duration_seconds: minutes * 60, penalty_coins: penalty,
          mode, source: 'kiosk',
          listen_tasks: mode === 'listen'
            ? (tasks ?? []).filter(t => pickedTaskIds.has(t.taskId)).map(t => ({ child_id: t.childId, task_id: t.taskId, summary: t.summary, list_label: t.listLabel }))
            : [],
          extra_tasks: mode === 'listen' ? extras : [],
        }),
      })
      if (!res.ok) throw new Error(String(res.status))
      onStarted()
    } catch {
      setError(t('kiosk.superHero.error'))
      setSending(false)
    }
  }

  const chip = (active: boolean) =>
    `px-4 py-2 rounded-2xl font-semibold transition-all active:scale-95 border-2 ${
      active ? 'bg-indigo-600 text-white border-indigo-600 shadow' : 'bg-white text-gray-700 border-gray-200 hover:border-indigo-300'
    }`

  return (
    <div className="fixed inset-0 z-[900] flex items-center justify-center bg-black/70 p-4" onClick={onClose}>
      <div
        className="bg-white text-gray-800 text-base font-normal rounded-3xl shadow-2xl w-full max-w-3xl max-h-[92vh] overflow-y-auto p-6 flex flex-col gap-5"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="text-2xl font-black text-gray-800">
            {t('kiosk.superHero.dialogTitle', { who: target === POOL ? t('kiosk.superHero.allSiblingsLower') : child.name })}
          </h2>
          <button onClick={onClose} className="text-2xl text-gray-400 hover:text-gray-700 px-2" aria-label={t('kiosk.common.close')}>✕</button>
        </div>

        {/* Who: the child whose 🦸 was tapped, or, for a pooled child, all the siblings */}
        {canWiden && (
          <div className="flex flex-col gap-2">
            <span className="text-sm font-bold uppercase tracking-wide text-gray-500">{t('kiosk.superHero.forWhom')}</span>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => setTarget(child.id)} className={chip(target === child.id)}>
                <span style={target === child.id ? {} : { color: child.color }}>{child.name}</span>
                <span className="block text-xs font-normal opacity-75">{t('kiosk.superHero.familyPot')}</span>
              </button>
              {/* A mission for everybody is started where everybody sees it (ADR-0079). */}
              {OWN_SCREEN === null && (
                <button onClick={() => setTarget(POOL)} className={chip(target === POOL)}>
                  {t('kiosk.superHero.allSiblings')}
                  <span className="block text-xs font-normal opacity-75">{t('kiosk.superHero.familyPot')}</span>
                </button>
              )}
            </div>
          </div>
        )}

        {/* Penalty + time limit */}
        <div className="flex flex-wrap gap-6">
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold uppercase tracking-wide text-gray-500">{t('kiosk.superHero.ifNotDone')}</span>
            <select
              value={penalty} onChange={e => setPenalty(Number(e.target.value))}
              className="border-2 rounded-xl px-3 py-2 text-lg font-semibold text-red-600"
            >
              {PENALTY_OPTIONS.map(p => <option key={p} value={p}>−{p} {icon}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold uppercase tracking-wide text-gray-500">{t('kiosk.superHero.maxTime')}</span>
            <select
              value={minutes} onChange={e => setMinutes(Number(e.target.value))}
              className="border-2 rounded-xl px-3 py-2 text-lg font-semibold"
            >
              {MINUTE_OPTIONS.map(m => <option key={m} value={m}>{m} min</option>)}
            </select>
          </label>
        </div>

        {/* Mindset */}
        <div className="flex flex-col gap-2">
          <span className="text-sm font-bold uppercase tracking-wide text-gray-500">{t('kiosk.superHero.which')}</span>
          <div className="grid grid-cols-2 gap-3">
            {([['stop', t('kiosk.superHero.stopName'), t('kiosk.superHero.stopHint')],
               ['listen', t('kiosk.superHero.listenName'), t('kiosk.superHero.listenHint')]] as const).map(([m, name, hint]) => {
              const img = superHeroImageUrl(m, targetImages)
              return (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`flex flex-col items-center gap-2 p-3 rounded-2xl border-4 transition-all active:scale-95 ${
                  mode === m ? 'border-indigo-600 bg-indigo-50 shadow-lg' : 'border-gray-200 hover:border-indigo-300'
                }`}
              >
                {img
                  ? <img src={img} alt={name} className="h-36 object-contain" />
                  : <span className="h-36 flex items-center text-8xl" aria-hidden>{MODE_EMOJI[m]}</span>}
                <span className="text-xl font-black text-gray-800">{name}</span>
                <span className="text-sm text-gray-500">{hint}</span>
              </button>
              )
            })}
          </div>
        </div>

        {mode === 'stop' && (
          <div className="flex flex-col gap-2">
            <span className="text-sm font-bold uppercase tracking-wide text-gray-500">{t('kiosk.superHero.whatToStop')}</span>
            <select
              value={stopChoice} onChange={e => setStopChoice(e.target.value)}
              className="border-2 rounded-xl px-3 py-3 text-lg"
            >
              <option value="">{t('kiosk.superHero.choose')}</option>
              {stopLabels.map(l => <option key={l} value={l}>{l}</option>)}
              <option value="__free__">{t('kiosk.superHero.other')}</option>
            </select>
            {stopChoice === '__free__' && (
              <input
                autoFocus type="text" value={stopFreeText} onChange={e => setStopFreeText(shortText(e.target.value))}
                placeholder={t('kiosk.superHero.otherPlaceholder')}
                className="border-2 rounded-xl px-3 py-3 text-lg"
              />
            )}
            {stopChoice === '__free__' && <TextLength text={stopFreeText} />}
            {stopLabels.length === 0 && (
              <span className="text-xs text-gray-400">{t('kiosk.superHero.tip')}</span>
            )}
          </div>
        )}

        {mode === 'listen' && (
          <div className="flex flex-col gap-2">
            <span className="text-sm font-bold uppercase tracking-wide text-gray-500">{t('kiosk.superHero.whichTasks')}</span>
            {tasks === null ? (
              <span className="text-gray-400">{t('kiosk.superHero.loading')}</span>
            ) : tasks.length === 0 ? (
              <span className="text-gray-400">{t('kiosk.superHero.noTasks')}</span>
            ) : (
              byList(tasks, Object.fromEntries(children.map(c => [c.id, c.name]))).map(list => (
              <div key={list.key} className="flex flex-col gap-2">
                {list.title && <ListTitle className="bg-gray-100 text-gray-700">{list.title}</ListTitle>}
                <div className="flex flex-wrap gap-2">
                {list.tasks.map(t => (
                  <button key={t.taskId} onClick={() => toggleTask(t.taskId)} className={chip(pickedTaskIds.has(t.taskId))}>
                    {pickedTaskIds.has(t.taskId) ? '✅' : '⬜'} {t.summary}
                  </button>
                ))}
                </div>
              </div>
              ))
            )}
            <div className="flex flex-wrap gap-2 items-center">
              {extras.map((e, i) => (
                <span key={i} className="inline-flex items-center gap-1 px-3 py-2 rounded-2xl bg-indigo-600 text-white font-semibold">
                  ✅ {e}
                  <button onClick={() => setExtras(x => x.filter((_, j) => j !== i))} className="ml-1 opacity-75 hover:opacity-100">✕</button>
                </span>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                type="text" value={extraDraft} onChange={e => setExtraDraft(shortText(e.target.value))}
                onKeyDown={e => e.key === 'Enter' && addExtra()}
                placeholder={t('kiosk.superHero.extraPlaceholder')}
                className="flex-1 border-2 rounded-xl px-3 py-2 text-lg"
              />
              <button onClick={addExtra} className="px-4 py-2 rounded-xl bg-gray-100 font-semibold hover:bg-gray-200">{t('kiosk.superHero.add')}</button>
            </div>
            <TextLength text={extraDraft} />
          </div>
        )}

        {error && <p className="text-red-600 font-semibold">{error}</p>}

        <button
          disabled={!ready || sending}
          onClick={start}
          className={`w-full py-4 rounded-2xl text-xl font-black transition-all ${
            ready && !sending
              ? 'bg-gradient-to-r from-red-500 to-yellow-400 text-white shadow-lg active:scale-95'
              : 'bg-gray-100 text-gray-300 cursor-not-allowed'
          }`}
        >
          {sending ? '…' : t('kiosk.superHero.start', { minutes })}
        </button>
      </div>
    </div>
  )
}
