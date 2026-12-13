import { useCallback, useEffect, useState } from 'react'
import { LANGUAGES, LANGUAGE_NAMES, toLanguage, useLanguage, type Language } from '@kids-tada/i18n'
import { API } from '../shared'
import { useT } from '../i18n'

// System: kiosk behaviour settings, the database schema check and the debug resets.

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

export function SchemaSection() {
  const [status, setStatus] = useState<SchemaStatus | null>(null)
  const [applying, setApplying] = useState(false)

  const reload = useCallback(() => {
    fetchSchemaStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  useEffect(() => { reload() }, [reload])

  const apply = async () => {
    if (!window.confirm(
      "Mettre à jour la base de données ?\n\n" +
      "Seules des colonnes seront ajoutées — rien n'est supprimé ni modifié.\n" +
      "Sauvegarde recommandée avant toute opération sur la base."
    )) return
    setApplying(true)
    try {
      const res = await fetch(`${API}/admin/schema/upgrade`, { method: 'POST' })
      if (!res.ok) window.alert("La mise à jour a échoué — regarde les logs du backend.")
      reload()
    } finally {
      setApplying(false)
    }
  }

  // Nothing to say when the schema matches and never has anything blocked —
  // this is plumbing, not something a parent should have to think about.
  if (status === null || (status.upToDate && status.blocked.length === 0)) return null

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🗄️ Base de données</h2>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-3">
        {status.pending.length > 0 && (
          <>
            <p className="text-sm text-gray-700">
              La base est en retard sur le code : {status.pending.length} colonne
              {status.pending.length > 1 ? 's' : ''} manquante
              {status.pending.length > 1 ? 's' : ''}. Cela arrive après une mise à jour
              qui ajoute un champ.
            </p>
            <ul className="text-xs font-mono text-gray-500 bg-gray-50 rounded-lg p-2">
              {status.pending.map(p => (
                <li key={`${p.table}.${p.column}`}>
                  ALTER TABLE {p.table} ADD COLUMN {p.definition}
                </li>
              ))}
            </ul>
            <button
              disabled={applying}
              onClick={apply}
              className={`px-4 py-2 rounded-xl font-semibold self-start ${
                applying ? 'bg-gray-100 text-gray-400' : 'bg-blue-500 text-white hover:bg-blue-600'
              }`}
            >
              {applying ? 'Mise à jour…' : 'Mettre à jour la base'}
            </button>
          </>
        )}

        {status.blocked.length > 0 && (
          <div className="text-sm text-red-600">
            <p className="font-semibold">Intervention manuelle nécessaire :</p>
            <ul className="text-xs font-mono mt-1">
              {status.blocked.map(b => (
                <li key={`${b.table}.${b.column}`}>{b.table}.{b.column} — {b.reason}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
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
