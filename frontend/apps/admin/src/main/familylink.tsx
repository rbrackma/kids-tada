import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, dayNames } from '../shared'
import { useT, type T } from '../i18n'
import { fr } from '../i18n/fr'
import { Rich } from '../ui'
import { AddMinutes, minutesText } from './steam'

// Family Link's weekly schedule, managed from Admin like Steam's (ADR-0046 follow-up):
// the daily limit for each weekday, plus the bedtime hours (shown only -- still changed
// in the Family Link app). The module keeps the last schedule it synced, so when Google
// can't be reached (an expired cookie...) this still shows the latest known settings,
// with their date, read-only. Admin only: the kiosk never sees this.

type Bedtime = { on: boolean; from: string | null; to: string | null; slot?: string | null } | null
// school: Family Link's school time (same list as bedtime, told apart by the module).
type Day = { day: string; slot: string | null; limited: boolean | null; minutes: number | null; bedtime: Bedtime; school?: Bedtime }
type Schedule = {
  child: string; source: 'live' | 'cache'; error: string | null; error_code?: string | null; synced_at: string
  limits_on: boolean; resets_at: string | null; bedtime_on: boolean | null; days: Day[]
}
type Status = { configured_children: string[]; cookie_valid: boolean | null; detail: string }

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

const WEEK = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
// Bedtime times, every 15 minutes (the current value is always kept in the list).
const TIMES = Array.from({ length: 96 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, '0')}:${String((i % 4) * 15).padStart(2, '0')}`)
const LIMIT_OPTIONS = [0, 15, 30, 45, 60, 75, 90, 105, 120, 130, 150, 180, 210, 240, 300, 360, 480, 600, 720]
const FAMILY_LINK_URL = 'https://familylink.google.com'

function syncedText(iso: string, locale: string): string {
  return new Date(iso).toLocaleString(locale, { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
}

export function FamilyLinkScheduleManager({ children }: { children: ChildSummary[] }) {
  const t = useT()
  const [status, setStatus] = useState<Status | null>(null)
  const [state, setState] = useState<'loading' | 'off' | 'down' | 'ready'>('loading')

  const [checking, setChecking] = useState(false)

  // Asks the module again whether Google still accepts the cookie — after pasting a new one,
  // say, without reloading the page.
  const check = useCallback(() => {
    setChecking(true)
    call<Status>('/familylink/status')
      .then(s => { setStatus(s); setState('ready') })
      .catch(e => setState(e instanceof HttpError && e.status === 404 ? 'off' : 'down'))
      .finally(() => setChecking(false))
  }, [])
  useEffect(check, [check])

  if (state === 'off') return null  // module not set up
  const flChildren = children.filter(c => status?.configured_children.includes(c.id))

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">📱 {t('familyLink.title')}</h2>
      <p className="text-xs text-white/50 mb-3">
        {t('familyLink.help')}
      </p>
      <div className="bg-white/10 rounded-xl px-3 py-2 mb-3 text-xs text-white/80 flex flex-wrap gap-x-3 items-center">
        {state === 'loading' && <span>{t('common.loading')}</span>}
        {state === 'down' && <span className="text-amber-300">{t('familyLink.down')}</span>}
        {state === 'ready' && status?.cookie_valid && <span className="text-green-300">✓ {t('familyLink.connected')}</span>}
        {state === 'ready' && !status?.cookie_valid && (
          <span className="text-amber-300">⚠️ {t('familyLink.expired')}</span>
        )}
        <a className="underline" href={FAMILY_LINK_URL} target="_blank" rel="noreferrer">{t('familyLink.open')} ↗</a>
        <button
          onClick={check} disabled={checking}
          className="ml-auto px-2 py-0.5 rounded-full bg-white/15 hover:bg-white/25 disabled:opacity-60"
          title={t('familyLink.checkHelp')}
        >
          {checking ? '…' : `↻ ${t('familyLink.check')}`}
        </button>
      </div>
      {state === 'ready' && <SessionJournal reloadKey={status} />}
      {state === 'ready' && flChildren.map(c => <ChildSchedule key={c.id} child={c} />)}
    </section>
  )
}

// An older module sends no code: its own sentence then, in French.
function scheduleError(s: Schedule, t: T): string {
  if (s.error_code === 'sign_in_expired' || s.error_code === 'unreachable') return t(`familyLink.error.${s.error_code}`)
  return s.error ?? t('familyLink.error.unreachable')
}

function ChildSchedule({ child }: { child: ChildSummary }) {
  const t = useT()
  const locale = useLocale()
  const [saved, setSaved] = useState<Schedule | null>(null)
  const [draft, setDraft] = useState<Schedule | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const load = useCallback(() => {
    call<Schedule>(`/children/${child.id}/familylink/schedule`)
      .then(s => { setSaved(s); setDraft(s) })
      .catch(e => setMessage({ ok: false, text: e.message }))
  }, [child.id])
  useEffect(load, [load])

  if (!draft || !saved) {
    return (
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-3 text-sm text-gray-500">
        {child.name} — {message ? <span className="text-red-500">{message.text}</span> : t('common.loading')}
      </div>
    )
  }

  const live = saved.source === 'live'
  // Only what changed is sent: a day's limit and/or its bedtime.
  const changes = draft.days.flatMap((d, i) => {
    const s = saved.days[i]
    const change: { day: string; minutes?: number; bedtime?: { from: string; to: string } } = { day: d.day }
    if (d.minutes !== null && d.minutes !== s.minutes) change.minutes = d.minutes
    if (d.bedtime?.from && d.bedtime.to && (d.bedtime.from !== s.bedtime?.from || d.bedtime.to !== s.bedtime?.to)) {
      change.bedtime = { from: d.bedtime.from, to: d.bedtime.to }
    }
    return change.minutes !== undefined || change.bedtime ? [change] : []
  })
  const dirty = changes.length > 0 || draft.limits_on !== saved.limits_on
  const setMinutes = (day: string, minutes: number) =>
    setDraft({ ...draft, days: draft.days.map(d => (d.day === day ? { ...d, minutes } : d)) })
  const setBedtime = (day: string, field: 'from' | 'to', value: string) =>
    setDraft({ ...draft, days: draft.days.map(d => (d.day === day && d.bedtime ? { ...d, bedtime: { ...d.bedtime, [field]: value } } : d)) })

  const save = () => {
    setBusy(true); setMessage(null)
    call<Schedule>(`/children/${child.id}/familylink/schedule`, 'PUT', {
      limits_on: draft.limits_on,
      days: changes,
    })
      .then(s => { setSaved(s); setDraft(s); setMessage({ ok: true, text: t('familyLink.saved') }) })
      .catch(e => setMessage({ ok: false, text: e.message }))
      .finally(() => setBusy(false))
  }

  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-3 flex flex-col gap-3 text-sm">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-gray-800">{child.name}</h3>
        <button className="text-xs text-gray-400 hover:text-gray-600" onClick={load} disabled={busy}>↻ {t('common.refresh')}</button>
      </div>

      <TodayBonus child={child} live={live} />

      <div className={`rounded-xl px-3 py-2 text-xs ${live ? 'bg-green-50 text-green-800 border border-green-200' : 'bg-amber-50 text-amber-800 border border-amber-300'}`}>
        {live
          ? t('familyLink.synced', { date: syncedText(saved.synced_at, locale) })
          : t('familyLink.readOnly', { error: scheduleError(saved, t), date: syncedText(saved.synced_at, locale) })}
      </div>

      <label className="flex items-center justify-between">
        <span className="font-medium text-gray-700">{t('familyLink.dailyLimit')}</span>
        <input
          type="checkbox" className="w-5 h-5 accent-sky-500" checked={draft.limits_on} disabled={!live}
          onChange={e => setDraft({ ...draft, limits_on: e.target.checked })}
        />
      </label>

      <div className={`flex flex-col divide-y ${draft.limits_on ? '' : 'opacity-40'}`}>
        {draft.days.map((d, i) => (
          <div key={d.day} className="py-2 flex flex-wrap items-center gap-2">
            <span className="w-24 font-medium text-gray-700">{dayNames(t)[WEEK.indexOf(d.day)] ?? d.day}</span>
            {/* Shown the way a child reads it, like Steam: when they *can* use the device.
                Family Link stores the opposite — a bedtime per evening, running into the next
                morning (Monday 21:40 → Tuesday 06:30). So a day's play starts when the
                *previous* evening's bedtime ends and stops when this evening's starts;
                changing the start changes yesterday's bedtime end. */}
            <PlayHours days={draft.days} index={i} live={live} onChange={setBedtime} />
            {d.school?.on && d.school.from && d.school.to && (
              <span className="text-xs text-gray-500">{t('familyLink.exceptSchool', { from: d.school.from, to: d.school.to })}</span>
            )}
            <span className="text-gray-400 ml-auto">{t('limits.limit')}</span>
            {d.minutes === null ? (
              <span className="text-xs text-gray-500">{t('limits.notRead')}</span>
            ) : (
              <select
                className="border rounded-lg px-2 py-1" value={d.minutes} disabled={!live || !draft.limits_on}
                onChange={e => setMinutes(d.day, Number(e.target.value))}
              >
                {[...new Set([...LIMIT_OPTIONS, d.minutes])].sort((a, b) => a - b)
                  .map(m => <option key={m} value={m}>{m === 0 ? t('limits.zero') : minutesText(m, t)}</option>)}
              </select>
            )}
          </div>
        ))}
      </div>

      {saved.resets_at && <p className="text-xs text-gray-400">{t('familyLink.resetsAt', { time: saved.resets_at })}</p>}

      <div className="flex items-center gap-2">
        <button
          onClick={save} disabled={!dirty || busy || !live}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl font-semibold hover:bg-purple-600 disabled:opacity-40"
        >
          {busy ? t('familyLink.sending') : t('familyLink.save')}
        </button>
        {dirty && !busy && <button onClick={() => setDraft(saved)} className="px-3 py-2 text-gray-500 hover:text-gray-700">{t('common.cancel')}</button>}
        {message && <span className={`text-xs ${message.ok ? 'text-green-600' : 'text-red-500'}`}>{message.text}</span>}
      </div>
    </div>
  )
}

type Device = { id: string; label: string }

// Extra time today on one device — Family Link's "bonus time", like Steam's "+15 min today".
// Each press is a grant of its own, kept in the module's log.
function TodayBonus({ child, live }: { child: ChildSummary; live: boolean }) {
  const t = useT()
  const [devices, setDevices] = useState<Device[] | null>(null)
  const [device, setDevice] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    if (!live) return
    call<{ devices: Device[] }>(`/children/${child.id}/screen-time/familylink-catalog`)
      .then(c => { setDevices(c.devices); setDevice(d => d || c.devices[0]?.id || '') })
      .catch(() => setDevices([]))
  }, [child.id, live])

  const add = (minutes: number) => {
    const chosen = devices?.find(d => d.id === device)
    if (!chosen) return
    setBusy(true); setMessage(null)
    call('/children/' + child.id + '/familylink/bonus', 'POST', { minutes, device_id: chosen.id, device_label: chosen.label })
      .then(() => setMessage({ ok: true, text: t('familyLink.bonusAdded', { time: minutesText(minutes, t), device: chosen.label }) }))
      .catch(e => setMessage({ ok: false, text: e.message }))
      .finally(() => setBusy(false))
  }

  return (
    <div className="rounded-xl bg-sky-50 border border-sky-200 px-3 py-2 flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2 text-gray-700">
        <span className="font-semibold">{t('familyLink.bonusTitle')}</span>
        {devices && devices.length > 1 && (
          <select className="border rounded-lg px-2 py-1 text-xs" value={device} onChange={e => setDevice(e.target.value)}>
            {devices.map(d => <option key={d.id} value={d.id}>{d.label}</option>)}
          </select>
        )}
        {devices && devices.length === 1 && <span className="text-xs text-gray-500">{t('familyLink.onDevice', { device: devices[0].label })}</span>}
      </div>
      {!live && <p className="text-xs text-amber-700">{t('familyLink.bonusUnavailable')}</p>}
      {live && devices === null && <p className="text-xs text-gray-500">{t('familyLink.loadingDevices')}</p>}
      {live && devices?.length === 0 && <p className="text-xs text-amber-700">{t('familyLink.noDevice', { name: child.name })}</p>}
      {live && !!devices?.length && <AddMinutes disabled={busy || !device} onAdd={add} />}
      {message && <p className={`text-xs ${message.ok ? 'text-green-700' : 'text-red-600'}`}>{message.text}</p>}
    </div>
  )
}

const minutesOf = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5))
const crossesMidnight = (b: Bedtime) => !!(b?.on && b.from && b.to && minutesOf(b.from) > minutesOf(b.to))

// "🎮 can play from [06:30] to [21:40]" for one weekday. Start = yesterday evening's bedtime
// end, end = this evening's bedtime start. A bedtime that doesn't cross midnight (rare) is
// shown as Family Link has it, read-only here.
function PlayHours({ days, index, live, onChange }: {
  days: Day[]; index: number; live: boolean; onChange: (day: string, field: 'from' | 'to', value: string) => void
}) {
  const t = useT()
  const today = days[index]
  const yesterday = days[(index + 6) % 7]
  const tonight = today.bedtime
  const lastNight = yesterday.bedtime
  const tonightOk = !!(tonight?.on && tonight.from && tonight.to && tonight.slot) && crossesMidnight(tonight)
  const lastNightOk = !!(lastNight?.on && lastNight.slot) && crossesMidnight(lastNight)

  if (!tonight?.on && !lastNight?.on) return <span className="text-xs text-gray-500">🎮 {t('familyLink.allDay')}</span>
  if ((tonight?.on && !tonightOk) || (lastNight?.on && !lastNightOk)) {
    return <span className="text-xs text-gray-500">🌙 {t('familyLink.bedtime', { from: tonight?.from ?? '—', to: tonight?.to ?? '—' })}</span>
  }
  const select = (value: string, onPick: (v: string) => void, label: string) => (
    <select className="border rounded px-1 py-0.5" value={value} disabled={!live} aria-label={label}
      onChange={e => onPick(e.target.value)}>
      {[...new Set([...TIMES, value])].sort().map(time => <option key={time} value={time}>{time}</option>)}
    </select>
  )
  return (
    <span className="flex items-center gap-1 text-xs text-gray-600">
      🎮 <Rich
        text={t('familyLink.play')}
        nodes={{
          from: lastNightOk ? select(lastNight!.to!, v => onChange(yesterday.day, 'to', v), t('familyLink.playStart')) : <span>00:00</span>,
          to: tonightOk ? select(tonight!.from!, v => onChange(today.day, 'from', v), t('familyLink.playEnd')) : <span>{t('familyLink.midnight')}</span>,
        }}
      />
    </span>
  )
}

// ─── How long each Google session lived (ADR-0052) ───────────────────────────────
//
// The module writes down every pasted session: its checks, its refreshes and how it ended.
// Shown here so "why does it keep expiring?" has an answer, and the right fix can be picked.

type JournalEvent = { at: string; kind: string; detail: string }
type CookieSessionInfo = {
  id: number; started_at: string; source: string; ended_at: string | null; end_reason: string | null
  lasted_minutes: number; last_ok_at: string | null; refreshable: boolean; cookie_count: number
  rotated: number; psidts_renewed?: number; unchanged: number; refused: number; failed: number; events: JournalEvent[]
}
type Journal = { check_seconds: number; rotate_seconds: number; sessions: CookieSessionInfo[] }

// The journal's words (an event, an end, a source); one this Admin doesn't know shows as it is.
const SESSION = fr.familyLink.session
function word<G extends 'event' | 'end' | 'source'>(group: G, value: string | null, t: T): string {
  if (value === null || !(value in SESSION[group])) return value ?? ''
  return t(`familyLink.session.${group}.${value}` as Parameters<T>[0])
}

function when(iso: string, locale: string): string {
  return new Date(iso).toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function duration(minutes: number, t: T): string {
  if (minutes < 60) return `${minutes} min`
  const h = Math.floor(minutes / 60), m = minutes % 60
  if (h < 48) return m ? `${h} h ${String(m).padStart(2, '0')}` : `${h} h`
  return t('time.daysHours', { days: Math.floor(h / 24), hours: h % 24 })
}

// What the history says about the cause — the hint a parent can act on.
function diagnosis(s: CookieSessionInfo, t: T): string | null {
  if (!s.refreshable) return t('familyLink.session.diagnosis.notRefreshable')
  // Seen on the NAS: Google answers every refresh with SIDCC cookies only, never a new
  // __Secure-1PSIDTS — the copy can't be extended and dies ~2 h after the paste.
  if (s.rotated > 0 && (s.psidts_renewed ?? 0) === 0 && (s.ended_at || s.lasted_minutes >= 30)) return t('familyLink.session.diagnosis.neverRenewed')
  if (s.end_reason === 'rotation-refused' && s.rotated === 0) return t('familyLink.session.diagnosis.refusedAtOnce')
  if (s.end_reason === 'check-failed' && s.rotated > 0) return t('familyLink.session.diagnosis.cutOff')
  if (s.end_reason === 'check-failed' && s.rotated === 0 && s.unchanged === 0) return t('familyLink.session.diagnosis.noRenewal')
  return null
}

function SessionJournal({ reloadKey }: { reloadKey: unknown }) {
  const t = useT()
  const locale = useLocale()
  const [journal, setJournal] = useState<Journal | null>(null)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    call<Journal>('/familylink/sessions').then(setJournal).catch(() => setJournal(null))
  }, [reloadKey])

  if (!journal || journal.sessions.length === 0) return null
  const [now, ...past] = journal.sessions
  const ended = past.filter(s => s.end_reason && s.end_reason !== 'replaced')
  const typical = ended.length ? [...ended].sort((a, b) => a.lasted_minutes - b.lasted_minutes)[Math.floor(ended.length / 2)].lasted_minutes : null

  return (
    <div className="bg-white/10 rounded-xl px-3 py-2 mb-3 text-xs text-white/80 flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-semibold text-white">🕘 {t('familyLink.session.title')}</span>
        {now.ended_at
          ? <span className="text-amber-300">{t('familyLink.session.ended', { duration: duration(now.lasted_minutes, t), reason: word('end', now.end_reason, t) })}</span>
          : <span className="text-green-300">{t('familyLink.session.active', { duration: duration(now.lasted_minutes, t) })}{now.last_ok_at && <> · {t('familyLink.session.lastOk', { when: when(now.last_ok_at, locale) })}</>}</span>}
        <span>{t('familyLink.session.renewed', { count: now.psidts_renewed ?? 0, total: now.rotated })}{now.refused ? `, ${t('familyLink.session.refused', { count: now.refused })}` : ''}</span>
        {typical !== null && <span className="text-white/60">· {t('familyLink.session.typical', { duration: duration(typical, t) })}</span>}
        <button onClick={() => setOpen(o => !o)} className="ml-auto underline" aria-expanded={open}>
          {open ? t('familyLink.session.hide') : t('familyLink.session.show', { count: journal.sessions.length })}
        </button>
      </div>
      {diagnosis(now, t) && <p className="text-amber-200">💡 {diagnosis(now, t)}</p>}
      {open && (
        <div className="flex flex-col gap-2">
          <p className="text-white/60">
            {t('familyLink.session.rhythm', {
              check: Math.round(journal.check_seconds / 60), renew: Math.round(journal.rotate_seconds / 60),
            })}
          </p>
          {journal.sessions.map(s => (
            <div key={s.id} className="bg-black/20 rounded-lg px-2 py-1.5">
              <div className="flex flex-wrap gap-x-2">
                <span className="font-semibold text-white">{when(s.started_at, locale)}</span>
                <span>({word('source', s.source, t)}, {t('familyLink.session.cookies', { count: s.cookie_count })})</span>
                <span>— {s.ended_at ? t('familyLink.session.lasted', { duration: duration(s.lasted_minutes, t), reason: word('end', s.end_reason, t) })
                  : t('familyLink.session.active', { duration: duration(s.lasted_minutes, t) })}</span>
                <span className="text-white/60">· 🔄 {s.psidts_renewed ?? 0}/{s.rotated} · {t('familyLink.session.refused', { count: s.refused })} · {t('familyLink.session.errors', { count: s.failed })}</span>
              </div>
              <ul className="mt-1 text-white/70">
                {s.events.map((e, i) => (
                  <li key={i}>{when(e.at, locale)} — {word('event', e.kind, t)}{e.detail ? ` (${e.detail})` : ''}</li>
                ))}
              </ul>
              {s !== now && diagnosis(s, t) && <p className="text-amber-200 mt-1">💡 {diagnosis(s, t)}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
