import { useCallback, useEffect, useState } from 'react'
import { LANGUAGES, LANGUAGE_NAMES, toLanguage, useLanguage, type Language } from '@kids-tada/i18n'
import { API } from '../shared'
import { Field, Flag, Note, Section, Switch, type Country } from '../ui'
import { useT } from '../i18n'

// System: kiosk behaviour settings, the language, the debug resets — and the database
// update banner, which App shows at the top of every page.

// ─── Settings ─────────────────────────────────────────────────────────────────

const WAITS = [5, 10, 15, 20, 30, 45, 60, 120]

// Strict mode (ADR-0010): on the kiosk, a tapped task can only be confirmed after a wait.
export function SettingsSection() {
  const t = useT()
  const [wait, setWait] = useState<{ enabled: boolean; seconds: number } | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    fetch(`${API}/admin/confirm-delay`)
      .then(res => { if (!res.ok) throw new Error(`confirm-delay ${res.status}`); return res.json() })
      .then(setWait).catch(() => setFailed(true))
  }, [])
  const save = (next: { enabled: boolean; seconds: number }) => {
    setFailed(false)
    fetch(`${API}/admin/confirm-delay`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(next) })
      .then(res => { if (!res.ok) throw new Error(`confirm-delay ${res.status}`); setWait(next) })
      .catch(() => setFailed(true))
  }
  return (
    <Section icon="⏳" title={t('settings.title')}>
      <div className="card flex flex-col gap-3">
        {!wait && !failed && <p className="text-sm">{t('common.loading')}</p>}
        {wait && (
          <>
            <Switch
              on={wait.enabled} title={t('settings.strict')} text={t('settings.strictHelp')}
              onClick={() => save({ ...wait, enabled: !wait.enabled })}
            />
            {wait.enabled && (
              <Field label={t('settings.strictWait')}>
                <select className="field" value={wait.seconds} onChange={e => save({ ...wait, seconds: Number(e.target.value) })}>
                  {[...new Set([...WAITS, wait.seconds])].sort((a, b) => a - b).map(n => <option key={n} value={n}>{t('settings.seconds', { count: n })}</option>)}
                </select>
              </Field>
            )}
          </>
        )}
        {failed && <Note>{t('common.failed')}</Note>}
      </div>
    </Section>
  )
}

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
          <p className="text-sm">{t('database.safe')}</p>
          <ol className="flex flex-col gap-1.5">
            {status.pending.map((p, i) => {
              const id = `${p.table}.${p.column}`
              return (
                <li key={id} className="flex items-center gap-2 bg-white rounded-xl px-3 py-1.5">
                  <span className="text-xs font-bold text-gray-700 w-5">{i + 1}.</span>
                  <code className="flex-1 min-w-0 text-xs break-words">ALTER TABLE {p.table} ADD COLUMN {p.definition}</code>
                  <button
                    disabled={working !== null}
                    onClick={() => apply(id, [id])}
                    className="btn btn-soft shrink-0"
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
            className="btn btn-good"
          >
            {working === 'all' ? t('database.working') : t('database.applyAll', { count })}
          </button>
        </>
      )}
      {failed && <p className="text-sm text-red-700">{t('database.failed')}</p>}

      {status.blocked.length > 0 && (
        <div className="text-sm text-red-700">
          <p className="font-semibold">{t('database.manualTitle')}</p>
          <ul className="text-xs font-mono mt-1 break-words">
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
  const t = useT()
  const row = (title: string, help: string, onReset: () => void) => (
    <div className="card flex flex-col gap-2">
      <h3 className="text-base font-bold">{title}</h3>
      <p className="text-sm text-gray-700">{help}</p>
      <button onClick={onReset} className="btn btn-softbad">🔄 {t('debug.reset')}</button>
    </div>
  )
  return (
    <Section icon="🛠️" title={t('debug.title')} help={t('debug.help')}>
      <div className="flex flex-col gap-3">
        {row(t('debug.tasks'), t('debug.tasksHelp'), onResetTasks)}
        {row(t('debug.coins'), t('debug.coinsHelp'), onResetCoins)}
      </div>
    </Section>
  )
}

// ─── Language (ADR-0051) ──────────────────────────────────────────────────────

// One language for the whole household. Saving it changes Admin at once (onSaved) and the
// kiosk at its next /config poll, within a minute.
// The country whose flag stands for each language.
export const LANGUAGE_COUNTRY: Record<Language, Country> = { fr: 'fr', en: 'gb', de: 'de' }

// A tap on a flag is enough: the whole page changes at once, so there is nothing to confirm.
export function LanguageSection({ onSaved }: { onSaved: (language: Language) => void }) {
  const current = useLanguage()
  const t = useT()
  const [saving, setSaving] = useState<Language | null>(null)
  const [failed, setFailed] = useState(false)

  const save = async (choice: Language) => {
    if (choice === current || saving) return
    setSaving(choice)
    setFailed(false)
    try {
      const res = await fetch(`${API}/admin/language`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: choice }),
      })
      if (!res.ok) throw new Error(String(res.status))
      onSaved(toLanguage((await res.json()).language))
    } catch {
      setFailed(true)
    } finally {
      setSaving(null)
    }
  }

  return (
    <Section
      icon={<Flag country={LANGUAGE_COUNTRY[current]} label={LANGUAGE_NAMES[current]} big />} title={t('language.title')} help={t('language.help')}
      aside={<span className="text-sm text-white/85">{LANGUAGE_NAMES[current]}</span>}
    >
      <div className="card flex flex-col gap-3">
        <div role="group" aria-label={t('language.title')} className="grid grid-cols-3 gap-2">
          {LANGUAGES.map(l => (
            <button
              key={l} type="button" lang={l} aria-pressed={l === current} disabled={saving !== null} onClick={() => save(l)}
              className={`flex flex-col items-center gap-1.5 rounded-2xl border-2 px-1 py-3 ${l === current ? 'border-indigo-600 bg-indigo-50' : 'border-gray-200 hover:border-gray-400'}`}
            >
              <span className="text-4xl leading-none"><Flag country={LANGUAGE_COUNTRY[l]} label={LANGUAGE_NAMES[l]} big /></span>
              <span className="text-sm font-bold">{LANGUAGE_NAMES[l]}</span>
              <span className="text-xs text-gray-600">{saving === l ? t('language.saving') : l === current ? `✓ ${t('language.chosen')}` : '\u00a0'}</span>
            </button>
          ))}
        </div>
        {failed && <Note>{t('language.failed')}</Note>}
      </div>
    </Section>
  )
}
