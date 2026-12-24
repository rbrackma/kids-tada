import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, dayNames, sendDelete } from '../shared'
import { SecretHelp } from '../SecretHelp'
import { call, errorText, HttpError } from '../request'
import { useT, type T } from '../i18n'
import { fr } from '../i18n/fr'
import { Check, DeleteAllButton, DeleteButton, Field, Note, RowFold, STATUS_LINK, Section, StatusLine } from '../ui'
import { AddMinutes, SaveBar, minutesText } from './steam'
import { ChildLinks } from './child_links'
import { AppLimits } from './familylink_apps'
import { ByChild, Connection, LinkedSummary, NotSetUp } from './screens'
import { GROUPS, WeekChoice, groupName, useWeekMode } from './week'
import { ManagedBy, ManagedChip, type SystemControl } from './managed_by'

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

const WEEK = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
// Bedtime times, every 15 minutes (the current value is always kept in the list).
const TIMES = Array.from({ length: 96 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, '0')}:${String((i % 4) * 15).padStart(2, '0')}`)
const LIMIT_OPTIONS = [0, 15, 30, 45, 60, 75, 90, 105, 120, 130, 150, 180, 210, 240, 300, 360, 480, 600, 720]
const RENEW_GUIDE = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/enable-familylink.md#renew-the-cookie-when-it-expires'
const FAMILY_LINK_URL = 'https://familylink.google.com'

function syncedText(iso: string, locale: string): string {
  return new Date(iso).toLocaleString(locale, { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
}

export function FamilyLinkScheduleManager({ children, control }: { children: ChildSummary[]; control: SystemControl }) {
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

  if (state === 'off') return <NotSetUp name="Family Link" />
  const connected = state === 'ready' && status?.cookie_valid === true
  const flChildren = children.filter(c => status?.configured_children.includes(c.id))

  return (
    <Section icon="📱" title={<>{t('familyLink.title')}<ManagedChip control={control} /></>} help={t('familyLink.help')}>
      <div className="flex flex-col">
      {/* Without a sign-in too: the last settings known, read-only. */}
      {control.managed !== false && state === 'ready' && <ByChild children={flChildren} render={c => <><ChildSchedule child={c} />{connected && <AppLimits child={c} />}</>} />}
      <Connection
        first={state !== 'loading' && !connected}
        attention={state !== 'loading' && (!connected || flChildren.length === 0 || control.managed === false)}
        summary={state === 'loading' ? t('common.loading')
          : state === 'down' ? <span className="text-amber-300">{t('familyLink.down')}</span>
            : connected ? <LinkedSummary children={children} linked={flChildren} connected={t('familyLink.connected')} />
              : <span className="text-amber-300">⚠️ {t('familyLink.expired')}</span>}
      >
      <StatusLine>
        {state === 'ready' && !status?.cookie_valid && (
          <a className={STATUS_LINK} href={RENEW_GUIDE} target="_blank" rel="noreferrer">📖 {t('familyLink.howToConnect')} ↗</a>
        )}
        <button onClick={check} disabled={checking} className={STATUS_LINK} title={t('familyLink.checkHelp')}>
          {checking ? '…' : `↻ ${t('familyLink.check')}`}
        </button>
        <a className={STATUS_LINK} href={FAMILY_LINK_URL} target="_blank" rel="noreferrer">{t('familyLink.open')} ↗</a>
      </StatusLine>
      <div className="mb-3"><SecretHelp what="familylink" /></div>
      {connected && <ChildLinks provider="family_link" children={children} onChanged={check} />}
      <ManagedBy control={control} />
      {state === 'ready' && <SessionJournal reloadKey={status} />}
      </Connection>
      </div>
    </Section>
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
  const week = useWeekMode(saved, draft, setDraft, { level: sameDays, flatten: oneSetting })

  const load = useCallback(() => {
    call<Schedule>(`/children/${child.id}/familylink/schedule`)
      .then(s => { setSaved(s); setDraft(s) })
      .catch(e => setMessage({ ok: false, text: errorText(e, t) }))
  }, [child.id, t])
  useEffect(load, [load])

  if (!draft || !saved) {
    return (
      <div className="card mb-3 text-sm">
        {child.name} — {message ? <span className="text-red-700">{message.text}</span> : t('common.loading')}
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

  const save = () => {
    setBusy(true); setMessage(null)
    call<Schedule>(`/children/${child.id}/familylink/schedule`, 'PUT', {
      limits_on: draft.limits_on,
      days: changes,
    })
      .then(s => { setSaved(s); setDraft(s); setMessage({ ok: true, text: t('familyLink.saved') }) })
      .catch(e => setMessage({ ok: false, text: errorText(e, t) }))
      .finally(() => setBusy(false))
  }

  return (
    <>
    <div className="card mb-3 flex flex-col gap-3 text-sm">
      <div className="flex items-center justify-between">
        <h3 className="text-base font-bold" style={{ color: child.color }}>{child.name}</h3>
        <button className="btn btn-soft !px-3" onClick={load} disabled={busy}>↻ {t('common.refresh')}</button>
      </div>

      <TodayBonus child={child} live={live} />

      <p className={`rounded-xl px-3 py-2 ${live ? 'bg-green-50 text-green-900' : 'bg-amber-50 text-amber-900 border border-amber-300'}`}>
        {live
          ? t('familyLink.synced', { date: syncedText(saved.synced_at, locale) })
          : t('familyLink.readOnly', { error: scheduleError(saved, t), date: syncedText(saved.synced_at, locale) })}
      </p>
    </div>

    <div className="card mb-3 flex flex-col gap-3 text-sm">
      <h3 className="text-base font-bold">{t('week.title')}</h3>
      <Check checked={draft.limits_on} disabled={!live} onChange={limits_on => setDraft({ ...draft, limits_on })}>
        <span className="font-semibold">{t('familyLink.dailyLimit')}</span>
      </Check>

      <WeekChoice mode={week.mode} onChange={week.choose} />
      <div className="flex flex-col divide-y divide-gray-200">
        {GROUPS[week.mode].map(group => {
          const days = at(draft.days, group)
          if (days.length === 0) return null
          const fields = <DayFields days={draft.days} group={group} live={live} limitsOn={draft.limits_on} onChange={next => setDraft({ ...draft, days: next })} />
          if (week.mode === 'day') {
            const [i] = days
            const d = draft.days[i]
            return (
              <RowFold
                key={d.day} title={groupName('day', group, t)}
                summary={<>
                  {d.minutes === null ? t('limits.notRead') : minutesText(d.minutes, t)}
                  <span className="block text-xs text-gray-600">{playHoursText(draft.days, i, t)}</span>
                </>}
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

      {saved.resets_at && <p className="text-xs text-gray-600">{t('familyLink.resetsAt', { time: saved.resets_at })}</p>}

      <SaveBar
        dirty={dirty && live} busy={busy} onSave={save} onCancel={() => { week.reset(); setDraft(saved) }} message={message}
        label={busy ? t('familyLink.sending') : t('familyLink.save')}
      />
    </div>
    </>
  )
}

type Device = { id: string; label: string }

// Extra time today on one device — Family Link's "bonus time", like Steam's "+15 min today".
// Each press is a grant of its own, kept in the module's log.
export function TodayBonus({ child, live, onGiven }: { child: ChildSummary; live: boolean; onGiven?: () => void }) {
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
      .then(() => { setMessage({ ok: true, text: t('familyLink.bonusAdded', { time: minutesText(minutes, t), device: chosen.label }) }); onGiven?.() })
      .catch(e => setMessage({ ok: false, text: errorText(e, t) }))
      .finally(() => setBusy(false))
  }

  return (
    <div className="rounded-xl bg-sky-50 border border-sky-200 p-3 flex flex-col gap-2">
      <p className="font-semibold">
        {t('familyLink.bonusTitle')}
        {devices?.length === 1 && <span className="font-normal"> {t('familyLink.onDevice', { device: devices[0].label })}</span>}
      </p>
      {devices && devices.length > 1 && (
        <select className="field" value={device} aria-label={t('screenTime.device')} onChange={e => setDevice(e.target.value)}>
          {devices.map(d => <option key={d.id} value={d.id}>{d.label}</option>)}
        </select>
      )}
      {!live && <p className="text-amber-800">{t('familyLink.bonusUnavailable')}</p>}
      {live && devices === null && <p>{t('familyLink.loadingDevices')}</p>}
      {live && devices?.length === 0 && <p className="text-amber-800">{t('familyLink.noDevice', { name: child.name })}</p>}
      {live && !!devices?.length && <AddMinutes disabled={busy || !device} onAdd={add} />}
      {message && <Note ok={message.ok}>{message.text}</Note>}
    </div>
  )
}

const minutesOf = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5))
const crossesMidnight = (b: Bedtime) => !!(b?.on && b.from && b.to && minutesOf(b.from) > minutesOf(b.to))

// The play hours of one weekday. Start = yesterday evening's bedtime end, end = this evening's
// bedtime start. A bedtime that doesn't cross midnight (rare) is shown as Family Link has it.
function playHours(days: Day[], index: number) {
  const today = days[index]
  const yesterday = days[(index + 6) % 7]
  const tonight = today.bedtime
  const lastNight = yesterday.bedtime
  const tonightOk = !!(tonight?.on && tonight.from && tonight.to && tonight.slot) && crossesMidnight(tonight)
  const lastNightOk = !!(lastNight?.on && lastNight.slot) && crossesMidnight(lastNight)
  return {
    today, yesterday, tonight,
    allDay: !tonight?.on && !lastNight?.on,
    odd: (!!tonight?.on && !tonightOk) || (!!lastNight?.on && !lastNightOk),
    // Null: that end is midnight, and there is no bedtime to change.
    from: lastNightOk ? lastNight!.to! : null,
    to: tonightOk ? tonight!.from! : null,
  }
}

function playHoursText(days: Day[], index: number, t: T): string {
  const h = playHours(days, index)
  if (h.allDay) return t('familyLink.allDay')
  if (h.odd) return t('familyLink.bedtime', { from: h.tonight?.from ?? '—', to: h.tonight?.to ?? '—' })
  return `${h.from ?? '00:00'} – ${h.to ?? '24:00'}`
}

// ─── The week in one setting, or two (week.tsx) ───────────────────────────────

// Where these weekdays are in the account's own list.
const at = (days: Day[], group: number[]) => group.map(w => days.findIndex(d => d.day === WEEK[w])).filter(i => i >= 0)
const allEqual = (values: (string | number | null)[]) => new Set(values.filter(v => v !== null)).size <= 1
const firstKnown = <V,>(values: (V | null)[]): V | null => values.find(v => v !== null) ?? null

// Days without a bedtime, or with an unread limit, can't be given one here: they don't count.
function sameDays(s: Schedule, group: number[]): boolean {
  const days = at(s.days, group)
  const hours = days.map(i => playHours(s.days, i))
  return allEqual(days.map(i => s.days[i].minutes)) && allEqual(hours.map(h => h.from)) && allEqual(hours.map(h => h.to))
}

type Setting = { from?: string | null; to?: string | null; minutes?: number | null }

// Shown the way a child reads it, like Steam: when they *can* use the device. Family Link stores the
// opposite — a bedtime per evening, running into the next morning (Monday 21:40 → Tuesday 06:30). So a
// day's play starts when the *previous* evening's bedtime ends and stops when this evening's starts;
// changing the start changes yesterday's bedtime end.
function setGroup(days: Day[], group: number[], { from, to, minutes }: Setting): Day[] {
  const next = days.map(d => ({ ...d }))
  for (const i of at(days, group)) {
    const h = playHours(days, i)
    const evening = (index: number, change: Partial<NonNullable<Bedtime>>) => { next[index].bedtime = { ...next[index].bedtime!, ...change } }
    if (from != null && h.from !== null) evening((i + 6) % 7, { to: from })
    if (to != null && h.to !== null) evening(i, { from: to })
    if (minutes != null && next[i].minutes !== null) next[i].minutes = minutes
  }
  return next
}

function groupSetting(days: Day[], group: number[]) {
  const hours = at(days, group).map(i => playHours(days, i))
  return { from: firstKnown(hours.map(h => h.from)), to: firstKnown(hours.map(h => h.to)), minutes: firstKnown(at(days, group).map(i => days[i].minutes)) }
}

const oneSetting = (s: Schedule, group: number[]): Schedule => ({ ...s, days: setGroup(s.days, group, groupSetting(s.days, group)) })

function DayFields({ days, group, live, limitsOn, onChange }: {
  days: Day[]; group: number[]; live: boolean; limitsOn: boolean; onChange: (days: Day[]) => void
}) {
  const t = useT()
  const indexes = at(days, group)
  const { from, to, minutes } = groupSetting(days, group)
  const change = (setting: Setting) => onChange(setGroup(days, group, setting))
  const name = (i: number) => dayNames(t)[WEEK.indexOf(days[i].day)]
  // Their hours stay what they are: said by name, as the fields don't speak for them.
  const apart = indexes.filter(i => { const h = playHours(days, i); return h.from !== from || h.to !== to })
  const school = indexes.filter(i => days[i].school?.on && days[i].school?.from && days[i].school?.to)
  const select = (value: string | null, midnight: string, onPick: (v: string) => void) => (
    value === null ? <span className="field !bg-gray-100 flex items-center min-h-[2.75rem] rounded-xl">{midnight}</span> : (
      <select className="field" value={value} disabled={!live} onChange={e => onPick(e.target.value)}>
        {[...new Set([...TIMES, value])].sort().map(time => <option key={time} value={time}>{time}</option>)}
      </select>
    )
  )
  return (
    <div className="flex flex-col gap-2">
      {from === null && to === null ? <p className="text-gray-700">{playHoursText(days, indexes[0], t)}</p> : (
        <div className="grid grid-cols-2 gap-2">
          <Field label={t('familyLink.playStart')}>{select(from, '00:00', v => change({ from: v }))}</Field>
          <Field label={t('familyLink.playEnd')}>{select(to, t('familyLink.midnight'), v => change({ to: v }))}</Field>
        </div>
      )}
      {apart.length > 0 && (
        <p className="text-gray-700">{t('week.apart')} {apart.map(i => `${name(i)} ${playHoursText(days, i, t)}`).join(' · ')}</p>
      )}
      {school.length > 0 && (group.length === 1
        ? <p className="text-gray-700">{t('familyLink.exceptSchool', { from: days[school[0]].school!.from!, to: days[school[0]].school!.to! })}</p>
        : <p className="text-gray-700">{t('week.exceptSchool')}</p>)}
      {minutes !== null && (
        <Field label={t('limits.limit')}>
          <select className="field" value={minutes} disabled={!live || !limitsOn} onChange={e => change({ minutes: Number(e.target.value) })}>
            {[...new Set([...LIMIT_OPTIONS, minutes])].sort((a, b) => a - b)
              .map(m => <option key={m} value={m}>{m === 0 ? t('limits.zero') : minutesText(m, t)}</option>)}
          </select>
        </Field>
      )}
    </div>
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
  const [failed, setFailed] = useState(false)

  const load = useCallback(
    () => call<Journal>('/familylink/sessions').then(setJournal).catch(() => setJournal(null)), [],
  )
  useEffect(() => { load() }, [load, reloadKey])

  if (!journal || journal.sessions.length === 0) return null
  const [now, ...past] = journal.sessions
  const ended = past.filter(s => s.end_reason && s.end_reason !== 'replaced')
  const typical = ended.length ? [...ended].sort((a, b) => a.lasted_minutes - b.lasted_minutes)[Math.floor(ended.length / 2)].lasted_minutes : null

  // The session in use stays: only the past ones can go (ADR-0067).
  const deletable = (s: CookieSessionInfo) => s !== now || s.ended_at !== null
  const remove = (path: string) => {
    setFailed(false)
    return sendDelete(`/familylink/sessions/${path}`).then(load).catch(() => setFailed(true))
  }

  return (
    <div className="card !py-1 text-sm">
      <RowFold
        title={`🕘 ${t('familyLink.session.title')}`}
        action={journal.sessions.some(deletable) && <DeleteAllButton onDelete={() => remove('history')} />}
        summary={now.ended_at
          ? <span className="text-amber-800">{t('familyLink.session.ended', { duration: duration(now.lasted_minutes, t), reason: word('end', now.end_reason, t) })}</span>
          : <span className="text-green-800">{t('familyLink.session.active', { duration: duration(now.lasted_minutes, t) })}</span>}
      >
        <div className="flex flex-col gap-3">
          <p>
            {now.last_ok_at && !now.ended_at && <>{t('familyLink.session.lastOk', { when: when(now.last_ok_at, locale) })} · </>}
            {t('familyLink.session.renewed', { count: now.psidts_renewed ?? 0, total: now.rotated })}
            {now.refused ? `, ${t('familyLink.session.refused', { count: now.refused })}` : ''}
            {typical !== null && ` · ${t('familyLink.session.typical', { duration: duration(typical, t) })}`}
          </p>
          {diagnosis(now, t) && <p className="text-amber-800">💡 {diagnosis(now, t)}</p>}
          <p className="text-xs text-gray-600">
            {t('familyLink.session.rhythm', {
              check: Math.round(journal.check_seconds / 60), renew: Math.round(journal.rotate_seconds / 60),
            })}
          </p>
          {journal.sessions.map(s => (
            <div key={s.id} className="rounded-xl bg-gray-100 px-3 py-2 flex flex-col gap-1">
              <div className="flex items-start gap-2">
                <p className="flex-1 min-w-0">
                  <span className="font-semibold">{when(s.started_at, locale)}</span>
                  {' '}({word('source', s.source, t)}, {t('familyLink.session.cookies', { count: s.cookie_count })})
                  {' — '}{s.ended_at ? t('familyLink.session.lasted', { duration: duration(s.lasted_minutes, t), reason: word('end', s.end_reason, t) })
                    : t('familyLink.session.active', { duration: duration(s.lasted_minutes, t) })}
                </p>
                {deletable(s) && <DeleteButton onDelete={() => remove(String(s.id))} />}
              </div>
              <p className="text-xs text-gray-600">
                🔄 {s.psidts_renewed ?? 0}/{s.rotated} · {t('familyLink.session.refused', { count: s.refused })} · {t('familyLink.session.errors', { count: s.failed })}
              </p>
              <ul className="text-xs text-gray-700">
                {s.events.map((e, i) => (
                  <li key={i}>{when(e.at, locale)} — {word('event', e.kind, t)}{e.detail ? ` (${e.detail})` : ''}</li>
                ))}
              </ul>
              {s !== now && diagnosis(s, t) && <p className="text-xs text-amber-800">💡 {diagnosis(s, t)}</p>}
            </div>
          ))}
        </div>
      </RowFold>
      {failed && <div className="pb-2"><Note>{t('history.deleteFailed')}</Note></div>}
    </div>
  )
}
