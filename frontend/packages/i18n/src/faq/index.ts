// The questions and answers in the household's language, ready to list (ADR-0074).

import type { Language, Same } from '../index'
import de from './de'
import en from './en'
import fr from './fr'

export type FaqPage = 'database' | 'architecture'
export type FaqItem = { id: string; question: string; paragraphs: string[]; page?: FaqPage }
export type FaqSection = { id: string; title: string; items: FaqItem[] }

// The page that shows more, where one does. Each app has its own address and name for it.
const PAGES: Record<string, FaqPage> = {
  'passwords.where': 'database',
  'passwords.stolen': 'database',
  'passwords.plain': 'architecture',
  'data.kept': 'database',
  'data.sent': 'architecture',
}

type Questions = Record<string, { title: string; items: Record<string, { q: string; a: string }> }>
const CATALOGS: Record<Language, Same<typeof fr>> = { fr, en, de }

export function faqIn(language: Language): FaqSection[] {
  const sections: Questions = CATALOGS[language]
  return Object.keys(sections).map((section) => ({
    id: section,
    title: sections[section].title,
    items: Object.keys(sections[section].items).map((item) => ({
      id: `${section}.${item}`,
      question: sections[section].items[item].q,
      paragraphs: sections[section].items[item].a.split('\n\n'),
      page: PAGES[`${section}.${item}`],
    })),
  }))
}
