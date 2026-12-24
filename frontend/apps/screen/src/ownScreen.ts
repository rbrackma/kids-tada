// One screen per child, by address (ADR-0079): `/` is the screen everybody shares, `/emma` is Emma's,
// `/emma-leo` shows both, in that order. The backend makes the addresses (`address` in /config).
// The backend gives such a screen only its own children's data (api.ts). That is no lock: whoever types
// another address gets that one.

// The demo is one page of a web site, under an address of its own.
const DEMO = import.meta.env.MODE === 'demo'

function screenOf(path: string): string | null {
  let name = path.replace(/^\/+|\/+$/g, '')
  try { name = decodeURIComponent(name) } catch { /* as typed: nobody's */ }
  return DEMO || name === '' || name === 'index.html' ? null : name.toLowerCase()
}

/** null: the main screen. */
export const OWN_SCREEN = screenOf(window.location.pathname)

/** Nobody at all as soon as one name is wrong: half a page would look as if a child were missing. */
export function childrenOf<C extends { address?: string }>(screen: string, everybody: C[]): C[] {
  const found: C[] = []
  for (const name of screen.split('-')) {
    const child = everybody.find(c => c.address === name)
    if (!child) return []
    if (found.indexOf(child) < 0) found.push(child)
  }
  return found
}

/** What this screen keeps for when the network is down is its own: a tablet that once showed everybody
 *  must not start with the others at `/emma`. */
export const ownKey = (key: string) => (OWN_SCREEN === null ? key : `${key}_${OWN_SCREEN}`)

/** Installed as an app (ADR-0083), the icon must open this address, not the main screen. */
export function installOwnScreen() {
  const link = document.querySelector('link[rel="manifest"]')
  if (OWN_SCREEN !== null && link) link.setAttribute('href', `/manifest-${encodeURIComponent(OWN_SCREEN)}.json`)
}
