import { makeTranslate, useTranslator, type Key as KeyOf, type Language } from '@kids-tada/i18n'
import { de } from './de'
import { en } from './en'
import { fr } from './fr'
import { nl } from './nl'

const CATALOGS: Record<Language, typeof fr> = { fr, en, de, nl }

/** The name of a text, for a table that holds them. */
export type Key = KeyOf<typeof fr>

/** `const t = useT()` then `t('topbar.refresh')`, in the household language. */
export function useT() {
  return useTranslator(CATALOGS)
}

/** For the one place above the LanguageContext provider: App itself, which owns the language. */
export function translatorFor(language: Language) {
  return makeTranslate(CATALOGS[language], language)
}
