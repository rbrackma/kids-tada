import { useEffect, useState } from 'react'
import { POOL_TARGET } from './coins'
import { API, ChildSummary, SuperHeroImages, useRewardUnitIcon } from '../shared'
import { HistoryList } from '../ui'

// Incentives: coin bonuses, Super stop / Super j'écoute countdowns and the rewards catalogue.

// ─── Coin bonuses ─────────────────────────────────────────────────────────────

// Hourly, 06:00 through 22:00 — matches the backend's TimeBand Literal (ADR-0016).
export const BONUS_TIME_OPTIONS = Array.from({ length: 17 }, (_, i) => `${String(6 + i).padStart(2, '0')}:00`)

export type Bonus = {
  id: number
  childId: string
  amount: number
  timeBand: string
  message: string | null
  claimed: boolean
  revoked: boolean
}

// GET /bonuses and POST /children/{id}/bonuses response shape (see backend/app/schemas/__init__.py)
export type BackendBonus = {
  id: number; child_id: string; amount: number; time_band: string; message: string | null
  claimed: boolean; revoked: boolean
}

export function fromBackendBonus(b: BackendBonus): Bonus {
  return {
    id: b.id, childId: b.child_id, amount: b.amount, timeBand: b.time_band, message: b.message,
    claimed: b.claimed, revoked: b.revoked,
  }
}

// Today's bonuses (ADR-0053); older ones come page by page through fetchBonusHistory.
export async function fetchBonuses(): Promise<Bonus[]> {
  const res = await fetch(`${API}/bonuses?scope=current`)
  if (!res.ok) throw new Error(`GET bonuses failed: ${res.status}`)
  const data: BackendBonus[] = await res.json()
  return data.map(fromBackendBonus)
}

export async function fetchBonusHistory(beforeId: number | null, limit: number): Promise<Bonus[]> {
  const params = new URLSearchParams({ scope: 'history', limit: String(limit) })
  if (beforeId !== null) params.set('before_id', String(beforeId))
  const res = await fetch(`${API}/bonuses?${params}`)
  if (!res.ok) throw new Error(`GET bonuses history failed: ${res.status}`)
  const data: BackendBonus[] = await res.json()
  return data.map(fromBackendBonus)
}

export function BonusManager({ children, bonuses, onCreate, onRevoke }: {
  children: ChildSummary[]
  bonuses: Bonus[]
  onCreate: (childId: string, amount: number, timeBand: string, message: string) => void
  onRevoke: (bonusId: number) => void | Promise<unknown>
}) {
  const icon = useRewardUnitIcon()
  // Bumped after a change, so the folded history shows it (ADR-0053).
  const [historyVersion, setHistoryVersion] = useState(0)
  const revoke = (id: number) => Promise.resolve(onRevoke(id)).then(() => setHistoryVersion(v => v + 1))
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

  const bonusRow = (b: Bonus) => {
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
            onClick={() => revoke(b.id)}
            className="text-xs px-3 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 font-semibold transition-colors"
            title="Annuler ce bonus — si déjà réclamé, les pièces seront retirées"
          >
            ✕ Révoquer
          </button>
        )}
      </div>
    )
  }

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
          {sorted.map(b => <div key={b.id}>{bonusRow(b)}</div>)}
        </div>
      )}

      {/* Before today: folded, 10 then 100 at a time (ADR-0053) */}
      <HistoryList<Bonus>
        fetchPage={fetchBonusHistory} getId={b => b.id} renderItem={bonusRow}
        reloadKey={historyVersion}
      />
    </section>
  )
}

// ─── Super stop & Super j'écoute (superhero countdowns, ADR-0047) ──────────
//
// Countdowns are mostly started from the kiosk's « Appeler un super-héros »
// button now; this page lets a parent adjust them (penalty, duration), call
// them off, force the penalty, or apply the doubled cheat penalty when a child
// answered « oui, j'ai arrêté » without really stopping. It also keeps each
// child's list of « choses à arrêter » the kiosk offers as one-tap choices.
// A parent can still start a Super stop from here too.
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

export async function fetchCountdownHistory(beforeId: number | null, limit: number): Promise<Countdown[]> {
  const params = new URLSearchParams({ scope: 'history', limit: String(limit) })
  if (beforeId !== null) params.set('before_id', String(beforeId))
  const res = await fetch(`${API}/countdowns?${params}`)
  if (!res.ok) throw new Error(`GET countdowns history failed: ${res.status}`)
  const data: BackendCountdown[] = await res.json()
  return data.map(fromBackendCountdown)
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

export function countdownStatusLabel(c: Countdown): { text: string; className: string } {
  if (c.penaltyApplied) {
    const coins = c.appliedPenaltyCoins ?? c.penaltyCoins
    const text = {
      enforced: `pénalité forcée (−${coins})`,
      cheat: `triche ×2 (−${coins})`,
      admitted: `a avoué (−${coins})`,
    }[c.penaltySource ?? ''] ?? `temps écoulé (−${coins})`
    return { text, className: 'bg-red-50 text-red-600' }
  }
  if (c.cancelled) return { text: 'annulée', className: 'bg-gray-100 text-gray-500' }
  if (c.superseded) return { text: 'remplacée', className: 'bg-gray-100 text-gray-500' }
  if (c.acknowledged) {
    return {
      text: c.mode === 'stop' ? 'a dit « oui, j’ai arrêté » ✓' : c.mode === 'listen' ? 'tâches faites ✓' : 'acquittée ✓',
      className: 'bg-green-50 text-green-700',
    }
  }
  return { text: 'en cours', className: 'bg-amber-50 text-amber-700 animate-pulse' }
}

const MODE_BADGE: Record<string, string> = { stop: '✋ Super stop', listen: '👂 Super j’écoute' }

// Which children get a 🦸 in their kiosk header. A child switched off here
// has no 🦸 and can't be targeted from the kiosk (and the
// backend refuses a kiosk request for them); this page can still start one.
function SuperHeroChildrenEditor({ children, onToggle }: {
  children: ChildSummary[]
  onToggle: (childId: string, enabled: boolean) => void
}) {
  if (children.length === 0) return null
  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2 mb-4">
      <h3 className="text-sm font-semibold text-gray-800">🦸 Qui a son bouton 🦸 sur le kiosque ?</h3>
      <div className="flex flex-wrap gap-2">
        {children.map(c => (
          <label
            key={c.id}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-xl border text-sm cursor-pointer select-none
              ${c.superHeroEnabled ? 'border-gray-200' : 'border-gray-200 bg-gray-50 text-gray-400'}`}
          >
            <input
              type="checkbox"
              checked={c.superHeroEnabled}
              onChange={e => onToggle(c.id, e.target.checked)}
            />
            <span className="font-semibold" style={c.superHeroEnabled ? { color: c.color } : {}}>{c.name}</span>
            {!c.superHeroEnabled && <span className="text-xs">désactivé</span>}
          </label>
        ))}
      </div>
    </div>
  )
}

// Which picture each child's superheroes show on the kiosk — or none at all
// (text-only banner), e.g. for an older child who finds the pictures babyish.
const SUPER_HERO_IMAGE_CHOICES: Record<keyof SuperHeroImages, { id: string; file: string; name: string }[]> = {
  stop: [{ id: 'super-stop', file: '/super-heroes/super-stop.jpg', name: 'Super stop' }],
  listen: [
    { id: 'super-listen', file: '/super-heroes/super-listen.jpg', name: 'Super j’écoute' },
    { id: 'super-elephant', file: '/super-heroes/super-elephant.png', name: 'Éléphant' },
  ],
}
const SUPER_HERO_MODE_LABEL: Record<keyof SuperHeroImages, string> = { stop: '✋ Super stop', listen: '👂 Super j’écoute' }

function SuperHeroImagesEditor({ children, onSet }: {
  children: ChildSummary[]
  onSet: (childId: string, mode: keyof SuperHeroImages, image: string, previous: string) => void
}) {
  if (children.length === 0) return null
  const tile = (active: boolean) =>
    `flex flex-col items-center justify-center gap-1 w-24 h-24 p-1 rounded-xl border-2 text-xs transition-all ${
      active ? 'border-indigo-600 bg-indigo-50 shadow' : 'border-gray-200 hover:border-indigo-300'
    }`
  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-3 mb-4">
      <div>
        <h3 className="text-sm font-semibold text-gray-800">🖼️ Image des super-héros sur le kiosque</h3>
        <p className="text-xs text-gray-500">Par enfant — « Texte seul » affiche le compte à rebours sans image.</p>
      </div>
      {children.map(c => (
        <div key={c.id} className="flex flex-col gap-2 border-t border-gray-100 pt-2 first:border-t-0 first:pt-0">
          <span className="text-sm font-semibold" style={{ color: c.color }}>{c.name}</span>
          <div className="flex flex-wrap gap-6">
            {(Object.keys(SUPER_HERO_IMAGE_CHOICES) as (keyof SuperHeroImages)[]).map(mode => {
              const current = c.superHeroImages[mode]
              return (
                <div key={mode} className="flex flex-col gap-1">
                  <span className="text-xs text-gray-500">{SUPER_HERO_MODE_LABEL[mode]}</span>
                  <div className="flex flex-wrap gap-2">
                    {SUPER_HERO_IMAGE_CHOICES[mode].map(img => (
                      <button
                        key={img.id} type="button" title={img.name}
                        onClick={() => current !== img.id && onSet(c.id, mode, img.id, current)}
                        className={tile(current === img.id)}
                      >
                        <img src={img.file} alt={img.name} className="max-h-16 max-w-full object-contain" />
                        <span className="text-gray-600 truncate max-w-full">{img.name}</span>
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={() => current !== 'none' && onSet(c.id, mode, 'none', current)}
                      className={tile(current === 'none')}
                    >
                      <span className="text-2xl font-black text-gray-400">Aa</span>
                      <span className="text-gray-600">Texte seul</span>
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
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
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const add = (childId: string) => {
    const label = (drafts[childId] ?? '').trim()
    if (!label) return
    onAdd(childId, label)
    setDrafts(d => ({ ...d, [childId]: '' }))
  }
  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <h3 className="text-sm font-semibold text-gray-800 mb-1">✋ Choses à arrêter (proposées sur le kiosque)</h3>
      <p className="text-xs text-gray-500 mb-2">
        Le kiosque propose ces choix en un clic pour un Super stop — un texte libre reste possible là-bas.
      </p>
      <div className="flex flex-col gap-3">
        {children.map(child => (
          <div key={child.id}>
            <span className="text-sm font-semibold" style={{ color: child.color }}>{child.name}</span>
            <div className="flex flex-wrap gap-2 mt-1 items-center">
              {options.filter(o => o.childId === child.id).map(o => (
                <span key={o.id} className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-full bg-gray-100 text-gray-700">
                  {o.label}
                  <button onClick={() => onDelete(o.id)} className="text-gray-400 hover:text-red-500" title="Retirer">✕</button>
                </span>
              ))}
              <input
                type="text"
                className="border rounded-lg px-2 py-1 text-xs min-w-[10rem]"
                placeholder="Ex : La tablette"
                value={drafts[child.id] ?? ''}
                onChange={e => setDrafts(d => ({ ...d, [child.id]: e.target.value }))}
                onKeyDown={e => e.key === 'Enter' && add(child.id)}
              />
              <button
                onClick={() => add(child.id)}
                className="text-xs px-2 py-1 rounded-lg bg-orange-500 text-white font-semibold hover:bg-orange-600"
              >
                + Ajouter
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export function CountdownManager({
  children, countdowns, stopOptions, onStart, onCancel, onEnforce, onUpdate, onAddOption, onDeleteOption,
  onToggleSuperHero, onSetSuperHeroImage,
}: {
  children: ChildSummary[]
  countdowns: Countdown[]
  stopOptions: SuperStopOption[]
  onStart: (target: string, label: string, minutes: number, penaltyCoins: number) => void
  onCancel: (id: number) => void | Promise<unknown>
  onEnforce: (id: number, cheat: boolean) => void | Promise<unknown>
  onUpdate: (id: number, changes: { minutes?: number; penaltyCoins?: number }) => void | Promise<unknown>
  onAddOption: (childId: string, label: string) => void
  onDeleteOption: (id: number) => void
  onToggleSuperHero: (childId: string, enabled: boolean) => void
  onSetSuperHeroImage: (childId: string, mode: keyof SuperHeroImages, image: string, previous: string) => void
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
  const [minutes, setMinutes] = useState(DEFAULT_COUNTDOWN_MINUTES)
  const [penaltyCoins, setPenaltyCoins] = useState(DEFAULT_PENALTY)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!target && targets.length > 0) setTarget(targets[0].value)
  }, [targets, target])

  const targetChildIds = target === POOL_TARGET ? pooled.map(c => c.id) : [target]
  const suggestions = [...new Set(stopOptions.filter(o => targetChildIds.includes(o.childId)).map(o => o.label))]

  const submit = () => {
    if (!target) { setError('Choisis un enfant ou la cagnotte.'); return }
    if (!label.trim()) { setError('Dis ce que l’enfant doit arrêter.'); return }
    setError('')
    onStart(target, label.trim(), minutes, penaltyCoins)
    setLabel('')
  }

  const findChild = (childId: string | null) => children.find(c => c.id === childId)
  const sorted = [...countdowns].sort((a, b) => b.id - a.id)
  // The folded history reloads after a change made here, and when a countdown leaves (or
  // joins) today's list (ADR-0053). Not on every poll.
  const [historyVersion, setHistoryVersion] = useState(0)
  const historyKey = `${historyVersion}|${sorted.map(c => c.id).join(',')}`
  const then = (result: void | Promise<unknown>) => Promise.resolve(result).then(() => setHistoryVersion(v => v + 1))
  const cancel = (id: number) => then(onCancel(id))
  const enforce = (id: number, cheat: boolean) => then(onEnforce(id, cheat))
  const update = (id: number, changes: { minutes?: number; penaltyCoins?: number }) => then(onUpdate(id, changes))

  const countdownRow = (c: Countdown) => {
    const child = findChild(c.childId)
    const status = countdownStatusLabel(c)
    const running = !c.acknowledged && !c.penaltyApplied && !c.cancelled && !c.superseded
    const canEnforce = !c.penaltyApplied && !c.cancelled && !c.superseded
    const currentMinutes = Math.round(c.durationSeconds / 60)
    const minuteChoices = [...new Set([...COUNTDOWN_MINUTE_OPTIONS, currentMinutes])].sort((a, b) => a - b)
    const penaltyChoices = [...new Set([...PENALTY_OPTIONS, c.penaltyCoins])].sort((a, b) => a - b)
    return (
      <div key={c.id} className="flex flex-col gap-2 bg-white rounded-2xl px-4 py-3 shadow">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="text-sm font-semibold" style={{ color: c.pool ? '#a855f7' : child?.color }}>
            {c.pool ? '👨‍👩‍👧‍👦 Cagnotte' : child?.name ?? c.childId}
          </span>
          {c.mode && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-semibold">
              {MODE_BADGE[c.mode]}
            </span>
          )}
          {c.source === 'kiosk' && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">depuis le kiosque</span>
          )}
          <span className="flex-1 text-sm text-gray-700 min-w-[10rem]">
            {c.label}
            {!running && <> · {currentMinutes} min · −{icon}{c.penaltyCoins}</>}
          </span>
          <span className={`text-xs px-2 py-1 rounded-full font-semibold ${status.className}`}>{status.text}</span>
        </div>

        {(c.listenTasks.length > 0 || c.extraTasks.length > 0) && (
          <ul className="flex flex-wrap gap-2">
            {[...c.listenTasks.map(t => ({ label: t.summary, done: t.done })), ...c.extraTasks].map((t, i) => (
              <li key={i} className={`text-xs px-2 py-1 rounded-full ${t.done ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-600'}`}>
                {t.done ? '✅' : '⬜'} {t.label}
              </li>
            ))}
          </ul>
        )}

        {(running || canEnforce) && (
          <div className="flex items-center gap-2 flex-wrap">
            {running && (
              <>
                <label className="text-xs text-gray-500">Durée</label>
                <select
                  className="border rounded-lg px-2 py-1 text-xs"
                  value={currentMinutes}
                  onChange={e => update(c.id, { minutes: Number(e.target.value) })}
                >
                  {minuteChoices.map(m => <option key={m} value={m}>{m} min</option>)}
                </select>
                <label className="text-xs text-gray-500">Pénalité</label>
                <select
                  className="border rounded-lg px-2 py-1 text-xs"
                  value={c.penaltyCoins}
                  onChange={e => update(c.id, { penaltyCoins: Number(e.target.value) })}
                >
                  {penaltyChoices.map(p => <option key={p} value={p}>−{p} {icon}</option>)}
                </select>
                <button
                  onClick={() => cancel(c.id)}
                  className="text-xs px-3 py-1 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold transition-colors"
                >
                  ✕ Annuler
                </button>
              </>
            )}
            {canEnforce && (
              <button
                onClick={() => enforce(c.id, false)}
                className="text-xs px-3 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 font-semibold transition-colors"
                title="Applique la perte de pièces maintenant, même si déjà acquitté"
              >
                ⚡ Forcer la pénalité (−{c.penaltyCoins})
              </button>
            )}
            {canEnforce && c.mode && (
              <button
                onClick={() => enforce(c.id, true)}
                className="text-xs px-3 py-1 rounded-lg bg-red-600 text-white hover:bg-red-700 font-semibold transition-colors"
                title="L’enfant a triché : pénalité doublée"
              >
                🚨 Triche ! (−{c.penaltyCoins * 2})
              </button>
            )}
          </div>
        )}
      </div>
    )
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🦸 Super stop &amp; Super j’écoute</h2>
      <p className="text-xs text-white/50 mb-3">
        Les super-héros se lancent surtout depuis le kiosque (le 🦸 à côté du nom de chaque enfant). Ici tu peux
        ajuster ceux en cours, les annuler, forcer la pénalité, ou appliquer la pénalité de triche (×2) si
        l’enfant a dit « oui, j’ai arrêté » sans vraiment arrêter. Plusieurs peuvent tourner en même temps.
      </p>

      <SuperHeroChildrenEditor children={children} onToggle={onToggleSuperHero} />

      <SuperHeroImagesEditor children={children} onSet={onSetSuperHeroImage} />

      <StopOptionsEditor children={children} options={stopOptions} onAdd={onAddOption} onDelete={onDeleteOption} />

      <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2 mb-4">
        <h3 className="text-sm font-semibold text-gray-800">✋ Lancer un Super stop d’ici</h3>
        {error && <p className="text-red-500 text-xs">{error}</p>}
        <div className="flex gap-2 flex-wrap items-center">
          <select className="border rounded-lg px-2 py-2 text-sm" value={target} onChange={e => setTarget(e.target.value)}>
            {targets.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <input
            type="text"
            list="super-stop-suggestions"
            className="flex-1 min-w-[12rem] border rounded-lg px-3 py-2 text-sm"
            placeholder="Ce qu’il faut arrêter — ex : La tablette"
            value={label}
            onChange={e => setLabel(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
          <datalist id="super-stop-suggestions">
            {suggestions.map(s => <option key={s} value={s} />)}
          </datalist>
          <select className="border rounded-lg px-2 py-2 text-sm" value={minutes} onChange={e => setMinutes(Number(e.target.value))}>
            {COUNTDOWN_MINUTE_OPTIONS.map(m => <option key={m} value={m}>{m} min</option>)}
          </select>
          <select className="border rounded-lg px-2 py-2 text-sm" value={penaltyCoins} onChange={e => setPenaltyCoins(Number(e.target.value))}>
            {PENALTY_OPTIONS.map(p => <option key={p} value={p}>−{p} {icon}</option>)}
          </select>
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
          {sorted.map(c => <div key={c.id}>{countdownRow(c)}</div>)}
        </div>
      )}

      {/* Finished before today: folded, 10 then 100 at a time (ADR-0053) */}
      <HistoryList<Countdown>
        fetchPage={fetchCountdownHistory} getId={c => c.id} renderItem={countdownRow}
        reloadKey={historyKey}
      />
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

export const COMMON_BUCKET_ID = 'common' // must match backend/app/services/rewards.py COMMON_BUCKET_ID

export type Reward = {
  id: number
  ownerId: string       // a real child's id, or COMMON_BUCKET_ID
  title: string
  coinCost: number
  position: number
  redeemed: boolean
  affordable: boolean   // owner's current balance >= coinCost — drives the neutral/green styling
}

// GET/POST /children/{id}/rewards and /rewards/common response shape (see backend/app/schemas/__init__.py)
export type BackendReward = {
  id: number; child_id: string; title: string; coin_cost: number; position: number
  redeemed: boolean; affordable: boolean; created_at: string
}

export function fromBackendReward(r: BackendReward): Reward {
  return {
    id: r.id, ownerId: r.child_id, title: r.title, coinCost: r.coin_cost,
    position: r.position, redeemed: r.redeemed, affordable: r.affordable,
  }
}

export function rewardListPath(ownerId: string): string {
  return ownerId === COMMON_BUCKET_ID ? '/rewards/common' : `/children/${ownerId}/rewards`
}

export async function fetchRewards(ownerId: string): Promise<Reward[]> {
  const res = await fetch(`${API}${rewardListPath(ownerId)}`)
  if (!res.ok) throw new Error(`GET rewards failed: ${res.status}`)
  const data: BackendReward[] = await res.json()
  return data.map(fromBackendReward)
}

export function createReward(ownerId: string, title: string, coinCost: number): Promise<Response> {
  return fetch(`${API}${rewardListPath(ownerId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, coin_cost: coinCost }),
  })
}

export function updateReward(id: number, title: string, coinCost: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, coin_cost: coinCost }),
  })
}

export function deleteRewardRequest(id: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}`, { method: 'DELETE' })
}

export function moveRewardRequest(id: number, direction: 'up' | 'down'): Promise<Response> {
  return fetch(`${API}/rewards/${id}/move`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ direction }),
  })
}

export function redeemRewardRequest(id: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}/redeem`, { method: 'POST' })
}

export function undoRedeemRewardRequest(id: number): Promise<Response> {
  return fetch(`${API}/rewards/${id}/undo-redeem`, { method: 'POST' })
}

export type RewardFormState = { title: string; coinCost: string }
export const EMPTY_REWARD_FORM: RewardFormState = { title: '', coinCost: '' }

export function OwnerRewardList({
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

export function RewardsManager({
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
