import { useState } from 'react'
import { FAQ_URLS, faqIn, useLanguage, type FaqPage } from '@kids-tada/i18n'
import { HAS_DOC_PAGES } from './DocPages'
import { LinkQrCode } from './HomeworkLinks'
import { useT } from './i18n'

/** The « Questions » tab of ❓ Help (ADR-0074). The same questions as in Admin; one answer open at a time. */
export default function Faq({ onOpenPage }: { onOpenPage: (page: FaqPage) => void }) {
  const t = useT()
  const [open, setOpen] = useState<string | null>(null)
  return (
    <div className="flex flex-col gap-6 text-gray-800">
      {faqIn(useLanguage()).map(section => (
        <section key={section.id}>
          <h3 className="text-xl font-extrabold mb-2">{section.title}</h3>
          <ul className="rounded-3xl bg-white border-2 border-gray-200 divide-y divide-gray-200 overflow-hidden">
            {section.items.map(item => (
              <li key={item.id}>
                <button
                  onClick={() => setOpen(o => (o === item.id ? null : item.id))} aria-expanded={open === item.id}
                  className="w-full flex items-center gap-3 px-5 py-4 text-left text-lg font-bold active:bg-gray-100"
                >
                  <span className="flex-1">{item.question}</span>
                  <span aria-hidden="true" className="text-gray-400">{open === item.id ? '▲' : '▼'}</span>
                </button>
                {open === item.id && (
                  <div className="px-5 pb-5 max-w-3xl text-lg">
                    {item.paragraphs.map(p => <p key={p} className="mb-3 whitespace-pre-line">{p}</p>)}
                    {item.picture && <img src={`${import.meta.env.BASE_URL}${item.picture.file}`} alt={item.picture.text} className="mb-3 w-full max-w-sm rounded-2xl border border-gray-300" />}
                    {item.after.map(p => <p key={p} className="mb-3 whitespace-pre-line">{p}</p>)}
                    {item.links.length > 0 && (
                      <ul className="flex flex-wrap gap-6">
                        {item.links.map(link => (
                          <li key={link} className="w-36 flex flex-col items-center gap-1 text-center text-sm text-gray-600">
                            <LinkQrCode url={FAQ_URLS[link]} size={120} />
                            <span>{t(`help.link.${link}`)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {item.page && HAS_DOC_PAGES && (
                      <button
                        onClick={() => item.page && onOpenPage(item.page)}
                        className="px-4 py-2 rounded-full bg-blue-600 text-white font-bold active:scale-95 transition-all"
                      >
                        {t(`help.page.${item.page}`)}
                      </button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
