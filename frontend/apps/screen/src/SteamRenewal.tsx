import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocale } from '@kids-tada/i18n'
import { DatabaseSection, DatabaseStatus, needsDatabaseUpdate } from './DatabaseUpdate'
import { LinkQrCode } from './HomeworkLinks'
import { useT } from './i18n'

// ⚙️ in the kiosk's top bar: "Connexions · Réservé aux parents". It shows whether the
// Steam sign-in and the Family Link cookie still work, and turns orange (🎮⚠️ / 📱⚠️)
// when one has expired or is about to (ADR-0048 follow-ups).
//
// - Steam can be renewed right here: its QR code is only a sign-in *request*, completed
//   by a parent approving it in their own Steam app; the module keeps it only if that
//   account is an adult of the children's Steam Family. A child approving it with their
//   own account is refused and nothing changes.
// - Family Link can't: Google's cookies are exported from a desktop browser. The kiosk
//   lists the steps and shows a QR code to the guide (docs/how-to/enable-familylink.md),
//   to read on a phone while doing it on the PC.
//
// - Microsoft Family Safety (ADR-0066) can't either: the parent signs in on Microsoft's own
//   page and pastes an address, so the kiosk only says where to go.
//
// Safe on a child's screen: /kiosk/steam/*, /kiosk/familylink/status and
// /kiosk/familysafety/status return a state
// and a QR image only -- no token, no account name, no link into Admin. Nothing here goes
// into the kiosk's offline cache (kiosk-cache-safe-changes).

type SteamState = 'off' | 'ok' | 'expiring' | 'expired' | 'unreachable'
type SteamStatus = { state: SteamState; until: string | null }
type FamilyLinkState = 'off' | 'ok' | 'expired' | 'unreachable'
type FamilySafetyState = FamilyLinkState
type Poll = { status: 'pending' | 'done' | 'expired' | 'idle' | 'refused'; qr_svg: string | null; until: string | null }

const STATUS_REFRESH_MS = 5 * 60_000
const POLL_MS = 3_000
// The guide's "Renew the cookie" section -- a link carrying no secret; the repository is
// private, so it opens for a parent signed in to GitHub, and shows nothing to anyone else.
const FAMILYLINK_GUIDE_URL =
  'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/enable-familylink.md#renew-with-firefox-instead-try-this-first'

function dateText(iso: string | null, locale: string): string {
  return iso ? new Date(iso).toLocaleDateString(locale, { day: 'numeric', month: 'long', year: 'numeric' }) : ''
}

async function getJson<T>(url: string): Promise<T | null> {
  try {
    const r = await fetch(url)
    return r.ok ? await r.json() : null
  } catch {
    return null
  }
}

export function ConnectionsButton({ api, database }: {
  api: string
  // A database left behind by an update shows here too, first (ADR-0025, "From the kiosk").
  database?: { status: DatabaseStatus | null; apply: (ids?: string[]) => Promise<boolean> }
}) {
  const [steam, setSteam] = useState<SteamStatus | null>(null)
  const [familyLink, setFamilyLink] = useState<FamilyLinkState | null>(null)
  const [familySafety, setFamilySafety] = useState<FamilySafetyState | null>(null)
  const [open, setOpen] = useState(false)
  const t = useT()

  const loadStatus = useCallback(() => {
    getJson<SteamStatus>(`${api}/kiosk/steam/status`).then(setSteam)
    getJson<{ state: FamilyLinkState }>(`${api}/kiosk/familylink/status`).then(s => setFamilyLink(s?.state ?? null))
    getJson<{ state: FamilySafetyState }>(`${api}/kiosk/familysafety/status`).then(s => setFamilySafety(s?.state ?? null))
  }, [api])

  useEffect(() => {
    loadStatus()
    const id = setInterval(loadStatus, STATUS_REFRESH_MS)
    return () => clearInterval(id)
  }, [loadStatus])

  const steamOn = !!steam && steam.state !== 'off'
  const familyLinkOn = !!familyLink && familyLink !== 'off'
  const familySafetyOn = !!familySafety && familySafety !== 'off'
  const databaseAlert = needsDatabaseUpdate(database?.status ?? null)
  // No module set up and nothing to update: no button at all.
  if (!steamOn && !familyLinkOn && !familySafetyOn && !databaseAlert) return null
  const steamAlert = steamOn && (steam.state === 'expired' || steam.state === 'expiring')
  const familyLinkAlert = familyLink === 'expired'
  const familySafetyAlert = familySafety === 'expired'
  const needsAttention = steamAlert || familyLinkAlert || familySafetyAlert || databaseAlert

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className={`shrink-0 text-sm font-normal px-3 py-1 rounded-full active:scale-95 transition-all ${
          needsAttention ? 'bg-amber-500 hover:bg-amber-400 animate-pulse' : 'bg-white/15 hover:bg-white/25'
        }`}
        title={t('connections.button')}
        aria-label={t('connections.button')}
      >
        ⚙️{databaseAlert ? ' 🗄️⚠️' : ''}{steamAlert ? ' 🎮⚠️' : ''}{familyLinkAlert ? ' 📱⚠️' : ''}{familySafetyAlert ? ' 💻⚠️' : ''}
      </button>
      {/* Portalled to <body>: the top bar clips anything positioned inside it, so a
          full-screen overlay rendered there would be invisible. */}
      {open && createPortal(
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={() => { setOpen(false); loadStatus() }}>
          <div
            className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-md w-full max-h-[90vh] overflow-y-auto p-6 flex flex-col gap-4"
            onClick={e => e.stopPropagation()}
          >
            <div className="flex justify-between items-center">
              <h2 className="text-xl font-bold">⚙️ {t('connections.title')}</h2>
              <button onClick={() => { setOpen(false); loadStatus() }} className="text-2xl leading-none px-2 text-gray-400 hover:text-gray-700" aria-label={t('connections.close')}>✕</button>
            </div>
            <p className="text-xs font-semibold uppercase tracking-wide text-gray-400 -mt-3">{t('connections.parentsOnly')}</p>
            {databaseAlert && database?.status && (
              <div className="rounded-2xl border-2 border-amber-400 p-4">
                <DatabaseSection status={database.status} apply={database.apply} />
              </div>
            )}
            {steamOn && <SteamSection api={api} status={steam} highlight={steamAlert} />}
            {familyLinkOn && <FamilyLinkSection state={familyLink} />}
            {familySafetyOn && <FamilySafetySection state={familySafety} />}
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}

function SteamSection({ api, status, highlight }: { api: string; status: SteamStatus; highlight: boolean }) {
  const [qr, setQr] = useState<string | null>(null)
  const [message, setMessage] = useState<{ tone: 'info' | 'ok' | 'err'; text: string } | null>(null)
  const timer = useRef<ReturnType<typeof setInterval> | null>(null)
  const t = useT()
  const locale = useLocale()

  const stop = () => { if (timer.current) clearInterval(timer.current); timer.current = null }
  useEffect(() => stop, [])

  const start = async () => {
    stop()
    setMessage({ tone: 'info', text: t('connections.steam.asking') })
    try {
      const r = await fetch(`${api}/kiosk/steam/login/start`, { method: 'POST' })
      if (!r.ok) throw new Error(String(r.status))
      setQr((await r.json()).qr_svg)
      setMessage({ tone: 'info', text: t('connections.steam.scan') })
      timer.current = setInterval(async () => {
        try {
          const p: Poll = await fetch(`${api}/kiosk/steam/login/poll`, { method: 'POST' }).then(res => res.json())
          if (p.qr_svg) setQr(p.qr_svg)
          if (p.status === 'done') {
            stop(); setQr(null)
            setMessage({ tone: 'ok', text: t('connections.steam.connected', { date: dateText(p.until, locale) }) })
          } else if (p.status === 'refused') {
            stop(); setQr(null)
            setMessage({ tone: 'err', text: t('connections.steam.refused') })
          } else if (p.status === 'expired' || p.status === 'idle') {
            stop(); setQr(null)
            setMessage({ tone: 'err', text: t('connections.steam.qrExpired') })
          }
        } catch {
          stop(); setMessage({ tone: 'err', text: t('connections.steam.steamSilent') })
        }
      }, POLL_MS)
    } catch {
      setMessage({ tone: 'err', text: t('connections.steam.moduleSilent') })
    }
  }

  const statusText = {
    ok: t('connections.steam.ok', { date: dateText(status.until, locale) }),
    expiring: t('connections.steam.expiring', { date: dateText(status.until, locale) }),
    expired: t('connections.steam.expired'),
    unreachable: t('connections.steam.unreachable'),
    off: '',
  }[status.state]

  return (
    <section className={`rounded-2xl px-4 py-3 flex flex-col items-center gap-3 text-center border ${highlight ? 'border-amber-400 bg-amber-50' : 'border-gray-200'}`}>
      <h3 className="font-bold self-start">🎮 Steam</h3>
      <p className="text-sm">{statusText}</p>
      {qr ? (
        <img src={qr} alt={t('connections.steam.qrAlt')} className="w-60 h-60 rounded-xl border" />
      ) : (
        <button onClick={start} className="px-5 py-3 rounded-2xl bg-sky-500 text-white font-bold hover:bg-sky-600 active:scale-95">
          {status.state === 'ok' ? t('connections.steam.reconnect') : t('connections.steam.showQr')}
        </button>
      )}
      {message && (
        <p className={`text-sm ${message.tone === 'ok' ? 'text-green-600' : message.tone === 'err' ? 'text-red-600' : 'text-gray-600'}`}>
          {message.text}
        </p>
      )}
      <p className="text-xs text-gray-500">{t('connections.steam.howTo')}</p>
    </section>
  )
}

function FamilySafetySection({ state }: { state: FamilySafetyState }) {
  const expired = state === 'expired'
  const t = useT()
  return (
    <section className={`rounded-2xl px-4 py-3 flex flex-col gap-2 border ${expired ? 'border-amber-400 bg-amber-50' : 'border-gray-200'}`}>
      <h3 className="font-bold">💻 Microsoft Family Safety</h3>
      <p className="text-sm">
        {state === 'ok' && t('connections.familySafety.ok')}
        {expired && t('connections.familySafety.expired')}
        {state === 'unreachable' && t('connections.familySafety.unreachable')}
      </p>
      {expired && <p className="text-sm font-semibold">{t('connections.familySafety.howTo')}</p>}
    </section>
  )
}

function FamilyLinkSection({ state }: { state: FamilyLinkState }) {
  const expired = state === 'expired'
  const [showSteps, setShowSteps] = useState(expired)
  const t = useT()

  return (
    <section className={`rounded-2xl px-4 py-3 flex flex-col gap-2 border ${expired ? 'border-amber-400 bg-amber-50' : 'border-gray-200'}`}>
      <h3 className="font-bold">📱 Family Link</h3>
      <p className="text-sm">
        {state === 'ok' && t('connections.familyLink.ok')}
        {expired && t('connections.familyLink.expired')}
        {state === 'unreachable' && t('connections.familyLink.unreachable')}
      </p>
      {!showSteps ? (
        <button onClick={() => setShowSteps(true)} className="self-start text-sm text-sky-600 underline">{t('connections.familyLink.howToRenew')}</button>
      ) : (
        <>
          <p className="text-sm font-semibold">{t('connections.familyLink.stepsTitle')}</p>
          <ol className="text-sm list-decimal pl-5 flex flex-col gap-1">
            <li>{t('connections.familyLink.step1')}</li>
            <li>{t('connections.familyLink.step2')}</li>
            <li>{t('connections.familyLink.step3')} <code className="text-xs bg-gray-100 px-1 rounded break-all">Get-Clipboard | Set-Content -Encoding utf8 scripts\live_cookies.txt</code></li>
            <li>{t('connections.familyLink.step4')}</li>
          </ol>
          <div className="flex flex-col items-center gap-1 pt-1">
            <LinkQrCode url={FAMILYLINK_GUIDE_URL} size={180} />
            <p className="text-xs text-gray-500 text-center">
              {t('connections.familyLink.guideQr')} {t('connections.familyLink.desktopOnly')}
            </p>
          </div>
        </>
      )}
    </section>
  )
}
