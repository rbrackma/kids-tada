import type { Same } from '../index'
import type fr from './fr'

const de: Same<typeof fr> = {
  passwords: {
    title: '🔒 Meine Passwörter',
    items: {
      where: {
        q: 'Wo liegen meine Passwörter?',
        a: 'Auf deinem NAS, bei dir zu Hause, und nirgendwo sonst. Der Giphy-Schlüssel und die Schul-Zugänge sind verschlüsselt, wie die Anmeldungen bei Google, Steam und Microsoft. Du gibst sie einmal in Admin ein; Kids-TaDa probiert sie aus und behält sie dann.',
      },
      stolen: {
        q: 'Und wenn jemand die Datenbank-Datei stiehlt?',
        a: 'Deine Passwörter bleiben unlesbar. Der Schlüssel dazu liegt in einem anderen Ordner („secrets“) und nicht in einer Kopie der Datenbank.\n\nDer Rest ist lesbar: Aufgaben, Münzen, Hausaufgaben, Noten. Bewahre Sicherungen also sicher auf, und den Schlüssel getrennt von der Datenbank.',
      },
      nas: {
        q: 'Und wenn jemand das ganze NAS stiehlt?',
        a: 'Dann lässt sich alles lesen: Kids-TaDa startet nach einem Stromausfall von selbst, also muss der Schlüssel auf dem NAS liegen.\n\nEin verschlüsseltes Volume schützt, wenn nur die Festplatten gestohlen werden. Bei Synology wählst du das beim Anlegen des Volumes. Gegen den Diebstahl des ganzen NAS muss der Schlüssel des Volumes zusätzlich auf einem zweiten NAS liegen.',
      },
      plain: {
        q: 'Was ist nicht verschlüsselt?',
        a: 'Die Anmeldung bei OneDrive: Das Programm dafür kann keine verschlüsselte Datei lesen. Sie öffnet das OneDrive des Kindes, sonst nichts.\n\nUnd alles, was kein Passwort ist: Aufgaben, Münzen, Hausaufgaben, Noten. Die Anmeldungen bei Google, Family Link, Steam und Family Safety sind verschlüsselt.',
      },
      see: {
        q: 'Kann ich ein eingegebenes Passwort wieder ansehen?',
        a: 'Nicht in Admin: Keine Seite zeigt es, auch dir nicht. Wenn eine Verbindung scheitert, schau unter ihrem Formular bei „Es klappt nicht?“ nach.\n\nNotfalls kann der NAS-Administrator es dort nachlesen, mit einem Befehl, der an derselben Stelle steht. Aus Sicherheitsgründen ist das der einzige Weg.',
      },
      leaked: {
        q: 'Ich glaube, jemand kennt eins meiner Passwörter. Was tun?',
        a: 'Ändere es zuerst beim Dienst (Schule, Giphy, Google …), dann in Admin. Das alte nützt dann niemandem mehr.',
      },
    },
  },
  network: {
    title: '📶 Das Heimnetz',
    items: {
      http: {
        q: 'Ist im WLAN geschützt, was ich eintippe?',
        a: 'Nicht ganz. Zwischen deinem Handy und dem NAS spricht Kids-TaDa „http“, ohne Verschlüsselung. Wer schon in deinem WLAN ist und die richtigen Werkzeuge hat, könnte ein Passwort beim Eintippen sehen. Danach geht es nie wieder diesen Weg.\n\nZur Schule oder zu Giphy ist alles verschlüsselt. Dieses Risiko musst du hinnehmen, oder du beseitigst es mit einem Tunnel (nächste Frage).',
      },
      tunnel: {
        q: 'Wie schütze ich meine Eingaben besser?',
        a: '• Ein gutes WLAN-Passwort, und das Gastnetz für Besuch.\n• Ein verschlüsselter Tunnel wie Tailscale, auf dem NAS und deinem Handy. Du öffnest Admin dann über die Tailscale-Adresse des NAS, und alles unterwegs ist verschlüsselt.\n• Öffne die Ports von Kids-TaDa nie zum Internet.',
      },
      child: {
        q: 'Kann mein Kind Admin öffnen?',
        a: 'Ja, wenn es im WLAN ist und die Adresse kennt: Admin hat noch kein Passwort. Deine Passwörter kann dort niemand lesen, aber Einstellungen ändern oder Münzen vergeben schon.',
      },
      internet: {
        q: 'Ist es aus dem Internet erreichbar?',
        a: 'Nein, solange du am Router keinen Port öffnest. Kids-TaDa ist für zu Hause gemacht. Für unterwegs nimm einen Tunnel wie Tailscale.',
      },
    },
  },
  data: {
    title: '👨‍👩‍👧 Die Daten der Familie',
    items: {
      kept: {
        q: 'Was speichert Kids-TaDa über meine Kinder?',
        a: 'Abgehakte Aufgaben, Münzen, Belohnungen und Bildschirmzeit. Mit der Schule: Hausaufgaben, Stundenplan und Noten. Mit Scanner und OneDrive: die Namen der Dateien. Die Seite „Datenbank“ zeigt alles, Tabelle für Tabelle.',
      },
      sent: {
        q: 'Wird etwas irgendwohin gesendet?',
        a: 'Nur an die Dienste, die du verbindest, und nur das Nötige: eine erledigte Hausaufgabe an Pronote, Suchwörter an Giphy. Keine Werbung, keine gesendeten Statistiken.',
      },
      backup: {
        q: 'Wie mache ich eine Sicherung?',
        a: 'Kopiere die Docker-Volumes „kids-tada-…-data“ des NAS, und den Ordner „secrets“ an einen anderen Ort. Ohne den Schlüssel kommt alles zurück außer den Passwörtern; die gibst du in Admin neu ein.',
      },
    },
  },
  daily: {
    title: '🏠 Im Alltag',
    items: {
      mistake: {
        q: 'Ein Kind hat eine Aufgabe versehentlich abgehakt.',
        a: 'Admin → Familie → Aufgaben: mach den Klick rückgängig. Die Münze wird zurückgenommen, und die Aufgabe erscheint wieder.',
      },
      google: {
        q: 'Brauche ich ein Google-Konto?',
        a: 'Nein. Listen legst du in Admin → Familie → Listen an. Google Tasks ist eine Möglichkeit, Aufgaben von überall zu verwalten.',
      },
      offline: {
        q: 'Funktioniert es ohne Internet?',
        a: 'Der Bildschirm, in Admin angelegte Listen und Münzen ja, solange das WLAN zu Hause läuft. Schule, neue GIFs und Bildschirmzeit warten, bis das Internet zurück ist.',
      },
      orange: {
        q: 'Warum ist ⚙️ auf dem Bildschirm orange?',
        a: 'Eine Verbindung funktioniert nicht mehr: Google, Steam, Family Link … Tippe auf ⚙️: jede Karte sagt Schritt für Schritt, was zu tun ist.',
      },
      power: {
        q: 'Und nach einem Stromausfall?',
        a: 'Nichts zu tun. Kids-TaDa startet mit dem NAS neu, und der Bildschirm verbindet sich von selbst.',
      },
      cost: {
        q: 'Was kostet es?',
        a: 'Nichts. Kids-TaDa ist ein freies Projekt: Du kannst es nutzen, kopieren und verbessern.',
      },
    },
  },
}

export default de
