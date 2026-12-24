import { type ReactNode, useEffect, useRef, useState } from 'react'
import { useT } from '../i18n'

// Famille → Écrans (ADR-0082): today first, then a page per system, in alphabetical order. Each page
// has an address, `#family/screen/steam`, which the repairs and the children's page lead to.

const HOME = 'family/screen'
const TODAY = 'today'
const STATS = 'stats' // Écran stats (ADR-0088)

export type SystemPage = { id: string; name: string; icon: string; on: boolean; node: ReactNode }

export function addressPart(index: number): string | undefined {
  const hash = window.location.hash.replace(/^#\/?/, '')
  return hash === HOME || hash.startsWith(`${HOME}/`) ? hash.split('/')[index] : undefined
}

// A choice on the page, kept in its address: going back leaves the page, and reloading keeps the choice.
export function setAddressPart(index: number, value: string) {
  const parts = window.location.hash.replace(/^#\/?/, '').split('/').slice(0, index)
  if (parts.length === index) window.history.replaceState(null, '', `#${[...parts, value].join('/')}`)
}

export function ScreensPage({ today, stats, systems }: { today: ReactNode; stats: ReactNode; systems: SystemPage[] }) {
  const t = useT()
  const [, moved] = useState(0)
  useEffect(() => {
    const read = () => moved(n => n + 1)
    window.addEventListener('hashchange', read)
    window.addEventListener('popstate', read)
    return () => { window.removeEventListener('hashchange', read); window.removeEventListener('popstate', read) }
  }, [])

  // Read each time: a tap on the « Écrans » tile changes the address without an event.
  const asked = addressPart(2)
  const here = asked === STATS || systems.some(s => s.id === asked) ? asked! : TODAY
  // Loaded when first opened, as each one asks its service; then kept, with a change not saved yet.
  const opened = useRef(new Set<string>())
  opened.current.add(here)

  // A system that isn't set up has no button, unless a link led to it.
  const shown = systems.filter(s => s.on || s.id === here)
  const button = (id: string, icon: string, name: string) => (
    <button
      key={id} type="button" aria-current={here === id ? 'page' : undefined}
      onClick={() => { window.location.hash = id === TODAY ? HOME : `${HOME}/${id}` }}
      className={`btn flex-1 min-w-[9rem] ${here === id ? 'bg-white text-gray-900' : 'btn-glass'}`}
    >
      <span aria-hidden="true">{icon}</span> {name}
    </button>
  )
  return (
    <>
      {shown.length > 0 && (
        <nav aria-label={t('subs.screen')} className="mb-5 flex flex-wrap gap-2">
          {button(TODAY, '📅', t('tabs.today'))}
          {button(STATS, '📊', t('usage.title'))}
          {shown.map(s => button(s.id, s.icon, s.name))}
        </nav>
      )}
      <div className={here === TODAY ? '' : 'hidden'}>{today}</div>
      {here === STATS && stats}
      {systems.filter(s => opened.current.has(s.id)).map(s => (
        <div key={s.id} className={here === s.id ? '' : 'hidden'}>{s.node}</div>
      ))}
    </>
  )
}

export function NotSetUp({ name }: { name: string }) {
  const t = useT()
  return (
    <div className="card flex flex-col gap-3 text-sm">
      <p>{t('screens.off', { name })}</p>
      <a href="#system/modules" className="btn btn-main">{t('screens.setUp')} ›</a>
    </div>
  )
}
