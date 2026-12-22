import { ReactNode, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, sendDelete, useRewardUnitIcon } from '../shared'
import { Choice, DeleteButton, Field, HistoryList, IconButton, Note, Section } from '../ui'
import { useT } from '../i18n'

// Incentives: what coins are given for and what they buy. Coin bonuses and the rewards catalogue;
// the superheroes (heroes.tsx) and screen time (screen_time.tsx) have their own places (ADR-0067).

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
  createdAt: string  // naive UTC
}

// GET /bonuses and POST /children/{id}/bonuses response shape (see backend/app/schemas/__init__.py)
export type BackendBonus = {
  id: number; child_id: string; amount: number; time_band: string; message: string | null
  claimed: boolean; revoked: boolean; created_at: string
}

export function fromBackendBonus(b: BackendBonus): Bonus {
  return {
    id: b.id, childId: b.child_id, amount: b.amount, timeBand: b.time_band, message: b.message,
    claimed: b.claimed, revoked: b.revoked, createdAt: b.created_at,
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

export function BonusManager({ children, bonuses, onCreate, onRevoke, onDelete }: {
  children: ChildSummary[]
  bonuses: Bonus[]
  onCreate: (childId: string, amount: number, timeBand: string, message: string) => void
  onRevoke: (bonusId: number) => void | Promise<unknown>
  // Off the list for good; one the child hasn't tapped yet is taken back first.
  onDelete: (bonusId: number) => void
}) {
  const t = useT()
  const locale = useLocale()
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
    if (!childId) { setError(t('common.chooseChild')); return }
    if (!Number.isInteger(value) || value <= 0) { setError(t('common.positiveCoins')); return }
    onCreate(childId, value, timeBand, message.trim())
    setAmount('')
    setMessage('')
    setError('')
  }

  const sorted = [...bonuses].sort((a, b) => b.id - a.id)

  const bonusRow = (b: Bonus, remove: ReactNode, past = true) => {
    const child = children.find(c => c.id === b.childId)
    const state = b.revoked ? t('bonuses.revoked') : b.claimed ? `${t('bonuses.claimed')} ✓` : t('common.waiting')
    return (
      <div className="card flex flex-col gap-2">
        <div className="flex items-start gap-2">
          <div className="flex-1 min-w-0">
            <p className={`text-sm ${b.revoked ? 'line-through text-gray-600' : ''}`}>
              <span className="font-bold" style={b.revoked ? undefined : { color: child?.color }}>{child?.name ?? b.childId}</span>
              {' · '}<span className="font-semibold">+{b.amount} {icon}</span>
            </p>
            {b.message && <p className="text-sm">{b.message}</p>}
            <p className="text-xs text-gray-600">
              {past && `${new Date(`${b.createdAt}Z`).toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' })} · `}
              {b.timeBand} · {state}
            </p>
          </div>
          {!b.revoked && past && <IconButton label={t('bonuses.revoke')} onClick={() => revoke(b.id)}>↩</IconButton>}
          {(past || b.revoked) && remove}
        </div>
        {!past && !b.revoked && (
          <div className="flex gap-2">
            <button onClick={() => revoke(b.id)} className="btn btn-softbad flex-1 min-w-0 !px-3" title={t('bonuses.revokeHelp')}>{t('bonuses.revoke')}</button>
            {remove}
          </div>
        )}
      </div>
    )
  }

  return (
    <Section icon="🎁" title={t('bonuses.title')} help={t('bonuses.help')}>
      <div className="card flex flex-col gap-3 mb-3">
        <Choice
          options={children.map(c => ({ value: c.id, label: c.name, colour: c.color }))}
          value={childId} onChange={setChildId} label={t('common.who')}
        />
        <div className="grid grid-cols-2 gap-2">
          <Field label={`${icon} ${t('common.howMany')}`}>
            <input
              type="number" inputMode="numeric" min={1} className="field" value={amount}
              onChange={e => setAmount(e.target.value)} onKeyDown={e => e.key === 'Enter' && submit()}
            />
          </Field>
          <Field label={t('bonuses.from')}>
            <select className="field" value={timeBand} onChange={e => setTimeBand(e.target.value)}>
              {BONUS_TIME_OPTIONS.map(time => <option key={time} value={time}>{time}</option>)}
            </select>
          </Field>
        </div>
        <Field label={t('common.whyOptional')}>
          <input
            type="text" className="field" value={message}
            onChange={e => setMessage(e.target.value)} onKeyDown={e => e.key === 'Enter' && submit()}
          />
        </Field>
        {error && <Note>{error}</Note>}
        <button onClick={submit} className="btn btn-main">🎁 {t('bonuses.submit')}</button>
      </div>

      {sorted.length > 0 && (
        <div className="flex flex-col gap-2">
          {sorted.map(b => (
            <div key={b.id}>
              {bonusRow(b, <DeleteButton onDelete={() => onDelete(b.id)} question={b.revoked || b.claimed ? undefined : t('history.takeBackAndDelete')} />, false)}
            </div>
          ))}
        </div>
      )}

      {/* Before today: folded, 10 then 100 at a time (ADR-0053) */}
      <HistoryList<Bonus>
        fetchPage={fetchBonusHistory} getId={b => b.id} renderItem={(b, remove) => bonusRow(b, remove)}
        deleteOne={b => sendDelete(`/bonuses/${b.id}`)}
        deleteAll={() => sendDelete('/bonuses/history')}
        reloadKey={historyVersion}
      />
    </Section>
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
  rewards?: Reward[] // undefined until read
  onCreate: (ownerId: string, title: string, coinCost: number) => void
  onUpdate: (id: number, title: string, coinCost: number) => void
  onDelete: (id: number) => void
  onMove: (id: number, direction: 'up' | 'down') => void
  onRedeem: (id: number) => void
  onUndoRedeem: (id: number) => void
}) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const [form, setForm] = useState<RewardFormState>(EMPTY_REWARD_FORM)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editForm, setEditForm] = useState<RewardFormState>(EMPTY_REWARD_FORM)
  const [error, setError] = useState('')

  const sorted = [...(rewards ?? [])].sort((a, b) => a.position - b.position)
  // The first non-redeemed row, in display order — what the kiosk shows up top.
  const kioskRewardId = sorted.find(r => !r.redeemed)?.id

  const validate = (f: RewardFormState): string => {
    if (!f.title.trim()) return t('rewards.nameMissing')
    const cost = Number(f.coinCost)
    if (!Number.isInteger(cost) || cost < 1) return t('rewards.costInvalid')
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

  const save = editingId === null ? submitNew : submitEdit

  return (
    <div className="card mb-3 flex flex-col gap-2">
      <h3 className="text-base font-bold" style={{ color: ownerColor }}>{ownerLabel}</h3>

      <ol className="flex flex-col divide-y divide-gray-200">
        {sorted.map((r, i) => (
          <li key={r.id} className="py-3 flex flex-col gap-2">
            {editingId === r.id ? (
              <RewardFields form={editForm} setForm={setEditForm} onEnter={save}>
                <div className="flex gap-2">
                  <button onClick={submitEdit} className="btn btn-main flex-1">{t('common.save')}</button>
                  <button onClick={cancelEdit} className="btn btn-soft flex-1">{t('common.cancel')}</button>
                </div>
              </RewardFields>
            ) : (
              <>
                <div className="flex items-start gap-2">
                  <span className="w-5 shrink-0 font-bold text-gray-600">{i + 1}</span>
                  <span className={`flex-1 min-w-0 text-sm font-semibold ${r.redeemed ? 'line-through text-gray-600' : ''}`}>
                    {r.title}
                    {r.id === kioskRewardId && <span className="chip ml-2 bg-blue-100 text-blue-900">📺 {t('rewards.onKiosk')}</span>}
                  </span>
                  <span className={`chip shrink-0 ${!r.redeemed && r.affordable ? 'bg-green-100 text-green-900' : 'bg-gray-100 text-gray-700'}`}>
                    {icon} {r.coinCost}
                  </span>
                </div>
                {r.redeemed ? (
                  <button onClick={() => onUndoRedeem(r.id)} className="btn btn-softwarn self-start" title={t('rewards.undoHelp')}>
                    ↩ {t('common.undo')}
                  </button>
                ) : (
                  <div className="flex gap-1.5">
                    <button onClick={() => onRedeem(r.id)} className="btn btn-main flex-1 !px-2" title={t('rewards.useHelp')}>
                      {icon} {t('rewards.use')}
                    </button>
                    <IconButton label={t('rewards.up')} disabled={i === 0} onClick={() => onMove(r.id, 'up')}>↑</IconButton>
                    <IconButton label={t('rewards.down')} disabled={i === sorted.length - 1} onClick={() => onMove(r.id, 'down')}>↓</IconButton>
                    <IconButton label={t('rewards.edit')} onClick={() => startEdit(r)}>✏️</IconButton>
                    <IconButton label={t('common.delete')} onClick={() => onDelete(r.id)}>🗑</IconButton>
                  </div>
                )}
              </>
            )}
          </li>
        ))}
      </ol>
      {sorted.length === 0 && <p className="text-sm text-gray-600">{t(rewards ? 'rewards.empty' : 'common.loading')}</p>}
      {error && <Note>{error}</Note>}

      {editingId === null && (
        <div className="border-t border-gray-200 pt-3">
          <RewardFields form={form} setForm={setForm} onEnter={save}>
            <button onClick={submitNew} className="btn btn-soft">+ {t('common.add')}</button>
          </RewardFields>
        </div>
      )}
    </div>
  )
}

function RewardFields({ form, setForm, onEnter, children }: {
  form: RewardFormState; setForm: (f: RewardFormState) => void; onEnter: () => void; children: ReactNode
}) {
  const t = useT()
  const icon = useRewardUnitIcon()
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-[1fr_5.5rem] gap-2">
        <Field label={t('rewards.newPlaceholder')}>
          <input
            className="field" value={form.title}
            onChange={e => setForm({ ...form, title: e.target.value })} onKeyDown={e => e.key === 'Enter' && onEnter()}
          />
        </Field>
        <Field label={`${icon} ${t('rewards.cost')}`}>
          <input
            type="number" inputMode="numeric" min={1} className="field" value={form.coinCost}
            onChange={e => setForm({ ...form, coinCost: e.target.value })} onKeyDown={e => e.key === 'Enter' && onEnter()}
          />
        </Field>
      </div>
      {children}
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
  const t = useT()
  const hasPool = children.some(c => c.coinPool)

  return (
    <Section icon="🎯" title={t('rewards.title')} help={t('rewards.help')}>
      {children.map(child => (
        <OwnerRewardList
          key={child.id}
          ownerId={child.id}
          ownerLabel={child.name}
          ownerColor={child.color}
          rewards={rewardsByOwner[child.id]}
          onCreate={onCreate} onUpdate={onUpdate} onDelete={onDelete}
          onMove={onMove} onRedeem={onRedeem} onUndoRedeem={onUndoRedeem}
        />
      ))}
      {hasPool && (
        <OwnerRewardList
          ownerId={COMMON_BUCKET_ID}
          ownerLabel={`👨‍👩‍👧‍👦 ${t('common.familyPot')}`}
          ownerColor="#7e22ce"
          rewards={rewardsByOwner[COMMON_BUCKET_ID]}
          onCreate={onCreate} onUpdate={onUpdate} onDelete={onDelete}
          onMove={onMove} onRedeem={onRedeem} onUndoRedeem={onUndoRedeem}
        />
      )}
    </Section>
  )
}
