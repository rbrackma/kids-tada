import { useCallback, useEffect, useState } from 'react'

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
                  {tab.hint}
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
