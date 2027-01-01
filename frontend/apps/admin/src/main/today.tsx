import { ReactNode } from 'react'
import { ChildSummary, useRewardUnitIcon } from '../shared'
import { Section } from '../ui'
import { useT } from '../i18n'
import { TodaySummary } from './coins'
import { Countdown, isRunning } from './heroes'
import type { Task } from './tasks'
import type { FamilySub } from './MainModule'

// « Aujourd'hui », the page Admin opens on (ADR-0067): what a parent comes for. First whatever
// waits for them, with the button that settles it (at the bottom when nothing does); then each
// child's day at a glance; then the four things a parent does most, one tap away.

export function TodayPage({ children, tasks, countdowns, gifsPending, giphy, onGiphyLater, waitingCount, loaded, toGrant, leftovers, banner, onOpen }: {
  children: ChildSummary[]
  tasks: Task[]
  countdowns: Countdown[]
  gifsPending: number
  // Nobody has connected Giphy yet, or its key stopped working. Null: nothing to say.
  giphy: 'offer' | 'broken' | null
  onGiphyLater: () => void
  waitingCount: number // the same number as on the tab, so that one explains the other
  // Coins and tasks have been read: before that, « no task » and « 0 » would be wrong.
  loaded: boolean
  // The screen time to grant, with its own buttons (screen_time.tsx). Null: nothing to grant.
  toGrant: ReactNode | null
  // The sign-ins that switched-off modules left behind (ADR-0089). Null: none to decide on.
  leftovers: ReactNode | null
  // The warning about badly named Google Tasks lists.
  banner: ReactNode
  onOpen: (sub: FamilySub) => void
}) {
  const t = useT()
  const icon = useRewardUnitIcon()
  const running = countdowns.filter(isRunning)
  const pooled = children.filter(c => c.coinPool)
  const nothing = waitingCount === 0

  const quick: { sub: FamilySub; icon: string; label: string }[] = [
    { sub: 'incentives', icon: '🎁', label: t('today.quick.spend') },
    { sub: 'heroes', icon: '🦸', label: t('today.quick.hero') },
    { sub: 'coins', icon, label: t('today.quick.coins') },
    { sub: 'lists', icon: '📋', label: t('today.quick.lists') },
  ]

  // Usually empty: then it closes the page instead of opening it.
  const waiting = (
    <Section icon="🔔" title={t('today.waiting')} count={waitingCount}>
      {nothing && <p className="card text-sm">✓ {t('today.nothing')}</p>}
      <div className="flex flex-col gap-2">
        {toGrant}
        {running.map(c => (
          <OpenRow key={c.id} icon={c.mode === 'listen' ? '👂' : '✋'} action={t('today.look')} onClick={() => onOpen('heroes')}>
            <span className="font-bold">{c.pool ? t('common.familyPot') : children.find(x => x.id === c.childId)?.name}</span>
            {' · '}{c.mode === 'listen' ? t('superHeroes.listen') : c.label}
            <span className="block text-xs text-gray-600">{t('superHeroes.status.running')}</span>
          </OpenRow>
        ))}
        {leftovers}
        {gifsPending > 0 && (
          <OpenRow icon="🎞️" action={t('today.look')} onClick={() => { window.location.hash = '#family/gifs/gifs.pending' }}>{t('today.gifs', { count: gifsPending })}</OpenRow>
        )}
        {giphy && (
          <OpenRow icon="🎞️" action={t('today.connect')} onClick={() => { window.location.hash = '#family/gifs/gifs.connect' }}>
            <span className="font-bold">{t(giphy === 'offer' ? 'today.giphyOffer' : 'today.giphyBroken')}</span>
            <span className="block text-xs font-normal text-gray-600">{t(giphy === 'offer' ? 'today.giphyOfferText' : 'today.giphyBrokenText')}</span>
          </OpenRow>
        )}
        {giphy === 'offer' && (
          <button type="button" onClick={onGiphyLater} className="self-end min-h-[2.75rem] px-2 text-sm text-white/85 underline">{t('today.giphyLater')}</button>
        )}
      </div>
    </Section>
  )

  return (
    <>
      {banner}

      {!nothing && waiting}

      <Section icon="👧" title={t('today.children')}>
        <div className="flex flex-col gap-2">
          {children.map(child => {
            const mine = tasks.filter(task => task.childId === child.id)
            const done = mine.filter(task => task.completed).length
            return (
              <button
                key={child.id} onClick={() => { window.location.hash = `#family/tasks/${child.id}` }}
                className="card w-full text-left flex flex-col gap-2 border-l-[6px]" style={{ borderColor: child.color }}
              >
                <span className="flex items-baseline gap-2">
                  <span className="flex-1 text-lg font-bold">{child.name}</span>
                  {!child.coinPool && <span className="text-lg font-bold">{icon} {loaded ? child.coins : '…'}</span>}
                </span>
                <span className="flex items-center gap-3 text-sm">
                  <span className="flex-1 h-2.5 rounded-full bg-gray-200 overflow-hidden" aria-hidden="true">
                    <span className="block h-full rounded-full bg-green-600" style={{ width: `${mine.length ? (done / mine.length) * 100 : 0}%` }} />
                  </span>
                  <span>{mine.length ? t('today.tasksDone', { done, total: mine.length }) : t(loaded ? 'today.noTask' : 'common.loading')}</span>
                </span>
                {loaded && !child.coinPool && (
                  <span className="text-xs text-gray-600">
                    <TodaySummary gained={child.coinsGainedToday} lost={child.coinsLostToday} /> {icon} {t('common.today')}
                  </span>
                )}
              </button>
            )
          })}
          {pooled.length > 0 && (
            <button onClick={() => onOpen('coins')} className="card w-full text-left border-l-[6px]" style={{ borderColor: '#a855f7' }}>
              <span className="flex items-baseline gap-2">
                <span className="flex-1 text-base font-bold">{t('common.familyPot')}</span>
                <span className="text-lg font-bold">{icon} {loaded ? pooled[0].coins : '…'}</span>
              </span>
              <span className="text-xs text-gray-600">
                {pooled.map(c => c.name).join(', ')}{loaded && <> · <TodaySummary gained={pooled[0].coinsGainedToday} lost={pooled[0].coinsLostToday} /> {icon} {t('common.today')}</>}
              </span>
            </button>
          )}
        </div>
      </Section>

      <Section icon="⚡" title={t('today.quickTitle')}>
        <div className="grid grid-cols-2 gap-2">
          {quick.map(q => (
            <button
              key={q.sub} onClick={() => onOpen(q.sub)}
              className="min-h-[4.5rem] rounded-2xl bg-white/10 ring-1 ring-white/15 hover:bg-white/20 px-3 py-2 flex items-center gap-2.5 text-left text-sm font-semibold text-white"
            >
              <span aria-hidden="true" className="text-2xl">{q.icon}</span>{q.label}
            </button>
          ))}
        </div>
      </Section>

      {nothing && waiting}
    </>
  )
}

// In the yellow of the number on the tab, with a button to read: the whole row is the button.
function OpenRow({ icon, action, onClick, children }: { icon: string; action: string; onClick: () => void; children: ReactNode }) {
  return (
    <button onClick={onClick} className="card w-full flex items-center gap-3 text-left text-sm font-semibold ring-2 ring-amber-400 hover:bg-amber-50">
      <span aria-hidden="true" className="text-2xl">{icon}</span>
      <span className="flex-1 min-w-0">{children}</span>
      <span className="shrink-0 rounded-xl bg-amber-400 text-amber-950 px-3 py-2 font-bold">{action} ›</span>
    </button>
  )
}
