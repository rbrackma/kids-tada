import type { Same } from '../index'
import type fr from './fr'

const de: Same<typeof fr> = {
  start: {
    title: '👋 Bevor du anfängst',
    items: {
      what: {
        q: 'Was ist Kids-TaDa, und für wen ist es?',
        a: 'Ein Bildschirm an der Wand zeigt den Kindern, was zu tun ist. Sie haken es selbst ab und verdienen Münzen. Die Eltern bereiten alles auf dem Handy vor, in Admin.\n\nGemacht hat es eine Familie, die es leid war, sich zu wiederholen. Es kann helfen, wenn jede Bitte zur Diskussion wird, denn der Bildschirm fragt, nicht du. Es ist keine Behandlung und ersetzt keinen ärztlichen oder therapeutischen Rat.',
      },
      try: {
        q: 'Kann ich es ausprobieren, ohne etwas zu installieren?',
        a: 'Ja. Die Demo auf kidstada.fr zeigt den Bildschirm der Kinder und Admin, mit einer erfundenen Familie. Tippe alles an: Nichts, was du änderst, bleibt gespeichert.',
      },
      tablet: {
        q: 'Welches Tablet brauche ich?',
        a: 'Ein Tablet mit 10 bis 14 Zoll, hochkant aufgehängt: Android mit Chrome 84 oder neuer, oder ein iPad mit iOS 14.5 oder neuer. Ein Chromebook oder PC geht auch: Er muss nur eine Webseite öffnen.\n\nEin Handy ist für den Bildschirm der Kinder zu schmal. Für Admin ist es genau richtig.',
      },
      server: {
        q: 'Funktioniert es ohne NAS?',
        a: 'Ja, aber zu Hause muss etwas immer eingeschaltet sein: ein NAS oder ein kleiner Computer, mit Docker und einem Intel- oder AMD-Prozessor. 4 GB Arbeitsspeicher sind empfohlen.\n\nEin Raspberry Pi kann der Bildschirm sein, aber nicht der Server. Täglich läuft bisher nur ein Synology-NAS; andere Computer sollten gehen, sind aber weniger erprobt.',
      },
      hard: {
        q: 'Ist die Installation schwierig?',
        a: 'Du brauchst jemanden, der keine Angst hat, ein paar Befehle auf dem NAS oder Computer einzutippen. Danach führt dich der Bildschirm, und alles andere geht mit dem Finger in Admin.',
      },
      google: {
        q: 'Brauche ich ein Google-Konto?',
        a: 'Nein. Listen legst du in Admin → Familie → Listen an. Google Tasks ist eine Möglichkeit, Aufgaben von überall zu verwalten.',
      },
      choose: {
        q: 'Muss ich Schule, Steam oder Google verbinden?',
        a: 'Nein. Aufgaben, Münzen und Belohnungen funktionieren allein. Den Rest fügst du nur hinzu, wenn du willst: Schule (Pronote, Schulmanager), Bildschirmzeit (Steam, Google Family Link, Microsoft Family Safety), Scanner, OneDrive.',
      },
      language: {
        q: 'Welche Sprachen spricht es?',
        a: 'Deutsch, Englisch, Französisch und Niederländisch. Du wählst eine für den Haushalt in Admin → System → Sprache. Was du selbst schreibst, etwa die Aufgaben, bleibt, wie es ist. Die Anleitungen auf GitHub sind auf Englisch.',
      },
      cost: {
        q: 'Was kostet es?',
        a: 'Kids-TaDa selbst: nichts, und ohne Werbung. Es ist ein freies Projekt: Du kannst es nutzen, kopieren und verbessern.\n\nDu brauchst aber das NAS oder den Computer, und ein Tablet. Das 14-Zoll-Android-Tablet bei uns hat etwa 250 € gekostet.',
      },
      ask: {
        q: 'Ich finde meine Antwort nicht. Wo kann ich fragen?',
        a: 'In den Diskussionen des Projekts auf GitHub, auf Deutsch, Englisch, Französisch oder Niederländisch. Zum Schreiben brauchst du ein kostenloses GitHub-Konto. Dort ist alles öffentlich: Nenne keine Namen, Fotos oder Schulen von Kindern.',
      },
    },
  },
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
      switchedOff: {
        q: 'Ich habe ein Modul ausgeschaltet. Ist sein Passwort noch da?',
        a: 'Ja, verschlüsselt, bis du entscheidest. „Heute“ fragt, ob du es behalten oder löschen willst, und das ⚙️ des Kiosks erinnert daran. Gelöscht kann es niemand mehr lesen.\n\nSchon gelesene Hausaufgaben oder Bildschirmzeiten bleiben auf dem NAS. Der Befehl zum Löschen steht auf der Karte des Moduls unter System → Module.',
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
        a: 'Ja, wenn es im WLAN ist und die Adresse kennt, außer du legst einen Code fest: Admin → System → Sicherheit → „Admin-Code“. Jedes Gerät fragt einmal danach, der Bildschirm der Kinder nie.\n\nOhne Code kann dort jeder Einstellungen ändern oder Münzen vergeben, aber nicht deine Passwörter lesen.',
      },
      forgotten: {
        q: 'Ich habe den Admin-Code vergessen.',
        a: 'Schalte ihn auf dem NAS aus, per SSH, mit einem Administratorkonto:\n\nsudo docker exec kids-tada-backend python -m app.admin_code_off\n\nAdmin öffnet dann ohne Code, und du kannst einen neuen wählen. Sonst ändert sich nichts.',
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
        a: 'Abgehakte Aufgaben, Münzen, Belohnungen und Bildschirmzeit, mit den genutzten Apps und Spielen (Bildschirm → Bildschirm-Statistik, dort kannst du alles löschen). Mit der Schule: Hausaufgaben, Stundenplan und Noten. Mit Scanner und OneDrive: die Namen der Dateien. Die Seite „Datenbank“ zeigt alles, Tabelle für Tabelle.',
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
  updates: {
    title: '🔄 Updates',
    items: {
      how: {
        q: 'Wie kommen Updates an?',
        a: 'Von selbst, wenn du die fertigen Images benutzt:\n\n1. Eine Verbesserung ist auf GitHub fertig, wo das Projekt lebt.\n2. GitHub baut die neuen Images und veröffentlicht eine nummerierte Version (zum Beispiel v1.138.0).\n3. Auf deinem NAS schaut ein kleines Programm, Watchtower, alle 5 Minuten nach Neuem. Es lädt die geänderten Images herunter und startet ihre Container neu.\n\nInsgesamt dauert das einige Minuten. Während des Neustarts meldet der Bildschirm vielleicht, dass der Server nicht antwortet; danach lädt er sich selbst neu. Aufgaben, Münzen und Einstellungen bleiben: Sie werden getrennt aufbewahrt.',
      },
      new: {
        q: 'Was ist neu in einer Version?',
        a: 'Jede Version hat ihre Seite auf GitHub, mit der Liste der Änderungen. Vergleiche ihre Nummer mit deiner: In Admin steht sie unter dem Menü, neben „kids-tada-backend“ und „kids-tada-admin-ui“ (auf dem Handy: ☰).',
      },
      database: {
        q: 'Warum muss ich die Datenbank aktualisieren?',
        a: 'Eine neue Version braucht manchmal ein Feld mehr in der Datenbank, um etwas Neues aufzubewahren. Dann erscheint diese Meldung auf dem Bildschirm und oben in Admin:',
        after: 'Tippe auf den grünen Knopf: Es dauert ein paar Sekunden. Nichts wird gelöscht oder geändert, nur leere Felder kommen dazu. Bis dahin kann das, was sie braucht, einen Fehler zeigen; der Rest läuft.\n\nSteht in der Meldung, dass etwas von Hand zu tun ist, folge der Anleitung, die sie nennt.',
        picture: 'Beispiel der Meldung: Die Datenbank muss aktualisiert werden, mit einem grünen Knopf',
      },
      nothing: {
        q: 'Es kommt nichts Neues. Warum?',
        a: '• Es gibt keine neue Version: Sieh auf der Seite der Versionen nach.\n• GitHub konnte die Images nicht bauen: Die Seite der Builds zeigt dann ein rotes Kreuz.\n• Admin zeigt „Build von …“ statt einer Nummer: Kids-TaDa wurde auf dem NAS gebaut. Watchtower lässt es in Ruhe; zum Aktualisieren auf dem NAS „git pull“ und dann „scripts/build-from-source.sh“ ausführen.\n• Watchtower ist gestoppt oder hat keinen Zugang mehr zu den Images: Die Anleitung sagt, wie man nachsieht.\n\nEin neues Modul oder eine neue Einstellung kann auch ein „git pull“ auf dem NAS brauchen: Watchtower tauscht nur die Images aus.',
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
      pretend: {
        q: 'Mein Kind hakt Aufgaben ab, ohne sie zu machen.',
        a: 'Mach den Klick in Admin → Familie → Aufgaben rückgängig: Die Münze wird zurückgenommen.\n\nPassiert es oft, schalte in Admin → System → Kinder beim Namen des Kindes den „Strengen Modus“ ein: Nach dem Antippen einer Aufgabe heißt es warten und dann bestätigen.',
      },
      coins: {
        q: 'Wofür sind die Münzen?',
        a: 'Für das, was du entscheidest: ein Eis, ein Film, später ins Bett. Lege die Belohnungen und ihren Preis in Admin → Familie → Prämien an und tippe dort auf „Einlösen“, wenn eine genommen wird.',
      },
      time: {
        q: 'Kann eine fertige Liste Bildschirmzeit geben?',
        a: 'Ja: Wähle die Liste und die Minuten in Admin → Familie → Bildschirm. Mit Steam, Google Family Link oder Microsoft Family Safety kann die Zeit von selbst dazukommen. Ohne sie gibst du sie von Hand.',
      },
      offline: {
        q: 'Funktioniert es ohne Internet?',
        a: 'Der Bildschirm, in Admin angelegte Listen und Münzen ja, solange das WLAN zu Hause läuft. Schule, neue GIFs und Bildschirmzeit warten, bis das Internet zurück ist.',
      },
      own: {
        q: 'Kann mein Kind einen eigenen Bildschirm haben?',
        a: 'Ja: Jedes Kind hat eine Adresse, die nur dieses Kind zeigt, zum Beispiel auf seinem Tablet. Sie steht in Admin unter System → Kinder, beim Namen des Kindes, mit QR-Code.\n\nDas ist kein Schloss: Wer die Adresse eines anderen Kindes eintippt, sieht dessen Bildschirm.',
      },
      orange: {
        q: 'Warum ist ⚙️ auf dem Bildschirm orange?',
        a: 'Eine Verbindung funktioniert nicht mehr: Google, Steam, Family Link … Tippe auf ⚙️: jede Karte sagt Schritt für Schritt, was zu tun ist.',
      },
      power: {
        q: 'Und nach einem Stromausfall?',
        a: 'Nichts zu tun. Kids-TaDa startet mit dem NAS neu, und der Bildschirm verbindet sich von selbst.',
      },
    },
  },
}

export default de
