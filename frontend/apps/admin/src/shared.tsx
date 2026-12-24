import { createContext, useContext, useEffect, useState } from 'react'
import { useT, type T } from './i18n'

// Things every part of the Admin uses: where the backend is, the reward icon, the deployment footer.

// The backend, behind the address this page came from: the web server passes /api on to it
// (frontend/api.nginx.conf; vite.config.ts while developing). No other port is needed.
export const API = '/api'

// A module's own settings, passed on by the backend, which asks for the code first (module_gate.py).
export const moduleApi = (name: 'school' | 'scans' | 'files' | 'steam' | 'familysafety') => `${API}/modules/${name}`

const HEALTH_MS = 20_000
const HEALTH_RETRY_MS = 5_000 // while it is down, so the warning goes away soon after it is back
const HEALTH_TIMEOUT_MS = 5_000 // a switched-off NAS doesn't refuse, it just never answers

// Whether the backend has stopped answering. Only for saying so: nothing on the page depends on it.
export function useBackendDown(): boolean {
  const [down, setDown] = useState(false)

  useEffect(() => {
    let timer: number | undefined
    let request: AbortController | undefined

    const check = async () => {
      window.clearTimeout(timer)
      request?.abort()
      const mine = request = new AbortController()
      const timeout = window.setTimeout(() => mine.abort(), HEALTH_TIMEOUT_MS)
      const ok = await fetch(`${API}/health`, { signal: mine.signal, cache: 'no-store' }).then(r => r.ok, () => false)
      window.clearTimeout(timeout)
      if (request !== mine) return // a newer check, or the page closing, replaced this one
      setDown(!ok)
      timer = window.setTimeout(check, ok ? HEALTH_MS : HEALTH_RETRY_MS)
    }
    // A phone stops the timers in the background: check again as soon as the page is looked at.
    const onVisible = () => { if (document.visibilityState === 'visible') check() }

    check()
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('online', check)
    window.addEventListener('offline', check)
    return () => {
      window.clearTimeout(timer)
      request?.abort()
      request = undefined
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('online', check)
      window.removeEventListener('offline', check)
    }
  }, [])

  return down
}

// Deletes, or throws when the backend refuses: HistoryList says so instead of dropping the line.
export async function sendDelete(path: string, base = API): Promise<void> {
  const res = await fetch(`${base}${path}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(`DELETE ${path} failed: ${res.status}`)
}

// ─── Reward unit icon (admin-configurable: coin/star/heart/poop or custom emoji, ADR-0036) ──────
//
// Purely cosmetic — the ledger underneath is always "coins", and every label
// keeps saying coins (« pièces », „Münzen“). Fetched once via /config (alongside the
// children list) and provided through context so the many components that
// render the currency symbol don't need it threaded through as a prop.
export const UNIT_ICONS: Record<string, string> = { coin: '🪙', star: '⭐', heart: '❤️', poop: '💩' }
// A preset key maps to its emoji; anything else non-ASCII is a custom emoji
// the parent typed in Admin, stored as-is (the backend validates it).
export function unitIcon(unit: string | null | undefined): string {
  if (!unit) return UNIT_ICONS.coin
  return UNIT_ICONS[unit] ?? (/^[\x00-\x7f]*$/.test(unit) ? UNIT_ICONS.coin : unit)
}
export const RewardUnitContext = createContext(UNIT_ICONS.coin)
export function useRewardUnitIcon(): string {
  return useContext(RewardUnitContext)
}

// In production this app is served by the same nginx container that also serves
// doc-as-code-architecture/ and doc-as-code-specifications/ (see frontend/apps/admin/Dockerfile
// + nginx.conf), so a relative link is correct. In local dev (`pnpm --filter admin dev`,
// Vite on :9999) nothing serves those paths on :9999 — only the separate
// `python3 scripts/serve-docs.py` process does, on :9998.
export const DOCS_ORIGIN = import.meta.env.DEV
  ? `${window.location.protocol}//${window.location.hostname}:9998`
  : ''

// Which picture a child's Super stop / Super j'écoute shows on the kiosk
// (ADR-0047 addendum). Ids match the backend's SUPER_HERO_IMAGES.
export type SuperHeroImages = { stop: string; listen: string }
export const DEFAULT_SUPER_HERO_IMAGES: SuperHeroImages = { stop: 'super-stop', listen: 'super-listen' }

/** "45 min", "1 h 05". */
export const playMinutes = (m: number) => (m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}` : `${m} min`)

export type ChildSummary = {
  id: string; name: string; coins: number
  coinsGainedToday: number; coinsLostToday: number
  color: string; coinPool: boolean
  onMainScreen: boolean // false: a parent took them off the main kiosk
  superHeroEnabled: boolean // offered on the kiosk's « Appeler un super-héros » picker
  superHeroImages: SuperHeroImages // picture per superhero, or 'none' = text only on the kiosk
}

// ─── Deployment info (which image/version/when — confirms Watchtower deployed) ─

export type VersionInfo = { version: string; gitSha: string; startedAt: string }

// Backend's /version is baked at Docker build time + written at container start
// (ADR-0015). Admin's own /version.json is written the same way, by
// docker-entrypoint.d/write-version.sh, at container start — same-origin static
// file, so no CORS wiring needed the way a cross-origin fetch would.
export async function fetchVersion(url: string): Promise<VersionInfo | null> {
  try {
    const res = await fetch(url)
    if (!res.ok) return null
    const data = await res.json()
    return { version: data.version, gitSha: data.git_sha, startedAt: data.started_at }
  } catch {
    return null
  }
}

export function formatRelativeTime(iso: string, t: T): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000)
  if (minutes < 1) return t('time.justNow')
  if (minutes < 60) return t('time.minutesAgo', { n: minutes })
  const hours = Math.round(minutes / 60)
  if (hours < 24) return t('time.hoursAgo', { n: hours })
  return t('time.daysAgo', { n: Math.round(hours / 24) })
}

/** The seven days, Monday first, with a capital: « Lundi ». */
export function dayNames(t: T): string[] {
  return t('time.dayNames').split(',')
}

/** A file size: « 1,4 Mo », “1.4 MB”. */
export function formatBytes(bytes: number, t: T, locale: string): string {
  const number = (value: number, digits: number) => value.toLocaleString(locale, { maximumFractionDigits: digits })
  if (bytes < 1024) return `${bytes} ${t('common.bytes.b')}`
  if (bytes < 1024 ** 2) return `${number(bytes / 1024, 0)} ${t('common.bytes.kb')}`
  if (bytes < 1024 ** 3) return `${number(bytes / 1024 ** 2, 1)} ${t('common.bytes.mb')}`
  if (bytes < 1024 ** 4) return `${number(bytes / 1024 ** 3, 1)} ${t('common.bytes.gb')}`
  return `${number(bytes / 1024 ** 4, 1)} ${t('common.bytes.tb')}`
}

// A release is "1.138.0" (CI, ADR-0015). Anything else was built on the NAS from source:
// scripts/build-from-source.sh stamps the branch ("main"), a plain `--build` stamps "local",
// and an image older than that stamps "dev". Never show those as if they were a release.
export function formatVersion(version: string, t: T): string {
  if (/^\d+\.\d+\.\d+$/.test(version)) return `v${version}`
  if (version === 'local' || version === 'dev') return t('version.localBuild')
  return t('version.builtFrom', { branch: version })
}

// "unknown" when the build was given no commit: say nothing rather than "(unknown)".
export function shortSha(sha: string | null | undefined): string | null {
  return sha && sha !== 'unknown' ? sha.slice(0, 7) : null
}

export function DeploymentBadge({ label, info }: { label: string; info: VersionInfo | null }) {
  const t = useT()
  if (!info) return <span className="text-white/40">{label} —</span>
  const sha = shortSha(info.gitSha)
  return (
    <span className="text-white/50">
      {label} <span className="font-mono text-white/75">{formatVersion(info.version, t)}</span>
      {sha && <>{' '}<span className="font-mono">({sha})</span></>}
      {' '}· {t('version.deployed', { when: formatRelativeTime(info.startedAt, t) })}
    </span>
  )
}
