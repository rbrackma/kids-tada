import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { LOCALES, LanguageContext, toLanguage, useLocale, type Language } from '@kids-tada/i18n'
import { DatabaseUpdatePopup, useDatabaseStatus } from './DatabaseUpdate'
import { GoogleConnection, GoogleConnectionPopup, googleConnectionFrom } from './GoogleConnection'
import { ConnectionsButton } from './SteamRenewal'
import { InstallHint } from './InstallApp'
import {
  DemoBanner, EmptyColumnCard, HelpButton, HelpOverlay, HelpPointer, WelcomeScreen, taskSetupFrom, useHelpPointer, type HelpTab,
  type TaskSetup,
} from './Onboarding'
import { translatorFor, useT } from './i18n'

type T = ReturnType<typeof useT>
import { PlaytimeButton } from './PlaytimeCard'
import { YearReviewCard } from './YearReviewCard'
import {
  Countdown, SuperHeroBanner, SuperHeroChild, SuperHeroImages, SuperHeroLauncher, countdownFromActionResponse, fetchCountdownsForChild,
  normalizeSuperHeroImages, superHeroImageUrl,
} from './SuperHero'
import Celebration from './Celebration'
import { AreaTabs, AreaTitle, useAreaLayout, type Area } from './HomeworkAndTasks'
import { HomeworkLinkBadges, HomeworkLinkList, LinkQrCode } from './HomeworkLinks'
import { colourForSubject, type SubjectColour } from './documentColours'
import { CACHE_PREFIX } from './cachePrefix'
import { guideUrl } from './ConnectionCard'
import { OWN_SCREEN, childrenOf, ownKey } from './ownScreen'
import { API } from './api'
import { HOLIDAY_RETURN_DAYS, schoolHoliday, type Holiday } from './schoolHolidays'

// ─── Reward unit icon (admin-configurable: coin/star/heart/poop or custom emoji) ────────────────
//
// Purely cosmetic — the ledger underneath is always "coins". Fetched once
// via /config (alongside the children list) and provided through context
// so every component that renders the currency symbol doesn't need it
// threaded through as a prop.
const UNIT_ICONS: Record<string, string> = { coin: '🪙', star: '⭐', heart: '❤️', poop: '💩' }
// Preset key → emoji; anything else non-ASCII is a custom emoji stored as-is.
function unitIcon(unit: string | null | undefined): string {
  if (!unit) return UNIT_ICONS.coin
  return UNIT_ICONS[unit] ?? (/^[\x00-\x7f]*$/.test(unit) ? UNIT_ICONS.coin : unit)
}
const RewardUnitContext = createContext(UNIT_ICONS.coin)

// ─── 🌙 Sleep button ────────────────────────────────────────────────────────
//
// In Fully Kiosk Browser (Android) the page can switch the tablet's screen
// off for real through its JavaScript interface; the screen then comes back
// via the power key, a USB/Bluetooth wake key, Fully's motion detection or
// its schedule (docs/how-to/setup-android-tablet.md). Anywhere else, the
// fallback is a full-screen black overlay that a tap dismisses — the
// backlight stays on, but nothing glows at night.
declare global {
  interface Window {
    fully?: { turnScreenOff: (keepAlive?: boolean) => void }
  }
}

// A touchscreen never shows a hover tooltip, so the way back is also written on the black
// screen itself for a few seconds, then fades out.
function SleepOverlay({ onWake }: { onWake: () => void }) {
  const t = useT()
  return (
    <div
      className="fixed inset-0 z-[1000] bg-black cursor-none flex items-center justify-center"
      onClick={onWake}
      role="button"
      aria-label={t('topbar.sleepWake')}
    >
      <p className="text-white/50 text-xl animate-[fadeout_6s_forwards]">{t('topbar.sleepWake')}</p>
    </div>
  )
}
function useRewardUnitIcon(): string {
  return useContext(RewardUnitContext)
}

// ─── Local cache (offline resilience) ──────────────────────────────────────
//
// Every successful poll mirrors its response into localStorage with a
// timestamp. A hard refresh hydrates straight from this cache instead of
// rendering a blank screen while waiting on a fetch that may never resolve
// (the LAN/backend being down) — a "pas à jour depuis HH:MM" badge then
// makes clear it isn't live data, rather than silently pretending it is.
// Service-worker-cached app shell (public/sw.js) is what keeps the refresh
// itself from failing outright; this is the data layer on top of that.

function saveCache<T>(key: string, data: T, savedAt = new Date().toISOString()): void {
  try {
    localStorage.setItem(CACHE_PREFIX + key, JSON.stringify({ data, savedAt }))
  } catch {
    // Storage full/unavailable (private mode, quota) — offline resilience is
    // a nice-to-have, never worth breaking the live path over.
  }
}

function loadCache<T>(key: string): { data: T; savedAt: string } | null {
  try {
    const raw = localStorage.getItem(CACHE_PREFIX + key)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function formatSyncTime(iso: string, locale: string): string {
  return new Date(iso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
}

// ─── Deployment info (which image/version/when — confirms Watchtower deployed) ─
// Written by docker-entrypoint.d/write-version.sh at container start, from the
// version/sha baked in at Docker build time (ADR-0015) — same-origin static file.

type VersionInfo = { version: string; gitSha: string; startedAt: string }

async function fetchVersion(url: string): Promise<VersionInfo | null> {
  try {
    const res = await fetch(url)
    if (!res.ok) return null
    const data = await res.json()
    return { version: data.version, gitSha: data.git_sha, startedAt: data.started_at }
  } catch {
    return null
  }
}

function formatRelativeTime(iso: string, t: T): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000)
  if (minutes < 1) return t('kiosk.deploy.justNow')
  if (minutes < 60) return t('kiosk.deploy.minutesAgo', { n: minutes })
  const hours = Math.round(minutes / 60)
  if (hours < 24) return t('kiosk.deploy.hoursAgo', { n: hours })
  return t('kiosk.deploy.daysAgo', { n: Math.round(hours / 24) })
}

// A release is "1.138.0" (CI, ADR-0015); anything else was built on the NAS from source
// (scripts/build-from-source.sh stamps the branch, a plain `--build` "local", older images "dev").
function formatVersion(version: string, t: T): string {
  if (/^\d+\.\d+\.\d+$/.test(version)) return `v${version}`
  if (version === 'local' || version === 'dev') return t('kiosk.deploy.localBuild')
  return t('kiosk.deploy.builtFrom', { branch: version })
}

function DeploymentBadge({ label, info }: { label: string; info: VersionInfo | null }) {
  const t = useT()
  if (!info) return <span className="text-white/40">{label} : —</span>
  const sha = info.gitSha && info.gitSha !== 'unknown' ? info.gitSha.slice(0, 7) : null
  return (
    <span className="text-white/50">
      {label} : <span className="font-mono text-white/75">{formatVersion(info.version, t)}</span>
      {sha && <>{' '}<span className="font-mono">({sha})</span></>}
      {' '}· {t('kiosk.deploy.deployed', { when: formatRelativeTime(info.startedAt, t) })}
    </span>
  )
}

// ─── Timeline sections ──────────────────────────────────────────────────────
//
// Scheduling lives on the Google Tasks *list* title ("DAYCODE - Childname -
// Label", parsed backend-side — see backend/app/utils.py::parse_list_title,
// ADR-0019) — which days a list is active on, not a time of day: Google Tasks
// has no per-task time field, so a repeated "HH:MM" in every list title never
// added anything a parent couldn't already read from a task's own title. Every
// task in the same list shares that list's label, so the screen groups tasks
// by their containing list rather than by a chronological time band.
//
// Admin-granted coin bonuses (ADR-0016) still carry a real "HH:MM" directly
// (an hourly dropdown in Admin) — unrelated to list scheduling, they render as
// their own flat, time-sorted list above the task sections.

// ─── Task type ────────────────────────────────────────────────────────────────

type Task = {
  id: string
  summary: string
  completed: boolean
  completedAt: string | null   // when it was ticked, or null — cleared by a parent's reset (undo)
  startIso: string | null      // this task's own time, from its own title, or null
  sectionLabel: string | null  // the containing list's freetext label, or its raw title
  sectionId: string | null     // the containing list's own id — which section this task groups into
  // Its place in its list when a parent set the order (Kids-TaDa lists, ADR-0063). Absent for
  // Google Tasks, and from a cache or backend older than that: then time, then title, as before.
  order?: number | null
}

// ─── Backend sync ─────────────────────────────────────────────────────────────

type ListIssue = { listTitle: string; reason: string; suggestion: string }

type TasksResponse = {
  tasks: {
    id: string; summary: string; completed: boolean; completed_at: string | null
    start_iso: string | null; section_label: string | null; section_id: string | null
    order?: number | null
  }[]
  coins: number
  coins_gained_today: number
  coins_lost_today: number
  list_issues: { list_title: string; reason: string; suggestion: string }[]
  // Why there is no task at all (ADR-0056); absent from a backend older than that.
  setup?: unknown
  // Google Tasks isn't answering (ADR-0063); absent otherwise, and from older backends.
  google_connection?: unknown
}

async function fetchTasks(
  childId: string
): Promise<{
  tasks: Task[]; coins: number; coinsGainedToday: number; coinsLostToday: number
  listIssues: ListIssue[]; setup: TaskSetup | null; googleConnection: GoogleConnection | null
}> {
  const res = await fetch(`${API}/children/${childId}/tasks`)
  if (!res.ok) throw new Error(`GET tasks failed: ${res.status}`)
  const data: TasksResponse = await res.json()
  return {
    tasks: data.tasks.map(t => ({
      id: t.id, summary: t.summary, completed: t.completed, completedAt: t.completed_at,
      startIso: t.start_iso, sectionLabel: t.section_label, sectionId: t.section_id,
      order: typeof t.order === 'number' ? t.order : null,
    })),
    coins: data.coins,
    coinsGainedToday: data.coins_gained_today,
    coinsLostToday: data.coins_lost_today,
    listIssues: data.list_issues.map(i => ({
      listTitle: i.list_title, reason: i.reason, suggestion: i.suggestion,
    })),
    setup: taskSetupFrom(data.setup),
    googleConnection: googleConnectionFrom(data.google_connection),
  }
}

const TASKS_POLL_INTERVAL_MS = 60_000

function failedRequest(what: string, res: Response): Error & { status: number } {
  return Object.assign(new Error(`GET ${what} failed: ${res.status}`), { status: res.status })
}

// One part of the poll that failed (a busy or restarting backend, no network): undefined, « keep what
// is on screen » (ADR-0081). A 404 is an answer, a backend older than this part: nothing to show.
async function orKeep<T>(request: Promise<T>, empty: T): Promise<T | undefined> {
  try {
    return await request
  } catch (error) {
    return (error as { status?: number }).status === 404 ? empty : undefined
  }
}

// A completion/claim tap races the backend more than a plain read does — most
// often when Watchtower restarts the container mid-tap (connection refused, or
// a 502/503 from the brief window while the new process comes up). One retry
// after a short pause absorbs that without the child ever seeing a failure.
// A 409 (already done elsewhere) and any other 4xx (e.g. 403 stale/foreign
// task) are logical rejections, not transient — retrying wouldn't help.
type PostResult<T> = { ok: true; data: T } | { ok: false; status: number | null }

async function postWithRetry<T>(url: string, retries = 1, body?: unknown): Promise<PostResult<T>> {
  const init: RequestInit = body === undefined
    ? { method: 'POST' }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
  for (let attempt = 0; ; attempt++) {
    try {
      const res = await fetch(url, init)
      if (res.ok) return { ok: true, data: await res.json() }
      if (res.status < 500 || attempt >= retries) return { ok: false, status: res.status }
    } catch {
      if (attempt >= retries) return { ok: false, status: null }
    }
    await new Promise(r => setTimeout(r, 700))
  }
}

// ─── Coin bonuses (admin-granted, tap-to-claim) ────────────────────────────────

type Bonus = { id: number; amount: number; timeBand: string; message: string | null; claimed: boolean; revoked: boolean }

type BackendBonus = {
  id: number; amount: number; time_band: string; message: string | null; claimed: boolean; revoked: boolean
}

async function fetchBonuses(childId: string): Promise<Bonus[]> {
  const res = await fetch(`${API}/children/${childId}/bonuses`)
  if (!res.ok) throw new Error(`GET bonuses failed: ${res.status}`)
  const data: BackendBonus[] = await res.json()
  return data.map(b => ({
    id: b.id, amount: b.amount, timeBand: b.time_band, message: b.message,
    claimed: b.claimed, revoked: b.revoked,
  }))
}

function BonusCard({ bonus, onClaim }: { bonus: Bonus; onClaim: (id: number) => void }) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const params = { message: bonus.message ? ` — ${bonus.message}` : '', amount: bonus.amount, icon }
  // Revoked wins even if it was already claimed first — the child must see it no longer counts,
  // not the normal "claimed" success state.
  if (bonus.revoked) {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/50 border-2 border-dashed border-gray-400">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">🚫</span>
          <span className="flex-1 text-base line-through text-gray-600">
            {t('kiosk.bonus.revoked', params)}
          </span>
        </div>
      </div>
    )
  }
  if (bonus.claimed) {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/70 border-2 border-dashed border-yellow-500">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">🎉</span>
          <span className="flex-1 text-base line-through text-gray-700">
            {t('kiosk.bonus.claimed', params)}
          </span>
        </div>
      </div>
    )
  }
  return (
    <button
      onClick={() => onClaim(bonus.id)}
      className="w-full text-left px-4 py-3 rounded-2xl font-bold transition-all
        bg-gradient-to-r from-yellow-300 via-amber-300 to-yellow-400 text-amber-900
        border-2 border-yellow-500 shadow-lg hover:scale-[1.02] active:scale-95 animate-pulse"
    >
      <div className="flex items-center gap-2">
        <span className="text-2xl shrink-0">⭐</span>
        <span className="flex-1 text-base">
          {t('kiosk.bonus.claim', params)}
        </span>
      </div>
    </button>
  )
}

// ─── Screen-time rewards (earned by finishing a whole list, ADR-0046) ──────────
//
// Shown right under the section (Google Tasks list) that earned it. Tapping claims it;
// a parent then gives the time by hand in Family Link and ticks it as granted in Admin.

// What the child picks from at claim time, when a rule names more than one option
// (ADR-0046 follow-up) -- same shape the Admin catalog dropdown already uses.
type ScreenTimeAppChoice = { package: string; label: string }
type ScreenTimeClaimChoice = { app_package?: string; whole_device?: boolean }

// Every list required to earn this reward, primary included -- always at least one
// (ADR-0046 follow-up: a rule can require several). Used to say *which* numbered
// list(s) a child just finished, instead of their Google Tasks label.
type ScreenTimeTaskListRef = { id: string; label: string }

type ScreenTimeReward = {
  id: number; taskListId: string; taskLists: ScreenTimeTaskListRef[]
  device: string; app: string | null; minutes: number
  appChoices: ScreenTimeAppChoice[]; offerWholeDevice: boolean
  // on_hold: a parent must decide (Steam: no allowed hours today); declined: a parent said no.
  // A kiosk cache from before these existed simply never holds them (ADR-0048).
  // adding: kiosk-only, between the child's tap and the backend's answer (the grant happens
  // inside the claim call), so the child never sees "a parent will turn it on" for a time
  // that is being added right now. The next poll replaces it with the backend's status.
  status: 'pending' | 'adding' | 'claimed' | 'on_hold' | 'granted' | 'declined' | 'revoked'
  // Where the time is granted ('family_link' | 'steam', ADR-0048 | 'family_safety', ADR-0066).
  // Optional: a kiosk's cached rewards predate it -- see screenTimeFromCache.
  provider?: string
  // Rewards of one day sharing it are one card and one tap (ADR-0066). Optional, same reason.
  bundleId?: string | null
  heldReason?: string | null
}

type BackendScreenTimeReward = {
  id: number; task_list_id: string; task_lists: ScreenTimeTaskListRef[]
  device: string; app: string | null; minutes: number
  app_choices: ScreenTimeAppChoice[]; offer_whole_device: boolean
  status: ScreenTimeReward['status']
  provider?: string
  bundle_id?: string | null
  held_reason?: string | null
}

// Same reason as documentsFromCache/homeworkFromCache: rewards cached by a kiosk version
// from before `provider` existed must still render (as the 📱 Family Link card they were).
function screenTimeFromCache(cached: ScreenTimeReward[] | undefined): ScreenTimeReward[] {
  return (cached ?? []).map(r => ({
    ...r,
    taskLists: r.taskLists ?? [],
    appChoices: r.appChoices ?? [],
    offerWholeDevice: r.offerWholeDevice ?? false,
    provider: r.provider ?? 'family_link',
    bundleId: r.bundleId ?? null,
    heldReason: r.heldReason ?? null,
  }))
}

// 🎮 for a game platform, 💻 for a Windows PC, 📱 for a device's screen time.
function screenTimeIcon(provider: string | undefined): string {
  return provider === 'steam' ? '🎮' : provider === 'family_safety' ? '💻' : '📱'
}

// The child picks an app before claiming it.
function needsChoice(r: ScreenTimeReward): boolean {
  return r.appChoices.length + (r.offerWholeDevice ? 1 : 0) >= 2
}

// One card per reward, except that the parts of a reward given in several places (ADR-0066)
// share one as long as they stand at the same point: one tap claims them all. If only one is
// then granted, each says where it stands. The first of a card is the one a tap claims, so a
// part with an app to pick comes first; a second such part keeps its own card.
function groupScreenTime(rewards: ScreenTimeReward[]): ScreenTimeReward[][] {
  const groups: ScreenTimeReward[][] = []
  for (const r of rewards) {
    const group = r.bundleId == null ? undefined : groups.find(g =>
      g[0].bundleId === r.bundleId && g[0].status === r.status && !(r.status === 'pending' && needsChoice(g[0]) && needsChoice(r)))
    if (!group) groups.push([r])
    else if (r.status === 'pending' && needsChoice(r)) group.unshift(r)
    else group.push(r)
  }
  return groups
}

// Steam's minutes go to the whole account (ADR-0048): the game is only a hint, so the
// card says "de jeu Steam" rather than pretending the minutes are tied to that game.
function describeScreenTime(reward: ScreenTimeReward, t: T): string {
  const params = { minutes: reward.minutes, app: reward.app ?? '', device: reward.device }
  if (reward.provider === 'family_safety') {
    return t(reward.app ? 'kiosk.screenTime.computerApp' : 'kiosk.screenTime.computer', params)
  }
  if (reward.provider === 'steam') {
    return t(reward.app ? 'kiosk.screenTime.steamApp' : 'kiosk.screenTime.steam', params)
  }
  return t(reward.app ? 'kiosk.screenTime.deviceApp' : 'kiosk.screenTime.device', params)
}

// "15 min d'ordinateur et 15 min de jeu Steam"
function describeParts(parts: ScreenTimeReward[], t: T): string {
  const texts = parts.map(p => describeScreenTime(p, t))
  if (texts.length < 2) return texts[0] ?? ''
  return t('kiosk.screenTime.parts', { list: texts.slice(0, -1).join(', '), last: texts[texts.length - 1] })
}

async function fetchScreenTimeRewards(childId: string): Promise<ScreenTimeReward[]> {
  const res = await fetch(`${API}/children/${childId}/screen-time/rewards`)
  if (!res.ok) throw failedRequest('screen-time rewards', res)
  const data: BackendScreenTimeReward[] = await res.json()
  return data.map(r => ({
    id: r.id, taskListId: r.task_list_id, taskLists: r.task_lists,
    device: r.device, app: r.app, minutes: r.minutes,
    appChoices: r.app_choices, offerWholeDevice: r.offer_whole_device, status: r.status,
    provider: r.provider ?? 'family_link',
    bundleId: r.bundle_id ?? null, heldReason: r.held_reason ?? null,
  }))
}

// "liste 1", "liste 1 et 2", "liste 1, 2 et 3" -- the numbered list(s) (see sectionIndex
// below) this reward's own targeted lists resolve to. Falls back to the generic phrase
// if a targeted list isn't among today's numbered sections (shouldn't normally happen).
function describeEarnedLists(reward: ScreenTimeReward, sectionIndex: Map<string, number>, t: T): string {
  const numbers = reward.taskLists
    .map(l => sectionIndex.get(l.id))
    .filter((n): n is number => n != null)
    .sort((a, b) => a - b)
  if (numbers.length === 0) return t('kiosk.screenTime.yourList')
  if (numbers.length === 1) return t('kiosk.screenTime.oneList', { n: numbers[0] })
  return t('kiosk.screenTime.someLists', { list: numbers.slice(0, -1).join(', '), last: numbers[numbers.length - 1] })
}

function ScreenTimeCard({ parts, sectionIndex, onClaim }: {
  parts: ScreenTimeReward[]; sectionIndex: Map<string, number>
  onClaim: (id: number, choice?: ScreenTimeClaimChoice) => void
}) {
  const t = useT()
  const reward = parts[0]
  const what = describeParts(parts, t)
  const lists = describeEarnedLists(reward, sectionIndex, t)
  const icon = parts.map(p => screenTimeIcon(p.provider)).join('')
  if (reward.status === 'granted') {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/70 border-2 border-dashed border-sky-500">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">{icon}</span>
          <span className="flex-1 text-base text-gray-700">{t('kiosk.screenTime.granted', { what })}</span>
        </div>
      </div>
    )
  }
  if (reward.status === 'on_hold') {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/70 border-2 border-dashed border-amber-400">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">🤔</span>
          <span className="flex-1 text-base text-gray-700">
            {t(parts.every(p => p.heldReason === 'locked_by_parent')
              ? 'kiosk.screenTime.onHoldLocked' : 'kiosk.screenTime.onHold', { what })}
          </span>
        </div>
      </div>
    )
  }
  if (reward.status === 'declined') {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/60 border-2 border-dashed border-gray-400">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">{icon}</span>
          <span className="flex-1 text-base text-gray-600">{t('kiosk.screenTime.declined', { what })}</span>
        </div>
      </div>
    )
  }
  if (reward.status === 'adding') {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/70 border-2 border-dashed border-sky-400">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">{icon}</span>
          <span className="flex-1 text-base text-gray-700">{t('kiosk.screenTime.adding', { what })}</span>
        </div>
      </div>
    )
  }
  if (reward.status === 'claimed') {
    return (
      <div className="w-full text-left px-4 py-3 rounded-2xl font-medium bg-white/70 border-2 border-dashed border-sky-400">
        <div className="flex items-center gap-2">
          <span className="text-xl shrink-0">⏳</span>
          <span className="flex-1 text-base text-gray-700">{t('kiosk.screenTime.claimed', { what })}</span>
        </div>
      </div>
    )
  }
  // 2+ things to choose from -- the child picks one before the reward is claimed.
  if (needsChoice(reward)) {
    return (
      <div
        className="w-full text-left px-4 py-3 rounded-2xl font-bold
          bg-gradient-to-r from-sky-300 via-cyan-300 to-sky-400 text-sky-900
          border-2 border-sky-500 shadow-lg animate-pulse"
      >
        <div className="flex items-center gap-2 mb-2">
          <span className="text-2xl shrink-0">{icon}</span>
          <span className="flex-1 text-base">{t('kiosk.screenTime.choose', { lists, minutes: reward.minutes })}</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {reward.appChoices.map(a => (
            <button
              key={a.package}
              onClick={() => onClaim(reward.id, { app_package: a.package })}
              className="px-3 py-2 rounded-xl bg-white/80 hover:bg-white active:scale-95 font-semibold text-sm"
            >
              {a.label}
            </button>
          ))}
          {reward.offerWholeDevice && (
            <button
              onClick={() => onClaim(reward.id, { whole_device: true })}
              className="px-3 py-2 rounded-xl bg-white/80 hover:bg-white active:scale-95 font-semibold text-sm"
            >
              {t('kiosk.screenTime.wholeDevice')}
            </button>
          )}
        </div>
        {parts.length > 1 && (
          <div className="mt-2 text-sm">{t('kiosk.screenTime.andAlso', { what: describeParts(parts.slice(1), t) })}</div>
        )}
      </div>
    )
  }
  return (
    <button
      onClick={() => onClaim(reward.id)}
      className="w-full text-left px-4 py-3 rounded-2xl font-bold transition-all
        bg-gradient-to-r from-sky-300 via-cyan-300 to-sky-400 text-sky-900
        border-2 border-sky-500 shadow-lg hover:scale-[1.02] active:scale-95 animate-pulse"
    >
      <div className="flex items-center gap-2">
        <span className="text-2xl shrink-0">{icon}</span>
        <span className="flex-1 text-base">{t('kiosk.screenTime.earned', { lists, what })}</span>
      </div>
    </button>
  )
}

// ─── Rewards (recompensations) — parent-maintained goal list, read-only here ──
//
// The kiosk only ever displays this list; all editing (add/reorder/retune
// cost/redeem/undo) happens in the Admin app. `affordable` (current balance
// >= coin_cost) and `redeemed` are computed server-side (see backend's
// app/api/rewards.py), so the kiosk just renders what it's given.

const COMMON_BUCKET_ID = 'common' // must match backend/app/services/rewards.py COMMON_BUCKET_ID

type Reward = { id: number; title: string; coinCost: number; position: number; redeemed: boolean; affordable: boolean }

type BackendReward = {
  id: number; child_id: string; title: string; coin_cost: number; position: number
  redeemed: boolean; affordable: boolean; created_at: string
}

async function fetchRewards(ownerId: string): Promise<Reward[]> {
  const path = ownerId === COMMON_BUCKET_ID ? '/rewards/common' : `/children/${ownerId}/rewards`
  // Without the ones used on earlier days: the kiosk never shows them.
  const res = await fetch(`${API}${path}?scope=current`)
  if (!res.ok) throw failedRequest('rewards', res)
  const data: BackendReward[] = await res.json()
  return data
    .map(r => ({
      id: r.id, title: r.title, coinCost: r.coin_cost, position: r.position,
      redeemed: r.redeemed, affordable: r.affordable,
    }))
    .sort((a, b) => a.position - b.position)
}

// Top-of-screen strip: how many coins until the next (first non-redeemed)
// reward, plus the full remaining list as pills — neutral until affordable,
// then green. A redeemed reward is a parent-only concept (greyed out, with
// an undo) — it never reaches the kiosk's own list at all.
function RewardBanner({ rewards, balance }: { rewards: Reward[]; balance: number }) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const active = rewards.filter(r => !r.redeemed)
  if (active.length === 0) return null
  const next = active[0]
  const remaining = Math.max(0, next.coinCost - balance)

  return (
    <div className="flex flex-wrap items-center gap-2 px-3 py-1.5 rounded-xl bg-black/25">
      <span className="text-xs font-bold text-white">
        {remaining === 0
          ? t('kiosk.rewards.unlocked', { title: next.title })
          : t('kiosk.rewards.until', { count: remaining, icon, title: next.title })}
      </span>
      <div className="flex min-w-0 gap-1 flex-wrap">
        {active.map(r => (
          <span
            key={r.id}
            className={`max-w-full truncate text-[11px] font-semibold px-2 py-0.5 rounded-full transition-colors ${
              r.affordable ? 'bg-green-500 text-white' : 'bg-white/20 text-white/70'
            }`}
          >
            {r.title} · {icon}{r.coinCost}
          </span>
        ))}
      </div>
    </div>
  )
}

// ─── Countdown pressure timers ─────────────────────────────────────────────
//
// A parent-started, on-screen countdown ("stop the tablet in 5 minutes") that
// costs the child coins if it isn't acknowledged in time. The backend is the
// clock — this only ever reads `startedAt`/`durationSeconds`/`graceSeconds`
// and ticks a local 1s display timer between polls; the real deadline (and
// the coin penalty) is enforced server-side regardless of whether this kiosk
// is even online at that moment (see backend/app/services/countdowns.py).

// The Countdown type and its fetch live in SuperHero.tsx (ADR-0047), shared
// by the classic banner below and the superhero banners.

const COUNTDOWN_POLL_INTERVAL_MS = 3_000

function formatMMSS(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

type CountdownPhase = 'normal' | 'urgent' | 'grace'

const COUNTDOWN_URGENT_THRESHOLD_SECONDS = 60

function CountdownBanner({ countdown, childLabel, accent, onAcknowledge }: {
  countdown: Countdown
  childLabel: string
  accent: string
  onAcknowledge: () => void
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const [now, setNow] = useState(() => Date.now())
  const [acknowledging, setAcknowledging] = useState(false)

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1_000)
    return () => clearInterval(id)
  }, [])

  const resolved = countdown.acknowledged || countdown.penaltyApplied || countdown.cancelled
  const elapsed = (now - new Date(countdown.startedAt).getTime()) / 1000
  const mainRemaining = countdown.durationSeconds - elapsed
  const inGrace = mainRemaining <= 0
  const graceElapsed = Math.min(countdown.graceSeconds, Math.max(0, -mainRemaining))

  const phase: CountdownPhase = inGrace
    ? 'grace'
    : mainRemaining <= COUNTDOWN_URGENT_THRESHOLD_SECONDS
    ? 'urgent'
    : 'normal'

  if (resolved) {
    const outcome = countdown.acknowledged
      ? { icon: '✅', text: t('kiosk.countdown.stoppedInTime', { child: childLabel }), className: 'bg-green-600' }
      : countdown.penaltyApplied
      ? { icon: '⚡', text: t('kiosk.countdown.noAnswer', { child: childLabel, penalty: countdown.penaltyCoins, icon }), className: 'bg-red-700' }
      : null
    if (!outcome) return null
    return (
      <div className={`px-4 py-3 text-center text-white font-bold ${outcome.className}`}>
        {outcome.icon} {outcome.text}
      </div>
    )
  }

  const PHASE_STYLE: Record<CountdownPhase, { bg: string; digits: string }> = {
    normal: { bg: 'bg-black/60', digits: 'text-6xl' },
    urgent: { bg: 'bg-orange-600/90', digits: 'text-7xl' },
    // Background-color flash (see index.css's .countdown-flash), not Tailwind's
    // opacity-based animate-pulse — the digits and acknowledge button must
    // stay fully legible right when they matter most.
    grace: { bg: 'countdown-flash', digits: 'text-8xl' },
  }
  const style = PHASE_STYLE[phase]

  const handleTap = () => {
    setAcknowledging(true)
    onAcknowledge()
  }

  return (
    <div className={`flex flex-col items-center gap-1 px-4 py-3 transition-colors ${style.bg}`}>
      <span className="text-lg font-bold text-white">⏳ {childLabel} — {countdown.label}</span>
      <span className={`font-extrabold tabular-nums text-white transition-all ${style.digits}`}>
        {inGrace ? `-${formatMMSS(graceElapsed)}` : formatMMSS(mainRemaining)}
      </span>
      <span className="text-sm text-white/80">
        {inGrace
          ? t('kiosk.countdown.lastChance', { penalty: countdown.penaltyCoins, icon })
          : t('kiosk.countdown.ifNoAnswer', { penalty: countdown.penaltyCoins, icon })}
      </span>
      <button
        disabled={acknowledging}
        onClick={handleTap}
        className={`mt-1 px-6 py-2 rounded-2xl font-bold text-lg transition-all active:scale-95 ${
          acknowledging ? 'bg-white/40 text-white/70' : 'bg-white text-gray-900 hover:bg-gray-100 shadow-lg'
        }`}
        style={acknowledging ? {} : { color: accent }}
      >
        {acknowledging ? '…' : t('kiosk.countdown.acknowledge')}
      </button>
    </div>
  )
}

// ─── Grades (ADR-0028) ──────────────────────────────────────────────────────
//
// "Mes notes" grades that clear the admin's threshold — the very top of the
// screen, above even the timetable, since a new good grade is a moment worth
// celebrating on sight. Unlike homework/timetable there is no persistent
// empty state: the strip only ever mounts while something new is here to see,
// and tapping a grade removes it for good, so the whole strip can vanish
// again — grades stay an occasional celebration, not a fixture.

type GradeItem = {
  id: string; subject: string; color: string
  gradeValue: number; outOf: number; date: string; coinValue: number
  // The grade as the school writes it (« 2+ »), where the best grade is the smallest: « 2/1 »
  // would say nothing. Optional: a kiosk's cached grades predate it.
  gradeText?: string | null
}

type GradesView = { enabled: boolean; available: boolean; items: GradeItem[] }

type BackendGrade = {
  id: string; subject: string; color: string
  grade_value: number; out_of: number; date: string; coin_value: number
  grade_text?: string | null
}

type BackendGrades = { enabled: boolean; available: boolean; items: BackendGrade[] }

const EMPTY_GRADES: GradesView = { enabled: false, available: false, items: [] }

function gradeFromBackend(g: BackendGrade): GradeItem {
  return {
    id: g.id, subject: g.subject, color: g.color,
    gradeValue: g.grade_value, outOf: g.out_of, date: g.date, coinValue: g.coin_value,
    gradeText: g.grade_text ?? null,
  }
}

async function fetchGrades(childId: string): Promise<GradesView> {
  const res = await fetch(`${API}/children/${childId}/grades`)
  if (!res.ok) throw failedRequest('grades', res)
  const data: BackendGrades = await res.json()
  return { enabled: data.enabled, available: data.available, items: data.items.map(gradeFromBackend) }
}

// A grade fraction, trimming a whole-number value's trailing ".0" — Pronote
// grades are sometimes fractional (15,5) and sometimes not, and "18/20" reads
// better than "18.0/20" for the common case.
function formatGradeValue(value: number, locale: string): string {
  return Number.isInteger(value) ? String(value) : value.toLocaleString(locale)
}

function GradeRow({ item, onAcknowledge }: { item: GradeItem; onAcknowledge: (id: string) => void }) {
  const icon = useRewardUnitIcon()
  const locale = useLocale()
  return (
    <button
      onClick={() => onAcknowledge(item.id)}
      className="w-full text-left rounded-xl bg-white/95 text-gray-900 px-4 py-3
        hover:bg-white active:scale-95 transition-all shadow-md"
    >
      <div className="flex items-center gap-2">
        <span className="text-lg shrink-0">🎉</span>
        <span className="w-1.5 self-stretch rounded-full shrink-0" style={{ background: item.color }} />
        <div className="flex-1 min-w-0">
          <div className="text-sm font-bold truncate">{item.subject}</div>
          <div className="text-xs text-gray-600">
            {item.gradeText || `${formatGradeValue(item.gradeValue, locale)}/${formatGradeValue(item.outOf, locale)}`}
          </div>
        </div>
        <span className="text-xs font-bold text-amber-600 shrink-0">{icon} +{item.coinValue}</span>
      </div>
    </button>
  )
}

function GradesStrip({ grades, onAcknowledge }: {
  grades: GradesView; onAcknowledge: (id: string) => void
}) {
  const t = useT()
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2 px-2 text-sm font-semibold text-white/80">
        <span>{t('kiosk.grades.title')}</span>
        {!grades.available && <span className="text-xs opacity-75">⚠️</span>}
      </div>
      {grades.items.map(g => (
        <GradeRow key={g.id} item={g} onAcknowledge={onAcknowledge} />
      ))}
    </div>
  )
}

// ─── Documents to file (ADR-0032) ───────────────────────────────────────────
//
// Scanned school documents the system has proposed a subject for. A child taps the
// proposed subject to file the document there, or picks another if the guess is
// wrong. Like grades there is no persistent empty state: the strip only mounts while
// something is waiting, and vanishes once everything is filed. Filing under a school
// course earns a coin (ADR-0041) — decided by the backend, which says how many; nothing
// is earned for another folder, and none for deleting a scan.

type DocumentItem = {
  id: string; scannedAt: string
  proposalSubject: string | null; alternatives: string[]; docType: string | null
  // A few words of what the sheet is about, e.g. ["équation", "triangle"]. Often empty.
  hints: string[]
}

// What each folder holds, so a folder can wear its subject's colour. `subject` is the
// scanning module's neutral name for it ("Allemand" for `deutsch-plank`), never a colour.
type DocumentFolder = { name: string; subject: string | null }

type DocumentsView = {
  enabled: boolean; available: boolean; subjects: string[]
  folders: DocumentFolder[]; items: DocumentItem[]
}

type BackendDocument = {
  id: string; scanned_at: string; proposal_subject: string | null
  confidence: number; alternatives: string[]; doc_type: string | null
  hints?: string[]
}

type BackendDocuments = {
  enabled: boolean; available: boolean; subjects: string[]
  folders?: DocumentFolder[]; items: BackendDocument[]
}

const EMPTY_DOCUMENTS: DocumentsView = {
  enabled: false, available: false, subjects: [], folders: [], items: [],
}

// The cached copy on a kiosk was written by whatever version was running at the last poll,
// and is read back *before* any fresh data arrives. A field added since (`folders`, `hints`)
// is therefore missing from it, and reading it would crash the whole screen on the first
// render — a black kiosk that never gets as far as fetching anything new. So a cached view
// is filled in before it is used, and every new field of a cached shape belongs here.
function documentsFromCache(cached: Partial<DocumentsView> | undefined): DocumentsView {
  if (!cached) return EMPTY_DOCUMENTS
  return {
    enabled: cached.enabled ?? false,
    available: cached.available ?? false,
    subjects: cached.subjects ?? [],
    folders: cached.folders ?? [],
    items: (cached.items ?? []).map(item => ({ ...item, hints: item.hints ?? [] })),
  }
}

function documentFromBackend(d: BackendDocument): DocumentItem {
  return {
    id: d.id, scannedAt: d.scanned_at,
    proposalSubject: d.proposal_subject, alternatives: d.alternatives, docType: d.doc_type,
    hints: d.hints ?? [],
  }
}

async function fetchDocuments(childId: string): Promise<DocumentsView> {
  const res = await fetch(`${API}/children/${childId}/documents`)
  if (!res.ok) throw failedRequest('documents', res)
  const data: BackendDocuments = await res.json()
  return {
    enabled: data.enabled, available: data.available, subjects: data.subjects,
    folders: data.folders ?? [], items: data.items.map(documentFromBackend),
  }
}

// The proposal first, then its runners-up, then everything else — so the most likely
// correction is one tap away and nothing is ever out of reach. Never a subject the
// backend did not offer, since filing anywhere else would be refused.
function subjectChoices(doc: DocumentItem, subjects: string[]): string[] {
  const offered = new Set(subjects)
  const ordered = [
    ...(doc.proposalSubject ? [doc.proposalSubject] : []),
    ...doc.alternatives.filter(s => offered.has(s)),
    ...subjects,
  ]
  return [...new Set(ordered)]
}

// "aujourd'hui à 12:09" / "hier à 12:09" / "samedi 20 septembre à 12:09" — a child
// finds their document by when it was scanned, so the day matters more than the date.
function formatScanTime(iso: string, t: T, locale: string): string {
  const scanned = new Date(iso)
  if (Number.isNaN(scanned.getTime())) return ''
  const time = scanned.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const daysAgo = Math.round((startOfDay(new Date()) - startOfDay(scanned)) / 86_400_000)
  if (daysAgo === 0) return t('kiosk.documents.today', { time })
  if (daysAgo === 1) return t('kiosk.documents.yesterday', { time })
  const day = scanned.toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long' })
  return t('kiosk.documents.onDay', { day, time })
}

// A folder's own colour as a small dot, or nothing when it has none.
function ColourDot({ colour, ring }: { colour: string | null; ring?: boolean }) {
  if (!colour) return null
  return (
    <span
      className="inline-block w-2.5 h-2.5 rounded-full mr-1.5 align-middle"
      style={{ background: colour, boxShadow: ring ? '0 0 0 2px #fff' : '0 0 0 1px rgba(0,0,0,0.15)' }}
    />
  )
}

function DocumentCard({ doc, subjects, colourOf, onFile, onTrash }: {
  doc: DocumentItem; subjects: string[]; colourOf: (folder: string) => string | null
  onFile: (id: string, subject: string) => void
  onTrash: (id: string) => void
}) {
  // With a proposal the child first sees just the one-tap accept; without one there is
  // nothing to accept, so the choices are shown straight away.
  const [choosing, setChoosing] = useState(doc.proposalSubject === null)
  const choices = subjectChoices(doc, subjects)
  // Deleting asks twice: a wall screen is tapped by mistake, and by a sibling.
  const [confirmingDelete, setConfirmingDelete] = useState(false)
  // The card wears the proposed subject's colour down its edge, like a homework row does.
  const proposedColour = doc.proposalSubject ? colourOf(doc.proposalSubject) : null
  const t = useT()
  const locale = useLocale()

  return (
    <div
      className="rounded-xl bg-white/95 text-gray-900 px-4 py-3 shadow-md flex flex-col gap-2"
      style={proposedColour ? { borderLeft: `6px solid ${proposedColour}` } : undefined}
    >
      <div className="flex items-center gap-2 text-xs text-gray-600">
        <span className="text-lg shrink-0">📄</span>
        <span className="flex-1 min-w-0 truncate">{t('kiosk.documents.scan', { when: formatScanTime(doc.scannedAt, t, locale) })}</span>
        {doc.docType && (
          <span className="px-2 py-0.5 rounded-full bg-gray-200 font-semibold shrink-0">
            {doc.docType}
          </span>
        )}
      </div>

      {/* What the sheet is about, from the words the classifier recognised — never a line of
          the page itself, since this is a wall screen. */}
      {doc.hints.length > 0 && (
        <div className="text-sm text-gray-700">
          <span className="text-gray-500">{t('kiosk.documents.about')}</span>
          <span className="font-semibold">{doc.hints.join(' · ')}</span>
        </div>
      )}

      {doc.proposalSubject && !choosing && (
        <>
          <button
            onClick={() => onFile(doc.id, doc.proposalSubject as string)}
            className="w-full py-3 rounded-xl bg-green-500 text-white font-bold text-base
              hover:bg-green-600 active:scale-95 transition-all shadow-sm"
          >
            <ColourDot colour={proposedColour} ring />
            {t('kiosk.documents.fileIn', { subject: doc.proposalSubject })}
          </button>
          <button
            onClick={() => setChoosing(true)}
            className="self-center text-sm text-gray-500 underline py-1"
          >
            {t('kiosk.documents.notThat')}
          </button>
        </>
      )}

      {choosing && (
        <>
          <div className="text-sm font-semibold text-gray-700">
            {doc.proposalSubject ? t('kiosk.documents.whichSubjectThen') : t('kiosk.documents.whichSubject')}
          </div>
          <div className="flex flex-wrap gap-2">
            {choices.map(subject => (
              <button
                key={subject}
                onClick={() => onFile(doc.id, subject)}
                className={`px-3 py-2 rounded-full text-sm font-semibold active:scale-95 transition-all ${
                  subject === doc.proposalSubject
                    ? 'bg-green-500 text-white hover:bg-green-600'
                    : 'bg-gray-100 text-gray-800 hover:bg-gray-200'
                }`}
              >
                <ColourDot colour={colourOf(subject)} />
                {subject}
              </button>
            ))}
          </div>
        </>
      )}

      {confirmingDelete ? (
        <div className="flex flex-wrap items-center justify-end gap-2 pt-1 border-t border-gray-200">
          <span className="text-sm font-semibold text-gray-700">{t('kiosk.documents.deleteQuestion')}</span>
          <button
            onClick={() => onTrash(doc.id)}
            className="px-4 py-2 rounded-full bg-red-500 text-white text-sm font-bold
              hover:bg-red-600 active:scale-95 transition-all"
          >
            {t('kiosk.documents.yesDelete')}
          </button>
          <button
            onClick={() => setConfirmingDelete(false)}
            className="px-4 py-2 rounded-full bg-gray-100 text-gray-800 text-sm font-semibold
              hover:bg-gray-200 active:scale-95 transition-all"
          >
            {t('kiosk.documents.no')}
          </button>
        </div>
      ) : (
        <button
          onClick={() => setConfirmingDelete(true)}
          className="self-end text-sm text-gray-500 hover:text-red-600 py-2 px-2"
        >
          {t('kiosk.documents.delete')}
        </button>
      )}
    </div>
  )
}

function DocumentsStrip({ documents, colourOf, onFile, onTrash }: {
  documents: DocumentsView; colourOf: (folder: string) => string | null
  onFile: (id: string, subject: string) => void
  onTrash: (id: string) => void
}) {
  const t = useT()
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2 px-2 text-sm font-semibold text-white/80">
        <span>{t('kiosk.documents.title', { count: documents.items.length })}</span>
        {!documents.available && <span className="text-xs opacity-75">⚠️</span>}
      </div>
      {documents.items.map(d => (
        <DocumentCard
          key={d.id} doc={d} subjects={documents.subjects} colourOf={colourOf}
          onFile={onFile} onTrash={onTrash}
        />
      ))}
    </div>
  )
}

// ─── Timetable (ADR-0026) ───────────────────────────────────────────────────
//
// Today's and the next school day's class periods, read-only, above the
// homework strip — the first thing on screen. A lesson has nothing to tick;
// the whole point is a glance fast enough to answer "which books do I need".

type LessonItem = {
  id: string; subject: string; color: string
  start: string; end: string; room: string; teacher: string; canceled: boolean
}

type TimetableView = {
  enabled: boolean; available: boolean
  today: LessonItem[]; nextSchoolDay: LessonItem[]; nextSchoolDayDate: string | null
}

type BackendLesson = {
  id: string; subject: string; color: string; start: string; end: string
  room: string; teacher: string; canceled: boolean
}

type BackendTimetable = {
  enabled: boolean; available: boolean
  today: BackendLesson[]; next_school_day: BackendLesson[]; next_school_day_date: string | null
}

const EMPTY_TIMETABLE: TimetableView = {
  enabled: false, available: false, today: [], nextSchoolDay: [], nextSchoolDayDate: null,
}

function timetableLessonFromBackend(l: BackendLesson): LessonItem {
  return {
    id: l.id, subject: l.subject, color: l.color, start: l.start, end: l.end,
    room: l.room, teacher: l.teacher, canceled: l.canceled,
  }
}

async function fetchTimetable(childId: string): Promise<TimetableView> {
  const res = await fetch(`${API}/children/${childId}/timetable`)
  if (!res.ok) throw failedRequest('timetable', res)
  const data: BackendTimetable = await res.json()
  return {
    enabled: data.enabled,
    available: data.available,
    today: data.today.map(timetableLessonFromBackend),
    nextSchoolDay: data.next_school_day.map(timetableLessonFromBackend),
    nextSchoolDayDate: data.next_school_day_date,
  }
}

function lessonTime(iso: string, locale: string): string {
  return new Date(iso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
}

function nextSchoolDayLabel(isoDate: string | null, locale: string): string {
  if (!isoDate) return ''
  // Seen ahead during the holidays: "lundi" alone would read as next Monday.
  const far = daysUntil(isoDate) > HOLIDAY_RETURN_DAYS
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString(
    locale, far ? { weekday: 'long', day: 'numeric', month: 'long' } : { weekday: 'long' },
  )
}

function LessonChip({ lesson }: { lesson: LessonItem }) {
  const locale = useLocale()
  return (
    <div
      className={`flex items-center gap-1.5 px-2 py-1 rounded-lg bg-white/95 text-gray-900 text-xs
        ${lesson.canceled ? 'opacity-50' : ''}`}
    >
      {/* Same subject colour as homework — one palette, so a child recognises
          "the blue one" whether it's on today's schedule or tonight's devoirs.
          Wider than homework's own bar (w-1.5): a fast colour glance is the
          whole point of this strip, so the swatch gets more real estate here. */}
      <span className="w-6 self-stretch rounded-full shrink-0" style={{ background: lesson.color }} />
      <span
        className="font-semibold truncate flex-1 min-w-0"
        style={lesson.canceled ? { textDecoration: 'line-through' } : {}}
      >
        {lesson.subject}
      </span>
      {lesson.room && <span className="text-gray-500 truncate max-w-[40%] shrink">{lesson.room}</span>}
      <span className="text-gray-500 shrink-0">{lessonTime(lesson.start, locale)}</span>
    </div>
  )
}

function dayClock(iso: string): string {
  const d = new Date(iso)
  return `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`
}

// The school day's span — first lesson's start to last lesson's end, ignoring
// cancelled lessons (a cancelled first period means a later start). Null when
// nothing is actually held that day.
function schoolDaySpan(lessons: LessonItem[], t: T): { start: string; end: string; room: string } | null {
  const held = lessons.filter(l => !l.canceled)
  if (held.length === 0) return null
  const first = held.reduce((a, l) => (new Date(l.start) < new Date(a.start) ? l : a), held[0])
  const end = held.reduce((a, l) => (new Date(l.end) > new Date(a) ? l.end : a), held[0].end)
  return { start: dayClock(first.start), end: dayClock(end), room: dayRoom(held, first, t) }
}

// Where to go: the one room when the whole day happens there (typical in
// primary school), else the first lesson's room — the one that matters when
// leaving home. `?? ''`: a lesson cached before rooms were read has none.
function dayRoom(held: LessonItem[], first: LessonItem, t: T): string {
  const rooms = [...new Set(held.map(l => (l.room ?? '').trim()).filter(Boolean))]
  if (rooms.length === 0) return ''
  if (rooms.length === 1) return t('kiosk.timetable.inRoom', { room: rooms[0] })
  const firstRoom = (first.room ?? '').trim()
  return firstRoom ? t('kiosk.timetable.firstRoom', { room: firstRoom }) : ''
}

// One big, plain line above the two columns: when does school start and end
// today? Falls back to the next school day when there is no class today.
function SchoolDayLine({ timetable }: { timetable: TimetableView }) {
  const t = useT()
  const locale = useLocale()
  const today = schoolDaySpan(timetable.today, t)
  const next = schoolDaySpan(timetable.nextSchoolDay, t)
  const nextLabel = nextSchoolDayLabel(timetable.nextSchoolDayDate, locale)
  let text: string
  if (today) text = t('kiosk.timetable.today', { start: today.start, end: today.end, room: today.room })
  else if (next && nextLabel) text = t('kiosk.timetable.nextDay', { day: nextLabel, start: next.start, end: next.end, room: next.room })
  else text = t('kiosk.timetable.noSchoolToday')
  return (
    <div className="px-3 py-1.5 rounded-xl bg-white/95 text-gray-900 text-lg font-black first-letter:uppercase">
      🏫 {text}
    </div>
  )
}

function TimetableColumn({ label, lessons }: { label: string; lessons: LessonItem[] }) {
  const t = useT()
  return (
    <div className="flex-1 flex flex-col gap-1 min-w-0">
      <div className="text-xs font-bold text-white/80 capitalize px-1">{label}</div>
      {lessons.length === 0 && (
        <div className="px-2 py-1 rounded-lg bg-white/10 text-white/60 text-xs">{t('kiosk.timetable.noSchool')}</div>
      )}
      {lessons.map(l => <LessonChip key={l.id} lesson={l} />)}
    </div>
  )
}

// The guide to the offline pack (ADR-0045). GitHub for now; kidstada.fr once the docs are
// published there (ADR-0059).
const OFFLINE_EXPORT_GUIDE_URL = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/offline-kiosk-export.md'

// During school holidays (ADR-0061) the whole school area is this one small line, so the
// holidays don't fill the screen with a timetable two weeks away. The full date without the
// year: "lundi" alone would read as tomorrow, and no year keeps screenshots valid.
// Below it, what the school has already put online for the way back, and a tap to see it: the
// school area then opens as on a school day, until a second tap or HOLIDAY_PEEK_MS.
// Last, a hint: going away? The kiosk can come too (the offline pack). ▸ opens a QR code
// to the guide, for the parent's phone.
const HOLIDAY_PEEK_MS = 5 * 60_000

function HolidayLine({ holiday, homeworkCount, gradeCount, schoolOpen, onToggleSchool }: {
  holiday: Holiday; homeworkCount: number; gradeCount: number
  schoolOpen: boolean; onToggleSchool: () => void
}) {
  const t = useT()
  const locale = useLocale()
  const [open, setOpen] = useState(false)
  const day = holiday.returnDate
    ? new Date(`${holiday.returnDate}T00:00:00`).toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long' })
    : ''
  const news = [
    t(holiday.returnDate ? 'kiosk.timetable.holidayTimetableReady' : 'kiosk.timetable.holidayTimetableNotYet'),
    ...(homeworkCount > 0 ? [t('kiosk.timetable.holidayHomework', { count: homeworkCount })] : []),
    ...(gradeCount > 0 ? [t('kiosk.timetable.holidayGrades', { count: gradeCount })] : []),
  ].join(' · ')
  const somethingToSee = holiday.returnDate !== null || homeworkCount > 0 || gradeCount > 0
  return (
    <div className="px-3 py-1 rounded-xl bg-white/10 text-white/80 text-sm">
      <div className="font-semibold">
        🏖️ {day ? t('kiosk.timetable.holidaysUntil', { day }) : t('kiosk.timetable.holidays')}
      </div>
      {somethingToSee ? (
        <button
          onClick={onToggleSchool}
          aria-expanded={schoolOpen}
          className="block w-full my-1 px-2 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-left text-white"
        >
          🏫 {news} <span className="inline-block px-1.5 rounded-full bg-white/15">{schoolOpen ? '▾' : '▸'}</span>
        </button>
      ) : (
        <div className="text-xs text-white/70">🏫 {news}</div>
      )}
      <button
        onClick={() => setOpen(o => !o)}
        aria-expanded={open}
        className="mt-0.5 text-xs text-white/70 hover:text-white text-left"
      >
        💡 {t('kiosk.timetable.offlineHint')} <span className="inline-block px-1.5 rounded-full bg-white/15">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div className="flex items-center gap-3 mt-1.5 mb-1">
          <div className="shrink-0"><LinkQrCode url={OFFLINE_EXPORT_GUIDE_URL} size={120} /></div>
          <span className="text-xs text-white/80">{t('kiosk.timetable.offlineHintScan')}</span>
        </div>
      )}
    </div>
  )
}

// Two columns, no interaction: unlike homework there is nothing to tick or
// reveal further, so this is deliberately just a fast glance — no open state,
// no panel, nothing to tap.
function TimetableStrip({ timetable }: { timetable: TimetableView }) {
  const t = useT()
  const locale = useLocale()
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-2 px-2 text-sm font-semibold text-white/80">
        <span>{t('kiosk.timetable.title')}</span>
        {!timetable.available && <span className="text-xs opacity-75">⚠️</span>}
      </div>
      <SchoolDayLine timetable={timetable} />
      <div className="flex gap-2">
        <TimetableColumn label={t('kiosk.timetable.todayColumn')} lessons={timetable.today} />
        <TimetableColumn
          label={nextSchoolDayLabel(timetable.nextSchoolDayDate, locale) || '…'}
          lessons={timetable.nextSchoolDay}
        />
      </div>
    </div>
  )
}

// ─── Homework (ADR-0023) ────────────────────────────────────────────────────
//
// Homework comes from a provider module the backend fronts (ADR-0022), never
// from Google Tasks. It gets its own surface rather than being mixed into the
// chore sections — it is school work, with a due date rather than a day-code —
// but a shortened, tickable strip still sits inline in the timeline, because
// something due tonight that lives behind a button may as well not exist.
//
// What is visible is the backend's call, not the screen's: the backend always
// returns everything due up to the base horizon (tomorrow), and `days` asks it
// to reveal further. `availableBeyond` is what is still hidden — the offer the
// "load more" control makes, and worth more coins when taken up.

type HomeworkItem = {
  id: string; subject: string; color: string; description: string
  dueDate: string; done: boolean; ahead: boolean; coinValue: number
  // External web links (videos, pages) — flagged with small icons, never opened here.
  links: string[]
}

type HomeworkView = {
  enabled: boolean; available: boolean; items: HomeworkItem[]
  revealedExtraDays: number; maxExtraDays: number
  aheadBonusCoins: number; availableBeyond: number
}

type BackendHomework = {
  enabled: boolean; available: boolean
  items: { id: string; subject: string; color: string; description: string
    due_date: string; done: boolean; ahead: boolean; coin_value: number
    links?: string[] }[]
  revealed_extra_days: number; max_extra_days: number
  ahead_bonus_coins: number; available_beyond: number
}

const EMPTY_HOMEWORK: HomeworkView = {
  enabled: false, available: false, items: [], revealedExtraDays: 0,
  maxExtraDays: 0, aheadBonusCoins: 0, availableBeyond: 0,
}

// Same reason as documentsFromCache: a kiosk's cached homework may predate `links` (#82),
// and HomeworkLinkBadges read it on the very first render — that blacked out the kiosk.
function homeworkFromCache(cached: Partial<HomeworkView> | undefined): HomeworkView {
  if (!cached) return EMPTY_HOMEWORK
  return {
    enabled: cached.enabled ?? false,
    available: cached.available ?? false,
    items: (cached.items ?? []).map(item => ({ ...item, links: item.links ?? [] })),
    revealedExtraDays: cached.revealedExtraDays ?? 0,
    maxExtraDays: cached.maxExtraDays ?? 0,
    aheadBonusCoins: cached.aheadBonusCoins ?? 0,
    availableBeyond: cached.availableBeyond ?? 0,
  }
}

async function fetchHomework(childId: string, extraDays: number | null): Promise<HomeworkView> {
  const query = extraDays === null ? '' : `?extra_days=${extraDays}`
  const res = await fetch(`${API}/children/${childId}/homework${query}`)
  if (!res.ok) throw failedRequest('homework', res)
  const data: BackendHomework = await res.json()
  return {
    enabled: data.enabled,
    available: data.available,
    items: data.items.map(i => ({
      id: i.id, subject: i.subject, color: i.color, description: i.description,
      dueDate: i.due_date, done: i.done, ahead: i.ahead, coinValue: i.coin_value,
      links: i.links ?? [],
    })),
    revealedExtraDays: data.revealed_extra_days,
    maxExtraDays: data.max_extra_days,
    aheadBonusCoins: data.ahead_bonus_coins,
    availableBeyond: data.available_beyond,
  }
}

// Whole days between today and a YYYY-MM-DD due date, in local terms.
function daysUntil(dueDate: string): number {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const due = new Date(`${dueDate}T00:00:00`)
  return Math.round((due.getTime() - today.getTime()) / 86_400_000)
}

function dueLabel(dueDate: string, t: T, locale: string): string {
  const delta = daysUntil(dueDate)
  if (delta < 0) return t('kiosk.homework.late')
  if (delta === 0) return t('kiosk.homework.today')
  if (delta === 1) return t('kiosk.homework.tomorrow')
  if (delta < 7) {
    return new Date(`${dueDate}T00:00:00`).toLocaleDateString(locale, { weekday: 'long' })
  }
  return new Date(`${dueDate}T00:00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'short' })
}

// Tapping a row does NOT tick it: it opens the item large enough to read properly (see
// HomeworkDetail), and the tick is a deliberate second step there. A wall screen is tapped by
// mistake, by siblings, and by children who have not read what they are ticking.
function HomeworkRow({ item, compact, onSelect }: {
  item: HomeworkItem; compact: boolean; onSelect: (id: string) => void
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const locale = useLocale()
  const late = !item.done && daysUntil(item.dueDate) < 0
  return (
    <button
      disabled={item.done}
      onClick={() => !item.done && onSelect(item.id)}
      className={`w-full text-left rounded-xl bg-white/95 text-gray-900 transition-all
        ${compact ? 'px-3 py-2' : 'px-4 py-3'}
        ${item.done ? 'opacity-50 cursor-default' : 'hover:bg-white active:scale-95 cursor-pointer shadow-md'}
      `}
      style={late ? { border: '2px solid #dc2626' } : {}}
    >
      <div className="flex items-center gap-2">
        <span className="text-lg shrink-0">{item.done ? '✅' : '⬜'}</span>
        {/* The subject's own colour, as published by the school's system */}
        <span className="w-1.5 self-stretch rounded-full shrink-0" style={{ background: item.color }} />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-1.5 min-w-0">
            <span className={`text-sm font-bold truncate ${item.done ? 'line-through' : ''}`}>
              {item.subject}
            </span>
            <HomeworkLinkBadges links={item.links} size={compact ? 14 : 16} />
          </div>
          <div className={`text-xs text-gray-600 ${compact ? 'truncate' : ''}`}>
            {item.description || '—'}
          </div>
        </div>
        <div className="flex flex-col items-end shrink-0 gap-0.5">
          <span className={`text-xs font-semibold ${late ? 'text-red-600' : 'text-gray-500'}`}>
            {dueLabel(item.dueDate, t, locale)}
          </span>
          {!item.done && item.ahead && (
            <span className="text-xs font-bold text-amber-600">{icon} +{item.coinValue}</span>
          )}
        </div>
      </div>
    </button>
  )
}

// The inline strip: enough to act on without opening anything, plus the way in.
const homeworkDue = (homework: HomeworkView) => homework.items.filter(i => !i.done && !i.ahead)

function HomeworkStrip({ homework, onOpen, onSelect }: {
  homework: HomeworkView; onOpen: () => void; onSelect: (id: string) => void
}) {
  // Everything actually due — overdue, today, and the next day that has
  // homework — is listed in full. This is the work that has to happen tonight,
  // so a truncated list is the one thing the strip must not do: homework a
  // child cannot see is homework they will not do, and "+ 2 autres…" reads as
  // optional detail rather than as two more pieces of real work.
  const dueNow = homeworkDue(homework)
  // Work-ahead items only appear here once the child has revealed them, and
  // they stay in the panel — they are deliberately extra, not tonight's list.
  const aheadOutstanding = homework.items.filter(i => !i.done && i.ahead)
  const t = useT()

  return (
    <div className="flex flex-col gap-2">
      <button
        onClick={onOpen}
        className="flex items-center gap-2 px-2 py-1 rounded-lg text-sm font-semibold
          bg-black/20 text-white/80 hover:bg-black/30 active:scale-95 transition-all"
      >
        <span>{t('kiosk.homework.toDo')}</span>
        {!homework.available && <span className="text-xs opacity-75">⚠️</span>}
        <span className="ml-auto text-xs opacity-75">{t('kiosk.homework.seeAll')}</span>
      </button>

      {dueNow.map(i => (
        <HomeworkRow key={i.id} item={i} compact onSelect={onSelect} />
      ))}

      {dueNow.length === 0 && homework.available && (
        <div className="px-3 py-2 rounded-xl bg-white/15 text-white/80 text-xs">
          {t('kiosk.homework.nothingTomorrow')}
        </div>
      )}

      {aheadOutstanding.length > 0 && (
        <button onClick={onOpen} className="text-xs text-white/70 hover:text-white text-left px-2">
          {t('kiosk.homework.aheadCount', { count: aheadOutstanding.length })}
        </button>
      )}
    </div>
  )
}

function HomeworkPanel({ homework, busy, onClose, onSelect, onRevealMore }: {
  homework: HomeworkView; busy: boolean; onClose: () => void
  onSelect: (id: string) => void; onRevealMore: () => void
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const locale = useLocale()
  // Group by due date so the panel reads as "what's due when", which is how a
  // child (and a parent looking over their shoulder) thinks about homework.
  const groups: { dueDate: string; items: HomeworkItem[] }[] = []
  for (const item of homework.items) {
    const last = groups[groups.length - 1]
    if (last && last.dueDate === item.dueDate) last.items.push(item)
    else groups.push({ dueDate: item.dueDate, items: [item] })
  }

  const canRevealMore = homework.revealedExtraDays < homework.maxExtraDays

  return (
    <div className="absolute inset-0 z-40 flex flex-col bg-black/70 backdrop-blur-sm p-4 gap-3">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-extrabold text-white">{t('kiosk.homework.mine')}</h2>
        <button
          onClick={onClose}
          className="px-4 py-2 rounded-xl bg-white/90 text-gray-900 font-bold active:scale-95"
        >
          ✕ {t('kiosk.common.close')}
        </button>
      </div>

      {!homework.available && (
        <div className="text-center text-amber-100 text-xs py-1.5 rounded-xl bg-amber-900/60">
          {t('kiosk.homework.notUpToDate')}
        </div>
      )}

      <div className="flex-1 flex flex-col gap-4 overflow-y-auto">
        {groups.map(group => (
          <div key={group.dueDate} className="flex flex-col gap-2">
            <div className="text-sm font-bold text-white/90 px-1 capitalize">
              {t('kiosk.homework.dueFor', { when: dueLabel(group.dueDate, t, locale) })}
            </div>
            {group.items.map(i => (
              <HomeworkRow key={i.id} item={i} compact={false} onSelect={onSelect} />
            ))}
          </div>
        ))}

        {groups.length === 0 && (
          <div className="text-center text-white/80 py-8">{t('kiosk.homework.none')}</div>
        )}

        {/* The work-ahead offer. Stating the count and the bonus is the whole
            incentive — "there is more, and it pays extra". */}
        {homework.availableBeyond > 0 && canRevealMore && (
          <button
            disabled={busy}
            onClick={onRevealMore}
            className="w-full px-4 py-3 rounded-2xl font-bold bg-amber-400 text-amber-950
              hover:bg-amber-300 active:scale-95 transition-all disabled:opacity-60"
          >
            {t('kiosk.homework.workAhead', { count: homework.availableBeyond })}
            {homework.aheadBonusCoins > 0 && (
              <span className="block text-xs font-semibold opacity-80">
                {t('kiosk.homework.aheadBonus', { coins: homework.aheadBonusCoins, icon })}
              </span>
            )}
          </button>
        )}
      </div>
    </div>
  )
}

// One homework item, large. Reached by tapping a row in the strip or in the panel; closing it
// goes back to wherever the child was, and only "Terminé" ticks the item and earns its coin.
function HomeworkDetail({ item, onClose, onDone }: {
  item: HomeworkItem; onClose: () => void; onDone: (id: string) => void
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const locale = useLocale()
  const late = daysUntil(item.dueDate) < 0

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    // Tapping outside the card closes it, which is always safe: nothing is ticked.
    <div
      role="dialog" aria-modal="true" aria-label={t('kiosk.homework.dialogLabel', { subject: item.subject })}
      className="absolute inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-full flex flex-col gap-4 rounded-2xl bg-white text-gray-900 p-5 shadow-2xl"
        style={{ borderLeft: `10px solid ${item.color}` }}
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-2xl font-extrabold break-words">{item.subject}</div>
            <div className={`text-sm font-semibold ${late ? 'text-red-600' : 'text-gray-500'}`}>
              {late ? t('kiosk.homework.lateTitle') : t('kiosk.homework.dueFor', { when: dueLabel(item.dueDate, t, locale) })}
            </div>
          </div>
          {item.ahead && (
            <span className="shrink-0 px-2 py-1 rounded-full bg-amber-100 text-amber-800 text-xs font-bold">
              {t('kiosk.homework.aheadBadge')}
            </span>
          )}
        </div>

        {/* The whole point of this view: the text at a size a child can actually read, and the
            full text — the rows truncate it to one line. Long notes scroll. */}
        <div className="flex-1 min-h-0 overflow-y-auto text-xl leading-relaxed whitespace-pre-wrap break-words">
          {item.description || t('kiosk.homework.noDetail')}
        </div>

        <HomeworkLinkList links={item.links} />

        <div className="flex gap-3">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-4 rounded-xl bg-gray-100 text-gray-800 text-lg font-bold
              hover:bg-gray-200 active:scale-95 transition-all"
          >
            ✕ {t('kiosk.common.close')}
          </button>
          <button
            onClick={() => onDone(item.id)}
            className="flex-[2] px-4 py-4 rounded-xl bg-green-500 text-white text-lg font-extrabold
              hover:bg-green-600 active:scale-95 transition-all shadow-md"
          >
            {t('kiosk.homework.done')}
            {item.coinValue > 0 && <span className="ml-2 font-bold">+{item.coinValue} {icon}</span>}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Task card ────────────────────────────────────────────────────────────────

// Every task still to do looks the same, with or without a time: it can be ticked at any moment,
// and a dimmed card read as « not for me ». The time itself is shown on the card.
function TaskCard({ task, accent, onComplete }: {
  task: Task; accent: string; onComplete: (id: string) => void
}) {
  const t = useT()
  const locale = useLocale()
  const timeLabel = task.startIso
    ? new Date(task.startIso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
    : null

  // Only ever set while completed — a parent's reset (undo) clears completedAt
  // server-side, so this line simply disappears along with the checkmark.
  const completedLabel = task.completed && task.completedAt
    ? t('kiosk.tasks.doneAt', { time: new Date(task.completedAt).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }) })
    : null

  // A ticked task can't be unticked on the kiosk (only a parent's undo in Admin), so it
  // shrinks to about half its height: one line, smaller text, "done at" on the same line.
  // The space goes to what's still to do.
  if (task.completed) {
    return (
      <button
        disabled
        className="w-full text-left px-3 py-1 rounded-xl font-medium transition-all bg-white/95 text-gray-900 cursor-default opacity-35"
      >
        <div className="flex items-center gap-1.5">
          <span className="text-sm shrink-0">✅</span>
          <span className="flex-1 min-w-0 truncate text-sm line-through">{task.summary}</span>
          {completedLabel && <span className="text-xs text-gray-500 shrink-0">{completedLabel}</span>}
        </div>
      </button>
    )
  }

  return (
    <button
      onClick={() => onComplete(task.id)}
      className="w-full text-left px-4 py-3 rounded-2xl font-medium transition-all bg-white/95 text-gray-900
        hover:bg-white active:scale-95 cursor-pointer shadow-md"
      style={{ border: `3px solid ${accent}` }}
    >
      <div className="flex items-center gap-2">
        <span className="text-xl shrink-0">⬜</span>
        <span className="flex-1 text-base">{task.summary}</span>
        {timeLabel && <span className="text-sm font-bold text-orange-700 shrink-0">{timeLabel}</span>}
      </div>
    </button>
  )
}

// ─── Task sections ──────────────────────────────────────────────────────────
//
// A section is one Google Tasks list — keyed by its own id (sectionId), not by
// its label text, since two different lists (e.g. two different day-codes) can
// legitimately share the same freetext label. Sections render in the order
// their lists first appear in the backend's response, which follows Google
// Tasks' own list order — so a parent can reorder sections there.

type Section = { key: string; label: string; tasks: Task[] }

// Returns Infinity for anything that isn't a real "HH:MM" — sorts deterministically
// to the end instead of poisoning comparisons with NaN. Used for a task's own
// title-derived time (within a section) and for bonuses' own hourly time_band —
// list scheduling itself no longer carries a time (ADR-0019).
function timeToMinutes(hhmm: string): number {
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm)
  if (!match) return Infinity
  return Number(match[1]) * 60 + Number(match[2])
}

function buildSections(tasks: Task[]): Section[] {
  const byKey = new Map<string, Section>()

  for (const t of tasks) {
    const key = t.sectionId ?? `label:${t.sectionLabel ?? ''}`
    if (!byKey.has(key)) byKey.set(key, { key, label: t.sectionLabel ?? '', tasks: [] })
    byKey.get(key)!.tasks.push(t)
  }

  // A task's own time (from its own title, or a Kids-TaDa task's time field) still sorts it
  // within its section; ties fall back to the order a parent set in Admin (Kids-TaDa lists,
  // ADR-0063), else to alphabetical order by title.
  for (const section of byKey.values()) {
    section.tasks.sort((a, b) => {
      const am = a.startIso ? timeToMinutes(a.startIso.slice(11, 16)) : Infinity
      const bm = b.startIso ? timeToMinutes(b.startIso.slice(11, 16)) : Infinity
      if (am !== bm) return am - bm
      if (typeof a.order === 'number' && typeof b.order === 'number' && a.order !== b.order) return a.order - b.order
      return a.summary.localeCompare(b.summary)
    })
  }

  return [...byKey.values()]
}

// ─── Auto-focus scrolling (ADR-0027) ───────────────────────────────────────
//
// The task column ratchets its scroll focus forward through sections, one at
// a time, never backward: a section is "cleared" once every one of its tasks
// is ticked, or once the *next* section's own earliest timed task (the same
// per-task HH:MM shown on its card, since a list itself carries no
// time — ADR-0019) has arrived, whichever comes first. Chained, so clearing
// several sections at once (e.g. after being away from the screen a while)
// walks the focus all the way to wherever it now belongs.

function sectionAllDone(section: Section): boolean {
  return section.tasks.length > 0 && section.tasks.every(t => t.completed)
}

// The earliest own-title time among a section's tasks, or Infinity when none
// of them carry one — such a section never triggers the time-based advance,
// only the all-done one.
function sectionStartMinutes(section: Section): number {
  let min = Infinity
  for (const t of section.tasks) {
    if (t.startIso) min = Math.min(min, timeToMinutes(t.startIso.slice(11, 16)))
  }
  return min
}

// ─── Task section ─────────────────────────────────────────────────────────────

function TaskSection({ section, index, accent, onComplete, registerRef, footer }: {
  section: Section
  // This section's 1-based position among today's sections — "Liste N" is how a
  // completion is announced (ScreenTimeCard), so the header names the same number.
  index?: number
  accent: string
  onComplete: (id: string) => void
  registerRef?: (el: HTMLDivElement | null) => void
  // Anything earned by finishing this section — its screen-time reward (ADR-0046).
  footer?: React.ReactNode
}) {
  const t = useT()
  return (
    <div ref={registerRef} className="flex flex-col gap-2">
      {section.label && (
        <div className="flex items-center gap-2 px-2 py-1 rounded-lg text-sm font-semibold bg-black/20 text-white/80">
          <span>{index ? t('kiosk.tasks.list', { n: index, label: section.label }) : section.label}</span>
        </div>
      )}
      {section.tasks.map(t => (
        <TaskCard
          key={t.id} task={t} accent={accent} onComplete={onComplete}
        />
      ))}
      {footer}
    </div>
  )
}

// Today's gained/lost coins shown side by side rather than netted — a big
// same-day loss (a reward redemption, a countdown penalty) would otherwise
// cancel out what was earned and show a confusing net figure like "-195".
function TodaySummary({ gained, lost }: { gained: number; lost: number }) {
  return (
    <>
      <span className="text-emerald-300">+{gained}</span>
      {lost > 0 && <span className="text-rose-300"> -{lost}</span>}
    </>
  )
}

// ─── Child panel ──────────────────────────────────────────────────────────────

type ChildPanelCache = {
  tasks: Task[]; coins: number; coinsGainedToday: number; coinsLostToday: number
  bonuses: Bonus[]; rewards: Reward[]; screenTime?: ScreenTimeReward[]
  listIssues: ListIssue[]; homework?: HomeworkView; timetable?: TimetableView; grades?: GradesView
  documents?: DocumentsView
  // ADR-0056 — optional: a cache written before it has none (kiosk-cache-safe-changes).
  setup?: TaskSetup | null
}

function ChildPanel({ childId, name, bg, accent, coinPool, onCoinsChange, superHero, onSuperHeroStarted, onGoogleConnection, confirmSeconds, crowded }: {
  childId: string; name: string; bg: string; accent: string
  coinPool: boolean
  onCoinsChange: (childId: string, coins: number, coinsGainedToday: number, coinsLostToday: number) => void
  // This child and every child the parent left on the superhero picker (Admin → Famille → Super-héros);
  // undefined when this child isn't on it, so no 🦸.
  superHero?: { child: SuperHeroChild; children: SuperHeroChild[] }
  onSuperHeroStarted: () => void
  // What this child's last poll said about Google Tasks (ADR-0063), for the household pop-up.
  onGoogleConnection: (childId: string, connection: GoogleConnection | null) => void
  crowded: boolean // three children or more side by side: narrow columns
  confirmSeconds: number // strict mode (ADR-0010); 0: a tap counts at once
}) {
  const icon = useRewardUnitIcon()
  const t = useT()
  const locale = useLocale()
  // Read once at mount — the cache this panel was hydrated from, if any.
  // Never re-read afterwards; refresh() below is what keeps it up to date.
  const [initialCache] = useState(() => loadCache<ChildPanelCache>(`child_${childId}`))
  const [tasks, setTasks] = useState<Task[]>(initialCache?.data.tasks ?? [])
  const [bonuses, setBonuses] = useState<Bonus[]>(initialCache?.data.bonuses ?? [])
  const [rewards, setRewards] = useState<Reward[]>(initialCache?.data.rewards ?? [])
  const [screenTime, setScreenTime] = useState<ScreenTimeReward[]>(() => screenTimeFromCache(initialCache?.data.screenTime))
  const [listIssues, setListIssues] = useState<ListIssue[]>(initialCache?.data.listIssues ?? [])
  const [setup, setSetup] = useState<TaskSetup | null>(() => taskSetupFrom(initialCache?.data.setup))
  const [homework, setHomework] = useState<HomeworkView>(
    () => homeworkFromCache(initialCache?.data.homework)
  )
  const [timetable, setTimetable] = useState<TimetableView>(
    initialCache?.data.timetable ?? EMPTY_TIMETABLE
  )
  const [grades, setGrades] = useState<GradesView>(initialCache?.data.grades ?? EMPTY_GRADES)
  const [documents, setDocuments] = useState<DocumentsView>(
    () => documentsFromCache(initialCache?.data.documents)
  )
  // School holidays (ADR-0061): worked out from the timetable alone, so nothing new is cached.
  // `?? []`: a timetable cached by an older version may lack a list.
  const holiday = schoolHoliday({
    enabled: timetable.enabled, available: timetable.available,
    hasLessonToday: (timetable.today ?? []).some(l => !l.canceled),
    nextSchoolDayDate: timetable.nextSchoolDayDate ?? null,
  })
  // During holidays the school area is hidden until someone taps the line to look ahead.
  const [schoolOpen, setSchoolOpen] = useState(false)
  const schoolHidden = holiday !== null && !schoolOpen
  // How many days ahead this child has chosen to reveal. null = "whatever the
  // backend's base horizon is" — the reveal is a per-session choice, not a
  // setting, so tomorrow's homework is what greets them each day.
  const [extraDays, setExtraDays] = useState<number | null>(null)
  const [homeworkOpen, setHomeworkOpen] = useState(false)
  // The homework item shown large (HomeworkDetail). By id, looked up in the live list, so it
  // closes by itself if that item is ticked elsewhere or drops out of the list.
  const [detailId, setDetailId] = useState<string | null>(null)
  const [revealing, setRevealing] = useState(false)
  const [coins, setCoins] = useState(initialCache?.data.coins ?? 0)
  const [coinsGainedToday, setCoinsGainedToday] = useState(initialCache?.data.coinsGainedToday ?? 0)
  const [coinsLostToday, setCoinsLostToday] = useState(initialCache?.data.coinsLostToday ?? 0)
  // True whenever what's on screen isn't confirmed current — either it came
  // straight from cache on mount, or the most recent poll failed.
  const [stale, setStale] = useState(initialCache !== null)
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(initialCache?.savedAt ?? null)
  const [nowMinutes, setNowMinutes] = useState(() => {
    const now = new Date()
    return now.getHours() * 60 + now.getMinutes()
  })
  const [celebrating, setCelebrating] = useState(false)
  const [actionError, setActionError] = useState(false)
  const actionErrorTimeout = useRef<number | null>(null)
  const showActionError = useCallback(() => {
    setActionError(true)
    if (actionErrorTimeout.current) window.clearTimeout(actionErrorTimeout.current)
    actionErrorTimeout.current = window.setTimeout(() => setActionError(false), 4000)
  }, [])
  useEffect(() => () => {
    if (actionErrorTimeout.current) window.clearTimeout(actionErrorTimeout.current)
  }, [])

  const updateCoins = useCallback((value: number, gainedToday: number, lostToday: number) => {
    setCoins(value)
    setCoinsGainedToday(gainedToday)
    setCoinsLostToday(lostToday)
    onCoinsChange(childId, value, gainedToday, lostToday)
  }, [childId, onCoinsChange])

  // What is on screen right now, for a poll of which only some parts answered.
  const shown = useRef({ rewards, homework, timetable, grades, documents, screenTime, lastSyncedAt })
  shown.current = { rewards, homework, timetable, grades, documents, screenTime, lastSyncedAt }

  const refresh = useCallback(() => {
    Promise.all([
      fetchTasks(childId),
      fetchBonuses(childId),
      orKeep(fetchRewards(childId), []),
      // Homework must never be able to fail the whole poll: the provider module
      // is a separate container, and chores/coins have to keep working when it
      // is down (ADR-0022). An unreachable module already comes back as
      // available:false rather than an error, so orKeep is for the backend itself
      // not answering: what was on screen stays, flagged as stale.
      orKeep(fetchHomework(childId, extraDays), EMPTY_HOMEWORK),
      // Same isolation for the timetable (ADR-0026): its own fetch is caught
      // separately so it can never take homework or chores down with it.
      orKeep(fetchTimetable(childId), EMPTY_TIMETABLE),
      // Same isolation for grades (ADR-0028): a down grades fetch must never
      // take chores, homework or the timetable down with it either.
      orKeep(fetchGrades(childId), EMPTY_GRADES),
      // And for scanned documents (ADR-0032): the classify module is one more
      // container that can be down without chores or coins noticing.
      orKeep(fetchDocuments(childId), EMPTY_DOCUMENTS),
      // Screen-time rewards (ADR-0046) — same isolation: never fails the poll.
      orKeep(fetchScreenTimeRewards(childId), []),
    ])
      .then(([
        { tasks, coins, coinsGainedToday, coinsLostToday, listIssues, setup, googleConnection }, bonuses, ...parts
      ]) => {
        const incomplete = parts.some(part => part === undefined)
        const now = shown.current
        const [
          rewards = now.rewards, homework = now.homework, timetable = now.timetable,
          grades = now.grades, documents = now.documents, screenTime = now.screenTime,
        ] = parts
        // The time shown and saved is the last one when everything on screen was confirmed.
        const syncedAt = incomplete ? now.lastSyncedAt : new Date().toISOString()
        setSetup(setup)
        onGoogleConnection(childId, googleConnection)
        setTasks(tasks); updateCoins(coins, coinsGainedToday, coinsLostToday); setBonuses(bonuses); setRewards(rewards)
        setListIssues(listIssues)
        setHomework(homework)
        setTimetable(timetable)
        setGrades(grades)
        setDocuments(documents)
        setScreenTime(screenTime)
        setStale(incomplete)
        setLastSyncedAt(syncedAt)
        saveCache<ChildPanelCache>(`child_${childId}`, {
          tasks, coins, coinsGainedToday, coinsLostToday, bonuses, rewards, listIssues, homework, timetable, grades,
          documents, screenTime, setup,
        }, syncedAt ?? undefined)
      })
      // Keep showing the last known state (in-memory, or hydrated from cache
      // on mount) until the next poll succeeds — just flag it as unconfirmed.
      .catch(() => { setStale(true) })
  }, [childId, updateCoins, extraDays, onGoogleConnection])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [refresh])

  // ── Strict mode (ADR-0010) ──
  const strictMode = confirmSeconds > 0
  const [pendingTask, setPendingTask] = useState<Task | null>(null)
  const [countdown, setCountdown] = useState(confirmSeconds)
  const [confirmReady, setConfirmReady] = useState(false)

  // 30-second countdown — starts fresh each time a task is tapped
  useEffect(() => {
    if (!pendingTask) return
    setCountdown(confirmSeconds)
    setConfirmReady(false)
    const id = setInterval(() => {
      setCountdown(prev => {
        if (prev <= 1) { clearInterval(id); setConfirmReady(true); return 0 }
        return prev - 1
      })
    }, 1000)
    return () => clearInterval(id)
  }, [pendingTask, confirmSeconds])

  const [today, setToday] = useState(() => new Date().toDateString())
  useEffect(() => {
    const tick = () => {
      const now = new Date()
      setNowMinutes(now.getHours() * 60 + now.getMinutes())
      setToday(now.toDateString())
    }
    const id = setInterval(tick, 60_000)
    return () => clearInterval(id)
  }, [])

  const handleComplete = useCallback(async (occurrenceId: string) => {
    // completedAt is a client-side guess (corrected by the next poll's real,
    // server-side value) so the "terminé à …" label appears immediately on tap
    // rather than waiting up to TASKS_POLL_INTERVAL_MS.
    setTasks(prev => prev.map(t => t.id === occurrenceId
      ? { ...t, completed: true, completedAt: new Date().toISOString() }
      : t
    ))
    setCelebrating(true)
    const result = await postWithRetry<{ balance: number; coins_gained_today: number; coins_lost_today: number }>(
      `${API}/children/${childId}/tasks/${occurrenceId}/complete`
    )
    if (result.ok) {
      updateCoins(result.data.balance, result.data.coins_gained_today, result.data.coins_lost_today)
      // This tick may have finished a whole list and earned screen time (ADR-0046).
      fetchScreenTimeRewards(childId).then(setScreenTime).catch(() => {})
    } else if (result.status !== 409) {
      // Rejected (e.g. 403 stale/foreign task) or still failing after the retry —
      // re-sync with the server's view and let the child know it didn't stick,
      // instead of silently reverting the tick with no explanation.
      refresh()
      showActionError()
    }
  }, [childId, refresh, updateCoins, showActionError])

  const detailItem = detailId ? homework.items.find(i => i.id === detailId && !i.done) : undefined
  useEffect(() => {
    if (detailId && !detailItem) setDetailId(null)
  }, [detailId, detailItem])

  const handleCompleteHomework = useCallback(async (homeworkId: string) => {
    setHomework(prev => ({
      ...prev,
      items: prev.items.map(i => i.id === homeworkId ? { ...i, done: true } : i),
    }))
    setCelebrating(true)
    const result = await postWithRetry<{ balance: number; coins_gained_today: number; coins_lost_today: number }>(
      `${API}/children/${childId}/homework/${homeworkId}/complete`
    )
    if (result.ok) {
      updateCoins(result.data.balance, result.data.coins_gained_today, result.data.coins_lost_today)
    } else if (result.status !== 409) {
      // 503 (module down) lands here too — the tick genuinely didn't reach the
      // school's system, so re-sync and say so rather than leaving a tick that
      // silently means nothing.
      refresh()
      showActionError()
    }
  }, [childId, refresh, updateCoins, showActionError])

  // Acknowledging a grade removes it for good (ADR-0028) — there is no
  // "done" state to render, unlike homework, since the whole point is that
  // the strip vanishes once nothing new/good remains.
  const handleAcknowledgeGrade = useCallback(async (gradeId: string) => {
    setGrades(prev => ({ ...prev, items: prev.items.filter(i => i.id !== gradeId) }))
    setCelebrating(true)
    const result = await postWithRetry<{ balance: number; coins_gained_today: number; coins_lost_today: number }>(
      `${API}/children/${childId}/grades/${gradeId}/acknowledge`
    )
    if (result.ok) {
      updateCoins(result.data.balance, result.data.coins_gained_today, result.data.coins_lost_today)
    } else if (result.status !== 409) {
      refresh()
      showActionError()
    }
  }, [childId, refresh, updateCoins, showActionError])

  // The school's colours, as the homework, timetable and grades already on screen carry
  // them. A folder wears its subject's colour when one of those has it, and stays neutral
  // when none does — including when there is no homework module at all (ADR-0041).
  const subjectPalette = useMemo<SubjectColour[]>(
    () => [...homework.items, ...timetable.today, ...timetable.nextSchoolDay, ...grades.items]
      .map(i => ({ subject: i.subject, color: i.color })),
    [homework.items, timetable.today, timetable.nextSchoolDay, grades.items],
  )
  const colourOfFolder = useCallback((folder: string): string | null => {
    const subject = documents.folders.find(f => f.name === folder)?.subject ?? null
    return colourForSubject(subject, subjectPalette)
  }, [documents.folders, subjectPalette])

  // Filing a document (ADR-0032). Removed from the strip at once, like a grade, and
  // put back by the re-sync if the backend says it did not stick. A 404/409/410 means
  // the document is already filed or gone — nothing the child did wrong, so no error
  // toast, just a quiet re-sync; anything else (a refused subject, the module down) is
  // shown, since the document is then still waiting to be filed.
  //
  // Filing under a school course earns a coin (ADR-0041): the answer carries the balance
  // either way, and only an actual coin earns the celebration.
  const handleFileDocument = useCallback(async (docId: string, subject: string) => {
    setDocuments(prev => ({ ...prev, items: prev.items.filter(i => i.id !== docId) }))
    const result = await postWithRetry<{
      coins_awarded: number; balance: number; coins_gained_today: number; coins_lost_today: number
    }>(`${API}/children/${childId}/documents/${docId}/file`, 1, { subject })
    if (result.ok) {
      const { coins_awarded, balance, coins_gained_today, coins_lost_today } = result.data
      if (typeof balance === 'number') updateCoins(balance, coins_gained_today, coins_lost_today)
      if (coins_awarded > 0) setCelebrating(true)
      return
    }
    refresh()
    if (result.status === null || ![404, 409, 410].includes(result.status)) showActionError()
  }, [childId, refresh, updateCoins, showActionError])

  // Deleting a waiting scan (ADR-0040). Removed from the strip at once, like filing. It is
  // not erased: it goes to a trash and a parent can restore it from Admin. A 404/409/410
  // means it is already gone or filed — nothing the child did wrong, so a quiet re-sync;
  // anything else is shown, since the document is then still there.
  const handleTrashDocument = useCallback(async (docId: string) => {
    setDocuments(prev => ({ ...prev, items: prev.items.filter(i => i.id !== docId) }))
    const result = await postWithRetry<{ id: string }>(
      `${API}/children/${childId}/documents/${docId}/trash`, 1, {}
    )
    if (result.ok) return
    refresh()
    if (result.status === null || ![404, 409, 410].includes(result.status)) showActionError()
  }, [childId, refresh, showActionError])

  // Reveal one more day of future homework. The backend clamps to its own max,
  // so this can be optimistic without the screen having to police the policy.
  const handleRevealMore = useCallback(async () => {
    const next = Math.min(homework.revealedExtraDays + 1, homework.maxExtraDays)
    setRevealing(true)
    try {
      let view = await fetchHomework(childId, next)
      // Nothing new came into view — a weekend or a holiday gap. Keep widening
      // rather than making the child tap once per empty day to get anywhere.
      if (view.items.length === homework.items.length && view.availableBeyond > 0) {
        view = await fetchHomework(childId, view.maxExtraDays)
      }
      setHomework(view)
      setExtraDays(view.revealedExtraDays)
    } catch {
      showActionError()
    } finally {
      setRevealing(false)
    }
  }, [childId, homework.revealedExtraDays, homework.maxExtraDays, homework.items.length, showActionError])

  const handleClaimBonus = useCallback(async (bonusId: number) => {
    setBonuses(prev => prev.map(b => b.id === bonusId ? { ...b, claimed: true } : b))
    setCelebrating(true)
    const result = await postWithRetry<{ balance: number; coins_gained_today: number; coins_lost_today: number }>(
      `${API}/children/${childId}/bonuses/${bonusId}/claim`
    )
    if (result.ok) {
      updateCoins(result.data.balance, result.data.coins_gained_today, result.data.coins_lost_today)
    } else if (result.status !== 409) {
      // Rejected (e.g. revoked in the meantime) or still failing after the retry.
      refresh()
      showActionError()
    }
  }, [childId, refresh, updateCoins, showActionError])

  const handleClaimScreenTime = useCallback(async (rewardId: number, choice?: ScreenTimeClaimChoice) => {
    // The other parts of the same reward are claimed by this tap too (ADR-0066), except one
    // where an app must be picked first.
    const tapped = screenTime.find(r => r.id === rewardId)
    const comesAlong = (r: ScreenTimeReward) =>
      tapped?.bundleId != null && r.id !== rewardId && r.bundleId === tapped.bundleId && r.status === 'pending' && !needsChoice(r)
    const isBundle = screenTime.some(comesAlong)
    setScreenTime(prev => prev.map(r => {
      if (comesAlong(r)) return { ...r, status: 'adding' }
      if (r.id !== rewardId) return r
      // Optimistic: show the picked app right away rather than waiting for the next poll.
      const pickedLabel = choice?.app_package
        ? (r.appChoices.find(a => a.package === choice.app_package)?.label ?? r.app)
        : (choice?.whole_device ? null : r.app)
      return { ...r, status: 'adding', app: pickedLabel }
    }))
    setCelebrating(true)
    const result = await postWithRetry<{ status?: string }>(
      `${API}/children/${childId}/screen-time/rewards/${rewardId}/claim`, 1, choice,
    )
    if (result.ok) {
      // The answer already says whether Family Link / Steam added the time: show that now
      // rather than waiting for the next poll.
      const answered = result.data.status
      if (isBundle) {
        // The answer is about the tapped part only: ask where each one stands.
        fetchScreenTimeRewards(childId).then(setScreenTime).catch(() => refresh())
      } else if (answered === 'granted' || answered === 'claimed' || answered === 'on_hold') {
        setScreenTime(prev => prev.map(r => (r.id === rewardId ? { ...r, status: answered } : r)))
      } else {
        refresh()
      }
    } else if (result.status !== 409) {
      refresh()
      showActionError()
    } else {
      refresh()
    }
  }, [childId, screenTime, refresh, showActionError])

  // In strict mode: tap shows the waiting overlay; otherwise complete immediately
  const handlePress = useCallback((taskId: string) => {
    if (strictMode) {
      const task = tasks.find(t => t.id === taskId)
      if (task && !task.completed) setPendingTask(task)
    } else {
      handleComplete(taskId)
    }
  }, [strictMode, tasks, handleComplete])

  const handleConfirm = useCallback(async () => {
    if (!pendingTask) return
    const id = pendingTask.id
    setPendingTask(null)
    await handleComplete(id)
  }, [pendingTask, handleComplete])

  const sections = useMemo(() => buildSections(tasks), [tasks])
  // "Liste 1", "Liste 2", ... in display order -- the same number a screen-time
  // completion message refers back to (ScreenTimeCard/describeEarnedLists).
  const sectionIndex = useMemo(() => {
    const m = new Map<string, number>()
    sections.forEach((s, i) => m.set(s.key, i + 1))
    return m
  }, [sections])
  const sortedBonuses = useMemo(
    () => [...bonuses].sort((a, b) => timeToMinutes(a.timeBand) - timeToMinutes(b.timeBand)),
    [bonuses]
  )

  // ── Auto-focus scrolling (ADR-0027) ──
  const sectionRefs = useRef(new Map<string, HTMLDivElement>())
  const [focusIndex, setFocusIndex] = useState(0)

  // A new day starts the ratchet over, back at the first section.
  useEffect(() => { setFocusIndex(0) }, [today])

  // Walk the focus forward while the current section is fully ticked, or the
  // next one's own time has already arrived — chained, so several sections
  // can clear in one pass. Never walks backward.
  useEffect(() => {
    setFocusIndex(prev => {
      let idx = Math.min(prev, Math.max(sections.length - 1, 0))
      while (idx < sections.length - 1) {
        const nextStarted = sectionStartMinutes(sections[idx + 1]) <= nowMinutes
        if (!sectionAllDone(sections[idx]) && !nextStarted) break
        idx++
      }
      return idx
    })
  }, [sections, nowMinutes])

  // ── Homework and tasks, told apart (ADR-0087) ──
  const { box: areas, layout: roomFor } = useAreaLayout()
  const hasSchool = schoolHidden
    ? documents.enabled && documents.items.length > 0
    : timetable.enabled || homework.enabled || (grades.enabled && grades.items.length > 0)
      || (documents.enabled && documents.items.length > 0)
  const layout = roomFor === 'tabs' && (schoolHidden || !homework.enabled) ? 'stacked' : roomFor
  const left: Record<Area, number> = {
    homework: homeworkDue(homework).length,
    tasks: tasks.filter(task => !task.completed).length + bonuses.length,
  }
  // Until someone taps a button: homework while some is left or a new grade or scan waits, then the tasks.
  const [chosenArea, setChosenArea] = useState<Area | null>(null)
  useEffect(() => { setChosenArea(null) }, [today])
  const toggleSchool = () => {
    setSchoolOpen(!schoolOpen)
    setChosenArea(schoolOpen ? null : 'homework') // with tabs, the tasks would hide what was asked for
  }
  // Never left open on the wall: the holidays come back by themselves.
  useEffect(() => {
    if (!schoolOpen) return
    const id = window.setTimeout(() => { setSchoolOpen(false); setChosenArea(null) }, HOLIDAY_PEEK_MS)
    return () => window.clearTimeout(id)
  }, [schoolOpen])
  const shownArea = chosenArea ?? (left.homework + grades.items.length + documents.items.length > 0 ? 'homework' : 'tasks')
  const areaClass = (area: Area) => layout === 'tabs' && shownArea !== area ? 'hidden' : 'flex'

  const focusKey = sections[focusIndex]?.key ?? null
  useEffect(() => {
    if (!focusKey) return
    sectionRefs.current.get(focusKey)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [focusKey, layout, shownArea])

  const title = (
    <h1 className={`truncate text-2xl lg:text-3xl font-extrabold text-white ${crowded ? 'max-w-full' : 'min-w-0'}`} title={name}>{name}</h1>
  )
  return (
    <div className={`relative flex flex-col h-full gap-3 ${crowded ? 'p-2 lg:p-4' : 'p-3 md:p-5'}`} style={{ background: bg }}>
      {/* Failed completion/claim, even after the retry — tells the child to tap again
          instead of leaving them wondering why it silently reverted. */}
      {actionError && (
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-full
          bg-red-600 text-white text-sm font-semibold shadow-lg animate-pulse">
          {t('kiosk.tasks.actionFailed')}
        </div>
      )}
      {/* Narrow columns (two children on a 10" portrait screen, ADR-0060): the buttons and the
          coins keep their size and never wrap; only the name gives way, with "…". From three
          children on, the name goes on a line of its own, but only where it doesn't fit beside them. */}
      <div className={`flex items-center justify-between gap-x-2 lg:gap-x-3 gap-y-2 bg-black/30 rounded-2xl px-3 lg:px-4 py-2 ${crowded ? 'flex-wrap' : ''}`}>
        {title}
        <div className={`flex grow items-center justify-between gap-2 ${crowded ? 'max-w-full flex-wrap' : 'shrink-0'}`}>
        <div className="flex shrink-0 items-center gap-2 lg:gap-3">
          {/* 48 px round buttons (40 px below 768 px): easy to hit with a child's finger. */}
          {/* Today's play time and what's left to earn, on tap (Steam, Windows, Family Link). */}
          <PlaytimeButton api={API} childId={childId} sectionIndex={sectionIndex} />
          {/* Super stop / Super j'écoute, already aimed at this child. */}
          {superHero && (
            <SuperHeroLauncher
              api={API} child={superHero.child} children={superHero.children} icon={icon}
              onStarted={onSuperHeroStarted}
            />
          )}
        </div>
        {/* Pooled children share one total shown in the banner above — no per-column repeat (ADR-0013) */}
        {!coinPool && (
          <div className="flex shrink-0 flex-col items-end whitespace-nowrap">
            <div className="flex items-center gap-1 text-2xl font-bold text-white">{icon} {coins}</div>
            <span className="text-xs text-white/80">
              <TodaySummary gained={coinsGainedToday} lost={coinsLostToday} /> {t('kiosk.common.today')}
            </span>
          </div>
        )}
        </div>
      </div>

      {/* What's on screen came from cache or an old poll, or a part of it wasn't answered: shown
          instead of silently passing off stale data as live, for as long as it stays true. On a
          line of its own, so it never squeezes the child's name. */}
      {stale && (
        <div className="shrink-0 self-start text-xs font-semibold px-2 py-1 rounded-full bg-amber-900/70 text-amber-200">
          {lastSyncedAt ? t('kiosk.tasks.staleSince', { time: formatSyncTime(lastSyncedAt, locale) }) : t('kiosk.tasks.stale')}
        </div>
      )}

      {/* From Christmas to early January, when a parent switched it on (ADR-0064). */}
      <YearReviewCard api={API} childId={childId} name={name} accent={accent} icon={icon} />

      <RewardBanner rewards={rewards} balance={coins} />

      {/* Fixed top/bottom split (ADR-0027): homework has an external deadline and
          must never scroll out of view chasing the chore lists below it, so it gets
          its own half of the screen instead of sharing the chores' scroll column.
          Collapses away when nothing is enabled — nothing to keep pinned, so the
          chore column below takes the full height. A grades-only moment (no
          homework/timetable configured, or both simply empty right now) still
          has to open this area, since grades otherwise have nowhere to render. */}
      {/* School holidays (ADR-0061): one small line instead of grades, timetable and homework,
          until 3 days before school restarts; a tap on it shows them early. Scanned documents aren't school: they stay. */}
      {holiday && (
        <HolidayLine
          holiday={holiday}
          homeworkCount={homework.enabled ? homework.items.filter(i => !i.done).length + homework.availableBeyond : 0}
          gradeCount={grades.enabled ? grades.items.length : 0}
          schoolOpen={schoolOpen} onToggleSchool={toggleSchool}
        />
      )}
      <div ref={areas} className={`flex-1 min-h-0 flex gap-3 ${layout === 'side' ? 'flex-row' : 'flex-col'}`}>
      {hasSchool && layout === 'tabs' && <AreaTabs shown={shownArea} left={left} onShow={setChosenArea} />}
      {hasSchool && (
        <div className={`${areaClass('homework')} flex-1 min-h-0 min-w-0 flex-col gap-2 rounded-2xl bg-white/10 p-2`}>
          {!schoolHidden && homework.enabled && layout !== 'tabs' && <AreaTitle left={left.homework}>{t('kiosk.homework.title')}</AreaTitle>}
        <div className="flex-1 min-h-0 flex flex-col gap-3 overflow-y-auto">
          {/* Grades sit above even the timetable (ADR-0028) — the very top of
              the screen, since a new good grade is a moment worth seeing
              first. No persistent empty state: it only ever mounts while
              there is something new to celebrate. */}
          {!schoolHidden && grades.enabled && grades.items.length > 0 && (
            <GradesStrip grades={grades} onAcknowledge={handleAcknowledgeGrade} />
          )}
          {/* Timetable sits above homework — it answers "what do I need this
              morning/tonight" (ADR-0026), which is a faster, more
              time-pressured question than homework. */}
          {!schoolHidden && timetable.enabled && <TimetableStrip timetable={timetable} />}
          {!schoolHidden && homework.enabled && (
            // Little height: before the grades and the timetable, or it would be out of sight (ADR-0087).
            <div className={layout === 'stacked' ? '' : 'order-first'}>
              <HomeworkStrip
                homework={homework}
                onOpen={() => setHomeworkOpen(true)}
                onSelect={setDetailId}
              />
            </div>
          )}
          {/* Scanned documents to file (ADR-0032) sit last: unlike the timetable and
              homework there is no deadline on them, so they never push those down. Like
              grades, no persistent empty state — it only mounts while one is waiting. */}
          {documents.enabled && documents.items.length > 0 && (
            <DocumentsStrip
              documents={documents} colourOf={colourOfFolder}
              onFile={handleFileDocument} onTrash={handleTrashDocument}
            />
          )}
        </div>
        </div>
      )}

      {/* Chore column: auto-scrolls its own focus forward (ADR-0027) as sections
          clear or the next one's time arrives — independent of the fixed strip above. */}
      <div className={`${areaClass('tasks')} flex-1 min-h-0 min-w-0 flex-col gap-2 ${hasSchool ? 'rounded-2xl bg-black/20 p-2' : ''}`}>
      {hasSchool && layout !== 'tabs' && <AreaTitle left={left.tasks}>{t('kiosk.tasks.title')}</AreaTitle>}
      <div className="flex-1 min-h-0 flex flex-col gap-4 overflow-y-auto">
        {/* No task at all: the column says why (ADR-0056), list names included, so a parent
            standing at the wall can spot "Jon" for "John". */}
        {tasks.length === 0 && setup && <EmptyColumnCard setup={setup} name={name} />}
        {sortedBonuses.length > 0 && (
          <div className="flex flex-col gap-2">
            {sortedBonuses.map(b => (
              <BonusCard key={`bonus-${b.id}`} bonus={b} onClaim={handleClaimBonus} />
            ))}
          </div>
        )}
        {sections.map(section => (
          <TaskSection
            key={section.key} section={section} index={sectionIndex.get(section.key)}
            accent={accent} onComplete={handlePress}
            registerRef={el => {
              if (el) sectionRefs.current.set(section.key, el)
              else sectionRefs.current.delete(section.key)
            }}
            footer={groupScreenTime(screenTime.filter(r => r.taskListId === section.key))
              .map(parts => (
                <ScreenTimeCard
                  key={`screen-${parts[0].id}`} parts={parts} sectionIndex={sectionIndex} onClaim={handleClaimScreenTime}
                />
              ))}
          />
        ))}
      </div>
      </div>
      </div>

      {/* A Google Tasks list that doesn't follow the DAYCODE convention (ADR-0019) —
          it still shows up (backward-compatible matching), this just nudges the
          parent to fix it. Kept deliberately vague for the child reading it. */}
      {listIssues.length > 0 && (
        <div className="text-center text-amber-100 text-xs py-1.5 rounded-xl bg-amber-900/60">
          {t('kiosk.tasks.askParent')}
        </div>
      )}

      <div className="text-center text-white/85 text-xs py-1.5 rounded-xl bg-black/25">
        {new Date().toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long' })}
        {strictMode && <span className="ml-2 opacity-80">🔒</span>}
      </div>

      {/* Strict mode confirmation overlay (ADR-0010) */}
      {pendingTask && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/50 z-50">
          <div className="bg-white rounded-3xl p-8 shadow-2xl flex flex-col items-center gap-5 mx-6 text-center">
            <p className="text-sm font-semibold uppercase tracking-wide text-gray-400">{t('kiosk.tasks.confirmTitle')}</p>
            <p className="text-xl font-bold text-gray-800">{pendingTask.summary}</p>
            {confirmReady ? (
              <p className="text-green-600 font-semibold text-sm">{t('kiosk.tasks.ready')}</p>
            ) : (
              <div className="flex flex-col items-center gap-1">
                <span className="text-5xl font-extrabold text-blue-500">{countdown}</span>
                <span className="text-xs text-gray-400">{t('kiosk.tasks.seconds')}</span>
              </div>
            )}
            <button
              disabled={!confirmReady}
              onClick={handleConfirm}
              className={`w-full py-4 rounded-2xl font-bold text-lg transition-all ${
                confirmReady
                  ? 'bg-green-500 text-white hover:bg-green-600 active:scale-95 shadow-md'
                  : 'bg-gray-100 text-gray-300 cursor-not-allowed'
              }`}
            >
              {confirmReady ? t('kiosk.tasks.confirm') : t('kiosk.tasks.confirmIn', { n: countdown })}
            </button>
            <button
              onClick={() => setPendingTask(null)}
              className="text-sm text-gray-400 hover:text-gray-600 transition-colors"
            >
              {t('kiosk.tasks.cancel')}
            </button>
          </div>
        </div>
      )}

      {homeworkOpen && (
        <HomeworkPanel
          homework={homework}
          busy={revealing}
          onClose={() => setHomeworkOpen(false)}
          onSelect={setDetailId}
          onRevealMore={handleRevealMore}
        />
      )}

      {detailItem && (
        <HomeworkDetail
          item={detailItem}
          onClose={() => setDetailId(null)}
          onDone={id => { setDetailId(null); handleCompleteHomework(id) }}
        />
      )}

      <Celebration childId={childId} visible={celebrating} onDone={() => setCelebrating(false)} />
    </div>
  )
}

// ─── App ──────────────────────────────────────────────────────────────────────

// An address that matches nobody (ADR-0079). It never says which ones exist: that would hand them out.
function NobodysAddress() {
  const t = useT()
  return (
    <div className="flex-1 min-h-0 overflow-y-auto flex flex-col items-center justify-center gap-4 px-8 text-center text-white">
      <span aria-hidden="true" className="text-7xl">🔎</span>
      <p className="text-3xl font-bold">{t('kiosk.nobodysAddress.title')}</p>
      <p className="text-xl text-white/85 max-w-xl">{t('kiosk.nobodysAddress.text')}</p>
      <LinkQrCode url={guideUrl('how-to/add-an-extra-child.md#a-screen-of-their-own')} />
      <p className="text-base text-white/85">📖 {t('kiosk.nobodysAddress.guide')}</p>
    </div>
  )
}

type ChildConfig = {
  id: string; name: string; color: string; coinPool: boolean; superHeroEnabled: boolean
  superHeroImages: SuperHeroImages // which picture (or text only) each superhero shows — Admin's choice
  confirmSeconds?: number // strict mode (ADR-0010); a config cached before each child had their own has none
}

export default function App() {
  // Hydrated straight from cache at mount — without this, a hard refresh
  // with no network renders zero panels (the "goes blank/404" complaint)
  // until a /config fetch resolves, which offline never happens.
  const [children, setChildren] = useState<ChildConfig[]>(
    // Normalised: a config cached by a kiosk version before superHeroImages
    // existed must still render (see the kiosk-cache-safe-changes skill).
    () => (loadCache<ChildConfig[]>(ownKey('config'))?.data ?? []).map(c => ({ ...c, superHeroImages: normalizeSuperHeroImages(c.superHeroImages) }))
  )
  // `!== false`: a config cached before this flag existed means "offered".
  // Mapped here, once per config change — a fresh array on every render would
  // reset the open superhero dialog each countdown poll.
  const superHeroChildren = useMemo(
    () => children.filter(c => c.superHeroEnabled !== false).map(c => ({ ...c, images: c.superHeroImages })),
    [children]
  )
  // The household language (ADR-0051), from /config. Its own cache entry: a kiosk cached by a
  // version before this has none, and reads as French — what it showed anyway.
  const [language, setLanguage] = useState<Language>(() => toLanguage(loadCache<string>('language')?.data))
  const t = useMemo(() => translatorFor(language), [language])
  const superHeroByChild = useMemo(
    () => new Map(superHeroChildren.map(c => [c.id, { child: c, children: superHeroChildren }])),
    [superHeroChildren]
  )
  const [rewardUnitIcon, setRewardUnitIcon] = useState<string>(
    () => unitIcon(loadCache<string>('rewardUnit')?.data)
  )
  // First run (ADR-0056): whether /config has answered at all, whether its only child is the
  // DEMO_MODE sample one, and the ❓ Help overlay with its one-time pointer.
  const [configState, setConfigState] = useState<'loading' | 'ok' | 'failed'>(
    () => (loadCache<ChildConfig[]>(ownKey('config')) ? 'ok' : 'loading')
  )
  const [demo, setDemo] = useState(false)
  // There are children, but none on this screen: not the same as a first start.
  const [allHidden, setAllHidden] = useState(() => OWN_SCREEN === null && loadCache<boolean>('allHidden')?.data === true)
  const [help, setHelp] = useState<HelpTab | null>(null)
  const helpPointer = useHelpPointer()
  const [familyCoins, setFamilyCoins] = useState(0)
  const [familyCoinsGainedToday, setFamilyCoinsGainedToday] = useState(0)
  const [familyCoinsLostToday, setFamilyCoinsLostToday] = useState(0)
  const [screenVersion, setScreenVersion] = useState<VersionInfo | null>(null)
  const [backendVersion, setBackendVersion] = useState<VersionInfo | null>(null)
  const [networkIssue, setNetworkIssue] = useState(false)
  const [sleeping, setSleeping] = useState(false)
  const goToSleep = () => {
    if (window.fully) window.fully.turnScreenOff()
    else setSleeping(true)
  }
  const screenVersionRef = useRef<VersionInfo | null>(null)
  const [clock, setClock] = useState(() => new Date())

  // Re-read every minute, not just once: a parent taking a child off the
  // superhero picker in Admin must reach the kiosk without a reload.
  useEffect(() => {
    const loadConfig = () => {
      fetch(`${API}/config`)
        .then(r => { if (!r.ok) throw failedRequest('config', r); return r.json() })
        .then(data => {
          // A parent can take a child off this screen (Admin → Système → Enfants).
          // On a child's own screen (ADR-0079) that doesn't count: its address says who is on it.
          const everybody: { on_main_screen?: boolean; address?: string }[] = data.children ?? []
          const shown = OWN_SCREEN === null ? everybody.filter(c => c.on_main_screen !== false) : childrenOf(OWN_SCREEN, everybody)
          if (OWN_SCREEN === null) {
            // The backend already leaves out who isn't on this screen, and says so; an older one doesn't.
            const nobodyHere = data.nobody_here === true || (everybody.length > 0 && shown.length === 0)
            setAllHidden(nobodyHere)
            saveCache('allHidden', nobodyHere)
          }
          const loaded: ChildConfig[] = (shown as any[]).map((c: {
            id: string; name: string; color: string; coin_pool?: boolean; super_hero_enabled?: boolean
            super_hero_images?: { stop?: string; listen?: string }; on_main_screen?: boolean; confirm_seconds?: number
          }) => ({
            id: c.id, name: c.name, color: c.color, coinPool: c.coin_pool ?? false,
            superHeroEnabled: c.super_hero_enabled ?? true,
            superHeroImages: normalizeSuperHeroImages(c.super_hero_images),
            confirmSeconds: c.confirm_seconds ?? data.confirm_seconds ?? 0, // the second: an older backend's
          }))
          // Same content → keep the old array, so a poll re-renders nothing.
          setChildren(prev => (JSON.stringify(prev) === JSON.stringify(loaded) ? prev : loaded))
          saveCache(ownKey('config'), loaded)
          const unit: string = data.reward_unit ?? 'coin'
          setRewardUnitIcon(unitIcon(unit))
          saveCache('rewardUnit', unit)
          const lang = toLanguage(data.language)
          setLanguage(lang)
          saveCache('language', lang)
          setDemo(data.demo === true)
          setConfigState('ok')
        })
        // A kiosk that already had a config keeps it; one that never had any shows the
        // Welcome screen, whose step 1 then says the backend doesn't answer.
        .catch(() => setConfigState(prev => (prev === 'ok' ? 'ok' : 'failed')))
    }
    loadConfig()
    const id = setInterval(loadConfig, 60_000)
    return () => clearInterval(id)
  }, [])

  useEffect(() => {
    fetchVersion('/version.json').then(setScreenVersion)
    fetchVersion(`${API}/version`).then(setBackendVersion)
  }, [])

  useEffect(() => {
    screenVersionRef.current = screenVersion
  }, [screenVersion])

  useEffect(() => {
    const id = setInterval(() => setClock(new Date()), 30_000)
    return () => clearInterval(id)
  }, [])

  // Every minute: confirm the backend is actually reachable (surfaced as a
  // "Problème réseau" badge, rather than letting per-child polling keep failing
  // silently) and reload the page automatically once a new deploy is detected.
  // Cheap — one small fetch each, no reload unless something actually changed —
  // and never reloads while the network looks down, so a connectivity blip can't
  // turn into a blank/broken page.
  useEffect(() => {
    const tick = async () => {
      let healthy = true
      try {
        const res = await fetch(`${API}/health`)
        healthy = res.ok
      } catch {
        healthy = false
      }
      setNetworkIssue(!healthy)
      if (!healthy) return

      const latest = await fetchVersion('/version.json')
      const current = screenVersionRef.current
      if (latest && current && (latest.gitSha !== current.gitSha || latest.version !== current.version)) {
        window.location.reload()
      }
    }
    // Run once immediately too — otherwise a hard refresh while offline shows
    // no "Problème réseau" badge at all for the first 60s, right when it
    // matters most (the per-child "pas à jour" badges still cover that gap,
    // but this top-level one shouldn't lag a full minute behind them).
    tick()
    const id = setInterval(tick, 60_000)
    return () => clearInterval(id)
  }, [])

  const pooledIds = useMemo(
    () => new Set(children.filter(c => c.coinPool).map(c => c.id)),
    [children]
  )
  const hasPool = pooledIds.size > 0

  // Every pooled child's balance is already the same family total (ADR-0013) —
  // whichever one reports last is correct, and self-corrects within one poll cycle.
  const handleCoinsChange = useCallback(
    (childId: string, coins: number, coinsGainedToday: number, coinsLostToday: number) => {
      if (pooledIds.has(childId)) {
        setFamilyCoins(coins)
        setFamilyCoinsGainedToday(coinsGainedToday)
        setFamilyCoinsLostToday(coinsLostToday)
      }
    },
    [pooledIds]
  )

  // Rewards assigned to the shared "common bucket" (not any one child) — only
  // fetched once a coin pool actually exists to redeem them against.
  const [commonRewards, setCommonRewards] = useState<Reward[]>([])
  useEffect(() => {
    if (!hasPool) return
    const load = () => fetchRewards(COMMON_BUCKET_ID).then(setCommonRewards).catch(() => {})
    load()
    const id = setInterval(load, TASKS_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [hasPool])

  // Countdown pressure timers — polled per child (fast: this is a live,
  // second-by-second display, unlike everything else on this screen), then
  // deduped by id since a pool-wide countdown comes back identically for
  // every pooled child and must only render as a single banner.
  const [countdownsById, setCountdownsById] = useState<Record<number, Countdown>>({})
  const loadCountdownsRef = useRef<() => void>(() => {})
  const onSuperHeroStarted = useCallback(() => loadCountdownsRef.current(), [])
  useEffect(() => {
    if (children.length === 0) { setCountdownsById({}); return }
    const load = () => {
      Promise.all(children.map(c => fetchCountdownsForChild(API, c.id).catch(() => null))).then(results => {
        // A child whose request failed keeps the countdown on screen: it is still running (ADR-0081).
        setCountdownsById(prev => Object.fromEntries(
          results.map((found, i) => found ?? Object.values(prev).filter(c => (c.pool ? children[i].coinPool : c.childId === children[i].id))).flat()
            .map(c => [c.id, c]),
        ))
      })
    }
    loadCountdownsRef.current = load
    load()
    const id = setInterval(load, COUNTDOWN_POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [children])

  const activeCountdowns = useMemo(
    () => Object.values(countdownsById).sort((a, b) => a.id - b.id),
    [countdownsById]
  )

  // Acknowledge (classic tap, or Super stop's « oui, j'ai arrêté »), admit
  // (Super stop's « non ») and ticking a Super j'écoute free-text task all
  // work the same way. Any pooled child can act on behalf of the whole pool
  // (server ownership check allows it) — pick the first one for a pool-wide countdown.
  const postCountdownAction = useCallback((countdown: Countdown, action: string) => {
    const actingChildId = countdown.pool ? children.find(c => c.coinPool)?.id : countdown.childId
    if (!actingChildId) return
    postWithRetry<{ countdown: Parameters<typeof countdownFromActionResponse>[0]['countdown'] }>(
      `${API}/children/${actingChildId}/countdowns/${countdown.id}/${action}`
    ).then(result => {
      if (result.ok) {
        const updated = countdownFromActionResponse(result.data)
        setCountdownsById(prev => ({ ...prev, [updated.id]: updated }))
      } else {
        loadCountdownsRef.current()
      }
    }).catch(() => {})
  }, [children])

  // A database left behind by an update: a pop-up a parent can act on, and the ⚙️ (ADR-0025).
  const database = useDatabaseStatus(API, OWN_SCREEN === null)

  // Google Tasks not answering (ADR-0063): each column reports its last poll; one pop-up for all.
  const [googleConnections, setGoogleConnections] = useState<Record<string, GoogleConnection | null>>({})
  const handleGoogleConnection = useCallback((childId: string, connection: GoogleConnection | null) => {
    setGoogleConnections(prev => (JSON.stringify(prev[childId] ?? null) === JSON.stringify(connection)
      ? prev : { ...prev, [childId]: connection }))
  }, [])

  return (
    <LanguageContext.Provider value={language}>
    <RewardUnitContext.Provider value={rewardUnitIcon}>
    {sleeping && <SleepOverlay onWake={() => setSleeping(false)} />}
    {/* What only a parent can repair stays on the main screen, like the ⚙️ (ADR-0079). */}
    {!sleeping && OWN_SCREEN === null && <DatabaseUpdatePopup status={database.status} apply={database.apply} />}
    {!sleeping && OWN_SCREEN === null && (
      <GoogleConnectionPopup
        connections={Object.fromEntries(Object.entries(googleConnections).filter(([id]) => children.some(c => c.id === id)))}
        names={Object.fromEntries(children.map(c => [c.id, c.name]))}
      />
    )}
    <div className="flex flex-col h-full w-full">
      {/* One line, always (ADR-0060): the kiosk hangs in portrait on a 10–14" tablet, about
          768–1024 CSS px wide. Nothing wraps; below `lg`/`xl` the buttons drop their words and
          keep their icon (the words stay in `title` / `aria-label`). ❓ Help is the last item, at
          the very top right (ADR-0056), where the one-time pointer says it is. */}
      <div className="flex flex-nowrap items-center justify-center gap-2 lg:gap-3 py-2 px-3 text-lg lg:text-xl font-bold text-white bg-black/50 whitespace-nowrap overflow-hidden">
        <div className="flex flex-1 min-w-0 items-center justify-center gap-2 lg:gap-3">
        <span className="tabular-nums shrink-0">
          {clock.toLocaleTimeString(LOCALES[language], { hour: '2-digit', minute: '2-digit' })}
        </span>
        {hasPool && (
          <>
            <span className="shrink-0">👨‍👩‍👧‍👦 {t('topbar.familyPot')}</span>
            <span className="shrink-0">{rewardUnitIcon} {familyCoins}</span>
            <span className="text-sm font-normal text-white/75 shrink-0" title={t('topbar.today')}>
              (<TodaySummary gained={familyCoinsGainedToday} lost={familyCoinsLostToday} /><span className="hidden lg:inline"> {t('topbar.today')}</span>)
            </span>
          </>
        )}
        {/* Steam / Family Link / Family Safety connection status and, for a parent, how to renew them (ADR-0048). */}
        {OWN_SCREEN === null && <ConnectionsButton api={API} children={children} database={database} />}
        <button
          onClick={() => window.location.reload()}
          className="shrink-0 text-sm font-normal px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 active:scale-95 transition-all"
          title={t('topbar.refreshHint')} aria-label={t('topbar.refresh')}
        >
          🔄<span className="hidden xl:inline"> {t('topbar.refresh')}</span>
        </button>
        <button
          onClick={goToSleep}
          className="shrink-0 text-sm font-normal px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 active:scale-95 transition-all"
          title={window.fully ? t('topbar.sleepHintFully') : t('topbar.sleepHint')} aria-label={t('topbar.sleep')}
        >
          🌙<span className="hidden xl:inline"> {t('topbar.sleep')}</span>
        </button>
        {networkIssue && (
          <span className="shrink-0 text-sm font-normal px-3 py-1 rounded-full bg-red-600 animate-pulse" title={t('topbar.networkIssue')}>
            ⚠️<span className="hidden xl:inline"> {t('topbar.networkIssue')}</span>
          </span>
        )}
        </div>
        {/* ❓ Help, with "Getting started" (ADR-0056). Opening it also retires the pointer. */}
        <div className="shrink-0">
          <HelpButton onOpen={() => { setHelp('modules'); helpPointer.dismiss() }} />
        </div>
      </div>
      {activeCountdowns.map(countdown => {
        const targetChild = children.find(c => c.id === countdown.childId)
        // On a child's own screen, a mission for the whole pot isn't for that child alone.
        const childLabel = countdown.pool
          ? OWN_SCREEN !== null ? t('kiosk.countdown.allSiblings') : children.filter(c => c.coinPool).map(c => c.name).join(' & ') || t('kiosk.countdown.allSiblings')
          : targetChild?.name ?? countdown.childId ?? ''
        const accent = countdown.pool ? '#a855f7' : targetChild?.color ?? '#f97316'
        return countdown.mode ? (
          <SuperHeroBanner
            key={countdown.id} countdown={countdown} childLabel={childLabel} icon={rewardUnitIcon}
            childNames={Object.fromEntries(children.map(c => [c.id, c.name]))}
            image={superHeroImageUrl(
              countdown.mode,
              (countdown.pool ? children.filter(c => c.coinPool) : targetChild ? [targetChild] : []).map(c => c.superHeroImages),
            )}
            onAcknowledge={() => postCountdownAction(countdown, 'acknowledge')}
            onAdmit={() => postCountdownAction(countdown, 'admit')}
            onTickExtra={index => postCountdownAction(countdown, `extra-tasks/${index}/tick`)}
          />
        ) : (
          <CountdownBanner
            key={countdown.id} countdown={countdown} childLabel={childLabel} accent={accent}
            onAcknowledge={() => postCountdownAction(countdown, 'acknowledge')}
          />
        )
      })}
      {hasPool && commonRewards.length > 0 && (
        <div className="px-3 pb-2 bg-black/50">
          <RewardBanner rewards={commonRewards} balance={familyCoins} />
        </div>
      )}
      {/* First run (ADR-0056): the demo child is labelled as such; a real household is shown
          once where help lives from now on. */}
      {demo && children.length > 0 && <DemoBanner name={children[0].name} onNext={() => setHelp('start')} />}
      {!demo && children.length > 0 && !helpPointer.seen && <HelpPointer onDismiss={helpPointer.dismiss} />}
      {/* One pointer at a time: this one after the first. */}
      {!demo && children.length > 0 && helpPointer.seen && <InstallHint />}
      {help && (
        <HelpOverlay api={API} demoName={demo ? children[0]?.name ?? null : null} firstTab={help} onClose={() => setHelp(null)} />
      )}
      {/* No child configured: the Welcome screen and its checklist instead of empty columns. */}
      {children.length === 0 && allHidden && (
        <div className="flex-1 flex flex-col items-center justify-center gap-4 px-8 text-center text-white">
          <span aria-hidden="true" className="text-7xl">🌙</span>
          <p className="text-3xl font-bold">{t('kiosk.nobodyHere.title')}</p>
          <p className="text-xl text-white/85">{t('kiosk.nobodyHere.text')}</p>
        </div>
      )}
      {children.length === 0 && OWN_SCREEN !== null && configState === 'ok' && <NobodysAddress />}
      {children.length === 0 && !allHidden && (configState === 'failed' || (configState === 'ok' && OWN_SCREEN === null)) && <WelcomeScreen api={API} demoName={null} />}
      <div className={children.length === 0 ? 'hidden' : 'flex flex-1 min-h-0'}>
        {children.map((child, i) => (
          <React.Fragment key={child.id}>
            {i > 0 && <div className="w-px bg-white/40" />}
            <div className="h-full" style={{ width: `${100 / children.length}%` }}>
              <ChildPanel
                childId={child.id}
                name={child.name}
                bg={`linear-gradient(rgba(0,0,0,0.35), rgba(0,0,0,0.35)), ${child.color}`}
                accent={child.color}
                coinPool={child.coinPool}
                onCoinsChange={handleCoinsChange}
                superHero={superHeroByChild.get(child.id)}
                onSuperHeroStarted={onSuperHeroStarted}
                onGoogleConnection={handleGoogleConnection}
                confirmSeconds={child.confirmSeconds ?? 0}
                crowded={children.length > 2}
              />
            </div>
          </React.Fragment>
        ))}
      </div>

      {/* Deployment info — confirms which image/version Watchtower actually deployed */}
      <div className="flex flex-wrap justify-center gap-x-6 gap-y-1 py-1.5 text-xs bg-black/60">
        <DeploymentBadge label="kids-tada-backend" info={backendVersion} />
        <DeploymentBadge label="kids-tada-kiosk-ui" info={screenVersion} />
      </div>
    </div>
    </RewardUnitContext.Provider>
    </LanguageContext.Provider>
  )
}
