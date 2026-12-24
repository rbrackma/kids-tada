import { useRef, useState } from 'react'
import { ChildSummary } from '../shared'
import { call, errorText } from '../request'
import { Note, RowFold } from '../ui'
import { useT, type T } from '../i18n'
import { SaveBar, minutesText } from './steam'

// The child's apps and their own daily limits, grouped as in Family Link (ADR-0082). Read when a
// parent taps the button, not when the page opens: it is one more call to Google. The list is long,
// so it folds back to one line, and opens again without asking Google a second time.

type State = 'limited' | 'always' | 'blocked' | 'free'
type AppLimit = {
  package: string; label: string; icon: string | null; state: State
  minutes: number | null // without what a finished list added for today
  extra: number; used: number | null
}

const OPTIONS = [5, 10, 15, 20, 30, 45, 60, 75, 90, 120, 150, 180, 240, 300, 360, 480]

export function AppLimits({ child }: { child: ChildSummary }) {
  const t = useT()
  const [apps, setApps] = useState<AppLimit[] | null>(null)
  // What was changed here and not saved yet: package → limit.
  const [draft, setDraft] = useState<Record<string, number | null>>({})
  const [open, setOpen] = useState(true)
  const card = useRef<HTMLDivElement>(null)
  const [busy, setBusy] = useState<'reading' | 'saving' | null>(null)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const run = (what: 'reading' | 'saving', request: Promise<{ apps: AppLimit[] }>) => {
    setBusy(what); setMessage(null)
    request
      .then(r => {
        setApps(r.apps); setDraft({})
        if (what === 'reading') setOpen(true)
        if (what === 'saving') setMessage({ ok: true, text: t('familyLink.saved') })
      })
      .catch(e => setMessage({ ok: false, text: errorText(e, t) }))
      .finally(() => setBusy(null))
  }
  const path = `/children/${child.id}/familylink/apps`
  const read = () => run('reading', call(path))
  const save = () => run('saving', call(path, 'PUT', {
    limits: Object.entries(draft).map(([name, minutes]) => ({ package: name, minutes })),
  }))

  const choose = (app: AppLimit, minutes: number | null) => {
    const { [app.package]: _, ...others } = draft
    setDraft(minutes === app.minutes ? others : { ...others, [app.package]: minutes })
  }
  // Each stays in its group until saved, so that nothing jumps away under the finger.
  const group = (state: State) => (apps ?? []).filter(a => a.state === state)
  const row = (app: AppLimit) => (
    <AppRow
      key={app.package} app={app} disabled={busy !== null} changed={app.package in draft}
      value={app.package in draft ? draft[app.package] : app.minutes} onChange={minutes => choose(app, minutes)}
    />
  )
  const free = group('free')
  // From the bottom of the list, the page would otherwise be left far below the folded card.
  const fold = () => {
    setOpen(false)
    requestAnimationFrame(() => card.current?.scrollIntoView({ block: 'nearest' }))
  }
  const dirty = Object.keys(draft).length > 0

  return (
    <div ref={card} className="card mb-3 flex flex-col gap-3 text-sm scroll-mt-20">
      <div className="flex items-center justify-between gap-2">
        {apps && apps.length > 0 ? (
          <h3 className="flex-1 min-w-0">
            <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full min-h-[3rem] flex items-center gap-2 text-left">
              <span aria-hidden="true" className={`text-lg text-gray-500 transition-transform ${open ? 'rotate-90' : ''}`}>›</span>
              <span className="min-w-0">
                <span className="block text-base font-bold">{t('apps.title')}</span>
                <span className="block text-gray-600">{t('apps.count', { limited: group('limited').length, all: apps.length })}</span>
              </span>
            </button>
          </h3>
        ) : <h3 className="text-base font-bold">{t('apps.title')}</h3>}
        {apps && (open || apps.length === 0) && <button type="button" className="btn btn-soft !px-3" onClick={read} disabled={busy !== null}>↻ {t('common.refresh')}</button>}
      </div>
      {!apps && (
        <>
          <button type="button" className="btn btn-main" onClick={read} disabled={busy !== null}>
            {t(busy ? 'common.loading' : 'apps.read')}
          </button>
          {message && <Note>{message.text}</Note>}
        </>
      )}
      {apps && apps.length === 0 && <p>{t('apps.none')}</p>}
      {apps && apps.length > 0 && (open || dirty || message) && (
        <>
          {open && (['limited', 'always', 'blocked'] as const).map(state => group(state).length > 0 && (
            <section key={state}>
              <h4 className="font-semibold text-gray-600">{t(`apps.${state}`)}</h4>
              <div className="divide-y divide-gray-200">{group(state).map(row)}</div>
            </section>
          ))}
          {open && free.length > 0 && (
            <RowFold
              title={t('apps.free')} summary={<span className="text-gray-600">{free.length}</span>}
              defaultOpen={group('limited').length === 0}
            >
              <div className="divide-y divide-gray-200">{free.map(row)}</div>
            </RowFold>
          )}
          {open && (group('always').length > 0 || group('blocked').length > 0) && <p className="text-xs text-gray-600">{t('apps.elsewhere')}</p>}
          {open && <button type="button" className="btn btn-soft" onClick={fold}>▲ {t('apps.fold')}</button>}
          {/* The list is long: with a change to save, or just saved, this stays in view, above the phone's tabs. */}
          <div className={dirty || message ? 'sticky bottom-20 lg:bottom-2 z-10 -mx-2 px-2 py-2 rounded-xl bg-white shadow-[0_-4px_12px_rgba(0,0,0,0.12)]' : ''}>
            <SaveBar
              dirty={dirty} busy={busy !== null} onSave={save} onCancel={() => setDraft({})} message={message}
              label={t(busy === 'saving' ? 'familyLink.sending' : 'familyLink.save')}
            />
          </div>
        </>
      )}
    </div>
  )
}

function details(app: AppLimit, t: T): string {
  return [
    app.used ? t('apps.used', { time: minutesText(app.used, t) }) : null,
    app.extra ? t('apps.extra', { time: minutesText(app.extra, t) }) : null,
  ].filter(Boolean).join(' · ')
}

function AppRow({ app, value, changed, disabled, onChange }: {
  app: AppLimit; value: number | null; changed: boolean; disabled: boolean; onChange: (minutes: number | null) => void
}) {
  const t = useT()
  const more = details(app, t)
  return (
    <div className="py-2 flex items-center gap-3">
      <AppIcon app={app} />
      <span className="flex-1 min-w-0">
        <span className="block font-semibold [overflow-wrap:anywhere]">{app.label}</span>
        {more && <span className="block text-xs text-gray-600">{more}</span>}
      </span>
      {app.state === 'always' && <span className="text-green-700" aria-hidden="true">✓</span>}
      {app.state === 'blocked' && <span aria-hidden="true">🚫</span>}
      {(app.state === 'limited' || app.state === 'free') && (
        <select
          className={`field !w-auto max-w-[9.5rem] shrink-0 ${changed ? '!border-indigo-600 font-bold' : ''}`} disabled={disabled}
          aria-label={t('apps.limitOf', { name: app.label })} value={value ?? 'none'}
          onChange={e => onChange(e.target.value === 'none' ? null : Number(e.target.value))}
        >
          <option value="none">{t('steam.noLimit')}</option>
          {/* A limit of 0 can be set in Family Link: shown, not offered. */}
          {[...new Set([...OPTIONS, ...(app.minutes === null ? [] : [app.minutes])])].sort((a, b) => a - b)
            .map(m => <option key={m} value={m}>{minutesText(m, t)}</option>)}
        </select>
      )}
    </div>
  )
}

// The app's picture, from Google or Microsoft as in their own apps; its first letter when there is none.
export function AppIcon({ app }: { app: { label: string; icon: string | null } }) {
  const [failed, setFailed] = useState(false)
  if (app.icon && !failed) {
    return <img src={app.icon} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} className="w-10 h-10 shrink-0 rounded-xl" />
  }
  return (
    <span aria-hidden="true" className="w-10 h-10 shrink-0 rounded-xl bg-indigo-100 text-indigo-800 font-bold grid place-items-center">
      {app.label.slice(0, 1).toUpperCase()}
    </span>
  )
}
