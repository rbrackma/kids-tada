import { useTranslator, type Language } from '@kids-tada/i18n'
import { de } from './de'
import { en } from './en'
import { fr } from './fr'

const CATALOGS: Record<Language, typeof fr> = { fr, en, de }

/** `const t = useT()` then `t('language.title')`, in the household language. */
export function useT() {
  return useTranslator(CATALOGS)
}
