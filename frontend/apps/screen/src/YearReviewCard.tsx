import { useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { useT } from './i18n'

// The child's own year (ADR-0064): one line in their column from Christmas to early January, when
// a parent switched it on in Admin. Tapping it opens the story over this column only, so two
// children can each read theirs. Only what went well, and nothing about a brother or sister.
//
// Data: GET /kiosk/children/{id}/year-review. Fetched live, never put in the kiosk's offline
// cache (kiosk-cache-safe-changes): with no network there is simply no card.

type Card = {
  year: number
  coins: { earned: number; best_month: { start: string; earned: number } | null }
  rewards: { date: string; title: string; coins: number; shared: boolean }[]
  bonuses: { count: number; coins: number; messages: { date: string; coins: number; message: string }[] }
}

const REFRESH_MS = 5 * 60_000

export function YearReviewCard({ api, childId, name, accent, icon }: {
  api: string; childId: string; name: string; accent: string; icon: string
}) {
  const t = useT()
  const locale = useLocale()
  const [card, setCard] = useState<Card | null>(null)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const load = () => {
      fetch(`${api}/kiosk/children/${childId}/year-review`)
        .then(r => (r.ok ? r.json() : { card: null }))
        .then(d => {
          setCard(d.card ?? null)
          if (!d.card) setOpen(false)
        })
        .catch(() => {})
    }
    load()
    const id = setInterval(load, REFRESH_MS)
    return () => clearInterval(id)
  }, [api, childId])

  if (!card) return null
  const date = (iso: string, options: Intl.DateTimeFormatOptions) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale, options)
  const short = (iso: string) => date(iso, { day: 'numeric', month: 'short' })
  const { coins, rewards, bonuses } = card

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="shrink-0 min-h-[48px] flex items-center gap-2 px-3 py-2 rounded-2xl bg-amber-100 text-amber-950 text-left text-lg font-bold active:scale-95"
      >
        <span aria-hidden="true">📖</span>
        <span className="flex-1 min-w-0">{t('yearReview.button', { year: card.year })}</span>
        <span aria-hidden="true">▸</span>
      </button>
      {open && (
        <div role="dialog" aria-label={t('yearReview.button', { year: card.year })}
          className="absolute inset-0 z-40 p-3 bg-black/70 flex flex-col" onClick={() => setOpen(false)}>
          <div className="max-h-full overflow-y-auto rounded-3xl bg-white text-gray-800 border-t-8 p-4 flex flex-col gap-4"
            style={{ borderColor: accent }} onClick={e => e.stopPropagation()}>
            <div className="flex items-start gap-2">
              <div className="flex-1 min-w-0">
                <div className="text-2xl font-extrabold break-words">{t('yearReview.heading', { name })}</div>
                <div className="text-lg text-gray-600">{t('yearReview.button', { year: card.year })}</div>
              </div>
              <button onClick={() => setOpen(false)} aria-label={t('yearReview.close')}
                className="w-12 h-12 shrink-0 rounded-full bg-gray-100 text-2xl leading-none text-gray-600 active:scale-95">✕</button>
            </div>

            {coins.earned > 0 && (
              <section className="flex flex-col gap-1">
                <h3 className="text-xl font-bold">{t('yearReview.coins', { count: coins.earned, icon })}</h3>
                {coins.best_month && (
                  <p className="text-lg">{t('yearReview.bestMonth', { month: date(coins.best_month.start, { month: 'long' }), coins: coins.best_month.earned, icon })}</p>
                )}
              </section>
            )}

            {bonuses.count > 0 && (
              <section className="flex flex-col gap-1">
                <h3 className="text-xl font-bold">💌 {t('yearReview.bonuses', { count: bonuses.count, coins: bonuses.coins, icon })}</h3>
                <ul className="flex flex-col gap-1 text-base">
                  {bonuses.messages.map((m, i) => (
                    <li key={i}><span className="text-gray-500">{short(m.date)}</span> <span className="italic">{t('yearReview.quoted', { message: m.message })}</span></li>
                  ))}
                </ul>
              </section>
            )}

            {rewards.length > 0 && (
              <section className="flex flex-col gap-1">
                <h3 className="text-xl font-bold">🎁 {t('yearReview.rewards', { count: rewards.length })}</h3>
                <ul className="flex flex-col gap-1 text-base">
                  {rewards.map((r, i) => (
                    <li key={i}>
                      <span className="text-gray-500">{short(r.date)}</span> {r.title}
                      {r.shared && <span className="text-gray-500"> · {t('yearReview.pot')}</span>}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </div>
      )}
    </>
  )
}
