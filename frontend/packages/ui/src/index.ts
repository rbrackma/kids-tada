// Shared between the kiosk and Admin.
export { qrPath } from './qr'

// Installing a page as an app (ADR-0083). A guess from the browser's own words, good enough to open
// the right steps first: both are always there.
export type InstallDevice = 'ios' | 'android'

export function installDevice(): InstallDevice | null {
  const agent = navigator.userAgent
  // An iPad says it is a Mac; a real Mac has no touch screen.
  if (/iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && navigator.maxTouchPoints > 1)) return 'ios'
  return /Android/.test(agent) ? 'android' : null
}

/** Opened from its icon, or shown by Fully Kiosk Browser: nothing left to install. */
export function openedAsApp(): boolean {
  if ('fully' in window || (navigator as { standalone?: boolean }).standalone === true) return true
  return ['standalone', 'fullscreen'].some(mode => window.matchMedia(`(display-mode: ${mode})`).matches)
}
