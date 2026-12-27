import { useTranslator, type Language, type Translate } from '@kids-tada/i18n'
import { de } from './de'
import { en } from './en'
import { fr } from './fr'
import { nl } from './nl'

const CATALOGS: Record<Language, typeof fr> = { fr, en, de, nl }

/** The translate function, for helpers outside a component: `function label(x, t: T)`. */
export type T = Translate<typeof fr>

/** `const t = useT()` then `t('language.title')`, in the household language. */
export function useT() {
  return useTranslator(CATALOGS)
}
