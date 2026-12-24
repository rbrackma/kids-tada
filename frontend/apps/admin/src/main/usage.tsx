import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { useT, type T } from '../i18n'
import { call, errorText } from '../request'
import { type ChildSummary, formatRelativeTime } from '../shared'
import { ChildPicker, DeleteAllButton, FoldedList, Note, Section } from '../ui'
import { AppIcon } from './familylink_apps'
import { addressPart, setAddressPart } from './screens'
import { type Column, COMPUTER, duration, PHONE, UsageChart } from './usage_chart'

// Écrans → 📊 Écran stats (ADR-0088): what a child used the screens for, per day, week or month, and at
// what time of the day. Read-only; the backend reads the services every 15 minutes.

type Period = 'day' | 'week' | 'month'
const PERIODS: Period[] = ['day', 'week', 'month']
type Provider = 'family_link' | 'family_safety' | 'steam'
const NAMES: Record<Provider, string> = { family_link: 'Family Link', family_safety: 'Family Safety', steam: 'Steam' }

type App = { id: string; label: string | null; icon: string | null; providers: Provider[]; days: number; seconds: number }
type Usage = {
  period: { kind: Period; start: string; end: string }
  total_seconds: number; phone_seconds: number; computer_seconds: number
  average_seconds: number | null; previous_average_seconds: number | null
  days: { day: string; phone: number | null; computer: number | null }[]
  apps: App[]
  hours: { hour: number; phone: number; computer: number; apps: { label: string; seconds: number }[] }[]
  hour_days: number; counted_once: boolean
  first_day: string | null; hours_since: string | null; starts_again: string | null
  services: { id: Provider; state: 'waiting' | 'ok' | 'failed' | 'not_linked'; read_at: string | null }[]
}

const REFRESH_MS = 5 * 60_000

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const noon = (day: string) => new Date(`${day}T12:00:00`)
function shift(day: string, by: number): string {
  const d = noon(day)
  d.setDate(d.getDate() + by)
  return iso(d)
}

export function UsagePage({ children }: { children: ChildSummary[] }) {
  const t = useT()
  const locale = useLocale()
  const [asked, setAsked] = useState(() => addressPart(3) ?? '')
  const who = children.some(c => c.id === asked) ? asked : children[0]?.id
  const [period, setPeriod] = useState<Period>('week')
  const [day, setDay] = useState<string | null>(null) // null: the present one
  const [found, setFound] = useState<{ key: string; data: Usage } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const key = `${who}?period=${period}${day ? `&date=${day}` : ''}`
  const load = useCallback(() => {
    if (!who) return Promise.resolve()
    const [id, query] = key.split('?')
    return call<Usage>(`/children/${id}/usage?${query}`)
      .then(data => { setFound({ key, data }); setError(null) })
      .catch(e => setError(errorText(e, t)))
  }, [key, who, t])
  useEffect(() => {
    load()
    const id = window.setInterval(() => { if (!document.hidden) load() }, REFRESH_MS)
    return () => window.clearInterval(id)
  }, [load])

  // The previous one stays while the next is fetched, but never another child's.
  const data = found && found.key.split('?')[0] === who ? found.data : null
  const today = iso(new Date())
  const fmt = (d: string, options: Intl.DateTimeFormatOptions) => noon(d).toLocaleDateString(locale, options)

  if (!who) return <p className="text-white/85 text-sm">{t('common.loading')}</p>

  const title = data && (
    data.period.kind === 'day' ? fmt(data.period.start, { weekday: 'long', day: 'numeric', month: 'long' })
      : data.period.kind === 'month' ? fmt(data.period.start, { month: 'long', year: 'numeric' })
        : `${fmt(data.period.start, { day: 'numeric', month: 'short' })} – ${fmt(data.period.end, { day: 'numeric', month: 'short' })}`
  )
  const linked = data?.services.some(s => s.state !== 'not_linked')

  return (
    <Section icon="📊" title={t('usage.title')} help={t('usage.help')}>
      <div className="flex flex-col gap-3 mb-4">
        {children.length > 1 && <ChildPicker children={children} value={who} onChange={id => { setAsked(id); setAddressPart(3, id) }} />}
        <div role="group" aria-label={t('usage.periods')} className="grid grid-cols-3 gap-2">
          {PERIODS.map(p => (
            <button
              key={p} type="button" aria-pressed={period === p} onClick={() => setPeriod(p)}
              className={`btn !px-2 ${period === p ? 'bg-white text-gray-900' : 'btn-glass'}`}
            >
              {t(`usage.period.${p}`)}
            </button>
          ))}
        </div>
        {data && (
          <div className="flex items-center gap-2 text-white text-center">
            <button type="button" onClick={() => setDay(shift(data.period.start, -1))} aria-label={t('stats.previousPeriod')} className="btn btn-glass w-12 !px-0 !text-xl">‹</button>
            <span className="flex-1 font-bold text-lg first-letter:uppercase">{title}</span>
            <button
              type="button" disabled={data.period.end >= today} aria-label={t('stats.nextPeriod')}
              onClick={() => { const next = shift(data.period.end, 1); setDay(next >= today ? null : next) }}
              className="btn btn-glass w-12 !px-0 !text-xl"
            >›</button>
          </div>
        )}
      </div>

      {error && <div className="mb-3"><Note>{error}</Note></div>}
      {!data ? !error && <p className="text-white/85 text-sm">{t('common.loading')}</p>
        : !linked ? <NoAccount />
          : <Figures data={data} today={today} t={t} locale={locale} />}
      {data && linked && (
        <Sources data={data} onEmpty={() => call(`/children/${who}/usage`, 'DELETE').then(load).catch(e => setError(errorText(e, t)))} />
      )}
    </Section>
  )
}

function NoAccount() {
  const t = useT()
  return (
    <div className="card text-sm flex flex-col gap-1">
      <p className="font-bold text-base">{t('usage.noAccount.title')}</p>
      <p>{t('usage.noAccount.text')}</p>
    </div>
  )
}

function Figures({ data, today, t, locale }: { data: Usage; today: string; t: T; locale: string }) {
  const { kind } = data.period
  const read = data.days.some(d => d.phone !== null)
  if (!read) {
    return (
      <div className="card text-sm">
        <p className="font-bold text-base">{t('usage.nothing.title')}</p>
        <p>{data.starts_again ? t('usage.nothing.tomorrow') : data.first_day === null ? t('usage.nothing.soon') : t('usage.nothing.period')}</p>
      </div>
    )
  }
  const hoursKnown = data.hour_days > 0
  const perDay = kind !== 'day' && data.hour_days > 1
  const hours: Column[] = data.hours.map(h => ({
    id: String(h.hour),
    axis: t('usage.hour', { hour: h.hour }),
    title: t('usage.hours', { from: h.hour, to: h.hour + 1 }),
    phone: perDay ? h.phone / data.hour_days : h.phone,
    computer: perDay ? h.computer / data.hour_days : h.computer,
    // Over a week these would be sums beside averages.
    more: perDay ? [] : h.apps.map(a => `${a.label} ${duration(a.seconds, t)}`),
  }))
  const days: Column[] = data.days.map(d => ({
    id: d.day,
    axis: noon(d.day).toLocaleDateString(locale, kind === 'week' ? { weekday: 'short' } : { day: 'numeric' }),
    title: noon(d.day).toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long' }),
    phone: d.phone, computer: d.computer,
    more: d.day > today ? [] : d.phone === null ? [t('usage.notRead')] : d.day === today ? [t('usage.notOver')] : [],
  }))
  const both = data.phone_seconds > 0 && data.computer_seconds > 0
  const hourChart = hoursKnown
    ? <UsageChart label={t('usage.when.title')} columns={hours} everyAxis={3} />
    : <p className="text-sm text-gray-700">{t('usage.when.none')}</p>
  const since = data.hours_since && data.hours_since > data.period.start
    && <p className="text-xs text-gray-600">{t('usage.when.since', { date: noon(data.hours_since).toLocaleDateString(locale, { day: 'numeric', month: 'long' }) })}</p>

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="card flex flex-col gap-3 md:col-span-2">
        <Headline data={data} t={t} />
        {both && (
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-gray-800">
            <Key colour={PHONE} text={t('usage.phone')} value={duration(data.phone_seconds, t)} />
            <Key colour={COMPUTER} text={t('usage.computer')} value={duration(data.computer_seconds, t)} />
          </div>
        )}
        {kind === 'day' ? hourChart : <UsageChart label={t('usage.perDay')} columns={days} everyAxis={kind === 'month' ? 5 : 1} average={data.average_seconds} />}
        {kind === 'day' && since}
        {data.counted_once && <p className="text-xs text-gray-600">{t('usage.countedOnce')}</p>}
      </div>

      <div className="card flex flex-col gap-2">
        <h3 className="text-base font-bold">{t('usage.apps')}</h3>
        {data.apps.length === 0 ? <p className="text-sm text-gray-700">{t('usage.noApps')}</p> : (
          <ul className="flex flex-col gap-2.5">
            <FoldedList as="li" items={data.apps} visible={8} render={app => <AppLine key={`${app.providers[0]}-${app.id}`} app={app} max={data.apps[0].seconds} t={t} />} />
          </ul>
        )}
      </div>

      {kind !== 'day' && (
        <div className="card flex flex-col gap-2">
          <h3 className="text-base font-bold">{t('usage.when.title')}</h3>
          <p className="text-xs text-gray-600">{t(perDay ? 'usage.when.average' : 'usage.when.about')}</p>
          {hourChart}
          {since}
        </div>
      )}
    </div>
  )
}

function Headline({ data, t }: { data: Usage; t: T }) {
  const { kind } = data.period
  const now = data.average_seconds, before = data.previous_average_seconds
  const difference = now !== null && before ? Math.round(((now - before) / before) * 100) : null
  if (kind === 'day') {
    return <p className="flex items-baseline gap-2 flex-wrap"><span className="text-3xl font-extrabold text-gray-900">{duration(data.total_seconds, t)}</span></p>
  }
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="text-3xl font-extrabold text-gray-900">{duration(now ?? 0, t)}</span>
      <span className="text-sm text-gray-700">{t('usage.aDay')}</span>
      {/* Neither green nor red: whether less is better is the parents' to say. */}
      {difference !== null && (
        <span className="text-sm font-semibold text-gray-700">
          {difference === 0 ? t(`usage.same.${kind}`) : t(`usage.than.${kind}`, { change: `${difference > 0 ? '+' : '−'}${Math.abs(difference)} %` })}
        </span>
      )}
      <span className="text-sm text-gray-700">{t('usage.total', { time: duration(data.total_seconds, t) })}</span>
    </div>
  )
}

function Key({ colour, text, value }: { colour: string; text: string; value: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span aria-hidden="true" className="w-3 h-3 rounded-sm" style={{ background: colour }} />{text} <b>{value}</b>
    </span>
  )
}

function AppLine({ app, max, t }: { app: App; max: number; t: T }) {
  const label = app.label ?? t('usage.unnamed', { id: app.id })
  return (
    <li className="flex items-center gap-3 text-sm">
      <AppIcon app={{ label, icon: app.icon }} />
      <span className="flex-1 min-w-0">
        <span className="flex justify-between gap-3">
          <span className="min-w-0 truncate font-semibold">{label}</span>
          <span className="shrink-0 font-semibold">{duration(app.seconds, t)}</span>
        </span>
        <span className="block h-2 my-1 rounded-full bg-gray-200 overflow-hidden">
          <span className="block h-full rounded-full" style={{ width: `${(app.seconds / max) * 100}%`, background: app.providers[0] === 'family_link' ? PHONE : COMPUTER }} />
        </span>
        <span className="block text-xs text-gray-600">{app.providers.map(p => NAMES[p]).join(' + ')}</span>
      </span>
    </li>
  )
}

function Sources({ data, onEmpty }: { data: Usage; onEmpty: () => Promise<unknown> }) {
  const t = useT()
  return (
    <div className="card mt-4 text-sm flex flex-col gap-2">
      <h3 className="text-base font-bold">{t('usage.sources.title')}</h3>
      <ul className="flex flex-col gap-1">
        {data.services.map(s => (
          <li key={s.id} className="flex flex-wrap gap-x-2">
            <b>{NAMES[s.id]}</b>
            <span className={s.state === 'failed' ? 'text-amber-800 font-semibold' : 'text-gray-700'}>
              {s.state === 'failed' && '⚠️ '}
              {t(`usage.sources.${s.state}`, { when: s.read_at ? formatRelativeTime(s.read_at, t) : t('usage.sources.never') })}
            </span>
          </li>
        ))}
      </ul>
      <p className="text-gray-700">{t('usage.sources.how')}</p>
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex-1 min-w-[12rem] text-gray-700">{t('usage.sources.kept')}</span>
        {data.first_day && <DeleteAllButton onDelete={onEmpty} question={t('usage.confirmEmpty')} />}
      </div>
    </div>
  )
}
