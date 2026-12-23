import { useEffect, useState } from 'react'
import { API, ChildSummary, UNIT_ICONS, useRewardUnitIcon } from '../shared'
import { Choice, Field, Note, Section } from '../ui'
import { useT } from '../i18n'
import type { fr } from '../i18n/fr'
import { BONUS_TIME_OPTIONS } from './incentives'
import { tell } from '../dialog'

// Coins: balances, direct adjustments, and the reward icon (coin, star, heart, poop or any custom emoji).

// ─── Giving and taking coins ──────────────────────────────────────────────────
//
// One form, two ways. At once: on the ledger the instant a parent submits it, to correct a mistake
// or apply a consequence; « Hier » backdates it, so the kiosk's « +N aujourd'hui » doesn't move for a
// reason the child can't see. As a surprise: a card the child taps on the kiosk, from an hour on
// (a bonus, ADR-0016). A surprise is always for one child, a pot can't tap a card.

export const POOL_TARGET = '__pool__'

export function GiveCoins({ children, onAdjust, onSurprise }: {
  children: ChildSummary[]
  onAdjust: (childId: string, amount: number, reason: string, when: 'today' | 'yesterday') => Promise<void>
  onSurprise: (childId: string, amount: number, from: string, message: string) => Promise<void>
}) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const pooled = children.filter(c => c.coinPool)
  const [way, setWay] = useState<'now' | 'surprise'>('now')
  const surprise = way === 'surprise'
  const targets = [
    ...(surprise ? children : children.filter(c => !c.coinPool)).map(c => ({ value: c.id, label: c.name, colour: c.color })),
    ...(!surprise && pooled.length > 0 ? [{ value: POOL_TARGET, label: `👨‍👩‍👧‍👦 ${t('common.familyPot')} (${pooled.map(c => c.name).join(', ')})`, colour: '#7e22ce' }] : []),
  ]

  const [chosen, setChosen] = useState('')
  // The children arrive after the first render, and the pot is no choice for a surprise.
  const target = targets.some(x => x.value === chosen) ? chosen : targets[0]?.value ?? ''
  const [amount, setAmount] = useState('')
  const [when, setWhen] = useState<'today' | 'yesterday'>('today')
  const [from, setFrom] = useState(BONUS_TIME_OPTIONS[0])
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')

  const submit = (sign: 1 | -1) => {
    const value = Number(amount)
    const childId = target === POOL_TARGET ? pooled[0]?.id : target
    if (!childId) { setError(t('common.chooseTarget')); return }
    if (!Number.isInteger(value) || value <= 0) { setError(t('common.positiveCoins')); return }
    setError('')
    const sent = surprise ? onSurprise(childId, value, from, reason.trim()) : onAdjust(childId, value * sign, reason.trim(), when)
    sent
      .then(() => {
        setStatus(surprise ? t('coins.surpriseSent') : t('coins.applied', { amount: `${sign > 0 ? '+' : '−'}${value}`, icon }))
        setAmount('')
        setReason('')
        window.setTimeout(() => setStatus(''), 3000)
      })
      .catch(() => setError(t('common.failed')))
  }

  return (
    <Section icon="➕" title={t('coins.giveTitle')} help={t('coins.giveHelp')}>
      <div className="card flex flex-col gap-3">
        <Choice
          options={[{ value: 'now', label: `⚡ ${t('coins.now')}` }, { value: 'surprise', label: `🎁 ${t('coins.surprise')}` }]}
          value={way} onChange={value => setWay(value as 'now' | 'surprise')} label={t('coins.how')}
        />
        <p className="text-sm text-gray-700">{t(surprise ? 'coins.surpriseHint' : 'coins.nowHint')}</p>
        <Choice options={targets} value={target} onChange={setChosen} label={t('common.who')} />
        <div className="grid grid-cols-2 gap-2">
          <Field label={`${icon} ${t('common.howMany')}`}>
            <input
              type="number" inputMode="numeric" min={1} className="field"
              value={amount} onChange={e => setAmount(e.target.value)}
            />
          </Field>
          {surprise ? (
            <Field label={t('bonuses.from')}>
              <select className="field" value={from} onChange={e => setFrom(e.target.value)}>
                {BONUS_TIME_OPTIONS.map(time => <option key={time} value={time}>{time}</option>)}
              </select>
            </Field>
          ) : (
            <Field label={t('coins.countsFor')}>
              <select
                className="field" value={when} title={t('coins.whenHelp')}
                onChange={e => setWhen(e.target.value as 'today' | 'yesterday')}
              >
                <option value="today">{t('coins.today')}</option>
                <option value="yesterday">{t('coins.yesterday')}</option>
              </select>
            </Field>
          )}
        </div>
        <Field label={t('common.whyOptional')}>
          <input type="text" className="field" value={reason} onChange={e => setReason(e.target.value)} />
        </Field>
        {error && <Note>{error}</Note>}
        {status && <Note ok>{status}</Note>}
        {surprise ? (
          <button onClick={() => submit(1)} className="btn btn-main">🎁 {t('bonuses.submit')}</button>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <button onClick={() => submit(-1)} className="btn btn-bad">− {t('coins.remove')}</button>
            <button onClick={() => submit(1)} className="btn btn-good">+ {t('common.add')}</button>
          </div>
        )}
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
        tell(t('coins.unit.oneEmoji'))
      } else {
        tell(t('common.failed'))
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
