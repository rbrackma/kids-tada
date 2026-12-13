import { useCallback, useEffect, useState } from 'react'
import { LANGUAGES, LANGUAGE_NAMES, toLanguage, useLanguage, type Language } from '@kids-tada/i18n'
import { API } from '../shared'
import { useT } from '../i18n'

// System: kiosk behaviour settings, the language, the debug resets — and the database
// update banner, which App shows at the top of every page.

// ─── Settings ─────────────────────────────────────────────────────────────────

export function SettingsSection({
  strictMode,
  onToggle,
}: {
  strictMode: boolean
  onToggle: (val: boolean) => void
}) {
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">Paramètres</h2>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex items-center justify-between">
        <div>
          <p className="font-medium text-gray-800">Mode strict 🔒</p>
          <p className="text-xs text-gray-500 mt-0.5">
            Impose un délai de 30 secondes avant confirmation d'une tâche sur le kiosque.
          </p>
        </div>
        <button
          onClick={() => onToggle(!strictMode)}
          className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none ${
            strictMode ? 'bg-blue-500' : 'bg-gray-200'
          }`}
          role="switch"
          aria-checked={strictMode}
        >
          <span
            className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
              strictMode ? 'translate-x-6' : 'translate-x-1'
            }`}
          />
        </button>
      </div>
      {strictMode && (
        <p className="text-xs text-blue-400 mt-2 ml-1">
          ✓ Mode strict activé — le kiosque affichera un compte à rebours de 30 s.
        </p>
      )}
    </section>
  )
}

// ─── Debug ──────────────────────────────────────────────────────────────────

// ─── Database schema (ADR-0025) ─────────────────────────────────────────────
//
// The backend creates missing *tables* at startup but can never add a missing
// *column* to a table that already exists, so upgrading to a release that adds
// one leaves the database a step behind and every request touching that table
// fails. This surfaces that state and offers the one repair that is safe to
// automate: adding the columns the running code already declares.

export type SchemaStatus = {
  upToDate: boolean
  pending: { table: string; column: string; definition: string }[]
  blocked: { table: string; column: string; reason: string }[]
}

export async function fetchSchemaStatus(): Promise<SchemaStatus> {
  const res = await fetch(`${API}/admin/schema`)
  if (!res.ok) throw new Error(`schema ${res.status}`)
  const d = await res.json()
  return { upToDate: d.up_to_date, pending: d.pending, blocked: d.blocked }
}

// Shown at the top of every Admin page while the database is behind — not tucked away in
// System, where nobody found it. The kiosk shows the same, as a pop-up (DatabaseUpdate.tsx).
export function SchemaSection() {
  const t = useT()
  const [status, setStatus] = useState<SchemaStatus | null>(null)
  const [working, setWorking] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  const reload = useCallback(() => {
    fetchSchemaStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  useEffect(() => {
    reload()
    const id = setInterval(reload, 60_000)
    return () => clearInterval(id)
  }, [reload])

  const apply = async (key: string, ids?: string[]) => {
    setWorking(key)
    setFailed(false)
    try {
      const params = new URLSearchParams()
      ids?.forEach(id => params.append('change', id))
      const res = await fetch(`${API}/admin/schema/upgrade${ids ? `?${params}` : ''}`, { method: 'POST' })
      if (!res.ok) setFailed(true)
      reload()
    } catch {
      setFailed(true)
    } finally {
      setWorking(null)
    }
  }

  // Nothing to say when the schema matches — this is plumbing, not something a parent should
  // have to think about until it needs them.
  if (status === null || (status.upToDate && status.blocked.length === 0)) return null
  const count = status.pending.length

  return (
    <section className="mb-6 rounded-2xl bg-amber-100 text-amber-950 px-4 py-4 shadow flex flex-col gap-3" role="alert">
      <h2 className="text-lg font-bold">🗄️ {t('database.title')}</h2>
      {count > 0 && (
        <>
          <p className="text-sm">{t('database.why', { count })}</p>
          <p className="text-xs text-amber-800">{t('database.safe')}</p>
          <ol className="flex flex-col gap-1.5">
            {status.pending.map((p, i) => {
              const id = `${p.table}.${p.column}`
              return (
                <li key={id} className="flex items-center gap-2 bg-white rounded-lg px-3 py-1.5">
                  <span className="text-xs font-bold text-gray-400 w-5">{i + 1}.</span>
                  <code className="flex-1 text-xs text-gray-700">ALTER TABLE {p.table} ADD COLUMN {p.definition}</code>
                  <button
                    disabled={working !== null}
                    onClick={() => apply(id, [id])}
                    className="shrink-0 text-xs font-semibold px-3 py-1 rounded-lg bg-blue-100 text-blue-800 hover:bg-blue-200 disabled:opacity-50"
                  >
                    {working === id ? '…' : t('database.applyOne')}
                  </button>
                </li>
              )
            })}
          </ol>
          <button
            disabled={working !== null}
            onClick={() => apply('all')}
            className="px-4 py-2 rounded-xl font-semibold self-start bg-green-600 text-white hover:bg-green-500 disabled:opacity-60"
          >
            {working === 'all' ? t('database.working') : t('database.applyAll', { count })}
          </button>
        </>
      )}
      {failed && <p className="text-sm text-red-700">{t('database.failed')}</p>}

      {status.blocked.length > 0 && (
        <div className="text-sm text-red-700">
          <p className="font-semibold">{t('database.manualTitle')}</p>
          <ul className="text-xs font-mono mt-1">
            {status.blocked.map(b => (
              <li key={`${b.table}.${b.column}`}>{b.table}.{b.column} — {b.reason}</li>
            ))}
          </ul>
          <a
            href="https://github.com/rbrackma/kids-tada/blob/main/docs/adr/0025-additive-schema-repair.md#by-hand"
            target="_blank" rel="noreferrer" className="text-xs underline"
          >{t('database.manualGuide')}</a>
        </div>
      )}
    </section>
  )
}

export function DebugSection({ onResetTasks, onResetCoins }: {
  onResetTasks: () => void
  onResetCoins: () => void
}) {
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🛠️ Debug</h2>
      <p className="text-xs text-white/50 mb-3">
        Outils de réinitialisation — normalement utilisés uniquement pour le débogage,
        pas dans l'usage quotidien.
      </p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-3">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="font-medium text-gray-800">Réinitialiser les tâches</p>
            <p className="text-xs text-gray-500 mt-0.5">
              Remet toutes les tâches de tous les enfants à « non complétée ». Les pièces déjà gagnées ne sont pas touchées.
            </p>
          </div>
          <button
            onClick={onResetTasks}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-orange-100 text-orange-700 hover:bg-orange-200 font-semibold transition-colors"
          >
            🔄 Réinitialiser
          </button>
        </div>
        <div className="flex items-center justify-between gap-4 pt-3 border-t border-gray-100">
          <div>
            <p className="font-medium text-gray-800">Réinitialiser le compteur de pièces</p>
            <p className="text-xs text-gray-500 mt-0.5">
              Remet le solde de pièces de tous les enfants à zéro. L'état des tâches n'est pas touché.
            </p>
          </div>
          <button
            onClick={onResetCoins}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-red-100 text-red-700 hover:bg-red-200 font-semibold transition-colors"
          >
            🔄 Réinitialiser
          </button>
        </div>
      </div>
    </section>
  )
}

// ─── Language (ADR-0051) ──────────────────────────────────────────────────────

// One language for the whole household. Saving it changes Admin at once (onSaved) and the
// kiosk at its next /config poll, within a minute.
export function LanguageSection({ onSaved }: { onSaved: (language: Language) => void }) {
  const current = useLanguage()
  const t = useT()
  const [choice, setChoice] = useState<Language>(current)
  const [state, setState] = useState<'idle' | 'saving' | 'saved' | 'failed'>('idle')
  useEffect(() => { setChoice(current) }, [current])

  const save = async () => {
    setState('saving')
    try {
      const res = await fetch(`${API}/admin/language`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: choice }),
      })
      if (!res.ok) throw new Error(String(res.status))
      onSaved(toLanguage((await res.json()).language))
      setState('saved')
    } catch {
      setState('failed')
    }
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🌐 {t('language.title')}</h2>
      <p className="text-xs text-white/50 mb-3">{t('language.help')}</p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-wrap items-center gap-3">
        <select
          className="border rounded-lg px-2 py-2 text-sm"
          value={choice}
          onChange={e => { setChoice(toLanguage(e.target.value)); setState('idle') }}
          aria-label={t('language.title')}
        >
          {LANGUAGES.map(l => <option key={l} value={l}>{LANGUAGE_NAMES[l]}</option>)}
        </select>
        <button
          onClick={save}
          disabled={choice === current || state === 'saving'}
          className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-semibold disabled:opacity-40"
        >
          {state === 'saving' ? t('language.saving') : t('language.save')}
        </button>
        {state === 'saved' && <span className="text-sm text-green-600">{t('language.saved')}</span>}
        {state === 'failed' && <span className="text-sm text-red-600">{t('language.failed')}</span>}
      </div>
      <p className="text-xs text-white/50 mt-2 ml-1">{t('language.partial')}</p>
    </section>
  )
}
