import { Fragment, ReactNode, RefObject, useCallback, useEffect, useRef, useState } from 'react'
import { useT } from './i18n'
import { ask } from './dialog'

// ─── Country flags for the school providers ─────────────────────────────────────
//
// Each school module belongs to one country: Pronote to France, Schulmanager to Germany. A
// small flag after the name says so. Drawn with CSS, not emoji: Windows shows 🇫🇷 as "FR".

const FLAGS = {
  fr: { stripes: ['#0055A4', '#FFFFFF', '#EF4135'], vertical: true },
  de: { stripes: ['#000000', '#DD0000', '#FFCE00'], vertical: false },
  nl: { stripes: ['#AE1C28', '#FFFFFF', '#21468B'], vertical: false },
} as const

export type Country = keyof typeof FLAGS | 'gb'

// `big`: on its own, as a picture, rather than after a word.
// `label`: what the flag stands for here when that isn't the country, a language for example.
export function Flag({ country, label, big = false }: { country: Country; label?: string; big?: boolean }) {
  const t = useT()
  const name = label ?? t(`common.flags.${country}`)
  const size = big ? 'inline-block w-[1.5em] h-[1em] align-[-0.12em]' : 'inline-block w-[1.15em] h-[0.8em] align-[-0.08em] ml-[0.3em]'
  if (country === 'gb') {
    return (
      <svg role="img" aria-label={name} viewBox="0 0 60 40" preserveAspectRatio="none" className={`${size} rounded-[2px] ring-1 ring-black/15`}>
        <title>{name}</title>
        <rect width="60" height="40" fill="#012169" />
        <path d="M0 0 60 40M60 0 0 40" stroke="#FFFFFF" strokeWidth="8" />
        <path d="M0 0 60 40M60 0 0 40" stroke="#C8102E" strokeWidth="3" />
        <path d="M30 0V40M0 20H60" stroke="#FFFFFF" strokeWidth="13" />
        <path d="M30 0V40M0 20H60" stroke="#C8102E" strokeWidth="8" />
      </svg>
    )
  }
  const flag = FLAGS[country]
  const [a, b, c] = flag.stripes
  // One box with three hard-edged bands: no children, so these flags sit on the line alike.
  const bands = `linear-gradient(${flag.vertical ? 'to right' : 'to bottom'}, ${a} 0 33.34%, ${b} 33.34% 66.67%, ${c} 66.67% 100%)`
  return (
    <span
      role="img" aria-label={name} title={name}
      className={`${size} rounded-[2px] ring-1 ring-black/15`}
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

// ─── Navigation (ADR-0067) ──────────────────────────────────────────────────────
//
// Made for a phone first. The main tabs are a bar at the bottom of the screen, under the thumb.
// A tab's sub-sections are a grid of tiles that fits the width, on as many lines as it takes:
// nothing to scroll sideways, everything visible. The top bar stays in place and says where you
// are. On a computer the same tabs and sub-sections are one column on the left, all visible.

export type TabDef<T extends string> = {
  id: T
  label: string
  icon?: ReactNode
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
const INACTIVE = 'grayscale opacity-70'

export function Badge({ value }: { value?: number }) {
  if (value === undefined || value <= 0) return null
  return (
    <span className="px-1.5 min-w-[1.375rem] text-center rounded-full bg-amber-400 text-amber-950 text-xs font-bold leading-[1.375rem]">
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

export function BottomNav<T extends string>({ tabs, active, onChange, label }: {
  tabs: TabDef<T>[]; active: T; onChange: (id: T) => void; label: string
}) {
  return (
    <nav
      aria-label={label}
      className="lg:hidden fixed inset-x-0 bottom-0 z-40 bg-[#0d1424] border-t border-white/15"
      style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
    >
      <div className="grid grid-flow-col auto-cols-fr max-w-2xl mx-auto">
        {tabs.map(tab => {
          const isActive = tab.id === active
          return (
            <button
              key={tab.id} aria-current={isActive ? 'page' : undefined}
              onClick={() => onChange(tab.id)}
              className={`relative min-w-0 flex flex-col items-center gap-0.5 pt-2 pb-1.5 text-[13px] leading-4 font-semibold ${
                isActive ? 'text-white' : 'text-white/75'
              } ${tab.inactive ? INACTIVE : ''}`}
            >
              {isActive && (
                <span className="absolute top-0 left-3 right-3 h-1 rounded-b-full" style={{ background: `rgb(${tab.accent})` }} />
              )}
              <span
                aria-hidden="true" className="relative grid place-items-center w-12 h-8 rounded-full text-xl"
                style={{ background: isActive ? `rgb(${tab.accent} / 0.4)` : 'transparent' }}
              >
                {tab.icon}
                {tab.dot && <span className="absolute top-0 left-0.5 leading-none"><HealthDot colour={tab.dot} /></span>}
                {tab.badge !== undefined && tab.badge > 0 && (
                  <span className="absolute -top-1 -right-1.5"><Badge value={tab.badge} /></span>
                )}
              </span>
              <span className="max-w-full truncate">{tab.label}</span>
            </button>
          )
        })}
      </div>
    </nav>
  )
}

// One to four sub-sections share a line; more go on two or three, never past the edge of the screen.
function tileColumns(count: number): string {
  if (count === 2) return 'grid-cols-2'
  if (count === 3 || count === 5 || count === 6 || count === 9) return 'grid-cols-3'
  return 'grid-cols-4'
}

export function SubNav<T extends string>({ tabs, active, onChange, label }: {
  tabs: TabDef<T>[]; active: T; onChange: (id: T) => void; label: string
}) {
  // One sub-section only: nothing to choose, no tiles.
  if (tabs.length < 2) return null
  return (
    <nav aria-label={label} className={`lg:hidden mb-5 grid gap-1.5 ${tileColumns(tabs.length)}`}>
      {tabs.map(tab => {
        const isActive = tab.id === active
        return (
          <button
            key={tab.id} aria-current={isActive ? 'page' : undefined}
            onClick={() => onChange(tab.id)}
            className={`relative min-w-0 flex flex-col items-center justify-center gap-1 rounded-2xl px-0.5 py-2 text-xs leading-4 font-semibold ${
              isActive ? 'bg-white text-gray-900 shadow-lg ring-2 ring-[rgb(var(--accent))]' : 'bg-white/10 text-white hover:bg-white/20'
            } ${tab.inactive ? INACTIVE : ''}`}
          >
            {tab.icon && <span aria-hidden="true" className="text-xl leading-6">{tab.icon}</span>}
            <span className="max-w-full text-center text-[13px] leading-4 [overflow-wrap:anywhere]">{tab.label}</span>
            {tab.badge !== undefined && tab.badge > 0 && (
              <span className="absolute -top-1 -right-1"><Badge value={tab.badge} /></span>
            )}
          </button>
        )
      })}
    </nav>
  )
}

// What this page is for, in about two lines, right under the tiles: a parent sees where they
// landed. Every section has one (`pageIntro` in the catalogs, 140 characters at most).
export function PageIntro({ text }: { text: string }) {
  return (
    <p className="mb-6 rounded-r-xl border-l-4 border-[rgb(var(--accent))] bg-[rgb(var(--accent)/0.14)] px-3.5 py-2.5 text-sm text-white">
      {text}
    </p>
  )
}

// Every section stays mounted while it is hidden: this says when one comes on screen, or leaves it.
export function useOnShown(box: RefObject<HTMLElement | null>, onChange: (shown: boolean) => void) {
  const latest = useRef(onChange)
  latest.current = onChange
  useEffect(() => {
    if (!box.current) return
    const seen = new IntersectionObserver(([entry]) => latest.current(entry.isIntersecting))
    seen.observe(box.current)
    return () => seen.disconnect()
  }, [box])
}

// The computer's column: every main tab with its sub-sections under it.
export function SideNav<T extends string, S extends string>({ tabs, subTabs, active, activeSub, onChange, label }: {
  tabs: TabDef<T>[]; subTabs: (tab: T) => TabDef<S>[]
  active: T; activeSub: S; onChange: (tab: T, sub?: S) => void; label: string
}) {
  // A link in a page can lead anywhere: where you are is brought into view, when the menu is
  // longer than the window. By hand, because scrollIntoView would move the page as well.
  const nav = useRef<HTMLElement>(null)
  useEffect(() => {
    const here = nav.current?.querySelector('[aria-current="page"]')?.getBoundingClientRect()
    const menu = nav.current?.parentElement
    const box = menu?.getBoundingClientRect()
    if (!here || !menu || !box || box.height === 0) return
    if (here.top < box.top || here.bottom > box.bottom) menu.scrollTop += here.top - box.top - box.height / 3
  }, [active, activeSub])
  return (
    <nav ref={nav} aria-label={label} className="flex flex-col gap-3">
      {tabs.map(tab => {
        const subs = subTabs(tab.id)
        const single = subs.length < 2
        const isActive = tab.id === active
        return (
          <div key={tab.id} className={tab.inactive ? INACTIVE : ''}>
            <button
              onClick={() => onChange(tab.id)} aria-current={single && isActive ? 'page' : undefined}
              className={`w-full flex items-center gap-2.5 rounded-xl px-2.5 text-left text-sm font-bold text-white hover:bg-white/10 ${
                single && isActive ? 'bg-white/20' : ''
              }`}
            >
              <span
                aria-hidden="true" className="grid place-items-center w-8 h-8 rounded-lg text-base"
                style={{ background: `rgb(${tab.accent} / ${isActive ? 1 : 0.3})` }}
              >{tab.icon}</span>
              <span className="flex-1">{tab.label}</span>
              <HealthDot colour={tab.dot} />
              {single && <Badge value={tab.badge} />}
            </button>
            {!single && (
              <div className="mt-0.5 ml-[1.6rem] pl-2 border-l border-white/20 flex flex-col">
                {subs.map(sub => {
                  const here = isActive && sub.id === activeSub
                  return (
                    <button
                      key={sub.id} onClick={() => onChange(tab.id, sub.id)} aria-current={here ? 'page' : undefined}
                      className={`min-h-[2.25rem] flex items-center gap-2 rounded-lg px-2.5 text-left text-sm ${
                        here ? 'bg-white text-gray-900 font-semibold' : 'text-white/85 hover:bg-white/10'
                      } ${sub.inactive ? INACTIVE : ''}`}
                    >
                      <span aria-hidden="true">{sub.icon}</span>
                      <span className="flex-1">{sub.label}</span>
                      <Badge value={sub.badge} />
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        )
      })}
    </nav>
  )
}

// `#homework/grades`, in the address bar so a refresh, or a link one parent sends the other, lands
// on the same place, and the phone's Back button returns to the section before. Each main tab
// remembers its last sub-tab while the page is open. `legacy` turns an address that no longer
// exists (`#principal/gifs`, `#system/language`) into today's.
export function useNavRoute<T extends string, S extends string>(
  nav: Record<T, readonly S[]>,
  legacy?: (tab: string, sub: string) => { tab: T; sub?: S } | null,
): { tab: T; sub: S; go: (tab: T, sub?: S) => void } {
  const tabs = Object.keys(nav) as T[]
  const address = useCallback((tab: T, sub: S) => (nav[tab].length > 1 ? `#${tab}/${sub}` : `#${tab}`), [nav])

  const read = useCallback((): { tab: T; sub: S } => {
    const [rawTab = '', rawSub = ''] = window.location.hash.replace(/^#\/?/, '').split('/')
    let tab = rawTab as T
    let sub = rawSub as S | undefined
    if (!(tabs as string[]).includes(rawTab) || (rawSub && !(nav[tab] as readonly string[]).includes(rawSub))) {
      const moved = legacy?.(rawTab, rawSub)
      tab = moved?.tab ?? ((tabs as string[]).includes(rawTab) ? tab : tabs[0])
      sub = moved?.sub
    }
    const subs = nav[tab]
    return { tab, sub: sub && subs.includes(sub) ? sub : subs[0] }
  }, [nav, legacy])

  const [route, setRoute] = useState(read)
  const lastSub = useRef<Partial<Record<T, S>>>({})
  lastSub.current[route.tab] = route.sub

  useEffect(() => {
    const onChange = () => { setRoute(read()); window.scrollTo({ top: 0 }) }
    window.addEventListener('popstate', onChange)
    window.addEventListener('hashchange', onChange)
    // An old address is rewritten once, so the bar shows where the page really is.
    const now = read()
    // `#family/screen/steam`: the third part names a block to open, see Section.
    const here = address(now.tab, now.sub)
    if (window.location.hash && window.location.hash !== here && !window.location.hash.startsWith(`${here}/`)) {
      window.history.replaceState(null, '', here)
    }
    return () => {
      window.removeEventListener('popstate', onChange)
      window.removeEventListener('hashchange', onChange)
    }
  }, [read, address])

  const go = useCallback((tab: T, sub?: S) => {
    const next = address(tab, sub ?? lastSub.current[tab] ?? nav[tab][0])
    if (window.location.hash !== next) window.history.pushState(null, '', next)
    setRoute(read())
    window.scrollTo({ top: 0 })
  }, [read, nav, address])

  return { ...route, go }
}

// ─── A block of a page ──────────────────────────────────────────────────────────
//
// Every block of every page has the same head: an icon, a title, and « ? » for the explanation,
// so the page shows what a parent can do and not a wall of help. With `fold`, the block opens and
// closes, and remembers which: for what is set once and rarely looked at again.

export function Section({ icon, title, help, count, fold, anchor, defaultOpen = false, aside, children }: {
  icon?: ReactNode; title: ReactNode; help?: ReactNode; count?: number
  // The same kind of id for a block that never folds, so that a link can bring it into view.
  anchor?: string
  // A short id: this block's open or closed state is kept in the browser under it.
  fold?: string
  defaultOpen?: boolean
  aside?: ReactNode
  children: ReactNode
}) {
  const t = useT()
  const key = fold && `admin.fold.${fold}`
  const [open, setOpen] = useState(() => {
    if (!key) return true
    const saved = localStorage.getItem(key)
    return saved === null ? defaultOpen : saved === '1'
  })
  const [helpOpen, setHelpOpen] = useState(false)
  // A link such as `#family/screen/steam` opens this block and brings it into view.
  const box = useRef<HTMLElement>(null)
  useEffect(() => {
    const id = fold ?? anchor
    if (!id) return
    let stop = () => {}
    const reveal = () => {
      stop()
      if (window.location.hash.split('/')[2] !== id) return
      setOpen(true)
      // The blocks above are still loading and push this one down: follow it for a moment, unless the
      // parent starts to scroll.
      const bring = () => box.current?.scrollIntoView({ block: 'start' })
      const first = window.setTimeout(bring, 150)
      const sizes = new ResizeObserver(bring)
      // Not the body: its height is the window's.
      sizes.observe(document.getElementById('root')?.firstElementChild ?? document.body)
      const last = window.setTimeout(() => stop(), 2500)
      const hands = ['wheel', 'touchstart', 'pointerdown', 'keydown']
      stop = () => {
        window.clearTimeout(first); window.clearTimeout(last); sizes.disconnect()
        hands.forEach(e => window.removeEventListener(e, stop))
        stop = () => {}
      }
      hands.forEach(e => window.addEventListener(e, stop, { passive: true }))
    }
    reveal()
    window.addEventListener('hashchange', reveal)
    return () => { stop(); window.removeEventListener('hashchange', reveal) }
  }, [fold, anchor])
  const toggle = () => {
    if (key) localStorage.setItem(key, open ? '0' : '1')
    setOpen(!open)
  }
  const head = (
    <>
      {icon && <span aria-hidden="true" className="text-xl leading-none">{icon}</span>}
      <span className="flex-1 min-w-0 text-lg font-bold text-white">{title}</span>
      <Badge value={count} />
    </>
  )
  return (
    <section ref={box} className={fold ? 'scroll-mt-20 mb-3 rounded-2xl bg-white/[0.07] ring-1 ring-white/15 px-3 py-1' : 'scroll-mt-20 mb-7'}>
      <div className={`flex items-center gap-2 ${fold ? '' : 'mb-2'}`}>
        <h2 className="flex-1 min-w-0">
          {fold ? (
            <button onClick={toggle} aria-expanded={open} className="w-full min-h-[3rem] flex items-center gap-2.5 text-left text-white">
              <Chevron open={open} />
              {head}
            </button>
          ) : <span className="flex items-center gap-2.5">{head}</span>}
        </h2>
        {aside}
        {help && open && <HelpButton open={helpOpen} onToggle={() => setHelpOpen(o => !o)} className="-mr-1.5" />}
      </div>
      {help && open && helpOpen && <div className="mb-3 rounded-xl bg-white/10 px-3 py-2 text-sm text-white/90">{help}</div>}
      {/* Closed is hidden, not removed: a half-typed form or a running refresh is kept. */}
      <div className={open ? (fold ? 'pb-3' : '') : 'hidden'}>{children}</div>
    </section>
  )
}

// The « ? » beside a title.
function HelpButton({ open, onToggle, className = '' }: { open: boolean; onToggle: () => void; className?: string }) {
  const t = useT()
  return (
    <button type="button" onClick={onToggle} aria-expanded={open} aria-label={t('common.explain')} className={`shrink-0 grid place-items-center w-11 min-h-[2.75rem] ${className}`}>
      <span className={`grid place-items-center w-7 h-7 rounded-full text-sm font-bold ${open ? 'bg-white text-gray-900' : 'bg-white/20 text-white'}`}>?</span>
    </button>
  )
}

// A control with its name above it, full width: how every form stacks on a phone.
export function Field({ label, children, className = '' }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={`flex flex-col gap-1 min-w-0 ${className}`}>
      <span className="text-xs font-semibold text-gray-600">{label}</span>
      {children}
    </label>
  )
}

// Pick one of a few (a child, a day): large buttons instead of a list to open.
export function Choice<T extends string>({ options, value, onChange, label }: {
  options: { value: T; label: ReactNode; colour?: string }[]; value: T; onChange: (value: T) => void; label: string
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map(o => {
        const chosen = o.value === value
        return (
          <button
            key={o.value} type="button" aria-pressed={chosen} onClick={() => onChange(o.value)}
            className={`flex-1 min-w-fit px-4 rounded-xl border-2 text-sm font-semibold ${
              chosen ? 'text-white border-transparent' : 'bg-white text-gray-800 border-gray-300'
            }`}
            style={chosen ? { background: o.colour ?? '#4f46e5' } : undefined}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

// A square button with only a sign in it; its name is for a screen reader and on hover.
export function IconButton({ label, onClick, disabled, children }: {
  label: string; onClick: () => void; disabled?: boolean; children: ReactNode
}) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} disabled={disabled} className="btn btn-soft w-11 shrink-0 !px-0">
      {children}
    </button>
  )
}

// A line in a card that opens on its details: a weekday and its limits, a rule and its settings.
// `action` is a button of its own beside the line, there whether it is open or not.
export function RowFold({ title, summary, action, defaultOpen = false, children }: {
  title: ReactNode; summary?: ReactNode; action?: ReactNode; defaultOpen?: boolean; children: ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div>
      <div className="flex items-center gap-2">
        <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} className="flex-1 min-w-0 min-h-[3rem] py-1.5 flex items-center gap-2 text-left text-sm">
          {action ? (
            // The button takes the right-hand side: the summary goes under the title.
            <span className="flex-1 min-w-0"><span className="block font-semibold">{title}</span>{summary}</span>
          ) : <>
            <span className="shrink-0 font-semibold">{title}</span>
            <span className="flex-1 min-w-0 text-right text-gray-700">{summary}</span>
          </>}
          <span aria-hidden="true" className={`text-lg text-gray-500 transition-transform ${open ? 'rotate-90' : ''}`}>›</span>
        </button>
        {action}
      </div>
      {open && <div className="pb-3">{children}</div>}
    </div>
  )
}

// A tick box with its text, the whole line being the target: picks from a list, or a line in a form
// with a « save » button. Something that is on or off at once is a `Switch` (skill: on-off-switches).
export function Check({ checked, onChange, disabled, children }: {
  checked: boolean; onChange: (checked: boolean) => void; disabled?: boolean; children: ReactNode
}) {
  return (
    <label className="flex items-center gap-3 min-h-[2.75rem] py-1 text-sm cursor-pointer">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={e => onChange(e.target.checked)} />
      <span className="flex-1 min-w-0">{children}</span>
    </label>
  )
}

// On or off, said in words and drawn: the whole row is the button.
export function Switch({ on, title, text, onClick, disabled }: { on: boolean; title: ReactNode; text?: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={on} disabled={disabled} onClick={onClick} className="w-full min-h-[3.5rem] flex items-center gap-3 text-left">
      <span className="flex-1 min-w-0">
        <span className="block text-base font-bold">{title}</span>
        {text && <span className="block text-sm text-gray-700">{text}</span>}
      </span>
      <span aria-hidden="true" className={`shrink-0 w-14 h-8 rounded-full p-1 transition-colors ${on ? 'bg-green-600' : 'bg-gray-300'}`}>
        <span className={`block w-6 h-6 rounded-full bg-white shadow transition-transform ${on ? 'translate-x-6' : ''}`} />
      </span>
    </button>
  )
}

// The line that says whether a service answers, with its links, on the dark canvas.
export function StatusLine({ children }: { children: ReactNode }) {
  return <div className="mb-3 rounded-xl bg-white/10 px-3 py-2 text-sm text-white/90 flex flex-wrap items-center gap-x-4 gap-y-1">{children}</div>
}
export const STATUS_LINK = 'inline-flex items-center min-h-[2.75rem] underline text-white font-semibold'

// Something to say after an action: green when it worked, red when it didn't.
export function Note({ ok, children }: { ok?: boolean; children: ReactNode }) {
  return (
    <p role={ok ? 'status' : 'alert'} className={`text-sm font-semibold ${ok ? 'text-green-700' : 'text-red-700'}`}>{children}</p>
  )
}

// One entry, deleted in two taps: the first turns the bin into « Supprimer ? » for a few seconds.
// No dialog for each line, and a thumb brushing past deletes nothing.
// `question` replaces « Supprimer ? » when deleting does more than that (stops what is running).
export function DeleteButton({ onDelete, question }: { onDelete: () => void | Promise<unknown>; question?: string }) {
  const t = useT()
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    if (!armed) return
    const id = window.setTimeout(() => setArmed(false), 4000)
    return () => window.clearTimeout(id)
  }, [armed])
  return (
    <button
      type="button" aria-label={armed ? undefined : t('common.delete')}
      onClick={() => { if (armed) { setArmed(false); onDelete() } else setArmed(true) }}
      className={`shrink-0 min-w-[2.75rem] rounded-xl px-2.5 text-sm font-semibold ${armed ? 'max-w-[9.5rem] bg-red-600 text-white' : 'bg-gray-100 text-gray-700'}`}
    >
      {armed ? question ?? t('history.confirmOne') : <span aria-hidden="true">🗑</span>}
    </button>
  )
}

// A whole history, deleted without opening it: it sits beside the history's title (ADR-0067).
// A dialog here, not a second tap on the same spot: this one can't be undone line by line.
export function DeleteAllButton({ onDelete, question }: { onDelete: () => Promise<unknown>; question?: string }) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const run = async () => {
    if (!await ask(question ?? t('history.confirmAll'), { yes: t('history.deleteAll'), danger: true })) return
    setBusy(true)
    onDelete().finally(() => setBusy(false))
  }
  return (
    <button type="button" onClick={run} disabled={busy} className="btn btn-softbad shrink-0 !px-3 whitespace-nowrap">
      <span aria-hidden="true">🗑</span> {t('history.deleteAll')}
    </button>
  )
}

// ─── Folds ──────────────────────────────────────────────────────────────────────

// Drawn, not the ▶ character: Windows shows that one as a blue emoji box.
// `dark`: on a white card.
export function Chevron({ open, dark = false }: { open: boolean; dark?: boolean }) {
  return (
    <span aria-hidden="true" className={`grid place-items-center w-6 h-6 rounded-full shrink-0 ${dark ? 'bg-gray-200 text-gray-800' : 'bg-[rgb(var(--accent)/0.3)]'}`}>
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

// ─── History lists (ADR-0053, ADR-0067) ─────────────────────────────────────────
//
// A list that grows with time shows today's items on the page and folds the rest here:
// closed by default, the 10 most recent on opening, then 100 more per tap. It asks the
// backend for one more than it shows, to know whether there is more.
//
// Every history can be emptied: one entry, or all of it. `deleteOne` and `deleteAll` are not
// optional, so a new history can't be added without them.

const FIRST_PAGE = 10
const NEXT_PAGE = 100

// One page of a history, and how many entries there are in all (the backend's X-Total-Count).
// null: a backend older than this page, which doesn't say.
export type HistoryPage<T> = { items: T[]; total: number | null }
export function historyPage<T>(res: Response, items: T[]): HistoryPage<T> {
  const total = res.headers.get('X-Total-Count')
  return { items, total: total === null ? null : Number(total) }
}

export function HistoryList<T>({ fetchPage, getId, renderItem, deleteOne, deleteAll, reloadKey, label, help, confirmAll }: {
  // Newest first, ids below `beforeId` when given, at most `limit`. `last` is the last item
  // shown, for lists whose cursor is not a number id (homework: its time and string id).
  fetchPage: (beforeId: number | null, limit: number, last: T | null) => Promise<HistoryPage<T>>
  getId: (item: T) => number | string
  // `remove` is the entry's own bin: the row puts it where it fits.
  renderItem: (item: T, remove: ReactNode) => ReactNode
  // Both reject when it didn't work.
  deleteOne: (item: T) => Promise<unknown>
  deleteAll: () => Promise<unknown>
  // Change it after an edit on the page: the history reloads from the top.
  reloadKey?: unknown
  // Defaults to « Historique ».
  label?: string
  // What « ? » and « Tout supprimer » say. By default: coins and stats don't change, which is true
  // of every history of what a child did.
  help?: string
  confirmAll?: string
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [total, setTotal] = useState<number | null>(null)
  const [items, setItems] = useState<T[] | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState<'load' | 'delete' | null>(null)
  const fetchRef = useRef(fetchPage)
  fetchRef.current = fetchPage

  const getIdRef = useRef(getId)
  getIdRef.current = getId

  const load = useCallback(async (last: T | null, size: number, append: boolean) => {
    setLoading(true)
    setFailed(null)
    try {
      const id = last === null ? null : getIdRef.current(last)
      const { items: page, total: all } = await fetchRef.current(typeof id === 'number' ? id : null, size + 1, last)
      if (last === null) setTotal(all)
      setHasMore(page.length > size)
      const shown = page.slice(0, size)
      setItems(prev => (append && prev ? [...prev, ...shown] : shown))
    } catch {
      setFailed('load')
    } finally {
      setLoading(false)
    }
  }, [])

  // Something changed on the page: forget what was loaded; reload now if it's open.
  useEffect(() => {
    setItems(null)
    if (open) { load(null, FIRST_PAGE, false); return }
    // Folded: only how many there are, for one entry read.
    fetchRef.current(null, 1, null).then(page => setTotal(page.total)).catch(() => setTotal(null))
  }, [reloadKey])

  const toggle = () => {
    const next = !open
    setOpen(next)
    if (next && items === null) load(null, FIRST_PAGE, false)
  }

  const removeOne = (item: T) => {
    setFailed(null)
    deleteOne(item)
      .then(() => {
        setItems(prev => prev && prev.filter(i => getId(i) !== getId(item)))
        setTotal(n => n && n - 1)
      })
      .catch(() => setFailed('delete'))
  }
  const removeAll = () => {
    setFailed(null)
    return deleteAll().then(() => { setItems([]); setTotal(0); setHasMore(false) }).catch(() => setFailed('delete'))
  }

  // null: not known (yet).
  const count = total ?? (items === null ? null : hasMore ? null : items.length)
  return (
    <div className="mt-3 rounded-2xl bg-white/[0.07] ring-1 ring-white/15 px-3">
      <div className="flex flex-wrap items-center gap-x-2">
        <button
          onClick={toggle} aria-expanded={open}
          className="flex-1 min-w-0 min-h-[3.5rem] text-sm font-semibold text-white flex items-center gap-2.5 text-left"
        >
          <Chevron open={open} />
          <span className="flex-1 min-w-0">🕘 {label ?? t('history.title')}</span>
          {count !== null && <span className="text-white/75">{count}</span>}
        </button>
        <HelpButton open={helpOpen} onToggle={() => setHelpOpen(o => !o)} className="-mx-1.5 sm:order-last" />
        {/* Under the title on a phone, where it would leave the title no room. */}
        {count !== 0 && <span className="basis-full sm:basis-auto pb-3 sm:pb-0 flex justify-end"><DeleteAllButton onDelete={removeAll} question={confirmAll} /></span>}
      </div>
      {helpOpen && <p className="mb-3 rounded-xl bg-white/10 px-3 py-2 text-sm text-white/90">{help ?? t('history.help')}</p>}
      {failed && <p role="alert" className="pb-3 text-sm text-red-200">{t(failed === 'load' ? 'history.failed' : 'history.deleteFailed')}</p>}
      {open && (
        <div className="flex flex-col gap-2 pb-3">
          {items?.map(item => <div key={getId(item)}>{renderItem(item, <DeleteButton onDelete={() => removeOne(item)} />)}</div>)}
          {items !== null && items.length === 0 && !loading && (
            <p className="text-sm text-white/80">{t('history.empty')}</p>
          )}
          {loading && <p className="text-sm text-white/80">{t('common.loading')}</p>}
          {items !== null && items.length > 0 && hasMore && !loading && (
            <button onClick={() => load(items[items.length - 1], NEXT_PAGE, true)} className="btn btn-glass">
              {t('history.more', { count: NEXT_PAGE })}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

// ─── One child at a time ────────────────────────────────────────────────────────
//
// A page with a block per child gets long. A button per child, in their colour, always all of them:
// a child just added has one too, even with nothing to show yet.

type PickedChild = { id: string; name: string; color: string; note?: string } // note: under the name

export function ChildPicker({ children, value, onChange, everyone }: {
  children: PickedChild[]; value: string; onChange: (id: string) => void
  everyone?: { id: string; name: string } // the first button, for all of them; none on a page about one child
}) {
  const t = useT()
  return (
    <div role="group" aria-label={t('common.who')} className="flex flex-wrap gap-2">
      {[...(everyone ? [{ ...everyone, color: '' }] : []), ...children].map(c => {
        const chosen = value === c.id
        return (
          <button
            key={c.id} type="button" onClick={() => onChange(c.id)} aria-pressed={chosen}
            className={`btn flex-1 border-2 ${chosen ? (c.color ? 'text-white border-white' : 'bg-white text-gray-900 border-white') : `btn-glass ${c.color ? '' : 'border-transparent'}`}`}
            // The child's own colour: filled when chosen, around the name when not.
            style={c.color ? (chosen ? { backgroundColor: c.color } : { borderColor: c.color }) : undefined}
          >
            <span className="flex flex-col items-center leading-tight">
              {c.name}
              {c.note && <span className="text-xs font-normal">{c.note}</span>}
            </span>
          </button>
        )
      })}
    </div>
  )
}

export const EVERYONE = 'all'

// Which child a page shows. `#family/lists/child2` opens the lists on that child.
export function useChildChoice(page: string, children: { id: string }[]): [string, (id: string) => void] {
  const [who, setWho] = useState(EVERYONE)
  useEffect(() => {
    const read = () => {
      const [tab, sub, id] = window.location.hash.replace(/^#/, '').split('/')
      if (`${tab}/${sub}` === page && id) setWho(id)
    }
    read()
    window.addEventListener('hashchange', read)
    return () => window.removeEventListener('hashchange', read)
  }, [page])
  const choose = (id: string) => {
    setWho(id)
    window.history.replaceState(null, '', id === EVERYONE ? `#${page}` : `#${page}/${id}`)
  }
  // A child removed since, or an id that never was: everybody.
  return [children.some(c => c.id === who) ? who : EVERYONE, choose]
}
