import type { Same } from '../index'
import type fr from './fr'

const nl: Same<typeof fr> = {
  start: {
    title: '👋 Voor je begint',
    items: {
      what: {
        q: 'Wat is Kids-TaDa, en voor wie is het?',
        a: 'Een scherm aan de muur toont de kinderen wat er te doen is. Ze vinken het zelf af en verdienen munten. De ouders bereiden alles voor op hun gsm, in Admin.\n\nHet is gemaakt door een gezin dat het moe was om alles te herhalen. Het kan helpen als elke vraag op een discussie uitdraait, want het scherm vraagt het, niet jij. Het is geen behandeling en vervangt geen advies van een arts of therapeut.',
      },
      try: {
        q: 'Kan ik het proberen zonder iets te installeren?',
        a: 'Ja. De demo op kidstada.fr toont het scherm van de kinderen en Admin, met een verzonnen gezin. Kom overal aan: niets van wat je verandert, wordt bewaard.',
      },
      tablet: {
        q: 'Welke tablet heb ik nodig?',
        a: 'Een tablet van 10 tot 14 inch, verticaal opgehangen: Android met Chrome 84 of recenter, of een iPad met iOS 14.5 of recenter. Een Chromebook of een pc werkt ook: het toestel moet alleen een webpagina kunnen openen.\n\nEen gsm is te smal voor het scherm van de kinderen. Voor Admin is hij perfect.',
      },
      server: {
        q: 'Werkt het zonder NAS?',
        a: 'Ja, maar er moet thuis iets altijd aanstaan: een NAS of een kleine computer, met Docker en een processor van Intel of AMD. 4 GB geheugen is aanbevolen.\n\nEen Raspberry Pi kan het scherm zijn, maar niet de server. Alleen een Synology NAS is tot nu toe dagelijks in gebruik; andere computers zouden moeten werken, maar zijn minder getest.',
      },
      hard: {
        q: 'Is het moeilijk te installeren?',
        a: 'Je hebt iemand nodig die niet bang is om enkele commando’s te typen op de NAS of computer. Daarna begeleidt het scherm je, en al de rest doe je met een vinger in Admin.',
      },
      google: {
        q: 'Heb ik een Google-account nodig?',
        a: 'Nee. Lijsten kun je maken in Admin → Gezin → Lijsten. Google Tasks is een mogelijkheid, om de taken van overal te beheren.',
      },
      choose: {
        q: 'Moet ik de school, Steam of Google verbinden?',
        a: 'Nee. Taken, munten en beloningen werken op zichzelf. De rest voeg je alleen toe als je dat wilt: school (Pronote, Schulmanager), schermtijd (Steam, Google Family Link, Microsoft Family Safety), scanner, OneDrive.',
      },
      language: {
        q: 'Welke talen spreekt het?',
        a: 'Frans, Engels, Duits en Nederlands. Je kiest er een voor het hele gezin in Admin → Systeem → Taal. Wat je zelf typt, zoals de taken, blijft zoals je het schreef. De handleidingen op GitHub zijn in het Engels.',
      },
      cost: {
        q: 'Wat kost het?',
        a: 'Kids-TaDa zelf: niets, en er is geen reclame. Het is open source: je mag het gebruiken, kopiëren en verbeteren.\n\nWat je wel nodig hebt: de NAS of computer, en een tablet. De Android-tablet van 14 inch bij ons thuis kostte ongeveer 250 €.',
      },
      ask: {
        q: 'Ik vind mijn antwoord niet. Waar kan ik het vragen?',
        a: 'In de discussies van het project op GitHub, in het Nederlands, Engels, Frans of Duits. Om te schrijven heb je een gratis GitHub-account nodig. Alles daar is openbaar: laat de namen, foto’s en scholen van je kinderen weg.',
      },
    },
  },
  passwords: {
    title: '🔒 Mijn wachtwoorden',
    items: {
      where: {
        q: 'Waar worden mijn wachtwoorden bewaard?',
        a: 'Op je NAS, bij jou thuis, en nergens anders. De Giphy-sleutel en de logins van de school zijn versleuteld, net als de aanmeldingen bij Google, Steam en Microsoft. Je typt ze één keer in Admin; Kids-TaDa probeert ze en bewaart ze dan.',
      },
      stolen: {
        q: 'Wat als iemand het bestand van de databank steelt?',
        a: 'Je wachtwoorden blijven onleesbaar. De sleutel die ze opent, staat in een andere map (“secrets”), en niet in een kopie van de databank.\n\nDe rest is wel te lezen: taken, munten, huiswerk, punten. Bewaar je back-ups dus veilig, en de sleutel ver van de databank.',
      },
      nas: {
        q: 'Wat als iemand de hele NAS steelt?',
        a: 'Dan is alles te lezen: Kids-TaDa start vanzelf na een stroompanne, dus de sleutel moet op de NAS staan.\n\nEen versleuteld volume beschermt je als alleen de schijven gestolen worden. Op Synology kies je dat als je het volume aanmaakt. Tegen diefstal van de hele NAS moet de sleutel van het volume ook nog op een tweede NAS staan.',
      },
      plain: {
        q: 'Wat is niet versleuteld?',
        a: 'De aanmelding bij OneDrive: het programma dat ze bewaart, kan geen versleuteld bestand lezen. Ze opent de OneDrive van het kind, niets anders.\n\nEn alles wat geen wachtwoord is: taken, munten, huiswerk, punten. De aanmeldingen bij Google, Family Link, Steam en Family Safety zijn versleuteld.',
      },
      see: {
        q: 'Kan ik een wachtwoord dat ik typte, terug zien?',
        a: 'Niet in Admin: geen enkele pagina toont het, ook niet aan jou. Lukt een verbinding niet, kijk dan bij “Werkt het niet?” onder het formulier.\n\nIn het uiterste geval kan de beheerder van de NAS het daar teruglezen, met een commando dat op dezelfde plaats staat. Voor de veiligheid is dat de enige manier.',
      },
      switchedOff: {
        q: 'Ik heb een module uitgezet. Is het wachtwoord er nog?',
        a: 'Ja, versleuteld, tot je beslist. “Vandaag” vraagt of je het wilt bewaren of wissen, en de ⚙️ van de kiosk herinnert eraan. Eens gewist kan niemand het nog lezen.\n\nHuiswerk of schermtijd die al gelezen is, blijft op de NAS. Het commando om dat te wissen staat op de kaart van de module, in Systeem → Modules.',
      },
      leaked: {
        q: 'Ik denk dat iemand een van mijn wachtwoorden kent. Wat nu?',
        a: 'Verander het eerst bij de dienst zelf (school, Giphy, Google…), en dan in Admin. Het oude is dan niets meer waard.',
      },
    },
  },
  network: {
    title: '📶 Het netwerk thuis',
    items: {
      http: {
        q: 'Is wat ik typ, beschermd op de wifi?',
        a: 'Niet helemaal. Tussen je gsm en de NAS spreekt Kids-TaDa “http”, zonder versleuteling. Iemand die al op je wifi zit, met de juiste programma’s, zou een wachtwoord kunnen zien terwijl je het typt. Daarna gaat het nooit meer langs daar.\n\nNaar de school of Giphy is alles versleuteld. Het is een risico dat je aanvaardt, of dat je wegneemt met een tunnel (volgende vraag).',
      },
      tunnel: {
        q: 'Hoe bescherm ik beter wat ik typ?',
        a: '• Een goed wifiwachtwoord, en het gastennetwerk voor bezoekers.\n• Een versleutelde tunnel zoals Tailscale, op de NAS en op je gsm. Je opent Admin dan op het Tailscale-adres van de NAS, en alles wat heen en weer gaat, is versleuteld.\n• Open de poorten van Kids-TaDa nooit naar het internet.',
      },
      child: {
        q: 'Kan mijn kind Admin openen?',
        a: 'Ja, als het op de wifi zit en het adres kent, tenzij je een code instelt: Admin → Systeem → Beveiliging → “Code voor Admin”. Elk toestel vraagt ze één keer; het scherm van de kinderen nooit.\n\nZonder code kan iedereen daar instellingen veranderen of munten geven, maar niet je wachtwoorden lezen.',
      },
      forgotten: {
        q: 'Ik ben de code van Admin vergeten.',
        a: 'Zet ze uit op de NAS, via SSH, met een beheerdersaccount:\n\nsudo docker exec kids-tada-backend python -m app.admin_code_off\n\nAdmin opent dan zonder code, en je kunt een nieuwe kiezen. Verder verandert er niets.',
      },
      internet: {
        q: 'Is het bereikbaar vanaf het internet?',
        a: 'Nee, zolang je geen poort opent op je router. Kids-TaDa is gemaakt voor thuis. Wil je het van buitenaf gebruiken, neem dan een tunnel zoals Tailscale.',
      },
    },
  },
  data: {
    title: '👨‍👩‍👧 De gegevens van het gezin',
    items: {
      kept: {
        q: 'Wat bewaart Kids-TaDa over mijn kinderen?',
        a: 'Hun afgevinkte taken, munten, beloningen en schermtijd, met de apps en spellen die ze gebruikten (Schermen → Schermstatistieken, waar je alles kunt verwijderen). Met de school: huiswerk, lesrooster en punten. Met de scanner en OneDrive: de namen van bestanden. De pagina “Databank” toont alles, tabel per tabel.',
      },
      sent: {
        q: 'Wordt er iets doorgestuurd?',
        a: 'Alleen naar de diensten die je verbindt, en alleen wat ze nodig hebben: afgevinkt huiswerk naar Pronote, zoekwoorden naar Giphy. Geen reclame, en er worden geen statistieken verstuurd.',
      },
      backup: {
        q: 'Hoe maak ik een back-up?',
        a: 'Kopieer de Docker-volumes “kids-tada-…-data” van de NAS, en de map “secrets” naar een andere plaats. Zonder de sleutel komt alles terug behalve de wachtwoorden: die typ je dan opnieuw in Admin.',
      },
    },
  },
  updates: {
    title: '🔄 Updates',
    items: {
      how: {
        q: 'Hoe komen updates binnen?',
        a: 'Vanzelf, als je de kant-en-klare images gebruikt:\n\n1. Een verbetering is klaar op GitHub, waar het project staat.\n2. GitHub bouwt de nieuwe images en publiceert een genummerde versie (bijvoorbeeld v1.138.0).\n3. Op je NAS kijkt een klein programma, Watchtower, om de 5 minuten of er iets nieuws is. Het downloadt de images die veranderd zijn en herstart hun containers.\n\nAlles samen duurt het enkele minuten. Tijdens het herstarten kan het scherm zeggen dat de server niet antwoordt; daarna laadt het vanzelf opnieuw. Taken, munten en instellingen blijven: die worden apart bewaard.',
      },
      new: {
        q: 'Wat is er nieuw in een versie?',
        a: 'Elke versie heeft een pagina op GitHub, met de lijst van wijzigingen. Vergelijk het nummer met het jouwe: in Admin staat het onder het menu, naast “kids-tada-backend” en “kids-tada-admin-ui” (op een gsm tik je op ☰).',
      },
      database: {
        q: 'Waarom moet ik de databank bijwerken?',
        a: 'Een nieuwe versie heeft soms een veld meer nodig in de databank, om iets nieuws te bewaren. Dan verschijnt dit bericht op het scherm en bovenaan in Admin:',
        after: 'Tik op de groene knop: het duurt enkele seconden. Er wordt niets gewist of veranderd, er komen alleen lege velden bij. Tot dan kan wat ze nodig heeft een fout tonen; de rest werkt.\n\nZegt het bericht dat er iets met de hand moet gebeuren, volg dan de handleiding die erbij staat.',
        picture: 'Voorbeeld van het bericht: de databank moet worden bijgewerkt, met een groene knop',
      },
      nothing: {
        q: 'Er komt niets nieuws binnen. Waarom?',
        a: '• Er is geen nieuwe versie: kijk op de pagina met de versies.\n• GitHub kon de images niet bouwen: de pagina met de builds toont dan een rood kruis.\n• Admin toont “gebouwd uit …” in plaats van een nummer: Kids-TaDa is op de NAS gebouwd. Watchtower blijft daar af; om bij te werken, voer je op de NAS “git pull” en dan “scripts/build-from-source.sh” uit.\n• Watchtower staat stil, of heeft geen toegang meer tot de images: de handleiding zegt hoe je dat controleert.\n\nEen nieuwe module of instelling kan ook een “git pull” op de NAS vragen: Watchtower verandert alleen de images.',
      },
    },
  },
  daily: {
    title: '🏠 Elke dag',
    items: {
      mistake: {
        q: 'Een kind heeft per ongeluk een taak afgevinkt.',
        a: 'Admin → Gezin → Taken: maak het vinkje ongedaan. De munt wordt teruggenomen, en de taak staat weer op de kiosk.',
      },
      pretend: {
        q: 'Mijn kind vinkt taken af zonder ze te doen.',
        a: 'Maak het vinkje ongedaan in Admin → Gezin → Taken: de munt wordt teruggenomen.\n\nGebeurt het vaak, zet dan “Strenge modus” aan in Admin → Systeem → Kinderen, onder de naam: na het tikken op een taak moet het kind wachten en dan bevestigen.',
      },
      coins: {
        q: 'Waarvoor dienen de munten?',
        a: 'Voor wat jij beslist: een ijsje, een film, later gaan slapen. Maak de beloningen en hun prijs in Admin → Gezin → Beloningen, en tik daar op “Gebruiken” als er een opgenomen wordt.',
      },
      time: {
        q: 'Kan een afgewerkte lijst schermtijd geven?',
        a: 'Ja: kies de lijst en de minuten in Admin → Gezin → Schermen. Zijn Steam, Google Family Link of Microsoft Family Safety verbonden, dan kan de tijd er vanzelf bij komen. Anders geef je ze met de hand.',
      },
      offline: {
        q: 'Werkt het zonder internet?',
        a: 'De kiosk, de lijsten uit Admin en de munten wel, zolang de wifi thuis werkt. School, nieuwe gifs en schermtijd wachten tot het internet terug is.',
      },
      own: {
        q: 'Kan mijn kind een eigen scherm krijgen?',
        a: 'Ja: elk kind heeft een adres dat alleen dat kind toont, bijvoorbeeld op de eigen tablet. Het staat in Admin → Systeem → Kinderen, onder de naam, met een QR-code.\n\nHet is geen slot: wie het adres van een ander kind typt, ziet dat scherm.',
      },
      orange: {
        q: 'Waarom is ⚙️ oranje op de kiosk?',
        a: 'Een verbinding werkt niet meer: Google, Steam, Family Link… Tik op ⚙️: elke kaart zegt stap voor stap wat je moet doen.',
      },
      power: {
        q: 'En na een stroompanne?',
        a: 'Je hoeft niets te doen. Kids-TaDa start samen met de NAS weer op, en de kiosk maakt vanzelf opnieuw verbinding.',
      },
    },
  },
}

export default nl
