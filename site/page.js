// The page is written in English; French, German and Dutch replace the texts, key by key.
const TEXTS = {
  fr: {
    joinPowered: 'Propulsé par GitHub.', joinText: 'Le projet te plaît ? Mets-lui une étoile et rejoins la communauté des parents (et partenaires) désespérés qui vivent avec l’évitement des demandes 😊',
    joinStar: 'Mettre une étoile', joinTalk: 'Rejoindre',
    navParents: 'Pour les parents', navNeeds: 'Ce qu’il faut', navGuides: 'Guides',
    title: '« Tu t’es brossé les dents ? » Maintenant, c’est le kiosque Kids-\u2060TaDa accroché au mur qui demande.',
    lead: 'Kids-TaDa est un écran à la maison où les enfants voient ce qu’il y a à faire et le cochent eux-mêmes. Ils gagnent des pièces, tu répètes moins.',
    tryScreen: 'Essayer la démo', install: 'L’installer chez soi', free: 'Gratuit et open source. Pas de compte chez nous, pas de publicité.',
    tabletNote: 'C’est le vrai écran, avec une famille inventée. Coche quelque chose.',
    dayTitle: 'Comment se passe un après-midi',
    day1: 'Tu écris la liste, une fois', day1Text: '« Après l’école : vider le cartable, nourrir le chat, piano. » Sur ton téléphone, pour les jours que tu choisis. Les listes de Google Tasks marchent aussi.',
    day2: 'Ton enfant coche', day2Text: 'Chaque tâche rapporte une pièce et un GIF joyeux que tu as approuvé avant. Les pièces achètent ce que tu décides : une glace, un film, se coucher plus tard.',
    day3: 'La liste finie rapporte', day3Text: 'Vingt minutes de plus sur la tablette, l’ordinateur ou Steam, données toutes seules si tu le veux.',
    parentsTitle: 'Tout le reste se passe sur ton téléphone', parentsText: 'Admin est le côté des parents. Choisis une page, elle s’ouvre dans le téléphone. C’est une démo : rien de ce que tu changes n’est gardé.',
    pToday: 'Aujourd’hui', pTodayText: 'Ce qui attend ta décision, et où en est chaque enfant.', pLists: 'Listes', pListsText: 'Les tâches, les jours, l’ordre.',
    pScreens: 'Écrans', pScreensText: 'Les limites pour Family Link, Family Safety et Steam.', pStats: 'Stats', pStatsText: 'Tâches, pièces et temps de jeu au fil des semaines.',
    pSchool: 'École', pSchoolText: 'Devoirs et notes, depuis Pronote ou Schulmanager.', pScans: 'Scans', pScansText: 'Les fiches de l’école, rangées par enfant et par matière.',
    openAdmin: 'Ouvrir Admin en grand',
    homeTitle: 'Il vit chez toi', home1: 'Ton propre serveur.', home1Text: 'Les tâches, les pièces et les notes restent sur ton NAS. Il n’y a pas de cloud Kids-TaDa.',
    home2: 'Seulement ce que tu actives.', home2Text: 'École, Steam, Family Link, scanner, OneDrive : chaque connexion est facultative, et éteinte tant que tu n’en veux pas.',
    home3: 'Ouvert à la lecture.', home3Text: 'Tout le code est sur GitHub, sous licence AGPL. Change-le, et renvoie ce qui plairait à d’autres.',
    navModules: 'Modules', modTitle: 'Construit en modules', modText: 'Chaque module est un conteneur Docker sur ton serveur, avec un seul travail. Le module principal garde les tâches et les pièces, et demande aux autres ce qu’il lui faut. Si l’un s’arrête, le reste continue.',
    modAlways: 'Toujours là', m1: 'Module principal', m1Text: 'Tâches, pièces, récompenses', m2: 'Écran mural', m2Text: 'Ce que voient les enfants', m3: 'Admin', m3Text: 'Le côté des parents', m4: 'Mises à jour', m4Text: 'Installe seul les nouvelles versions',
    modMore: 'Ajoute ce que tu veux', m5: 'École', m6: 'Temps d’écran', m7: 'Scanner', m7Text: 'ScanSnap, avec le tri par enfant et par matière', m8: 'Fichiers', m8Text: 'Dossiers OneDrive, gardés en phase',
    modHow: 'La personne qui s’occupe du serveur ajoute un module : écrire son nom dans un fichier de réglages, lancer une commande, puis se connecter au service dans Admin. Le scanner et OneDrive demandent quelques réglages de plus.', modGuide: 'Comment ajouter un module',
    needsTitle: 'Ce qu’il faut', nServer: 'Un serveur', nServerText: 'Un NAS ou un petit ordinateur toujours allumé, avec Docker et un processeur Intel ou AMD. Par exemple un NAS Synology.',
    nMemory: 'Mémoire', nMemoryText: '4 Go dans le serveur. Kids-TaDa en prend de 0,2 à 0,6 Go.', nDisk: 'Place sur le disque', nDiskText: '2 Go libres, ou 5 Go avec tous les modules. Une estimation, avec de la marge.',
    nScreen: 'Un écran', nScreenText: 'Une tablette de 10 à 14 pouces, accrochée en vertical : Android avec Chrome 84 ou plus récent, ou un iPad avec iOS 14.5 ou plus récent.',
    installTitle: 'L’installer', installText: 'Sur ton serveur, avec Docker. Pas besoin de compte Google ni de configuration pour commencer ; l’écran te guide ensuite.',
    upTitle: 'Ensuite, il se met à jour tout seul', up1: 'Les nouvelles versions arrivent seules.', up1Text: 'Watchtower, un petit assistant installé avec Kids-TaDa, regarde sur GitHub toutes les cinq minutes. Il prend la nouvelle version et ne redémarre que ce qui a changé.',
    up2: 'Parfois, une touche.', up2Text: 'Si une version a besoin d’un nouveau champ dans la base de données, l’écran du salon le dit. Une touche l’ajoute, et rien n’est effacé.',
    up3: 'C’est rare.', up3Text: 'Chez nous, environ 10 des 100 premières mises à jour ont demandé cette touche. Les autres sont passées inaperçues.',
    upHow: 'Pour en profiter, démarre une fois avec les versions toutes prêtes. Il n’y a rien d’autre à régler :',
    upSoon: 'Bientôt : les versions toutes prêtes ne sont pas encore publiques. D’ici là, installe avec les trois lignes du haut, et mets à jour avec celles-ci :', upGuide: 'Comment marchent les mises à jour',
    installGuide: 'Lire le guide pas à pas', guidesTitle: 'Guides', guidesNote: 'En anglais, sur GitHub.', footer: 'Fait par une famille pour son propre mur.', contribute: 'Contribuer',
  },
  de: {
    joinPowered: 'Läuft mit GitHub.', joinText: 'Gefällt dir das Projekt? Gib ihm einen Stern und komm in die Gemeinschaft verzweifelter Eltern (und Partner), die mit Anforderungsvermeidung leben 😊',
    joinStar: 'Stern geben', joinTalk: 'Mitreden',
    navParents: 'Für Eltern', navNeeds: 'Was du brauchst', navGuides: 'Anleitungen',
    title: '„Hast du Zähne geputzt?“ Jetzt fragt der Kids-\u2060TaDa Kiosk an der Wand.',
    lead: 'Kids-TaDa ist ein Bildschirm bei euch zu Hause. Kinder sehen dort, was zu tun ist, und haken es selbst ab. Sie verdienen Münzen, du wiederholst dich seltener.',
    tryScreen: 'Demo ausprobieren', install: 'Zu Hause installieren', free: 'Kostenlos und Open Source. Kein Konto bei uns, keine Werbung.',
    tabletNote: 'Das ist der echte Bildschirm, mit einer erfundenen Familie. Hak etwas ab.',
    dayTitle: 'So läuft ein Nachmittag',
    day1: 'Du schreibst die Liste, einmal', day1Text: '„Nach der Schule: Ranzen ausräumen, Katze füttern, Klavier.“ Auf deinem Handy, für die Tage, die du wählst. Listen aus Google Tasks gehen auch.',
    day2: 'Dein Kind hakt ab', day2Text: 'Jede Aufgabe bringt eine Münze und ein fröhliches GIF, das du vorher erlaubt hast. Was die Münzen kaufen, entscheidest du: ein Eis, ein Film, später ins Bett.',
    day3: 'Die fertige Liste zahlt sich aus', day3Text: 'Zwanzig Minuten mehr am Tablet, am PC oder bei Steam, auf Wunsch ganz von selbst.',
    parentsTitle: 'Alles andere passiert auf deinem Handy', parentsText: 'Admin ist die Seite der Eltern. Wähl eine Seite, sie öffnet sich im Handy. Es ist eine Demo: Was du änderst, wird nicht gespeichert.',
    pToday: 'Heute', pTodayText: 'Was auf deine Entscheidung wartet und wie weit jedes Kind ist.', pLists: 'Listen', pListsText: 'Die Aufgaben, die Tage, die Reihenfolge.',
    pScreens: 'Bildschirme', pScreensText: 'Limits für Family Link, Family Safety und Steam.', pStats: 'Statistik', pStatsText: 'Aufgaben, Münzen und Spielzeit über die Wochen.',
    pSchool: 'Schule', pSchoolText: 'Hausaufgaben und Noten aus Pronote oder Schulmanager.', pScans: 'Scans', pScansText: 'Arbeitsblätter, sortiert nach Kind und Fach.',
    openAdmin: 'Admin in groß öffnen',
    homeTitle: 'Es wohnt bei dir', home1: 'Dein eigener Server.', home1Text: 'Aufgaben, Münzen und Noten bleiben auf deinem NAS. Eine Kids-TaDa-Cloud gibt es nicht.',
    home2: 'Nur, was du einschaltest.', home2Text: 'Schule, Steam, Family Link, Scanner, OneDrive: Jede Verbindung ist freiwillig und aus, bis du sie willst.',
    home3: 'Offen zum Lesen.', home3Text: 'Der ganze Code steht auf GitHub, unter der AGPL-Lizenz. Ändere ihn und schick zurück, was anderen gefallen würde.',
    navModules: 'Module', modTitle: 'Aus Modulen gebaut', modText: 'Jedes Modul ist ein Docker-Container auf deinem Server, mit genau einer Aufgabe. Das Hauptmodul verwaltet Aufgaben und Münzen und fragt die anderen nach dem, was es braucht. Fällt eines aus, läuft der Rest weiter.',
    modAlways: 'Immer dabei', m1: 'Hauptmodul', m1Text: 'Aufgaben, Münzen, Belohnungen', m2: 'Wandbildschirm', m2Text: 'Was die Kinder sehen', m3: 'Admin', m3Text: 'Die Seite der Eltern', m4: 'Updates', m4Text: 'Installiert neue Versionen von selbst',
    modMore: 'Nimm dazu, was du willst', m5: 'Schule', m6: 'Bildschirmzeit', m7: 'Scanner', m7Text: 'ScanSnap, sortiert nach Kind und Fach', m8: 'Dateien', m8Text: 'OneDrive-Ordner, immer abgeglichen',
    modHow: 'Wer sich um den Server kümmert, fügt ein Modul hinzu: den Namen in eine Einstellungsdatei schreiben, einen Befehl starten, dann in Admin beim Dienst anmelden. Scanner und OneDrive brauchen ein paar Einstellungen mehr.', modGuide: 'So fügst du ein Modul hinzu',
    needsTitle: 'Was du brauchst', nServer: 'Einen Server', nServerText: 'Ein NAS oder einen kleinen Computer, immer an, mit Docker und einem Prozessor von Intel oder AMD. Zum Beispiel ein NAS von Synology.',
    nMemory: 'Arbeitsspeicher', nMemoryText: '4 GB im Server. Kids-TaDa braucht davon 0,2 bis 0,6 GB.', nDisk: 'Speicherplatz', nDiskText: '2 GB frei oder 5 GB mit allen Modulen. Eine Schätzung mit Reserve.',
    nScreen: 'Einen Bildschirm', nScreenText: 'Ein Tablet mit 10 bis 14 Zoll, hochkant aufgehängt: Android mit Chrome 84 oder neuer, oder ein iPad mit iOS 14.5 oder neuer.',
    installTitle: 'Installieren', installText: 'Auf deinem Server, mit Docker. Zum Start brauchst du kein Google-Konto und keine Konfiguration; danach führt dich der Bildschirm.',
    upTitle: 'Danach hält es sich selbst aktuell', up1: 'Neue Versionen kommen von allein.', up1Text: 'Watchtower, ein kleiner Helfer, der mit Kids-TaDa installiert wird, schaut alle fünf Minuten auf GitHub nach. Er holt die neue Version und startet nur neu, was sich geändert hat.',
    up2: 'Manchmal ein Tipp.', up2Text: 'Braucht eine Version ein neues Feld in der Datenbank, sagt es der Bildschirm im Wohnzimmer. Ein Tipp fügt es hinzu, gelöscht wird nichts.',
    up3: 'Das ist selten.', up3Text: 'Bei uns brauchten etwa 10 der ersten 100 Updates diesen Tipp. Die anderen liefen unbemerkt durch.',
    upHow: 'Dafür startest du einmal mit den fertigen Versionen. Mehr ist nicht einzustellen:',
    upSoon: 'Kommt bald: Die fertigen Versionen sind noch nicht öffentlich. Bis dahin installierst du mit den drei Zeilen oben und aktualisierst mit diesen:', upGuide: 'So funktionieren die Updates',
    installGuide: 'Die Anleitung Schritt für Schritt lesen', guidesTitle: 'Anleitungen', guidesNote: 'Auf Englisch, auf GitHub.', footer: 'Von einer Familie für die eigene Wand gemacht.', contribute: 'Mitmachen',
  },
  // Dutch as it is written in Belgium. The two demos do not speak it yet: they open in English (see demoLanguage).
  nl: {
    joinPowered: 'Draait op GitHub.', joinText: 'Vind je het project leuk? Geef het een ster en kom bij de gemeenschap van wanhopige ouders (en partners) die leven met vraagvermijding 😊',
    joinStar: 'Geef een ster', joinTalk: 'Praat mee',
    navParents: 'Voor ouders', navNeeds: 'Wat je nodig hebt', navGuides: 'Handleidingen',
    title: '“Heb je je tanden gepoetst?” Nu is het de Kids-\u2060TaDa-kiosk aan de muur die het vraagt.',
    lead: 'Kids-TaDa is een scherm bij jullie thuis waarop kinderen zien wat er te doen is en het zelf afvinken. Zij verdienen munten, jij moet jezelf minder herhalen.',
    tryScreen: 'Probeer de demo', install: 'Thuis installeren', free: 'Gratis en open source. Geen account bij ons, geen reclame.',
    tabletNote: 'Dit is het echte scherm, met een verzonnen gezin en voorlopig in het Engels. Vink maar iets af.',
    dayTitle: 'Zo verloopt een namiddag',
    day1: 'Jij schrijft de lijst, één keer', day1Text: '“Na school: boekentas leegmaken, kat eten geven, piano.” Op je gsm, voor de dagen die jij kiest. Lijsten uit Google Tasks werken ook.',
    day2: 'Je kind vinkt af', day2Text: 'Elke taak levert een munt op en een vrolijke gif die jij eerst hebt goedgekeurd. Jij beslist wat de munten kopen: een ijsje, een film, later gaan slapen.',
    day3: 'Een volledige lijst loont', day3Text: 'Twintig minuten extra op de tablet, de pc of Steam, vanzelf toegekend als jij dat wilt.',
    parentsTitle: 'Al de rest gebeurt op je gsm', parentsText: 'Admin is de kant van de ouders. Kies een pagina en ze opent in de gsm. Het is een demo, voorlopig in het Engels: wat je verandert, wordt niet bewaard.',
    pToday: 'Vandaag', pTodayText: 'Wat op jouw beslissing wacht, en hoe ver elk kind staat.', pLists: 'Lijsten', pListsText: 'De taken, de dagen, de volgorde.',
    pScreens: 'Schermen', pScreensText: 'Limieten voor Family Link, Family Safety en Steam.', pStats: 'Statistieken', pStatsText: 'Taken, munten en speeltijd over de weken heen.',
    pSchool: 'School', pSchoolText: 'Huiswerk en punten uit Pronote of Schulmanager.', pScans: 'Scans', pScansText: 'Werkblaadjes, gesorteerd per kind en per vak.',
    openAdmin: 'Admin op volledig scherm openen',
    homeTitle: 'Het woont bij jou thuis', home1: 'Je eigen server.', home1Text: 'Taken, munten en punten blijven op je NAS. Er is geen Kids-TaDa-cloud.',
    home2: 'Alleen wat jij aanzet.', home2Text: 'School, Steam, Family Link, scanner, OneDrive: elke koppeling is optioneel en staat uit tot jij ze wilt.',
    home3: 'Iedereen mag meelezen.', home3Text: 'Alle code staat op GitHub, onder de AGPL-licentie. Pas ze aan en stuur terug wat anderen ook leuk zouden vinden.',
    navModules: 'Modules', modTitle: 'Opgebouwd uit modules', modText: 'Elke module is een Docker-container op je server, met één taak. De hoofdmodule beheert de taken en de munten en vraagt de andere wat ze nodig heeft. Valt er een uit, dan werkt de rest verder.',
    modAlways: 'Altijd aanwezig', m1: 'Hoofdmodule', m1Text: 'Taken, munten, beloningen', m2: 'Scherm aan de muur', m2Text: 'Wat de kinderen zien', m3: 'Admin', m3Text: 'De kant van de ouders', m4: 'Updates', m4Text: 'Installeert nieuwe versies vanzelf',
    modMore: 'Voeg toe wat je wilt', m5: 'School', m6: 'Schermtijd', m7: 'Scanner', m7Text: 'ScanSnap, gesorteerd per kind en per vak', m8: 'Bestanden', m8Text: 'OneDrive-mappen, altijd gesynchroniseerd',
    modHow: 'Wie voor de server zorgt, voegt een module toe: de naam in een instellingenbestand zetten, één commando uitvoeren en dan in Admin aanmelden bij de dienst. De scanner en OneDrive vragen nog enkele extra instellingen.', modGuide: 'Een module toevoegen',
    needsTitle: 'Wat je nodig hebt', nServer: 'Een server', nServerText: 'Een NAS of kleine computer die altijd aanstaat, met Docker en een processor van Intel of AMD. Bijvoorbeeld een NAS van Synology.',
    nMemory: 'Geheugen', nMemoryText: '4 GB in de server. Kids-TaDa gebruikt daar 0,2 tot 0,6 GB van.', nDisk: 'Schijfruimte', nDiskText: '2 GB vrij, of 5 GB met alle modules. Een schatting, met wat marge.',
    nScreen: 'Een scherm', nScreenText: 'Een tablet van 10 tot 14 inch, verticaal opgehangen: Android met Chrome 84 of recenter, of een iPad met iOS 14.5 of recenter.',
    installTitle: 'Installeren', installText: 'Op je server, met Docker. Om te beginnen heb je geen Google-account en geen configuratie nodig; daarna wijst het scherm je de weg.',
    upTitle: 'Daarna blijft het vanzelf up-to-date', up1: 'Nieuwe versies komen vanzelf.', up1Text: 'Watchtower, een klein hulpprogramma dat samen met Kids-TaDa wordt geïnstalleerd, kijkt om de vijf minuten op GitHub. Het haalt de nieuwe versie op en herstart alleen wat veranderd is.',
    up2: 'Soms één tik.', up2Text: 'Heeft een versie een nieuw veld in de databank nodig, dan zegt het scherm aan de muur dat. Eén tik voegt het toe, en er wordt niets gewist.',
    up3: 'Dat is zeldzaam.', up3Text: 'Bij ons thuis vroegen ongeveer 10 van de eerste 100 updates om die tik. De andere gingen ongemerkt voorbij.',
    upHow: 'Om daarvan te profiteren, start je één keer met de kant-en-klare versies. Meer hoef je niet in te stellen:',
    upSoon: 'Binnenkort: de kant-en-klare versies zijn nog niet openbaar. Installeer tot dan met de drie regels hierboven, en werk bij met deze:', upGuide: 'Hoe automatische updates werken',
    installGuide: 'Lees de handleiding stap voor stap', guidesTitle: 'Handleidingen', guidesNote: 'In het Engels, op GitHub.', footer: 'Gemaakt door een gezin voor de eigen muur.', contribute: 'Meewerken',
  },
}
const GUIDES = [
  ['get-started', 'Get started'], ['deploy-on-synology-nas', 'Deploy on a Synology NAS'], ['setup-android-tablet', 'Set up an Android tablet'], ['setup-chromebook', 'Set up a Chromebook'],
  ['manage-tasks-from-your-phone', 'Manage tasks from your phone'], ['reward-a-finished-list', 'Reward a finished list'], ['add-an-extra-child', 'Add another child'], ['connect-giphy', 'Connect Giphy'], ['add-modules', 'Add or remove a module'],
  ['enable-familylink', 'Google Family Link'], ['enable-familysafety', 'Microsoft Family Safety'], ['enable-steam', 'Steam'], ['enable-homework', 'Pronote'],
  ['enable-schulmanager', 'Schulmanager'], ['enable-scanning', 'Scan school papers'], ['enable-storage', 'OneDrive folders'], ['offline-kiosk-export', 'Take the screen offline'],
]

const translated = [...document.querySelectorAll('[data-t]')]
const english = Object.fromEntries(translated.map(e => [e.dataset.t, e.textContent]))
const frames = [...document.querySelectorAll('iframe[data-src]')]
const pages = [...document.querySelectorAll('[data-page]')]
let page = 'today'

// The languages the kiosk and Admin speak; any other one opens them in English.
const demoLanguage = lang => ['fr', 'en', 'de'].includes(lang) ? lang : 'en'

function show(lang) {
  document.documentElement.lang = lang === 'nl' ? 'nl-BE' : lang
  for (const e of translated) e.textContent = TEXTS[lang]?.[e.dataset.t] ?? english[e.dataset.t]
  for (const b of document.querySelectorAll('[data-lang]')) b.setAttribute('aria-pressed', String(b.dataset.lang === lang))
  for (const a of document.querySelectorAll('a[data-demo]')) a.href = `${a.getAttribute('href').split('?')[0]}?lang=${demoLanguage(lang)}`
  for (const f of frames) f.src = `${f.dataset.src}?lang=${demoLanguage(lang)}${f.dataset.src === 'admin/' ? `#${page}` : ''}`
}

document.querySelector('#guide-list').append(...GUIDES.map(([file, name]) => {
  const a = Object.assign(document.createElement('a'), { href: `https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/${file}.md`, textContent: name })
  const li = document.createElement('li')
  li.append(a)
  return li
}))
for (const b of pages) {
  b.addEventListener('click', () => {
    page = b.dataset.page
    for (const other of pages) other.setAttribute('aria-pressed', String(other === b))
    frames.find(f => f.dataset.src === 'admin/').contentWindow.location.hash = page
  })
}
for (const b of document.querySelectorAll('[data-lang]')) b.addEventListener('click', () => show(b.dataset.lang))
const wanted = new URLSearchParams(location.search).get('lang') ?? navigator.language.slice(0, 2)
show(wanted in TEXTS ? wanted : 'en')
