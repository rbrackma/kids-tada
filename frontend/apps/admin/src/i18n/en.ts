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
  database: {
    title: 'The database needs updating',
    why: {
      one: 'A new version (installed by Watchtower) added {count} column to the database. Until it is added, whatever uses it fails — on the kiosk as here.',
      other: 'A new version (installed by Watchtower) added {count} columns to the database. Until they are added, whatever uses them fails — on the kiosk as here.',
    },
    safe: 'Safe: columns are only added, nothing is deleted or changed, and running it again does nothing more. The kiosk offers the same buttons.',
    applyOne: 'Add',
    applyAll: { one: 'Update the database', other: 'Add all ({count})' },
    working: 'Updating…',
    failed: "The update failed — look at the kids-tada-backend container's logs.",
    manualTitle: 'Needs doing by hand:',
    manualGuide: 'How to (ADR-0025)',
  },
}
