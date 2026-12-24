import { useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { useT } from '../i18n'
import { API, ChildSummary, playMinutes, useRewardUnitIcon } from '../shared'
import { ChildPicker, Note, Section, Switch } from '../ui'

// Famille → 📊 Stats → 📖 (ADR-0064, step 5): one child's year, told as a story to look back on
// together, and to print. Only what went well: penalties and half-done lists stay in Stats.

type Kind = 'year' | 'school_year'
type Review = {
  child: string
  period: { kind: Kind; start: string; end: string }
  running: boolean
  coins: { earned: number; best_month: { start: string; earned: number } | null }
  tasks: { done: number; longest_run: { days: number; start: string; end: string } | null }
  rewards: { date: string; title: string; coins: number; shared: boolean }[]
  screen_time: { earned: number; steam_played: number }
  bonuses: { count: number; coins: number; messages: { date: string; coins: number; message: string }[] }
  countdowns_in_time: number
  recorded_since: { purchases: string | null; task_counts: string | null; play_time: string | null }
}

export const YEAR_REVIEW = '#family/stats/year'

function Chapter({ icon, title, children }: { icon: string; title: string; children: React.ReactNode }) {
  return (
    <section className="flex gap-3 break-inside-avoid-page border-t border-gray-200 pt-4">
      <span aria-hidden="true" className="text-3xl leading-none">{icon}</span>
      <div className="flex-1 min-w-0 flex flex-col gap-1">
        <h3 className="text-lg font-bold">{title}</h3>
        {children}
      </div>
    </section>
  )
}

/** A dated list: a few lines on the screen until asked for more, all of them on paper. */
function Lines<T>({ items, render }: { items: T[]; render: (item: T) => React.ReactNode }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const visible = 8
  const more = items.length - visible
  return (
    <>
      <ul className="flex flex-col gap-1 text-sm">
        {items.map((item, i) => (
          <li key={i} className={`gap-2 ${open || i < visible ? 'flex' : 'hidden print:flex'}`}>{render(item)}</li>
        ))}
      </ul>
      {more > 0 && (
        <button onClick={() => setOpen(o => !o)} aria-expanded={open} className="btn btn-soft w-full print:hidden">
          {open ? `▴ ${t('fold.less')}` : `▾ ${t('fold.more', { count: more })}`}
        </button>
      )}
    </>
  )
}

function Story({ review, child }: { review: Review; child: ChildSummary }) {
  const t = useT()
  const locale = useLocale()
  const icon = useRewardUnitIcon()
  const date = (iso: string, opts: Intl.DateTimeFormatOptions) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale, opts)
  const day = (iso: string) => date(iso, { day: 'numeric', month: 'long' })
  const short = (iso: string) => <span className="text-gray-600 w-[4.5rem] shrink-0">{date(iso, { day: 'numeric', month: 'short' })}</span>
  const { coins, tasks, rewards, screen_time: screen, bonuses, period } = review
  const year = period.kind === 'year' ? period.start.slice(0, 4) : `${period.start.slice(0, 4)}–${period.end.slice(0, 4)}`
  const empty = !coins.earned && !tasks.done && !rewards.length && !screen.earned && !screen.steam_played
    && !bonuses.count && !review.countdowns_in_time

  // A record that started during the year: say so, or the story would look shorter than it was.
  const since = (start: string | null) => start && start > period.start && (
    <p className="text-xs text-gray-600 italic">
      {t('stats.recordedSince', { date: date(start, { day: 'numeric', month: 'long', year: 'numeric' }) })}
    </p>
  )

  return (
    <article className="card !p-5 flex flex-col gap-4 border-t-8" style={{ borderColor: child.color }}>
      <header>
        <p className="text-2xl font-extrabold">{empty ? child.name : t('yearReview.heading', { name: child.name })}</p>
        <p className="text-base text-gray-700">
          {t('yearReview.year', { year })}
          {review.running && ` · ${t('yearReview.running')}`}
        </p>
      </header>
      {empty && <p className="text-base">{t('yearReview.empty')}</p>}

      {coins.earned > 0 && (
        <Chapter icon={icon} title={t('yearReview.coins', { count: coins.earned, icon })}>
          {coins.best_month && (
            <p>{t('yearReview.bestMonth', {
              month: date(coins.best_month.start, { month: 'long', year: 'numeric' }), coins: coins.best_month.earned, icon,
            })}</p>
          )}
        </Chapter>
      )}

      {tasks.done > 0 && (
        <Chapter icon="✅" title={t('yearReview.tasks', { count: tasks.done })}>
          {tasks.longest_run && tasks.longest_run.days > 1 && (
            <p>{t('yearReview.run', { days: tasks.longest_run.days, from: day(tasks.longest_run.start), to: day(tasks.longest_run.end) })}</p>
          )}
          {tasks.longest_run && since(review.recorded_since.task_counts)}
        </Chapter>
      )}

      {rewards.length > 0 && (
        <Chapter icon="🎁" title={t('yearReview.rewards', { count: rewards.length })}>
          <Lines items={rewards} render={r => (
            <>
              {short(r.date)}
              <span className="flex-1 min-w-0">{r.title}{r.shared && <span className="text-gray-600"> · {t('stats.common')}</span>}</span>
              <span className="shrink-0 font-semibold">{r.coins} {icon}</span>
            </>
          )} />
          {since(review.recorded_since.purchases)}
        </Chapter>
      )}

      {(screen.earned > 0 || screen.steam_played > 0) && (
        <Chapter icon="🎮" title={screen.earned > 0
          ? t('yearReview.screen', { time: playMinutes(screen.earned) })
          : t('yearReview.played', { time: playMinutes(screen.steam_played) })}>
          {screen.earned > 0 && screen.steam_played > 0 && <p>{t('yearReview.played', { time: playMinutes(screen.steam_played) })}</p>}
          {screen.steam_played > 0 && since(review.recorded_since.play_time)}
        </Chapter>
      )}

      {bonuses.count > 0 && (
        <Chapter icon="💌" title={t('yearReview.bonuses', { count: bonuses.count, coins: bonuses.coins, icon })}>
          <Lines items={bonuses.messages} render={m => (
            <>
              {short(m.date)}
              <span className="flex-1 min-w-0 italic">{t('screenTime.quoted', { name: m.message })}</span>
              <span className="shrink-0 font-semibold">+{m.coins}</span>
            </>
          )} />
        </Chapter>
      )}

      {review.countdowns_in_time > 0 && (
        <Chapter icon="🦸" title={t('yearReview.heroes', { count: review.countdowns_in_time })}>{null}</Chapter>
      )}
    </article>
  )
}

/** The kiosk's card, around New Year: off until a parent switches it on. */
function KioskCard() {
  const t = useT()
  const [on, setOn] = useState<boolean | null>(null)
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)
  const url = `${API}/admin/year-review-card`
  const answer = (r: Response) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status))))
  useEffect(() => {
    fetch(url).then(answer).then(d => setOn(d.enabled)).catch(() => setFailed(true))
  }, [url])
  const save = (enabled: boolean) => {
    setFailed(false)
    setSaving(true)
    fetch(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }) })
      .then(answer).then(d => setOn(d.enabled)).catch(() => setFailed(true)).finally(() => setSaving(false))
  }
  if (on === null && !failed) return null
  return (
    <div className="card mt-4 flex flex-col gap-3 print:hidden">
      {on !== null && <Switch on={on} title={t('yearReview.kiosk')} text={t('yearReview.kioskHelp')} disabled={saving} onClick={() => save(!on)} />}
      {failed && <Note>{t('common.failed')}</Note>}
    </div>
  )
}

export function YearReview({ children, first }: { children: ChildSummary[]; first: string }) {
  const t = useT()
  const [chosen, setChosen] = useState(first)
  const [kind, setKind] = useState<Kind>('year')
  // Empty: the backend picks the year, the one that has just ended when it is January.
  const [day, setDay] = useState('')
  const [review, setReview] = useState<Review | null>(null)
  const [error, setError] = useState(false)
  const child = children.find(c => c.id === chosen) ?? children[0]
  const who = child?.id

  useEffect(() => {
    if (!who) return
    let live = true
    setError(false)
    setReview(null)
    fetch(`${API}/stats/year-review?who=${encodeURIComponent(who)}&period=${kind}${day && `&date=${day}`}`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(d => { if (live) setReview(d) })
      .catch(() => { if (live) setError(true) })
    return () => { live = false }
  }, [who, kind, day])

  // Any day of the year before or after: both kinds of year contain their first day's anniversary.
  const move = (years: number) => {
    if (review) setDay(`${Number(review.period.start.slice(0, 4)) + years}${review.period.start.slice(4)}`)
  }
  const today = new Date()
  const isLast = !review || review.running || new Date(`${review.period.end}T12:00:00`) >= today

  return (
    <Section icon="📖" title={t('yearReview.title')} help={t('yearReview.help')}>
      <div className="flex flex-col gap-3 mb-4 print:hidden">
        <a href="#family/stats" className="btn btn-glass self-start">‹ {t('yearReview.back')}</a>
        {children.length > 1 && <ChildPicker children={children} value={who ?? ''} onChange={setChosen} />}
        <div className="grid grid-cols-2 gap-2">
          {(['year', 'school_year'] as const).map(k => (
            <button key={k} onClick={() => { setKind(k); setDay('') }} aria-pressed={kind === k}
              className={`btn !px-2 ${kind === k ? 'bg-white text-gray-900' : 'btn-glass'}`}>
              {t(`stats.period.${k}`)}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-white">
          <button onClick={() => move(-1)} disabled={!review} aria-label={t('stats.previousPeriod')} className="btn btn-glass w-12 !px-0 !text-xl">‹</button>
          <span className="flex-1 text-center font-bold text-lg">
            {review && (kind === 'year' ? review.period.start.slice(0, 4) : `${review.period.start.slice(0, 4)}–${review.period.end.slice(0, 4)}`)}
          </span>
          <button onClick={() => move(1)} disabled={isLast} aria-label={t('stats.nextPeriod')} className="btn btn-glass w-12 !px-0 !text-xl">›</button>
        </div>
      </div>
      {error && <p className="text-rose-300 text-sm">{t('stats.error')}</p>}
      {!review && !error && child && <p className="text-white/85 text-sm">{t('stats.loading')}</p>}
      {review && child && (
        <>
          <div className="year-review"><Story review={review} child={child} /></div>
          <button onClick={() => window.print()} className="btn btn-glass w-full mt-4">🖨️ {t('yearReview.print')}</button>
        </>
      )}
      <KioskCard />
    </Section>
  )
}
