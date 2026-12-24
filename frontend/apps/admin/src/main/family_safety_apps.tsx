import { useRef, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { ChildSummary } from '../shared'
import { call, errorText } from '../request'
import { Note, RowFold } from '../ui'
import { useT, type T } from '../i18n'
import { AppIcon } from './familylink_apps'
import { minutesText } from './steam'

// The apps on the child's Windows PCs and their own limits in Family Safety (ADR-0082). Only shown:
// changing one hasn't been tried on a real family yet. Read when a parent taps the button, like
// Family Link's list, and folded back to one line without asking Microsoft again.

type State = 'limited' | 'blocked' | 'free'
type WindowsApp = {
  id: string; label: string; icon: string | null; state: State
  days: (number | null)[] | null // Sunday first, null = no limit that day; no list = can't be read
  hours: boolean
}
type Apps = { limits_on: boolean | null; apps: WindowsApp[] }

export function WindowsApps({ child }: { child: ChildSummary }) {
  const t = useT()
  const locale = useLocale()
  const [found, setFound] = useState<Apps | null>(null)
  const [open, setOpen] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const card = useRef<HTMLDivElement>(null)

  const read = () => {
    setBusy(true); setError(null)
    call<Apps>(`/children/${child.id}/familysafety/apps`)
      .then(r => { setFound(r); setOpen(true) })
      .catch(e => setError(errorText(e, t)))
      .finally(() => setBusy(false))
  }
  // From the bottom of the list, the page would otherwise be left far below the folded card.
  const fold = () => {
    setOpen(false)
    requestAnimationFrame(() => card.current?.scrollIntoView({ block: 'nearest' }))
  }
  const apps = found?.apps ?? []
  const group = (state: State) => apps.filter(a => a.state === state)
  const row = (app: WindowsApp) => <AppRow key={app.id} app={app} text={limitText(app, t, locale)} />

  return (
    <div ref={card} className="card mb-3 flex flex-col gap-3 text-sm scroll-mt-20">
      <div className="flex items-center justify-between gap-2">
        {apps.length > 0 ? (
          <h3 className="flex-1 min-w-0">
            <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full min-h-[3rem] flex items-center gap-2 text-left">
              <span aria-hidden="true" className={`text-lg text-gray-500 transition-transform ${open ? 'rotate-90' : ''}`}>›</span>
              <span className="min-w-0">
                <span className="block text-base font-bold">{t('windowsApps.title')}</span>
                <span className="block text-gray-600">
                  {t('windowsApps.count', { limited: group('limited').length, blocked: group('blocked').length, all: apps.length })}
                </span>
              </span>
            </button>
          </h3>
        ) : <h3 className="text-base font-bold">{t('windowsApps.title')}</h3>}
        {found && (open || apps.length === 0) && <button type="button" className="btn btn-soft !px-3" onClick={read} disabled={busy}>↻ {t('common.refresh')}</button>}
      </div>
      {!found && <button type="button" className="btn btn-main" onClick={read} disabled={busy}>{t(busy ? 'common.loading' : 'apps.read')}</button>}
      {error && <Note>{error}</Note>}
      {found && apps.length === 0 && <p>{t('windowsApps.none')}</p>}
      {open && apps.length > 0 && (
        <>
          {found?.limits_on === false && <Note>{t('windowsApps.off')}</Note>}
          {group('limited').length > 0 && (
            <section>
              <h4 className="font-semibold text-gray-600">{t('apps.limited')}</h4>
              <div className="divide-y divide-gray-200">{group('limited').map(row)}</div>
            </section>
          )}
          {(['blocked', 'free'] as const).map(state => group(state).length > 0 && (
            <RowFold key={state} title={t(`apps.${state}`)} summary={<span className="text-gray-600">{group(state).length}</span>}>
              <div className="divide-y divide-gray-200">{group(state).map(row)}</div>
            </RowFold>
          ))}
          <p className="text-xs text-gray-600">{t('windowsApps.elsewhere')}</p>
          <button type="button" className="btn btn-soft" onClick={fold}>▲ {t('apps.fold')}</button>
        </>
      )}
    </div>
  )
}

/** « 2 h par jour », or « lun.–ven. 1 h · sam.–dim. 3 h » when the days differ. */
function limitText(app: WindowsApp, t: T, locale: string): string | null {
  if (app.state !== 'limited') return null
  const hours = app.hours ? t('windowsApps.hours') : null
  if (!app.days) return t('windowsApps.unreadable')
  const monday = [1, 2, 3, 4, 5, 6, 0].map(day => ({ day, minutes: app.days![day] }))
  const runs: { from: number; to: number; minutes: number | null }[] = []
  for (const { day, minutes } of monday) {
    const run = runs[runs.length - 1]
    if (run && run.minutes === minutes) run.to = day
    else runs.push({ from: day, to: day, minutes })
  }
  // 1 February 2026 is a Sunday.
  const name = (day: number) => new Date(2026, 1, 1 + day).toLocaleDateString(locale, { weekday: 'short' })
  const limits = runs.length === 1
    ? (runs[0].minutes === null ? null : t('windowsApps.everyDay', { time: minutesText(runs[0].minutes, t) }))
    : runs.map(r => `${r.from === r.to ? name(r.from) : `${name(r.from)}–${name(r.to)}`} ${minutesText(r.minutes, t)}`).join(' · ')
  return [limits, hours].filter(Boolean).join(' · ')
}

function AppRow({ app, text }: { app: WindowsApp; text: string | null }) {
  return (
    <div className="py-2 flex items-center gap-3">
      <AppIcon app={app} />
      <span className="flex-1 min-w-0">
        <span className="block font-semibold [overflow-wrap:anywhere]">{app.label}</span>
        {text && <span className="block text-gray-700">{text}</span>}
      </span>
      {app.state === 'blocked' && <span aria-hidden="true">🚫</span>}
    </div>
  )
}
