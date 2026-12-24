import { FAQ_URLS, faqIn, useLanguage } from '@kids-tada/i18n'
import { DOCS_ORIGIN } from '../shared'
import { useT } from '../i18n'

/** Système → Questions (ADR-0074): the same questions as in the kiosk's « Aide ». */
export function FaqList() {
  const t = useT()
  return (
    <div className="flex flex-col gap-6">
      {faqIn(useLanguage()).map(section => (
        <section key={section.id}>
          <h2 className="text-lg font-extrabold text-white mb-2">{section.title}</h2>
          <ul className="rounded-2xl bg-white text-gray-900 divide-y divide-gray-200 overflow-hidden">
            {section.items.map(item => (
              <li key={item.id}>
                <details className="group">
                  <summary className="flex items-center gap-3 min-h-[3rem] px-4 py-3 font-semibold cursor-pointer list-none [&::-webkit-details-marker]:hidden">
                    <span className="flex-1">{item.question}</span>
                    <span aria-hidden="true" className="text-gray-500 transition-transform group-open:rotate-90">›</span>
                  </summary>
                  <div className="px-4 pb-4 text-gray-700">
                    {item.paragraphs.map(p => <p key={p} className="mb-2 whitespace-pre-line">{p}</p>)}
                    {item.picture && <img src={`/${item.picture.file}`} alt={item.picture.text} loading="lazy" className="mb-3 w-full max-w-sm rounded-xl border border-gray-300" />}
                    {item.after.map(p => <p key={p} className="mb-2 whitespace-pre-line">{p}</p>)}
                    {item.links.length > 0 && (
                      <ul className="flex flex-col">
                        {item.links.map(link => (
                          <li key={link}>
                            <a href={FAQ_URLS[link]} target="_blank" rel="noreferrer" className="inline-flex items-center min-h-[2.75rem] font-semibold text-indigo-700 underline">
                              {t(`faq.link.${link}`)} ↗
                            </a>
                          </li>
                        ))}
                      </ul>
                    )}
                    {item.page && (
                      <a
                        href={`${DOCS_ORIGIN}/doc-as-code-${item.page}/`} target="_blank" rel="noreferrer"
                        className="inline-flex items-center min-h-[2.75rem] font-semibold text-indigo-700 underline"
                      >
                        {t(`faq.${item.page}`)}
                      </a>
                    )}
                  </div>
                </details>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
