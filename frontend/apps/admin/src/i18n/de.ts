import type { Same } from '@kids-tada/i18n'
import type { fr } from './fr'

export const de: Same<typeof fr> = {
  language: {
    title: 'Sprache',
    help: 'Die Sprache des Kiosks und von Admin, für den ganzen Haushalt. Aufgaben, Hausaufgaben und Namen bleiben unverändert. Der Kiosk übernimmt sie innerhalb einer Minute.',
    save: 'Speichern',
    saving: 'Wird gespeichert…',
    saved: 'Gespeichert.',
    failed: 'Das hat nicht geklappt — bitte erneut versuchen.',
    partial: 'Bisher sind nur die obere Leiste des Kiosks und seine ⚙️ Verbindungen übersetzt; der Rest folgt.',
  },
}
