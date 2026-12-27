// Interface translations for the kiosk and Admin (ADR-0051).
//
// Each app keeps its own catalogs: `fr.ts` is the reference, and `en.ts`, `de.ts` and `nl.ts` are typed
// `Same<typeof fr>`, so a key missing in one of them, or one French no longer has, is a
// TypeScript error — `tsc` fails, and so do `scripts/check.py frontend` and CI. Components only
// ever call `t('some.key', { name })`.
//
// One household language, chosen in Admin and read from GET /config. Household data (task
// titles, homework, names) is never translated.

import { createContext, useContext, useMemo } from 'react'

export { FAQ_URLS, faqIn } from './faq'
export type { FaqItem, FaqPage, FaqSection } from './faq'

export const LANGUAGES = ['fr', 'en', 'de', 'nl'] as const
export type Language = (typeof LANGUAGES)[number]
export const DEFAULT_LANGUAGE: Language = 'fr'

/** Each language's own name, the way a speaker of it would look for it in a list. */
export const LANGUAGE_NAMES: Record<Language, string> = { fr: 'Français', en: 'English', de: 'Deutsch', nl: 'Nederlands' }

/** BCP 47 locale for dates, times and numbers. The Dutch is the one spoken in Belgium. */
export const LOCALES: Record<Language, string> = { fr: 'fr-FR', en: 'en-GB', de: 'de-DE', nl: 'nl-BE' }

/** Anything else (missing, older cache, a value no longer offered) reads as the default. */
export function toLanguage(value: unknown): Language {
  return (LANGUAGES as readonly unknown[]).includes(value) ? (value as Language) : DEFAULT_LANGUAGE
}

/** A text that depends on a count: `{ one: '{count} module', other: '{count} modules' }`. */
export type Plural = { one: string; other: string }

export type Catalog = { [key: string]: string | Plural | Catalog }

/** The shape another language must have: the same keys as the reference, any wording. */
export type Same<T> = {
  [K in keyof T]: T[K] extends string ? string : T[K] extends Plural ? Plural : Same<T[K]>
}

/** Every key of a catalog, dotted: `'topbar.refresh'`. */
export type Key<T, P extends string = ''> = {
  [K in keyof T & string]: T[K] extends string | Plural ? `${P}${K}` : Key<T[K], `${P}${K}.`>
}[keyof T & string]

export type Params = Record<string, string | number>
export type Translate<C> = (key: Key<C>, params?: Params) => string

function isPlural(value: unknown): value is Plural {
  return typeof value === 'object' && value !== null && 'one' in value && 'other' in value
}

function interpolate(text: string, params?: Params): string {
  if (!params) return text
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => (name in params ? String(params[name]) : whole))
}

/** Plural category of `count`. Intl.PluralRules is missing before iOS 13, where calling it
 *  threw while rendering and left old iPads on a black screen: fall back to the rule shared
 *  by fr (0 and 1 are singular) and en/de/nl (only 1 is). */
function pluralSelector(language: Language): (count: number) => string {
  if (typeof Intl !== 'undefined' && typeof Intl.PluralRules === 'function') {
    const rules = new Intl.PluralRules(LOCALES[language])
    return (count) => rules.select(count)
  }
  return (count) => (count === 1 || (language === 'fr' && count === 0) ? 'one' : 'other')
}

export function makeTranslate<C>(catalog: C, language: Language): Translate<C> {
  const select = pluralSelector(language)
  return (key, params) => {
    let value: unknown = catalog
    for (const part of (key as string).split('.')) {
      value = (value as Record<string, unknown> | undefined)?.[part]
    }
    if (isPlural(value)) {
      value = select(Number(params?.count ?? 0)) === 'one' ? value.one : value.other
    }
    // Can't happen once tsc passes; shows the key rather than nothing if it ever does.
    return typeof value === 'string' ? interpolate(value, params) : (key as string)
  }
}

/** The household language, provided once at the top of each app from GET /config. */
export const LanguageContext = createContext<Language>(DEFAULT_LANGUAGE)

export function useLanguage(): Language {
  return useContext(LanguageContext)
}

/** Binds an app's catalogs to the household language: `const t = useTranslator(CATALOGS)`. */
export function useTranslator<C>(catalogs: Record<Language, C>): Translate<C> {
  const language = useLanguage()
  return useMemo(() => makeTranslate(catalogs[language], language), [catalogs, language])
}

/** Locale for `toLocaleTimeString`, `Intl.DateTimeFormat` and friends. */
export function useLocale(): string {
  return LOCALES[useLanguage()]
}
