import { type ReactNode, type RefObject, useLayoutEffect, useRef, useState } from 'react'
import { useT } from './i18n'

// ─── Homework and tasks, told apart (ADR-0087) ──────────────────────────────
//
// Two areas in a child's column, each with its own title. How they share the column depends on the
// room it really has, not on the device:
// - stacked: one above the other, each half the height. The tablet on the wall.
// - side: next to each other. A PC in landscape: little height, but wide columns.
// - tabs: one at a time, with two buttons. Neither the height nor the width for both.

export type AreaLayout = 'stacked' | 'side' | 'tabs'
export type Area = 'homework' | 'tasks'

const SIDE_MIN_WIDTH = 600 // two areas as wide as a child's column on a 10-inch tablet
const SIDE_BELOW_HEIGHT = 700
const TABS_BELOW_HEIGHT = 440 // half of it would hold a title and three lines

export function areaLayout(width: number, height: number): AreaLayout {
  if (width >= SIDE_MIN_WIDTH && height < SIDE_BELOW_HEIGHT) return 'side'
  return height < TABS_BELOW_HEIGHT ? 'tabs' : 'stacked'
}

export function useAreaLayout(): { box: RefObject<HTMLDivElement | null>; layout: AreaLayout } {
  const box = useRef<HTMLDivElement>(null)
  const [layout, setLayout] = useState<AreaLayout>('stacked')
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const measure = () => { if (el.clientHeight > 0) setLayout(areaLayout(el.clientWidth, el.clientHeight)) }
    measure()
    // ResizeObserver arrived in iOS 13.4; older iPads measure again when the window changes.
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', measure)
      return () => window.removeEventListener('resize', measure)
    }
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return { box, layout }
}

function Count({ left, dark = false }: { left: number; dark?: boolean }) {
  return left > 0
    ? <span className={`px-2 rounded-full text-sm ${dark ? 'bg-gray-900 text-white' : 'bg-white/25'}`}>{left}</span>
    : <span aria-hidden="true">🎉</span>
}

/** An area's title, the same for both. `action` stands at its right end. */
export function AreaTitle({ left, action, children }: { left: number; action?: ReactNode; children: ReactNode }) {
  return (
    <div className="shrink-0 flex items-center gap-2 px-1 text-lg font-extrabold text-white">
      <h2>{children}</h2>
      <Count left={left} />
      {action && <span className="ml-auto">{action}</span>}
    </div>
  )
}

export function AreaTabs({ shown, left, onShow }: { shown: Area; left: Record<Area, number>; onShow: (area: Area) => void }) {
  const t = useT()
  const names: Record<Area, string> = { homework: t('kiosk.homework.title'), tasks: t('kiosk.tasks.title') }
  return (
    <div role="group" aria-label={t('kiosk.tasks.show')} className="shrink-0 grid grid-cols-2 gap-1 p-1 rounded-2xl bg-black/30">
      {(['homework', 'tasks'] as const).map(area => (
        <button
          key={area} type="button" aria-pressed={shown === area} onClick={() => onShow(area)}
          className={`min-h-[44px] px-2 rounded-xl flex items-center justify-center gap-2 font-extrabold whitespace-nowrap active:scale-95 transition-all
            ${shown === area ? 'bg-white text-gray-900 shadow' : 'text-white'}`}
        >
          {names[area]} <Count left={left[area]} dark={shown === area} />
        </button>
      ))}
    </div>
  )
}
