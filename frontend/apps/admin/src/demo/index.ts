// The « try Admin » demo (`vite --mode demo`): Admin with a made-up family and no backend. Every question is
// answered from what scripts/record_admin_demo.py recorded, moved to today. The children's tasks, coins and rewards come from
// the wall screen's demo when it was opened before (packages/demo-tour). Only a reward can be given; nothing else is changed.
import { demoLang, embedded, ICE_CREAM, readForAdmin, setUsedRewards, startTour, usedRewards, type Lang } from '@kids-tada/demo-tour'
import { makeTranslate } from '@kids-tada/i18n'

type Recording = { day: string; answers: Record<string, unknown> }

const RECORDINGS: Record<Lang, () => Promise<{ default: unknown }>> = {
  fr: () => import('./fr.json'), en: () => import('./en.json'), de: () => import('./de.json'),
}
const LOCKED: Record<Lang, string> = {
  fr: 'C’est une démo : rien n’est enregistré.', en: 'This is a demo: nothing is saved.', de: 'Das ist eine Demo: Nichts wird gespeichert.',
}

const DAY = 86_400

/** Dates and times of the recording, as far from today as they were from the day it was made. */
function toToday(recording: Recording): Recording['answers'] {
  const now = new Date()
  const days = Math.round((Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - Date.parse(recording.day)) / DAY / 1000)
  const move = (value: unknown): unknown => {
    if (typeof value === 'string') {
      return value.replace(/\b20\d\d-\d\d-\d\d(?!\d)/g, d => new Date(Date.parse(d) + days * DAY * 1000).toISOString().slice(0, 10))
    }
    if (typeof value === 'number') return value > 1.6e9 && value < 2.5e9 ? value + days * DAY : value // seconds since 1970
    if (Array.isArray(value)) return value.map(move)
    if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k, v]) => [move(k), move(v)]))
    return value
  }
  return move(recording.answers) as Recording['answers']
}

/** The same question, or the one closest to it: as many of its parts as possible, about the same page. */
function find(answers: Recording['answers'], asked: string): unknown {
  if (asked in answers) return answers[asked]
  const [path, query = ''] = asked.split('?')
  const wanted = query.split('&')
  let best: string | undefined
  let most = -1
  for (const known of Object.keys(answers)) {
    const [knownPath, knownQuery = ''] = known.split('?')
    if (knownPath !== path) continue
    const same = knownQuery.split('&').filter(part => wanted.includes(part)).length
    if (same > most) [best, most] = [known, same]
  }
  return best === undefined ? undefined : answers[best]
}

/** Says for a moment that nothing is saved. */
function refusal(language: Lang): () => void {
  const note = document.createElement('div')
  note.style.cssText = 'position:fixed;left:50%;bottom:84px;transform:translateX(-50%);z-index:9999;max-width:92vw;padding:8px 16px;border-radius:999px;'
    + 'background:#b45309;color:#fff;font:600 15px system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.4);pointer-events:none;text-align:center'
  note.setAttribute('role', 'status')
  note.hidden = true
  note.textContent = LOCKED[language]
  document.body.append(note)
  let back = 0
  return () => {
    note.hidden = false
    window.clearTimeout(back)
    back = window.setTimeout(() => { note.hidden = true }, 3500)
  }
}

/** A child's tasks or rewards as the wall screen's demo left them, less the rewards given here since. */
function fromKiosk(path: string): unknown {
  const [, child, what] = /^\/children\/(child\d)\/(tasks|rewards)$/.exec(path) ?? []
  const family = readForAdmin()?.[child]
  if (!family) return undefined
  const used = usedRewards()
  // `redeemed` is what the wall screen knew when it was last open: its coins are already without those.
  const since = family.rewards.filter(r => used.includes(r.id) !== r.redeemed)
  const spent = since.reduce((n, r) => n + (r.redeemed ? -r.coin_cost : r.coin_cost), 0)
  const coins = family.tasks.coins - spent
  if (what === 'tasks') return { ...family.tasks, coins, coins_lost_today: family.tasks.coins_lost_today + spent }
  return family.rewards.map(r => ({
    ...r, redeemed: used.includes(r.id), affordable: coins >= r.coin_cost,
    redeemed_at: used.includes(r.id) ? new Date().toISOString().slice(0, 19) : null,
  }))
}

async function words(language: Lang) {
  const texts = { fr: () => import('../i18n/fr'), en: () => import('../i18n/en'), de: () => import('../i18n/de') }
  const catalog = Object.values(await texts[language]())[0]
  const t = makeTranslate(catalog, language)
  return {
    ...Object.fromEntries((['today', 'family', 'system'] as const).map(id => [`tabs.${id}`, t(`tabs.${id}`)])),
    ...Object.fromEntries((['incentives', 'lists', 'screen', 'gifs', 'stats', 'modules'] as const).map(id => [`subs.${id}`, t(`subs.${id}`)])),
    'first.family': 'lists', 'family-safety': 'Family Safety', use: t('rewards.use'),
    ice: readForAdmin()?.child2?.rewards.find(r => r.id === ICE_CREAM)?.title ?? '',
  }
}

export async function startDemo(): Promise<void> {
  const language = demoLang()
  const answers = toToday((await RECORDINGS[language]()).default as Recording)
  const refused = refusal(language)
  const real = window.fetch.bind(window)
  const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

  window.fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : String(input), window.location.href)
    if (!url.pathname.startsWith('/api/')) return real(input, init)
    const path = url.pathname.slice('/api'.length)
    if ((init?.method ?? 'GET') !== 'GET') {
      const [, id, what] = /^\/rewards\/(\d+)\/(redeem|undo-redeem)$/.exec(path) ?? []
      if (id && readForAdmin()) {
        const others = usedRewards().filter(r => r !== Number(id))
        setUsedRewards(what === 'redeem' ? [...others, Number(id)] : others)
        return reply(200, {})
      }
      refused()
      return reply(503, { detail: LOCKED[language] })
    }
    const found = fromKiosk(path) ?? find(answers, path + url.search)
    return found === undefined ? reply(404, { detail: 'Not in the demo' }) : reply(200, found)
  }
  if (!embedded) startTour('admin', await words(language))
}
