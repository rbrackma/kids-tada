// The questions and answers in the household's language, ready to list (ADR-0074).

import type { Language, Same } from '../index'
import de from './de'
import en from './en'
import fr from './fr'
import nl from './nl'

export type FaqPage = 'database' | 'architecture'
export type FaqLink = 'demo' | 'install' | 'screens' | 'discussions' | 'releases' | 'workflow' | 'runs' | 'guide'
// `picture`: what it shows, in words. The file is each app's own: public/faq/<id>-<language>.png.
export type FaqItem = {
  id: string; question: string; paragraphs: string[]; page?: FaqPage
  links: FaqLink[]; picture?: { file: string; text: string }; after: string[]
}
export type FaqSection = { id: string; title: string; items: FaqItem[] }

// The page that shows more, where one does. Each app has its own address and name for it.
const PAGES: Record<string, FaqPage> = {
  'passwords.where': 'database',
  'passwords.stolen': 'database',
  'passwords.plain': 'architecture',
  'data.kept': 'database',
  'data.sent': 'architecture',
}

// The demo and pages on GitHub. Admin links to them; the kiosk, which never leaves home (ADR-0049), shows QR codes.
const REPO = 'https://github.com/rbrackma/kids-tada'
const IMAGES = 'wf-2-build-and-publish.yml'
export const FAQ_URLS: Record<FaqLink, string> = {
  demo: 'https://kidstada.fr/',
  install: `${REPO}/blob/main/docs/how-to/get-started.md`,
  screens: `${REPO}/blob/main/hardware/README.md`,
  discussions: `${REPO}/discussions`,
  releases: `${REPO}/releases`,
  workflow: `${REPO}/blob/main/.github/workflows/${IMAGES}`,
  runs: `${REPO}/actions/workflows/${IMAGES}`,
  guide: `${REPO}/blob/main/docs/how-to/deploy-on-synology-nas.md#6-automatic-updates-watchtower`,
}
const LINKS: Record<string, FaqLink[]> = {
  'start.try': ['demo'],
  'start.tablet': ['screens'],
  'start.server': ['screens'],
  'start.hard': ['install'],
  'start.ask': ['discussions'],
  'updates.how': ['workflow', 'runs'],
  'updates.new': ['releases'],
  'updates.nothing': ['releases', 'workflow', 'runs', 'guide'],
}

type Questions = Record<string, { title: string; items: Record<string, { q: string; a: string; after?: string; picture?: string }> }>
const CATALOGS: Record<Language, Same<typeof fr>> = { fr, en, de, nl }

export function faqIn(language: Language): FaqSection[] {
  const sections: Questions = CATALOGS[language]
  return Object.keys(sections).map((section) => ({
    id: section,
    title: sections[section].title,
    items: Object.keys(sections[section].items).map((item) => {
      const id = `${section}.${item}`
      const { q, a, after, picture } = sections[section].items[item]
      return {
        id, question: q, paragraphs: a.split('\n\n'), page: PAGES[id], links: LINKS[id] ?? [],
        picture: picture ? { file: `faq/${id}-${language}.png`, text: picture } : undefined,
        after: after ? after.split('\n\n') : [],
      }
    }),
  }))
}
