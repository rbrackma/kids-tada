import { useCallback, useEffect, useState } from 'react'
import { API } from '../shared'
import { ask, tell } from '../dialog'
import { call, errorText } from '../request'
import { useT } from '../i18n'
import { containerTitle } from './ModulesPanel'

// A module that was switched off leaves its sign-in on the NAS (ADR-0089). « Aujourd'hui » asks once
// what to do with it; its card in « Modules » can still erase it later.

export type Leftover = { container: string; kept: boolean }
export type Leftovers = { list: Leftover[]; refresh: () => void }

const REFRESH_MS = 60_000

export function useLeftovers(): Leftovers {
  const [list, setList] = useState<Leftover[]>([])
  const refresh = useCallback(() => {
    fetch(`${API}/admin/leftovers`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((found: Leftover[]) => setList(found))
      .catch(() => {}) // an older backend has no such address: nothing to ask
  }, [])
  useEffect(() => {
    refresh()
    const id = setInterval(refresh, REFRESH_MS)
    return () => clearInterval(id)
  }, [refresh])
  return { list, refresh }
}

export function EraseSignIn({ container, onDone }: { container: string; onDone: () => void }) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const erase = async () => {
    const name = containerTitle(container, t)
    if (busy || !await ask(t('leftovers.confirm', { name }), { yes: t('leftovers.erase'), danger: true })) return
    setBusy(true)
    try {
      await call(`/admin/leftovers/${container}`, 'DELETE')
    } catch (e) {
      tell(errorText(e, t))
    }
    setBusy(false)
    onDone()
  }
  return <button type="button" className="btn btn-soft" disabled={busy} onClick={erase}>🗑️ {t('leftovers.erase')}</button>
}

/** In « Aujourd'hui »: erase it, or keep it and not be asked again. */
export function LeftoverCard({ container, onDone }: { container: string; onDone: () => void }) {
  const t = useT()
  const keep = async () => {
    try {
      await call(`/admin/leftovers/${container}/keep`, 'POST')
    } catch (e) {
      tell(errorText(e, t))
    }
    onDone()
  }
  return (
    <div className="card flex flex-col gap-3 text-sm ring-2 ring-amber-400">
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="text-2xl">🔑</span>
        <div className="flex-1 min-w-0">
          <p className="font-bold">{t('leftovers.title', { name: containerTitle(container, t) })}</p>
          <p className="text-xs text-gray-600">{t('leftovers.text')}</p>
        </div>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className="btn btn-soft" onClick={keep}>{t('leftovers.keep')}</button>
        <EraseSignIn container={container} onDone={onDone} />
      </div>
    </div>
  )
}
