import { useCallback, useEffect, useState } from 'react'
import { API, ChildSummary } from '../shared'

// Steam playtime, managed from Admin (ADR-0048 follow-up): the same settings as the
// "Playtime Limits" page of Steam's family management -- limits on/off, and for each
// day the allowed hours and the time limit -- plus today's extra time. Admin only:
// the kiosk never sees this, so a child can't change their own limits. Steam's own
// page keeps working; both edit the same settings.

// ─── Types and API ────────────────────────────────────────────────────────────

type Hours =
  | { mode: 'all' } | { mode: 'none' }
  | { mode: 'range'; from: string; to: string }
  | { mode: 'custom'; ranges: string[][] }  // several ranges, set in Steam: shown, kept as-is
type Day = { day: number; minutes: number | null; hours: Hours }  // day: 0 = Sunday (Steam's order)
type Schedule = {
  child: string; limits_on: boolean; days: Day[]
  today: { day: number; minutes: number | null; playable: boolean; extra: { minutes: number | null; until: string } | null }
}
type Status = {
  configured_children: string[]; signed_in: boolean; sign_in_valid: boolean | null
  account_name: string | null; expires_at: string | null; detail: string
}

class HttpError extends Error { constructor(public status: number, message: string) { super(message) } }

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    const detail = await res.json().then(d => d.detail).catch(() => null)
    throw new HttpError(res.status, typeof detail === 'string' ? detail : `${method} ${path}: ${res.status}`)
  }
  return res.json()
}

// ─── Wording ──────────────────────────────────────────────────────────────────

const DAY_NAMES = ['Dimanche', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi']
const WEEK_ORDER = [1, 2, 3, 4, 5, 6, 0]  // shown Monday first; stored Sunday first, like Steam
const TIMES = Array.from({ length: 49 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`)
// 0 = no play time of its own: the child plays only what they earn with their lists
// (each Steam reward adds to today's limit, ADR-0048).
const LIMIT_OPTIONS = [0, 15, 30, 45, 60, 75, 90, 105, 120, 150, 180, 210, 240, 300, 360, 480, 600, 720]
const STEAM_FAMILY_URL = 'https://store.steampowered.com/account/familymanagement'
// The module's own sign-in page, on the same machine as this Admin.
const STEAM_LOGIN_URL = `${window.location.protocol}//${window.location.hostname}:8005/admin/login`

export function minutesText(m: number | null): string {
  if (m === null) return 'pas de limite'
  const h = Math.floor(m / 60), r = m % 60
  if (!h) return `${r} min`
  return r ? `${h} h ${String(r).padStart(2, '0')}` : `${h} h`
}

// "+15 min / +30 min / +1 h aujourd'hui", plus a box for any number of minutes. Shared by
// Steam and Family Link.
export function AddMinutes({ onAdd, disabled, colour = 'bg-sky-500 hover:bg-sky-600' }: {
  onAdd: (minutes: number) => void; disabled?: boolean; colour?: string
}) {
  const [own, setOwn] = useState('')
  const value = Number(own)
  const valid = Number.isInteger(value) && value >= 1 && value <= 720
  const add = () => { if (valid) { onAdd(value); setOwn('') } }
  return (
    <div className="flex flex-wrap items-center gap-2">
      {[15, 30, 60].map(n => (
        <button
          key={n} disabled={disabled} onClick={() => onAdd(n)}
          className={`px-3 py-1 rounded-lg text-white font-semibold disabled:opacity-50 ${colour}`}
        >
          +{minutesText(n)}
        </button>
      ))}
      <span className="flex items-center gap-1">
        <input
          type="number" inputMode="numeric" min={1} max={720} step={1} placeholder="min"
          value={own} onChange={e => setOwn(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') add() }}
          className="w-20 border rounded-lg px-2 py-1" aria-label="Nombre de minutes à ajouter" disabled={disabled}
        />
        <button
          disabled={disabled || !valid} onClick={add}
          className={`px-3 py-1 rounded-lg text-white font-semibold disabled:opacity-50 ${colour}`}
        >
          +{valid ? minutesText(value) : '…'}
        </button>
      </span>
      <span className="text-xs text-gray-500">aujourd'hui</span>
    </div>
  )
}

function hoursText(h: Hours): string {
  if (h.mode === 'all') return 'toute la journée'
  if (h.mode === 'none') return 'aucune heure autorisée'
  if (h.mode === 'range') return `de ${h.from} à ${h.to}`
  return h.ranges.map(([a, b]) => `${a}–${b}`).join(', ')
}

// ─── Manager ──────────────────────────────────────────────────────────────────

export function SteamPlaytimeManager({ children }: { children: ChildSummary[] }) {
  const [status, setStatus] = useState<Status | null>(null)
  const [state, setState] = useState<'loading' | 'off' | 'down' | 'ready'>('loading')

  useEffect(() => {
    call<Status>('/steam/status')
      .then(s => { setStatus(s); setState('ready') })
      .catch(e => setState(e instanceof HttpError && e.status === 404 ? 'off' : 'down'))
  }, [])

  if (state === 'off') return null  // module not set up: nothing to show (Admin's module panel says how)

  const steamChildren = children.filter(c => status?.configured_children.includes(c.id))
  const expires = status?.expires_at ? new Date(status.expires_at).toLocaleDateString('fr-FR') : null

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🎮 Temps de jeu Steam</h2>
      <p className="text-xs text-white/50 mb-3">
        Les mêmes réglages que la page « Limites de temps de jeu » de Steam : pour chaque jour, les heures
        où l'enfant peut jouer et combien de temps. Tu peux toujours les changer aussi dans Steam ; c'est le
        même réglage.
      </p>

      <div className="bg-white/10 rounded-xl px-3 py-2 mb-3 text-xs text-white/80 flex flex-wrap gap-x-3 gap-y-1 items-center">
        {state === 'loading' && <span>Chargement…</span>}
        {state === 'down' && <span className="text-amber-300">Module Steam injoignable pour l'instant.</span>}
        {state === 'ready' && status?.sign_in_valid && (
          <span className="text-green-300">✓ Connecté{status.account_name ? ` (${status.account_name})` : ''}{expires ? ` · jusqu'au ${expires}` : ''}</span>
        )}
        {state === 'ready' && !status?.sign_in_valid && (
          <span className="text-amber-300">⚠️ Pas connecté à Steam{status?.detail ? ` : ${status.detail}` : ''}</span>
        )}
        <a className="underline" href={STEAM_LOGIN_URL} target="_blank" rel="noreferrer">
          {status?.sign_in_valid ? 'Se reconnecter (QR code)' : 'Se connecter (QR code)'}
        </a>
        <a className="underline" href={STEAM_FAMILY_URL} target="_blank" rel="noreferrer">Ouvrir dans Steam ↗</a>
      </div>

      {state === 'ready' && status?.sign_in_valid && steamChildren.map(c => <ChildPlaytime key={c.id} child={c} />)}
      {state === 'ready' && status?.sign_in_valid && steamChildren.length === 0 && (
        <p className="text-xs text-white/50">Aucun enfant relié à Steam : ajoute un bloc STEAM_CHILD_N_* dans .env.</p>
      )}
    </section>
  )
}

// ─── One child ────────────────────────────────────────────────────────────────

function ChildPlaytime({ child }: { child: ChildSummary }) {
  const [saved, setSaved] = useState<Schedule | null>(null)
  const [draft, setDraft] = useState<Schedule | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const load = useCallback(() => {
    call<Schedule>(`/children/${child.id}/steam/schedule`)
      .then(s => { setSaved(s); setDraft(s) })
      .catch(e => setMessage({ ok: false, text: e.message }))
  }, [child.id])
  useEffect(load, [load])

  const run = (p: Promise<Schedule>, okText: string) => {
    setBusy(true); setMessage(null)
    p.then(s => { setSaved(s); setDraft(s); setMessage({ ok: true, text: okText }) })
      .catch(e => setMessage({ ok: false, text: e.message }))
      .finally(() => setBusy(false))
  }

  if (!draft || !saved) {
    return (
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-3 text-sm text-gray-500">
        {child.name} — {message ? <span className="text-red-500">{message.text}</span> : 'Chargement…'}
      </div>
    )
  }

  const dirty = JSON.stringify(draft.days) !== JSON.stringify(saved.days) || draft.limits_on !== saved.limits_on
  const setDay = (day: number, change: Partial<Day>) =>
    setDraft({ ...draft, days: draft.days.map(d => (d.day === day ? { ...d, ...change } : d)) })

  const save = () => run(
    call<Schedule>(`/children/${child.id}/steam/schedule`, 'PUT', {
      limits_on: draft.limits_on,
      days: draft.days.map((d, i) => ({
        minutes: d.minutes,
        // Unchanged hours are sent as "keep", so a day set with several ranges in Steam
        // is never flattened just because another day was edited.
        hours: JSON.stringify(d.hours) === JSON.stringify(saved.days[i].hours) || d.hours.mode === 'custom'
          ? { mode: 'keep' } : d.hours,
      })),
    }),
    'Enregistré dans Steam.',
  )
  const setToday = (minutes: number | null, text: string) =>
    run(call<Schedule>(`/children/${child.id}/steam/today`, 'PUT', { minutes }), text)

  const today = saved.today
  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-3 flex flex-col gap-3 text-sm">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-gray-800">{child.name}</h3>
        <button className="text-xs text-gray-400 hover:text-gray-600" onClick={load} disabled={busy}>↻ Rafraîchir</button>
      </div>

      {/* Today */}
      <div className="rounded-xl bg-sky-50 border border-sky-200 px-3 py-2 flex flex-col gap-2">
        <div className="text-gray-700">
          <span className="font-semibold">Aujourd'hui ({DAY_NAMES[today.day].toLowerCase()})</span>
          {' : '}{saved.limits_on ? minutesText(today.minutes) : 'pas de limite (limites désactivées)'}
          {saved.limits_on && <span className="text-gray-500"> · {hoursText(saved.days[today.day].hours)}</span>}
          {today.extra && (
            <span className="text-sky-700"> · dont du temps en plus jusqu'à {new Date(today.extra.until).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</span>
          )}
        </div>
        {saved.limits_on && !today.playable && (
          <div className="text-xs text-amber-700">
            ⚠️ Aucune heure autorisée aujourd'hui : {child.name} ne peut pas jouer, même avec des minutes en plus
            (une récompense Steam gagnée aujourd'hui ne servira pas). Change les heures du jour ci-dessous pour l'autoriser.
          </div>
        )}
        {saved.limits_on && today.minutes !== null && (
          <div className="flex flex-wrap gap-2">
            <AddMinutes
              disabled={busy}
              onAdd={n => setToday(Math.min((today.minutes ?? 0) + n, 1440), `+${minutesText(n)} pour aujourd'hui.`)}
            />
            {today.extra && (
              <button
                disabled={busy} onClick={() => setToday(null, 'Temps en plus retiré pour aujourd\'hui.')}
                className="px-3 py-1 rounded-lg bg-gray-200 text-gray-700 hover:bg-gray-300 disabled:opacity-50"
              >
                Retirer le temps en plus
              </button>
            )}
          </div>
        )}
      </div>

      {/* Weekly limits, like Steam's Playtime Limits page */}
      <label className="flex items-center justify-between">
        <span className="font-medium text-gray-700">Limiter le temps de jeu</span>
        <input
          type="checkbox" className="w-5 h-5 accent-sky-500" checked={draft.limits_on}
          onChange={e => setDraft({ ...draft, limits_on: e.target.checked })}
        />
      </label>
      <p className="text-xs text-gray-500 -mt-2">
        Avec une limite de <b>0 min</b>, {child.name} ne joue que le temps gagné en finissant ses listes : chaque
        récompense Steam s'ajoute à la limite du jour, pendant les heures autorisées.
      </p>

      <div className={`flex flex-col divide-y ${draft.limits_on ? '' : 'opacity-40 pointer-events-none'}`}>
        {WEEK_ORDER.map(i => {
          const d = draft.days[i]
          const mode = d.hours.mode
          return (
            <div key={i} className="py-2 flex flex-wrap items-center gap-2">
              <span className={`w-24 font-medium ${i === today.day ? 'text-sky-700' : 'text-gray-700'}`}>
                {DAY_NAMES[i]}{i === today.day ? ' •' : ''}
              </span>
              <select
                className="border rounded-lg px-2 py-1" value={mode}
                onChange={e => {
                  const m = e.target.value
                  setDay(i, { hours: m === 'range' ? { mode: 'range', from: '14:00', to: '20:00' } : m === 'none' ? { mode: 'none' } : m === 'custom' ? saved.days[i].hours : { mode: 'all' } })
                }}
              >
                <option value="all">Toute la journée</option>
                <option value="none">Aucune (pas de jeu)</option>
                <option value="range">De … à …</option>
                {saved.days[i].hours.mode === 'custom' && <option value="custom">Plusieurs plages (réglées dans Steam)</option>}
              </select>
              {d.hours.mode === 'range' && (() => {
                const h = d.hours
                return (
                  <>
                    <select className="border rounded-lg px-2 py-1" value={h.from}
                      onChange={e => setDay(i, { hours: { ...h, from: e.target.value } })}>
                      {TIMES.slice(0, 48).map(t => <option key={t} value={t}>{t}</option>)}
                    </select>
                    <span className="text-gray-400">à</span>
                    <select className="border rounded-lg px-2 py-1" value={h.to}
                      onChange={e => setDay(i, { hours: { ...h, to: e.target.value } })}>
                      {TIMES.slice(1).map(t => <option key={t} value={t}>{t}</option>)}
                    </select>
                  </>
                )
              })()}
              {d.hours.mode === 'custom' && <span className="text-xs text-gray-500">{hoursText(d.hours)}</span>}
              <span className="text-gray-400 ml-auto">Limite</span>
              <select
                className="border rounded-lg px-2 py-1" value={d.minutes === null ? 'none' : String(d.minutes)}
                onChange={e => setDay(i, { minutes: e.target.value === 'none' ? null : Number(e.target.value) })}
              >
                <option value="none">Pas de limite</option>
                {[...new Set([...LIMIT_OPTIONS, ...(d.minutes === null ? [] : [d.minutes])])].sort((a, b) => a - b)
                  .map(m => <option key={m} value={m}>{m === 0 ? '0 min (seulement le temps gagné)' : minutesText(m)}</option>)}
              </select>
            </div>
          )
        })}
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={save} disabled={!dirty || busy}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl font-semibold hover:bg-purple-600 disabled:opacity-40"
        >
          {busy ? 'Envoi à Steam…' : 'Enregistrer dans Steam'}
        </button>
        {dirty && !busy && (
          <button onClick={() => setDraft(saved)} className="px-3 py-2 text-gray-500 hover:text-gray-700">Annuler</button>
        )}
        {message && <span className={`text-xs ${message.ok ? 'text-green-600' : 'text-red-500'}`}>{message.text}</span>}
      </div>
    </div>
  )
}
