// What the two public demos, the wall screen and Admin, tell each other (ADR-0058). Both are opened in the same
// browser tab from the same address, so sessionStorage is enough. Nothing leaves the browser.

export type Side = 'kiosk' | 'admin'
export type Lang = 'fr' | 'en' | 'de' | 'nl'

/** Shown inside another page (the product page): only the app itself then, no bar and no walkthrough. */
export const embedded = window.self !== window.top
// In a frame it would scroll the product page too, away from what the visitor is reading.
if (embedded) Element.prototype.scrollIntoView = () => {}

// A frame shares its page's storage: the family in the product page's pictures is not the one being tried.
const own = embedded ? '_embedded' : ''
export const KIOSK_STATE = `kids_tada_demo_state_v2${own}`
const FOR_ADMIN = `kids_tada_demo_for_admin${own}`
const USED = `kids_tada_demo_used${own}`
export const GIFS = `kids_tada_demo_gifs${own}`

export function read<T>(key: string, storage: () => Storage = () => sessionStorage): T | null {
  try {
    return JSON.parse(storage().getItem(key) ?? 'null') as T | null
  } catch {
    return null
  }
}

export function write(key: string, value: unknown, storage: () => Storage = () => sessionStorage): void {
  try {
    if (value === null) storage().removeItem(key)
    else storage().setItem(key, JSON.stringify(value))
  } catch {
    // Private mode or full: the demo works, it just forgets.
  }
}

/** One child as the wall screen's demo answers it: the same bodies the real backend sends. */
export type ChildForAdmin = {
  tasks: Record<string, unknown> & { coins: number; coins_lost_today: number }
  rewards: { id: number; title: string; coin_cost: number; redeemed: boolean; affordable: boolean }[]
}
export const writeForAdmin = (children: Record<string, ChildForAdmin>) => write(FOR_ADMIN, children)
export const readForAdmin = () => read<Record<string, ChildForAdmin>>(FOR_ADMIN)

/** The rewards a parent has given in Admin's demo. */
export const usedRewards = () => read<number[]>(USED) ?? []
export const setUsedRewards = (ids: number[]) => write(USED, ids)

/** The family as it was at the beginning. The page has to be loaded again afterwards. */
export function resetFamily(): void {
  for (const key of [KIOSK_STATE, FOR_ADMIN, USED, GIFS]) write(key, null)
  try {
    Object.keys(localStorage).filter(k => k.startsWith('kiosk_demo_')).forEach(k => localStorage.removeItem(k))
  } catch {
    // nothing kept
  }
}
