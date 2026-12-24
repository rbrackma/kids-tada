import { useEffect, useState } from 'react'
import { guideUrl } from './ConnectionCard'
import { LinkQrCode } from './HomeworkLinks'
import { MODULES } from './ModuleProblem'
import { useT } from './i18n'

// The « Modules » and « Ask an AI » tabs of ❓ Help (ADR-0050). Read-only, and nothing secret: names
// and states, no account, no address of a module, no link into Admin (ADR-0049).

export type HouseModule = { container: string; docs: string | null; state: 'active' | 'attention' | 'off' }

/** The modules this kiosk has words for; null when the backend can't say (off, or older than the kiosk). */
export async function fetchModules(api: string): Promise<HouseModule[] | null> {
  try {
    const res = await fetch(`${api}/kiosk/modules`)
    if (!res.ok) return null
    const modules = (await res.json()).modules
    return Array.isArray(modules) ? modules.filter((m: HouseModule) => MODULES[m.container]) : null
  } catch {
    return null
  }
}

/** A container as the topic of a question: `steam`, `school-pronote`. */
export const topicOf = (container: string) => container.replace(/^kids-tada-/, '')

/** The phone page (AskPage.tsx), on the kiosk's own address. A query rather than a path: the public
 *  demo is a folder of files, where any other path is a 404. */
const askUrl = (topic: string) => `${window.location.origin}${import.meta.env.BASE_URL}?ask=${topic}`

function QrWithText({ url, title, text }: { url: string; title: string; text: string }) {
  return (
    <div className="flex-1 min-w-[14rem] flex flex-col items-center gap-2 text-center">
      <p className="text-lg font-bold">{title}</p>
      <LinkQrCode url={url} size={180} />
      <p className="text-sm text-gray-600 max-w-xs">{text}</p>
    </div>
  )
}

const STATE = {
  active: 'bg-green-100 text-green-800', attention: 'bg-amber-100 text-amber-900', off: 'bg-gray-100 text-gray-600',
} as const

export function HelpModules({ api }: { api: string }) {
  const t = useT()
  const [modules, setModules] = useState<HouseModule[] | null | 'loading'>('loading')
  // One module at a time: a phone facing a wall of codes reads the wrong one.
  const [open, setOpen] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    fetchModules(api).then(m => { if (live) setModules(m) })
    return () => { live = false }
  }, [api])

  if (modules === 'loading') return <p className="text-lg text-gray-600">{t('help.modules.loading')}</p>
  if (!modules) return <p className="text-lg text-gray-800">{t('help.modules.unavailable')}</p>
  const inUse = modules.filter(m => m.state !== 'off')
  return (
    <div className="flex flex-col gap-3 text-gray-800">
      <p className="text-xl font-extrabold">
        {t('help.modules.available', { count: modules.length })} · {t('help.modules.inUse', { count: inUse.length })}
      </p>
      <p className="text-base text-gray-600">{t('help.modules.intro')}</p>
      <ul className="rounded-3xl bg-white border-2 border-gray-200 divide-y divide-gray-200 overflow-hidden">
        {[...inUse, ...modules.filter(m => m.state === 'off')].map(m => {
          const { icon, name, what } = MODULES[m.container]
          const isOpen = open === m.container
          return (
            <li key={m.container}>
              <button
                onClick={() => setOpen(isOpen ? null : m.container)} aria-expanded={isOpen}
                className="w-full flex items-center gap-3 px-5 py-4 text-left active:bg-gray-100"
              >
                <span className="text-3xl leading-none" aria-hidden="true">{icon}</span>
                <span className="flex-1 min-w-0">
                  <span className="block text-lg font-bold">{t(name)}</span>
                  <span className="block text-base text-gray-600">{t(what)}</span>
                </span>
                <span className={`shrink-0 rounded-full px-3 py-1 text-sm font-bold ${STATE[m.state] ?? STATE.off}`}>{t(`help.modules.${m.state}`)}</span>
                <span aria-hidden="true" className="text-gray-400">{isOpen ? '▲' : '▼'}</span>
              </button>
              {isOpen && (
                <div className="px-5 pb-5 flex flex-col gap-4">
                  {m.state === 'attention' && <p className="rounded-xl bg-amber-50 border border-amber-300 px-4 py-3">{t('help.modules.seeConnections')}</p>}
                  <div className="flex flex-wrap gap-6">
                    <QrWithText
                      url={guideUrl((m.docs ?? 'docs/how-to/get-started.md').replace(/^docs\//, ''))}
                      title={`📖 ${t('help.modules.guide')}`} text={t('help.modules.guideText')}
                    />
                    <QrWithText url={askUrl(topicOf(m.container))} title={`💬 ${t('help.modules.ask')}`} text={t('help.modules.askText')} />
                  </div>
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function HelpAsk() {
  const t = useT()
  return (
    <div className="rounded-3xl bg-white border-2 border-gray-200 p-6 flex flex-wrap items-center gap-6 text-gray-800">
      <div className="flex-1 min-w-[18rem] flex flex-col gap-3 text-lg">
        <p className="text-2xl font-extrabold">{t('help.ask.title')}</p>
        <p>{t('help.ask.how')}</p>
        <p>{t('help.ask.anyLanguage')}</p>
        <p className="text-base text-gray-600">🔒 {t('help.ask.privacy')}</p>
      </div>
      <LinkQrCode url={askUrl('general')} size={220} />
    </div>
  )
}
