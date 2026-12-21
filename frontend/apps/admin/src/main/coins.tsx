import { useEffect, useState } from 'react'
import { API, ChildSummary, UNIT_ICONS, useRewardUnitIcon } from '../shared'
import { useT } from '../i18n'
import type { fr } from '../i18n/fr'

// Coins: balances, direct adjustments, and the reward icon (coin, star, heart, poop or any custom emoji).

// ─── Coin adjustments — direct admin add/remove, no claim step ────────────────
//
// Unlike a bonus (the child taps to claim), an adjustment lands on the ledger
// the instant a parent submits it — for correcting a mistake or applying a
// consequence right away. "Hier" backdates it so it doesn't swing the kiosk's
// "+N aujourd'hui" count for something unrelated to today (avoids confusing or
// frustrating the kid with a number that moved for no reason they can see).

export const POOL_TARGET = '__pool__'

export function CoinAdjustmentManager({ children, onAdjust }: {
  children: ChildSummary[]
  onAdjust: (childId: string, amount: number, reason: string, when: 'today' | 'yesterday') => Promise<void>
}) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const pooled = children.filter(c => c.coinPool)
  const individual = children.filter(c => !c.coinPool)
  const targets = [
    ...individual.map(c => ({ value: c.id, label: c.name })),
    ...(pooled.length > 0 ? [{ value: POOL_TARGET, label: `👨‍👩‍👧‍👦 ${t('common.familyPot')}` }] : []),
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
    if (!target) { setError(t('common.chooseTarget')); return }
    if (!Number.isInteger(value) || value <= 0) { setError(t('common.positiveCoins')); return }
    const resolvedChildId = target === POOL_TARGET ? pooled[0]?.id : target
    if (!resolvedChildId) { setError(t('common.chooseTarget')); return }
    setError('')
    onAdjust(resolvedChildId, value * sign, reason.trim(), when)
      .then(() => {
        setStatus(t('coins.applied', { amount: `${sign > 0 ? '+' : '−'}${value}`, icon }))
        setAmount('')
        setReason('')
        window.setTimeout(() => setStatus(''), 3000)
      })
      .catch(() => setError(t('common.failed')))
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">{icon} {t('coins.adjustTitle')}</h2>
      <p className="text-xs text-white/50 mb-3">
        {t('coins.adjustHelp')}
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
            {targets.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
          <input
            type="number" min={1}
            className="w-24 border rounded-lg px-2 py-2 text-sm text-center"
            placeholder={`${icon} ${t('common.amount')}`}
            value={amount}
            onChange={e => setAmount(e.target.value)}
          />
          <select
            className="border rounded-lg px-2 py-2 text-sm"
            value={when}
            onChange={e => setWhen(e.target.value as 'today' | 'yesterday')}
            title={t('coins.whenHelp')}
          >
            <option value="today">{t('coins.today')}</option>
            <option value="yesterday">{t('coins.yesterday')}</option>
          </select>
          <input
            type="text"
            className="flex-1 min-w-[10rem] border rounded-lg px-3 py-2 text-sm"
            placeholder={t('common.whyOptional')}
            value={reason}
            onChange={e => setReason(e.target.value)}
          />
          <button
            onClick={() => submit(-1)}
            className="px-4 py-2 bg-red-500 text-white rounded-xl text-sm font-semibold hover:bg-red-600 active:scale-95 transition-all"
          >
            − {t('coins.remove')}
          </button>
          <button
            onClick={() => submit(1)}
            className="px-4 py-2 bg-green-500 text-white rounded-xl text-sm font-semibold hover:bg-green-600 active:scale-95 transition-all"
          >
            + {t('common.add')}
          </button>
        </div>
      </div>
    </section>
  )
}

export function TodaySummary({ gained, lost }: { gained: number; lost: number }) {
  return (
    <>
      <span className="text-green-600">+{gained}</span>
      {lost > 0 && <span className="text-red-500"> -{lost}</span>}
    </>
  )
}

export function ChildCard({ child }: { child: ChildSummary }) {
  const icon = useRewardUnitIcon()
  const t = useT()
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
        <TodaySummary gained={child.coinsGainedToday} lost={child.coinsLostToday} /> {icon} {t('common.today')}
      </span>
    </div>
  )
}

// ─── Reward unit icon (ADR-0036) ────────────────────────────────────────────
//
// Which glyph the kiosk and Admin render for the reward currency — cosmetic
// only, no effect on coin math or on any text that says coins.

// A custom unit is stored as the emoji itself (the backend validates it), so
// any saved value that isn't a preset key means "custom".
const CUSTOM_UNIT = 'custom'

export const REWARD_UNIT_OPTIONS: { value: string; icon: string; name: keyof typeof fr.coins.unit }[] = [
  { value: 'coin', icon: '🪙', name: 'coin' },
  { value: 'star', icon: '⭐', name: 'star' },
  { value: 'heart', icon: '❤️', name: 'heart' },
  { value: 'poop', icon: '💩', name: 'poop' },
  { value: CUSTOM_UNIT, icon: '✏️', name: 'custom' },
]

export async function fetchRewardUnit(): Promise<string> {
  const res = await fetch(`${API}/admin/reward-unit`)
  if (!res.ok) throw new Error(`reward-unit ${res.status}`)
  return (await res.json()).unit
}

export function saveRewardUnit(unit: string): Promise<Response> {
  return fetch(`${API}/admin/reward-unit`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ unit }),
  })
}

export function RewardUnitManager({ onSaved }: { onSaved: (unit: string) => void }) {
  const t = useT()
  const [saved, setSaved] = useState<string | null>(null)
  const [choice, setChoice] = useState('coin')
  const [custom, setCustom] = useState('')
  const [saving, setSaving] = useState(false)

  const load = (u: string) => {
    setSaved(u)
    if (u in UNIT_ICONS) { setChoice(u) } else { setChoice(CUSTOM_UNIT); setCustom(u) }
  }

  useEffect(() => {
    fetchRewardUnit().then(load).catch(() => setSaved(null))
  }, [])

  const unit = choice === CUSTOM_UNIT ? custom.trim() : choice
  const dirty = saved !== null && unit !== '' && unit !== saved

  const save = async () => {
    setSaving(true)
    try {
      const res = await saveRewardUnit(unit)
      if (res.ok) {
        const updated: string = (await res.json()).unit
        load(updated)
        onSaved(updated)
      } else if (res.status === 422) {
        window.alert(t('coins.unit.oneEmoji'))
      } else {
        window.alert(t('common.failed'))
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🪙 {t('coins.unit.title')}</h2>
      <p className="text-xs text-white/50 mb-3">
        {t('coins.unit.help')}
      </p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-wrap items-center gap-3">
        <select
          className="border rounded-lg px-2 py-2 text-sm"
          value={choice}
          onChange={e => setChoice(e.target.value)}
        >
          {REWARD_UNIT_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.icon} {t(`coins.unit.${o.name}`)}</option>)}
        </select>
        {choice === CUSTOM_UNIT && (
          <input
            className="border rounded-lg px-2 py-2 text-xl w-20 text-center"
            value={custom}
            onChange={e => setCustom(e.target.value)}
            placeholder="🦄"
            maxLength={16}
            aria-label={t('coins.unit.customLabel')}
          />
        )}
        <button
          disabled={!dirty || saving}
          onClick={save}
          className={`px-4 py-2 rounded-xl font-semibold ${
            dirty && !saving ? 'bg-blue-500 text-white hover:bg-blue-600' : 'bg-gray-100 text-gray-300'
          }`}
        >
          {saving ? t('common.saving') : t('common.save')}
        </button>
      </div>
    </section>
  )
}
