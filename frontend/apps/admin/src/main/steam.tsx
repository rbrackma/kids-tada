import { useCallback, useEffect, useState } from 'react'
import { useLanguage, useLocale } from '@kids-tada/i18n'
import { API, ChildSummary } from '../shared'
import { SecretHelp } from '../SecretHelp'
import { call, errorText, HttpError } from '../request'
import { useT, type T } from '../i18n'
import { Check, Field, Note, Rich, RowFold, STATUS_LINK, Section, StatusLine } from '../ui'
import { ByChild, Connection, LinkedSummary, NotSetUp } from './screens'
import { GROUPS, WeekChoice, groupName, useWeekMode } from './week'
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
  problem?: 'never' | 'expired' | 'unreachable' | null
}

// The two modules with the same kind of weekly limits: Steam, and Family Safety (family_safety.tsx).
export type PlaytimeService = { path: string; name: string }
const STEAM: PlaytimeService = { path: 'steam', name: 'Steam' }

// ─── Wording ──────────────────────────────────────────────────────────────────

// Steam counts days from Sunday, the catalogs' day names start on Monday.
const mondayFirst = (day: number) => (day + 6) % 7
const stored = (weekday: number) => (weekday + 1) % 7  // the other way round: 0 = Monday to Steam's number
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
  const language = useLanguage()
  const locale = useLocale()
  const [status, setStatus] = useState<Status | null>(null)
  const [state, setState] = useState<'loading' | 'off' | 'down' | 'ready'>('loading')

  const load = useCallback(() => {
    call<Status>('/steam/status')
      .then(s => { setStatus(s); setState('ready') })
      .catch(e => setState(e instanceof HttpError && e.status === 404 ? 'off' : 'down'))
  }, [])
  useEffect(load, [load])

  if (state === 'off') return <NotSetUp name="Steam" />

  const steamChildren = children.filter(c => status?.configured_children.includes(c.id))
  const connected = state === 'ready' && status?.sign_in_valid === true
  const expires = status?.expires_at ? new Date(status.expires_at).toLocaleDateString(locale) : null

  return (
    <Section icon="🎮" title={<>{t('steam.title')}<ManagedChip control={control} /></>} help={t('steam.help')}>
      <div className="flex flex-col">
      {control.managed !== false && connected && (
        <ByChild children={steamChildren} render={c => <ChildPlaytime child={c} service={STEAM} />} />
      )}
      <Connection
        first={state !== 'loading' && !connected}
        attention={state !== 'loading' && (!connected || steamChildren.length === 0 || control.managed === false)}
        summary={state === 'loading' ? t('common.loading')
          : state === 'down' ? <span className="text-amber-300">{t('steam.down')}</span>
            : connected ? <LinkedSummary children={children} linked={steamChildren} connected={t('steam.connected')} />
              : <span className="text-amber-300">⚠️ {t(status?.problem === 'unreachable' ? 'steam.unreachable' : status?.problem === 'expired' ? 'steam.expired' : 'steam.notConnected')}</span>}
      >
      <StatusLine>
        {connected && (
          <span className="text-green-300">✓ {t('steam.connected')}{status.account_name ? ` (${status.account_name})` : ''}{expires ? ` · ${t('steam.until', { date: expires })}` : ''}</span>
        )}
        <a className={STATUS_LINK} href={`${STEAM_LOGIN_URL}?lang=${language}`} target="_blank" rel="noreferrer">
          {status?.sign_in_valid ? t('steam.reconnect') : t('steam.connect')}
        </a>
        <a className={STATUS_LINK} href={STEAM_FAMILY_URL} target="_blank" rel="noreferrer">{t('steam.open')} ↗</a>
      </StatusLine>
      <div className="mb-3"><SecretHelp what="steam" /></div>
      {connected && <ChildLinks provider="steam" children={children} onChanged={load} />}
      <ManagedBy control={control} />
      </Connection>
      </div>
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
  // Said in the card where the button was tapped.
  const [message, setMessage] = useState<{ ok: boolean; text: string; at?: 'today' } | null>(null)
  const week = useWeekMode(saved, draft, setDraft, { level: sameDays, flatten: oneSetting })

  const load = useCallback(() => {
    call<Schedule>(`/children/${child.id}/${service.path}/schedule`)
      .then(s => { setSaved(s); setDraft(s) })
      .catch(e => setMessage({ ok: false, text: errorText(e, t) }))
  }, [child.id, service.path, t])
  useEffect(load, [load])

  const run = (p: Promise<Schedule>, okText: string, at?: 'today') => {
    setBusy(true); setMessage(null)
    p.then(s => { setSaved(s); setDraft(s); setMessage({ ok: true, text: okText, at }) })
      .catch(e => setMessage({ ok: false, text: errorText(e, t), at }))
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
  const setDays = (group: number[], change: Partial<Day> | 'custom') =>
    setDraft({ ...draft, days: draft.days.map((d, i) => (
      !group.includes(mondayFirst(d.day)) ? d : { ...d, ...(change === 'custom' ? { hours: saved.days[i].hours } : change) }
    )) })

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
    run(call<Schedule>(`/children/${child.id}/${service.path}/today`, 'PUT', { minutes }), text, 'today')

  const today = saved.today
  return (
    <>
    <div className="card mb-3 flex flex-col gap-2 text-sm">
      <div className="flex items-center justify-between">
        <h3 className="text-base font-bold" style={{ color: child.color }}>{child.name}</h3>
        <button className="btn btn-soft !px-3" onClick={load} disabled={busy}>↻ {t('common.refresh')}</button>
      </div>

      {/* Today */}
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
        {message?.at === 'today' && <Note ok={message.ok}>{message.text}</Note>}
    </div>

    {/* The same limits as Steam's Playtime Limits page */}
    <div className="card mb-3 flex flex-col gap-3 text-sm">
      <h3 className="text-base font-bold">{t('week.title')}</h3>
      <Check checked={draft.limits_on} onChange={limits_on => setDraft({ ...draft, limits_on })}>
        <span className="font-semibold">{t('steam.limitPlay')}</span>
      </Check>

      <div className={`flex flex-col gap-3 ${draft.limits_on ? '' : 'opacity-50 pointer-events-none'}`} inert={!draft.limits_on}>
        <WeekChoice mode={week.mode} onChange={week.choose} />
        <div className="flex flex-col divide-y divide-gray-200">
          {GROUPS[week.mode].map(group => {
            const d = draft.days[stored(group[0])]
            const fields = (
              <DayFields
                day={d} service={service} onChange={change => setDays(group, change)}
                custom={saved.days[stored(group[0])].hours.mode === 'custom' && sameDays(saved, group)}
              />
            )
            if (week.mode === 'day') {
              return (
                <RowFold
                  key={group[0]} title={<>{groupName('day', group, t)}{d.day === today.day ? ' •' : ''}</>}
                  summary={<>{minutesText(d.minutes, t)}<span className="block text-xs text-gray-600">{hoursText(d.hours, t)}</span></>}
                >
                  {fields}
                </RowFold>
              )
            }
            return (
              <div key={`${week.mode}${group[0]}`} role="group" aria-label={groupName(week.mode, group, t)} className="py-3 first:pt-0 flex flex-col gap-2">
                <p className="font-semibold">{groupName(week.mode, group, t)}</p>
                {fields}
              </div>
            )
          })}
        </div>
        {draft.days.some(d => d.minutes === 0) && (
          <p className="text-xs text-gray-600">
            <Rich text={t('steam.zeroHelp', { name: child.name, service: service.name })} nodes={{ zero: <b>0 min</b> }} />
          </p>
        )}
      </div>

      <SaveBar
        dirty={dirty} busy={busy} onSave={save} onCancel={() => { week.reset(); setDraft(saved) }} message={message?.at ? null : message}
        label={t(busy ? 'steam.sending' : 'steam.save', { service: service.name })}
      />
    </div>
    </>
  )
}

// ─── The week in one setting, or two (week.tsx) ───────────────────────────────

function sameDays(s: Schedule, group: number[]): boolean {
  const [first, ...others] = group.map(w => s.days[stored(w)])
  return others.every(d => d.minutes === first.minutes && JSON.stringify(d.hours) === JSON.stringify(first.hours))
}

// The group's first day for all of them. Several ranges a day can't be copied (they are only ever
// kept as they are): a day without them is taken, else the whole stretch from first to last.
function oneSetting(s: Schedule, group: number[]): Schedule {
  const days = group.map(w => s.days[stored(w)])
  const { minutes, hours: found } = days.find(d => d.hours.mode !== 'custom') ?? days[0]
  let hours = found
  if (hours.mode === 'custom') {
    const times = hours.ranges.flat().sort()
    hours = { mode: 'range', from: times[0], to: times[times.length - 1] }
  }
  return { ...s, days: s.days.map(d => (group.includes(mondayFirst(d.day)) ? { ...d, minutes, hours } : d)) }
}

function DayFields({ day, service, custom, onChange }: {
  day: Day; service: PlaytimeService
  custom: boolean // several ranges set in the service, which can be kept
  onChange: (change: Partial<Day> | 'custom') => void
}) {
  const t = useT()
  const h = day.hours
  // A time set in the service itself can be between two of ours.
  const times = (list: string[], value: string) => [...new Set([...list, value])].sort().map(time => <option key={time} value={time}>{time}</option>)
  return (
    <div className="flex flex-col gap-2">
      <Field label={t('steam.hoursLabel')}>
        <select
          className="field" value={h.mode}
          onChange={e => {
            const m = e.target.value
            onChange(m === 'custom' ? 'custom' : { hours: m === 'range' ? { mode: 'range', from: '14:00', to: '20:00' } : m === 'none' ? { mode: 'none' } : { mode: 'all' } })
          }}
        >
          <option value="all">{t('steam.optionAll')}</option>
          <option value="none">{t('steam.optionNone')}</option>
          <option value="range">{t('steam.optionRange')}</option>
          {custom && <option value="custom">{t('steam.optionCustom', { service: service.name })}</option>}
        </select>
      </Field>
      {h.mode === 'range' && (
        <div className="flex items-center gap-2">
          <select className="field flex-1" value={h.from} aria-label={t('familyLink.playStart')} onChange={e => onChange({ hours: { ...h, from: e.target.value } })}>
            {times(TIMES.slice(0, 48), h.from)}
          </select>
          <span>{t('limits.to')}</span>
          <select className="field flex-1" value={h.to} aria-label={t('familyLink.playEnd')} onChange={e => onChange({ hours: { ...h, to: e.target.value } })}>
            {times(TIMES.slice(1), h.to)}
          </select>
        </div>
      )}
      <Field label={t('limits.limit')}>
        <select
          className="field" value={day.minutes === null ? 'none' : String(day.minutes)}
          onChange={e => onChange({ minutes: e.target.value === 'none' ? null : Number(e.target.value) })}
        >
          <option value="none">{t('steam.noLimit')}</option>
          {[...new Set([...LIMIT_OPTIONS, ...(day.minutes === null ? [] : [day.minutes])])].sort((a, b) => a - b)
            .map(m => <option key={m} value={m}>{m === 0 ? t('limits.zero') : minutesText(m, t)}</option>)}
        </select>
      </Field>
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
