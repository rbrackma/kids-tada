import { type ReactNode, useEffect, useRef, useState } from 'react'
import { ChildSummary } from '../shared'
import { Chevron, ChildPicker } from '../ui'
import { useT } from '../i18n'

// Famille → Écrans (ADR-0082): today first, then a page per system, in alphabetical order. Each page
// has an address, `#family/screen/steam`, which the repairs and the children's page lead to.

const HOME = 'family/screen'
const TODAY = 'today'

export type SystemPage = { id: string; name: string; icon: string; on: boolean; node: ReactNode }

function addressPart(index: number): string | undefined {
  const hash = window.location.hash.replace(/^#\/?/, '')
  return hash === HOME || hash.startsWith(`${HOME}/`) ? hash.split('/')[index] : undefined
}

export function ScreensPage({ today, systems }: { today: ReactNode; systems: SystemPage[] }) {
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
  const here = systems.some(s => s.id === asked) ? asked! : TODAY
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
          {shown.map(s => button(s.id, s.icon, s.name))}
        </nav>
      )}
      <div className={here === TODAY ? '' : 'hidden'}>{today}</div>
      {systems.filter(s => opened.current.has(s.id)).map(s => (
        <div key={s.id} className={here === s.id ? '' : 'hidden'}>{s.node}</div>
      ))}
    </>
  )
}

// One child at a time, the same one on every system's page. The others stay loaded, only hidden.
let lastChild = ''
export function ByChild({ children, render }: { children: ChildSummary[]; render: (child: ChildSummary) => ReactNode }) {
  const [, moved] = useState(0)
  if (children.length === 0) return null
  const who = children.find(c => c.id === lastChild)?.id ?? children[0].id
  return (
    <>
      {children.length > 1 && (
        <div className="mb-3"><ChildPicker children={children} value={who} onChange={id => { lastChild = id; moved(n => n + 1) }} /></div>
      )}
      {children.map(c => <div key={c.id} className={c.id === who ? '' : 'hidden'}>{render(c)}</div>)}
    </>
  )
}

// The sign-in, whose account is whose, and who decides: set once, so folded at the end of the page.
// When something is missing there it opens by itself, and without a sign-in it comes first.
export function Connection({ summary, attention, first, children }: {
  summary: ReactNode; attention: boolean; first: boolean; children: ReactNode
}) {
  const t = useT()
  const [choice, setChoice] = useState<boolean | null>(null)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const read = () => {
      if (addressPart(3) !== 'accounts' || !box.current?.offsetParent) return
      setChoice(true)
      box.current.scrollIntoView({ block: 'start' })
    }
    // After the page has shown it: hidden, it can't be brought into view.
    const later = () => { window.setTimeout(read, 150) }
    later()
    window.addEventListener('hashchange', later)
    return () => window.removeEventListener('hashchange', later)
  }, [])
  const open = choice ?? attention
  return (
    <div ref={box} className={`scroll-mt-20 mb-3 rounded-2xl bg-white/[0.07] ring-1 ring-white/15 px-3 py-1 ${first ? 'order-first' : ''}`}>
      <button type="button" onClick={() => setChoice(!open)} aria-expanded={open} className="w-full min-h-[3rem] flex items-center gap-2.5 text-left text-white">
        <Chevron open={open} />
        <span className="flex-1 min-w-0">
          <span className="block font-bold">{t('screens.connection')}</span>
          <span className="block text-sm">{summary}</span>
        </span>
      </button>
      {/* Used: it stays open, even once nothing is missing any more. */}
      {open && <div className="pt-1 pb-3" onClickCapture={() => setChoice(true)}>{children}</div>}
    </div>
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

// What the closed « Connexion et comptes » says once the sign-in works: who still has no account.
export function LinkedSummary({ children, linked, connected }: { children: ChildSummary[]; linked: ChildSummary[]; connected: string }) {
  const t = useT()
  const missing = children.filter(c => !linked.includes(c)).map(c => c.name)
  return missing.length > 0
    ? <span className="text-amber-300">🔗 {missing.join(', ')} — {t('children.account.unlinked')}</span>
    : <span className="text-green-300">✓ {connected}</span>
}
