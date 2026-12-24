import { useState } from 'react'
import { createPortal } from 'react-dom'
import type { FaqPage } from '@kids-tada/i18n'
import { LinkQrCode } from './HomeworkLinks'
import { useT, type Key } from './i18n'

// The doc-as-code pages, readable on the kiosk (ADR-0050). The kiosk serves them itself, never Admin,
// and the viewer lets no link out: this is a child's screen (ADR-0049).

export type DocPage = FaqPage | 'specifications'

/** The public demo has none of them: it is built without the documentation, which is private for now. */
export const HAS_DOC_PAGES = import.meta.env.MODE !== 'demo'

const GITHUB = 'https://github.com/rbrackma/kids-tada'
const PAGES: { id: DocPage; icon: string; name: Key; about: Key }[] = [
  { id: 'specifications', icon: '📐', name: 'onboarding.specTitle', about: 'onboarding.specText' },
  { id: 'architecture', icon: '🏗️', name: 'onboarding.docTitle', about: 'onboarding.docText' },
  { id: 'database', icon: '🗄️', name: 'onboarding.dbTitle', about: 'onboarding.dbText' },
]
const pathOf = (page: DocPage) => `/doc-as-code-${page}/`

/** What a tap on a link does: stay in the pages, show a QR code for the phone, or nothing useful here. */
export function linkTarget(href: string, base: string): { stay: true } | { stay: false; qr: string | null } {
  let url: URL
  try { url = new URL(href, base) } catch { return { stay: false, qr: null } }
  const here = new URL(base)
  if (url.origin === here.origin) {
    // The three pages, and places in them. Any other file reads better on GitHub, on a phone.
    if (PAGES.some(p => url.pathname === pathOf(p.id) || url.pathname === `${pathOf(p.id)}index.html`)) return { stay: true }
    return { stay: false, qr: `${GITHUB}/blob/main${url.pathname}${url.hash}` }
  }
  // Kids-TaDa's own addresses (the API's pages, Admin) are for a parent's computer.
  if (url.protocol !== 'https:' || url.hostname === here.hostname) return { stay: false, qr: null }
  return { stay: false, qr: url.href }
}

export function DocViewer({ page, onClose }: { page: DocPage; onClose: () => void }) {
  const t = useT()
  const [link, setLink] = useState<{ qr: string | null } | null>(null)

  // Same origin, so the kiosk can listen inside the page. On the document, because the tables and
  // the diagrams arrive after the page; a link in a diagram is an SVG one.
  const watchLinks = (frame: HTMLIFrameElement) => {
    const doc = frame.contentDocument
    if (!doc) return
    const onTap = (e: Event) => {
      const a = (e.target as Element | null)?.closest?.('a')
      const href = a?.getAttribute('href') ?? a?.getAttribute('xlink:href')
      if (!href) return
      const target = linkTarget(href, doc.location.href)
      if (target.stay) { a?.removeAttribute('target'); return }
      e.preventDefault()
      e.stopPropagation()
      setLink({ qr: target.qr })
    }
    doc.addEventListener('click', onTap, true)
    doc.addEventListener('auxclick', onTap, true)
  }

  return createPortal(
    <div className="fixed inset-0 z-[60] bg-black/80 flex flex-col p-3 gap-2" onClick={e => e.stopPropagation()}>
      <button onClick={onClose} className="self-end text-lg font-bold px-4 py-2 rounded-full bg-white text-gray-800 active:scale-95">
        ✕ {t('onboarding.viewerClose')}
      </button>
      <iframe src={pathOf(page)} title={t(PAGES.find(p => p.id === page)?.name ?? 'help.title')} onLoad={e => watchLinks(e.currentTarget)} className="flex-1 w-full rounded-2xl bg-white" />
      {link && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center p-4" onClick={() => setLink(null)}>
          <div className="bg-white text-gray-800 rounded-3xl p-6 max-w-md flex flex-col items-center gap-4 text-center" onClick={e => e.stopPropagation()}>
            <p className="text-lg font-bold">{link.qr ? t('help.docs.onPhone') : t('help.docs.onComputer')}</p>
            {link.qr && <LinkQrCode url={link.qr} size={220} />}
            {link.qr?.startsWith(GITHUB) && <p className="text-sm text-gray-600">{t('help.docs.private')}</p>}
            <button onClick={() => setLink(null)} className="min-h-[2.75rem] px-6 rounded-full bg-blue-600 text-white text-lg font-bold active:scale-95">
              {t('onboarding.viewerClose')}
            </button>
          </div>
        </div>
      )}
    </div>,
    document.body,
  )
}

/** One big button per page. */
export function DocTiles({ onOpen }: { onOpen: (page: DocPage) => void }) {
  const t = useT()
  return (
    <>
      {PAGES.map(p => (
        <button
          key={p.id} onClick={() => onOpen(p.id)}
          className="flex-1 min-w-[18rem] flex flex-col items-start gap-1 text-left rounded-3xl border-2 border-gray-200 bg-white p-4 text-gray-800 hover:border-blue-400 active:scale-[0.98] transition-all"
        >
          <span className="text-4xl" aria-hidden="true">{p.icon}</span>
          <span className="text-xl font-extrabold leading-tight">{t(p.name)}</span>
          <span className="text-sm text-gray-500">{t(p.about)}</span>
          <span className="text-xs text-gray-400 mt-1">{t('onboarding.tapToOpen')}</span>
        </button>
      ))}
    </>
  )
}

export function HelpDocs({ onOpen }: { onOpen: (page: DocPage) => void }) {
  const t = useT()
  return (
    <div className="flex flex-col gap-4 text-gray-800">
      <p className="text-lg">{t('help.docs.intro')}</p>
      <div className="flex flex-wrap gap-4"><DocTiles onOpen={onOpen} /></div>
      <p className="text-base text-gray-600">{t('help.docs.note')}</p>
    </div>
  )
}
