// The public demo's stand-in for the backend (ADR-0058). It answers the kiosk's own requests
// from the made-up household in fixtures.ts, so every real component renders unchanged and a
// visitor can tick tasks, claim a bonus or start a Super stop. Nothing leaves the browser: no
// backend, no Google, no Pronote, no secret.
//
// What the visitor does is kept in sessionStorage, so switching language (a reload) keeps it,
// and a new tab starts from the beginning again.
import { demoGifs, demoLang, embedded, gifTitle, ICE_CREAM, installGifPictures, KIOSK_STATE, read, startTour, usedRewards, write, writeForAdmin, type ChildForAdmin } from '@kids-tada/demo-tour'
import { API } from '../api'
import { translatorFor } from '../i18n'
import {
  BONUSES, CHILDREN, DONE_AT_START, EMMA, FABLE_SONG, GRADES, HOMEWORK, HOMEWORK_AHEAD_COINS, HOMEWORK_MAX_EXTRA_DAYS,
  LEO, LISTEN_AT_START, LISTS, REWARDS, SCREEN_TIME_AT_START, SCREEN_TIME_RULES, START_COINS, SUPER_STOP_OPTIONS,
  TIMETABLE_NEXT, TIMETABLE_TODAY, type DemoLesson, type Text,
} from './fixtures'

// ─── State ────────────────────────────────────────────────────────────────────

const RESULT_DISPLAY_MS = 20_000 // as backend/app/services/countdowns.py RESULT_DISPLAY_SECONDS
const LISTEN_GRACE_SECONDS = 60 // GRACE_SECONDS there
const STOP_ANSWER_SECONDS = 300 // STOP_ANSWER_SECONDS there

type Label = string | Text

type DemoCountdown = {
  id: number; childId: string; mode: 'stop' | 'listen'; label: Label
  durationSeconds: number; graceSeconds: number; penalty: number; startedAt: string
  acknowledged: boolean; penaltyApplied: boolean; penaltySource: string | null; applied: number | null
  resolvedAt: number | null
  listenTaskIds: string[]; extras: { label: Label; done: boolean }[]
}

type DemoScreenTime = { id: number; listId: string; status: string; app: string | null; claimedAt: number | null }

type State = {
  day: string
  done: Record<string, string>
  coins: Record<string, { balance: number; gained: number; lost: number }>
  homeworkDone: string[]
  gradesAcknowledged: string[]
  bonusesClaimed: number[]
  screenTime: DemoScreenTime[]
  countdowns: DemoCountdown[]
  nextId: number
}

function minutesAgo(m: number): string {
  return new Date(Date.now() - m * 60_000).toISOString()
}

/** Today at `hhmm`, or `fallbackMinutes` ago when that is still to come. */
function todayAtOrBefore(hhmm: string, fallbackMinutes: number): string {
  const [h, m] = hhmm.split(':').map(Number)
  const at = new Date()
  at.setHours(h, m, 0, 0)
  return at.getTime() < Date.now() ? at.toISOString() : minutesAgo(fallbackMinutes)
}

function freshState(): State {
  const state: State = {
    day: new Date().toDateString(),
    done: Object.fromEntries(Object.entries(DONE_AT_START).map(([id, hhmm], i) => [id, todayAtOrBefore(hhmm, i + 1)])),
    coins: JSON.parse(JSON.stringify(START_COINS)),
    homeworkDone: HOMEWORK.filter(h => h.doneAtStart).map(h => h.id),
    gradesAcknowledged: [],
    bonusesClaimed: [],
    screenTime: [],
    countdowns: [],
    nextId: 1,
  }
  for (const s of SCREEN_TIME_AT_START) {
    const rule = SCREEN_TIME_RULES.find(r => r.listId === s.listId)
    state.screenTime.push({ id: state.nextId++, listId: s.listId, status: s.status, app: rule?.app ?? null, claimedAt: null })
  }
  if (embedded) state.countdowns.push({
    id: state.nextId++, childId: LISTEN_AT_START.childId, mode: 'listen', label: '',
    durationSeconds: LISTEN_AT_START.minutes * 60, graceSeconds: LISTEN_GRACE_SECONDS, penalty: LISTEN_AT_START.penalty,
    startedAt: minutesAgo(1), acknowledged: false, penaltyApplied: false, penaltySource: null, applied: null,
    resolvedAt: null, listenTaskIds: LISTEN_AT_START.taskIds, extras: LISTEN_AT_START.extras.map(label => ({ label, done: false })),
  })
  return state
}

function loadState(): State {
  const saved = read<State>(KIOSK_STATE)
  return saved && saved.day === new Date().toDateString() ? saved : freshState()
}

let state = loadState()

/** Keeps what the visitor did, and hands the children's day to the Admin demo. */
function save(): void {
  write(KIOSK_STATE, state)
  const body = (child: string, what: string) => childRoute(child, 'GET', [what], new URLSearchParams(), undefined).body
  writeForAdmin(Object.fromEntries([EMMA, LEO].map((child, i) =>
    [`child${i + 1}`, { tasks: body(child, 'tasks'), rewards: body(child, 'rewards') } as ChildForAdmin])))
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

const lang = demoLang()
const tr = (label: Label): string => (typeof label === 'string' ? label : label[lang])

function localDate(offsetDays: number): Date {
  const d = new Date()
  d.setHours(0, 0, 0, 0)
  d.setDate(d.getDate() + offsetDays)
  return d
}

function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** The next weekday after today: Monday when today is Friday, Saturday or Sunday. */
function nextSchoolDayOffset(): number {
  const day = new Date().getDay()
  return day === 5 ? 3 : day === 6 ? 2 : 1
}

function coinsOf(childId: string) {
  return state.coins[childId] ?? { balance: 0, gained: 0, lost: 0 }
}

/** The coins to show: without those of the rewards a parent has given in the Admin demo. */
function shownCoins(childId: string) {
  const c = coinsOf(childId)
  const used = usedRewards()
  const spent = REWARDS.filter(r => r.childId === childId && used.includes(r.id)).reduce((n, r) => n + r.cost, 0)
  return { balance: c.balance - spent, gained: c.gained, lost: c.lost + spent }
}

function balanceBody(childId: string) {
  const c = shownCoins(childId)
  return { balance: c.balance, coins_gained_today: c.gained, coins_lost_today: c.lost }
}

function award(childId: string, amount: number): void {
  const c = coinsOf(childId)
  c.balance += amount
  c.gained += amount
  state.coins[childId] = c
}

function penalize(childId: string, amount: number): void {
  const c = coinsOf(childId)
  c.balance -= amount
  c.lost += amount
  state.coins[childId] = c
}

function listLabel(taskId: string): string {
  const list = LISTS.find(l => l.tasks.some(t => t.id === taskId))
  return list ? tr(list.label) : ''
}

function taskTitle(taskId: string): string {
  for (const list of LISTS) {
    const task = list.tasks.find(t => t.id === taskId)
    if (task) return tr(task.title)
  }
  return taskId
}

// ─── Countdowns ───────────────────────────────────────────────────────────────

function resolve(c: DemoCountdown, how: 'acknowledged' | 'penalty', source: string | null = null): void {
  if (how === 'acknowledged') c.acknowledged = true
  else {
    c.penaltyApplied = true
    c.penaltySource = source
    c.applied = c.penalty
    penalize(c.childId, c.penalty)
  }
  c.resolvedAt = Date.now()
}

function unresolved(c: DemoCountdown): boolean {
  return !c.acknowledged && !c.penaltyApplied
}

/** What the backend's sweep does: a listen whose tasks are all ticked succeeds, a timer that ran out costs. */
function sweepCountdowns(): void {
  for (const c of state.countdowns) {
    if (!unresolved(c)) continue
    if (c.mode === 'listen' && c.listenTaskIds.every(id => state.done[id]) && c.extras.every(e => e.done)) {
      resolve(c, 'acknowledged')
      continue
    }
    const end = new Date(c.startedAt).getTime() + (c.durationSeconds + c.graceSeconds) * 1000
    if (Date.now() >= end) resolve(c, 'penalty', 'timeout')
  }
  state.countdowns = state.countdowns.filter(c => unresolved(c) || Date.now() - (c.resolvedAt ?? 0) < RESULT_DISPLAY_MS)
}

function countdownBody(c: DemoCountdown) {
  return {
    id: c.id, child_id: c.childId, pool: false, label: tr(c.label),
    duration_seconds: c.durationSeconds, grace_seconds: c.graceSeconds, penalty_coins: c.penalty,
    started_at: c.startedAt, acknowledged: c.acknowledged, penalty_applied: c.penaltyApplied,
    penalty_source: c.penaltySource, cancelled: false, mode: c.mode,
    listen_tasks: c.listenTaskIds.map(id => ({ child_id: c.childId, task_id: id, summary: taskTitle(id), list_label: listLabel(id), done: !!state.done[id] })),
    extra_tasks: c.extras.map(e => ({ label: tr(e.label), done: e.done })),
    applied_penalty_coins: c.applied,
  }
}

// ─── Screen time ──────────────────────────────────────────────────────────────

/** Finishing a whole list earns its screen time (ADR-0046), once. */
function earnScreenTime(listId: string): void {
  const list = LISTS.find(l => l.id === listId)
  const rule = SCREEN_TIME_RULES.find(r => r.listId === listId)
  if (!list || !rule || state.screenTime.some(r => r.listId === listId)) return
  if (!list.tasks.every(t => state.done[t.id])) return
  state.screenTime.push({ id: state.nextId++, listId, status: 'pending', app: rule.app, claimedAt: null })
}

function screenTimeBody(childId: string) {
  return state.screenTime
    .filter(r => LISTS.find(l => l.id === r.listId)?.childId === childId)
    .map(r => {
      const rule = SCREEN_TIME_RULES.find(x => x.listId === r.listId)!
      const list = LISTS.find(l => l.id === r.listId)!
      return {
        id: r.id, task_list_id: r.listId, task_lists: [{ id: list.id, label: tr(list.label) }],
        device: rule.device, app: r.app, minutes: rule.minutes,
        app_choices: r.status === 'pending' ? rule.appChoices : [], offer_whole_device: r.status === 'pending' && rule.offerWholeDevice,
        status: r.status, provider: rule.provider,
      }
    })
}

// ─── School ───────────────────────────────────────────────────────────────────

function lessonBody(day: Date, prefix: string) {
  return (l: DemoLesson, i: number) => {
    const at = (hhmm: string) => {
      const [h, m] = hhmm.split(':').map(Number)
      const d = new Date(day)
      d.setHours(h, m, 0, 0)
      return d.toISOString()
    }
    return {
      id: `${prefix}-${i}`, subject: tr(l.subject.name), color: l.subject.color,
      start: at(l.start), end: at(l.end), room: l.room, teacher: '', canceled: !!l.canceled,
    }
  }
}

function homeworkBody(extraDaysParam: string | null) {
  const asked = extraDaysParam === null ? 0 : Number(extraDaysParam) || 0
  const extra = Math.max(0, Math.min(HOMEWORK_MAX_EXTRA_DAYS, asked))
  const horizon = 1 + extra
  const done = new Set(state.homeworkDone)
  return {
    enabled: true, available: true,
    items: HOMEWORK.filter(h => h.dueInDays <= horizon).map(h => ({
      id: h.id, subject: tr(h.subject.name), color: h.subject.color, description: tr(h.text),
      due_date: isoDate(localDate(h.dueInDays)), done: done.has(h.id),
      ahead: h.dueInDays > 1, coin_value: h.dueInDays > 1 ? HOMEWORK_AHEAD_COINS : 1, links: h.links ?? [],
    })),
    revealed_extra_days: extra, max_extra_days: HOMEWORK_MAX_EXTRA_DAYS,
    ahead_bonus_coins: HOMEWORK_AHEAD_COINS,
    available_beyond: HOMEWORK.filter(h => h.dueInDays > horizon && !done.has(h.id)).length,
  }
}

// ─── The routes ───────────────────────────────────────────────────────────────

type Reply = { status: number; body: unknown }
const ok = (body: unknown): Reply => ({ status: 200, body })
const NOT_FOUND: Reply = { status: 404, body: { detail: 'Not in the demo' } }
const CONFLICT: Reply = { status: 409, body: { detail: 'Already done' } }

function childRoute(childId: string, method: string, rest: string[], query: URLSearchParams, body: unknown): Reply {
  const [what, itemId, action, ...more] = rest
  const isChild = CHILDREN.some(c => c.id === childId)
  if (!isChild) return NOT_FOUND
  const hasSchool = childId === EMMA

  if (method === 'GET') {
    switch (what) {
      case 'tasks':
        return ok({
          tasks: LISTS.filter(l => l.childId === childId).flatMap(list => list.tasks.map(t => ({
            id: t.id, summary: tr(t.title), completed: !!state.done[t.id], completed_at: state.done[t.id] ?? null,
            start_iso: null, section_label: tr(list.label), section_id: list.id,
          }))),
          coins: shownCoins(childId).balance, coins_gained_today: shownCoins(childId).gained, coins_lost_today: shownCoins(childId).lost,
          list_issues: [],
        })
      case 'bonuses':
        return ok(BONUSES.filter(b => b.childId === childId).map(b => ({
          id: b.id, amount: b.amount, time_band: b.timeBand, message: tr(b.message),
          claimed: state.bonusesClaimed.includes(b.id), revoked: false,
        })))
      case 'rewards':
        return ok(REWARDS.filter(r => r.childId === childId).map((r, i) => ({
          id: r.id, child_id: childId, title: tr(r.title), coin_cost: r.cost, position: i,
          redeemed: usedRewards().includes(r.id), affordable: shownCoins(childId).balance >= r.cost, created_at: minutesAgo(60 * 24 * 7),
        })))
      case 'homework':
        return ok(hasSchool ? homeworkBody(query.get('extra_days')) : { enabled: false, available: false, items: [], revealed_extra_days: 0, max_extra_days: 0, ahead_bonus_coins: 0, available_beyond: 0 })
      case 'timetable': {
        if (!hasSchool) return ok({ enabled: false, available: false, today: [], next_school_day: [], next_school_day_date: null })
        const next = localDate(nextSchoolDayOffset())
        return ok({
          enabled: true, available: true,
          today: TIMETABLE_TODAY.map(lessonBody(localDate(0), 'today')),
          next_school_day: TIMETABLE_NEXT.map(lessonBody(next, 'next')),
          next_school_day_date: isoDate(next),
        })
      }
      case 'grades':
        return ok(hasSchool ? {
          enabled: true, available: true,
          items: GRADES.filter(g => !state.gradesAcknowledged.includes(g.id)).map(g => ({
            id: g.id, subject: tr(g.subject.name), color: g.subject.color, grade_value: g.value, out_of: g.outOf,
            date: isoDate(localDate(-g.daysAgo)), coin_value: g.coins,
          })),
        } : { enabled: false, available: false, items: [] })
      case 'documents':
        return ok({ enabled: false, available: false, subjects: [], folders: [], items: [] })
      case 'screen-time':
        return ok(screenTimeBody(childId))
      case 'countdowns':
        sweepCountdowns()
        save()
        return ok(state.countdowns.filter(c => c.childId === childId).map(countdownBody))
      case 'gifs': // those approved in Admin's demo
        return ok(demoGifs().approved.filter(id => Math.floor(id / 10) === (childId === EMMA ? 1 : 2))
          .map(id => ({ id, child_id: childId, title: gifTitle(id, lang), keyword: 'cute cats', url: `/gifs/${id}/file` })))
    }
    return NOT_FOUND
  }

  // POST
  switch (what) {
    case 'tasks': {
      if (action !== 'complete') return NOT_FOUND
      if (state.done[itemId]) return CONFLICT
      const list = LISTS.find(l => l.childId === childId && l.tasks.some(t => t.id === itemId))
      if (!list) return { status: 403, body: { detail: 'Not this child’s task' } }
      state.done[itemId] = new Date().toISOString()
      award(childId, 1)
      earnScreenTime(list.id)
      sweepCountdowns()
      return ok(balanceBody(childId))
    }
    case 'homework': {
      const hw = HOMEWORK.find(h => h.id === itemId)
      if (!hw || !hasSchool) return NOT_FOUND
      if (state.homeworkDone.includes(itemId)) return CONFLICT
      state.homeworkDone.push(itemId)
      award(childId, hw.dueInDays > 1 ? HOMEWORK_AHEAD_COINS : 1)
      return ok(balanceBody(childId))
    }
    case 'grades': {
      const grade = GRADES.find(g => g.id === itemId)
      if (!grade || !hasSchool) return NOT_FOUND
      if (state.gradesAcknowledged.includes(itemId)) return CONFLICT
      state.gradesAcknowledged.push(itemId)
      award(childId, grade.coins)
      return ok(balanceBody(childId))
    }
    case 'bonuses': {
      const bonus = BONUSES.find(b => b.childId === childId && String(b.id) === itemId)
      if (!bonus) return NOT_FOUND
      if (state.bonusesClaimed.includes(bonus.id)) return CONFLICT
      state.bonusesClaimed.push(bonus.id)
      award(childId, bonus.amount)
      return ok(balanceBody(childId))
    }
    case 'screen-time': {
      // /screen-time/rewards/{id}/claim
      const reward = state.screenTime.find(r => String(r.id) === action)
      if (!reward || more[0] !== 'claim') return NOT_FOUND
      if (reward.status !== 'pending') return CONFLICT
      const rule = SCREEN_TIME_RULES.find(r => r.listId === reward.listId)
      const choice = (body ?? {}) as { app_package?: string; whole_device?: boolean }
      reward.app = choice.app_package
        ? rule?.appChoices.find(a => a.package === choice.app_package)?.label ?? reward.app
        : choice.whole_device ? null : reward.app
      // As the real backend does when Family Link or Steam answers: the tap adds the minutes
      // straight away (claim_reward → attempt_automatic_grant). No parent step.
      reward.status = 'granted'
      reward.claimedAt = Date.now()
      save()
      return ok({ id: reward.id, status: reward.status })
    }
    case 'countdowns': {
      sweepCountdowns()
      const c = state.countdowns.find(x => String(x.id) === itemId && x.childId === childId)
      if (!c) return NOT_FOUND
      if (!unresolved(c)) return CONFLICT
      if (action === 'acknowledge') resolve(c, 'acknowledged')
      else if (action === 'admit') resolve(c, 'penalty', 'admitted')
      else if (action === 'extra-tasks' && more[1] === 'tick') {
        const extra = c.extras[Number(more[0])]
        if (!extra) return NOT_FOUND
        extra.done = true
        sweepCountdowns()
      } else return NOT_FOUND
      return ok({ countdown: countdownBody(c) })
    }
  }
  return NOT_FOUND
}

function route(method: string, url: URL, body: unknown): Reply {
  const parts = url.pathname.split('/').filter(Boolean)
  const path = `/${parts.join('/')}`

  if (parts[0] === 'children' && parts[1]) {
    const reply = childRoute(parts[1], method, parts.slice(2), url.searchParams, body)
    if (method === 'POST') save()
    return reply
  }

  if (method === 'GET') {
    switch (path) {
      case '/config':
        return ok({
          children: CHILDREN.map(c => ({
            id: c.id, name: c.name, color: c.color, coin_pool: false, super_hero_enabled: true,
            super_hero_images: c.id === LEO ? { stop: 'super-stop', listen: 'super-elephant' } : { stop: 'super-stop', listen: 'super-listen' },
          })),
          reward_unit: 'coin', language: lang, demo: false,
        })
      case '/health':
        return ok({ status: 'ok' })
      case '/setup/status':
        return ok({
          demo: false, children: CHILDREN.length, google: 'ok', first_task_ticked: true,
          per_child: CHILDREN.map(c => ({ id: c.id, name: c.name, state: 'ok', match_rule: c.name, lists_seen: [], matched_lists: [], closest: null })),
        })
      case '/kiosk/database':
        return ok({ up_to_date: true, changes: [], manual: [] })
      case '/kiosk/modules': {
        const module = (name: string, guide: string, state: string) => ({ container: `kids-tada-${name}`, docs: `docs/how-to/${guide}.md`, state })
        return ok({
          problems: [],
          modules: [
            module('school-pronote', 'enable-homework', 'active'), module('school-schulmanager', 'enable-schulmanager', 'off'),
            module('scanner-scansnap', 'enable-scanning', 'active'), module('scanner-classifier', 'enable-scanning', 'active'),
            module('storage', 'enable-storage', 'off'), module('familylink', 'enable-familylink', 'active'),
            module('steam', 'enable-steam', 'active'), module('familysafety', 'enable-familysafety', 'active'),
          ],
        })
      }
      case '/kiosk/steam/status':
        return ok({ state: 'ok', until: isoDate(localDate(60)), children: [LEO] })
      case '/kiosk/familylink/status':
        return ok({ state: 'ok', children: CHILDREN.map(c => c.id) })
      case '/kiosk/familysafety/status':
        return ok({ state: 'ok', until: isoDate(localDate(60)), children: [LEO] })
      case '/kiosk/giphy/status':
        return ok({ state: 'ok' })
      case '/super-stop-options':
        return ok(SUPER_STOP_OPTIONS.map(o => ({ child_id: o.childId, label: tr(o.label) })))
    }
    if (parts[0] === 'kiosk' && parts[1] === 'children' && parts[3] === 'playtime') {
      const body = playtimeBody(parts[2])
      return ok(parts[4] === 'linked' ? { linked: body.providers.length + body.earn.length > 0 } : body)
    }
    if (parts[0] === 'kiosk' && parts[1] === 'children' && parts[3] === 'year-review') return ok({ card: null })
    return NOT_FOUND
  }

  if (method === 'POST' && path === '/countdowns') {
    const b = (body ?? {}) as {
      child_id?: string | null; label?: string; duration_seconds?: number; penalty_coins?: number
      mode?: 'stop' | 'listen'; listen_tasks?: { task_id: string }[]; extra_tasks?: string[]
    }
    if (!b.child_id || !CHILDREN.some(c => c.id === b.child_id) || (b.mode !== 'stop' && b.mode !== 'listen')) {
      return { status: 422, body: { detail: 'The demo has no pool' } }
    }
    const c: DemoCountdown = {
      id: state.nextId++, childId: b.child_id, mode: b.mode, label: b.label ?? '',
      durationSeconds: b.duration_seconds ?? 300, graceSeconds: b.mode === 'stop' ? STOP_ANSWER_SECONDS : LISTEN_GRACE_SECONDS,
      penalty: b.penalty_coins ?? 3, startedAt: new Date().toISOString(),
      acknowledged: false, penaltyApplied: false, penaltySource: null, applied: null, resolvedAt: null,
      listenTaskIds: (b.listen_tasks ?? []).map(t => t.task_id), extras: (b.extra_tasks ?? []).map(label => ({ label, done: false })),
    }
    state.countdowns.push(c)
    save()
    return ok(countdownBody(c))
  }

  // Steam sign-in, database repair and everything else a parent does: not in a demo.
  return { status: 503, body: { detail: 'Not in the demo' } }
}

function playtimeBody(childId: string) {
  const earn = SCREEN_TIME_RULES
    .filter(rule => LISTS.find(l => l.id === rule.listId)?.childId === childId)
    .map(rule => {
      const list = LISTS.find(l => l.id === rule.listId)!
      return {
        provider: rule.provider, minutes: rule.minutes, task_lists: [{ id: list.id, label: tr(list.label) }],
        status: state.screenTime.find(r => r.listId === rule.listId)?.status ?? 'to_earn',
      }
    })
  // Minutes earned today are added to the day's time, as the real grant does.
  const granted = (provider: string) => earn
    .filter(e => e.provider === provider && e.status === 'granted')
    .reduce((n, e) => n + e.minutes, 0)
  const tabletLimit = 45 + granted('family_link')
  const tablet = {
    provider: 'family_link', label: 'Tablet (Family Link)', state: 'ok', hours: { mode: 'range', from: '16:30', to: '20:00' },
    limit_minutes: tabletLimit, used_minutes: 15, remaining_minutes: tabletLimit - 15, locked: false,
  }
  const steamLimit = 60 + granted('steam')
  const pcLimit = 45 + granted('family_safety')
  // Leo plays on Steam, on the PC and on the tablet: his 🎮 shows all three.
  const providers = childId === LEO
    ? [{
        provider: 'steam', label: 'Steam', state: 'ok', hours: { mode: 'range', from: '17:00', to: '19:00' }, playable: true,
        limit_minutes: steamLimit, played_minutes: 20, played_is_estimate: true, remaining_minutes: steamLimit - 20,
      }, {
        provider: 'family_safety', label: 'PC (Family Safety)', state: 'ok', hours: { mode: 'range', from: '16:30', to: '19:30' }, playable: true,
        limit_minutes: pcLimit, played_minutes: 10, played_is_estimate: true, remaining_minutes: pcLimit - 10,
      }, tablet]
    : [tablet]
  return { child: childId, providers, earn }
}

// ─── fetch() ──────────────────────────────────────────────────────────────────

function requestUrl(input: RequestInfo | URL): URL {
  const href = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
  return new URL(href, window.location.href)
}

/**
 * From here on, every request the kiosk makes to its backend (see `API` in api.ts)
 * and to /version.json is answered in the browser. Anything else (the page's own scripts,
 * images) goes to the network as usual.
 */
export function installDemoBackend(): void {
  // The one-time "help lives here" pointer is for a household's first days, not for a visitor:
  // on a 800 px screen it would push the children's columns half out of view.
  try {
    localStorage.setItem('help_pointer_seen', 'true')
  } catch {
    // Storage unavailable: the pointer shows, nothing else changes.
  }
  save()
  installGifPictures()
  const realFetch = window.fetch.bind(window)
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = requestUrl(input)
    const toBackend = url.origin === window.location.origin && url.pathname.startsWith(`${API}/`)
    if (toBackend) url.pathname = url.pathname.slice(API.length)
    if (!toBackend && !url.pathname.endsWith('/version.json')) return realFetch(input, init)
    const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
    let body: unknown = undefined
    if (typeof init?.body === 'string') {
      try { body = JSON.parse(init.body) } catch { body = undefined }
    }
    // No version for the demo: the kiosk's footer then shows "—", and never reloads itself.
    const reply = toBackend ? route(method, url, body) : NOT_FOUND
    return new Response(JSON.stringify(reply.body), {
      status: reply.status, headers: { 'Content-Type': 'application/json' },
    })
  }
}

/** The bar above the screen and the list of things to try (packages/demo-tour). Not in the product page's frame. */
export function startWalkthrough(): void {
  if (embedded) return
  const t = translatorFor(lang)
  startTour('kiosk', {
    ...Object.fromEntries(LISTS.flatMap(l => l.tasks.map(task => [task.id, tr(task.title)]))),
    ...Object.fromEntries(HOMEWORK.map(h => [h.id, tr(h.text)])),
    ice: tr(REWARDS.find(r => r.id === ICE_CREAM)!.title),
    homework: t('kiosk.homework.title'), tasks: t('kiosk.tasks.title'), seeAll: t('kiosk.homework.seeAll'),
    homeworkMine: t('kiosk.homework.mine'), homeworkDone: t('kiosk.homework.done'),
    goal: tr(REWARDS.find(r => r.childId === EMMA)!.title), video: FABLE_SONG,
    connections: t('connections.button'), help: t('help.button'), earned: t('playtime.earned.granted'),
    playtimeTitle: t('playtime.title'), playtimeButton: t('playtime.buttonHint'),
    heroLeo: t('kiosk.superHero.launcherLabel', { name: 'Leo' }), listenName: t('kiosk.superHero.listenName'), stopName: t('kiosk.superHero.stopName'),
  })
}
