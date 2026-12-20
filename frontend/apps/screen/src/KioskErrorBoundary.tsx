// Last line of defence for the wall screen. Without it, any render error unmounts the whole
// React tree and the kiosk shows only the dark page background — with nobody at a keyboard to
// notice or fix it (that is exactly what a stale offline cache did after #82).
//
// The most likely cause of a render crash on startup is the offline cache (see App.tsx,
// "Local cache"): it was written by an older version and is read before any fresh data
// arrives. So on a crash we drop that cache and reload once. If it crashes again straight
// after, we stop reloading (no loop) and show a readable message instead of a black screen.

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { toLanguage } from '@kids-tada/i18n'
import { CACHE_PREFIX } from './cachePrefix'
import { translatorFor } from './i18n'

const RECOVERY_KEY = 'kiosk_crash_recovered_at'
// A second crash within this window means clearing the cache did not help.
const RECOVERY_WINDOW_MS = 60_000

function clearKioskCache(): void {
  try {
    Object.keys(localStorage)
      .filter(k => k.startsWith(CACHE_PREFIX))
      .forEach(k => localStorage.removeItem(k))
  } catch {
    // Storage unavailable — nothing cached to clear then.
  }
}

function recentlyRecovered(): boolean {
  try {
    const at = Number(sessionStorage.getItem(RECOVERY_KEY))
    return Number.isFinite(at) && Date.now() - at < RECOVERY_WINDOW_MS
  } catch {
    return true // can't remember attempts → don't risk a reload loop
  }
}

// This screen sits above App, which owns the language: use the one App last cached
// (saveCache('language')), else the default.
function cachedTranslator() {
  let language: unknown
  try {
    language = JSON.parse(localStorage.getItem(CACHE_PREFIX + 'language') ?? 'null')?.data
  } catch {
    language = null
  }
  return translatorFor(toLanguage(language))
}

type State = { error: Error | null }

export default class KioskErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Kiosk render crash', error, info.componentStack)
    if (recentlyRecovered()) return
    try {
      sessionStorage.setItem(RECOVERY_KEY, String(Date.now()))
    } catch {
      return
    }
    clearKioskCache()
    window.location.reload()
  }

  render() {
    if (!this.state.error) return this.props.children
    const t = cachedTranslator()
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 p-8 text-center text-white bg-gray-900">
        <div className="text-5xl">😵</div>
        <div className="text-2xl font-bold">{t('crash.title')}</div>
        <div className="text-sm text-white/60 max-w-md break-words">{this.state.error.message}</div>
        <button
          onClick={() => { clearKioskCache(); window.location.reload() }}
          className="px-5 py-2 rounded-full bg-white/10 hover:bg-white/20 font-bold"
        >
          {t('crash.reload')}
        </button>
      </div>
    )
  }
}
