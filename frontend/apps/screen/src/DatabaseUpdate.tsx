import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { LinkQrCode } from './HomeworkLinks'
import { useT } from './i18n'

// A database left behind by an update (ADR-0025, "From the kiosk").
//
// Watchtower installs a new version on its own; when that version adds a field to a table that
// already exists, the database must be updated or part of the kiosk fails. Admin has always
// offered the repair, but nobody looks there. So the kiosk asks: a pop-up opens over it, with
// a button per change and one for all, and the ⚙️ stays orange until it is done.
//
// Safe on a child's screen (ADR-0049's one exception): the repair only adds what the running
// code declares — the SQL comes from the code, never from here — it deletes and changes
// nothing, and pressing it twice does nothing more. /kiosk/database shows no SQL, only which
// field of which table. Nothing here goes into the kiosk's offline cache.

export type DatabaseChange = { id: string; table: string; column: string }
export type DatabaseStatus = { upToDate: boolean; changes: DatabaseChange[]; manual: DatabaseChange[] }

const STATUS_REFRESH_MS = 5 * 60_000
const MANUAL_GUIDE_URL =
  'https://github.com/rbrackma/kids-tada/blob/main/docs/adr/0025-additive-schema-repair.md#by-hand'

type Raw = { up_to_date: boolean; changes: DatabaseChange[]; manual: DatabaseChange[] }
const fromRaw = (d: Raw): DatabaseStatus => ({ upToDate: d.up_to_date, changes: d.changes, manual: d.manual })

export function useDatabaseStatus(api: string): {
  status: DatabaseStatus | null; apply: (ids?: string[]) => Promise<boolean>
} {
  const [status, setStatus] = useState<DatabaseStatus | null>(null)

  const load = useCallback(() => {
    fetch(`${api}/kiosk/database`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: Raw | null) => { if (d) setStatus(fromRaw(d)) })
      .catch(() => {}) // backend down, or older than this: say nothing
  }, [api])

  useEffect(() => {
    load()
    const id = setInterval(load, STATUS_REFRESH_MS)
    return () => clearInterval(id)
  }, [load])

  const apply = useCallback(async (ids?: string[]) => {
    const params = new URLSearchParams()
    ids?.forEach(id => params.append('change', id))
    try {
      const r = await fetch(`${api}/kiosk/database/update${ids ? `?${params}` : ''}`, { method: 'POST' })
      if (!r.ok) return false
      setStatus(fromRaw(await r.json()))
      return true
    } catch {
      return false
    }
  }, [api])

  return { status, apply }
}

export function needsDatabaseUpdate(status: DatabaseStatus | null): boolean {
  return !!status && (status.changes.length > 0 || status.manual.length > 0)
}

export function DatabaseSection({ status, apply }: {
  status: DatabaseStatus; apply: (ids?: string[]) => Promise<boolean>
}) {
  const t = useT()
  const [working, setWorking] = useState<string | null>(null) // a change id, or 'all'
  const [failed, setFailed] = useState(false)
  const [doneOnce, setDoneOnce] = useState(false)

  const run = async (key: string, ids?: string[]) => {
    setWorking(key)
    setFailed(false)
    const ok = await apply(ids)
    setWorking(null)
    setFailed(!ok)
    if (ok) setDoneOnce(true)
  }

  const count = status.changes.length
  return (
    <div className="flex flex-col gap-3">
      <h3 className="font-bold text-lg">🗄️ {t('database.title')}</h3>
      {count > 0 && (
        <>
          <p className="text-sm text-gray-700">{t('database.why', { count })}</p>
          <p className="text-xs text-gray-500">{t('database.safe')}</p>
          <ol className="flex flex-col gap-2">
            {status.changes.map((c, i) => (
              <li key={c.id} className="flex items-center gap-2 bg-gray-50 rounded-xl px-3 py-2">
                <span className="text-sm font-bold text-gray-400 w-5">{i + 1}.</span>
                <span className="flex-1 text-sm">{t('database.change', { table: c.table, column: c.column })}</span>
                <button
                  onClick={() => run(c.id, [c.id])}
                  disabled={working !== null}
                  className="shrink-0 text-sm font-semibold px-3 py-1.5 rounded-lg bg-blue-100 text-blue-800 hover:bg-blue-200 active:scale-95 disabled:opacity-50"
                >
                  {working === c.id ? '…' : t('database.applyOne')}
                </button>
              </li>
            ))}
          </ol>
          <button
            onClick={() => run('all')}
            disabled={working !== null}
            className="w-full px-4 py-3 rounded-2xl font-bold text-lg bg-green-600 text-white hover:bg-green-500 active:scale-95 transition-all disabled:opacity-60"
          >
            {working === 'all' ? t('database.working') : t('database.applyAll', { count })}
          </button>
        </>
      )}
      {count === 0 && doneOnce && status.manual.length === 0 && (
        <p className="text-green-700 font-semibold">{t('database.done')}</p>
      )}
      {failed && <p className="text-sm text-red-600">{t('database.failed')}</p>}

      {status.manual.length > 0 && (
        <div className="rounded-xl bg-amber-50 text-amber-900 px-3 py-3 flex flex-col gap-2">
          <p className="font-semibold text-sm">⚠️ {t('database.manualTitle', { count: status.manual.length })}</p>
          <ul className="text-sm list-disc pl-5">
            {status.manual.map(c => <li key={c.id}>{t('database.change', { table: c.table, column: c.column })}</li>)}
          </ul>
          <p className="text-xs">{t('database.manualWhy')}</p>
          <div className="flex items-center gap-3">
            <LinkQrCode url={MANUAL_GUIDE_URL} size={110} />
            <p className="text-xs">{t('database.manualQr')}</p>
          </div>
        </div>
      )}
    </div>
  )
}

// Opens by itself when the database is behind. "Later" closes it until a change it hasn't
// shown appears, or the page is reloaded; the ⚙️ keeps showing it meanwhile. Applying a change
// from the ⚙️ dialog doesn't reopen it.
export function DatabaseUpdatePopup({ status, apply }: {
  status: DatabaseStatus | null; apply: (ids?: string[]) => Promise<boolean>
}) {
  const t = useT()
  const [seen, setSeen] = useState<Set<string>>(new Set())
  const [open, setOpen] = useState(false)

  const ids = status ? [...status.changes, ...status.manual].map(c => c.id) : []
  const pending = needsDatabaseUpdate(status)
  const somethingNew = ids.some(id => !seen.has(id))

  // Stays open after the last change is applied, to show "up to date"; closes on the next tap.
  useEffect(() => {
    if (pending && somethingNew) {
      setOpen(true)
      setSeen(prev => new Set([...prev, ...ids]))
    }
  }, [pending, somethingNew])

  if (!open || !status) return null
  const close = () => setOpen(false)

  return createPortal(
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
      <div className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-md w-full max-h-[90vh] overflow-y-auto p-6 flex flex-col gap-4">
        <DatabaseSection status={status} apply={apply} />
        {pending ? (
          <div className="flex flex-col items-center gap-1">
            <button onClick={close} className="px-4 py-2 rounded-xl text-gray-600 bg-gray-100 hover:bg-gray-200 font-semibold">
              {t('database.later')}
            </button>
            <p className="text-xs text-gray-400">{t('database.laterHint')}</p>
          </div>
        ) : (
          <button onClick={close} className="px-4 py-2 rounded-xl text-white bg-gray-700 hover:bg-gray-600 font-semibold">
            {t('connections.close')}
          </button>
        )}
      </div>
    </div>,
    document.body,
  )
}
