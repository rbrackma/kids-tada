import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import ClassifyManager from './ClassifyManager'
import StorageManager from './StorageManager'

// Derived from the page's own origin, not hardcoded — a LAN client hitting the NAS
// by IP must reach the backend on the NAS too, not its own localhost.
const API = `${window.location.protocol}//${window.location.hostname}:8000`

// ─── Reward unit icon (admin-configurable: coin/star/heart, ADR-0036) ──────
//
// Purely cosmetic — the ledger underneath is always "coins", and every French
// label keeps saying "pièce(s)". Fetched once via /config (alongside the
// children list) and provided through context so the many components that
// render the currency symbol don't need it threaded through as a prop.
const UNIT_ICONS: Record<string, string> = { coin: '🪙', star: '⭐', heart: '❤️' }
const RewardUnitContext = createContext(UNIT_ICONS.coin)
function useRewardUnitIcon(): string {
  return useContext(RewardUnitContext)
}

// In production this app is served by the same nginx container that also serves
// doc-as-code-architecture/ and doc-as-code-specifications/ (see frontend/apps/admin/Dockerfile
// + nginx.conf), so a relative link is correct. In local dev (`pnpm --filter admin dev`,
// Vite on :9999) nothing serves those paths on :9999 — only the separate
// `python3 scripts/serve-docs.py` process does, on :9998.
const DOCS_ORIGIN = import.meta.env.DEV
  ? `${window.location.protocol}//${window.location.hostname}:9998`
  : ''

type ChildSummary = {
  id: string; name: string; coins: number
  coinsGainedToday: number; coinsLostToday: number
  color: string; coinPool: boolean
}

// ─── Deployment info (which image/version/when — confirms Watchtower deployed) ─

type VersionInfo = { version: string; gitSha: string; startedAt: string }

// Backend's /version is baked at Docker build time + written at container start
// (ADR-0015). Admin's own /version.json is written the same way, by
// docker-entrypoint.d/write-version.sh, at container start — same-origin static
// file, so no CORS wiring needed the way a cross-origin fetch would.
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

// ─── Tasks (today) ────────────────────────────────────────────────────────────

type Task = {
  id: string
  childId: string
  title: string
  startIso: string | null       // this task's own time, from its own title, or null
  sectionLabel: string | null   // the containing list's freetext label, or its raw title
  sectionId: string | null      // the containing list's own id — which section this task groups into
  completed: boolean
  completedAt: string | null
}

// A Google Tasks list whose title doesn't follow the "DAYCODE - Childname -
// Label" convention (ADR-0019) — still matched and shown (backward-compatible
// fallback matching), but flagged so a parent knows what to rename it to.
type ListIssue = { listTitle: string; reason: string; suggestion: string }

// GET /children/{id}/tasks response shape (see backend/app/schemas/__init__.py)
type BackendTask = {
  id: string; summary: string; completed: boolean
  start_iso: string | null; section_label: string | null; section_id: string | null
}
type BackendListIssue = { list_title: string; reason: string; suggestion: string }

async function fetchTasksForChild(
  childId: string
): Promise<{
  tasks: Task[]; coins: number; coinsGainedToday: number; coinsLostToday: number
  listIssues: ListIssue[]
}> {
  const res = await fetch(`${API}/children/${childId}/tasks`)
  if (!res.ok) throw new Error(`GET tasks failed: ${res.status}`)
  const data: {
    tasks: BackendTask[]; coins: number
    coins_gained_today: number; coins_lost_today: number
    list_issues: BackendListIssue[]
  } = await res.json()
  return {
    tasks: data.tasks.map(t => ({
      id: t.id, childId, title: t.summary, startIso: t.start_iso,
      sectionLabel: t.section_label, sectionId: t.section_id,
      completed: t.completed, completedAt: null,
    })),
    coins: data.coins,
    coinsGainedToday: data.coins_gained_today,
    coinsLostToday: data.coins_lost_today,
    listIssues: data.list_issues.map(i => ({
      listTitle: i.list_title, reason: i.reason, suggestion: i.suggestion,
    })),
  }
}

const TASKS_POLL_INTERVAL_MS = 60_000

// ─── Coin bonuses ─────────────────────────────────────────────────────────────

// Hourly, 06:00 through 22:00 — matches the backend's TimeBand Literal (ADR-0016).
const BONUS_TIME_OPTIONS = Array.from({ length: 17 }, (_, i) => `${String(6 + i).padStart(2, '0')}:00`)

type Bonus = {
  id: number
  childId: string
  amount: number
  timeBand: string
  message: string | null
  claimed: boolean
  revoked: boolean
}

// GET /bonuses and POST /children/{id}/bonuses response shape (see backend/app/schemas/__init__.py)
type BackendBonus = {
  id: number; child_id: string; amount: number; time_band: string; message: string | null
  claimed: boolean; revoked: boolean
}

function fromBackendBonus(b: BackendBonus): Bonus {
  return {
    id: b.id, childId: b.child_id, amount: b.amount, timeBand: b.time_band, message: b.message,
    claimed: b.claimed, revoked: b.revoked,
  }
}

async function fetchBonuses(): Promise<Bonus[]> {
  const res = await fetch(`${API}/bonuses`)
  if (!res.ok) throw new Error(`GET bonuses failed: ${res.status}`)
  const data: BackendBonus[] = await res.json()
  return data.map(fromBackendBonus)
}

function BonusManager({ children, bonuses, onCreate, onRevoke }: {
  children: ChildSummary[]
  bonuses: Bonus[]
  onCreate: (childId: string, amount: number, timeBand: string, message: string) => void
  onRevoke: (bonusId: number) => void
}) {
  const icon = useRewardUnitIcon()
  const [childId, setChildId] = useState(children[0]?.id ?? '')
  const [amount, setAmount] = useState('')
  const [timeBand, setTimeBand] = useState(BONUS_TIME_OPTIONS[0])
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  // children arrives async from /config after this component's first render,
  // so the initial useState default above is usually '' — fill it in once it's known.
  useEffect(() => {
    if (!childId && children.length > 0) setChildId(children[0].id)
  }, [children, childId])

  const submit = () => {
    const value = Number(amount)
    if (!childId) { setError('Choisis un enfant.'); return }
    if (!Number.isInteger(value) || value <= 0) { setError('Le nombre de pièces doit être un entier positif.'); return }
    onCreate(childId, value, timeBand, message.trim())
    setAmount('')
    setMessage('')
    setError('')
  }

  const sorted = [...bonuses].sort((a, b) => b.id - a.id)

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🎁 Bonus de pièces</h2>
      <p className="text-xs text-white/50 mb-3">
        Offre des pièces supplémentaires à un enfant — il devra taper sur la carte spéciale
        au bon moment de la journée pour les recevoir.
      </p>

      <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2 mb-4">
        {error && <p className="text-red-500 text-xs">{error}</p>}
        <div className="flex gap-2 flex-wrap">
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={childId}
            onChange={e => setChildId(e.target.value)}
          >
            {children.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input
            type="number" min={1}
            className="w-24 border rounded-lg px-2 py-2 text-sm text-center"
            placeholder={`${icon} nombre`}
            value={amount}
            onChange={e => setAmount(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={timeBand}
            onChange={e => setTimeBand(e.target.value)}
          >
            {BONUS_TIME_OPTIONS.map(t => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <input
            type="text"
            className="flex-1 min-w-[10rem] border rounded-lg px-3 py-2 text-sm"
            placeholder="Pourquoi ? (facultatif)"
            value={message}
            onChange={e => setMessage(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
          <button
            onClick={submit}
            className="px-4 py-2 bg-purple-500 text-white rounded-xl text-sm font-semibold hover:bg-purple-600 active:scale-95 transition-all"
          >
            + Valider
          </button>
        </div>
      </div>

      {sorted.length > 0 && (
        <div className="flex flex-col gap-2">
          {sorted.map(b => {
            const child = children.find(c => c.id === b.childId)
            return (
              <div
                key={b.id}
                className={`flex items-center gap-3 bg-white rounded-2xl px-4 py-3 shadow ${b.revoked ? 'opacity-50' : ''}`}
              >
                <span className="text-sm font-semibold" style={{ color: child?.color }}>{child?.name ?? b.childId}</span>
                <span className={`flex-1 text-sm ${b.revoked ? 'line-through text-gray-400' : 'text-gray-700'}`}>
                  {icon} {b.amount} · {b.timeBand}
                  {b.message && <span className="text-gray-400 italic"> — {b.message}</span>}
                </span>
                <span className="text-xs text-gray-400 italic">
                  {b.revoked ? 'révoqué' : b.claimed ? 'réclamé ✓' : 'en attente'}
                </span>
                {!b.revoked && (
                  <button
                    onClick={() => onRevoke(b.id)}
                    className="text-xs px-3 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 font-semibold transition-colors"
                    title="Annuler ce bonus — si déjà réclamé, les pièces seront retirées"
                  >
                    ✕ Révoquer
                  </button>
                )}
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

// ─── Coin adjustments — direct admin add/remove, no claim step ────────────────
//
// Unlike a bonus (the child taps to claim), an adjustment lands on the ledger
// the instant a parent submits it — for correcting a mistake or applying a
// consequence right away. "Hier" backdates it so it doesn't swing the kiosk's
// "+N aujourd'hui" count for something unrelated to today (avoids confusing or
// frustrating the kid with a number that moved for no reason they can see).

const POOL_TARGET = '__pool__'

function CoinAdjustmentManager({ children, onAdjust }: {
  children: ChildSummary[]
  onAdjust: (childId: string, amount: number, reason: string, when: 'today' | 'yesterday') => Promise<void>
}) {
  const icon = useRewardUnitIcon()
  const pooled = children.filter(c => c.coinPool)
  const individual = children.filter(c => !c.coinPool)
  const targets = [
    ...individual.map(c => ({ value: c.id, label: c.name })),
    ...(pooled.length > 0 ? [{ value: POOL_TARGET, label: '👨‍👩‍👧‍👦 Cagnotte familiale' }] : []),
  ]

  const [target, setTarget] = useState(targets[0]?.value ?? '')
  const [amount, setAmount] = useState('')
  const [when, setWhen] = useState<'today' | 'yesterday'>('today')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')

  // children arrives async from /config after this component's first render,
  // so the initial useState default above is usually '' — fill it in once known.
  useEffect(() => {
    if (!target && targets.length > 0) setTarget(targets[0].value)
  }, [targets, target])

  const submit = (sign: 1 | -1) => {
    const value = Number(amount)
    if (!target) { setError('Choisis un enfant ou la cagnotte.'); return }
    if (!Number.isInteger(value) || value <= 0) { setError('Le nombre de pièces doit être un entier positif.'); return }
    const resolvedChildId = target === POOL_TARGET ? pooled[0]?.id : target
    if (!resolvedChildId) { setError('Choisis un enfant ou la cagnotte.'); return }
    setError('')
    onAdjust(resolvedChildId, value * sign, reason.trim(), when)
      .then(() => {
        setStatus(`${sign > 0 ? '+' : '−'}${value} ${icon} appliqué`)
        setAmount('')
        setReason('')
        window.setTimeout(() => setStatus(''), 3000)
      })
      .catch(() => setError("Ça n'a pas marché — réessaie."))
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">{icon} Ajuster les pièces</h2>
      <p className="text-xs text-white/50 mb-3">
        Ajoute ou retire des pièces immédiatement, sans que l'enfant ait besoin de taper dessus —
        pour corriger une erreur ou appliquer une conséquence. « Hier » écarte l'ajustement du
        compteur « aujourd'hui » du kiosque.
      </p>

      <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2">
        {error && <p className="text-red-500 text-xs">{error}</p>}
        {status && <p className="text-green-600 text-xs font-semibold">{status}</p>}
        <div className="flex gap-2 flex-wrap items-center">
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={target}
            onChange={e => setTarget(e.target.value)}
          >
            {targets.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <input
            type="number" min={1}
            className="w-24 border rounded-lg px-2 py-2 text-sm text-center"
            placeholder={`${icon} nombre`}
            value={amount}
            onChange={e => setAmount(e.target.value)}
          />
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={when}
            onChange={e => setWhen(e.target.value as 'today' | 'yesterday')}
            title="Aujourd'hui compte dans le total du jour affiché au kiosque ; Hier ne le change pas"
          >
            <option value="today">Aujourd'hui</option>
            <option value="yesterday">Hier</option>
          </select>
          <input
            type="text"
            className="flex-1 min-w-[10rem] border rounded-lg px-3 py-2 text-sm"
            placeholder="Pourquoi ? (facultatif)"
            value={reason}
            onChange={e => setReason(e.target.value)}
          />
          <button
            onClick={() => submit(-1)}
            className="px-4 py-2 bg-red-500 text-white rounded-xl text-sm font-semibold hover:bg-red-600 active:scale-95 transition-all"
          >
            − Retirer
          </button>
          <button
            onClick={() => submit(1)}
            className="px-4 py-2 bg-green-500 text-white rounded-xl text-sm font-semibold hover:bg-green-600 active:scale-95 transition-all"
          >
            + Ajouter
          </button>
        </div>
      </div>
    </section>
  )
}

// ─── Countdown pressure timers ─────────────────────────────────────────────
//
// A parent starts a big on-screen countdown ("stop the tablet in 5 minutes")
// that costs the child coins if it isn't acknowledged in time. Targets one
// child or the whole coin-pool at once (same POOL_TARGET sentinel pattern as
// CoinAdjustmentManager above). The backend always appends a fixed grace
// window after the parent's chosen duration before it counts as expired, and
// applies the penalty automatically — this page just starts/cancels timers
// and, separately, can force the penalty at any time regardless of whether
// the child already tapped acknowledge (e.g. tapped in anger, didn't comply).

type Countdown = {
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
}

// GET /countdowns response shape (see backend/app/schemas/__init__.py)
type BackendCountdown = {
  id: number; child_id: string | null; pool: boolean; label: string
  duration_seconds: number; grace_seconds: number; penalty_coins: number; started_at: string
  acknowledged: boolean; penalty_applied: boolean; penalty_source: string | null
  cancelled: boolean; superseded: boolean
}

function fromBackendCountdown(c: BackendCountdown): Countdown {
  return {
    id: c.id, childId: c.child_id, pool: c.pool, label: c.label,
    durationSeconds: c.duration_seconds, graceSeconds: c.grace_seconds, penaltyCoins: c.penalty_coins,
    startedAt: c.started_at, acknowledged: c.acknowledged, penaltyApplied: c.penalty_applied,
    penaltySource: c.penalty_source, cancelled: c.cancelled, superseded: c.superseded,
  }
}

async function fetchCountdowns(): Promise<Countdown[]> {
  const res = await fetch(`${API}/countdowns`)
  if (!res.ok) throw new Error(`GET countdowns failed: ${res.status}`)
  const data: BackendCountdown[] = await res.json()
  return data.map(fromBackendCountdown)
}

const COUNTDOWN_MINUTE_OPTIONS = [1, 2, 3, 5, 10, 15, 20, 30]

function countdownStatusLabel(c: Countdown): { text: string; className: string } {
  if (c.penaltyApplied) {
    return {
      text: c.penaltySource === 'enforced' ? 'pénalité forcée' : 'pénalité (temps écoulé)',
      className: 'bg-red-50 text-red-600',
    }
  }
  if (c.cancelled) return { text: 'annulée', className: 'bg-gray-100 text-gray-500' }
  if (c.superseded) return { text: 'remplacée', className: 'bg-gray-100 text-gray-500' }
  if (c.acknowledged) return { text: 'acquittée ✓', className: 'bg-green-50 text-green-700' }
  return { text: 'en cours', className: 'bg-amber-50 text-amber-700 animate-pulse' }
}

function CountdownManager({ children, countdowns, onStart, onCancel, onEnforce }: {
  children: ChildSummary[]
  countdowns: Countdown[]
  onStart: (target: string, label: string, minutes: number, penaltyCoins: number) => void
  onCancel: (id: number) => void
  onEnforce: (id: number) => void
}) {
  const icon = useRewardUnitIcon()
  const pooled = children.filter(c => c.coinPool)
  const individual = children.filter(c => !c.coinPool)
  const targets = [
    ...individual.map(c => ({ value: c.id, label: c.name })),
    ...(pooled.length > 0 ? [{ value: POOL_TARGET, label: '👨‍👩‍👧‍👦 Cagnotte familiale' }] : []),
  ]

  const [target, setTarget] = useState(targets[0]?.value ?? '')
  const [label, setLabel] = useState('')
  const [minutes, setMinutes] = useState(5)
  const [penaltyCoins, setPenaltyCoins] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!target && targets.length > 0) setTarget(targets[0].value)
  }, [targets, target])

  const submit = () => {
    const coins = Number(penaltyCoins)
    if (!target) { setError('Choisis un enfant ou la cagnotte.'); return }
    if (!label.trim()) { setError('Décris ce que l’enfant doit faire.'); return }
    if (!Number.isInteger(coins) || coins <= 0) { setError('Le nombre de pièces perdues doit être un entier positif.'); return }
    setError('')
    onStart(target, label.trim(), minutes, coins)
    setLabel('')
    setPenaltyCoins('')
  }

  const findChild = (childId: string | null) => children.find(c => c.id === childId)
  const sorted = [...countdowns].sort((a, b) => b.id - a.id)

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">⏳ Comptes à rebours</h2>
      <p className="text-xs text-white/50 mb-3">
        Affiche un grand compte à rebours sur l'écran de l'enfant (ou de toute la fratrie) — s'il n'appuie
        pas sur « j'ai compris » à temps, il perd les pièces indiquées. Un délai de grâce fixe s'ajoute
        toujours à la durée choisie. Tu peux forcer la pénalité à tout moment, même s'il a déjà acquitté.
      </p>

      <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2 mb-4">
        {error && <p className="text-red-500 text-xs">{error}</p>}
        <div className="flex gap-2 flex-wrap items-center">
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={target}
            onChange={e => setTarget(e.target.value)}
          >
            {targets.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <input
            type="text"
            className="flex-1 min-w-[12rem] border rounded-lg px-3 py-2 text-sm"
            placeholder="Ex : Arrête la tablette"
            value={label}
            onChange={e => setLabel(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={minutes}
            onChange={e => setMinutes(Number(e.target.value))}
          >
            {COUNTDOWN_MINUTE_OPTIONS.map(m => <option key={m} value={m}>{m} min</option>)}
          </select>
          <input
            type="number" min={1}
            className="w-24 border rounded-lg px-2 py-2 text-sm text-center"
            placeholder={`${icon} perdues`}
            value={penaltyCoins}
            onChange={e => setPenaltyCoins(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
          <button
            onClick={submit}
            className="px-4 py-2 bg-orange-500 text-white rounded-xl text-sm font-semibold hover:bg-orange-600 active:scale-95 transition-all"
          >
            ▶ Lancer
          </button>
        </div>
      </div>

      {sorted.length > 0 && (
        <div className="flex flex-col gap-2">
          {sorted.map(c => {
            const child = findChild(c.childId)
            const status = countdownStatusLabel(c)
            const canCancel = !c.acknowledged && !c.penaltyApplied && !c.cancelled && !c.superseded
            const canEnforce = !c.penaltyApplied && !c.cancelled && !c.superseded
            return (
              <div key={c.id} className="flex items-center gap-3 bg-white rounded-2xl px-4 py-3 shadow">
                <span className="text-sm font-semibold" style={{ color: c.pool ? '#a855f7' : child?.color }}>
                  {c.pool ? '👨‍👩‍👧‍👦 Cagnotte' : child?.name ?? c.childId}
                </span>
                <span className="flex-1 text-sm text-gray-700">
                  {c.label} · {Math.round(c.durationSeconds / 60)} min (+{c.graceSeconds}s de grâce) · −{icon}{c.penaltyCoins}
                </span>
                <span className={`text-xs px-2 py-1 rounded-full font-semibold ${status.className}`}>
                  {status.text}
                </span>
                {canCancel && (
                  <button
                    onClick={() => onCancel(c.id)}
                    className="text-xs px-3 py-1 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold transition-colors"
                  >
                    ✕ Annuler
                  </button>
                )}
                {canEnforce && (
                  <button
                    onClick={() => onEnforce(c.id)}
                    className="text-xs px-3 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 font-semibold transition-colors"
                    title="Applique la perte de pièces maintenant, même si déjà acquitté"
                  >
                    ⚡ Forcer la pénalité
                  </button>
                )}
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

// ─── Celebration GIFs — daily download + parent review (keep/discard) ─────────
//
// Two independent review queues, both gated behind an explicit "load" click
// since GIFs are heavy: GifPendingReview is the first pass on freshly
// downloaded candidates, GifKeptReview lets a parent re-open already-approved
// GIFs at any time to free room under GIPHY_MAX_KEPT_ON_DISK. A decided GIF is
// removed from whichever list it came from immediately (client-side filter),
// so the dashboard never accumulates already-handled items.

type GifCandidate = { id: number; childId: string; title: string; keyword: string }
type ApprovedGif = { id: number; childId: string; title: string; keyword: string; url: string }
type GifStats = {
  pendingCount: number; approvedCount: number; giphyMaxKeptOnDisk: number
  dailyDownloadHour: number; timezone: string
}

// GET /gifs/pending, /gifs/approved, /gifs/stats response shapes (see backend/app/schemas/__init__.py)
type BackendGifCandidate = { id: number; child_id: string; title: string; keyword: string; downloaded_at: string }
type BackendApprovedGif = { id: number; child_id: string; title: string; keyword: string; url: string }
type BackendGifStats = {
  pending_count: number; approved_count: number; giphy_max_kept_on_disk: number
  daily_download_hour: number; timezone: string
}

async function fetchGifStats(): Promise<GifStats> {
  const res = await fetch(`${API}/gifs/stats`)
  if (!res.ok) throw new Error(`GET gifs/stats failed: ${res.status}`)
  const d: BackendGifStats = await res.json()
  return {
    pendingCount: d.pending_count, approvedCount: d.approved_count, giphyMaxKeptOnDisk: d.giphy_max_kept_on_disk,
    dailyDownloadHour: d.daily_download_hour, timezone: d.timezone,
  }
}

async function fetchPendingGifs(): Promise<GifCandidate[]> {
  const res = await fetch(`${API}/gifs/pending`)
  if (!res.ok) throw new Error(`GET gifs/pending failed: ${res.status}`)
  const d: BackendGifCandidate[] = await res.json()
  return d.map(g => ({ id: g.id, childId: g.child_id, title: g.title, keyword: g.keyword }))
}

async function fetchApprovedGifs(): Promise<ApprovedGif[]> {
  const res = await fetch(`${API}/gifs/approved`)
  if (!res.ok) throw new Error(`GET gifs/approved failed: ${res.status}`)
  const d: BackendApprovedGif[] = await res.json()
  return d.map(g => ({ id: g.id, childId: g.child_id, title: g.title, keyword: g.keyword, url: g.url }))
}

function decideGif(id: number, decision: 'keep' | 'discard'): Promise<Response> {
  return fetch(`${API}/gifs/${id}/decide`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision }),
  })
}

// POST /children/{id}/gifs/download response shape (see backend/app/schemas/__init__.py) —
// a small on-demand batch (backend's MANUAL_DOWNLOAD_QUOTA) so a parent can test the
// pipeline right after setting a child's keywords, instead of waiting for the nightly job.
type BackendGifDownloadResult = { child_id: string; downloaded: number }

async function triggerGifDownload(childId: string): Promise<BackendGifDownloadResult> {
  const res = await fetch(`${API}/children/${childId}/gifs/download`, { method: 'POST' })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail ?? `POST gifs/download failed: ${res.status}`)
  }
  return res.json()
}

function GifCard({ gif, children, imgSrc, actions }: {
  gif: { childId: string; title: string }
  children: ChildSummary[]
  imgSrc: string
  actions: React.ReactNode
}) {
  const child = children.find(c => c.id === gif.childId)
  return (
    <div className="bg-white rounded-2xl p-3 shadow flex flex-col gap-2">
      <img src={imgSrc} alt={gif.title} className="w-full h-32 object-contain rounded-xl bg-gray-50" />
      <span className="text-xs font-semibold truncate" style={{ color: child?.color }}>
        {child?.name ?? gif.childId}
      </span>
      <div className="flex gap-2">{actions}</div>
    </div>
  )
}

function GifDownloadButton({ child, onDownloaded }: {
  child: ChildSummary
  onDownloaded: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  const download = () => {
    setBusy(true)
    setMessage('')
    triggerGifDownload(child.id)
      .then(result => {
        setMessage(result.downloaded > 0 ? `✅ ${result.downloaded} nouveau(x)` : 'Aucun nouveau GIF trouvé')
        onDownloaded()
      })
      .catch(err => setMessage(`❌ ${err instanceof Error ? err.message : 'Échec'}`))
      .finally(() => setBusy(false))
  }

  return (
    <div className="flex items-center gap-2 bg-white rounded-2xl px-3 py-2 shadow">
      <span className="text-xs font-semibold shrink-0" style={{ color: child.color }}>{child.name}</span>
      <button
        onClick={download}
        disabled={busy}
        className="shrink-0 text-xs px-3 py-1.5 rounded-lg bg-purple-500 text-white hover:bg-purple-600 active:scale-95 transition-all font-semibold disabled:opacity-50"
      >
        {busy ? '⏳ Téléchargement…' : '📥 Télécharger maintenant'}
      </button>
      {message && <span className="text-xs text-gray-400 truncate">{message}</span>}
    </div>
  )
}

function GifPendingReview({ children, pendingCount, dailyDownloadHour, timezone, onDecided }: {
  children: ChildSummary[]
  pendingCount: number
  dailyDownloadHour: number
  timezone: string
  onDecided: () => void
}) {
  const [loaded, setLoaded] = useState(false)
  const [gifs, setGifs] = useState<GifCandidate[]>([])

  const load = () => { fetchPendingGifs().then(g => { setGifs(g); setLoaded(true) }).catch(() => {}) }

  const decide = (id: number, decision: 'keep' | 'discard') => {
    decideGif(id, decision)
      .then(() => { setGifs(prev => prev.filter(g => g.id !== id)); onDecided() })
      .catch(() => {})
  }

  // A manual download adds pending GIFs behind the scenes — refresh the list too,
  // but only if it's already been loaded (no point loading it just for this).
  const handleDownloaded = () => {
    onDecided()
    if (loaded) load()
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">
        🎬 GIFs à valider{' '}
        {pendingCount > 0 && (
          <span className="ml-1 bg-orange-400 text-white text-xs font-bold px-2 py-0.5 rounded-full">
            {pendingCount}
          </span>
        )}
      </h2>
      <p className="text-xs text-white/50 mb-3">
        De nouveaux GIFs sont téléchargés automatiquement chaque jour à{' '}
        {String(dailyDownloadHour).padStart(2, '0')}:00 ({timezone}), ou tout de suite avec le bouton ci-dessous.
      </p>
      <div className="flex flex-wrap gap-2 mb-4">
        {children.map(child => (
          <GifDownloadButton key={child.id} child={child} onDownloaded={handleDownloaded} />
        ))}
      </div>
      {!loaded ? (
        <button
          onClick={load}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl text-sm font-semibold hover:bg-purple-600 active:scale-95 transition-all"
        >
          📥 Charger les GIFs à valider
        </button>
      ) : gifs.length === 0 ? (
        <p className="text-white/50 text-sm">Aucun GIF en attente de validation.</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {gifs.map(g => (
            <GifCard
              key={g.id}
              gif={g}
              children={children}
              imgSrc={`${API}/gifs/pending/${g.id}/file`}
              actions={<>
                <button
                  onClick={() => decide(g.id, 'keep')}
                  className="flex-1 py-1.5 rounded-lg bg-green-500 text-white text-xs font-semibold hover:bg-green-600 active:scale-95 transition-all"
                >
                  ✅ Garder
                </button>
                <button
                  onClick={() => decide(g.id, 'discard')}
                  className="flex-1 py-1.5 rounded-lg bg-red-400 text-white text-xs font-semibold hover:bg-red-500 active:scale-95 transition-all"
                >
                  ❌ Ignorer
                </button>
              </>}
            />
          ))}
        </div>
      )}
    </section>
  )
}

function GifKeptReview({ children, approvedCount, giphyMaxKeptOnDisk, onDecided }: {
  children: ChildSummary[]
  approvedCount: number
  giphyMaxKeptOnDisk: number
  onDecided: () => void
}) {
  const [loaded, setLoaded] = useState(false)
  const [gifs, setGifs] = useState<ApprovedGif[]>([])

  const load = () => { fetchApprovedGifs().then(g => { setGifs(g); setLoaded(true) }).catch(() => {}) }

  const retire = (id: number) => {
    decideGif(id, 'discard')
      .then(() => { setGifs(prev => prev.filter(g => g.id !== id)); onDecided() })
      .catch(() => {})
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">
        🗂️ GIFs gardés{' '}
        <span className="ml-1 text-xs font-normal text-white/50">
          ({approvedCount} / {giphyMaxKeptOnDisk})
        </span>
      </h2>
      <p className="text-xs text-white/50 mb-3">
        Retire un GIF déjà gardé pour libérer de la place — utile si la limite sur disque est atteinte.
      </p>
      {!loaded ? (
        <button
          onClick={load}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl text-sm font-semibold hover:bg-purple-600 active:scale-95 transition-all"
        >
          🗂️ Charger les GIFs gardés
        </button>
      ) : gifs.length === 0 ? (
        <p className="text-white/50 text-sm">Aucun GIF gardé pour l'instant.</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {gifs.map(g => (
            <GifCard
              key={g.id}
              gif={g}
              children={children}
              imgSrc={`${API}${g.url}`}
              actions={
                <button
                  onClick={() => retire(g.id)}
                  className="flex-1 py-1.5 rounded-lg bg-red-400 text-white text-xs font-semibold hover:bg-red-500 active:scale-95 transition-all"
                >
                  ❌ Retirer
                </button>
              }
            />
          ))}
        </div>
      )}
    </section>
  )
}

// ─── Giphy keywords — per-child, admin-editable (survives a container restart,
// unlike .env which is bind-mounted read-only into the backend — see
// backend/app/services/child_settings.py) ──────────────────────────────────

type GiphyKeywords = { childId: string; keywords: string[]; isOverride: boolean }

// GET/PUT/DELETE /children/{id}/giphy-keywords response shape (see backend/app/schemas/__init__.py)
type BackendGiphyKeywords = { child_id: string; keywords: string[]; is_override: boolean }

function fromBackendGiphyKeywords(d: BackendGiphyKeywords): GiphyKeywords {
  return { childId: d.child_id, keywords: d.keywords, isOverride: d.is_override }
}

async function fetchGiphyKeywords(childId: string): Promise<GiphyKeywords> {
  const res = await fetch(`${API}/children/${childId}/giphy-keywords`)
  if (!res.ok) throw new Error(`GET giphy-keywords failed: ${res.status}`)
  return fromBackendGiphyKeywords(await res.json())
}

function saveGiphyKeywords(childId: string, keywords: string[]): Promise<Response> {
  return fetch(`${API}/children/${childId}/giphy-keywords`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ keywords }),
  })
}

function resetGiphyKeywords(childId: string): Promise<Response> {
  return fetch(`${API}/children/${childId}/giphy-keywords`, { method: 'DELETE' })
}

function GiphyKeywordsRow({ child, data, onSave, onReset }: {
  child: ChildSummary
  data: GiphyKeywords | undefined
  onSave: (childId: string, text: string) => void
  onReset: (childId: string) => void
}) {
  const [text, setText] = useState('')

  // data arrives async after the initial per-child fetch — sync the input once
  // it's known, and again whenever a save/reset changes it server-side.
  useEffect(() => {
    if (data) setText(data.keywords.join(' '))
  }, [data])

  if (!data) return null

  return (
    <div className="flex items-center gap-3 bg-white rounded-2xl px-4 py-3 shadow">
      <span
        className="text-sm font-semibold w-20 shrink-0 truncate"
        style={{ color: child.color }}
      >
        {child.name}
      </span>
      <input
        type="text"
        className="flex-1 border rounded-lg px-3 py-2 text-sm"
        placeholder="mots-clés séparés par des espaces"
        value={text}
        onChange={e => setText(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && onSave(child.id, text)}
      />
      <button
        onClick={() => onSave(child.id, text)}
        className="shrink-0 text-xs px-3 py-2 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold transition-colors"
      >
        💾 Sauver
      </button>
      {data.isOverride && (
        <button
          onClick={() => onReset(child.id)}
          className="shrink-0 text-xs px-3 py-2 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold transition-colors"
          title="Revenir aux mots-clés définis dans .env"
        >
          ↺ Défaut
        </button>
      )}
    </div>
  )
}

function GiphyKeywordsManager({ children, keywordsByChild, onSave, onReset }: {
  children: ChildSummary[]
  keywordsByChild: Record<string, GiphyKeywords>
  onSave: (childId: string, text: string) => void
  onReset: (childId: string) => void
}) {
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🔎 Mots-clés Giphy</h2>
      <p className="text-xs text-white/50 mb-3">
        Mots-clés utilisés pour chercher les GIFs de célébration de chaque enfant.
        Une modification ici est enregistrée en base de données et survit à un
        redémarrage du serveur — contrairement à .env, qui n'est relu qu'au démarrage.
      </p>
      <div className="flex flex-col gap-2">
        {children.map(child => (
          <GiphyKeywordsRow
            key={child.id}
            child={child}
            data={keywordsByChild[child.id]}
            onSave={onSave}
            onReset={onReset}
          />
        ))}
      </div>
    </section>
  )
}

// ─── Task sections (mirrors the kiosk's own grouping — frontend/apps/screen/src/App.tsx —
// so a parent can match this list up against what the kiosk currently shows) ───────
//
// A section is one Google Tasks list, keyed by its own id (not its label text,
// since two different lists — e.g. two different day-codes — can legitimately
// share the same freetext label). List scheduling itself carries no time of
// day any more (ADR-0019) — only a task's own title can, and that still sorts
// it within its section and shows as a badge.

type TaskSection = { key: string; label: string; tasks: Task[] }

// Returns Infinity for anything that isn't a real "HH:MM" — sorts deterministically
// to the end instead of poisoning comparisons with NaN.
function taskTimeToMinutes(hhmm: string): number {
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm)
  if (!match) return Infinity
  return Number(match[1]) * 60 + Number(match[2])
}

function buildTaskSections(tasks: Task[]): TaskSection[] {
  const byKey = new Map<string, TaskSection>()
  for (const t of tasks) {
    const key = t.sectionId ?? `label:${t.sectionLabel ?? ''}`
    if (!byKey.has(key)) byKey.set(key, { key, label: t.sectionLabel ?? '', tasks: [] })
    byKey.get(key)!.tasks.push(t)
  }

  // A task's own time (from its own title) still sorts it within its section.
  // Ties (the common case) fall back to alphabetical order by title, matching the kiosk.
  for (const section of byKey.values()) {
    section.tasks.sort((a, b) => {
      const am = a.startIso ? taskTimeToMinutes(a.startIso.slice(11, 16)) : Infinity
      const bm = b.startIso ? taskTimeToMinutes(b.startIso.slice(11, 16)) : Infinity
      if (am !== bm) return am - bm
      return a.title.localeCompare(b.title)
    })
  }

  return [...byKey.values()]
}

function TodaysTasks({
  tasks,
  children,
  onUndo,
}: {
  tasks: Task[]
  children: ChildSummary[]
  onUndo: (task: Task) => void
}) {
  const icon = useRewardUnitIcon()
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">Tâches du jour</h2>
      <div className="flex flex-col gap-4">
        {children.map(child => {
          const childTasks = tasks.filter(t => t.childId === child.id)
          if (childTasks.length === 0) return null
          const sections = buildTaskSections(childTasks)
          return (
            <div key={child.id} className="flex flex-col gap-2">
              <p className="text-xs font-bold uppercase tracking-wide" style={{ color: child.color }}>
                {child.name}
              </p>
              {sections.map(section => (
                <div key={section.key} className="flex flex-col gap-2">
                  {section.label && (
                    <div className="flex items-center gap-2 px-2 py-1 rounded-lg text-sm font-semibold bg-black/20 text-white/80">
                      <span>{section.label}</span>
                    </div>
                  )}
                  {section.tasks.map(task => {
                    const timeLabel = task.startIso
                      ? new Date(task.startIso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
                      : null
                    return (
                      <div
                        key={task.id}
                        className="flex items-center gap-2 bg-white/95 rounded-2xl px-4 py-3 shadow-md"
                      >
                        <span className="text-xl shrink-0">{task.completed ? '✅' : '⬜'}</span>
                        <span className={`flex-1 text-sm ${task.completed ? 'line-through text-gray-500' : 'text-gray-900'}`}>
                          {task.title}
                        </span>
                        {timeLabel && (
                          <span className="text-sm font-bold text-orange-700 shrink-0">{timeLabel}</span>
                        )}
                        {task.completed && (
                          <span className="text-xs text-green-600 font-medium shrink-0">+1 {icon}</span>
                        )}
                        {task.completed ? (
                          <button
                            onClick={() => onUndo(task)}
                            className="text-xs px-3 py-1 rounded-lg bg-amber-100 text-amber-700 hover:bg-amber-200 font-semibold transition-colors shrink-0"
                            title="Annuler cette complétion — reprend la pièce gagnée (ADR-0014)"
                          >
                            ↩ Annuler
                          </button>
                        ) : (
                          <span className="text-xs text-gray-400 italic shrink-0">en attente</span>
                        )}
                      </div>
                    )
                  })}
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </section>
  )
}

// ─── Task-list compliance banner (ADR-0019) ────────────────────────────────────
//
// Explicit, top-of-page: which Google Tasks list is wrong, why, and exactly
// what to rename it to. Non-compliant lists still work (backward-compatible
// fallback matching) — this is a nudge, not an outage.

function ListComplianceBanner({ children, issuesByChild }: {
  children: ChildSummary[]
  issuesByChild: Record<string, ListIssue[]>
}) {
  const entries = children
    .map(child => ({ child, issues: issuesByChild[child.id] ?? [] }))
    .filter(e => e.issues.length > 0)
  if (entries.length === 0) return null

  return (
    <div className="mb-6 rounded-2xl p-4 shadow bg-amber-50 border-2 border-amber-400 flex flex-col gap-3">
      <h2 className="text-base font-bold text-amber-900">
        ⚠️ Certaines listes Google Tasks ne sont pas au bon format
      </h2>
      <p className="text-xs text-amber-800">
        Elles fonctionnent encore (l'ancien format reste reconnu), mais pour profiter des jours
        actifs par liste, renommez-les comme indiqué ci-dessous. Format attendu :{' '}
        <code className="bg-amber-100 px-1 rounded">CODEJOURS - Prénom - Nom de la tâche</code>,
        par exemple <code className="bg-amber-100 px-1 rounded">LM-JV-- - Lina - Ranger sa chambre</code>{' '}
        (une lettre par jour de Lundi à Dimanche : L/M/M/J/V/S/D en français ou M/T/W/T/F/S/S en
        anglais, <code className="bg-amber-100 px-1 rounded">-</code> pour un jour inactif).
      </p>
      <div className="flex flex-col gap-3">
        {entries.map(({ child, issues }) => (
          <div key={child.id} className="flex flex-col gap-2">
            <p className="text-xs font-bold uppercase tracking-wide" style={{ color: child.color }}>
              {child.name}
            </p>
            {issues.map((issue, i) => (
              <div key={i} className="bg-white rounded-xl px-3 py-2 text-xs flex flex-col gap-1">
                <div>
                  Liste actuelle : <code className="bg-gray-100 px-1 rounded">{issue.listTitle}</code>
                </div>
                <div className="text-amber-800">{issue.reason}</div>
                <div>
                  Renommez-la en :{' '}
                  <code className="bg-green-100 px-1 rounded font-semibold">{issue.suggestion}</code>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

// ─── Settings ─────────────────────────────────────────────────────────────────

function SettingsSection({
  strictMode,
  onToggle,
}: {
  strictMode: boolean
  onToggle: (val: boolean) => void
}) {
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">Paramètres</h2>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex items-center justify-between">
        <div>
          <p className="font-medium text-gray-800">Mode strict 🔒</p>
          <p className="text-xs text-gray-500 mt-0.5">
            Impose un délai de 30 secondes avant confirmation d'une tâche sur le kiosque.
          </p>
        </div>
        <button
          onClick={() => onToggle(!strictMode)}
          className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none ${
            strictMode ? 'bg-blue-500' : 'bg-gray-200'
          }`}
          role="switch"
          aria-checked={strictMode}
        >
          <span
            className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
              strictMode ? 'translate-x-6' : 'translate-x-1'
            }`}
          />
        </button>
      </div>
      {strictMode && (
        <p className="text-xs text-blue-400 mt-2 ml-1">
          ✓ Mode strict activé — le kiosque affichera un compte à rebours de 30 s.
        </p>
      )}
    </section>
  )
}

// ─── Debug ──────────────────────────────────────────────────────────────────

// ─── Database schema (ADR-0025) ─────────────────────────────────────────────
//
// The backend creates missing *tables* at startup but can never add a missing
// *column* to a table that already exists, so upgrading to a release that adds
// one leaves the database a step behind and every request touching that table
// fails. This surfaces that state and offers the one repair that is safe to
// automate: adding the columns the running code already declares.

type SchemaStatus = {
  upToDate: boolean
  pending: { table: string; column: string; definition: string }[]
  blocked: { table: string; column: string; reason: string }[]
}

async function fetchSchemaStatus(): Promise<SchemaStatus> {
  const res = await fetch(`${API}/admin/schema`)
  if (!res.ok) throw new Error(`schema ${res.status}`)
  const d = await res.json()
  return { upToDate: d.up_to_date, pending: d.pending, blocked: d.blocked }
}

function SchemaSection() {
  const [status, setStatus] = useState<SchemaStatus | null>(null)
  const [applying, setApplying] = useState(false)

  const reload = useCallback(() => {
    fetchSchemaStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  useEffect(() => { reload() }, [reload])

  const apply = async () => {
    if (!window.confirm(
      "Mettre à jour la base de données ?\n\n" +
      "Seules des colonnes seront ajoutées — rien n'est supprimé ni modifié.\n" +
      "Sauvegarde recommandée avant toute opération sur la base."
    )) return
    setApplying(true)
    try {
      const res = await fetch(`${API}/admin/schema/upgrade`, { method: 'POST' })
      if (!res.ok) window.alert("La mise à jour a échoué — regarde les logs du backend.")
      reload()
    } finally {
      setApplying(false)
    }
  }

  // Nothing to say when the schema matches and never has anything blocked —
  // this is plumbing, not something a parent should have to think about.
  if (status === null || (status.upToDate && status.blocked.length === 0)) return null

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🗄️ Base de données</h2>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-3">
        {status.pending.length > 0 && (
          <>
            <p className="text-sm text-gray-700">
              La base est en retard sur le code : {status.pending.length} colonne
              {status.pending.length > 1 ? 's' : ''} manquante
              {status.pending.length > 1 ? 's' : ''}. Cela arrive après une mise à jour
              qui ajoute un champ.
            </p>
            <ul className="text-xs font-mono text-gray-500 bg-gray-50 rounded-lg p-2">
              {status.pending.map(p => (
                <li key={`${p.table}.${p.column}`}>
                  ALTER TABLE {p.table} ADD COLUMN {p.definition}
                </li>
              ))}
            </ul>
            <button
              disabled={applying}
              onClick={apply}
              className={`px-4 py-2 rounded-xl font-semibold self-start ${
                applying ? 'bg-gray-100 text-gray-400' : 'bg-blue-500 text-white hover:bg-blue-600'
              }`}
            >
              {applying ? 'Mise à jour…' : 'Mettre à jour la base'}
            </button>
          </>
        )}

        {status.blocked.length > 0 && (
          <div className="text-sm text-red-600">
            <p className="font-semibold">Intervention manuelle nécessaire :</p>
            <ul className="text-xs font-mono mt-1">
              {status.blocked.map(b => (
                <li key={`${b.table}.${b.column}`}>{b.table}.{b.column} — {b.reason}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  )
}

function DebugSection({ onResetTasks, onResetCoins }: {
  onResetTasks: () => void
  onResetCoins: () => void
}) {
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🛠️ Debug</h2>
      <p className="text-xs text-white/50 mb-3">
        Outils de réinitialisation — normalement utilisés uniquement pour le débogage,
        pas dans l'usage quotidien.
      </p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-3">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="font-medium text-gray-800">Réinitialiser les tâches</p>
            <p className="text-xs text-gray-500 mt-0.5">
              Remet toutes les tâches de tous les enfants à « non complétée ». Les pièces déjà gagnées ne sont pas touchées.
            </p>
          </div>
          <button
            onClick={onResetTasks}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-orange-100 text-orange-700 hover:bg-orange-200 font-semibold transition-colors"
          >
            🔄 Réinitialiser
          </button>
        </div>
        <div className="flex items-center justify-between gap-4 pt-3 border-t border-gray-100">
          <div>
            <p className="font-medium text-gray-800">Réinitialiser le compteur de pièces</p>
            <p className="text-xs text-gray-500 mt-0.5">
              Remet le solde de pièces de tous les enfants à zéro. L'état des tâches n'est pas touché.
            </p>
          </div>
          <button
            onClick={onResetCoins}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-red-100 text-red-700 hover:bg-red-200 font-semibold transition-colors"
          >
            🔄 Réinitialiser
          </button>
        </div>
      </div>
    </section>
  )
}

// ─── Rewards (recompensations) — parent-maintained, numbered per owner ────────
//
// Each child (or the shared "common bucket", once at least one child is
// coin-pooled — ADR-0013) has its own ordered reward list. Position #1 (the
// first non-redeemed row) is what the kiosk shows at the top of that owner's
// screen. Redeeming ("use the coins for this") is parent-triggered — not a
// child request/approval flow — and never removes the row, so a mistaken tap
// can always be undone: coins refunded, row un-greyed, back in its spot.

const COMMON_BUCKET_ID = 'common' // must match backend/app/services/rewards.py COMMON_BUCKET_ID

type Reward = {
  id: number
  ownerId: string       // a real child's id, or COMMON_BUCKET_ID
  title: string
  coinCost: number
  position: number
  redeemed: boolean
  affordable: boolean   // owner's current balance >= coinCost — drives the neutral/green styling
}

// GET/POST /children/{id}/rewards and /rewards/common response shape (see backend/app/schemas/__init__.py)
type BackendReward = {
  id: number; child_id: string; title: string; coin_cost: number; position: number
  redeemed: boolean; affordable: boolean; created_at: string
}

function fromBackendReward(r: BackendReward): Reward {
  return {
    id: r.id, ownerId: r.child_id, title: r.title, coinCost: r.coin_cost,
    position: r.position, redeemed: r.redeemed, affordable: r.affordable,
  }
}

function rewardListPath(ownerId: string): string {
  return ownerId === COMMON_BUCKET_ID ? '/rewards/common' : `/children/${ownerId}/rewards`
}

async function fetchRewards(ownerId: string): Promise<Reward[]> {
  const res = await fetch(`${API}${rewardListPath(ownerId)}`)
  if (!res.ok) throw new Error(`GET rewards failed: ${res.status}`)
  const data: BackendReward[] = await res.json()
  return data.map(fromBackendReward)
}

function createReward(ownerId: string, title: string, coinCost: number): Promise<Response> {
  return fetch(`${API}${rewardListPath(ownerId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, coin_cost: coinCost }),
  })
}

function updateReward(id: number, title: string, coinCost: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, coin_cost: coinCost }),
  })
}

function deleteRewardRequest(id: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}`, { method: 'DELETE' })
}

function moveRewardRequest(id: number, direction: 'up' | 'down'): Promise<Response> {
  return fetch(`${API}/rewards/${id}/move`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ direction }),
  })
}

function redeemRewardRequest(id: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}/redeem`, { method: 'POST' })
}

function undoRedeemRewardRequest(id: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}/undo-redeem`, { method: 'POST' })
}

type RewardFormState = { title: string; coinCost: string }
const EMPTY_REWARD_FORM: RewardFormState = { title: '', coinCost: '' }

function OwnerRewardList({
  ownerId, ownerLabel, ownerColor, rewards, onCreate, onUpdate, onDelete, onMove, onRedeem, onUndoRedeem,
}: {
  ownerId: string
  ownerLabel: string
  ownerColor: string
  rewards: Reward[]
  onCreate: (ownerId: string, title: string, coinCost: number) => void
  onUpdate: (id: number, title: string, coinCost: number) => void
  onDelete: (id: number) => void
  onMove: (id: number, direction: 'up' | 'down') => void
  onRedeem: (id: number) => void
  onUndoRedeem: (id: number) => void
}) {
  const icon = useRewardUnitIcon()
  const [form, setForm] = useState<RewardFormState>(EMPTY_REWARD_FORM)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editForm, setEditForm] = useState<RewardFormState>(EMPTY_REWARD_FORM)
  const [error, setError] = useState('')

  const sorted = [...rewards].sort((a, b) => a.position - b.position)
  // The first non-redeemed row, in display order — what the kiosk shows up top.
  const kioskRewardId = sorted.find(r => !r.redeemed)?.id

  const validate = (f: RewardFormState): string => {
    if (!f.title.trim()) return 'Le nom est requis.'
    const cost = Number(f.coinCost)
    if (!Number.isInteger(cost) || cost < 1) return 'Le coût doit être un entier ≥ 1.'
    return ''
  }

  const submitNew = () => {
    const err = validate(form)
    if (err) { setError(err); return }
    onCreate(ownerId, form.title.trim(), Number(form.coinCost))
    setForm(EMPTY_REWARD_FORM); setError('')
  }

  const startEdit = (r: Reward) => {
    setEditingId(r.id)
    setEditForm({ title: r.title, coinCost: String(r.coinCost) })
    setError('')
  }

  const cancelEdit = () => { setEditingId(null); setEditForm(EMPTY_REWARD_FORM); setError('') }

  const submitEdit = () => {
    const err = validate(editForm)
    if (err) { setError(err); return }
    onUpdate(editingId as number, editForm.title.trim(), Number(editForm.coinCost))
    setEditingId(null); setEditForm(EMPTY_REWARD_FORM); setError('')
  }

  return (
    <div className="mb-6">
      <h3 className="text-sm font-bold uppercase tracking-wide mb-2" style={{ color: ownerColor }}>
        {ownerLabel}
      </h3>

      <div className="flex flex-col gap-2 mb-3">
        {sorted.map((r, i) => (
          <div
            key={r.id}
            className={`flex items-center gap-2 bg-white rounded-2xl px-4 py-3 shadow ${r.redeemed ? 'opacity-50' : ''}`}
          >
            <span className="w-5 shrink-0 text-center font-bold text-gray-400">{i + 1}</span>
            {editingId === r.id ? (
              <>
                <input
                  className="flex-1 border rounded-lg px-2 py-1 text-sm"
                  value={editForm.title}
                  onChange={e => setEditForm(f => ({ ...f, title: e.target.value }))}
                />
                <input
                  type="number" min={1}
                  className="w-16 border rounded-lg px-2 py-1 text-sm text-center"
                  value={editForm.coinCost}
                  onChange={e => setEditForm(f => ({ ...f, coinCost: e.target.value }))}
                />
                <span className="text-gray-400 text-sm">{icon}</span>
                <button onClick={submitEdit} className="shrink-0 text-green-600 font-semibold text-sm hover:underline">Sauver</button>
                <button onClick={cancelEdit} className="shrink-0 text-gray-400 text-sm hover:underline">Annuler</button>
              </>
            ) : (
              <>
                {r.id === kioskRewardId && (
                  <span className="shrink-0 text-[10px] px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 font-semibold">
                    📺 sur le kiosque
                  </span>
                )}
                <span className={`flex-1 text-sm font-medium truncate ${r.redeemed ? 'line-through text-gray-400' : 'text-gray-800'}`}>
                  {r.title}
                </span>
                <span
                  className={`shrink-0 text-sm font-semibold px-2 py-0.5 rounded-full ${
                    r.redeemed ? 'bg-gray-100 text-gray-400'
                    : r.affordable ? 'bg-green-100 text-green-700'
                    : 'bg-gray-100 text-gray-600'
                  }`}
                >
                  {icon} {r.coinCost}
                </span>
                {r.redeemed ? (
                  <button
                    onClick={() => onUndoRedeem(r.id)}
                    className="shrink-0 text-xs px-3 py-1 rounded-lg bg-amber-100 text-amber-700 hover:bg-amber-200 font-semibold transition-colors"
                    title="Rendre les pièces et remettre la récompense à sa place"
                  >
                    ↩ Annuler
                  </button>
                ) : (
                  <>
                    <button
                      onClick={() => onMove(r.id, 'up')} disabled={i === 0}
                      className="shrink-0 text-gray-400 hover:text-gray-700 disabled:opacity-25 disabled:hover:text-gray-400 px-1"
                      title="Monter"
                    >▲</button>
                    <button
                      onClick={() => onMove(r.id, 'down')} disabled={i === sorted.length - 1}
                      className="shrink-0 text-gray-400 hover:text-gray-700 disabled:opacity-25 disabled:hover:text-gray-400 px-1"
                      title="Descendre"
                    >▼</button>
                    <button onClick={() => startEdit(r)} className="shrink-0 text-blue-500 text-xs hover:underline">Modifier</button>
                    <button onClick={() => onDelete(r.id)} className="shrink-0 text-red-400 text-xs hover:underline">Suppr.</button>
                    <button
                      onClick={() => onRedeem(r.id)}
                      className="shrink-0 text-xs px-3 py-1.5 rounded-lg bg-purple-500 text-white hover:bg-purple-600 active:scale-95 font-semibold transition-all"
                      title="Marque cette récompense comme utilisée et débite les pièces"
                    >
                      {icon} Utiliser
                    </button>
                  </>
                )}
              </>
            )}
          </div>
        ))}
        {sorted.length === 0 && (
          <p className="text-white/40 text-xs italic">Aucune récompense pour l'instant.</p>
        )}
      </div>

      <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2">
        {error && <p className="text-red-500 text-xs">{error}</p>}
        <div className="flex gap-2">
          <input
            className="flex-1 border rounded-lg px-3 py-2 text-sm"
            placeholder="Nouvelle récompense"
            value={form.title}
            onChange={e => setForm(f => ({ ...f, title: e.target.value }))}
            onKeyDown={e => e.key === 'Enter' && submitNew()}
          />
          <input
            type="number" min={1}
            className="w-20 border rounded-lg px-2 py-2 text-sm text-center"
            placeholder={icon}
            value={form.coinCost}
            onChange={e => setForm(f => ({ ...f, coinCost: e.target.value }))}
            onKeyDown={e => e.key === 'Enter' && submitNew()}
          />
          <button
            onClick={submitNew}
            className="px-4 py-2 bg-blue-500 text-white rounded-xl text-sm font-semibold hover:bg-blue-600 active:scale-95 transition-all"
          >
            + Ajouter
          </button>
        </div>
      </div>
    </div>
  )
}

function RewardsManager({
  children, rewardsByOwner, onCreate, onUpdate, onDelete, onMove, onRedeem, onUndoRedeem,
}: {
  children: ChildSummary[]
  rewardsByOwner: Record<string, Reward[]>
  onCreate: (ownerId: string, title: string, coinCost: number) => void
  onUpdate: (id: number, title: string, coinCost: number) => void
  onDelete: (id: number) => void
  onMove: (id: number, direction: 'up' | 'down') => void
  onRedeem: (id: number) => void
  onUndoRedeem: (id: number) => void
}) {
  const hasPool = children.some(c => c.coinPool)

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-1">🎯 Récompenses</h2>
      <p className="text-xs text-white/50 mb-3">
        Liste numérotée par enfant (ou pour la cagnotte familiale) — la récompense n°1 non
        utilisée est celle affichée en haut de l'écran du kiosque, et passe au vert dès que
        l'enfant a assez de pièces. « Utiliser » débite les pièces et grise la ligne sans la
        supprimer — « Annuler » rend les pièces et la remet à sa place.
      </p>
      {children.map(child => (
        <OwnerRewardList
          key={child.id}
          ownerId={child.id}
          ownerLabel={child.name}
          ownerColor={child.color}
          rewards={rewardsByOwner[child.id] ?? []}
          onCreate={onCreate} onUpdate={onUpdate} onDelete={onDelete}
          onMove={onMove} onRedeem={onRedeem} onUndoRedeem={onUndoRedeem}
        />
      ))}
      {hasPool && (
        <OwnerRewardList
          ownerId={COMMON_BUCKET_ID}
          ownerLabel="👨‍👩‍👧‍👦 Cagnotte familiale"
          ownerColor="#a855f7"
          rewards={rewardsByOwner[COMMON_BUCKET_ID] ?? []}
          onCreate={onCreate} onUpdate={onUpdate} onDelete={onDelete}
          onMove={onMove} onRedeem={onRedeem} onUndoRedeem={onUndoRedeem}
        />
      )}
    </section>
  )
}

// Today's gained/lost coins shown side by side rather than netted — a big
// same-day loss (a reward redemption, a countdown penalty) would otherwise
// cancel out what was earned and show a confusing net figure like "-195".
function TodaySummary({ gained, lost }: { gained: number; lost: number }) {
  return (
    <>
      <span className="text-green-600">+{gained}</span>
      {lost > 0 && <span className="text-red-500"> -{lost}</span>}
    </>
  )
}

function ChildCard({ child }: { child: ChildSummary }) {
  const icon = useRewardUnitIcon()
  return (
    <div
      className="rounded-2xl p-5 shadow flex flex-col gap-2"
      style={{ borderLeft: `6px solid ${child.color}`, background: '#fff' }}
    >
      <div className="flex items-center justify-between">
        <span className="text-xl font-bold">{child.name}</span>
        <span className="text-2xl font-semibold">{icon} {child.coins}</span>
      </div>
      <span className="text-xs text-gray-400">
        <TodaySummary gained={child.coinsGainedToday} lost={child.coinsLostToday} /> {icon} aujourd'hui
      </span>
    </div>
  )
}

// ─── Homework provider module (ADR-0022) ────────────────────────────────────
//
// The admin app talks to the module directly rather than through the backend:
// its admin surface is its own (another country's module is free to expose a
// different one), and the backend only ever speaks the country-agnostic
// provider contract. The module allows this origin in its CORS config.

const HOMEWORK_API = `${window.location.protocol}//${window.location.hostname}:8001`

type SyncStatus = {
  childId: string; name: string; schoolClass: string; status: string; detail: string
  lastRunAt: string | null; lastSuccessAt: string | null
  homeworkTotal: number; pendingSync: number
}

type ModuleSubject = {
  id: number; schoolYearId: number; name: string; displayName: string
  color: string; homeworkCount: number
}

type SchoolYear = {
  id: number; label: string; startsOn: string; endsOn: string
  isActive: boolean; homeworkCount: number
}

async function fetchModuleStatus(): Promise<SyncStatus[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/status`)
  if (!res.ok) throw new Error(`status ${res.status}`)
  return (await res.json()).map((s: Record<string, never>) => ({
    childId: s['child_id'], name: s['name'], schoolClass: s['school_class'],
    status: s['status'], detail: s['detail'],
    lastRunAt: s['last_run_at'], lastSuccessAt: s['last_success_at'],
    homeworkTotal: s['homework_total'], pendingSync: s['pending_sync'],
  }))
}

async function fetchModuleSubjects(): Promise<ModuleSubject[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/subjects`)
  if (!res.ok) throw new Error(`subjects ${res.status}`)
  return (await res.json()).map((s: Record<string, never>) => ({
    id: s['id'], schoolYearId: s['school_year_id'], name: s['name'],
    displayName: s['display_name'], color: s['color'], homeworkCount: s['homework_count'],
  }))
}

async function fetchSchoolYears(): Promise<SchoolYear[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/school-years`)
  if (!res.ok) throw new Error(`years ${res.status}`)
  return (await res.json()).map((y: Record<string, never>) => ({
    id: y['id'], label: y['label'], startsOn: y['starts_on'], endsOn: y['ends_on'],
    isActive: y['is_active'], homeworkCount: y['homework_count'],
  }))
}

// Completions live on the *backend*, not the module — that is where the coin
// ledger is, and undoing has to move coins as well as un-tick upstream.
type HomeworkCompletion = {
  id: string; childId: string; subject: string; dueDate: string
  coinsAwarded: number; aheadOfHorizon: boolean; completedAt: string; undoneAt: string | null
}

async function fetchHomeworkCompletions(): Promise<HomeworkCompletion[]> {
  const res = await fetch(`${API}/homework/completions?limit=30`)
  if (!res.ok) throw new Error(`completions ${res.status}`)
  return (await res.json()).map((c: Record<string, never>) => ({
    id: c['id'], childId: c['child_id'], subject: c['subject'], dueDate: c['due_date'],
    coinsAwarded: c['coins_awarded'], aheadOfHorizon: c['ahead_of_horizon'],
    completedAt: c['completed_at'], undoneAt: c['undone_at'],
  }))
}

function syncStatusLabel(status: string): { text: string; className: string } {
  if (status === 'ok') return { text: 'OK', className: 'bg-green-100 text-green-700' }
  if (status === 'error') return { text: 'Erreur', className: 'bg-red-100 text-red-700' }
  return { text: 'Jamais lancé', className: 'bg-gray-100 text-gray-600' }
}

function SubjectRow({ subject, onSave }: {
  subject: ModuleSubject
  onSave: (id: number, patch: { color?: string; display_name?: string }) => void
}) {
  const [color, setColor] = useState(subject.color)
  const [displayName, setDisplayName] = useState(subject.displayName)

  // The module seeds colours from what the school's own system publishes, so
  // an untouched row already looks right — this is an override, not a blank.
  const dirty = color !== subject.color || displayName !== subject.displayName

  return (
    <div className="flex items-center gap-2 flex-wrap py-1.5 border-b last:border-b-0">
      <input
        type="color"
        className="w-9 h-9 rounded cursor-pointer border"
        value={color}
        onChange={e => setColor(e.target.value)}
        aria-label={`Couleur ${subject.name}`}
      />
      <span className="text-sm font-mono text-gray-500 w-20 shrink-0">{color}</span>
      <span className="text-sm font-semibold flex-1 min-w-[8rem]">{subject.name}</span>
      <input
        className="border rounded-lg px-2 py-1 text-sm w-44"
        placeholder="Nom affiché (optionnel)"
        value={displayName}
        onChange={e => setDisplayName(e.target.value)}
      />
      <span className="text-xs text-gray-400 w-16 text-right">{subject.homeworkCount} devoirs</span>
      <button
        disabled={!dirty}
        onClick={() => onSave(subject.id, { color, display_name: displayName })}
        className={`px-3 py-1 rounded-lg text-sm font-semibold ${
          dirty ? 'bg-blue-500 text-white hover:bg-blue-600' : 'bg-gray-100 text-gray-300'
        }`}
      >
        Enregistrer
      </button>
    </div>
  )
}

function HomeworkCompletionsCard({ completions, undoing, onUndo }: {
  completions: HomeworkCompletion[]; undoing: string | null
  onUndo: (c: HomeworkCompletion) => void
}) {
  const icon = useRewardUnitIcon()
  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-1">Devoirs cochés</h3>
      <p className="text-xs text-gray-400 mb-2">
        Annuler rend les pièces et décoche aussi le devoir dans Pronote. Le devoir
        redevient à faire sur le kiosque.
      </p>
      {completions.length === 0 && (
        <p className="text-sm text-gray-500">Aucun devoir coché pour l'instant.</p>
      )}
      {completions.map(c => (
        <div key={c.id} className="flex items-center gap-2 flex-wrap py-1.5 border-b last:border-b-0">
          <span className={`text-sm font-semibold ${c.undoneAt ? 'line-through text-gray-400' : ''}`}>
            {c.subject}
          </span>
          <span className="text-xs text-gray-400">
            pour le {new Date(`${c.dueDate}T00:00:00`).toLocaleDateString('fr-FR', {
              day: 'numeric', month: 'short',
            })}
          </span>
          {c.coinsAwarded > 0 && !c.undoneAt && (
            <span className="text-xs font-semibold text-amber-600">
              {icon} {c.coinsAwarded}{c.aheadOfHorizon ? ' (avance)' : ''}
            </span>
          )}
          <span className="text-xs text-gray-400">{formatRelativeTime(c.completedAt)}</span>
          <span className="ml-auto">
            {c.undoneAt ? (
              <span className="text-xs text-gray-400">annulé</span>
            ) : (
              <button
                disabled={undoing === c.id}
                onClick={() => onUndo(c)}
                className={`px-3 py-1 rounded-lg text-sm font-semibold ${
                  undoing === c.id
                    ? 'bg-gray-100 text-gray-300'
                    : 'bg-gray-100 hover:bg-gray-200 text-gray-700'
                }`}
              >
                ↩ Annuler
              </button>
            )}
          </span>
        </div>
      ))}
    </div>
  )
}

function HomeworkModuleManager() {
  const [status, setStatus] = useState<SyncStatus[]>([])
  const [subjects, setSubjects] = useState<ModuleSubject[]>([])
  const [years, setYears] = useState<SchoolYear[]>([])
  const [reachable, setReachable] = useState<'checking' | 'ok' | 'down'>('checking')
  const [syncing, setSyncing] = useState(false)
  const [yearFilter, setYearFilter] = useState<number | null>(null)
  const [completions, setCompletions] = useState<HomeworkCompletion[]>([])
  const [undoing, setUndoing] = useState<string | null>(null)

  const reload = useCallback(() => {
    // Completions come from the backend and must not be lost just because the
    // module is unreachable — undo is exactly what a parent reaches for when
    // something has gone wrong.
    fetchHomeworkCompletions().then(setCompletions).catch(() => setCompletions([]))
    Promise.all([fetchModuleStatus(), fetchModuleSubjects(), fetchSchoolYears()])
      .then(([s, subj, y]) => {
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
        window.alert(res.status === 503
          ? "Le module devoirs est injoignable — réessaie quand il sera de retour."
          : "Impossible d'annuler ce devoir.")
      }
      reload()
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

  // Nothing configured at all is the normal state for a household without a
  // school system the module supports — say so plainly instead of showing an
  // empty dashboard that reads as breakage.
  if (reachable === 'down') {
    return (
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">📚 Module devoirs</h2>
        <div className="bg-white rounded-2xl px-4 py-3 shadow text-sm text-gray-500 mb-4">
          Module injoignable sur <code className="font-mono">{HOMEWORK_API}</code>. C'est normal
          s'il n'est pas déployé ; sinon vérifie le conteneur <code className="font-mono">kids-tada-school-pronote</code>.
        </div>
        {/* Still listed while the module is down: a parent looking for undo is
            usually here *because* something went wrong. The undo itself needs
            the module (it un-ticks upstream too) and will say so if it fails. */}
        <HomeworkCompletionsCard
          completions={completions} undoing={undoing} onUndo={undoCompletion}
        />
      </section>
    )
  }

  const shownSubjects = subjects.filter(s => yearFilter === null || s.schoolYearId === yearFilter)

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">📚 Module devoirs</h2>
      <p className="text-xs text-white/50 mb-3">
        Les devoirs viennent du système de l'école, pas de Google Tasks. Le module garde sa
        propre base ; ici tu règles les couleurs par matière et les années scolaires.
      </p>

      {/* Connection health, per child */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4 flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-700">Connexion</h3>
          <button
            disabled={syncing}
            onClick={runSync}
            className={`px-3 py-1.5 rounded-lg text-sm font-semibold ${
              syncing ? 'bg-gray-100 text-gray-400' : 'bg-blue-500 text-white hover:bg-blue-600'
            }`}
          >
            {syncing ? 'Synchronisation…' : '🔄 Synchroniser maintenant'}
          </button>
        </div>
        {status.length === 0 && (
          <p className="text-sm text-gray-500">Aucun enfant configuré dans le module.</p>
        )}
        {status.map(s => {
          const label = syncStatusLabel(s.status)
          return (
            <div key={s.childId} className="flex items-center gap-2 flex-wrap text-sm border-t pt-2">
              <span className="font-semibold">{s.name}</span>
              {s.schoolClass && <span className="text-gray-500">{s.schoolClass}</span>}
              <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${label.className}`}>
                {label.text}
              </span>
              <span className="text-xs text-gray-400">
                {s.homeworkTotal} devoirs
                {s.pendingSync > 0 && ` · ${s.pendingSync} en attente d'envoi`}
              </span>
              <span className="ml-auto text-xs text-gray-400">
                {s.lastSuccessAt ? `dernière sync ${formatRelativeTime(s.lastSuccessAt)}` : 'jamais'}
              </span>
              {s.status === 'error' && s.detail && (
                <p className="w-full text-xs text-red-500 font-mono break-all">{s.detail}</p>
              )}
            </div>
          )
        })}
      </div>

      {/* School years */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
        <h3 className="text-sm font-semibold text-gray-700 mb-2">Années scolaires</h3>
        {years.length === 0 && <p className="text-sm text-gray-500">Aucune année pour l'instant.</p>}
        {years.map(y => (
          <div key={y.id} className="flex items-center gap-2 flex-wrap py-1.5 border-b last:border-b-0">
            <input
              className="border rounded-lg px-2 py-1 text-sm w-32"
              defaultValue={y.label}
              onBlur={e => e.target.value !== y.label && patchYear(y.id, { label: e.target.value })}
            />
            <span className="text-xs text-gray-400">{y.homeworkCount} devoirs</span>
            {y.isActive ? (
              <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-green-100 text-green-700">
                Année en cours
              </span>
            ) : (
              <button
                onClick={() => patchYear(y.id, { is_active: true })}
                className="px-3 py-1 rounded-lg text-sm bg-gray-100 hover:bg-gray-200"
              >
                Définir comme année en cours
              </button>
            )}
          </div>
        ))}
      </div>

      <HomeworkCompletionsCard
        completions={completions} undoing={undoing} onUndo={undoCompletion}
      />

      {/* Subject colours — what the kiosk renders on each homework card */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow">
        <div className="flex items-center justify-between mb-2 gap-2 flex-wrap">
          <h3 className="text-sm font-semibold text-gray-700">Couleurs par matière</h3>
          {years.length > 1 && (
            <select
              className="border rounded-lg px-2 py-1 text-sm"
              value={yearFilter ?? ''}
              onChange={e => setYearFilter(Number(e.target.value))}
            >
              {years.map(y => <option key={y.id} value={y.id}>{y.label}</option>)}
            </select>
          )}
        </div>
        {shownSubjects.length === 0 && (
          <p className="text-sm text-gray-500">
            Aucune matière encore — lance une synchronisation.
          </p>
        )}
        {shownSubjects.map(s => (
          <SubjectRow key={s.id} subject={s} onSave={saveSubject} />
        ))}
      </div>
    </section>
  )
}

// ─── Grades on the kiosk (ADR-0028) ─────────────────────────────────────────
//
// One household-wide setting: the grading scale (e.g. France's 0-20) and the
// range within it that is "good enough" — both to show a child at all, and
// to pay a coin for. Lives on the backend (it's coin/display policy, not
// Pronote data), unlike the module-hosted subject colours above.

type GradeSettings = { scaleMax: number; coinThresholdMin: number; coinThresholdMax: number }

type BackendGradeSettings = {
  scale_max: number; coin_threshold_min: number; coin_threshold_max: number
}

function fromBackendGradeSettings(d: BackendGradeSettings): GradeSettings {
  return { scaleMax: d.scale_max, coinThresholdMin: d.coin_threshold_min, coinThresholdMax: d.coin_threshold_max }
}

async function fetchGradeSettings(): Promise<GradeSettings> {
  const res = await fetch(`${API}/admin/grade-settings`)
  if (!res.ok) throw new Error(`grade-settings ${res.status}`)
  return fromBackendGradeSettings(await res.json())
}

function saveGradeSettings(settings: GradeSettings): Promise<Response> {
  return fetch(`${API}/admin/grade-settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      scale_max: settings.scaleMax,
      coin_threshold_min: settings.coinThresholdMin,
      coin_threshold_max: settings.coinThresholdMax,
    }),
  })
}

function GradeSettingsManager() {
  const [saved, setSaved] = useState<GradeSettings | null>(null)
  const [scaleMax, setScaleMax] = useState(20)
  const [min, setMin] = useState(16)
  const [max, setMax] = useState(20)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    fetchGradeSettings().then(s => {
      setSaved(s); setScaleMax(s.scaleMax); setMin(s.coinThresholdMin); setMax(s.coinThresholdMax)
    }).catch(() => setSaved(null))
  }, [])

  const dirty = saved !== null && (
    scaleMax !== saved.scaleMax || min !== saved.coinThresholdMin || max !== saved.coinThresholdMax
  )

  const save = async () => {
    setSaving(true)
    try {
      const res = await saveGradeSettings({ scaleMax, coinThresholdMin: min, coinThresholdMax: max })
      if (res.ok) {
        const updated = fromBackendGradeSettings(await res.json())
        setSaved(updated)
      } else {
        window.alert("Plage invalide — vérifie que min ≤ max ≤ note maximale.")
      }
    } finally {
      setSaving(false)
    }
  }

  // A slider's own onChange can't see the other slider's value mid-drag, so
  // each clamps against the other's *current* state rather than trusting the
  // dragged value alone — otherwise a fast drag could momentarily invert them.
  const onMinChange = (value: number) => setMin(Math.min(value, max))
  const onMaxChange = (value: number) => setMax(Math.max(value, min))

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🌟 Notes (Pronote)</h2>
      <p className="text-xs text-white/50 mb-3">
        Une nouvelle note dans cette plage apparaît tout en haut de l'écran du kiosque ; l'enfant
        la coche pour gagner une pièce. En dehors de la plage, la note n'est simplement pas
        montrée — pas de mise en avant inutile des mauvaises notes.
      </p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-4">
        <label className="flex items-center gap-3 text-sm">
          <span className="font-medium text-gray-700 shrink-0">Notée sur</span>
          <input
            type="number"
            min={1}
            className="border rounded-lg px-2 py-1 w-20 text-sm"
            value={scaleMax}
            onChange={e => setScaleMax(Number(e.target.value))}
          />
        </label>

        <div className="flex flex-col gap-1">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium text-gray-700">Plage qui rapporte une pièce</span>
            <span className="font-mono text-gray-500">{min} – {max} / {scaleMax}</span>
          </div>
          <input
            type="range" min={0} max={scaleMax} step={0.5}
            value={min}
            onChange={e => onMinChange(Number(e.target.value))}
            aria-label="Note minimum"
          />
          <input
            type="range" min={0} max={scaleMax} step={0.5}
            value={max}
            onChange={e => onMaxChange(Number(e.target.value))}
            aria-label="Note maximum"
          />
        </div>

        <button
          disabled={!dirty || saving}
          onClick={save}
          className={`px-4 py-2 rounded-xl font-semibold self-start ${
            dirty && !saving ? 'bg-blue-500 text-white hover:bg-blue-600' : 'bg-gray-100 text-gray-300'
          }`}
        >
          {saving ? 'Enregistrement…' : 'Enregistrer'}
        </button>
      </div>
    </section>
  )
}

// ─── Reward unit icon (ADR-0036) ────────────────────────────────────────────
//
// Which glyph the kiosk and Admin render for the reward currency — cosmetic
// only, no effect on coin math or on any of the French "pièce(s)" copy.

const REWARD_UNIT_OPTIONS: { value: string; label: string }[] = [
  { value: 'coin', label: '🪙 Pièces' },
  { value: 'star', label: '⭐ Étoiles' },
  { value: 'heart', label: '❤️ Cœurs' },
]

async function fetchRewardUnit(): Promise<string> {
  const res = await fetch(`${API}/admin/reward-unit`)
  if (!res.ok) throw new Error(`reward-unit ${res.status}`)
  return (await res.json()).unit
}

function saveRewardUnit(unit: string): Promise<Response> {
  return fetch(`${API}/admin/reward-unit`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ unit }),
  })
}

function RewardUnitManager({ onSaved }: { onSaved: (unit: string) => void }) {
  const [saved, setSaved] = useState<string | null>(null)
  const [unit, setUnit] = useState('coin')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    fetchRewardUnit().then(u => { setSaved(u); setUnit(u) }).catch(() => setSaved(null))
  }, [])

  const dirty = saved !== null && unit !== saved

  const save = async () => {
    setSaving(true)
    try {
      const res = await saveRewardUnit(unit)
      if (res.ok) {
        const updated: string = (await res.json()).unit
        setSaved(updated)
        onSaved(updated)
      } else {
        window.alert("Ça n'a pas marché — réessaie.")
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🪙 Unité de récompense</h2>
      <p className="text-xs text-white/50 mb-3">
        Le symbole affiché partout sur le kiosque et dans Admin à la place des pièces.
      </p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-wrap items-center gap-3">
        <select
          className="border rounded-lg px-2 py-2 text-sm"
          value={unit}
          onChange={e => setUnit(e.target.value)}
        >
          {REWARD_UNIT_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <button
          disabled={!dirty || saving}
          onClick={save}
          className={`px-4 py-2 rounded-xl font-semibold ${
            dirty && !saving ? 'bg-blue-500 text-white hover:bg-blue-600' : 'bg-gray-100 text-gray-300'
          }`}
        >
          {saving ? 'Enregistrement…' : 'Enregistrer'}
        </button>
      </div>
    </section>
  )
}

export default function App() {
  const [children, setChildren] = useState<ChildSummary[]>([])
  const [rewardUnit, setRewardUnit] = useState('coin')
  const [tasks, setTasks] = useState<Task[]>([])
  const [coins, setCoins] = useState<Record<string, number>>({})
  const [coinsGainedToday, setCoinsGainedToday] = useState<Record<string, number>>({})
  const [coinsLostToday, setCoinsLostToday] = useState<Record<string, number>>({})
  const [listIssuesByChild, setListIssuesByChild] = useState<Record<string, ListIssue[]>>({})
  const [strictMode, setStrictMode] = useState(() => localStorage.getItem('strict_mode') === 'true')
  const [health, setHealth] = useState<'checking' | 'ok' | 'down'>('checking')
  const [backendVersion, setBackendVersion] = useState<VersionInfo | null>(null)
  const [adminVersion, setAdminVersion] = useState<VersionInfo | null>(null)

  useEffect(() => {
    fetchVersion(`${API}/version`).then(setBackendVersion)
    fetchVersion('/version.json').then(setAdminVersion)
  }, [])

  useEffect(() => {
    fetch(`${API}/config`)
      .then(r => r.json())
      .then(data => {
        const loaded: ChildSummary[] = (data.children ?? []).map((c: {
          id: string; name: string; color: string; coin_pool?: boolean
        }) => ({
          id: c.id, name: c.name, color: c.color, coinPool: c.coin_pool ?? false,
          coins: 0, coinsGainedToday: 0, coinsLostToday: 0,
        }))
        setChildren(loaded)
        setRewardUnit(data.reward_unit ?? 'coin')
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    fetch(`${API}/health`)
      .then(r => r.ok ? setHealth('ok') : setHealth('down'))
      .catch(() => setHealth('down'))
  }, [])

  // Real task + coin data, one fetch per child — same endpoint the kiosk screen uses.
  const refreshTasksAndCoins = useCallback(() => {
    if (children.length === 0) return
    Promise.all(
      children.map(child =>
        fetchTasksForChild(child.id)
          .then(result => ({ childId: child.id, ...result }))
          .catch(() => ({
            childId: child.id, tasks: [] as Task[], coins: 0,
            coinsGainedToday: 0, coinsLostToday: 0, listIssues: [] as ListIssue[],
          }))
      )
    ).then(results => {
      setTasks(results.flatMap(r => r.tasks))
      setCoins(Object.fromEntries(results.map(r => [r.childId, r.coins])))
      setCoinsGainedToday(Object.fromEntries(results.map(r => [r.childId, r.coinsGainedToday])))
      setCoinsLostToday(Object.fromEntries(results.map(r => [r.childId, r.coinsLostToday])))
      setListIssuesByChild(Object.fromEntries(results.map(r => [r.childId, r.listIssues])))
    })
  }, [children])

  useEffect(() => {
    refreshTasksAndCoins()
    const id = setInterval(refreshTasksAndCoins, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshTasksAndCoins])

  const [bonuses, setBonuses] = useState<Bonus[]>([])
  const refreshBonuses = useCallback(() => {
    fetchBonuses().then(setBonuses).catch(() => {})
  }, [])

  useEffect(() => {
    refreshBonuses()
    const id = setInterval(refreshBonuses, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshBonuses])

  // Countdowns — polled faster than everything else on this page so a
  // penalty the backend applies automatically (timeout sweep) shows up here
  // promptly while a parent is watching one play out.
  const [countdowns, setCountdowns] = useState<Countdown[]>([])
  const refreshCountdowns = useCallback(() => {
    fetchCountdowns().then(setCountdowns).catch(() => {})
  }, [])

  useEffect(() => {
    refreshCountdowns()
    const id = setInterval(refreshCountdowns, 5_000)
    return () => clearInterval(id)
  }, [refreshCountdowns])

  // Rewards — one fetch per child, plus the shared common bucket once any
  // child is coin-pooled (same per-owner fan-out as refreshTasksAndCoins).
  const [rewardsByOwner, setRewardsByOwner] = useState<Record<string, Reward[]>>({})
  const refreshRewards = useCallback(() => {
    if (children.length === 0) return
    const ownerIds = [
      ...children.map(c => c.id),
      ...(children.some(c => c.coinPool) ? [COMMON_BUCKET_ID] : []),
    ]
    Promise.all(
      ownerIds.map(id => fetchRewards(id).then(r => [id, r] as const).catch(() => [id, []] as const))
    ).then(entries => setRewardsByOwner(Object.fromEntries(entries)))
  }, [children])

  useEffect(() => {
    refreshRewards()
    const id = setInterval(refreshRewards, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshRewards])

  // Cheap counts only (no image bytes) — feeds the badges on both GIF review
  // section headers even before either section's own click-to-load happens.
  const [gifStats, setGifStats] = useState<GifStats>({
    pendingCount: 0, approvedCount: 0, giphyMaxKeptOnDisk: 300, dailyDownloadHour: 3, timezone: 'Europe/Paris',
  })
  const refreshGifStats = useCallback(() => {
    fetchGifStats().then(setGifStats).catch(() => {})
  }, [])

  useEffect(() => {
    refreshGifStats()
    const id = setInterval(refreshGifStats, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refreshGifStats])

  // Giphy keywords — one fetch per child, same pattern as refreshTasksAndCoins.
  const [giphyKeywords, setGiphyKeywords] = useState<Record<string, GiphyKeywords>>({})
  const refreshGiphyKeywords = useCallback(() => {
    if (children.length === 0) return
    Promise.all(children.map(child => fetchGiphyKeywords(child.id).catch(() => null))).then(results => {
      setGiphyKeywords(Object.fromEntries(
        results.filter((r): r is GiphyKeywords => r !== null).map(r => [r.childId, r])
      ))
    })
  }, [children])

  useEffect(() => {
    refreshGiphyKeywords()
  }, [refreshGiphyKeywords])

  const handleSaveGiphyKeywords = (childId: string, text: string) => {
    const keywords = text.split(/\s+/).filter(Boolean)
    saveGiphyKeywords(childId, keywords).then(refreshGiphyKeywords).catch(() => {})
  }

  const handleResetGiphyKeywords = (childId: string) => {
    resetGiphyKeywords(childId).then(refreshGiphyKeywords).catch(() => {})
  }

  const handleCreateBonus = (childId: string, amount: number, timeBand: string, message: string) => {
    fetch(`${API}/children/${childId}/bonuses`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ amount, time_band: timeBand, message: message || null }),
    }).then(refreshBonuses).catch(() => {})
  }

  const handleRevokeBonus = (bonusId: number) => {
    fetch(`${API}/bonuses/${bonusId}/revoke`, { method: 'POST' })
      .then(() => { refreshBonuses(); refreshTasksAndCoins() })
      .catch(() => {})
  }

  const handleStartCountdown = (target: string, label: string, minutes: number, penaltyCoins: number) => {
    const isPool = target === POOL_TARGET
    fetch(`${API}/countdowns`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        child_id: isPool ? null : target, pool: isPool,
        label, duration_seconds: minutes * 60, penalty_coins: penaltyCoins,
      }),
    }).then(refreshCountdowns).catch(() => {})
  }

  const handleCancelCountdown = (countdownId: number) => {
    fetch(`${API}/countdowns/${countdownId}/cancel`, { method: 'POST' }).then(refreshCountdowns).catch(() => {})
  }

  // Applies the penalty immediately, regardless of whether the child already
  // acknowledged — also moves coins, so the balance display needs refreshing too.
  const handleEnforceCountdown = (countdownId: number) => {
    fetch(`${API}/countdowns/${countdownId}/enforce`, { method: 'POST' })
      .then(() => { refreshCountdowns(); refreshTasksAndCoins() })
      .catch(() => {})
  }

  const handleCreateReward = (ownerId: string, title: string, coinCost: number) => {
    createReward(ownerId, title, coinCost).then(refreshRewards).catch(() => {})
  }

  const handleAdjustCoins = (
    childId: string, amount: number, reason: string, when: 'today' | 'yesterday'
  ) => {
    return fetch(`${API}/children/${childId}/coins/adjust`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ amount, reason: reason || null, when }),
    }).then(res => {
      if (!res.ok) throw new Error(`adjust failed: ${res.status}`)
      refreshTasksAndCoins()
    })
  }

  const handleUpdateReward = (id: number, title: string, coinCost: number) => {
    updateReward(id, title, coinCost).then(refreshRewards).catch(() => {})
  }

  const handleDeleteReward = (id: number) => {
    if (!confirm('Supprimer cette récompense ?')) return
    deleteRewardRequest(id).then(refreshRewards).catch(() => {})
  }

  const handleMoveReward = (id: number, direction: 'up' | 'down') => {
    moveRewardRequest(id, direction).then(refreshRewards).catch(() => {})
  }

  // Redeeming/undoing also affects the balance shown elsewhere on the page.
  const handleRedeemReward = (id: number) => {
    redeemRewardRequest(id).then(() => { refreshRewards(); refreshTasksAndCoins() }).catch(() => {})
  }

  const handleUndoRedeemReward = (id: number) => {
    undoRedeemRewardRequest(id).then(() => { refreshRewards(); refreshTasksAndCoins() }).catch(() => {})
  }

  // Reverses a mistaken completion — reclaims the coin via a new negative ledger
  // row, never deletes history (ADR-0014).
  const handleUndo = (task: Task) => {
    fetch(`${API}/children/${task.childId}/tasks/${task.id}/uncomplete`, { method: 'POST' })
      .then(refreshTasksAndCoins)
      .catch(() => {})
  }

  const toggleStrictMode = (val: boolean) => {
    setStrictMode(val)
    localStorage.setItem('strict_mode', val ? 'true' : 'false')
  }

  // Debug-only resets (app/api/debug.py) — never used in normal day-to-day use.
  const handleResetTasks = () => {
    if (!confirm(
      'Réinitialiser TOUTES les tâches de TOUS les enfants ? (debug)\n\n' +
      'Elles redeviendront "non complétées". Les pièces déjà gagnées ne seront pas retirées.'
    )) return
    fetch(`${API}/debug/reset-tasks`, { method: 'POST' }).then(refreshTasksAndCoins).catch(() => {})
  }

  const handleResetCoins = () => {
    if (!confirm(
      'Réinitialiser le compteur de pièces de TOUS les enfants à zéro ? (debug)\n\n' +
      'Cette action est irréversible.'
    )) return
    fetch(`${API}/debug/reset-coins`, { method: 'POST' }).then(refreshTasksAndCoins).catch(() => {})
  }

  const childrenWithCoins: ChildSummary[] = children.map(c => ({
    ...c, coins: coins[c.id] ?? 0,
    coinsGainedToday: coinsGainedToday[c.id] ?? 0, coinsLostToday: coinsLostToday[c.id] ?? 0,
  }))
  const pooledChildren = childrenWithCoins.filter(c => c.coinPool)
  const individualChildren = childrenWithCoins.filter(c => !c.coinPool)
  const familyCoins = pooledChildren[0]?.coins ?? 0
  const familyCoinsGainedToday = pooledChildren[0]?.coinsGainedToday ?? 0
  const familyCoinsLostToday = pooledChildren[0]?.coinsLostToday ?? 0
  const rewardUnitIcon = UNIT_ICONS[rewardUnit] ?? UNIT_ICONS.coin

  return (
    <RewardUnitContext.Provider value={rewardUnitIcon}>
    <div className="min-h-screen p-6 font-sans">
      {/* Header */}
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-extrabold text-white">🏠 Kids Tada — Admin</h1>
        <span
          className={`text-xs font-medium px-3 py-1 rounded-full ${
            health === 'ok'
              ? 'bg-green-100 text-green-700'
              : health === 'down'
              ? 'bg-red-100 text-red-600'
              : 'bg-gray-100 text-gray-500'
          }`}
        >
          Backend: {health === 'checking' ? '…' : health}
        </span>
      </div>

      <nav className="flex gap-4 text-xs text-white/70 mb-8">
        <a
          href={`${window.location.protocol}//${window.location.hostname}:12345/`}
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          📺 Écran kiosque
        </a>
        <a
          href="https://github.com/rbrackma/kids-tada"
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          💻 Code source
        </a>
        <a
          href={`${DOCS_ORIGIN}/doc-as-code-architecture/`}
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          📐 Architecture technique
        </a>
        <a
          href={`${DOCS_ORIGIN}/doc-as-code-specifications/`}
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          📋 Flux fonctionnels
        </a>
      </nav>

      <ListComplianceBanner children={children} issuesByChild={listIssuesByChild} />

      {/* Children overview — pooled children share one card (ADR-0013) */}
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">Solde des pièces</h2>
        <div className="grid grid-cols-2 gap-4">
          {pooledChildren.length > 0 && (
            <div
              className="rounded-2xl p-5 shadow flex flex-col gap-2 col-span-2"
              style={{ borderLeft: '6px solid #a855f7', background: '#fff' }}
            >
              <div className="flex items-center justify-between">
                <span className="text-xl font-bold">
                  👨‍👩‍👧‍👦 Cagnotte familiale
                  <span className="ml-2 text-xs font-normal text-gray-400">
                    ({pooledChildren.map(c => c.name).join(', ')})
                  </span>
                </span>
                <span className="text-2xl font-semibold">{rewardUnitIcon} {familyCoins}</span>
              </div>
              <span className="text-xs text-gray-400">
                <TodaySummary gained={familyCoinsGainedToday} lost={familyCoinsLostToday} /> {rewardUnitIcon} aujourd'hui
              </span>
            </div>
          )}
          {individualChildren.map(c => <ChildCard key={c.id} child={c} />)}
        </div>
      </section>

      {/* Coin bonuses */}
      <BonusManager
        children={childrenWithCoins}
        bonuses={bonuses}
        onCreate={handleCreateBonus}
        onRevoke={handleRevokeBonus}
      />

      {/* Direct coin add/remove — no claim step */}
      <CoinAdjustmentManager children={childrenWithCoins} onAdjust={handleAdjustCoins} />

      {/* Countdown pressure timers */}
      <CountdownManager
        children={childrenWithCoins}
        countdowns={countdowns}
        onStart={handleStartCountdown}
        onCancel={handleCancelCountdown}
        onEnforce={handleEnforceCountdown}
      />

      {/* Giphy keywords — per-child, admin-editable, DB-backed so it survives a restart */}
      <GiphyKeywordsManager
        children={childrenWithCoins}
        keywordsByChild={giphyKeywords}
        onSave={handleSaveGiphyKeywords}
        onReset={handleResetGiphyKeywords}
      />

      {/* Celebration GIFs — daily download + parent review (keep/discard) */}
      <GifPendingReview
        children={childrenWithCoins}
        pendingCount={gifStats.pendingCount}
        dailyDownloadHour={gifStats.dailyDownloadHour}
        timezone={gifStats.timezone}
        onDecided={refreshGifStats}
      />
      <GifKeptReview
        children={childrenWithCoins}
        approvedCount={gifStats.approvedCount}
        giphyMaxKeptOnDisk={gifStats.giphyMaxKeptOnDisk}
        onDecided={refreshGifStats}
      />

      {/* Today's tasks — real data from GET /children/{id}/tasks, polled every 60s */}
      <TodaysTasks tasks={tasks} children={childrenWithCoins} onUndo={handleUndo} />

      {/* Rewards (recompensations) management — numbered per-child + common bucket lists */}
      <RewardsManager
        children={childrenWithCoins}
        rewardsByOwner={rewardsByOwner}
        onCreate={handleCreateReward}
        onUpdate={handleUpdateReward}
        onDelete={handleDeleteReward}
        onMove={handleMoveReward}
        onRedeem={handleRedeemReward}
        onUndoRedeem={handleUndoRedeemReward}
      />

      {/* Homework provider module — its own container, its own admin surface */}
      <HomeworkModuleManager />

      {/* Grades on the kiosk — backend-hosted policy, not module admin (ADR-0028) */}
      <GradeSettingsManager />

      {/* Reward-unit icon — coin/star/heart, shown throughout the kiosk and Admin (ADR-0036) */}
      <RewardUnitManager onSaved={setRewardUnit} />

      {/* Scanned-document classification — its own container and admin surface (ADR-0034) */}
      <ClassifyManager children={childrenWithCoins} />

      {/* Recently changed files in each child's synced folder — optional, hidden when its container is off (ADR-0038) */}
      <StorageManager children={childrenWithCoins} />

      {/* Settings */}
      <SettingsSection strictMode={strictMode} onToggle={toggleStrictMode} />

      {/* Database schema — renders only when the DB is behind the code */}
      <SchemaSection />

      {/* Debug */}
      <DebugSection onResetTasks={handleResetTasks} onResetCoins={handleResetCoins} />

      {/* Deployment info — confirms which image/version Watchtower actually deployed */}
      <footer className="mt-8 pt-4 border-t border-white/15 flex flex-wrap gap-x-6 gap-y-1 text-xs">
        <DeploymentBadge label="kids-tada-backend" info={backendVersion} />
        <DeploymentBadge label="kids-tada-admin-ui" info={adminVersion} />
      </footer>
    </div>
    </RewardUnitContext.Provider>
  )
}
