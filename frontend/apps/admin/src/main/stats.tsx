import { useEffect, useMemo, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { useT } from '../i18n'
import { API, ChildSummary, playMinutes as minutes, useRewardUnitIcon } from '../shared'
import { ChildPicker, FoldedList, Section } from '../ui'
import { YEAR_REVIEW, YearReview } from './year_review'

// Famille → 📊 Stats (ADR-0064, step 2): what the incentives did over time, per child or for
// the family, a period next to the one before. Read-only; the figures are worked out on the
// NAS by GET /stats, and GET /stats.csv gives the same for a spreadsheet.

type Period = 'week' | 'month' | 'school_year' | 'year'
const PERIODS: Period[] = ['week', 'month', 'school_year', 'year']
const SOURCES = ['tasks', 'homework', 'ahead', 'grades', 'scans', 'bonus', 'adjustments'] as const

type Figures = {
  period: { kind: Period; start: string; end: string; days: number }
  coins: {
    earned: number; lost: number; spent: number; per_day: number
    by_source: Record<(typeof SOURCES)[number], number>
    rate: { start: string; end: string; earned: number; per_day: number }[]
  }
  purchases: { date: string; title: string; coins: number; owner: string }[]
  bonuses: { count: number; coins: number; messages: { date: string; child: string; coins: number; message: string }[] }
  screen_time: {
    earned: number; by_provider: Record<string, number>; by_status: Record<string, number>
    played: Record<string, number>; played_total: number
    steam: { start: string; end: string; earned: number; played: number }[]
  }
  tasks: { done: number; lists: { child: string; label: string; days: number; total: number; done: number; full_days: number }[] }
  countdowns: { started: number; in_time: number; penalised: number; cancelled: number }
  school: { homework: number; ahead: number; grades: number; scans: number }
}
type Stats = {
  who: string; current: Figures; previous: Figures; partial: boolean
  unspent: { balance: number; by_account?: Record<string, number> }
  recorded_since: { purchases: string | null; task_counts: string | null; play_time: string | null }
}

const PROVIDERS: Record<string, string> = { steam: 'Steam', family_link: 'Family Link', family_safety: 'Family Safety' }
const STATUSES = ['granted', 'claimed', 'on_hold', 'declined', 'pending', 'revoked'] as const

/** The day `days` away from `iso`, as YYYY-MM-DD (dates only, no time zone involved). */
function shift(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

// `neutral`: more is neither better nor worse (coins spent), so no green or red.
function Delta({ now, before, invert = false, neutral = false }: { now: number; before: number; invert?: boolean; neutral?: boolean }) {
  const t = useT()
  if (before === 0 && now === 0) return null
  if (before === 0) return <span className="text-xs font-semibold text-gray-600">{t('stats.delta.new')}</span>
  const pct = Math.round(((now - before) / before) * 100)
  if (pct === 0) return <span className="text-xs font-semibold text-gray-600">= {t('stats.delta.same')}</span>
  const good = invert ? pct < 0 : pct > 0
  return (
    <span className={`text-xs font-semibold ${neutral ? 'text-gray-600' : good ? 'text-emerald-700' : 'text-rose-700'}`}>
      {pct > 0 ? '▲' : '▼'} {Math.abs(pct)} %
    </span>
  )
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="card flex flex-col gap-2">
      <h3 className="text-base font-bold">{title}</h3>
      {children}
    </div>
  )
}

function Big({ value, unit, now, before, invert, neutral, beforeText }: {
  value: string | number; unit?: string; now: number; before: number; invert?: boolean; neutral?: boolean; beforeText?: string
}) {
  const t = useT()
  return (
    <div className="flex items-baseline gap-2 flex-wrap">
      <span className="text-3xl font-extrabold text-gray-900">{value}</span>
      {unit && <span className="text-sm text-gray-600">{unit}</span>}
      <Delta now={now} before={before} invert={invert} neutral={neutral} />
      <span className="text-xs text-gray-600">{t('stats.delta.before', { value: beforeText ?? before })}</span>
    </div>
  )
}

function Bar({ label, value, max, extra }: { label: string; value: number; max: number; extra?: string }) {
  return (
    <div className="text-sm">
      <p className="flex justify-between gap-3"><span className="min-w-0">{label}</span><span className="shrink-0 font-semibold">{value}{extra ?? ''}</span></p>
      <div className="h-2.5 rounded-full bg-gray-200 overflow-hidden">
        <div className="h-full rounded-full bg-[rgb(var(--accent))]" style={{ width: `${max ? (value / max) * 100 : 0}%` }} />
      </div>
    </div>
  )
}

function NotRecorded({ since, start }: { since: string | null; start: string }) {
  const t = useT()
  const locale = useLocale()
  if (since && since <= start) return null
  return (
    <p className="text-xs text-gray-600 italic">
      {since
        ? t('stats.recordedSince', { date: new Date(`${since}T12:00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'long', year: 'numeric' }) })
        : t('stats.notRecorded')}
    </p>
  )
}

/** Steam time played next to Steam time earned, bucket by bucket (ADR-0064 step 3). */
function SteamPlayed({ cur, prev, label, minutes, since }: {
  cur: Figures; prev: Figures; label: (start: string) => string; minutes: (m: number) => string; since: string | null
}) {
  const t = useT()
  const buckets = cur.screen_time.steam
  const played = cur.screen_time.played.steam ?? 0
  const before = prev.screen_time.played.steam ?? 0
  const earned = buckets.reduce((n, b) => n + b.earned, 0)
  if (!since && !earned && !played) return null
  const max = Math.max(1, ...buckets.map(b => Math.max(b.earned, b.played)))
  const today = todayIso()
  return (
    <div className="flex flex-col gap-2 border-t pt-2">
      <h4 className="text-xs font-semibold text-gray-600">{t('stats.screen.steam.title')}</h4>
      <Big value={minutes(played)} unit={t('stats.screen.steam.played')} now={played} before={before}
        beforeText={minutes(before)} neutral />
      <div className="flex items-end gap-1 h-24 pt-1" role="img"
        aria-label={t('stats.screen.steam.chart', { earned: minutes(earned), played: minutes(played) })}>
        {buckets.map(b => (
          <div key={b.start} className="flex-1 flex flex-col items-center gap-1 min-w-0"
            title={`${label(b.start)} · ${t('stats.screen.steam.earned')} ${minutes(b.earned)} · ${t('stats.screen.steam.played')} ${minutes(b.played)}`}>
            <div className="w-full flex items-end justify-center gap-0.5 h-[72px]">
              <div className={`w-1/2 max-w-3 rounded-t ${b.start > today ? 'bg-gray-100' : 'bg-[rgb(var(--accent))]/35'}`}
                style={{ height: `${Math.max(2, (b.earned / max) * 72)}px` }} />
              <div className={`w-1/2 max-w-3 rounded-t ${b.start > today ? 'bg-gray-100' : 'bg-[rgb(var(--accent))]'}`}
                style={{ height: `${Math.max(2, (b.played / max) * 72)}px` }} />
            </div>
            <span className="text-[13px] leading-4 text-gray-600 truncate w-full text-center">{label(b.start)}</span>
          </div>
        ))}
      </div>
      <div className="flex gap-3 text-xs text-gray-600">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-sm bg-[rgb(var(--accent))]/35" />{t('stats.screen.steam.earned')} {minutes(earned)}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-sm bg-[rgb(var(--accent))]" />{t('stats.screen.steam.played')} {minutes(played)}</span>
      </div>
      <p className="text-xs text-gray-600">{t('stats.screen.steam.note')}</p>
      <NotRecorded since={since} start={cur.period.start} />
    </div>
  )
}

type Pace = { child: string; days: number; holiday_days: number; holidays_known: boolean; per_day: number | null }
type Feasible = {
  window_days: number
  paces: Pace[]
  accounts: {
    id: string; children: string[]; per_day: number | null; balance: number
    rewards: { id: number; title: string; owner: string; cost: number; days_full: number | null; days_left: number | null }[]
  }[]
}

/** "5 jours", "3 semaines", "4 mois": rounded the way a parent would say it. */
function useDuration() {
  const t = useT()
  return (days: number) => {
    if (days < 14) return t('stats.feasible.duration.days', { count: days })
    if (days < 63) return t('stats.feasible.duration.weeks', { count: Math.round(days / 7) })
    return t('stats.feasible.duration.months', { count: Math.round(days / 30) })
  }
}

/** What is feasible: each reward not bought yet, at the last 8 weeks' pace (ADR-0064 step 4). */
function FeasibleCard({ who, nameOf }: { who: string; nameOf: (id: string) => string }) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const duration = useDuration()
  const [data, setData] = useState<Feasible | null>(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    let live = true
    setData(null)
    setError(false)
    fetch(`${API}/stats/feasible?who=${encodeURIComponent(who)}`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(d => { if (live) setData(d) })
      .catch(() => { if (live) setError(true) })
    return () => { live = false }
  }, [who])

  const unknown = data?.paces.filter(p => !p.holidays_known).map(p => nameOf(p.child)) ?? []
  const holidayDays = Math.max(0, ...(data?.paces.map(p => p.holiday_days) ?? [0]))
  return (
    <div className="md:col-span-2">
      <Card title={t('stats.feasible.title')}>
        <p className="text-xs text-gray-600">{t('stats.feasible.intro', { weeks: (data?.window_days ?? 56) / 7 })}</p>
        {error && <p className="text-sm text-rose-700">{t('stats.feasible.error')}</p>}
        {!data && !error && <p className="text-sm text-gray-600">{t('stats.loading')}</p>}
        {data && (
          <div className="grid gap-3 md:grid-cols-2">
            {data.accounts.map(a => (
              <div key={a.id} className="flex flex-col gap-1">
                <div className="flex items-baseline gap-2 flex-wrap">
                  <span className="font-semibold text-gray-800">
                    {a.id === 'pool' ? `${t('stats.common')} (${a.children.map(nameOf).join(', ')})` : nameOf(a.id)}
                  </span>
                  <span className="text-sm text-gray-600">
                    {a.per_day === null ? t('stats.feasible.noPace') : t('stats.feasible.pace', { pace: a.per_day, icon })}
                  </span>
                  <span className="text-xs text-gray-600">· {t('stats.feasible.balance', { count: a.balance, icon })}</span>
                </div>
                {a.rewards.length === 0 ? (
                  <p className="text-xs text-gray-600 italic">{t('stats.feasible.noRewards')}</p>
                ) : (
                  <ul className="flex flex-col gap-1 text-sm">
                    <FoldedList as="li" items={a.rewards} visible={6} render={r => (
                      <span className="flex flex-col">
                        <span className="flex gap-2 items-baseline">
                          <span className="flex-1 min-w-0 text-gray-800">
                            {r.title}{a.id === 'pool' && r.owner !== 'common' && <span className="text-gray-600"> · {nameOf(r.owner)}</span>}
                          </span>
                          <span className="text-gray-600 shrink-0">{r.cost} {icon}</span>
                          <span className={`shrink-0 text-right font-semibold ${r.days_left === 0 ? 'text-emerald-700' : 'text-gray-800'}`}>
                            {r.days_left === 0 ? t('stats.feasible.ready')
                              : r.days_left === null ? '—' : t('stats.feasible.left', { duration: duration(r.days_left) })}
                          </span>
                        </span>
                        {r.days_full !== null && (
                          <span className="text-xs text-gray-600">{t('stats.feasible.full', { duration: duration(r.days_full) })}</span>
                        )}
                      </span>
                    )} />
                  </ul>
                )}
              </div>
            ))}
          </div>
        )}
        {data && (
          <p className="text-xs text-gray-600">
            {holidayDays > 0 && t('stats.feasible.holidaysOut', { count: holidayDays })}{' '}
            {unknown.length > 0 && t('stats.feasible.holidaysUnknown', { names: unknown.join(', ') })}
          </p>
        )}
      </Card>
    </div>
  )
}

/** The figures, or a child's year in review at its own address, so the phone's Back button leaves it. */
export function StatsSection({ children }: { children: ChildSummary[] }) {
  const [, redraw] = useState(0)
  const [who, setWho] = useState('family')
  useEffect(() => {
    const onChange = () => redraw(n => n + 1)
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  // Read at each render: the page's own menu changes the address without a `hashchange`.
  return window.location.hash === YEAR_REVIEW
    ? <YearReview children={children} first={who} />
    : <StatsFigures children={children} who={who} setWho={setWho} />
}

function StatsFigures({ children, who, setWho }: { children: ChildSummary[]; who: string; setWho: (who: string) => void }) {
  const t = useT()
  const locale = useLocale()
  const icon = useRewardUnitIcon()
  const [period, setPeriod] = useState<Period>('week')
  const [day, setDay] = useState(todayIso())
  const [data, setData] = useState<Stats | null>(null)
  const [error, setError] = useState('')

  const query = `who=${encodeURIComponent(who)}&period=${period}&date=${day}`
  useEffect(() => {
    let live = true
    setError('')
    fetch(`${API}/stats?${query}`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(d => { if (live) setData(d) })
      .catch(() => { if (live) setError(t('stats.error')) })
    return () => { live = false }
  }, [query, t])

  const nameOf = useMemo(() => {
    const names = Object.fromEntries(children.map(c => [c.id, c.name]))
    return (id: string) => names[id] ?? (id === 'common' ? t('stats.common') : id)
  }, [children, t])

  const fmt = (iso: string, opts: Intl.DateTimeFormatOptions) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale, opts)
  const periodLabel = (f: Figures) => {
    const { start, end, kind } = f.period
    if (kind === 'month') return fmt(start, { month: 'long', year: 'numeric' })
    if (kind === 'year') return start.slice(0, 4)
    if (kind === 'school_year') return `${start.slice(0, 4)}–${end.slice(0, 4)}`
    return `${fmt(start, { day: 'numeric', month: 'short' })} – ${fmt(end, { day: 'numeric', month: 'short', year: 'numeric' })}`
  }

  const rangeLabel = (f: Figures) =>
    `${fmt(f.period.start, { day: 'numeric', month: 'short' })} – ${fmt(f.period.end, { day: 'numeric', month: 'short', year: 'numeric' })}`
  const bucketLabel = (start: string) =>
    period === 'week' ? fmt(start, { weekday: 'narrow' })
      : period === 'month' ? fmt(start, { day: 'numeric' })
      : fmt(start, { month: 'narrow' })
  const cur = data?.current
  const prev = data?.previous

  return (
    <Section icon="📊" title={t('stats.title')} help={t('stats.intro')}>
      {children.length > 0 && (
        <a href={YEAR_REVIEW} className="card mb-4 flex items-center gap-3">
          <span aria-hidden="true" className="text-3xl">📖</span>
          <span className="flex-1 min-w-0">
            <span className="block text-base font-bold">{t('yearReview.title')}</span>
            <span className="block text-sm text-gray-700">{t('yearReview.link')}</span>
          </span>
          <span aria-hidden="true" className="text-2xl text-gray-500">›</span>
        </a>
      )}
      {/* Who and when */}
      <div className="flex flex-col gap-3 mb-4">
        <ChildPicker children={children} value={who} onChange={setWho} everyone={{ id: 'family', name: t('stats.family') }} />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          {PERIODS.map(p => (
            <button
              key={p} onClick={() => setPeriod(p)} aria-pressed={period === p}
              className={`btn !px-2 ${period === p ? 'bg-white text-gray-900' : 'btn-glass'}`}
            >
              {t(`stats.period.${p}`)}
            </button>
          ))}
        </div>
        {cur && (
          <div className="text-white text-center">
            <div className="flex items-center gap-2">
              <button onClick={() => setDay(shift(cur.period.start, -1))} aria-label={t('stats.previousPeriod')} className="btn btn-glass w-12 !px-0 !text-xl">‹</button>
              <span className="flex-1 font-bold text-lg first-letter:uppercase">{periodLabel(cur)}</span>
              <button
                onClick={() => setDay(shift(cur.period.end, 1))} aria-label={t('stats.nextPeriod')}
                disabled={cur.period.end >= todayIso()} className="btn btn-glass w-12 !px-0 !text-xl"
              >›</button>
            </div>
            {prev && data && <p className="text-xs text-white/80">{t('stats.comparedWith', { period: data.partial ? rangeLabel(prev) : periodLabel(prev) })}</p>}
          </div>
        )}
      </div>

      {error && <p className="text-rose-300 text-sm mb-3">{error}</p>}
      {!cur || !prev || !data ? (
        !error && <p className="text-white/85 text-sm">{t('stats.loading')}</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {/* 1. Coins earned, by source; lost apart */}
          <Card title={t('stats.coins.title')}>
            <Big value={cur.coins.earned} unit={icon} now={cur.coins.earned} before={prev.coins.earned} />
            <div className="flex flex-col gap-1">
              {SOURCES.filter(s => cur.coins.by_source[s] || prev.coins.by_source[s]).map(s => (
                <Bar key={s} label={t(`stats.source.${s}`)} value={cur.coins.by_source[s]}
                  max={Math.max(...SOURCES.map(x => cur.coins.by_source[x]))} />
              ))}
            </div>
            <p className="text-xs text-gray-600">
              {t('stats.coins.lost', { count: cur.coins.lost, icon })} · <Delta now={cur.coins.lost} before={prev.coins.lost} invert />
            </p>
          </Card>

          {/* 2. Coin rate */}
          <Card title={t('stats.rate.title')}>
            <Big value={cur.coins.per_day} unit={t('stats.rate.unit', { icon })} now={cur.coins.per_day} before={prev.coins.per_day} />
            <div className="flex items-end gap-1 h-28 pt-2" role="img" aria-label={t('stats.rate.title')}>
              {cur.coins.rate.map(b => {
                const max = Math.max(1, ...cur.coins.rate.map(x => x.per_day))
                const future = b.start > todayIso()
                return (
                  <div key={b.start} className="flex-1 flex flex-col items-center gap-1 min-w-0"
                    title={`${fmt(b.start, { day: 'numeric', month: 'short' })}: ${b.per_day} ${icon}/${t('stats.rate.day')}`}>
                    <div className={`w-full rounded-t-md ${future ? 'bg-gray-100' : 'bg-[rgb(var(--accent))]'}`}
                      style={{ height: `${Math.max(3, (b.per_day / max) * 88)}px` }} />
                    <span className="text-[13px] leading-4 text-gray-600 truncate w-full text-center">{bucketLabel(b.start)}</span>
                  </div>
                )
              })}
            </div>
          </Card>

          {/* What is feasible: not tied to the period, always the last 8 weeks */}
          <FeasibleCard who={who} nameOf={nameOf} />

          {/* 3. What the coins became */}
          <Card title={t('stats.spent.title')}>
            <Big value={cur.coins.spent} unit={icon} now={cur.coins.spent} before={prev.coins.spent} neutral />
            <p className="text-xs text-gray-600">{t('stats.spent.unspent', { count: data.unspent.balance, icon })}</p>
            {cur.purchases.length > 0 ? (
              <ul className="flex flex-col gap-1 text-sm">
                <FoldedList as="li" items={cur.purchases} visible={5} render={p => (
                  <span className="flex gap-2">
                    <span className="text-gray-600 w-[4.5rem] shrink-0">{fmt(p.date, { day: 'numeric', month: 'short' })}</span>
                    <span className="flex-1 text-gray-800">{p.title}{who === 'family' && <span className="text-gray-600"> · {nameOf(p.owner)}</span>}</span>
                    <span className="font-semibold">{p.coins} {icon}</span>
                  </span>
                )} />
              </ul>
            ) : <p className="text-xs text-gray-600 italic">{t('stats.spent.none')}</p>}
            <NotRecorded since={data.recorded_since.purchases} start={cur.period.start} />
          </Card>

          {/* 4. Incentives given */}
          <Card title={t('stats.given.title')}>
            <div className="grid grid-cols-3 gap-2 text-center">
              <div><div className="text-2xl font-bold">{cur.bonuses.count}</div><div className="text-xs text-gray-600">{t('stats.given.bonuses', { coins: cur.bonuses.coins, icon })}</div></div>
              <div><div className="text-2xl font-bold">{cur.purchases.length}</div><div className="text-xs text-gray-600">{t('stats.given.rewards')}</div></div>
              <div><div className="text-2xl font-bold">{minutes(cur.screen_time.earned)}</div><div className="text-xs text-gray-600">{t('stats.given.screenTime')}</div></div>
            </div>
            {cur.bonuses.messages.length > 0 && (
              <ul className="flex flex-col gap-1 text-sm border-t pt-2">
                <FoldedList as="li" items={cur.bonuses.messages} visible={3} render={m => (
                  <span className="flex gap-2">
                    <span className="text-gray-600 w-[4.5rem] shrink-0">{fmt(m.date, { day: 'numeric', month: 'short' })}</span>
                    <span className="flex-1 text-gray-700 italic">{t('screenTime.quoted', { name: m.message })}{who === 'family' && <span className="not-italic text-gray-600"> · {nameOf(m.child)}</span>}</span>
                    <span className="font-semibold">+{m.coins}</span>
                  </span>
                )} />
              </ul>
            )}
          </Card>

          {/* 5. Screen time earned, and played */}
          <Card title={t('stats.screen.title')}>
            <Big value={minutes(cur.screen_time.earned)} now={cur.screen_time.earned} before={prev.screen_time.earned} beforeText={minutes(prev.screen_time.earned)} />
            <div className="flex flex-col gap-1">
              {Object.entries(cur.screen_time.by_provider).map(([p, m]) => (
                <Bar key={p} label={`${t('stats.screen.earnedIn')} ${PROVIDERS[p] ?? p}`} value={m} extra=" min"
                  max={cur.screen_time.earned} />
              ))}
            </div>
            {Object.keys(cur.screen_time.by_status).length > 0 && (
              <p className="text-xs text-gray-600">
                {STATUSES.filter(s => cur.screen_time.by_status[s]).map(s => `${t(`stats.screen.status.${s}`)} ${minutes(cur.screen_time.by_status[s])}`).join(' · ')}
              </p>
            )}
            <SteamPlayed cur={cur} prev={prev} label={bucketLabel} minutes={minutes}
              since={data.recorded_since.play_time} />
          </Card>

          {/* 6. Tasks */}
          <Card title={t('stats.tasks.title')}>
            <Big value={cur.tasks.done} now={cur.tasks.done} before={prev.tasks.done} />
            {cur.tasks.lists.length > 0 && (
              <div className="flex flex-col gap-1">
                {cur.tasks.lists.map(l => (
                  <Bar key={`${l.child}-${l.label}`}
                    label={who === 'family' ? `${nameOf(l.child)} · ${l.label}` : l.label}
                    value={Math.round((l.done / Math.max(1, l.total)) * 100)} max={100} extra=" %" />
                ))}
                <p className="text-xs text-gray-600">{t('stats.tasks.share')}</p>
              </div>
            )}
            <NotRecorded since={data.recorded_since.task_counts} start={cur.period.start} />
          </Card>

          {/* 7. Superhero countdowns */}
          <Card title={t('stats.countdowns.title')}>
            <div className="grid grid-cols-3 gap-2 text-center">
              <div><div className="text-2xl font-bold">{cur.countdowns.started}</div><div className="text-xs text-gray-600">{t('stats.countdowns.started')}</div></div>
              <div><div className="text-2xl font-bold text-emerald-700">{cur.countdowns.in_time}</div><div className="text-xs text-gray-600">{t('stats.countdowns.inTime')}</div></div>
              <div><div className="text-2xl font-bold text-rose-700">{cur.countdowns.penalised}</div><div className="text-xs text-gray-600">{t('stats.countdowns.penalised')}</div></div>
            </div>
            <p className="text-xs text-gray-600 text-center">
              {t('stats.countdowns.penalisedBefore', { count: prev.countdowns.penalised })} <Delta now={cur.countdowns.penalised} before={prev.countdowns.penalised} invert />
            </p>
          </Card>

          {/* 8. School */}
          <Card title={t('stats.school.title')}>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
              {(['homework', 'ahead', 'grades', 'scans'] as const).map(k => (
                <div key={k}>
                  <div className="text-2xl font-bold">{cur.school[k]}</div>
                  <div className="text-xs text-gray-600">{t(`stats.school.${k}`)}</div>
                  <Delta now={cur.school[k]} before={prev.school[k]} />
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
      <a href={`${API}/stats.csv?${query}`} className="btn btn-glass w-full mt-4">⬇ {t('stats.csv')}</a>
    </Section>
  )
}
