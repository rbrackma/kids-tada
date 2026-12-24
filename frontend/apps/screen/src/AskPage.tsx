import { useEffect, useRef, useState } from 'react'
import { LanguageContext, toLanguage, type Language } from '@kids-tada/i18n'
import { fetchModules, topicOf, type HouseModule } from './HelpModules'
import { MODULES } from './ModuleProblem'
import { useT } from './i18n'

// What a parent's phone shows after scanning « Ask an AI » in ❓ Help (ADR-0050): a prepared question
// to copy into the assistant of their choice. Never on the wall screen, and nothing to change here.

const API = `${window.location.protocol}//${window.location.hostname}:8000`

// The question may be pre-filled or not: these links are unofficial and change, and Gemini has none.
// So each button copies it too.
const ASSISTANTS = [
  { name: 'ChatGPT', url: (q: string) => `https://chatgpt.com/?q=${encodeURIComponent(q)}` },
  { name: 'Claude', url: (q: string) => `https://claude.ai/new?q=${encodeURIComponent(q)}` },
  { name: 'Gemini', url: () => 'https://gemini.google.com/app' },
]

type T = ReturnType<typeof useT>

/** The question as far as it can be guessed, and what the assistant has to know to answer it. */
function questionAbout(topic: string, modules: HouseModule[] | null, t: T): { question: string; context: string } {
  const nameOf = (m: HouseModule) => t(MODULES[m.container].name)
  const about = Object.keys(MODULES).find(container => topicOf(container) === topic)
  const state = modules?.find(m => m.container === about)?.state ?? 'off'
  const inUse = (modules ?? []).filter(m => m.state !== 'off')
  const context = [
    t('ask.context'),
    modules && [
      t('ask.available'),
      ...modules.map(m => `- ${nameOf(m)}: ${t(MODULES[m.container].what)}`),
      inUse.length > 0 ? t('ask.inUse', { names: inUse.map(nameOf).join(', ') }) : t('ask.noneInUse'),
    ].join('\n'),
    t('ask.rules'),
  ].filter(Boolean).join('\n\n')
  return { question: about ? t(`ask.${state}`, { name: t(MODULES[about].name) }) : t('ask.open'), context }
}

function Question({ topic, modules }: { topic: string; modules: HouseModule[] | null }) {
  const t = useT()
  const box = useRef<HTMLTextAreaElement>(null)
  const [{ question, context }] = useState(() => questionAbout(topic, modules, t))
  const [mine, setMine] = useState(question)
  const text = `${context}\n\n${mine.trim()}`
  const [copied, setCopied] = useState<boolean | null>(null)

  // At home the page is plain http, where the browser has no navigator.clipboard.
  const copy = () => {
    const field = box.current
    if (!field) return
    field.focus()
    field.setSelectionRange(0, field.value.length)
    let done = false
    try { done = document.execCommand('copy') } catch { /* said below */ }
    setCopied(done)
  }

  const button = 'flex items-center justify-center min-h-[3rem] px-4 py-2 rounded-2xl text-lg font-bold text-center active:scale-95 transition-all'
  return (
    <>
      <h1 className="text-2xl font-extrabold">💬 {t('ask.title')}</h1>
      <p>{t('ask.intro')}</p>
      <textarea
        value={mine} onChange={e => { setMine(e.target.value); setCopied(null) }} aria-label={t('ask.title')}
        rows={5} className="w-full rounded-2xl border-2 border-gray-300 bg-white p-3 text-lg"
      />
      <details className="rounded-2xl bg-white border border-gray-200 px-4 py-3">
        <summary className="font-semibold">{t('ask.sentAlong')}</summary>
        <p className="mt-2 text-sm whitespace-pre-line">{context}</p>
      </details>
      {/* What is copied: out of sight, because a browser only copies from a field that is on the page. */}
      <textarea ref={box} value={text} readOnly tabIndex={-1} aria-hidden="true" className="fixed top-0 -left-[200vw] w-px h-px" />
      <button onClick={copy} className={`${button} bg-blue-600 text-white`}>📋 {t('ask.copy')}</button>
      <p role="status" className={`min-h-[1.5rem] text-center font-semibold ${copied === false ? 'text-red-700' : 'text-green-700'}`}>
        {copied === true ? `✅ ${t('ask.copied')}` : copied === false ? t('ask.copyFailed') : ''}
      </p>
      <div className="grid grid-cols-1 gap-2">
        {ASSISTANTS.map(a => (
          <a key={a.name} href={a.url(text)} target="_blank" rel="noreferrer" onClick={copy} className={`${button} bg-white border-2 border-gray-300`}>
            {t('ask.openIn', { name: a.name })} ↗
          </a>
        ))}
      </div>
      <p className="text-sm text-gray-600">{t('ask.other')}</p>
      <p className="text-sm text-gray-600">🔒 {t('ask.privacy')}</p>
    </>
  )
}

export default function AskPage({ topic }: { topic: string }) {
  const [house, setHouse] = useState<{ language: Language; modules: HouseModule[] | null } | null>(null)
  useEffect(() => {
    const language = fetch(`${API}/config`)
      .then(r => { if (!r.ok) throw new Error(String(r.status)); return r.json() })
      .then(c => toLanguage(c.language))
      .catch(() => toLanguage(navigator.language.slice(0, 2)))
    Promise.all([language, fetchModules(API)]).then(([l, modules]) => setHouse({ language: l, modules }))
  }, [])
  return (
    <div className="h-full overflow-y-auto bg-gray-50 text-gray-800">
      <main className="max-w-xl mx-auto p-4 flex flex-col gap-3 text-base">
        {house && (
          <LanguageContext.Provider value={house.language}>
            <Question topic={topic} modules={house.modules} />
          </LanguageContext.Provider>
        )}
      </main>
    </div>
  )
}
