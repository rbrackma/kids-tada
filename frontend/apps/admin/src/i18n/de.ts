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
  database: {
    title: 'Die Datenbank muss aktualisiert werden',
    why: {
      one: 'Eine neue Version (von Watchtower installiert) hat der Datenbank {count} Spalte hinzugefügt. Solange sie fehlt, schlägt alles fehl, was sie nutzt — auf dem Kiosk wie hier.',
      other: 'Eine neue Version (von Watchtower installiert) hat der Datenbank {count} Spalten hinzugefügt. Solange sie fehlen, schlägt alles fehl, was sie nutzt — auf dem Kiosk wie hier.',
    },
    safe: 'Ohne Risiko: Es werden nur Spalten hinzugefügt, nichts wird gelöscht oder geändert, und ein erneuter Lauf ändert nichts. Der Kiosk bietet dieselben Knöpfe.',
    applyOne: 'Hinzufügen',
    applyAll: { one: 'Datenbank aktualisieren', other: 'Alle hinzufügen ({count})' },
    working: 'Wird aktualisiert…',
    failed: 'Das Update ist fehlgeschlagen — sieh dir die Logs des Containers kids-tada-backend an.',
    manualTitle: 'Von Hand zu erledigen:',
    manualGuide: 'Anleitung (ADR-0025)',
  },
}
