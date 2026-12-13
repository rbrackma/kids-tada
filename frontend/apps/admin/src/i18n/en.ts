import type { Same } from '@kids-tada/i18n'
import type { fr } from './fr'

export const en: Same<typeof fr> = {
  language: {
    title: 'Language',
    help: "The language of the kiosk and Admin, for the whole household. Tasks, homework and names stay as they are. The kiosk picks it up within a minute.",
    save: 'Save',
    saving: 'Saving…',
    saved: 'Saved.',
    failed: "That didn't work — try again.",
    partial: "For now only the kiosk's top bar and its ⚙️ Connections are translated; the rest follows.",
  },
}
