import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { LinkQrCode } from './HomeworkLinks'
import { useT } from './i18n'

// The Google Tasks connection pop-up (ADR-0063, section 5). While Google is the household's
// source and doesn't answer, the backend says so on each child's tasks poll
// (`google_connection`), and the tasks themselves come from Kids-TaDa's local copy, so the
// columns keep working. `alert` turns true at once for a setup problem (token missing or
// rejected, API off) and after 10 minutes for an outage. The pop-up is for a parent: a QR
// code to the how-to, and the two ways out. "Later" hides it for an hour.

export const GOOGLE_CONNECTION_GUIDE_URL =
  'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/fix-the-google-tasks-connection.md'

export type GoogleConnection = { state: string; failingSince: string; alert: boolean }

/** From the backend's `google_connection`; null when absent (Google answers, built-in lists,
 *  or a backend older than ADR-0063). */
export function googleConnectionFrom(raw: unknown): GoogleConnection | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  if (typeof r.state !== 'string') return null
  return {
    state: r.state,
    failingSince: typeof r.failing_since === 'string' ? r.failing_since : '',
    alert: r.alert === true,
  }
}

const SNOOZE_KEY = 'kiosk_google_popup_snoozed_until'
const SNOOZE_MS = 60 * 60 * 1000

function snoozedUntil(): number {
  try {
    return Number(localStorage.getItem(SNOOZE_KEY)) || 0
  } catch {
    return 0
  }
}

export function GoogleConnectionPopup({ connections, names }: {
  connections: Record<string, GoogleConnection | null>
  names: Record<string, string>
}) {
  const t = useT()
  const [until, setUntil] = useState(snoozedUntil)
  const [now, setNow] = useState(() => Date.now())
  // The snooze ends on its own, between two polls.
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 60_000)
    return () => clearInterval(id)
  }, [])

  const alerting = Object.entries(connections).filter(
    (entry): entry is [string, GoogleConnection] => !!entry[1]?.alert,
  )
  if (alerting.length === 0 || now < until) return null

  const later = () => {
    const next = Date.now() + SNOOZE_MS
    try { localStorage.setItem(SNOOZE_KEY, String(next)) } catch { /* private mode: snooze in memory only */ }
    setUntil(next)
  }
  const reason = (state: string) => {
    switch (state) {
      case 'token_missing': return t('googleConnection.tokenMissing')
      case 'token_invalid': return t('googleConnection.tokenInvalid')
      case 'api_disabled': return t('googleConnection.apiDisabled')
      default: return t('googleConnection.unreachable')
    }
  }
  // One line per distinct problem: children sharing a token share it.
  const byState = new Map<string, string[]>()
  for (const [childId, connection] of alerting) {
    byState.set(connection.state, [...(byState.get(connection.state) ?? []), names[childId] ?? childId])
  }

  return createPortal(
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
      <div role="dialog" aria-modal="true" aria-labelledby="google-connection-title"
        className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-md w-full max-h-[90vh] overflow-y-auto p-6 flex flex-col gap-4">
        <h2 id="google-connection-title" className="text-xl font-bold">☁️ {t('googleConnection.title')}</h2>
        <ul className="text-sm flex flex-col gap-1">
          {[...byState].map(([state, children]) => (
            <li key={state}><b>{children.join(', ')}</b> — {reason(state)}</li>
          ))}
        </ul>
        <p className="text-sm text-green-700">✅ {t('googleConnection.stillShowing')}</p>
        <div className="rounded-xl bg-gray-50 px-4 py-3 flex flex-col gap-2 text-sm">
          <p className="font-semibold">{t('googleConnection.forParent')}</p>
          <p>1. {t('googleConnection.fix')}</p>
          <p>2. {t('googleConnection.switch')}</p>
        </div>
        <div className="flex items-center gap-4">
          <LinkQrCode url={GOOGLE_CONNECTION_GUIDE_URL} size={120} />
          <p className="text-sm text-gray-600">{t('googleConnection.qr')}</p>
        </div>
        <div className="flex flex-col items-center gap-1">
          <button onClick={later} className="px-4 py-2 rounded-xl text-gray-600 bg-gray-100 hover:bg-gray-200 font-semibold">
            {t('googleConnection.later')}
          </button>
          <p className="text-xs text-gray-400">{t('googleConnection.laterHint')}</p>
        </div>
      </div>
    </div>,
    document.body,
  )
}
