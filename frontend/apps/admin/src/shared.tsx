import { createContext, useContext } from 'react'

// Things every part of the Admin uses: where the backend is, the reward icon, the deployment footer.

// Derived from the page's own origin, not hardcoded — a LAN client hitting the NAS
// by IP must reach the backend on the NAS too, not its own localhost.
export const API = `${window.location.protocol}//${window.location.hostname}:8000`

// ─── Reward unit icon (admin-configurable: coin/star/heart/poop or custom emoji, ADR-0036) ──────
//
// Purely cosmetic — the ledger underneath is always "coins", and every French
// label keeps saying "pièce(s)". Fetched once via /config (alongside the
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

export type ChildSummary = {
  id: string; name: string; coins: number
  coinsGainedToday: number; coinsLostToday: number
  color: string; coinPool: boolean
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

export function formatRelativeTime(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000)
  if (minutes < 1) return "à l'instant"
  if (minutes < 60) return `il y a ${minutes} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `il y a ${hours} h`
  return `il y a ${Math.round(hours / 24)} j`
}

// A release is "1.138.0" (CI, ADR-0015). Anything else was built on the NAS from source:
// scripts/build-from-source.sh stamps the branch ("main"), a plain `--build` stamps "local",
// and an image older than that stamps "dev". Never show those as if they were a release.
export function formatVersion(version: string): string {
  if (/^\d+\.\d+\.\d+$/.test(version)) return `v${version}`
  if (version === 'local' || version === 'dev') return 'build local'
  return `build de ${version}`
}

// "unknown" when the build was given no commit: say nothing rather than "(unknown)".
export function shortSha(sha: string | null | undefined): string | null {
  return sha && sha !== 'unknown' ? sha.slice(0, 7) : null
}

export function DeploymentBadge({ label, info }: { label: string; info: VersionInfo | null }) {
  if (!info) return <span className="text-white/40">{label} : —</span>
  const sha = shortSha(info.gitSha)
  return (
    <span className="text-white/50">
      {label} : <span className="font-mono text-white/75">{formatVersion(info.version)}</span>
      {sha && <>{' '}<span className="font-mono">({sha})</span></>}
      {' '}· déployé {formatRelativeTime(info.startedAt)}
    </span>
  )
}
