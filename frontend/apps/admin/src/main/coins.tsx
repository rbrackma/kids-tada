import { useEffect, useState } from 'react'
import { API, ChildSummary, UNIT_ICONS, useRewardUnitIcon } from '../shared'
import { Choice, Field, Note, Section } from '../ui'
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
    ...individual.map(c => ({ value: c.id, label: c.name, colour: c.color })),
    ...(pooled.length > 0 ? [{ value: POOL_TARGET, label: `👨‍👩‍👧‍👦 ${t('common.familyPot')}`, colour: '#7e22ce' }] : []),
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
    <Section icon="➕" title={t('coins.adjustTitle')} help={t('coins.adjustHelp')}>
      <div className="card flex flex-col gap-3">
        <Choice options={targets} value={target} onChange={setTarget} label={t('common.who')} />
        <div className="grid grid-cols-2 gap-2">
          <Field label={`${icon} ${t('common.howMany')}`}>
            <input
              type="number" inputMode="numeric" min={1} className="field"
              value={amount} onChange={e => setAmount(e.target.value)}
            />
          </Field>
          <Field label={t('coins.countsFor')}>
            <select
              className="field" value={when} title={t('coins.whenHelp')}
              onChange={e => setWhen(e.target.value as 'today' | 'yesterday')}
            >
              <option value="today">{t('coins.today')}</option>
              <option value="yesterday">{t('coins.yesterday')}</option>
            </select>
          </Field>
        </div>
        <Field label={t('common.whyOptional')}>
          <input type="text" className="field" value={reason} onChange={e => setReason(e.target.value)} />
        </Field>
        {error && <Note>{error}</Note>}
        {status && <Note ok>{status}</Note>}
        <div className="grid grid-cols-2 gap-2">
          <button onClick={() => submit(-1)} className="btn btn-bad">− {t('coins.remove')}</button>
          <button onClick={() => submit(1)} className="btn btn-good">+ {t('common.add')}</button>
        </div>
      </div>
    </Section>
  )
}

export function TodaySummary({ gained, lost }: { gained: number; lost: number }) {
  return (
    <>
      <span className="font-semibold text-green-700">+{gained}</span>
      {lost > 0 && <span className="font-semibold text-red-700"> −{lost}</span>}
    </>
  )
}

function Balance({ name, colour, coins, gained, lost, who, loaded }: {
  name: string; colour: string; coins: number; gained: number; lost: number; who?: string; loaded: boolean
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  return (
    <div className="card !py-3 border-l-[6px]" style={{ borderColor: colour }}>
      <p className="flex items-baseline gap-2">
        <span className="flex-1 min-w-0 text-lg font-bold">{name}</span>
        <span className="text-xl font-bold">{icon} {loaded ? coins : '…'}</span>
      </p>
      {who && <p className="text-xs text-gray-600">{who}</p>}
      {loaded && <p className="text-xs text-gray-600"><TodaySummary gained={gained} lost={lost} /> {icon} {t('common.today')}</p>}
    </div>
  )
}

// One card per child, and one for the pot the pooled children share (ADR-0013).
export function CoinBalances({ children, loaded }: { children: ChildSummary[]; loaded: boolean }) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const pooled = children.filter(c => c.coinPool)
  return (
    <Section icon={icon} title={t('coins.balance')}>
      <div className="grid gap-2 sm:grid-cols-2">
        {children.filter(c => !c.coinPool).map(c => (
          <Balance key={c.id} name={c.name} colour={c.color} coins={c.coins} gained={c.coinsGainedToday} lost={c.coinsLostToday} loaded={loaded} />
        ))}
        {pooled.length > 0 && (
          <Balance
            name={`👨‍👩‍👧‍👦 ${t('common.familyPot')}`} colour="#a855f7" who={pooled.map(c => c.name).join(', ')}
            coins={pooled[0].coins} gained={pooled[0].coinsGainedToday} lost={pooled[0].coinsLostToday} loaded={loaded}
          />
        )}
      </div>
    </Section>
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
    <Section fold="coins.unit" icon="🎨" title={t('coins.unit.title')} help={t('coins.unit.help')}>
      <div className="card flex flex-col gap-3">
        <div role="group" aria-label={t('coins.unit.title')} className="grid grid-cols-3 gap-2">
          {REWARD_UNIT_OPTIONS.map(o => (
            <button
              key={o.value} type="button" aria-pressed={choice === o.value} onClick={() => setChoice(o.value)}
              className={`py-2 rounded-xl border-2 text-xs font-semibold ${choice === o.value ? 'border-indigo-600 bg-indigo-50' : 'border-gray-200'}`}
            >
              <span aria-hidden="true" className="block text-2xl">{o.icon}</span>
              {t(`coins.unit.${o.name}`)}
            </button>
          ))}
        </div>
        {choice === CUSTOM_UNIT && (
          <Field label={t('coins.unit.customLabel')}>
            <input className="field text-center !text-2xl" value={custom} onChange={e => setCustom(e.target.value)} placeholder="🦄" maxLength={16} />
          </Field>
        )}
        <button disabled={!dirty || saving} onClick={save} className="btn btn-main">
          {saving ? t('common.saving') : t('common.save')}
        </button>
      </div>
    </Section>
  )
}
