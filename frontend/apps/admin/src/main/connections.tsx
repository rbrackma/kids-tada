import { useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary } from '../shared'
import { Section } from '../ui'
import { useT } from '../i18n'

// Admin → Système → Connexions: the kiosk's ⚙️ for a parent. Each account Kids-TaDa is connected to,
// whether it still works, and whose limits it manages. Nothing is repaired here: every card and every
// child leads to the page where that is done, which has the steps.

type State = 'ok' | 'expiring' | 'expired' | 'unreachable' | 'off' | 'not_set' | 'paused' | 'refused'
type Status = { state: State; until?: string | null; children?: string[] | null }
// `home` opens the parent account; a child's id behind `page` opens that child there.
type Connection = { id: string; icon: string; name: string; page?: string; home: string }

// Same endpoints as the kiosk: a state, a date and children's ids, never an account or a key.
const CONNECTIONS: Connection[] = [
  { id: 'familylink', icon: '📱', name: 'Family Link', page: '#family/screen/familylink', home: '#family/screen/familylink/accounts' },
  { id: 'familysafety', icon: '💻', name: 'Family Safety', page: '#family/screen/family-safety', home: '#family/screen/family-safety/accounts' },
  { id: 'steam', icon: '🎮', name: 'Steam', page: '#family/screen/steam', home: '#family/screen/steam/accounts' },
  // Last: it manages nobody's limits, it only gives the kiosk its GIFs.
  { id: 'giphy', icon: '🎞️', name: 'Giphy', home: '#family/gifs' },
]
const HERE = '#system/connections'
const GOOD: State[] = ['ok']
const QUIET: State[] = ['off', 'not_set', 'paused']

export function ConnectionsPage({ children }: { children: ChildSummary[] }) {
  const t = useT()
  const [found, setFound] = useState<Record<string, Status | 'failed'>>({})
  useEffect(() => {
    // Asked each time the page is opened: it stays loaded behind the others.
    let shown = false
    const load = () => {
      const was = shown
      shown = window.location.hash === HERE
      if (!shown || was) return
      for (const { id } of CONNECTIONS) {
        fetch(`${API}/kiosk/${id}/status`)
          .then(r => { if (!r.ok) throw new Error(`${id} ${r.status}`); return r.json() })
          .then((s: Status) => setFound(all => ({ ...all, [id]: s })))
          .catch(() => setFound(all => ({ ...all, [id]: 'failed' })))
      }
    }
    load()
    // A tap on the tile changes the address without an event: looked at a moment later.
    const later = () => { window.setTimeout(load, 0) }
    window.addEventListener('hashchange', load)
    window.addEventListener('popstate', load)
    window.addEventListener('click', later)
    return () => { window.removeEventListener('hashchange', load); window.removeEventListener('popstate', load); window.removeEventListener('click', later) }
  }, [])

  return (
    <Section icon="🔌" title={t('subs.connections')} help={t('connectionsPage.help')}>
      <div className="flex flex-col gap-3">
        {CONNECTIONS.map(c => <ConnectionCard key={c.id} connection={c} status={found[c.id]} children={children} />)}
      </div>
    </Section>
  )
}

function ConnectionCard({ connection, status, children }: { connection: Connection; status: Status | 'failed' | undefined; children: ChildSummary[] }) {
  const t = useT()
  const locale = useLocale()
  const { icon, name, page, home } = connection
  const state = status === 'failed' ? 'unreachable' : status?.state
  const off = state === 'off'
  const known = typeof status === 'object' ? status : null
  const until = known?.until ? new Date(known.until).toLocaleDateString(locale, { day: 'numeric', month: 'long', year: 'numeric' }) : null
  const linked = known?.children ? children.filter(c => known.children?.includes(c.id)) : null
  const tone = !state || QUIET.includes(state) ? 'text-gray-600' : GOOD.includes(state) ? 'text-green-700' : 'text-amber-800'
  return (
    <div className="card !py-2 text-sm">
      <a href={off ? '#system/modules' : home} className="flex items-center gap-3 min-h-[3rem]">
        <span aria-hidden="true" className="text-2xl">{icon}</span>
        <span className="flex-1 min-w-0">
          <span className="block text-base font-bold">{name}</span>
          <span className={`block font-semibold ${tone}`}>
            {!state ? t('common.loading') : <>{GOOD.includes(state) && '✓ '}{tone === 'text-amber-800' && '⚠️ '}{t(`connectionsPage.state.${state}`)}</>}
            {until && state !== 'expired' && ` ${t('steam.until', { date: until })}`}
          </span>
        </span>
        <span aria-hidden="true" className="text-lg text-gray-500">›</span>
      </a>
      {!off && state && !page && state !== 'not_set' && <p className="border-t border-gray-200 mt-2 py-2.5">👧 {t('connectionsPage.everyone')}</p>}
      {!off && page && linked && (
        <div className="border-t border-gray-200 mt-2">
          {linked.length === 0 && <p className="pt-2.5 text-gray-600">{t('connectionsPage.nobody')}</p>}
          <ul className="divide-y divide-gray-100">
            {children.map(c => {
              const on = linked.includes(c)
              return (
                <li key={c.id}>
                  <a href={`${page}/${c.id}`} className="flex items-center gap-2.5 min-h-[2.75rem]">
                    <span aria-hidden="true" className="w-3 h-3 rounded-full shrink-0" style={on ? { background: c.color } : { border: `2px solid ${c.color}` }} />
                    <span className="flex-1 min-w-0 font-semibold">{c.name}</span>
                    <span className={on ? 'text-green-700' : 'text-gray-600'}>{t(on ? 'connectionsPage.managed' : 'connectionsPage.notLinked')}</span>
                    <span aria-hidden="true" className="text-lg text-gray-500">›</span>
                  </a>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}
