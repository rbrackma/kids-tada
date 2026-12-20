// The strip above the public demo (ADR-0058): says the data is made up, links the project and
// its getting-started guide, switches language and starts over. Below it, a "Try it" card
// points at the list that earns screen time, and a pop-up says so once the visitor has
// earned it. Shown only in the demo build.
import { useEffect, useState } from 'react'
import { LANGUAGES, LANGUAGE_NAMES } from '@kids-tada/i18n'
import { GUIDE_URL } from '../Onboarding'
import { translatorFor } from '../i18n'
import { DEMO_EARNED_EVENT, DEMO_GRANTED_EVENT, demoLanguage, resetDemo, tryItReward, type DemoReward } from './fakeBackend'

const REPO_URL = 'https://github.com/rbrackma/kids-tada'
const EARNED_SHOWN_MS = 12_000
const GRANTED_SHOWN_MS = 20_000
// Classes the demo puts on a child's 🎮 to say "here": written out in full so Tailwind keeps them.
const POINT_HERE = ['ring-4', 'ring-amber-300', 'animate-pulse']

/** The 🎮 button in `child`'s column: the column whose heading is the child's name. */
function playtimeButtonOf(child: string, label: string): HTMLElement | null {
  const heading = [...document.querySelectorAll('h1, h2, h3')].find(h => h.textContent?.trim() === child)
  for (let el = heading?.parentElement ?? null; el; el = el.parentElement) {
    const button = el.querySelector<HTMLElement>(`button[aria-label="${label}"]`)
    if (button) return button
  }
  return null
}

function goTo(params: URLSearchParams): void {
  const query = params.toString()
  window.location.search = query ? `?${query}` : ''
}

export default function DemoSiteBanner() {
  const language = demoLanguage()
  const t = translatorFor(language)
  const [earned, setEarned] = useState<DemoReward | null>(null)
  const [granted, setGranted] = useState<DemoReward | null>(null)
  const [tryIt, setTryIt] = useState<DemoReward | null>(() => tryItReward())
  const [tipClosed, setTipClosed] = useState(false)

  useEffect(() => {
    let timer: number | undefined
    const onEarned = (e: Event) => {
      setEarned((e as CustomEvent<DemoReward>).detail)
      setTryIt(tryItReward())
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setEarned(null), EARNED_SHOWN_MS)
    }
    // Step 2 of the walkthrough: the tap added the minutes by itself. Say so, and make the
    // child's 🎮 pulse until it's tapped: that's where the time left is.
    let pointed: HTMLElement | null = null
    const stopPointing = () => {
      pointed?.classList.remove(...POINT_HERE)
      pointed?.removeEventListener('click', stopPointing)
      pointed = null
    }
    const onGranted = (e: Event) => {
      const reward = (e as CustomEvent<DemoReward>).detail
      setEarned(null)
      setGranted(reward)
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setGranted(null), GRANTED_SHOWN_MS)
      stopPointing()
      pointed = playtimeButtonOf(reward.child, t('playtime.buttonHint'))
      pointed?.classList.add(...POINT_HERE)
      pointed?.addEventListener('click', stopPointing)
    }
    window.addEventListener(DEMO_EARNED_EVENT, onEarned)
    window.addEventListener(DEMO_GRANTED_EVENT, onGranted)
    // The tip goes away by itself once its list is done, whoever ticked it.
    const poll = window.setInterval(() => setTryIt(tryItReward()), 2_000)
    return () => {
      window.removeEventListener(DEMO_EARNED_EVENT, onEarned)
      window.removeEventListener(DEMO_GRANTED_EVENT, onGranted)
      window.clearInterval(poll)
      window.clearTimeout(timer)
      stopPointing()
    }
    // `t` only changes with the language, and switching language reloads the page.
  }, [])

  const where = (r: DemoReward) => (r.provider === 'steam' ? t('demoSite.steam') : t('demoSite.tablet'))
  const params = (r: DemoReward) => ({ child: r.child, list: r.list, number: r.number, minutes: r.minutes, where: where(r) })
  const switchTo = (lang: string) => {
    const query = new URLSearchParams(window.location.search)
    query.set('lang', lang)
    goTo(query)
  }
  const startOver = () => {
    resetDemo()
    try {
      Object.keys(localStorage).filter(k => k.startsWith('kiosk_demo_')).forEach(k => localStorage.removeItem(k))
    } catch {
      // nothing cached
    }
    window.location.reload()
  }
  const link = 'underline underline-offset-2 hover:text-white'
  const pill = 'px-2 py-0.5 rounded-full text-sm'
  return (
    <>
      <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 px-4 py-1.5 bg-indigo-700 text-indigo-50 text-sm">
        <span className="font-bold">🧪 {t('demoSite.title')}</span>
        <span>{t('demoSite.text')}</span>
        <a className={`font-semibold ${link}`} href={GUIDE_URL} target="_blank" rel="noreferrer">{t('demoSite.install')} →</a>
        <a className={link} href={REPO_URL} target="_blank" rel="noreferrer">GitHub</a>
        <span className="flex items-center gap-1" role="group" aria-label={t('demoSite.language')}>
          {LANGUAGES.map(l => (
            <button
              key={l} onClick={() => switchTo(l)} title={LANGUAGE_NAMES[l]} aria-pressed={l === language}
              className={`${pill} ${l === language ? 'bg-white text-indigo-800 font-bold' : 'bg-white/15 hover:bg-white/25'}`}
            >
              {l.toUpperCase()}
            </button>
          ))}
        </span>
        <button onClick={startOver} className={`${pill} bg-white/15 hover:bg-white/25`}>↺ {t('demoSite.startOver')}</button>
      </div>

      {tryIt && !tipClosed && !earned && !granted && (
        <div className="fixed bottom-10 right-4 z-[40] max-w-sm flex gap-2 items-start rounded-2xl bg-amber-300 text-amber-950 shadow-2xl px-4 py-3 text-sm font-semibold">
          <span className="text-xl leading-none" aria-hidden="true">👉</span>
          <span className="flex-1">{t('demoSite.tryIt', params(tryIt))}</span>
          <button onClick={() => setTipClosed(true)} className="text-lg leading-none px-1 opacity-70 hover:opacity-100" aria-label={t('demoSite.close')}>✕</button>
        </div>
      )}

      {earned && (
        <div
          role="status" onClick={() => setEarned(null)}
          className="fixed top-24 left-1/2 -translate-x-1/2 z-[70] max-w-xl w-[90%] rounded-3xl bg-sky-500 text-white shadow-2xl px-6 py-4 text-xl font-bold text-center cursor-pointer"
        >
          {t('demoSite.earned', params(earned))}
        </div>
      )}

      {granted && (
        <div
          role="status" onClick={() => setGranted(null)}
          className="fixed top-24 left-1/2 -translate-x-1/2 z-[70] max-w-xl w-[90%] rounded-3xl bg-emerald-500 text-white shadow-2xl px-6 py-4 text-xl font-bold text-center cursor-pointer"
        >
          {t('demoSite.granted', params(granted))}
        </div>
      )}
    </>
  )
}
