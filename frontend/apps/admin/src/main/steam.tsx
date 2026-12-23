import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, dayNames } from '../shared'
import { SecretHelp } from '../SecretHelp'
import { useT, type T } from '../i18n'
import { Check, Field, Note, Rich, RowFold, STATUS_LINK, Section, StatusLine } from '../ui'
import { ChildLinks } from './child_links'
import { ManagedBy, ManagedChip, type SystemControl } from './managed_by'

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
  // `locked`: Family Safety only (a parent locked the PC, ADR-0066).
  today: { day: number; minutes: number | null; playable: boolean; locked?: boolean; extra: { minutes: number | null; until: string } | null }
}
type Status = {
  configured_children: string[]; signed_in: boolean; sign_in_valid: boolean | null
  account_name: string | null; expires_at: string | null; detail: string
}

// The two modules with the same kind of weekly limits: Steam, and Windows (family_safety.tsx).
export type PlaytimeService = { path: string; name: string }
const STEAM: PlaytimeService = { path: 'steam', name: 'Steam' }

export class HttpError extends Error { constructor(public status: number, message: string) { super(message) } }

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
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

// Steam counts days from Sunday, the catalogs' day names start on Monday.
const mondayFirst = (day: number) => (day + 6) % 7
const WEEK_ORDER = [1, 2, 3, 4, 5, 6, 0]  // shown Monday first; stored Sunday first, like Steam
const TIMES = Array.from({ length: 49 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`)
// 0 = no play time of its own: the child plays only what they earn with their lists
// (each Steam reward adds to today's limit, ADR-0048).
const LIMIT_OPTIONS = [0, 15, 30, 45, 60, 75, 90, 105, 120, 150, 180, 210, 240, 300, 360, 480, 600, 720]
const STEAM_FAMILY_URL = 'https://store.steampowered.com/account/familymanagement'
// The module's own sign-in page, on the same machine as this Admin.
const STEAM_LOGIN_URL = `${window.location.protocol}//${window.location.hostname}:8005/admin/login`

export function minutesText(m: number | null, t: T): string {
  if (m === null) return t('time.noLimit')
  const h = Math.floor(m / 60), r = m % 60
  if (!h) return `${r} min`
  return r ? `${h} h ${String(r).padStart(2, '0')}` : `${h} h`
}

// "+15 min / +30 min / +1 h today", plus a box for any number of minutes. Shared by
// Steam and Family Link.
export function AddMinutes({ onAdd, disabled }: { onAdd: (minutes: number) => void; disabled?: boolean }) {
  const t = useT()
  const [own, setOwn] = useState('')
  const value = Number(own)
  const valid = Number.isInteger(value) && value >= 1 && value <= 720
  const add = () => { if (valid) { onAdd(value); setOwn('') } }
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-3 gap-2">
        {[15, 30, 60].map(n => (
          <button key={n} disabled={disabled} onClick={() => onAdd(n)} className="btn btn-main !px-2">+{minutesText(n, t)}</button>
        ))}
      </div>
      <div className="flex gap-2">
        <input
          type="number" inputMode="numeric" min={1} max={720} step={1} placeholder={t('limits.addLabel')}
          value={own} onChange={e => setOwn(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') add() }}
          className="field flex-1" aria-label={t('limits.addLabel')} disabled={disabled}
        />
        <button disabled={disabled || !valid} onClick={add} className="btn btn-main shrink-0">+{valid ? minutesText(value, t) : '…'}</button>
      </div>
    </div>
  )
}

function hoursText(h: Hours, t: T): string {
  if (h.mode === 'all') return t('steam.hoursAll')
  if (h.mode === 'none') return t('steam.hoursNone')
  if (h.mode === 'range') return t('steam.hoursRange', { from: h.from, to: h.to })
  return h.ranges.map(([a, b]) => `${a}–${b}`).join(', ')
}

// ─── Manager ──────────────────────────────────────────────────────────────────

export function SteamPlaytimeManager({ children, control }: { children: ChildSummary[]; control: SystemControl }) {
  const t = useT()
  const locale = useLocale()
  const [status, setStatus] = useState<Status | null>(null)
  const [state, setState] = useState<'loading' | 'off' | 'down' | 'ready'>('loading')

  const load = useCallback(() => {
    call<Status>('/steam/status')
      .then(s => { setStatus(s); setState('ready') })
      .catch(e => setState(e instanceof HttpError && e.status === 404 ? 'off' : 'down'))
  }, [])
  useEffect(load, [load])

  if (state === 'off') return null  // module not set up: nothing to show (Admin's module panel says how)

  const steamChildren = children.filter(c => status?.configured_children.includes(c.id))
  const expires = status?.expires_at ? new Date(status.expires_at).toLocaleDateString(locale) : null

  return (
    <Section fold="steam" icon="🎮" title={<>{t('steam.title')}<ManagedChip control={control} /></>} help={t('steam.help')}>
      {/* First: until a child has an account here, nothing below is about them. */}
      {state === 'ready' && status?.sign_in_valid && <ChildLinks provider="steam" children={children} onChanged={load} />}
      <ManagedBy control={control} />
      <StatusLine>
        {state === 'loading' && <span>{t('common.loading')}</span>}
        {state === 'down' && <span className="text-amber-300">{t('steam.down')}</span>}
        {state === 'ready' && status?.sign_in_valid && (
          <span className="text-green-300">✓ {t('steam.connected')}{status.account_name ? ` (${status.account_name})` : ''}{expires ? ` · ${t('steam.until', { date: expires })}` : ''}</span>
        )}
        {state === 'ready' && !status?.sign_in_valid && (
          <span className="text-amber-300">⚠️ {t('steam.notConnected')}{status?.detail ? ` (${status.detail})` : ''}</span>
        )}
        <a className={STATUS_LINK} href={STEAM_LOGIN_URL} target="_blank" rel="noreferrer">
          {status?.sign_in_valid ? t('steam.reconnect') : t('steam.connect')}
        </a>
        <a className={STATUS_LINK} href={STEAM_FAMILY_URL} target="_blank" rel="noreferrer">{t('steam.open')} ↗</a>
      </StatusLine>
      <div className="mb-3"><SecretHelp what="steam" /></div>

      {control.managed !== false && state === 'ready' && status?.sign_in_valid && steamChildren.map(c => <ChildPlaytime key={c.id} child={c} service={STEAM} />)}
    </Section>
  )
}

// ─── One child ────────────────────────────────────────────────────────────────

export function ChildPlaytime({ child, service }: { child: ChildSummary; service: PlaytimeService }) {
  const t = useT()
  const locale = useLocale()
  const [saved, setSaved] = useState<Schedule | null>(null)
  const [draft, setDraft] = useState<Schedule | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const load = useCallback(() => {
    call<Schedule>(`/children/${child.id}/${service.path}/schedule`)
      .then(s => { setSaved(s); setDraft(s) })
      .catch(e => setMessage({ ok: false, text: e.message }))
  }, [child.id, service.path])
  useEffect(load, [load])

  const run = (p: Promise<Schedule>, okText: string) => {
    setBusy(true); setMessage(null)
    p.then(s => { setSaved(s); setDraft(s); setMessage({ ok: true, text: okText }) })
      .catch(e => setMessage({ ok: false, text: e.message }))
      .finally(() => setBusy(false))
  }

  if (!draft || !saved) {
    return (
      <div className="card mb-3 text-sm">
        {child.name} — {message ? <span className="text-red-700">{message.text}</span> : t('common.loading')}
      </div>
    )
  }

  const dirty = JSON.stringify(draft.days) !== JSON.stringify(saved.days) || draft.limits_on !== saved.limits_on
  const setDay = (day: number, change: Partial<Day>) =>
    setDraft({ ...draft, days: draft.days.map(d => (d.day === day ? { ...d, ...change } : d)) })

  const save = () => run(
    call<Schedule>(`/children/${child.id}/${service.path}/schedule`, 'PUT', {
      limits_on: draft.limits_on,
      days: draft.days.map((d, i) => ({
        minutes: d.minutes,
        // Unchanged hours are sent as "keep", so a day set with several ranges there
        // is never flattened just because another day was edited.
        hours: JSON.stringify(d.hours) === JSON.stringify(saved.days[i].hours) || d.hours.mode === 'custom'
          ? { mode: 'keep' } : d.hours,
      })),
    }),
    t('steam.saved', { service: service.name }),
  )
  const setToday = (minutes: number | null, text: string) =>
    run(call<Schedule>(`/children/${child.id}/${service.path}/today`, 'PUT', { minutes }), text)

  const today = saved.today
  return (
    <div className="card mb-3 flex flex-col gap-3 text-sm">
      <div className="flex items-center justify-between">
        <h3 className="text-base font-bold" style={{ color: child.color }}>{child.name}</h3>
        <button className="btn btn-soft !px-3" onClick={load} disabled={busy}>↻ {t('common.refresh')}</button>
      </div>

      {/* Today */}
      <div className="rounded-xl bg-sky-50 border border-sky-200 p-3 flex flex-col gap-2">
        <p>
          <span className="font-semibold">
            {t('steam.todayIs', { day: t('lists.dayNames').split(',')[mondayFirst(today.day)] })}
          </span>
          {' — '}{saved.limits_on ? minutesText(today.minutes, t) : t('steam.limitsOff')}
          {saved.limits_on && ` · ${hoursText(saved.days[today.day].hours, t)}`}
          {today.extra && (
            <span className="text-sky-800"> · {t('steam.extraUntil', {
              time: new Date(today.extra.until).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }),
            })}</span>
          )}
        </p>
        {!saved.limits_on && <p className="text-amber-800">{t('steam.limitsOffHelp', { service: service.name })}</p>}
        {today.locked && <p className="text-amber-800">🔒 {t('steam.locked', { service: service.name })}</p>}
        {saved.limits_on && !today.playable && (
          <p className="text-amber-800">⚠️ {t('steam.notPlayable', { name: child.name, service: service.name })}</p>
        )}
        {saved.limits_on && today.minutes !== null && (
          <>
            <AddMinutes
              disabled={busy}
              onAdd={n => setToday(Math.min((today.minutes ?? 0) + n, 1440), t('steam.added', { time: minutesText(n, t) }))}
            />
            {today.extra && (
              <button disabled={busy} onClick={() => setToday(null, t('steam.extraRemoved'))} className="btn btn-soft">{t('steam.removeExtra')}</button>
            )}
          </>
        )}
      </div>

      {/* Weekly limits, like Steam's Playtime Limits page: a line per day, opened to change it */}
      <Check checked={draft.limits_on} onChange={limits_on => setDraft({ ...draft, limits_on })}>
        <span className="font-semibold">{t('steam.limitPlay')}</span>
      </Check>
      <p className="text-xs text-gray-600 -mt-2">
        <Rich text={t('steam.zeroHelp', { name: child.name, service: service.name })} nodes={{ zero: <b>0 min</b> }} />
      </p>

      <div className={`flex flex-col divide-y divide-gray-200 ${draft.limits_on ? '' : 'opacity-50 pointer-events-none'}`}>
        {WEEK_ORDER.map(i => {
          const d = draft.days[i]
          const h = d.hours
          return (
            <RowFold
              key={i} title={<>{dayNames(t)[mondayFirst(i)]}{i === today.day ? ' •' : ''}</>}
              summary={<>{minutesText(d.minutes, t)}<span className="block text-xs text-gray-600">{hoursText(h, t)}</span></>}
            >
              <div className="flex flex-col gap-2">
                <Field label={t('steam.hoursLabel')}>
                  <select
                    className="field" value={h.mode}
                    onChange={e => {
                      const m = e.target.value
                      setDay(i, { hours: m === 'range' ? { mode: 'range', from: '14:00', to: '20:00' } : m === 'none' ? { mode: 'none' } : m === 'custom' ? saved.days[i].hours : { mode: 'all' } })
                    }}
                  >
                    <option value="all">{t('steam.optionAll')}</option>
                    <option value="none">{t('steam.optionNone')}</option>
                    <option value="range">{t('steam.optionRange')}</option>
                    {saved.days[i].hours.mode === 'custom' && <option value="custom">{t('steam.optionCustom', { service: service.name })}</option>}
                  </select>
                </Field>
                {h.mode === 'range' && (
                  <div className="flex items-center gap-2">
                    <select className="field flex-1" value={h.from} aria-label={t('familyLink.playStart')} onChange={e => setDay(i, { hours: { ...h, from: e.target.value } })}>
                      {TIMES.slice(0, 48).map(time => <option key={time} value={time}>{time}</option>)}
                    </select>
                    <span>{t('limits.to')}</span>
                    <select className="field flex-1" value={h.to} aria-label={t('familyLink.playEnd')} onChange={e => setDay(i, { hours: { ...h, to: e.target.value } })}>
                      {TIMES.slice(1).map(time => <option key={time} value={time}>{time}</option>)}
                    </select>
                  </div>
                )}
                <Field label={t('limits.limit')}>
                  <select
                    className="field" value={d.minutes === null ? 'none' : String(d.minutes)}
                    onChange={e => setDay(i, { minutes: e.target.value === 'none' ? null : Number(e.target.value) })}
                  >
                    <option value="none">{t('steam.noLimit')}</option>
                    {[...new Set([...LIMIT_OPTIONS, ...(d.minutes === null ? [] : [d.minutes])])].sort((a, b) => a - b)
                      .map(m => <option key={m} value={m}>{m === 0 ? t('limits.zero') : minutesText(m, t)}</option>)}
                  </select>
                </Field>
              </div>
            </RowFold>
          )
        })}
      </div>

      <SaveBar
        dirty={dirty} busy={busy} onSave={save} onCancel={() => setDraft(saved)} message={message}
        label={t(busy ? 'steam.sending' : 'steam.save', { service: service.name })}
      />
    </div>
  )
}

// Save and cancel, with what came of it. Shared by the three weekly limits.
export function SaveBar({ dirty, busy, onSave, onCancel, message, label }: {
  dirty: boolean; busy: boolean; onSave: () => void; onCancel: () => void
  message: { ok: boolean; text: string } | null; label: string
}) {
  const t = useT()
  return (
    <div className="flex flex-col gap-2">
      {message && <Note ok={message.ok}>{message.text}</Note>}
      <div className="flex gap-2">
        <button onClick={onSave} disabled={!dirty || busy} className="btn btn-main flex-1">{label}</button>
        {dirty && !busy && <button onClick={onCancel} className="btn btn-soft">{t('common.cancel')}</button>}
      </div>
    </div>
  )
}
