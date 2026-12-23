import { useEffect, useState } from 'react'
import { API, useRewardUnitIcon } from '../shared'
import { Field, Note, Section } from '../ui'
import { useT } from '../i18n'

// The few numbers of the household (ADR-0078): what each thing pays, and which homework shows.
// Each is saved as soon as it is picked.

type Values = {
  default_coin_value: number; homework_coin_value: number; grade_coin_value: number; document_filing_coins: number
  homework_base_horizon_days: number; homework_max_extra_days: number
  // null: a school module at an address of its own, which isn't chosen here.
  school_module: 'pronote' | 'schulmanager' | null
  timezone: string
}
type NumberName = Exclude<keyof Values, 'school_module' | 'timezone'>

const COINS = [0, 1, 2, 3, 5, 10]

export function useHouseholdValues() {
  const [values, setValues] = useState<Values | null>(null)
  const [result, setResult] = useState<'saved' | 'failed' | null>(null)
  useEffect(() => {
    fetch(`${API}/admin/household/values`)
      .then(res => { if (!res.ok) throw new Error(`values ${res.status}`); return res.json() })
      .then(setValues)
      .catch(() => {}) // a backend older than this page: nothing to show
  }, [])
  const save = async (change: Partial<Values>): Promise<boolean> => {
    setResult(null)
    try {
      const res = await fetch(`${API}/admin/household/values`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(change),
      })
      if (!res.ok) throw new Error(`values ${res.status}`)
      setValues(await res.json()); setResult('saved')
      return true
    } catch {
      setResult('failed')
      return false
    }
  }
  return { values, save, result }
}

function Pick({ value, choices, text, onPick }: {
  value: number; choices: number[]; text: (n: number) => string; onPick: (n: number) => void
}) {
  const all = choices.includes(value) ? choices : [...choices, value].sort((a, b) => a - b)
  return (
    <select className="field" value={value} onChange={e => onPick(Number(e.target.value))}>
      {all.map(n => <option key={n} value={n}>{text(n)}</option>)}
    </select>
  )
}

export function CoinValues() {
  const t = useT()
  const icon = useRewardUnitIcon()
  const { values, save, result } = useHouseholdValues()
  if (!values) return null
  const lines: [NumberName, string][] = [
    ['default_coin_value', t('values.task')], ['homework_coin_value', t('values.homework')],
    ['grade_coin_value', t('values.grade')], ['document_filing_coins', t('values.document')],
  ]
  return (
    <Section fold="coins.values" icon="⚖️" title={t('values.coinsTitle')} help={t('values.coinsHelp')}>
      <div className="card flex flex-col gap-3">
        {lines.map(([name, label]) => (
          <Field key={name} label={label}>
            <Pick value={values[name]} choices={COINS} onPick={n => save({ [name]: n })} text={n => (n === 0 ? t('values.nothing') : `${n} ${icon}`)} />
          </Field>
        ))}
        {result && <Note ok={result === 'saved'}>{t(result === 'saved' ? 'values.saved' : 'common.failed')}</Note>}
      </div>
    </Section>
  )
}

export function HomeworkWindow() {
  const t = useT()
  const { values, save, result } = useHouseholdValues()
  if (!values) return null
  return (
    <Section fold="homework.window" icon="📅" title={t('values.windowTitle')} help={t('values.windowHelp')}>
      <div className="card flex flex-col gap-3">
        <Field label={t('values.window')}>
          <Pick value={values.homework_base_horizon_days} choices={[1, 2, 3, 5, 7]} onPick={n => save({ homework_base_horizon_days: n })} text={n => t('values.nextDays', { count: n })} />
        </Field>
        <Field label={t('values.extra')}>
          <Pick value={values.homework_max_extra_days} choices={[0, 1, 2, 3, 5, 7, 14]} onPick={n => save({ homework_max_extra_days: n })} text={n => (n === 0 ? t('values.noExtra') : t('values.moreDays', { count: n }))} />
        </Field>
        {result && <Note ok={result === 'saved'}>{t(result === 'saved' ? 'values.saved' : 'common.failed')}</Note>}
      </div>
    </Section>
  )
}

// Only when Schulmanager's container is switched on too: otherwise there is nothing to choose.
export function SchoolChoice() {
  const t = useT()
  const { values, save, result } = useHouseholdValues()
  if (!values?.school_module) return null
  // The page talks to the module it found when it opened: start again with the other one.
  const choose = (school: 'pronote' | 'schulmanager') => save({ school_module: school }).then(ok => { if (ok) window.location.reload() })
  return (
    <Section icon="🏫" title={t('values.schoolTitle')}>
      <div className="card flex flex-col gap-2">
        <div role="group" aria-label={t('values.schoolTitle')} className="flex flex-wrap gap-2">
          {(['pronote', 'schulmanager'] as const).map(school => (
            <button
              key={school} type="button" aria-pressed={values.school_module === school} onClick={() => choose(school)}
              className={`btn flex-1 ${values.school_module === school ? 'btn-main' : 'btn-soft'}`}
            >
              {t(`setup.options.${school}.title`)}
            </button>
          ))}
        </div>
        <p className="text-sm">{t('values.schoolHelp')}</p>
        {result === 'failed' && <Note>{t('common.failed')}</Note>}
      </div>
    </Section>
  )
}

export function TimeZoneLine() {
  const t = useT()
  const { values } = useHouseholdValues()
  if (!values) return null
  return <p className="text-sm text-white/85">🕒 {t('values.timezone', { zone: values.timezone })}</p>
}
