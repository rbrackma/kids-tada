import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocale } from '@kids-tada/i18n'
import { DatabaseSection, DatabaseStatus, needsDatabaseUpdate } from './DatabaseUpdate'
import { ConnectionCard, GuideQr, QR_SIZE, QrSlot, guideUrl } from './ConnectionCard'
import { ModuleProblem, ModuleProblemCard, hasItsOwnCard } from './ModuleProblem'
import { useT } from './i18n'

// ⚙️ in the kiosk's top bar: "Connexions · Réservé aux parents". It shows whether the
// Steam sign-in and the Family Link cookie still work, and turns orange (🎮⚠️ / 📱⚠️)
// when one has expired or is about to (ADR-0048 follow-ups).
//
// - Steam can be renewed right here: its QR code is only a sign-in *request*, completed
//   by a parent approving it in their own Steam app; the module keeps it only if that
//   account is an adult of the children's Steam Family. A child approving it with their
//   own account is refused and nothing changes.
// - Family Link can't: Google's cookies come from a desktop browser, through
//   scripts/renew_familylink_cookie.py. The kiosk lists the steps and shows a QR code to the
//   guide (docs/how-to/enable-familylink.md), to read on a phone while doing it on the PC.
//
// - Microsoft Family Safety (ADR-0066) can't either: the parent signs in on Microsoft's own
//   page and pastes an address, so the kiosk lists the steps and shows the guide's QR code.
//
// - Giphy (ADR-0068): celebration GIFs, optional. The key is pasted in Admin; here are the steps and
//   the guide's QR code. Never connected, the button blinks until it is opened once on this screen,
//   then never again for that. A key that stops working blinks like the others.
//
// - Any other module with a problem (ADR-0078): `ModuleProblemCard`, from /kiosk/modules.
//
// All of them share one look: `ConnectionCard`, steps 1-2-3-4 then a QR code.
//
// Safe on a child's screen: /kiosk/steam/* and /kiosk/{familylink,familysafety,giphy}/status
// return a state, the ids of the children it manages
// and a QR image only -- no token, no account name, no link into Admin. Nothing here goes
// into the kiosk's offline cache (kiosk-cache-safe-changes).

type SteamState = 'off' | 'ok' | 'expiring' | 'expired' | 'unreachable'
// The children an account manages, by id. Missing: a module older than this screen.
type Managed = string[] | null | undefined
type SteamStatus = { state: SteamState; until: string | null; children?: Managed }
type ModuleStatus = { state: FamilyLinkState; children?: Managed }
type FamilyLinkState = 'off' | 'ok' | 'expired' | 'unreachable'
type GiphyState = 'not_set' | 'ok' | 'paused' | 'refused'
type Poll = { status: 'pending' | 'done' | 'expired' | 'idle' | 'refused'; qr_svg: string | null; until: string | null }

const STATUS_REFRESH_MS = 5 * 60_000
const POLL_MS = 3_000
const STEAM_GUIDE_URL = guideUrl('how-to/steam-connection-explained.md#renewing-from-the-kiosk')
const FAMILYLINK_GUIDE_URL = guideUrl('how-to/enable-familylink.md#renew-the-cookie-when-it-expires')
const FAMILYSAFETY_GUIDE_URL = guideUrl('how-to/enable-familysafety.md#2-sign-in')

const GIPHY_GUIDE_URL = guideUrl('how-to/connect-giphy.md')
const GIPHY_SEEN_KEY = 'giphy_offer_seen'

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

export function ConnectionsButton({ api, children, database }: {
  api: string
  children: { id: string; name: string }[]
  // A database left behind by an update shows here too, first (ADR-0025, "From the kiosk").
  database?: { status: DatabaseStatus | null; apply: (ids?: string[]) => Promise<boolean> }
}) {
  const [steam, setSteam] = useState<SteamStatus | null>(null)
  const [familyLink, setFamilyLink] = useState<ModuleStatus | null>(null)
  const [familySafety, setFamilySafety] = useState<ModuleStatus | null>(null)
  const [giphy, setGiphy] = useState<GiphyState | null>(null)
  const [problems, setProblems] = useState<ModuleProblem[]>([])
  // Down on two looks in a row: a module that is only restarting after an update makes nothing blink.
  const [stillDown, setStillDown] = useState<string[]>([])
  const downBefore = useRef<string[]>([])
  const [giphySeen, setGiphySeen] = useState(() => {
    try { return localStorage.getItem(GIPHY_SEEN_KEY) === 'true' } catch { return false }
  })
  const [open, setOpen] = useState(false)
  const t = useT()

  const loadStatus = useCallback(() => {
    getJson<SteamStatus>(`${api}/kiosk/steam/status`).then(setSteam)
    getJson<ModuleStatus>(`${api}/kiosk/familylink/status`).then(setFamilyLink)
    getJson<ModuleStatus>(`${api}/kiosk/familysafety/status`).then(setFamilySafety)
    getJson<{ state: GiphyState }>(`${api}/kiosk/giphy/status`).then(s => setGiphy(s?.state ?? null))
    // null: a backend older than this screen, which has no such list.
    getJson<{ problems: ModuleProblem[] }>(`${api}/kiosk/modules`).then(s => {
      const found = s?.problems ?? []
      const down = found.filter(p => p.code === 'no_answer').map(p => p.container)
      setProblems(found.filter(p => !hasItsOwnCard(p)))
      setStillDown(down.filter(c => downBefore.current.includes(c)))
      downBefore.current = down
    })
  }, [api])

  useEffect(() => {
    loadStatus()
    const id = setInterval(loadStatus, STATUS_REFRESH_MS)
    return () => clearInterval(id)
  }, [loadStatus])

  // One card per module: the one that says what to repair.
  const hasProblem = (container: string) => problems.some(p => p.container === container)
  const steamOn = !!steam && steam.state !== 'off' && !hasProblem('kids-tada-steam')
  const familyLinkOn = !!familyLink && familyLink.state !== 'off' && !hasProblem('kids-tada-familylink')
  const familySafetyOn = !!familySafety && familySafety.state !== 'off' && !hasProblem('kids-tada-familysafety')
  const problemAlert = problems.some(p => p.code !== 'no_answer' || stillDown.includes(p.container))
  const databaseAlert = needsDatabaseUpdate(database?.status ?? null)
  // Nothing to show (a backend older than ADR-0068, or not answering): no button at all.
  if (!steamOn && !familyLinkOn && !familySafetyOn && !giphy && !databaseAlert && problems.length === 0) return null
  const steamAlert = steamOn && (steam.state === 'expired' || steam.state === 'expiring')
  const familyLinkAlert = familyLink?.state === 'expired'
  const familySafetyAlert = familySafety?.state === 'expired'
  const giphyAlert = giphy === 'refused'
  const giphyOffer = giphy === 'not_set' && !giphySeen
  const needsAttention = steamAlert || familyLinkAlert || familySafetyAlert || giphyAlert || giphyOffer || databaseAlert || problemAlert

  const manages = (ids: Managed) => {
    if (!ids) return null
    const names = children.filter(c => ids.includes(c.id)).map(c => c.name)
    return names.length > 0 ? t('connections.manages', { names: names.join(', ') }) : ids.length === 0 ? t('connections.managesNobody') : null
  }
  const show = () => {
    setOpen(true)
    if (giphyOffer) try { localStorage.setItem(GIPHY_SEEN_KEY, 'true') } catch { /* private mode: seen until the next reload */ }
  }
  const close = () => {
    setOpen(false)
    if (giphyOffer) setGiphySeen(true) // only now: its steps stay open while it is read the first time
    loadStatus()
  }

  return (
    <>
      <button
        onClick={show}
        className={`shrink-0 text-sm font-normal px-3 py-1 rounded-full active:scale-95 transition-all ${
          needsAttention ? 'bg-amber-500 hover:bg-amber-400 animate-pulse' : 'bg-white/15 hover:bg-white/25'
        }`}
        title={t('connections.button')}
        aria-label={t('connections.button')}
      >
        ⚙️{databaseAlert ? ' 🗄️⚠️' : ''}{problemAlert ? ' 🧩⚠️' : ''}{steamAlert ? ' 🎮⚠️' : ''}{familyLinkAlert ? ' 📱⚠️' : ''}{familySafetyAlert ? ' 💻⚠️' : ''}{giphyAlert ? ' 🎞️⚠️' : giphyOffer ? ' 🎞️' : ''}
      </button>
      {/* Portalled to <body>: the top bar clips anything positioned inside it, so a
          full-screen overlay rendered there would be invisible. */}
      {open && createPortal(
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={close}>
          <div
            className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-lg w-full max-h-[90vh] overflow-y-auto p-6 flex flex-col gap-4"
            onClick={e => e.stopPropagation()}
          >
            <div className="flex justify-between items-center">
              <h2 className="text-xl font-bold">⚙️ {t('connections.title')}</h2>
              <button onClick={close} className="w-11 h-11 text-2xl leading-none text-gray-500 hover:text-gray-700" aria-label={t('connections.close')}>✕</button>
            </div>
            <p className="text-xs font-semibold uppercase tracking-wide text-gray-400 -mt-3">{t('connections.parentsOnly')}</p>
            {databaseAlert && database?.status && (
              <div className="rounded-2xl border-2 border-amber-400 p-4">
                <DatabaseSection status={database.status} apply={database.apply} />
              </div>
            )}
            {problems.map(p => <ModuleProblemCard key={p.container} problem={p} />)}
            {steamOn && <SteamSection api={api} status={steam} manages={manages(steam.children)} alert={steamAlert} onConnected={loadStatus} />}
            {familyLinkOn && <FamilyLinkSection state={familyLink.state} manages={manages(familyLink.children)} />}
            {familySafetyOn && <FamilySafetySection state={familySafety.state} manages={manages(familySafety.children)} />}
            {giphy && <GiphySection state={giphy} alert={giphyAlert || giphyOffer} />}
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}

function SteamSection({ api, status, manages, alert, onConnected }: {
  api: string; status: SteamStatus; manages: string | null; alert: boolean; onConnected: () => void
}) {
  const [qr, setQr] = useState<string | null>(null)
  const [guide, setGuide] = useState(false) // one QR code at a time, or Steam gets shown the wrong one
  const [message, setMessage] = useState<{ tone: 'info' | 'ok' | 'err'; text: string } | null>(null)
  const timer = useRef<ReturnType<typeof setInterval> | null>(null)
  const t = useT()
  const locale = useLocale()

  const stop = () => { if (timer.current) clearInterval(timer.current); timer.current = null }
  useEffect(() => stop, [])

  const start = async () => {
    stop()
    setGuide(false)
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
            onConnected()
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
    <ConnectionCard
      icon="🎮" name="Steam" status={statusText} manages={manages} alert={alert} intro={t('connections.steam.intro')}
      steps={[t('connections.steam.step1'), t('connections.steam.step2'), t('connections.steam.step3'), t('connections.steam.step4')]}
    >
      {guide ? <GuideQr url={STEAM_GUIDE_URL} /> : (
        <QrSlot caption={message && (
          <span className={message.tone === 'ok' ? 'text-green-700' : message.tone === 'err' ? 'text-red-600' : ''}>{message.text}</span>
        )}>
          {qr ? (
            <img src={qr} alt={t('connections.steam.qrAlt')} width={QR_SIZE} height={QR_SIZE} className="rounded-lg" />
          ) : (
            <button onClick={start} className="px-5 py-3 rounded-2xl bg-sky-600 text-white font-bold hover:bg-sky-700 active:scale-95">
              {t('connections.steam.showQr')}
            </button>
          )}
        </QrSlot>
      )}
      {!qr && (
        <button onClick={() => setGuide(!guide)} className="self-center min-h-[2.75rem] px-3 text-sm text-sky-700 underline">
          {guide ? t('connections.steam.backToSignIn') : `📖 ${t('connections.steam.showGuide')}`}
        </button>
      )}
    </ConnectionCard>
  )
}

function FamilySafetySection({ state, manages }: { state: FamilyLinkState; manages: string | null }) {
  const t = useT()
  const status = {
    ok: t('connections.familySafety.ok'), expired: t('connections.familySafety.expired'),
    unreachable: t('connections.familySafety.unreachable'), off: '',
  }[state]
  return (
    <ConnectionCard
      icon="💻" name="Microsoft Family Safety" status={status} manages={manages} alert={state === 'expired'} intro={t('connections.familySafety.intro')}
      steps={[t('connections.familySafety.step1'), t('connections.familySafety.step2'), t('connections.familySafety.step3'), t('connections.familySafety.step4')]}
      note={t('connections.familySafety.note')}
    >
      <GuideQr url={FAMILYSAFETY_GUIDE_URL} />
    </ConnectionCard>
  )
}

function GiphySection({ state, alert }: { state: GiphyState; alert: boolean }) {
  const t = useT()
  return (
    <ConnectionCard
      icon="🎞️" name="Giphy" status={t(`connections.giphy.${state}`)} manages={state === 'not_set' ? null : t('connections.everyone')} alert={alert} intro={t('connections.giphy.intro')}
      howTo={state === 'not_set' ? t('connections.giphy.howTo') : undefined}
      steps={[t('connections.giphy.step1'), t('connections.giphy.step2'), t('connections.giphy.step3'), t('connections.giphy.step4')]}
      note={t('connections.giphy.note')}
    >
      <GuideQr url={GIPHY_GUIDE_URL} />
    </ConnectionCard>
  )
}

function FamilyLinkSection({ state, manages }: { state: FamilyLinkState; manages: string | null }) {
  const t = useT()
  const status = {
    ok: t('connections.familyLink.ok'), expired: t('connections.familyLink.expired'),
    unreachable: t('connections.familyLink.unreachable'), off: '',
  }[state]
  return (
    <ConnectionCard
      icon="📱" name="Google Family Link" status={status} manages={manages} alert={state === 'expired'} intro={t('connections.familyLink.intro')}
      steps={[
        t('connections.familyLink.step1'),
        <>{t('connections.familyLink.step2')} <code className="block mt-1 text-xs bg-gray-100 px-2 py-1.5 rounded break-words">python scripts/renew_familylink_cookie.py</code></>,
        t('connections.familyLink.step3'),
        t('connections.familyLink.step4'),
      ]}
      note={t('connections.familyLink.desktopOnly')}
    >
      <GuideQr url={FAMILYLINK_GUIDE_URL} />
    </ConnectionCard>
  )
}
