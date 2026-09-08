import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Celebration from './Celebration'

// Derived from the page's own origin, not hardcoded — a LAN client hitting the NAS
// by IP must reach the backend on the NAS too, not its own localhost.
const API = `${window.location.protocol}//${window.location.hostname}:8000`

// ─── Deployment info (which image/version/when — confirms Watchtower deployed) ─
// Written by docker-entrypoint.d/write-version.sh at container start, from the
// version/sha baked in at Docker build time (ADR-0015) — same-origin static file.

type VersionInfo = { version: string; gitSha: string; startedAt: string }

async function fetchVersion(url: string): Promise<VersionInfo | null> {
  try {
    const res = await fetch(url)
    if (!res.ok) return null
    const data = await res.json()
    return { version: data.version, gitSha: data.git_sha, startedAt: data.started_at }
  } catch {
    return null
  }
}

function formatRelativeTime(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000)
  if (minutes < 1) return "à l'instant"
  if (minutes < 60) return `il y a ${minutes} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `il y a ${hours} h`
  return `il y a ${Math.round(hours / 24)} j`
}

function DeploymentBadge({ label, info }: { label: string; info: VersionInfo | null }) {
  if (!info) return <span className="text-white/40">{label} : —</span>
  return (
    <span className="text-white/50">
      {label} : <span className="font-mono text-white/75">v{info.version}</span>
      {' '}<span className="font-mono">({info.gitSha.slice(0, 7)})</span>
      {' '}· déployé {formatRelativeTime(info.startedAt)}
    </span>
  )
}

// ─── Timeline sections ──────────────────────────────────────────────────────
//
// Scheduling now lives on the Google Tasks *list* title ("Childname - HH:MM -
// Freetext", parsed backend-side — see backend/app/utils.py::parse_list_title),
// not on fixed 6-hour bands. Every task in the same list shares that list's time
// and label, so the screen groups tasks into a real chronological timeline
// instead of Matin/Après-midi/Soir/Nuit buckets.
//
// Admin-granted coin bonuses (ADR-0016) carry a real "HH:MM" directly (an hourly
// dropdown in Admin, not a coarse band) — a bonus joins an existing task section
// at the same clock hour if one exists, or gets its own bare-time section if not.

type VisualState = 'active' | 'upcoming' | 'overdue' | 'done'

// ─── Task type ────────────────────────────────────────────────────────────────

type Task = {
  id: string
  summary: string
  completed: boolean
  startIso: string | null       // this task's own time — its own title if it has one, else the list's
  sectionLabel: string | null   // the containing list's freetext label, or null
  sectionTime: string | null    // the containing list's own "HH:MM", or null — which section this task groups into
}

// ─── Backend sync ─────────────────────────────────────────────────────────────

type TasksResponse = {
  tasks: {
    id: string; summary: string; completed: boolean
    start_iso: string | null; section_label: string | null; section_time: string | null
  }[]
  coins: number
  coins_today: number
}

async function fetchTasks(childId: string): Promise<{ tasks: Task[]; coins: number; coinsToday: number }> {
  const res = await fetch(`${API}/children/${childId}/tasks`)
  if (!res.ok) throw new Error(`GET tasks failed: ${res.status}`)
  const data: TasksResponse = await res.json()
  return {
    tasks: data.tasks.map(t => ({
      id: t.id, summary: t.summary, completed: t.completed,
      startIso: t.start_iso, sectionLabel: t.section_label, sectionTime: t.section_time,
    })),
    coins: data.coins,
    coinsToday: data.coins_today,
  }
}

const TASKS_POLL_INTERVAL_MS = 60_000

// A completion/claim tap races the backend more than a plain read does — most
// often when Watchtower restarts the container mid-tap (connection refused, or
// a 502/503 from the brief window while the new process comes up). One retry
// after a short pause absorbs that without the child ever seeing a failure.
// A 409 (already done elsewhere) and any other 4xx (e.g. 403 stale/foreign
// task) are logical rejections, not transient — retrying wouldn't help.
type PostResult<T> = { ok: true; data: T } | { ok: false; status: number | null }

async function postWithRetry<T>(url: string, retries = 1): Promise<PostResult<T>> {
  for (let attempt = 0; ; attempt++) {
    try {
      const res = await fetch(url, { method: 'POST' })
      if (res.ok) return { ok: true, data: await res.json() }
      if (res.status < 500 || attempt >= retries) return { ok: false, status: res.status }
    } catch {
      if (attempt >= retries) return { ok: false, status: null }
    }
    await new Promise(r => setTimeout(r, 700))
  }
}

// ─── Coin bonuses (admin-granted, tap-to-claim) ────────────────────────────────

type Bonus = { id: number; amount: number; timeBand: string; message: string | null; claimed: boolean; revoked: boolean }

type BackendBonus = {
  id: number; amount: number; time_band: string; message: string | null; claimed: boolean; revoked: boolean
}

async function fetchBonuses(childId: string): Promise<Bonus[]> {
  const res = await fetch(`${API}/children/${childId}/bonuses`)
  if (!res.ok) throw new Error(`GET bonuses failed: ${res.status}`)
  const data: BackendBonus[] = await res.json()
  return data.map(b => ({
    id: b.id, amount: b.amount, timeBand: b.time_band, message: b.message,
    claimed: b.claimed, revoked: b.revoked,
  }))
}

function BonusCard({ bonus, onClaim }: { bonus: Bonus; onClaim: (id: number) => void }) {
  // Revoked wins even if it was already claimed first — the child must see it no longer counts,
  // not the normal "claimed" success state.
  if (bonus.revoked) {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/50 border-2 border-dashed border-gray-400">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">🚫</span>
          <span className="flex-1 text-base line-through text-gray-600">
            Bonus annulé{bonus.message ? ` — ${bonus.message}` : ''} (+{bonus.amount} 🪙 ne comptent plus)
          </span>
        </div>
      </div>
    )
  }
  if (bonus.claimed) {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/70 border-2 border-dashed border-yellow-500">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">🎉</span>
          <span className="flex-1 text-base line-through text-gray-700">
            Maman & Papa sont contents{bonus.message ? ` — ${bonus.message}` : ''} (+{bonus.amount} 🪙)
          </span>
        </div>
      </div>
    )
  }
  return (
    <button
      onClick={() => onClaim(bonus.id)}
      className="w-full text-left px-4 py-3 rounded-2xl font-bold transition-all
        bg-gradient-to-r from-yellow-300 via-amber-300 to-yellow-400 text-amber-900
        border-2 border-yellow-500 shadow-lg hover:scale-[1.02] active:scale-95 animate-pulse"
    >
      <div className="flex items-center gap-2">
        <span className="text-2xl shrink-0">⭐</span>
        <span className="flex-1 text-base">
          Bravo, tu as bien fait{bonus.message ? ` — ${bonus.message}` : ''} ! +{bonus.amount} 🪙 — clique ici
        </span>
      </div>
    </button>
  )
}

// ─── Rewards (recompensations) — parent-maintained goal list, read-only here ──
//
// The kiosk only ever displays this list; all editing (add/reorder/retune
// cost/redeem/undo) happens in the Admin app. `affordable` (current balance
// >= coin_cost) and `redeemed` are computed server-side (see backend's
// app/api/rewards.py), so the kiosk just renders what it's given.

const COMMON_BUCKET_ID = 'common' // must match backend/app/services/rewards.py COMMON_BUCKET_ID

type Reward = { id: number; title: string; coinCost: number; position: number; redeemed: boolean; affordable: boolean }

type BackendReward = {
  id: number; child_id: string; title: string; coin_cost: number; position: number
  redeemed: boolean; affordable: boolean; created_at: string
}

async function fetchRewards(ownerId: string): Promise<Reward[]> {
  const path = ownerId === COMMON_BUCKET_ID ? '/rewards/common' : `/children/${ownerId}/rewards`
  const res = await fetch(`${API}${path}`)
  if (!res.ok) throw new Error(`GET rewards failed: ${res.status}`)
  const data: BackendReward[] = await res.json()
  return data
    .map(r => ({
      id: r.id, title: r.title, coinCost: r.coin_cost, position: r.position,
      redeemed: r.redeemed, affordable: r.affordable,
    }))
    .sort((a, b) => a.position - b.position)
}

// Top-of-screen strip: how many coins until the next (first non-redeemed)
// reward, plus the full remaining list as pills — neutral until affordable,
// then green. A redeemed reward is a parent-only concept (greyed out, with
// an undo) — it never reaches the kiosk's own list at all.
function RewardBanner({ rewards, balance }: { rewards: Reward[]; balance: number }) {
  const active = rewards.filter(r => !r.redeemed)
  if (active.length === 0) return null
  const next = active[0]
  const remaining = Math.max(0, next.coinCost - balance)

  return (
    <div className="flex flex-wrap items-center gap-2 px-3 py-1.5 rounded-xl bg-black/25">
      <span className="text-xs font-bold text-white shrink-0">
        {remaining === 0 ? `🎉 « ${next.title} » débloqué !` : `🎯 ${remaining} 🪙 avant « ${next.title} »`}
      </span>
      <div className="flex gap-1 flex-wrap">
        {active.map(r => (
          <span
            key={r.id}
            className={`shrink-0 text-[11px] font-semibold px-2 py-0.5 rounded-full whitespace-nowrap transition-colors ${
              r.affordable ? 'bg-green-500 text-white' : 'bg-white/20 text-white/70'
            }`}
          >
            {r.title} · 🪙{r.coinCost}
          </span>
        ))}
      </div>
    </div>
  )
}

// ─── Task card ────────────────────────────────────────────────────────────────

const STATE_OPACITY: Record<VisualState, string> = {
  active:   'opacity-100',
  upcoming: 'opacity-65',
  overdue:  'opacity-100',
  done:     'opacity-35',
}

function TaskCard({ task, state, accent, onComplete }: {
  task: Task; state: VisualState; accent: string; onComplete: (id: string) => void
}) {
  const timeLabel = task.startIso
    ? new Date(task.startIso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
    : null

  const borderStyle =
    state === 'active'  ? { border: `3px solid ${accent}` } :
    state === 'overdue' ? { border: '3px solid #f59e0b' }   :
    state === 'done'    ? {}                                  :
                          { border: '1px dashed #9ca3af' }

  return (
    <button
      disabled={task.completed}
      onClick={() => !task.completed && onComplete(task.id)}
      className={`w-full text-left px-4 py-3 rounded-2xl font-medium transition-all bg-white/95 text-gray-900
        ${STATE_OPACITY[state]}
        ${task.completed ? 'line-through cursor-default' : ''}
        ${state === 'active' ? 'hover:bg-white active:scale-95 cursor-pointer shadow-md' : ''}
      `}
      style={borderStyle}
    >
      <div className="flex items-center gap-2">
        <span className="text-xl shrink-0">
          {task.completed ? '✅' : state === 'overdue' ? '⚠️' : '⬜'}
        </span>
        <span className="flex-1 text-base">{task.summary}</span>
        {timeLabel && <span className="text-sm font-bold text-orange-700 shrink-0">{timeLabel}</span>}
      </div>
    </button>
  )
}

// ─── Timeline sections ──────────────────────────────────────────────────────
//
// Each section is either a Google Tasks list's (time, freetext label) pair, a
// bonus joining an existing section at the same clock hour (or getting its own
// bare-time section if none exists yet — ADR-0016), or the trailing "Autres"
// catch-all for tasks with no time information at all.

type Section = { key: string; time: string | null; label: string; tasks: Task[]; bonuses: Bonus[] }

// Returns Infinity for anything that isn't a real "HH:MM" — sorts deterministically
// to the end instead of poisoning comparisons with NaN. Needed because a bonus's
// timeBand can still hold a pre-ADR-0016 band word ("matin", "soir", ...) for
// historical records created before the hourly-time change.
function timeToMinutes(hhmm: string): number {
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm)
  if (!match) return Infinity
  return Number(match[1]) * 60 + Number(match[2])
}

function buildSections(tasks: Task[], bonuses: Bonus[]): Section[] {
  const byKey = new Map<string, Section>()
  const byTime = new Map<string, Section>()  // first section at a given time wins the lookup, for bonus-joining

  for (const t of tasks) {
    // Group by the containing LIST's own time (sectionTime) — not this task's own
    // possibly-overridden startIso — so an individually-timed task still lands in
    // its list's section instead of fragmenting into its own. Old-format lists with
    // no declared time (sectionTime null) fall back to the task's own resolved time.
    const time = t.sectionTime ?? (t.startIso ? t.startIso.slice(11, 16) : null)
    const label = time ? (t.sectionLabel ?? '') : 'Autres'
    const key = time ? `${time}|${label}` : 'autres'
    if (!byKey.has(key)) {
      const section: Section = { key, time, label, tasks: [], bonuses: [] }
      byKey.set(key, section)
      if (time && !byTime.has(time)) byTime.set(time, section)
    }
    byKey.get(key)!.tasks.push(t)
  }

  for (const b of bonuses) {
    const time = b.timeBand
    let section = byTime.get(time)
    if (!section) {
      section = { key: `${time}|bonus`, time, label: '', tasks: [], bonuses: [] }
      byKey.set(section.key, section)
      byTime.set(time, section)
    }
    section.bonuses.push(b)
  }

  // Within a section, a task's own resolved time can differ from the section's
  // declared time (e.g. "Se coucher à 19h25" inside a "20:00 · Coucher" list) — sort
  // so it still appears before a 19:30 sibling, even though both share one header.
  // Ties (the common case — most tasks in a list have no individual time override,
  // so Google Tasks' own arbitrary order would otherwise leak through) fall back to
  // alphabetical order by title.
  for (const section of byKey.values()) {
    section.tasks.sort((a, b) => {
      const am = a.startIso ? timeToMinutes(a.startIso.slice(11, 16)) : Infinity
      const bm = b.startIso ? timeToMinutes(b.startIso.slice(11, 16)) : Infinity
      if (am !== bm) return am - bm
      return a.summary.localeCompare(b.summary)
    })
  }

  return [...byKey.values()].sort((a, b) => {
    if (a.time === null) return 1
    if (b.time === null) return -1
    return timeToMinutes(a.time) - timeToMinutes(b.time)
  })
}

// The last section whose time has already arrived is "current"; earlier
// incomplete sections read as overdue, later ones as upcoming. -1 means it's
// still before the day's first scheduled section (e.g. early morning).
function currentSectionIndex(sections: Section[], nowMinutes: number): number {
  let idx = -1
  sections.forEach((s, i) => {
    if (s.time !== null && timeToMinutes(s.time) <= nowMinutes) idx = i
  })
  return idx
}

function sectionVisualState(sectionIndex: number, currentIndex: number): VisualState {
  if (sectionIndex === currentIndex) return 'active'
  if (currentIndex === -1) return 'upcoming'
  return sectionIndex < currentIndex ? 'overdue' : 'upcoming'
}

function taskVisualState(task: Task, secState: VisualState): VisualState {
  return task.completed ? 'done' : secState
}

// ─── Timeline rail ────────────────────────────────────────────────────────────
// A calendar-style vertical axis along the left edge of the scrollable task list:
// a labeled tick per timed section, top-to-bottom in chronological order, plus a
// "now" marker — spans the day's first to last scheduled time, not a fixed 24h
// axis. Non-interactive (the view is already locked to "now" via auto-scroll).

function TimelineRail({ sections, currentIndex, nowMinutes, accent }: {
  sections: Section[]; currentIndex: number; nowMinutes: number; accent: string
}) {
  // Excludes legacy pre-ADR-0016 bonus sections (a bare band word, not "HH:MM") —
  // they'd otherwise poison the rail's min/max span via timeToMinutes' Infinity.
  const timed = sections.filter(s => s.time !== null && /^\d{2}:\d{2}$/.test(s.time))
  if (timed.length < 2) return null

  // Ticks are spaced evenly by index, not by actual clock distance — two events
  // 15 minutes apart would otherwise land close enough to overlap their labels.
  // The "now" marker instead interpolates within whichever pair of ticks it falls
  // between, so it still reflects real progress through that gap.
  const evenPct = (i: number) => (i / (timed.length - 1)) * 100
  const bracketIdx = timed.findIndex(s => timeToMinutes(s.time!) > nowMinutes)
  let nowPct: number
  if (bracketIdx === -1) {
    nowPct = 100
  } else if (bracketIdx === 0) {
    nowPct = 0
  } else {
    const prevM = timeToMinutes(timed[bracketIdx - 1].time!)
    const nextM = timeToMinutes(timed[bracketIdx].time!)
    const frac = Math.min(1, Math.max(0, (nowMinutes - prevM) / Math.max(nextM - prevM, 1)))
    nowPct = evenPct(bracketIdx - 1) + frac * (evenPct(bracketIdx) - evenPct(bracketIdx - 1))
  }

  return (
    <div className="relative w-16 shrink-0 py-3">
      <div className="absolute inset-y-0 right-1.5 w-0.5 bg-white/25" />
      {timed.map((s, i) => {
        const idx = sections.indexOf(s)
        const pct = evenPct(i)
        const allDone = s.tasks.length > 0 && s.tasks.every(t => t.completed)
        const dotState = sectionVisualState(idx, currentIndex)
        const color =
          allDone           ? 'rgba(255,255,255,0.4)' :
          dotState === 'active'   ? accent :
          dotState === 'overdue'  ? '#f59e0b' :
                                     'rgba(255,255,255,0.4)'
        return (
          <div
            key={s.key}
            title={`${s.time} · ${s.label}`}
            className="absolute right-0 flex items-center gap-1 -translate-y-1/2"
            style={{ top: `${pct}%` }}
          >
            <span className="text-[10px] font-semibold text-white/75 tabular-nums">{s.time}</span>
            <div
              className="w-3 h-3 rounded-full border border-white/70 shrink-0"
              style={{ background: color }}
            />
          </div>
        )
      })}
      {/* "now" marker — juts past the dots toward the task list, like a calendar's current-time line */}
      <div
        className="absolute -right-2 w-6 h-0.5 bg-white -translate-y-1/2"
        style={{ top: `${nowPct}%` }}
      />
    </div>
  )
}

// ─── Timeline section ─────────────────────────────────────────────────────────

function TimelineSection({ section, secState, accent, onComplete, onClaimBonus, registerRef }: {
  section: Section; secState: VisualState; accent: string
  onComplete: (id: string) => void; onClaimBonus: (id: number) => void
  registerRef: (key: string, el: HTMLDivElement | null) => void
}) {
  const isCurrent = secState === 'active'
  const headerLabel = section.time
    ? `${section.time}${section.label ? ' · ' + section.label : ''}`
    : section.label

  return (
    <div ref={el => registerRef(section.key, el)} className="flex flex-col gap-2">
      <div className={`flex items-center gap-2 px-2 py-1 rounded-lg text-sm font-semibold
        ${isCurrent ? 'bg-black/45 text-white' : 'bg-black/20 text-white/80'}`}>
        <span>{headerLabel}</span>
        {isCurrent && (
          <span className="ml-1 text-xs bg-white/25 px-2 py-0.5 rounded-full">maintenant</span>
        )}
      </div>
      {section.bonuses.map(b => (
        <BonusCard key={`bonus-${b.id}`} bonus={b} onClaim={onClaimBonus} />
      ))}
      {section.tasks.map(t => (
        <TaskCard
          key={t.id} task={t} state={taskVisualState(t, secState)}
          accent={accent} onComplete={onComplete}
        />
      ))}
    </div>
  )
}

// ─── Child panel ──────────────────────────────────────────────────────────────

function ChildPanel({ childId, name, bg, accent, coinPool, onCoinsChange }: {
  childId: string; name: string; bg: string; accent: string
  coinPool: boolean; onCoinsChange: (childId: string, coins: number, coinsToday: number) => void
}) {
  const [tasks, setTasks] = useState<Task[]>([])
  const [bonuses, setBonuses] = useState<Bonus[]>([])
  const [rewards, setRewards] = useState<Reward[]>([])
  const [coins, setCoins] = useState(0)
  const [coinsToday, setCoinsToday] = useState(0)
  const [nowMinutes, setNowMinutes] = useState(() => {
    const now = new Date()
    return now.getHours() * 60 + now.getMinutes()
  })
  const [celebrating, setCelebrating] = useState(false)
  const [actionError, setActionError] = useState(false)
  const actionErrorTimeout = useRef<number | null>(null)
  const showActionError = useCallback(() => {
    setActionError(true)
    if (actionErrorTimeout.current) window.clearTimeout(actionErrorTimeout.current)
    actionErrorTimeout.current = window.setTimeout(() => setActionError(false), 4000)
  }, [])
  useEffect(() => () => {
    if (actionErrorTimeout.current) window.clearTimeout(actionErrorTimeout.current)
  }, [])
  const sectionRefs = useRef(new Map<string, HTMLDivElement>())
  const scrollContainerRef = useRef<HTMLDivElement>(null)
  const registerSectionRef = useCallback((key: string, el: HTMLDivElement | null) => {
    if (el) sectionRefs.current.set(key, el)
    else sectionRefs.current.delete(key)
  }, [])

  const updateCoins = useCallback((value: number, todayValue: number) => {
    setCoins(value)
    setCoinsToday(todayValue)
    onCoinsChange(childId, value, todayValue)
  }, [childId, onCoinsChange])

  const refresh = useCallback(() => {
    Promise.all([fetchTasks(childId), fetchBonuses(childId), fetchRewards(childId).catch(() => [])])
      .then(([{ tasks, coins, coinsToday }, bonuses, rewards]) => {
        setTasks(tasks); updateCoins(coins, coinsToday); setBonuses(bonuses); setRewards(rewards)
      })
      .catch(() => { /* keep showing the last known state until the next poll succeeds */ })
  }, [childId, updateCoins])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refresh])

  // ── Strict mode (ADR-0010) ──
  const [strictMode, setStrictMode] = useState(() => localStorage.getItem('strict_mode') === 'true')
  const [pendingTask, setPendingTask] = useState<Task | null>(null)
  const [countdown, setCountdown] = useState(30)
  const [confirmReady, setConfirmReady] = useState(false)

  // Keep strict mode in sync when Admin toggles it in another tab/window
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === 'strict_mode') setStrictMode(e.newValue === 'true')
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  // 30-second countdown — starts fresh each time a task is tapped
  useEffect(() => {
    if (!pendingTask) return
    setCountdown(30)
    setConfirmReady(false)
    const id = setInterval(() => {
      setCountdown(prev => {
        if (prev <= 1) { clearInterval(id); setConfirmReady(true); return 0 }
        return prev - 1
      })
    }, 1000)
    return () => clearInterval(id)
  }, [pendingTask])

  useEffect(() => {
    const tick = () => {
      const now = new Date()
      setNowMinutes(now.getHours() * 60 + now.getMinutes())
    }
    const id = setInterval(tick, 60_000)
    return () => clearInterval(id)
  }, [])

  const handleComplete = useCallback(async (occurrenceId: string) => {
    setTasks(prev => prev.map(t => t.id === occurrenceId ? { ...t, completed: true } : t))
    setCelebrating(true)
    const result = await postWithRetry<{ balance: number; coins_today: number }>(
      `${API}/children/${childId}/tasks/${occurrenceId}/complete`
    )
    if (result.ok) {
      updateCoins(result.data.balance, result.data.coins_today)
    } else if (result.status !== 409) {
      // Rejected (e.g. 403 stale/foreign task) or still failing after the retry —
      // re-sync with the server's view and let the child know it didn't stick,
      // instead of silently reverting the tick with no explanation.
      refresh()
      showActionError()
    }
  }, [childId, refresh, updateCoins, showActionError])

  const handleClaimBonus = useCallback(async (bonusId: number) => {
    setBonuses(prev => prev.map(b => b.id === bonusId ? { ...b, claimed: true } : b))
    setCelebrating(true)
    const result = await postWithRetry<{ balance: number; coins_today: number }>(
      `${API}/children/${childId}/bonuses/${bonusId}/claim`
    )
    if (result.ok) {
      updateCoins(result.data.balance, result.data.coins_today)
    } else if (result.status !== 409) {
      // Rejected (e.g. revoked in the meantime) or still failing after the retry.
      refresh()
      showActionError()
    }
  }, [childId, refresh, updateCoins, showActionError])

  // In strict mode: tap shows the 30s overlay; otherwise complete immediately
  const handlePress = useCallback((taskId: string) => {
    if (strictMode) {
      const task = tasks.find(t => t.id === taskId)
      if (task && !task.completed) setPendingTask(task)
    } else {
      handleComplete(taskId)
    }
  }, [strictMode, tasks, handleComplete])

  const handleConfirm = useCallback(async () => {
    if (!pendingTask) return
    const id = pendingTask.id
    setPendingTask(null)
    await handleComplete(id)
  }, [pendingTask, handleComplete])

  const sections = useMemo(() => buildSections(tasks, bonuses), [tasks, bonuses])
  const currentIndex = currentSectionIndex(sections, nowMinutes)

  // Locked auto-scroll: re-applied on every tick and every refresh, not just on
  // first load, so the view always settles back on "now."
  useEffect(() => {
    const target = currentIndex >= 0 ? sections[currentIndex] : sections.find(s => s.time !== null)
    if (!target) return
    sectionRefs.current.get(target.key)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [sections, currentIndex])

  return (
    <div className="relative flex flex-col h-full p-5 gap-3" style={{ background: bg }}>
      {/* Failed completion/claim, even after the retry — tells the child to tap again
          instead of leaving them wondering why it silently reverted. */}
      {actionError && (
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-full
          bg-red-600 text-white text-sm font-semibold shadow-lg animate-pulse">
          ⚠️ Ça n'a pas marché, retape dessus !
        </div>
      )}
      <div className="flex items-center justify-between bg-black/30 rounded-2xl px-4 py-2">
        <h1 className="text-3xl font-extrabold text-white">{name}</h1>
        {/* Pooled children share one total shown in the banner above — no per-column repeat (ADR-0013) */}
        {!coinPool && (
          <div className="flex flex-col items-end">
            <div className="flex items-center gap-1 text-2xl font-bold text-white">🪙 {coins}</div>
            <span className="text-xs text-white/80">+{coinsToday} aujourd'hui</span>
          </div>
        )}
      </div>

      <RewardBanner rewards={rewards} balance={coins} />

      <div className="flex-1 flex gap-1 min-h-0">
        <TimelineRail sections={sections} currentIndex={currentIndex} nowMinutes={nowMinutes} accent={accent} />

        <div ref={scrollContainerRef} className="flex-1 flex flex-col gap-4 overflow-y-auto">
          {sections.map((section, i) => (
            <TimelineSection
              key={section.key} section={section} secState={sectionVisualState(i, currentIndex)}
              accent={accent} onComplete={handlePress} onClaimBonus={handleClaimBonus}
              registerRef={registerSectionRef}
            />
          ))}
        </div>
      </div>

      <div className="text-center text-white/85 text-xs py-1.5 rounded-xl bg-black/25">
        {new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })}
        {strictMode && <span className="ml-2 opacity-80">🔒</span>}
      </div>

      {/* Strict mode confirmation overlay (ADR-0010) */}
      {pendingTask && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/50 z-50">
          <div className="bg-white rounded-3xl p-8 shadow-2xl flex flex-col items-center gap-5 mx-6 text-center">
            <p className="text-sm font-semibold uppercase tracking-wide text-gray-400">Confirmer la tâche</p>
            <p className="text-xl font-bold text-gray-800">{pendingTask.summary}</p>
            {confirmReady ? (
              <p className="text-green-600 font-semibold text-sm">Prêt à confirmer !</p>
            ) : (
              <div className="flex flex-col items-center gap-1">
                <span className="text-5xl font-extrabold text-blue-500">{countdown}</span>
                <span className="text-xs text-gray-400">secondes</span>
              </div>
            )}
            <button
              disabled={!confirmReady}
              onClick={handleConfirm}
              className={`w-full py-4 rounded-2xl font-bold text-lg transition-all ${
                confirmReady
                  ? 'bg-green-500 text-white hover:bg-green-600 active:scale-95 shadow-md'
                  : 'bg-gray-100 text-gray-300 cursor-not-allowed'
              }`}
            >
              {confirmReady ? '✅ Confirmer' : `Confirmer dans ${countdown}s`}
            </button>
            <button
              onClick={() => setPendingTask(null)}
              className="text-sm text-gray-400 hover:text-gray-600 transition-colors"
            >
              Annuler
            </button>
          </div>
        </div>
      )}

      <Celebration childId={childId} visible={celebrating} onDone={() => setCelebrating(false)} />
    </div>
  )
}

// ─── App ──────────────────────────────────────────────────────────────────────

type ChildConfig = { id: string; name: string; color: string; coinPool: boolean }

export default function App() {
  const [children, setChildren] = useState<ChildConfig[]>([])
  const [familyCoins, setFamilyCoins] = useState(0)
  const [familyCoinsToday, setFamilyCoinsToday] = useState(0)
  const [screenVersion, setScreenVersion] = useState<VersionInfo | null>(null)
  const [backendVersion, setBackendVersion] = useState<VersionInfo | null>(null)
  const [networkIssue, setNetworkIssue] = useState(false)
  const screenVersionRef = useRef<VersionInfo | null>(null)
  const [clock, setClock] = useState(() => new Date())

  useEffect(() => {
    fetch(`${API}/config`)
      .then(r => r.json())
      .then(data => setChildren((data.children ?? []).map((c: {
        id: string; name: string; color: string; coin_pool?: boolean
      }) => ({ id: c.id, name: c.name, color: c.color, coinPool: c.coin_pool ?? false }))))
      .catch(() => {})
  }, [])

  useEffect(() => {
    fetchVersion('/version.json').then(setScreenVersion)
    fetchVersion(`${API}/version`).then(setBackendVersion)
  }, [])

  useEffect(() => {
    screenVersionRef.current = screenVersion
  }, [screenVersion])

  useEffect(() => {
    const id = setInterval(() => setClock(new Date()), 30_000)
    return () => clearInterval(id)
  }, [])

  // Every minute: confirm the backend is actually reachable (surfaced as a
  // "Problème réseau" badge, rather than letting per-child polling keep failing
  // silently) and reload the page automatically once a new deploy is detected.
  // Cheap — one small fetch each, no reload unless something actually changed —
  // and never reloads while the network looks down, so a connectivity blip can't
  // turn into a blank/broken page.
  useEffect(() => {
    const tick = async () => {
      let healthy = true
      try {
        const res = await fetch(`${API}/health`)
        healthy = res.ok
      } catch {
        healthy = false
      }
      setNetworkIssue(!healthy)
      if (!healthy) return

      const latest = await fetchVersion('/version.json')
      const current = screenVersionRef.current
      if (latest && current && (latest.gitSha !== current.gitSha || latest.version !== current.version)) {
        window.location.reload()
      }
    }
    const id = setInterval(tick, 60_000)
    return () => clearInterval(id)
  }, [])

  const pooledIds = useMemo(
    () => new Set(children.filter(c => c.coinPool).map(c => c.id)),
    [children]
  )
  const hasPool = pooledIds.size > 0

  // Every pooled child's balance is already the same family total (ADR-0013) —
  // whichever one reports last is correct, and self-corrects within one poll cycle.
  const handleCoinsChange = useCallback((childId: string, coins: number, coinsToday: number) => {
    if (pooledIds.has(childId)) { setFamilyCoins(coins); setFamilyCoinsToday(coinsToday) }
  }, [pooledIds])

  // Rewards assigned to the shared "common bucket" (not any one child) — only
  // fetched once a coin pool actually exists to redeem them against.
  const [commonRewards, setCommonRewards] = useState<Reward[]>([])
  useEffect(() => {
    if (!hasPool) return
    const load = () => fetchRewards(COMMON_BUCKET_ID).then(setCommonRewards).catch(() => {})
    load()
    const id = setInterval(load, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [hasPool])

  return (
    <div className="flex flex-col h-full w-full">
      <div className="flex items-center justify-center gap-3 py-2 text-xl font-bold text-white bg-black/50">
        <span className="tabular-nums">
          {clock.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}
        </span>
        {hasPool && (
          <>
            <span>👨‍👩‍👧‍👦 Cagnotte familiale</span>
            <span>🪙 {familyCoins}</span>
            <span className="text-sm font-normal text-white/75">(+{familyCoinsToday} aujourd'hui)</span>
          </>
        )}
        <button
          onClick={() => window.location.reload()}
          className="text-sm font-normal px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 active:scale-95 transition-all"
          title="Rafraîchir la page — utile après une mise à jour"
        >
          🔄 Rafraîchir
        </button>
        {networkIssue && (
          <span className="text-sm font-normal px-3 py-1 rounded-full bg-red-600 animate-pulse">
            ⚠️ Problème réseau
          </span>
        )}
      </div>
      {hasPool && commonRewards.length > 0 && (
        <div className="px-3 pb-2 bg-black/50">
          <RewardBanner rewards={commonRewards} balance={familyCoins} />
        </div>
      )}
      <div className="flex flex-1 min-h-0">
        {children.map((child, i) => (
          <React.Fragment key={child.id}>
            {i > 0 && <div className="w-px bg-white/40" />}
            <div className="h-full" style={{ width: `${100 / children.length}%` }}>
              <ChildPanel
                childId={child.id}
                name={child.name}
                bg={`linear-gradient(rgba(0,0,0,0.35), rgba(0,0,0,0.35)), ${child.color}`}
                accent={child.color}
                coinPool={child.coinPool}
                onCoinsChange={handleCoinsChange}
              />
            </div>
          </React.Fragment>
        ))}
      </div>

      {/* Deployment info — confirms which image/version Watchtower actually deployed */}
      <div className="flex flex-wrap justify-center gap-x-6 gap-y-1 py-1.5 text-xs bg-black/60">
        <DeploymentBadge label="Backend" info={backendVersion} />
        <DeploymentBadge label="Screen" info={screenVersion} />
      </div>
    </div>
  )
}
