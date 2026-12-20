import { Fragment, ReactNode, useCallback, useEffect, useRef, useState } from 'react'

// ─── Country flags for the school providers ─────────────────────────────────────
//
// Each school module belongs to one country: Pronote to France, Schulmanager to Germany. A
// small flag after the name says so. Drawn with CSS, not emoji: Windows shows 🇫🇷 as "FR".

const FLAGS = {
  fr: { name: 'France', stripes: ['#0055A4', '#FFFFFF', '#EF4135'], vertical: true },
  de: { name: 'Allemagne', stripes: ['#000000', '#DD0000', '#FFCE00'], vertical: false },
} as const

export function Flag({ country }: { country: keyof typeof FLAGS }) {
  const flag = FLAGS[country]
  const [a, b, c] = flag.stripes
  // One box with three hard-edged bands: no children, so both flags sit on the line alike.
  const bands = `linear-gradient(${flag.vertical ? 'to right' : 'to bottom'}, ${a} 0 33.34%, ${b} 33.34% 66.67%, ${c} 66.67% 100%)`
  return (
    <span
      role="img" aria-label={flag.name} title={flag.name}
      className="inline-block w-[1.15em] h-[0.8em] align-[-0.08em] ml-[0.3em] rounded-[2px] ring-1 ring-black/15"
      style={{ backgroundImage: bands }}
    />
  )
}

const PROVIDER_COUNTRY: Record<string, keyof typeof FLAGS> = { Pronote: 'fr', Schulmanager: 'de' }

// The text as it is, with a flag right after each school provider's name.
export function WithFlags({ text }: { text: string }) {
  return (
    <>
      {text.split(/(Pronote|Schulmanager)/).map((part, i) => (
        <Fragment key={i}>
          {part}
          {PROVIDER_COUNTRY[part] && <Flag country={PROVIDER_COUNTRY[part]} />}
        </Fragment>
      ))}
    </>
  )
}

// Tabs, and the address bar that remembers which one is open.

export type TabDef<T extends string> = {
  id: T
  label: string
  icon?: string
  // One line under the label (main tabs) or on hover (sub-tabs): what is in there.
  hint?: string
  // A small number, e.g. what is waiting for the parent.
  badge?: number
  // A colour dot for the module's health, when this tab is a module.
  dot?: string
}

export function TabBar<T extends string>({ tabs, active, onChange, size = 'main', label }: {
  tabs: TabDef<T>[]; active: T; onChange: (id: T) => void; size?: 'main' | 'sub'; label: string
}) {
  const main = size === 'main'
  return (
    <div
      role="tablist" aria-label={label}
      className={`flex flex-wrap gap-2 ${main ? 'p-1.5 rounded-2xl bg-black/20' : ''}`}
    >
      {tabs.map(tab => {
        const isActive = tab.id === active
        return (
          <button
            key={tab.id} role="tab" aria-selected={isActive} title={tab.hint}
            onClick={() => onChange(tab.id)}
            className={`flex items-center gap-2 font-semibold transition-colors text-left ${
              main ? 'px-4 py-2.5 rounded-xl text-sm' : 'px-3 py-1.5 rounded-full text-xs'
            } ${
              isActive
                ? 'bg-white text-gray-900 shadow'
                : main ? 'text-white/80 hover:bg-white/15' : 'bg-white/10 text-white/80 hover:bg-white/20'
            }`}
          >
            {tab.dot && (
              <span
                className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
                style={{ background: tab.dot, boxShadow: '0 0 0 1.5px rgba(255,255,255,0.7)' }}
              />
            )}
            {tab.icon && <span>{tab.icon}</span>}
            <span className="flex flex-col leading-tight">
              <span>{tab.label}</span>
              {main && tab.hint && (
                <span className={`text-[11px] font-normal ${isActive ? 'text-gray-500' : 'text-white/60'}`}>
                  <WithFlags text={tab.hint} />
                </span>
              )}
            </span>
            {tab.badge !== undefined && tab.badge > 0 && (
              <span className="px-1.5 rounded-full bg-amber-400 text-amber-950 text-[11px] font-bold">
                {tab.badge}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}

// `#devoirs` or `#principal/gifs`. In the address bar so a refresh, or a link a parent sends to
// the other parent, lands on the same tab. An unknown value falls back to the first tab.
export function useHashRoute<T extends string, S extends string>(
  tabs: readonly T[], subs: readonly S[],
): { tab: T; sub: S; go: (tab: T, sub?: S) => void } {
  const read = useCallback((): { tab: T; sub: S } => {
    const [rawTab = '', rawSub = ''] = window.location.hash.replace(/^#\/?/, '').split('/')
    return {
      tab: (tabs as readonly string[]).includes(rawTab) ? (rawTab as T) : tabs[0],
      sub: (subs as readonly string[]).includes(rawSub) ? (rawSub as S) : subs[0],
    }
  }, [tabs, subs])

  const [route, setRoute] = useState(read)

  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [read])

  const go = useCallback((tab: T, sub?: S) => {
    const next = sub !== undefined && tab === tabs[0] ? `#${tab}/${sub}` : `#${tab}`
    // replaceState, not `location.hash =`: switching tab is not a page the Back button should visit.
    window.history.replaceState(null, '', next)
    setRoute(read())
  }, [read, tabs])

  return { ...route, go }
}

// ─── History lists (ADR-0053) ───────────────────────────────────────────────────
//
// A list that grows with time shows today's items on the page and folds the rest here:
// closed by default, the 10 most recent on opening, then 100 more per tap. It asks the
// backend for one more than it shows, to know whether there is more.

const FIRST_PAGE = 10
const NEXT_PAGE = 100

export function HistoryList<T>({ fetchPage, getId, renderItem, reloadKey, label = '🕘 Historique' }: {
  // Newest first, ids below `beforeId` when given, at most `limit`. `last` is the last item
  // shown, for lists whose cursor is not a number id (homework: its time and string id).
  fetchPage: (beforeId: number | null, limit: number, last: T | null) => Promise<T[]>
  getId: (item: T) => number | string
  renderItem: (item: T) => ReactNode
  // Change it after an edit on the page: the history reloads from the top.
  reloadKey?: unknown
  label?: string
}) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<T[] | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const fetchRef = useRef(fetchPage)
  fetchRef.current = fetchPage

  const getIdRef = useRef(getId)
  getIdRef.current = getId

  const load = useCallback(async (last: T | null, size: number, append: boolean) => {
    setLoading(true)
    setFailed(false)
    try {
      const id = last === null ? null : getIdRef.current(last)
      const page = await fetchRef.current(typeof id === 'number' ? id : null, size + 1, last)
      setHasMore(page.length > size)
      const shown = page.slice(0, size)
      setItems(prev => (append && prev ? [...prev, ...shown] : shown))
    } catch {
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }, [])

  // Something changed on the page: forget what was loaded; reload now if it's open.
  useEffect(() => {
    setItems(null)
    if (open) load(null, FIRST_PAGE, false)
  }, [reloadKey])

  const toggle = () => {
    const next = !open
    setOpen(next)
    if (next && items === null) load(null, FIRST_PAGE, false)
  }

  return (
    <div className="mt-3">
      <button
        onClick={toggle}
        className="text-sm text-white/80 hover:text-white flex items-center gap-1"
        aria-expanded={open}
      >
        <span className="inline-block w-3">{open ? '▾' : '▸'}</span> {label}
        {items !== null && <span className="ml-1 text-white/50">({items.length}{hasMore ? '+' : ''})</span>}
      </button>
      {open && (
        <div className="flex flex-col gap-2 mt-2">
          {items?.map(item => <div key={getId(item)}>{renderItem(item)}</div>)}
          {items !== null && items.length === 0 && !loading && (
            <p className="text-xs text-white/50">Rien d'autre.</p>
          )}
          {failed && <p className="text-xs text-red-300">L'historique n'a pas pu être chargé — réessaie.</p>}
          {loading && <p className="text-xs text-white/50">Chargement…</p>}
          {hasMore && !loading && items && items.length > 0 && (
            <button
              onClick={() => load(items[items.length - 1], NEXT_PAGE, true)}
              className="self-start text-sm px-3 py-1 rounded-lg bg-white/15 text-white hover:bg-white/25"
            >
              Afficher {NEXT_PAGE} de plus
            </button>
          )}
        </div>
      )}
    </div>
  )
}
