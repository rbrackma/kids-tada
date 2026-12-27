// The « try Admin » demo (`vite --mode demo`): Admin with a made-up family and no backend. Every question is
// answered from what scripts/record_admin_demo.py recorded, moved to today. The children's tasks, coins and rewards come from
// the wall screen's demo when it was opened before (packages/demo-tour). Only a reward can be given, the GIFs set up
// and the language changed; nothing else.
import {
  demoGifs, demoLang, embedded, gifsOf, gifTitle, ICE_CREAM, installGifPictures, readForAdmin, setDemoGifs, setUsedRewards, startTour, usedRewards, type Lang,
} from '@kids-tada/demo-tour'
import { makeTranslate } from '@kids-tada/i18n'

type Recording = { day: string; answers: Record<string, unknown> }

const RECORDINGS: Record<Lang, () => Promise<{ default: unknown }>> = {
  fr: () => import('./fr.json'), en: () => import('./en.json'), de: () => import('./de.json'), nl: () => import('./nl.json'),
}
const LOCKED: Record<Lang, string> = {
  fr: 'C’est une démo : rien n’est enregistré.', en: 'This is a demo: nothing is saved.', de: 'Das ist eine Demo: Nichts wird gespeichert.',
  nl: 'Dit is een demo: er wordt niets opgeslagen.',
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

/** Giphy as the visitor has set it up so far: not at all, at first. */
function gifAnswer(path: string, recorded: unknown, language: Lang): unknown {
  const { connected, pending, approved } = demoGifs()
  const list = (ids: number[]) => ids.map(id => ({
    id, child_id: `child${Math.floor(id / 10)}`, title: gifTitle(id, language), keyword: 'cute cats', url: `/gifs/${id}/file`, downloaded_at: new Date().toISOString().slice(0, 19),
  }))
  if (path === '/gifs/pending') return list(pending)
  if (path === '/gifs/approved') return list(approved)
  if (path === '/kiosk/giphy/status') return { state: connected ? 'ok' : 'not_set' }
  if (path === '/gifs/stats') return { ...(recorded as object), pending_count: pending.length, approved_count: approved.length, giphy: connected ? 'ok' : 'not_set' }
  return undefined
}

/** What the visitor does with the GIFs. Whatever is typed as a key is accepted, and forgotten at once. */
function changeGifs(path: string, body: string): unknown {
  const now = demoGifs()
  if (path === '/gifs/giphy-key' && body) {
    setDemoGifs({ ...now, connected: true })
    return {}
  }
  const child = /^\/children\/(child\d)\/gifs\/download$/.exec(path)?.[1]
  if (child) {
    const fresh = gifsOf(child).filter(id => !now.pending.includes(id) && !now.approved.includes(id))
    setDemoGifs({ ...now, pending: [...now.pending, ...fresh] })
    return { child_id: child, downloaded: fresh.length }
  }
  const one = /^\/gifs\/(\d+)\/decide$/.exec(path)?.[1]
  if (!one && path !== '/gifs/pending/decide') return undefined
  const { decision, ids = [Number(one)] } = JSON.parse(body) as { decision: 'keep' | 'discard'; ids?: number[] }
  const others = (all: number[]) => all.filter(id => !ids.includes(id))
  setDemoGifs({ ...now, pending: others(now.pending), approved: [...others(now.approved), ...(decision === 'keep' ? ids : [])] })
  return {}
}

async function words(language: Lang) {
  const texts = { fr: () => import('../i18n/fr'), en: () => import('../i18n/en'), de: () => import('../i18n/de'), nl: () => import('../i18n/nl') }
  const catalog = Object.values(await texts[language]())[0]
  const t = makeTranslate(catalog, language)
  return {
    ...Object.fromEntries((['today', 'family', 'homework', 'documents', 'system'] as const).map(id => [`tabs.${id}`, t(`tabs.${id}`)])),
    ...Object.fromEntries((['incentives', 'lists', 'screen', 'gifs', 'stats', 'school', 'scans', 'modules', 'security'] as const).map(id => [`subs.${id}`, t(`subs.${id}`)])),
    'first.family': 'lists', 'first.homework': 'school', 'first.documents': 'scans', 'family-safety': 'Family Safety', use: t('rewards.use'),
    connect: t('gifs.connect.connect'), download: t('gifs.downloadNow'), loadPending: t('gifs.loadPending'),
    keep: t('gifs.keep'), discard: t('gifs.discard'), keepAll: t('gifs.keepAll'),
    ice: readForAdmin()?.child2?.rewards.find(r => r.id === ICE_CREAM)?.title ?? '',
  }
}

export async function startDemo(): Promise<void> {
  const language = demoLang()
  const answers = toToday((await RECORDINGS[language]()).default as Recording)
  const refused = refusal(language)
  installGifPictures()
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
      if (path === '/admin/language') {
        // The demo's language is in its address: the page opens again in the one just tapped.
        const query = new URLSearchParams(window.location.search)
        query.set('lang', (JSON.parse(String(init?.body)) as { language: Lang }).language)
        window.location.search = query.toString()
        return new Promise<Response>(() => {})
      }
      const changed = changeGifs(path, String(init?.body ?? ''))
      if (changed && init?.method !== 'DELETE') return reply(200, changed)
      refused()
      return reply(503, { detail: LOCKED[language] })
    }
    const recorded = find(answers, path + url.search)
    const found = fromKiosk(path) ?? gifAnswer(path, recorded, language) ?? recorded
    return found === undefined ? reply(404, { detail: 'Not in the demo' }) : reply(200, found)
  }
  if (!embedded) startTour('admin', await words(language))
}
