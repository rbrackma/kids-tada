import { Fragment, ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { useT } from './i18n'

// ─── Country flags for the school providers ─────────────────────────────────────
//
// Each school module belongs to one country: Pronote to France, Schulmanager to Germany. A
// small flag after the name says so. Drawn with CSS, not emoji: Windows shows 🇫🇷 as "FR".

const FLAGS = {
  fr: { stripes: ['#0055A4', '#FFFFFF', '#EF4135'], vertical: true },
  de: { stripes: ['#000000', '#DD0000', '#FFCE00'], vertical: false },
} as const

export function Flag({ country }: { country: keyof typeof FLAGS }) {
  const t = useT()
  const flag = FLAGS[country]
  const name = t(`common.flags.${country}`)
  const [a, b, c] = flag.stripes
  // One box with three hard-edged bands: no children, so both flags sit on the line alike.
  const bands = `linear-gradient(${flag.vertical ? 'to right' : 'to bottom'}, ${a} 0 33.34%, ${b} 33.34% 66.67%, ${c} 66.67% 100%)`
  return (
    <span
      role="img" aria-label={name} title={name}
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

// ─── Translated sentences with something inside ─────────────────────────────────
//
// `<Rich text={t('x.help')} nodes={{ link: <a …/> }} />`: the text keeps its `{link}` where that
// language wants it, and the node takes its place. Never glue a sentence together from pieces.

export function Rich({ text, nodes }: { text: string; nodes: Record<string, ReactNode> }) {
  return (
    <>
      {text.split(/(\{\w+\})/).map((part, i) => {
        const name = /^\{(\w+)\}$/.exec(part)?.[1]
        return <Fragment key={i}>{name !== undefined && name in nodes ? nodes[name] : part}</Fragment>
      })}
    </>
  )
}

// ─── Navigation (ADR-0065) ──────────────────────────────────────────────────────
//
// Four main tabs, each with its own colour (theme.ts) and its sub-tabs. On a desktop the main
// tabs sit under the header; on a phone they are a bar at the bottom of the screen, under the
// thumb, like the phone's own apps. Sub-tabs are one scrolling row with an underline.

export type TabDef<T extends string> = {
  id: T
  label: string
  icon?: string
  // What is in there: under the label (desktop main tabs) or on hover.
  hint?: string
  // A small number, e.g. what is waiting for the parent.
  badge?: number
  // A colour dot for the module's health, when this tab is a module.
  dot?: string
  // The tab's own colour, "R G B" (main tabs).
  accent?: string
  // Its module isn't switched on: greyed out, but still there to open and read how to.
  inactive?: boolean
}

// Greyed out: no colour, and faded. Still readable, still a button.
const INACTIVE = 'grayscale opacity-60'

function Badge({ value }: { value?: number }) {
  if (value === undefined || value <= 0) return null
  return (
    <span className="px-1.5 min-w-[1.25rem] text-center rounded-full bg-amber-400 text-amber-950 text-[11px] font-bold leading-[1.25rem]">
      {value}
    </span>
  )
}

function HealthDot({ colour }: { colour?: string }) {
  if (!colour) return null
  return (
    <span
      className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
      style={{ background: colour, boxShadow: '0 0 0 1.5px rgba(255,255,255,0.8)' }}
    />
  )
}

export function MainNav<T extends string>({ tabs, active, onChange, label }: {
  tabs: TabDef<T>[]; active: T; onChange: (id: T) => void; label: string
}) {
  return (
    <>
      {/* Desktop and tablet: a row of large tabs, each wearing its colour. */}
      <nav aria-label={label} className="hidden md:block">
        <div role="tablist" aria-label={label} className="grid grid-cols-4 gap-2 p-1.5 rounded-3xl bg-black/25 ring-1 ring-white/10">
          {tabs.map(tab => {
            const isActive = tab.id === active
            return (
              <button
                key={tab.id} role="tab" aria-selected={isActive}
                onClick={() => onChange(tab.id)}
                className={`relative flex items-center gap-3 px-3 py-2.5 rounded-2xl text-left transition-all active:scale-[0.97] ${
                  isActive ? 'bg-white text-gray-900 shadow-lg' : 'text-white/85 hover:bg-white/10'
                } ${tab.inactive ? INACTIVE : ''}`}
              >
                <span
                  className="grid place-items-center w-10 h-10 rounded-xl text-xl shrink-0"
                  style={{ background: `rgb(${tab.accent} / ${isActive ? 1 : 0.22})` }}
                >
                  {tab.icon}
                </span>
                <span className="flex flex-col min-w-0 leading-tight">
                  <span className="flex items-center gap-1.5 font-bold text-[15px]">
                    {tab.label} <HealthDot colour={tab.dot} /> <Badge value={tab.badge} />
                  </span>
                  {tab.hint && (
                    <span className={`text-[11px] truncate ${isActive ? 'text-gray-500' : 'text-white/55'}`}>
                      <WithFlags text={tab.hint} />
                    </span>
                  )}
                </span>
                {isActive && (
                  <span className="absolute left-4 right-4 -bottom-1.5 h-1 rounded-full" style={{ background: `rgb(${tab.accent})` }} />
                )}
              </button>
            )
          })}
        </div>
      </nav>

      {/* Phone: a bottom bar, always in reach. */}
      <nav
        aria-label={label}
        className="md:hidden fixed inset-x-0 bottom-0 z-40 bg-[#0d1424]/95 backdrop-blur border-t border-white/10"
        style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
      >
        <div role="tablist" aria-label={label} className="grid grid-cols-4">
          {tabs.map(tab => {
            const isActive = tab.id === active
            return (
              <button
                key={tab.id} role="tab" aria-selected={isActive}
                onClick={() => onChange(tab.id)}
                className={`relative flex flex-col items-center gap-0.5 pt-2 pb-1.5 text-[11px] font-semibold transition-colors ${
                  isActive ? 'text-white' : 'text-white/55'
                } ${tab.inactive ? INACTIVE : ''}`}
              >
                {isActive && (
                  <span className="absolute top-0 left-3 right-3 h-1 rounded-b-full" style={{ background: `rgb(${tab.accent})` }} />
                )}
                <span
                  className="relative grid place-items-center w-11 h-8 rounded-full text-lg transition-colors"
                  style={{ background: isActive ? `rgb(${tab.accent} / 0.35)` : 'transparent' }}
                >
                  {tab.icon}
                  {tab.dot && <span className="absolute top-0 right-1"><HealthDot colour={tab.dot} /></span>}
                  {tab.badge !== undefined && tab.badge > 0 && (
                    <span className="absolute -top-1 -right-1"><Badge value={tab.badge} /></span>
                  )}
                </span>
                <span className="truncate max-w-full px-0.5">{tab.label}</span>
              </button>
            )
          })}
        </div>
      </nav>
    </>
  )
}

export function SubNav<T extends string>({ tabs, active, onChange, label }: {
  tabs: TabDef<T>[]; active: T; onChange: (id: T) => void; label: string
}) {
  // One sub-section only: nothing to choose, no bar.
  if (tabs.length < 2) return null
  return (
    <div
      role="tablist" aria-label={label}
      className="flex gap-1 overflow-x-auto -mx-4 px-4 md:mx-0 md:px-0 border-b border-white/15 [scrollbar-width:none]"
    >
      {tabs.map(tab => {
        const isActive = tab.id === active
        return (
          <button
            key={tab.id} role="tab" aria-selected={isActive} title={tab.hint} aria-label={tab.label}
            onClick={() => onChange(tab.id)}
            className={`relative shrink-0 flex items-center gap-1.5 px-3 pt-2 pb-2.5 text-sm font-semibold whitespace-nowrap transition-colors rounded-t-lg ${
              isActive ? 'text-white bg-[rgb(var(--accent)/0.16)]' : 'text-white/60 hover:text-white hover:bg-white/5'
            } ${tab.inactive ? INACTIVE : ''}`}
          >
            {tab.icon && <span aria-hidden="true">{tab.icon}</span>}
            {tab.label}
            <Badge value={tab.badge} />
            {isActive && <span className="absolute left-2 right-2 bottom-0 h-[3px] rounded-full bg-[rgb(var(--accent))]" />}
          </button>
        )
      })}
    </div>
  )
}

// `#homework/grades`, in the address bar so a refresh, or a link one parent sends the other, lands
// on the same place. Each main tab remembers its last sub-tab while the page is open. `legacy`
// turns an address from before ADR-0065 (`#principal/gifs`) into today's.
export function useNavRoute<T extends string, S extends string>(
  nav: Record<T, readonly S[]>,
  legacy?: (tab: string, sub: string) => { tab: T; sub?: S } | null,
): { tab: T; sub: S; go: (tab: T, sub?: S) => void } {
  const tabs = Object.keys(nav) as T[]

  const read = useCallback((): { tab: T; sub: S } => {
    const [rawTab = '', rawSub = ''] = window.location.hash.replace(/^#\/?/, '').split('/')
    let tab = rawTab as T
    let sub = rawSub as S | undefined
    if (!(tabs as string[]).includes(rawTab)) {
      const moved = legacy?.(rawTab, rawSub)
      tab = moved?.tab ?? tabs[0]
      sub = moved?.sub
    }
    const subs = nav[tab]
    return { tab, sub: sub && subs.includes(sub) ? sub : subs[0] }
  }, [nav, legacy])

  const [route, setRoute] = useState(read)
  const lastSub = useRef<Partial<Record<T, S>>>({})
  lastSub.current[route.tab] = route.sub

  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    // An old address is rewritten once, so the bar shows where the page really is.
    const now = read()
    if (window.location.hash && window.location.hash !== `#${now.tab}/${now.sub}`) {
      window.history.replaceState(null, '', `#${now.tab}/${now.sub}`)
    }
    return () => window.removeEventListener('hashchange', onChange)
  }, [read])

  const go = useCallback((tab: T, sub?: S) => {
    const next = sub ?? lastSub.current[tab] ?? nav[tab][0]
    // replaceState, not `location.hash =`: switching tab is not a page the Back button should visit.
    window.history.replaceState(null, '', `#${tab}/${next}`)
    setRoute(read())
    window.scrollTo({ top: 0 })
  }, [read, nav])

  return { ...route, go }
}

// ─── Folds ──────────────────────────────────────────────────────────────────────

// Drawn, not the ▶ character: Windows shows that one as a blue emoji box.
export function Chevron({ open }: { open: boolean }) {
  return (
    <span aria-hidden="true" className="grid place-items-center w-6 h-6 rounded-full bg-[rgb(var(--accent)/0.3)] shrink-0">
      <svg viewBox="0 0 12 12" className={`w-3 h-3 transition-transform ${open ? 'rotate-90' : ''}`}>
        <path d="M4 2.5 7.5 6 4 9.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  )
}
//
// A titled block that opens and closes, the same everywhere: optional modules, a long list's
// tail. Closed by default unless `defaultOpen`.

export function Fold({ title, aside, defaultOpen = false, children }: {
  title: ReactNode; aside?: ReactNode; defaultOpen?: boolean; children: ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="rounded-2xl bg-white/[0.06] ring-1 ring-white/10">
      <button
        onClick={() => setOpen(o => !o)} aria-expanded={open}
        className="w-full flex items-center gap-2 px-4 py-3 text-left text-sm font-semibold text-white hover:bg-white/5 rounded-2xl"
      >
<Chevron open={open} />
        <span className="flex-1">{title}</span>
        {aside}
      </button>
      {open && <div className="px-3 pb-3 md:px-4 md:pb-4">{children}</div>}
    </div>
  )
}

// A list already on the page that can be long (today's files, the latest scans): the first
// `visible` items, then one control to show the rest and fold them back.
export function FoldedList<T>({ items, visible = 5, render, as: Wrapper = 'div' }: {
  items: T[]; visible?: number; render: (item: T) => ReactNode
  // 'li' inside a <ul>, so the control stays valid markup.
  as?: 'li' | 'div'
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const hidden = items.length - visible
  return (
    <>
      {(open || hidden <= 0 ? items : items.slice(0, visible)).map(render)}
      {hidden > 0 && (
        <Wrapper className="list-none pt-2">
          <button
            onClick={() => setOpen(o => !o)} aria-expanded={open}
            className="w-full text-sm font-semibold py-2 rounded-xl bg-gray-100 text-gray-700 hover:bg-gray-200 active:scale-[0.99]"
          >
            {open ? `▴ ${t('fold.less')}` : `▾ ${t('fold.more', { count: hidden })}`}
          </button>
        </Wrapper>
      )}
    </>
  )
}

// ─── History lists (ADR-0053) ───────────────────────────────────────────────────
//
// A list that grows with time shows today's items on the page and folds the rest here:
// closed by default, the 10 most recent on opening, then 100 more per tap. It asks the
// backend for one more than it shows, to know whether there is more.

const FIRST_PAGE = 10
const NEXT_PAGE = 100

export function HistoryList<T>({ fetchPage, getId, renderItem, reloadKey, label }: {
  // Newest first, ids below `beforeId` when given, at most `limit`. `last` is the last item
  // shown, for lists whose cursor is not a number id (homework: its time and string id).
  fetchPage: (beforeId: number | null, limit: number, last: T | null) => Promise<T[]>
  getId: (item: T) => number | string
  renderItem: (item: T) => ReactNode
  // Change it after an edit on the page: the history reloads from the top.
  reloadKey?: unknown
  // Defaults to « 🕘 Historique ».
  label?: string
}) {
  const t = useT()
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
        className="text-sm font-semibold text-white/85 hover:text-white flex items-center gap-2"
        aria-expanded={open}
      >
<Chevron open={open} />
        {label ?? `🕘 ${t('history.title')}`}
        {items !== null && <span className="ml-1 text-white/50">({items.length}{hasMore ? '+' : ''})</span>}
      </button>
      {open && (
        <div className="flex flex-col gap-2 mt-2">
          {items?.map(item => <div key={getId(item)}>{renderItem(item)}</div>)}
          {items !== null && items.length === 0 && !loading && (
            <p className="text-xs text-white/50">{t('history.empty')}</p>
          )}
          {failed && <p className="text-xs text-red-300">{t('history.failed')}</p>}
          {loading && <p className="text-xs text-white/50">{t('common.loading')}</p>}
          {hasMore && !loading && items && items.length > 0 && (
            <button
              onClick={() => load(items[items.length - 1], NEXT_PAGE, true)}
              className="self-start text-sm px-3 py-1 rounded-lg bg-white/15 text-white hover:bg-white/25"
            >
              {t('history.more', { count: NEXT_PAGE })}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
