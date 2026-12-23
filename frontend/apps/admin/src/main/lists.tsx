import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary } from '../shared'
import { ChildPicker, EVERYONE, Section, useChildChoice } from '../ui'
import { useT } from '../i18n'

// Admin → Famille → 📋 Listes (ADR-0063): where the household's task lists come from (Google Tasks or
// Kids-TaDa), switching between the two, and the editor for built-in lists. Phone first: parents
// use Admin on their phone, so every control is a thumb-sized button, and nothing needs a hover.

export const GOOGLE_CONNECTION_GUIDE_URL =
  'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/fix-the-google-tasks-connection.md'

type Source = 'google' | 'builtin'
type Item = { id: string; title: string; time: string | null; position: number }
type TaskListView = {
  id: string; childId: string; label: string; days: string; position: number
  origin: 'google' | 'builtin'; googleTitle: string | null; setAside: boolean; items: Item[]
}
type SourceChild = {
  id: string; name: string; color: string; hasGoogleToken: boolean
  googleConnection: { state: string; failing_since: string; alert: boolean } | null
  copiedAt: string | null
}
type SourceInfo = {
  source: Source; children: SourceChild[]
  builtinOnlyLists: number; setAsideLists: number; copiedLists: number
}

class ApiError extends Error {
  constructor(public code: string, public states?: Record<string, string>) { super(code) }
}

async function call(method: string, path: string, body?: unknown): Promise<any> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    const detail = await res.json().then(j => j?.detail).catch(() => null)
    throw new ApiError(typeof detail?.code === 'string' ? detail.code : 'failed', detail?.states)
  }
  return res.status === 204 ? null : res.json()
}

async function fetchSource(): Promise<SourceInfo> {
  const d = await call('GET', '/admin/task-source')
  return {
    source: d.source, builtinOnlyLists: d.builtin_only_lists, setAsideLists: d.set_aside_lists,
    copiedLists: d.copied_lists,
    children: (d.children ?? []).map((c: any) => ({
      id: c.id, name: c.name, color: c.color, hasGoogleToken: !!c.has_google_token,
      googleConnection: c.google_connection ?? null, copiedAt: c.copied_at ?? null,
    })),
  }
}

async function fetchLists(): Promise<TaskListView[]> {
  const d = await call('GET', '/admin/task-lists')
  return (d.lists ?? []).map((l: any) => ({
    id: l.id, childId: l.child_id, label: l.label, days: l.days, position: l.position,
    origin: l.origin, googleTitle: l.google_title ?? null, setAside: !!l.set_aside,
    items: (l.items ?? []).map((i: any) => ({ id: i.id, title: i.title, time: i.time ?? null, position: i.position })),
  }))
}

function moved<T>(list: T[], index: number, delta: number): T[] {
  const target = index + delta
  if (target < 0 || target >= list.length) return list
  const copy = [...list]
  ;[copy[index], copy[target]] = [copy[target], copy[index]]
  return copy
}

const button = 'btn !px-3'
const iconButton = 'h-11 w-11 shrink-0 rounded-full text-lg text-gray-700 hover:bg-gray-100 active:bg-gray-200 disabled:opacity-30'

export function ListsSection({ children }: { children: ChildSummary[] }) {
  const t = useT()
  const [source, setSource] = useState<SourceInfo | null>(null)
  const [lists, setLists] = useState<TaskListView[]>([])
  const [failed, setFailed] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(async () => {
    try {
      const [s, l] = await Promise.all([fetchSource(), fetchLists()])
      setSource(s)
      setLists(l)
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])

  useEffect(() => { reload() }, [reload])

  const errorText = (code: string) => {
    switch (code) {
      case 'invalid_label': return t('lists.errors.invalidLabel')
      case 'invalid_title': return t('lists.errors.invalidTitle')
      case 'invalid_time': return t('lists.errors.invalidTime')
      case 'invalid_days': return t('lists.errors.invalidDays')
      case 'google_is_the_source': return t('lists.errors.googleIsTheSource')
      case 'not_found': return t('lists.errors.notFound')
      default: return t('lists.errors.failed')
    }
  }

  // Every change: send it, then read the lists back — the server's order is the truth.
  const run = useCallback(async (fn: () => Promise<unknown>) => {
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError(e instanceof ApiError ? e.code : 'failed')
    }
    await reload()
  }, [reload])

  const editable = source?.source === 'builtin'
  const known = new Set(children.map(c => c.id))
  const sourceChildren = source?.children ?? []
  const shownChildren = sourceChildren.length ? sourceChildren : children.map(c => ({ id: c.id, name: c.name, color: c.color }))
  const visible = lists.filter(l => !l.setAside)
  const setAside = lists.filter(l => l.setAside)
  const [who, setWho] = useChildChoice('family/lists', shownChildren)
  const orphans = visible.filter(l => !shownChildren.some(c => c.id === l.childId) && !known.has(l.childId))

  return (
    <Section icon="📋" title={t('lists.title')} help={<ListsHelp />}>

      {failed && <p className="text-sm text-red-300 mb-3">{t('lists.loadFailed')}</p>}
      {source && visible.length === 0 && shownChildren.length > 0 && <StartHere info={source} onSwitched={reload} />}
      {source && <SourceCard info={source} onSwitched={reload} />}

      {error && (
        <div role="alert" className="mb-3 rounded-xl bg-red-50 text-red-700 px-4 py-3 text-sm flex items-start gap-3">
          <span className="flex-1">{errorText(error)}</span>
          <button className="text-red-500" onClick={() => setError(null)} aria-label={t('lists.close')}>✕</button>
        </div>
      )}

      {source && shownChildren.length > 1 && (
        <div className="mb-4"><ChildPicker children={shownChildren} value={who} onChange={setWho} everyone={{ id: EVERYONE, name: t('common.everyone') }} /></div>
      )}
      {source && shownChildren.filter(c => who === EVERYONE || c.id === who).map(child => {
        const childLists = visible.filter(l => l.childId === child.id).sort((a, b) => a.position - b.position)
        const create = (label: string, days: string) => run(() => call('POST', '/admin/task-lists', { child_id: child.id, label, days }))
        return (
          <div key={child.id} className="mb-6">
            <div className="flex items-center gap-2 mb-2">
              <span className="inline-block w-3 h-3 rounded-full" style={{ background: child.color }} />
              <h3 className="text-base font-semibold text-white flex-1">{child.name}</h3>
              {editable && childLists.length > 0 && <NewListButton onCreate={create} />}
            </div>
            {childLists.length === 0 && (
              <div className="text-sm text-white/85 bg-white/5 rounded-xl px-4 py-3 flex flex-col gap-3">
                <p>{editable ? t('lists.noListYet') : t('lists.noCopyYet')}</p>
                {editable && <NewListButton first onCreate={create} />}
              </div>
            )}
            <div className="flex flex-col gap-3">
              {childLists.map((list, index) => (
                <ListCard
                  key={list.id} list={list} editable={editable} children={shownChildren}
                  canUp={index > 0} canDown={index < childLists.length - 1}
                  onMove={delta => run(() => call('PUT', '/admin/task-lists/order', {
                    child_id: child.id, ids: moved(childLists, index, delta).map(l => l.id),
                  }))}
                  run={run}
                />
              ))}
            </div>
          </div>
        )
      })}

      {orphans.length > 0 && (
        <p className="text-xs text-white/85">{t('lists.orphans', { count: orphans.length })}</p>
      )}

      {setAside.length > 0 && (
        <details className="mt-4 text-white/80">
          <summary className="cursor-pointer text-sm">{t('lists.setAsideTitle', { count: setAside.length })}</summary>
          <p className="text-xs text-white/85 my-2">{t('lists.setAsideHelp')}</p>
          <div className="flex flex-col gap-3 opacity-80">
            {setAside.map(list => (
              <ListCard key={list.id} list={list} editable={false} children={shownChildren}
                canUp={false} canDown={false} onMove={() => {}} run={run} />
            ))}
          </div>
        </details>
      )}
    </Section>
  )
}

// ─── No list at all yet ──────────────────────────────────────────────────────────────────────

// The first visit: how to begin. Kids-TaDa's own lists are the easy way, nothing to connect.
function StartHere({ info, onSwitched }: { info: SourceInfo; onSwitched: () => Promise<void> }) {
  const t = useT()
  const [switching, setSwitching] = useState(false)
  const isGoogle = info.source === 'google'
  return (
    <div className="card mb-5 flex flex-col gap-3 text-sm">
      <p className="text-lg font-bold">👋 {t('lists.start.title')}</p>
      {isGoogle ? (
        <>
          <p>{t('lists.start.google')}</p>
          {switching
            ? <ToBuiltin info={info} onCancel={() => setSwitching(false)} onDone={onSwitched} />
            : <button className="btn btn-main" onClick={() => setSwitching(true)}>🏠 {t('lists.start.useBuiltin')}</button>}
          <p className="text-gray-700">{t('lists.start.stayGoogle')}</p>
        </>
      ) : (
        <>
          <p>{t('lists.start.builtin')}</p>
          <ol className="list-decimal ml-5 flex flex-col gap-1.5">
            <li>{t('lists.start.step1')}</li>
            <li>{t('lists.start.step2')}</li>
            <li>{t('lists.start.step3')}</li>
          </ol>
        </>
      )}
    </div>
  )
}

// ─── Where the lists come from ───────────────────────────────────────────────────────────────

function SourceCard({ info, onSwitched }: { info: SourceInfo; onSwitched: () => Promise<void> }) {
  const t = useT()
  const locale = useLocale()
  const [target, setTarget] = useState<Source | null>(null)
  const isGoogle = info.source === 'google'
  const broken = info.children.filter(c => c.googleConnection)
  const copiedAt = info.children.map(c => c.copiedAt).filter((x): x is string => !!x).sort().pop() ?? null

  return (
    <div className="bg-white rounded-2xl shadow px-4 py-4 mb-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-gray-600 mb-2">{t('lists.source.title')}</p>
      <div role="radiogroup" aria-label={t('lists.source.title')} className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-gray-100">
        {(['google', 'builtin'] as const).map(s => (
          <button
            key={s} role="radio" aria-checked={info.source === s}
            onClick={() => setTarget(info.source === s ? null : s)}
            className={`min-h-[44px] rounded-lg text-sm font-semibold px-2 ${
              info.source === s ? 'bg-white shadow text-gray-900' : 'text-gray-600'
            } ${target === s ? 'ring-2 ring-blue-400' : ''}`}
          >
            {s === 'google' ? `☁️ ${t('lists.source.google')}` : `🏠 ${t('lists.source.builtin')}`}
          </button>
        ))}
      </div>

      <p className="text-sm text-gray-700 mt-3">
        {isGoogle ? t('lists.source.googleNow') : t('lists.source.builtinNow')}
      </p>
      {isGoogle && (
        <p className="text-xs text-gray-600 mt-1">
          {copiedAt
            ? t('lists.source.copiedAt', { time: new Date(copiedAt).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }) })
            : t('lists.source.copyPending')}
        </p>
      )}

      {isGoogle && broken.length > 0 && (
        <div className="mt-3 rounded-xl bg-red-50 text-red-800 px-3 py-3 text-sm">
          <p className="font-semibold">⚠️ {t('lists.connection.problem')}</p>
          <ul className="mt-1 list-disc ml-5">
            {broken.map(c => <li key={c.id}>{c.name} — {connectionText(t, c.googleConnection!.state)}</li>)}
          </ul>
          <p className="mt-2">{t('lists.connection.twoWays')}</p>
          <a className="inline-block mt-2 underline font-semibold" href={GOOGLE_CONNECTION_GUIDE_URL} target="_blank" rel="noreferrer">
            {t('lists.connection.guide')}
          </a>
        </div>
      )}

      {target === 'builtin' && (
        <ToBuiltin info={info} onCancel={() => setTarget(null)} onDone={async () => { setTarget(null); await onSwitched() }} />
      )}
      {target === 'google' && (
        <ToGoogle info={info} onCancel={() => setTarget(null)} onDone={async () => { setTarget(null); await onSwitched() }} />
      )}
    </div>
  )
}

function connectionText(t: ReturnType<typeof useT>, state: string): string {
  switch (state) {
    case 'ok': return t('lists.connection.ok')
    case 'token_missing': return t('lists.connection.tokenMissing')
    case 'token_invalid': return t('lists.connection.tokenInvalid')
    case 'api_disabled': return t('lists.connection.apiDisabled')
    default: return t('lists.connection.unreachable')
  }
}

function ToBuiltin({ info, onCancel, onDone }: { info: SourceInfo; onCancel: () => void; onDone: () => Promise<void> }) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const go = async () => {
    setBusy(true)
    setFailed(false)
    try {
      await call('PUT', '/admin/task-source', { source: 'builtin' })
      await onDone()
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="mt-4 border-t pt-4 text-sm text-gray-700 flex flex-col gap-2">
      <p className="font-semibold text-gray-900">{t('lists.toBuiltin.title')}</p>
      {info.copiedLists > 0 && <p>{t('lists.toBuiltin.copy', { count: info.copiedLists })}</p>}
      <p>{t('lists.toBuiltin.carriesOver')}</p>
      <p className="text-amber-700">{t('lists.toBuiltin.googleStops')}</p>
      {info.setAsideLists > 0 && <p>{t('lists.toBuiltin.setAsideBack', { count: info.setAsideLists })}</p>}
      {failed && <p className="text-red-600">{t('lists.errors.failed')}</p>}
      <div className="flex gap-2 mt-1">
        <button className={`${button} bg-indigo-600 text-white flex-1`} disabled={busy} onClick={go}>
          {busy ? t('lists.working') : t('lists.toBuiltin.confirm')}
        </button>
        <button className={`${button} bg-gray-100 text-gray-700`} onClick={onCancel}>{t('lists.cancel')}</button>
      </div>
    </div>
  )
}

function ToGoogle({ info, onCancel, onDone }: { info: SourceInfo; onCancel: () => void; onDone: () => Promise<void> }) {
  const t = useT()
  const [check, setCheck] = useState<{ ok: boolean; states: Record<string, string> } | null>(null)
  const [choice, setChoice] = useState<'create_in_google' | 'keep_aside'>('create_in_google')
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string | null>(null)

  useEffect(() => {
    call('POST', '/admin/task-source/check-google')
      .then(r => setCheck({ ok: !!r.ok, states: r.states ?? {} }))
      .catch(() => setCheck({ ok: false, states: {} }))
  }, [])

  const go = async () => {
    setBusy(true)
    setFailed(null)
    try {
      await call('PUT', '/admin/task-source', { source: 'google', builtin_lists: choice })
      await onDone()
    } catch (e) {
      setFailed(e instanceof ApiError ? e.code : 'failed')
    } finally {
      setBusy(false)
    }
  }

  const names = Object.fromEntries(info.children.map(c => [c.id, c.name]))
  return (
    <div className="mt-4 border-t pt-4 text-sm text-gray-700 flex flex-col gap-2">
      <p className="font-semibold text-gray-900">{t('lists.toGoogle.title')}</p>
      {check === null && <p className="text-gray-600">{t('lists.toGoogle.checking')}</p>}
      {check && !check.ok && (
        <div className="rounded-xl bg-red-50 text-red-800 px-3 py-3">
          <p className="font-semibold">{t('lists.toGoogle.notWorking')}</p>
          <ul className="mt-1 list-disc ml-5">
            {Object.entries(check.states).map(([id, state]) => (
              <li key={id}>{names[id] ?? id} — {connectionText(t, state)}</li>
            ))}
          </ul>
          <a className="inline-block mt-2 underline font-semibold" href={GOOGLE_CONNECTION_GUIDE_URL} target="_blank" rel="noreferrer">
            {t('lists.connection.guide')}
          </a>
        </div>
      )}
      {check?.ok && (
        <>
          <p className="text-green-700">✅ {t('lists.toGoogle.working')}</p>
          <p className="font-semibold text-gray-900 mt-1">{t('lists.toGoogle.loseTitle')}</p>
          <ul className="list-disc ml-5">
            <li>{t('lists.toGoogle.loseEditing')}</li>
            <li>{t('lists.toGoogle.loseDays')}</li>
            <li>{t('lists.toGoogle.loseRepeat')}</li>
          </ul>
          <p className="text-amber-700">{t('lists.toGoogle.copiedOverwritten')}</p>
          {info.builtinOnlyLists > 0 && (
            <fieldset className="mt-1 flex flex-col gap-2">
              <legend className="font-semibold text-gray-900 mb-1">
                {t('lists.toGoogle.builtinQuestion', { count: info.builtinOnlyLists })}
              </legend>
              <label className="flex gap-3 items-start rounded-xl border px-3 py-3">
                <input type="radio"  checked={choice === 'create_in_google'} onChange={() => setChoice('create_in_google')} />
                <span><b>{t('lists.toGoogle.create')}</b><br />{t('lists.toGoogle.createHelp')}</span>
              </label>
              <label className="flex gap-3 items-start rounded-xl border px-3 py-3">
                <input type="radio"  checked={choice === 'keep_aside'} onChange={() => setChoice('keep_aside')} />
                <span><b>{t('lists.toGoogle.keepAside')}</b><br />{t('lists.toGoogle.keepAsideHelp')}</span>
              </label>
            </fieldset>
          )}
        </>
      )}
      {failed && (
        <p className="text-red-600">
          {failed === 'google_create_failed' ? t('lists.toGoogle.createFailed')
            : failed === 'google_not_working' ? t('lists.toGoogle.notWorking') : t('lists.errors.failed')}
        </p>
      )}
      <div className="flex gap-2 mt-1">
        <button className={`${button} bg-indigo-600 text-white flex-1`} disabled={busy || !check?.ok} onClick={go}>
          {busy ? t('lists.working') : t('lists.toGoogle.confirm')}
        </button>
        <button className={`${button} bg-gray-100 text-gray-700`} onClick={onCancel}>{t('lists.cancel')}</button>
      </div>
    </div>
  )
}

// ─── A new list ──────────────────────────────────────────────────────────────────────────────

// `first`: the child has no list yet, so this is the one thing to do here.
function NewListButton({ onCreate, first = false }: { onCreate: (label: string, days: string) => Promise<void>; first?: boolean }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const [label, setLabel] = useState('')
  const [days, setDays] = useState('1111111')
  const submit = async () => {
    if (!label.trim()) return
    await onCreate(label.trim(), days)
    setLabel('')
    setDays('1111111')
    setOpen(false)
  }
  if (!open) {
    return (
      <button className={first ? 'btn btn-main' : `${button} bg-white/15 text-white hover:bg-white/25`} onClick={() => setOpen(true)}>
        + {t('lists.newList')}
      </button>
    )
  }
  // Above the menu at the bottom of a phone (z-40), which would cover the buttons.
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-end sm:items-center justify-center p-3" onClick={() => setOpen(false)}>
      <div className="bg-white rounded-2xl w-full max-w-md p-4 flex flex-col gap-3" onClick={e => e.stopPropagation()}>
        <p className="font-semibold text-gray-900">{t('lists.newList')}</p>
        <label className="text-sm text-gray-600">
          {t('lists.name')}
          <input
            autoFocus value={label} onChange={e => setLabel(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') submit() }}
            placeholder={t('lists.namePlaceholder')}
            className="mt-1 w-full border px-3 py-2"
          />
        </label>
        <div>
          <p className="text-sm text-gray-600 mb-1">{t('lists.days')}</p>
          <DayPicker days={days} onChange={setDays} />
        </div>
        <div className="flex gap-2">
          <button className={`${button} bg-indigo-600 text-white flex-1`} disabled={!label.trim()} onClick={submit}>{t('lists.create')}</button>
          <button className={`${button} bg-gray-100 text-gray-700`} onClick={() => setOpen(false)}>{t('lists.cancel')}</button>
        </div>
      </div>
    </div>
  )
}

// ─── Days of the week ────────────────────────────────────────────────────────────────────────

function DayPicker({ days, onChange, disabled = false }: { days: string; onChange: (days: string) => void; disabled?: boolean }) {
  const t = useT()
  const letters = t('lists.dayLetters')
  const names = t('lists.dayNames').split(',')
  return (
    <div className="flex gap-1" role="group" aria-label={t('lists.days')}>
      {[...days].map((flag, i) => {
        const on = flag === '1'
        return (
          <button
            key={i} type="button" disabled={disabled} aria-pressed={on} aria-label={names[i]} title={names[i]}
            onClick={() => onChange(days.slice(0, i) + (on ? '0' : '1') + days.slice(i + 1))}
            className={`h-11 flex-1 max-w-[3rem] rounded-xl text-sm font-bold transition-colors ${
              on ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-600'
            } ${disabled ? 'cursor-default' : ''}`}
          >
            {letters[i]}
          </button>
        )
      })}
    </div>
  )
}

// ─── One list ────────────────────────────────────────────────────────────────────────────────

function ListCard({ list, editable, children, canUp, canDown, onMove, run }: {
  list: TaskListView; editable: boolean; children: { id: string; name: string }[]
  canUp: boolean; canDown: boolean; onMove: (delta: number) => void
  run: (fn: () => Promise<unknown>) => Promise<void>
}) {
  const t = useT()
  const [label, setLabel] = useState(list.label)
  const [menu, setMenu] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  useEffect(() => { setLabel(list.label) }, [list.label])
  const items = [...list.items].sort((a, b) => a.position - b.position)

  const saveLabel = () => {
    if (label.trim() && label.trim() !== list.label) {
      run(() => call('PATCH', `/admin/task-lists/${list.id}`, { label: label.trim() }))
    } else {
      setLabel(list.label)
    }
  }

  return (
    <div className="bg-white rounded-2xl shadow overflow-hidden">
      <div className="px-4 pt-3 pb-2 flex items-start gap-2">
        <div className="flex-1 min-w-0">
          {editable ? (
            <input
              value={label} onChange={e => setLabel(e.target.value)} onBlur={saveLabel}
              onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }}
              aria-label={t('lists.name')}
              className="w-full text-base font-semibold text-blue-700 bg-transparent px-1 -mx-1 focus:bg-gray-50"
            />
          ) : (
            <p className="text-base font-semibold text-blue-700 py-1 truncate">{list.label}</p>
          )}
          {list.googleTitle && <p className="text-xs text-gray-600 truncate" title={list.googleTitle}>☁️ {list.googleTitle}</p>}
        </div>
        {editable && (
          <button className={iconButton} aria-label={t('lists.listMenu')} aria-expanded={menu} onClick={() => setMenu(!menu)}>⋮</button>
        )}
      </div>

      {menu && editable && (
        <div className="px-4 pb-3 flex flex-wrap gap-2 border-b">
          <button className={`${button} bg-gray-100 text-gray-700`} disabled={!canUp} onClick={() => onMove(-1)}>↑ {t('lists.up')}</button>
          <button className={`${button} bg-gray-100 text-gray-700`} disabled={!canDown} onClick={() => onMove(1)}>↓ {t('lists.down')}</button>
          {children.length > 1 && (
            <select
              aria-label={t('lists.child')}
              className="border border-gray-300 px-2"
              value={list.childId}
              onChange={e => run(() => call('PATCH', `/admin/task-lists/${list.id}`, { child_id: e.target.value }))}
            >
              {children.map(c => <option key={c.id} value={c.id}>{t('lists.forChild', { name: c.name })}</option>)}
            </select>
          )}
          {confirmDelete ? (
            <>
              <button className={`${button} bg-red-500 text-white`} onClick={() => run(() => call('DELETE', `/admin/task-lists/${list.id}`))}>
                {t('lists.confirmDeleteList')}
              </button>
              <button className={`${button} bg-gray-100 text-gray-700`} onClick={() => setConfirmDelete(false)}>{t('lists.cancel')}</button>
            </>
          ) : (
            <button className={`${button} bg-red-50 text-red-600`} onClick={() => setConfirmDelete(true)}>🗑 {t('lists.deleteList')}</button>
          )}
        </div>
      )}

      <div className="px-4 pb-2">
        <DayPicker
          days={list.days} disabled={!editable}
          onChange={days => run(() => call('PATCH', `/admin/task-lists/${list.id}`, { days }))}
        />
      </div>

      <ul className="divide-y">
        {items.map((item, index) => (
          <ItemRow
            key={item.id} item={item} editable={editable}
            canUp={index > 0} canDown={index < items.length - 1}
            onMove={delta => run(() => call('PUT', `/admin/task-lists/${list.id}/items/order`, { ids: moved(items, index, delta).map(i => i.id) }))}
            run={run}
          />
        ))}
        {items.length === 0 && <li className="px-4 py-3 text-sm text-gray-600">{t('lists.noTask')}</li>}
      </ul>

      {editable && <AddItem onAdd={title => run(() => call('POST', `/admin/task-lists/${list.id}/items`, { title }))} />}
    </div>
  )
}

function ItemRow({ item, editable, canUp, canDown, onMove, run }: {
  item: Item; editable: boolean; canUp: boolean; canDown: boolean
  onMove: (delta: number) => void; run: (fn: () => Promise<unknown>) => Promise<void>
}) {
  const t = useT()
  const [title, setTitle] = useState(item.title)
  const [open, setOpen] = useState(false)
  useEffect(() => { setTitle(item.title) }, [item.title])

  const saveTitle = () => {
    if (title.trim() && title.trim() !== item.title) {
      run(() => call('PATCH', `/admin/task-items/${item.id}`, { title: title.trim() }))
    } else {
      setTitle(item.title)
    }
  }

  if (!editable) {
    return (
      <li className="px-4 py-2.5 flex items-center gap-3 text-sm text-gray-800">
        <span className="h-5 w-5 rounded-full border-2 border-gray-300 shrink-0" aria-hidden />
        <span className="flex-1 break-words">{item.title}</span>
        {item.time && <span className="text-xs text-blue-600 font-semibold">{item.time}</span>}
      </li>
    )
  }

  return (
    <li className="px-2 sm:px-4 py-1.5">
      <div className="flex items-center gap-1">
        <span className="h-5 w-5 ml-2 mr-1 rounded-full border-2 border-gray-300 shrink-0" aria-hidden />
        <input
          value={title} onChange={e => setTitle(e.target.value)} onBlur={saveTitle}
          onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }}
          aria-label={t('lists.taskTitle')}
          className="flex-1 min-w-0 text-base  text-gray-900 bg-transparent px-1 py-2 focus:bg-gray-50"
        />
        {item.time && !open && <span className="text-xs text-blue-600 font-semibold">{item.time}</span>}
        <button className={iconButton} aria-label={t('lists.taskMenu')} aria-expanded={open} onClick={() => setOpen(!open)}>⋮</button>
      </div>
      {open && (
        <div className="flex flex-wrap items-center gap-2 pl-9 pb-2">
          <label className="flex items-center gap-2 text-sm text-gray-600">
            🕒
            <input
              key={item.time ?? ''} type="time" defaultValue={item.time ?? ''} aria-label={t('lists.time')}
              onBlur={e => {
                const value = e.target.value || null
                if (value !== item.time) run(() => call('PATCH', `/admin/task-items/${item.id}`, { time: value }))
              }}
              className="border border-gray-300 px-2"
            />
          </label>
          <button className={iconButton} disabled={!canUp} aria-label={t('lists.up')} onClick={() => onMove(-1)}>↑</button>
          <button className={iconButton} disabled={!canDown} aria-label={t('lists.down')} onClick={() => onMove(1)}>↓</button>
          <button className={`${iconButton} text-red-500`} aria-label={t('lists.deleteTask')}
            onClick={() => run(() => call('DELETE', `/admin/task-items/${item.id}`))}>🗑</button>
        </div>
      )}
    </li>
  )
}

function AddItem({ onAdd }: { onAdd: (title: string) => Promise<void> }) {
  const t = useT()
  const [title, setTitle] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const add = async () => {
    if (!title.trim()) return
    const value = title.trim()
    setTitle('')
    await onAdd(value)
    input.current?.focus()  // add the next one straight away, like Google Tasks
  }
  return (
    <div className="flex items-center gap-2 px-4 py-2 border-t bg-gray-50">
      <span className="text-blue-500 text-xl leading-none" aria-hidden>+</span>
      <input
        ref={input} value={title} onChange={e => setTitle(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter') add() }}
        placeholder={t('lists.addTask')} aria-label={t('lists.addTask')}
        className="flex-1 min-w-0 bg-transparent text-base  py-2"
      />
      {title.trim() && <button className={`${button} bg-indigo-600 text-white`} onClick={add}>{t('lists.add')}</button>}
    </div>
  )
}

// Behind « ? »: what happens to the lists when the household changes its mind, one way and the
// other. Every line here is a test: `TestThereAndBack` in backend/tests/unit/test_task_lists.py.
function ListsHelp() {
  const t = useT()
  const block = (title: string, lines: string[]) => (
    <div>
      <p className="font-bold text-white">{title}</p>
      <ul className="mt-1 flex flex-col gap-1">{lines.map(l => <li key={l}>{l}</li>)}</ul>
    </div>
  )
  return (
    <div className="py-1 flex flex-col gap-4">
      <p>{t('lists.intro')}</p>
      {block(t('lists.switching.toKidsTada'), [t('lists.switching.takenOver'), t('lists.switching.googleUntouched')])}
      {block(t('lists.switching.toGoogle'), [t('lists.switching.newLists'), t('lists.switching.addedTasks'), t('lists.switching.missing'), t('lists.switching.changed')])}
      {block(t('lists.switching.always'), [t('lists.switching.kept'), t('lists.switching.back')])}
    </div>
  )
}
