import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

// ⚙️ in the kiosk's top bar: whether the Steam sign-in still works (⚠️ when it has
// expired or expires within two weeks) and, for a parent, the QR code to renew it
// without opening Admin (ADR-0048 follow-up).
//
// Safe on a child's screen: the QR code is only a sign-in *request*. It completes only
// when someone approves it in their own Steam app, and the module keeps it only if that
// account is an adult of the children's Steam Family -- a child approving it with their
// own account is refused and nothing changes. The backend's /kiosk/steam/* routes return
// a QR image and a state, never a token, an account name or a link into Admin.
//
// Nothing here goes into the kiosk's offline cache (kiosk-cache-safe-changes): it's
// fetched live and simply absent while offline.

type SteamState = 'off' | 'ok' | 'expiring' | 'expired' | 'unreachable'
type Status = { state: SteamState; until: string | null }
type Poll = { status: 'pending' | 'done' | 'expired' | 'idle' | 'refused'; qr_svg: string | null; until: string | null }

const STATUS_REFRESH_MS = 5 * 60_000
const POLL_MS = 3_000

function dateText(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : ''
}

export function SteamRenewalButton({ api }: { api: string }) {
  const [status, setStatus] = useState<Status | null>(null)
  const [open, setOpen] = useState(false)

  const loadStatus = useCallback(() => {
    fetch(`${api}/kiosk/steam/status`)
      .then(r => (r.ok ? r.json() : null))
      .then(s => setStatus(s))
      .catch(() => setStatus(null))
  }, [api])

  useEffect(() => {
    loadStatus()
    const id = setInterval(loadStatus, STATUS_REFRESH_MS)
    return () => clearInterval(id)
  }, [loadStatus])

  if (!status || status.state === 'off') return null  // module not set up: no button at all
  const needsAttention = status.state === 'expired' || status.state === 'expiring'

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className={`shrink-0 text-sm font-normal px-3 py-1 rounded-full active:scale-95 transition-all ${
          needsAttention ? 'bg-amber-500 hover:bg-amber-400 animate-pulse' : 'bg-white/15 hover:bg-white/25'
        }`}
        title="Connexion Steam (parents)"
        aria-label="Connexion Steam (parents)"
      >
        ⚙️{needsAttention ? ' 🎮⚠️' : ''}
      </button>
      {/* Portalled to <body>: the top bar clips anything positioned inside it, so a
          full-screen overlay rendered there would be invisible. */}
      {open && createPortal(
        <SteamRenewalDialog api={api} status={status} onClose={() => { setOpen(false); loadStatus() }} />,
        document.body,
      )}
    </>
  )
}

function SteamRenewalDialog({ api, status, onClose }: { api: string; status: Status; onClose: () => void }) {
  const [qr, setQr] = useState<string | null>(null)
  const [message, setMessage] = useState<{ tone: 'info' | 'ok' | 'err'; text: string } | null>(null)
  const timer = useRef<ReturnType<typeof setInterval> | null>(null)

  const stop = () => { if (timer.current) clearInterval(timer.current); timer.current = null }
  useEffect(() => stop, [])

  const start = async () => {
    stop()
    setMessage({ tone: 'info', text: 'Demande à Steam…' })
    try {
      const r = await fetch(`${api}/kiosk/steam/login/start`, { method: 'POST' })
      if (!r.ok) throw new Error(String(r.status))
      setQr((await r.json()).qr_svg)
      setMessage({ tone: 'info', text: "Scanne avec l'application Steam du parent, puis valide." })
      timer.current = setInterval(async () => {
        try {
          const p: Poll = await fetch(`${api}/kiosk/steam/login/poll`, { method: 'POST' }).then(res => res.json())
          if (p.qr_svg) setQr(p.qr_svg)
          if (p.status === 'done') {
            stop(); setQr(null)
            setMessage({ tone: 'ok', text: `Connecté ! Valable jusqu'au ${dateText(p.until)}.` })
          } else if (p.status === 'refused') {
            stop(); setQr(null)
            setMessage({ tone: 'err', text: "Refusé : seul un compte parent de la famille Steam peut connecter Kids-TaDa. Rien n'a changé." })
          } else if (p.status === 'expired' || p.status === 'idle') {
            stop(); setQr(null)
            setMessage({ tone: 'err', text: 'Le QR code a expiré. Recommence.' })
          }
        } catch {
          stop(); setMessage({ tone: 'err', text: 'Steam ne répond pas. Réessaie plus tard.' })
        }
      }, POLL_MS)
    } catch {
      setMessage({ tone: 'err', text: 'Le module Steam ne répond pas. Réessaie plus tard.' })
    }
  }

  const statusText = {
    ok: `✅ Steam est connecté jusqu'au ${dateText(status.until)}.`,
    expiring: `⚠️ La connexion Steam se termine le ${dateText(status.until)} : renouvelle-la bientôt.`,
    expired: '⚠️ La connexion Steam a expiré : les récompenses Steam attendent qu\'un parent les accorde.',
    unreachable: '⚠️ Le module Steam ne répond pas.',
    off: '',
  }[status.state]

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={() => { stop(); onClose() }}>
      <div className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-md w-full p-6 flex flex-col items-center gap-3 text-center" onClick={e => e.stopPropagation()}>
        <div className="w-full flex justify-between items-center">
          <h2 className="text-xl font-bold">🎮 Connexion Steam</h2>
          <button onClick={() => { stop(); onClose() }} className="text-2xl leading-none px-2 text-gray-400 hover:text-gray-700" aria-label="Fermer">✕</button>
        </div>
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">Réservé aux parents</p>
        <p className="text-sm">{statusText}</p>
        {qr ? (
          <img src={qr} alt="QR code de connexion Steam" className="w-60 h-60 rounded-xl border" />
        ) : (
          <button onClick={start} className="px-5 py-3 rounded-2xl bg-sky-500 text-white font-bold hover:bg-sky-600 active:scale-95">
            {status.state === 'ok' ? 'Se reconnecter (QR code)' : 'Afficher le QR code'}
          </button>
        )}
        {message && (
          <p className={`text-sm ${message.tone === 'ok' ? 'text-green-600' : message.tone === 'err' ? 'text-red-600' : 'text-gray-600'}`}>
            {message.text}
          </p>
        )}
        <p className="text-xs text-gray-500">
          Dans l'application <b>Steam</b> du téléphone (compte parent) : onglet <b>Steam Guard</b> (le bouclier) →
          scanner un QR code → <b>Se connecter</b>.
        </p>
      </div>
    </div>
  )
}
