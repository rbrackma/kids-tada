// Small "there is something online for this homework" markers.
//
// The kiosk is not a browser — nothing here opens a page. The point is that a child
// glancing at the wall sees "this one has a video / a page to open" and opens it on a real
// device: the detail view shows a QR code for each link, one at a time, to scan with a phone. So the icons stay tiny, and many links never widen the row: links are
// grouped by kind, at most MAX_KINDS distinct icons are drawn, and the rest is a "+N".

import { useMemo, useState, type ReactElement } from 'react'
import qrcode from 'qrcode-generator'
import { useT } from './i18n'

type LinkKind =
  | 'youtube' | 'dailymotion' | 'vimeo' | 'facebook' | 'instagram' | 'tiktok'
  | 'wikipedia' | 'google' | 'web'

const MAX_KINDS = 3

// Ordered: the first matching rule wins. Matched against the hostname only.
const RULES: { kind: LinkKind; hosts: RegExp }[] = [
  { kind: 'youtube', hosts: /(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$/ },
  { kind: 'dailymotion', hosts: /(^|\.)(dailymotion\.com|dai\.ly)$/ },
  { kind: 'vimeo', hosts: /(^|\.)vimeo\.com$/ },
  { kind: 'facebook', hosts: /(^|\.)(facebook\.com|fb\.com|fb\.watch)$/ },
  { kind: 'instagram', hosts: /(^|\.)instagram\.com$/ },
  { kind: 'tiktok', hosts: /(^|\.)tiktok\.com$/ },
  { kind: 'wikipedia', hosts: /(^|\.)(wikipedia\.org|vikidia\.org)$/ },
  { kind: 'google', hosts: /(^|\.)(docs|drive|forms|sites|classroom)\.google\.com$|(^|\.)forms\.gle$/ },
]

const LABELS: Record<LinkKind, string> = {
  youtube: 'YouTube', dailymotion: 'Dailymotion', vimeo: 'Vimeo', facebook: 'Facebook',
  instagram: 'Instagram', tiktok: 'TikTok', wikipedia: 'Wikipedia', google: 'Google',
  web: 'Website', // shown through the catalogs instead: see labelOf
}

type T = ReturnType<typeof useT>

/** A link kind's name: the brand, or "website" in the household language. */
function labelOf(kind: LinkKind, t: T): string {
  return kind === 'web' ? t('kiosk.links.web') : LABELS[kind]
}

export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase().replace(/^www\./, '')
  } catch {
    return ''
  }
}

export function linkKind(url: string): LinkKind {
  const host = hostOf(url)
  return RULES.find(r => r.hosts.test(host))?.kind ?? 'web'
}

// Each icon is drawn in a 24×24 box so they line up regardless of brand shape.
const ICONS: Record<LinkKind, ReactElement> = {
  youtube: (
    <>
      <rect x="1" y="5" width="22" height="14" rx="4" fill="#FF0000" />
      <path d="M10 8.5v7l6-3.5z" fill="#fff" />
    </>
  ),
  dailymotion: (
    <>
      <rect x="1" y="1" width="22" height="22" rx="5" fill="#0A0A0A" />
      <text x="12" y="17" textAnchor="middle" fontSize="14" fontWeight="800" fill="#fff" fontFamily="Arial, sans-serif">d</text>
    </>
  ),
  vimeo: (
    <>
      <rect x="1" y="1" width="22" height="22" rx="5" fill="#1AB7EA" />
      <text x="12" y="17" textAnchor="middle" fontSize="14" fontWeight="800" fill="#fff" fontFamily="Arial, sans-serif">v</text>
    </>
  ),
  facebook: (
    <>
      <circle cx="12" cy="12" r="11" fill="#1877F2" />
      <path d="M13.2 19v-6h2l.3-2.4h-2.3V9.1c0-.7.2-1.1 1.2-1.1h1.2V5.9a16 16 0 0 0-1.8-.1c-1.8 0-3 1.1-3 3.1v1.7h-2V13h2v6z" fill="#fff" />
    </>
  ),
  instagram: (
    <>
      <defs>
        <linearGradient id="hwl-ig" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#FEDA75" />
          <stop offset=".45" stopColor="#D62976" />
          <stop offset="1" stopColor="#4F5BD5" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="22" height="22" rx="6" fill="url(#hwl-ig)" />
      <rect x="6" y="6" width="12" height="12" rx="3.5" fill="none" stroke="#fff" strokeWidth="1.8" />
      <circle cx="12" cy="12" r="2.8" fill="none" stroke="#fff" strokeWidth="1.8" />
      <circle cx="15.6" cy="8.4" r=".9" fill="#fff" />
    </>
  ),
  tiktok: (
    <>
      <rect x="1" y="1" width="22" height="22" rx="5" fill="#000" />
      <path d="M13.5 5.5h2.2a3.6 3.6 0 0 0 2.8 2.9v2.2a5.8 5.8 0 0 1-2.8-.9v4.6a4 4 0 1 1-4-4v2.2a1.8 1.8 0 1 0 1.8 1.8z" fill="#fff" />
    </>
  ),
  wikipedia: (
    <>
      <circle cx="12" cy="12" r="11" fill="#fff" stroke="#6B7280" strokeWidth="1.2" />
      <text x="12" y="16.5" textAnchor="middle" fontSize="13" fontWeight="700" fill="#111" fontFamily="Georgia, serif">W</text>
    </>
  ),
  google: (
    <>
      <rect x="4" y="1.5" width="16" height="21" rx="2.5" fill="#4285F4" />
      <path d="M8 9h8M8 12.5h8M8 16h5" stroke="#fff" strokeWidth="1.6" strokeLinecap="round" />
    </>
  ),
  web: (
    <>
      <circle cx="12" cy="12" r="11" fill="#6366F1" />
      <g fill="none" stroke="#fff" strokeWidth="1.5">
        <circle cx="12" cy="12" r="6.5" />
        <ellipse cx="12" cy="12" rx="2.8" ry="6.5" />
        <path d="M5.5 12h13" />
      </g>
    </>
  ),
}

function LinkIcon({ kind, size }: { kind: LinkKind; size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className="shrink-0">
      {ICONS[kind]}
    </svg>
  )
}

// Distinct kinds in first-seen order, each with how many links it covers.
function groupByKind(links: string[]): { kind: LinkKind; count: number }[] {
  const groups = new Map<LinkKind, number>()
  for (const url of links) {
    const kind = linkKind(url)
    groups.set(kind, (groups.get(kind) ?? 0) + 1)
  }
  return [...groups].map(([kind, count]) => ({ kind, count }))
}

// The compact marker for a homework row: a few overlapping icons and, past that, "+N".
// `links` is optional on purpose: a kiosk's cached homework can predate the field, and a
// missing marker is harmless where a throw here blanks the whole screen.
export function HomeworkLinkBadges({ links = [], size = 14 }: { links?: string[]; size?: number }) {
  const t = useT()
  if (links.length === 0) return null
  const groups = groupByKind(links)
  const shown = groups.slice(0, MAX_KINDS)
  const shownLinks = shown.length === groups.length ? links.length : shown.reduce((n, g) => n + g.count, 0)
  const hidden = links.length - shownLinks
  const label = links.length === 1
    ? t('kiosk.links.one', { name: labelOf(shown[0].kind, t) })
    : t('kiosk.links.many', { count: links.length, names: groups.map(g => labelOf(g.kind, t)).join(', ') })

  return (
    <span className="inline-flex items-center shrink-0" title={label} aria-label={label} role="img">
      {shown.map((g, i) => (
        // Slight overlap keeps three icons narrower than three separate chips.
        <span
          key={g.kind}
          className="rounded-full bg-white ring-1 ring-white inline-flex"
          style={{ marginLeft: i === 0 ? 0 : -size * 0.3, zIndex: MAX_KINDS - i }}
        >
          <LinkIcon kind={g.kind} size={size} />
        </span>
      ))}
      {(hidden > 0 || (links.length > 1 && shown.length === 1)) && (
        <span className="ml-0.5 text-[10px] font-bold leading-none text-gray-500">
          {hidden > 0 ? `+${hidden}` : `×${links.length}`}
        </span>
      )}
    </span>
  )
}

// Turns a link into something a phone can open: the kiosk is not a browser, but anyone
// standing in front of it has a camera. One square module = one cell of the viewBox, plus
// a 4-module quiet zone (the margin the QR spec asks for, or scanners struggle).
// The URL goes through `new URL().href` first so it is plain ASCII (percent-encoded path,
// punycode host): the library's default byte encoding would mangle "é" in a Wikipédia link.
export function LinkQrCode({ url, size = 200 }: { url: string; size?: number }) {
  const t = useT()
  const path = useMemo(() => {
    let data = url
    try { data = new URL(url).href } catch { /* keep as typed */ }
    try {
      const qr = qrcode(0, 'M')
      qr.addData(data)
      qr.make()
      const n = qr.getModuleCount()
      let d = ''
      for (let r = 0; r < n; r++) {
        for (let c = 0; c < n; c++) {
          if (qr.isDark(r, c)) d += `M${c + 4} ${r + 4}h1v1h-1z`
        }
      }
      return { d, n: n + 8 }
    } catch {
      return null // far too long for a QR code: nothing sensible to show
    }
  }, [url])

  if (!path) return <div className="text-sm text-gray-500">{t('kiosk.links.tooLong')}</div>
  return (
    <svg
      width={size} height={size} viewBox={`0 0 ${path.n} ${path.n}`}
      shapeRendering="crispEdges" role="img" aria-label={t('kiosk.links.qrLabel', { url })}
      className="rounded-lg bg-white"
    >
      <rect width={path.n} height={path.n} fill="#fff" />
      <path d={path.d} fill="#000" />
    </svg>
  )
}

function linkName(url: string, t: T): string {
  const kind = linkKind(url)
  return kind === 'web' ? hostOf(url) || labelOf('web', t) : LABELS[kind]
}

// The detail view lists each link by site name. Tapping one shows its QR code, big enough
// to scan from a step away. Only one QR at a time, so ten links stay ten small chips rather
// than ten squares; a single link opens straight away, as there is nothing to choose.
export function HomeworkLinkList({ links = [] }: { links?: string[] }) {
  const [open, setOpen] = useState<string | null>(links.length === 1 ? links[0] : null)
  const t = useT()
  if (links.length === 0) return null
  // The homework can be re-synced while the dialog is open: drop a link that vanished.
  const shown = open && links.includes(open) ? open : null

  return (
    <div className="flex flex-col gap-1.5">
      <div className="text-sm font-bold text-gray-500">
        🔗 {t('kiosk.links.listTitle', { count: links.length })} — {shown
          ? t('kiosk.links.scan')
          : t('kiosk.links.tap')}
      </div>
      <div className="flex flex-wrap gap-2">
        {links.map(url => {
          const active = url === shown
          return (
            <button
              key={url}
              type="button"
              onClick={() => setOpen(active ? null : url)}
              aria-pressed={active}
              className={`inline-flex items-center gap-1.5 max-w-full px-2.5 py-1 rounded-full text-sm
                active:scale-95 transition-all
                ${active ? 'bg-gray-800 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'}`}
            >
              <LinkIcon kind={linkKind(url)} size={18} />
              <span className="truncate">{linkName(url, t)}</span>
              <QrGlyph />
            </button>
          )
        })}
      </div>
      {shown && (
        <div className="flex items-center gap-4 mt-1">
          <LinkQrCode url={shown} />
          <div className="min-w-0 text-sm text-gray-500 break-all">
            <div className="font-bold text-gray-700 mb-1">{linkName(shown, t)}</div>
            {shown}
          </div>
        </div>
      )}
    </div>
  )
}

// A tiny "this shows a QR code" hint on each chip, drawn in currentColor.
function QrGlyph() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" className="shrink-0 opacity-70">
      <g fill="none" stroke="currentColor" strokeWidth="1.4">
        <rect x="1" y="1" width="4.5" height="4.5" />
        <rect x="8.5" y="1" width="4.5" height="4.5" />
        <rect x="1" y="8.5" width="4.5" height="4.5" />
      </g>
      <rect x="9" y="9" width="2" height="2" fill="currentColor" />
      <rect x="11.5" y="11.5" width="1.5" height="1.5" fill="currentColor" />
    </svg>
  )
}
