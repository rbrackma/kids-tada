// The things to try in the demo, each a short walkthrough on the wall screen, in Admin or on both.
import { demoGifs, gifsOf, gifTitle, SCARY } from './gifs'
import { KIOSK_STATE, read, usedRewards, type Lang, type Side } from './shared'

type Text = Record<Lang, string>
const L = (fr: string, en: string, de: string, nl: string): Text => ({ fr, en, de, nl })

export type Step = {
  side: Side
  at?: () => Element | null // what to click: it gets a ring
  look?: () => Element | null // what just changed: it gets a second one
  paste?: string // what a click on the field in the ring writes into it
  link?: { href: string; text: Text } // something to open beside the demo
  done?: () => boolean // the step ends by itself; without it, a button ends it
  say: Text // what just happened, or where you are
  why?: Text // behind the scenes
  next?: Text // what to do now
  before?: { say: Text; why?: Text; look?: () => Element | null } // said on the other screen, before switching over
}
export type Trip = {
  id: string; icon: string; title: Text; steps: Step[]
  who?: 'child' | 'parent' // who starts it; without it, the child on the wall screen and the parent in Admin
  tour?: boolean // one of the two big tours, above the others
  used?: () => boolean // the visitor has already done some of it: the family starts afresh first
}

/** Words and titles as the app shows them, so that a button can be found by its text. */
export type Words = Record<string, string>

type KioskState = {
  coins: Record<string, { balance: number }>; done: Record<string, string>; homeworkDone: string[]; gradesAcknowledged: string[]; bonusesClaimed: number[]
  screenTime: { listId: string; status: string }[]; countdowns: { mode: string; acknowledged: boolean; penaltyApplied: boolean }[]
}

export const ICE_CREAM = 3 // its number in the wall screen's fixtures

/** In the order of the list: the two tours, what the child starts, what the parent starts. */
export const startedBy = (trip: Trip) => (trip.tour ? 'tour' : trip.who ?? (trip.steps[0].side === 'kiosk' ? 'child' : 'parent'))
export const tripsFor = (w: Words, lang: Lang): Trip[] =>
  (['tour', 'child', 'parent'] as const).flatMap(who => allTrips(w, lang).filter(trip => startedBy(trip) === who))

function allTrips(w: Words, lang: Lang): Trip[] {
  // ── finding things ──
  const visible = (e: Element) => (e as HTMLElement).offsetParent !== null || getComputedStyle(e).position === 'fixed'
  const all = (selector: string, root: ParentNode = document) => [...root.querySelectorAll(selector)].filter(e => visible(e) && !e.closest('[data-demo]'))
  const withText = (selector: string, text: string, root?: ParentNode) => all(selector, root).find(e => text && e.textContent?.includes(text)) ?? null
  const labelled = (label: string, root?: ParentNode) => all('button', root).find(e => e.getAttribute('aria-label') === label) ?? null

  // ── the wall screen ──
  const s = (): KioskState => read<KioskState>(KIOSK_STATE)
    ?? { coins: {}, done: {}, homeworkDone: [], gradesAcknowledged: [], bonusesClaimed: [], screenTime: [], countdowns: [] }
  const column = (child: string) => all('h1').find(e => e.textContent === child)?.closest('.h-full') ?? null
  // On a short screen homework and tasks take turns: then the button of the other one comes first.
  const inColumn = (child: string, area: 'homework' | 'tasks', found: (col: Element) => Element | null) => {
    const col = column(child)
    return col && (found(col) ?? withText('button[aria-pressed=false]', w[area], col))
  }
  const todo = (child: string, ids: string[]) => () => {
    const id = ids.find(i => !s().done[i])
    return id ? inColumn(child, 'tasks', col => withText('button:not([disabled])', w[id], col)) : null
  }
  const ticked = (ids: string[]) => () => ids.every(id => !!s().done[id])
  const coins = (child: string) => () => column(child)?.querySelector('h1')?.parentElement?.querySelector('.items-end') ?? null
  const card = (child: string) => () => inColumn(child, 'tasks', col => all('.animate-pulse', col).find(e => e.className.includes('sky')) ?? null)
  const granted = (list: string) => () => s().screenTime.some(r => r.listId === list && r.status === 'granted')
  const playtime = () => all('h2').find(e => e.textContent?.includes(w.playtimeTitle)) ?? null
  // The last button of its header: 🔄 stands before it.
  const closePlaytime = () => { const header = playtime()?.parentElement; return header ? all('button', header).pop() ?? null : null }
  const openPlaytime = (child: string) => () => labelled(w.playtimeButton, column(child) ?? undefined)
  const homeworkOpen = () => withText('button', w.homeworkDone)
  const running = (mode: string) => () => s().countdowns.some(c => c.mode === mode && !c.acknowledged && !c.penaltyApplied)
  const dialog = () => all('h2').find(e => e.textContent?.startsWith('🦸'))?.parentElement?.parentElement ?? null
  const start = () => all('button', dialog() ?? undefined).filter(e => e.textContent?.includes('🚀')).pop() ?? null

  // ── Admin ──
  const hash = () => window.location.hash.slice(1)
  const button = (text: string) => all('nav button, nav a, aside button').find(e => e.textContent?.replace(/[\d\s]+$/, '').trim().endsWith(text)) ?? null
  const go = (tab: string, sub: string, deeper = ''): Pick<Step, 'at' | 'done'> => ({
    done: () => hash().startsWith(`${tab}/${sub}${deeper && `/${deeper}`}`) || (hash() === tab && w[`first.${tab}`] === sub && !deeper),
    at: () => (deeper && hash().startsWith(`${tab}/${sub}`) ? withText('main button, main a', w[deeper]) : null)
      ?? (hash().startsWith(tab) ? button(w[`subs.${sub}`]) : null) ?? button(w[`tabs.${tab}`]),
  })
  const firstCard = () => all('main .card')[0] ?? null
  const cat = (id: number, what: string) => {
    const card = all('main .card').find(e => e.querySelector('img')?.getAttribute('alt') === gifTitle(id, lang) && !!withText('button', what, e))
    return card ? withText('button', what, card) : null
  }
  const row = (title: string) => withText('li', title)

  const legos = ['leo-lego', 'leo-shoes', 'leo-plants']
  const evening = ['leo-pyjamas', 'leo-teeth-evening', 'leo-story']
  const school = ['emma-bag', 'emma-cat', 'emma-piano']
  const keyField = () => (all('main input.font-mono')[0] as HTMLInputElement | undefined) ?? null
  const emmasGifs = () => gifsOf('child1')
  const gifStatus = (id: number) => (demoGifs().pending.includes(id) ? 'pending' : demoGifs().approved.includes(id) ? 'approved' : undefined)

  return [
    {
      id: 'kiosk', icon: '📺', tour: true, title: L('La grande visite du Kiosk', 'The big tour of the Kiosk', 'Der große Rundgang durch den Kiosk', 'De grote rondleiding door de Kiosk'),
      used: ticked(['leo-lego']),
      steps: [
        { side: 'kiosk', look: () => column('Emma'),
          say: L('L’écran du salon : une colonne par enfant. Emma à gauche, Leo à droite.', 'The living room screen: one column per child. Emma on the left, Leo on the right.', 'Der Bildschirm im Wohnzimmer: eine Spalte pro Kind. Emma links, Leo rechts.', 'Het scherm in de woonkamer: één kolom per kind. Links Emma, rechts Leo.'),
          why: L('Une vieille tablette avec un navigateur suffit. Chaque enfant peut aussi avoir son propre écran.', 'An old tablet with a browser is enough. Each child can also have a screen of their own.', 'Ein altes Tablet mit Browser reicht. Jedes Kind kann auch einen eigenen Bildschirm haben.', 'Een oude tablet met een browser volstaat. Elk kind kan ook een eigen scherm krijgen.') },
        { side: 'kiosk', look: coins('Emma'),
          say: L('Les pièces d’Emma. Dessous, ce qu’elle a gagné ou perdu aujourd’hui.', 'Emma’s coins. Below, what she earned or lost today.', 'Emmas Münzen. Darunter: was sie heute gewonnen oder verloren hat.', 'De munten van Emma. Daaronder wat ze vandaag verdiende of verloor.') },
        { side: 'kiosk', look: () => withText('span.rounded-full', w.goal, column('Emma') ?? undefined)?.closest('.rounded-xl') ?? null,
          say: L('Ses buts : cinéma ou soirée pyjama, avec leur prix en pièces.', 'Her goals: cinema or a sleepover, with their price in coins.', 'Ihre Ziele: Kino oder Übernachtungsparty, mit Preis in Münzen.', 'Haar doelen: de cinema of een slaapfeestje, met de prijs in munten.'),
          why: L('Un but passe au vert dès qu’elle a assez de pièces. Les parents choisissent les cadeaux et les prix.', 'A goal turns green once she has enough coins. Parents choose the rewards and the prices.', 'Ein Ziel wird grün, sobald die Münzen reichen. Prämien und Preise legen die Eltern fest.', 'Een doel wordt groen zodra ze genoeg munten heeft. De ouders kiezen de beloningen en de prijzen.') },
        { side: 'kiosk', look: () => inColumn('Emma', 'homework', col => withText('button', w['hw-maths'], col)?.closest('.p-2.rounded-2xl') ?? null),
          say: L('L’école : bonnes notes, emploi du temps et devoirs pour demain.', 'School: good grades, the timetable and the homework for tomorrow.', 'Die Schule: gute Noten, Stundenplan und Hausaufgaben für morgen.', 'School: goede punten, het lesrooster en het huiswerk voor morgen.'),
          why: L('Tout vient de Pronote ou de Schulmanager. Personne ne recopie rien.', 'It all comes from Pronote or Schulmanager. Nobody copies anything.', 'Alles kommt aus Pronote oder Schulmanager. Niemand muss etwas abschreiben.', 'Het komt allemaal uit Pronote of Schulmanager. Niemand schrijft iets over.') },
        { side: 'kiosk', at: todo('Leo', ['leo-lego']), look: coins('Leo'), done: ticked(['leo-lego']),
          say: L('Les tâches, rangées par listes : le matin, après l’école, le soir.', 'The tasks, sorted into lists: morning, after school, evening.', 'Die Aufgaben, nach Listen sortiert: morgens, nach der Schule, abends.', 'De taken, in lijsten verdeeld: ochtend, na school, avond.'),
          next: L('Coche les Lego de Leo, et regarde ses pièces.', 'Tick Leo’s Lego, and watch his coins.', 'Hak Leos Lego ab und schau auf seine Münzen.', 'Vink de Lego van Leo af en kijk naar zijn munten.') },
        { side: 'kiosk', look: coins('Leo'),
          say: L('Un bravo, et une pièce de plus.', 'A cheer, and one more coin.', 'Ein Bravo und eine Münze mehr.', 'Gejuich, en een munt erbij.'),
          why: L('Avec Giphy, un GIF joyeux accompagne le bravo. Une visite de la liste montre comment.', 'With Giphy, a cheerful GIF comes with it. One of the stories in the list shows how.', 'Mit Giphy kommt ein fröhliches GIF dazu. Eine Geschichte in der Liste zeigt, wie.', 'Met Giphy komt er een vrolijke gif bij. Een van de verhalen in de lijst toont hoe.') },
        { side: 'kiosk', look: () => inColumn('Leo', 'tasks', col => all('button.animate-pulse', col).find(e => e.className.includes('yellow')) ?? null),
          say: L('Une carte jaune : un bonus surprise, envoyé par un parent.', 'A yellow card: a surprise bonus, sent by a parent.', 'Eine gelbe Karte: ein Überraschungsbonus von den Eltern.', 'Een gele kaart: een verrassingsbonus, gestuurd door een ouder.'),
          why: L('Une carte bleue, elle, offre du temps d’écran : elle apparaît quand une liste est finie.', 'A blue card gives screen time: it appears when a list is finished.', 'Eine blaue Karte schenkt Bildschirmzeit: Sie erscheint, wenn eine Liste fertig ist.', 'Een blauwe kaart geeft schermtijd: ze verschijnt als een lijst klaar is.') },
        { side: 'kiosk', at: openPlaytime('Leo'), done: () => playtime() !== null,
          say: L('🎮 répond à « Il me reste combien de temps ? »', '🎮 answers “How much time do I have left?”', '🎮 beantwortet: „Wie viel Zeit habe ich noch?“', '🎮 antwoordt op “Hoeveel tijd heb ik nog?”'),
          next: L('Touche 🎮 à côté de Leo.', 'Tap 🎮 next to Leo.', 'Tipp auf 🎮 neben Leo.', 'Tik op 🎮 naast Leo.') },
        { side: 'kiosk', at: closePlaytime, done: () => playtime() === null,
          say: L('En haut, ce que Leo peut encore gagner. Dessous, le temps qui reste sur chaque appareil.', 'At the top, what Leo can still earn. Below, the time left on each device.', 'Oben steht, was Leo noch verdienen kann. Darunter die restliche Zeit auf jedem Gerät.', 'Bovenaan wat Leo nog kan verdienen. Daaronder de tijd die op elk toestel overblijft.'),
          next: L('Regarde, puis ferme.', 'Have a look, then close.', 'Schau es dir an und schließ das Fenster.', 'Kijk even rond en sluit dan.') },
        { side: 'kiosk', look: () => labelled(w.heroLeo),
          say: L('🦸 appelle un super-héros, avec un compte à rebours.', '🦸 calls a superhero, with a countdown.', '🦸 ruft einen Superhelden, mit einem Countdown.', '🦸 roept een superheld, met een aftelklok.'),
          why: L('Super j’écoute aide à finir des tâches. Super stop aide à arrêter un jeu ou la télé.', 'Super listen helps finish tasks. Super stop helps stop a game or the TV.', 'Super Zuhören hilft, Aufgaben fertig zu machen. Super Stopp hilft, ein Spiel oder den Fernseher zu beenden.', 'Super luisteren helpt om taken af te werken. Super stop helpt om te stoppen met een spel of met tv.') },
        { side: 'kiosk', look: () => labelled(w.connections),
          say: L('Tout en haut, pour les parents : ⚙️ montre les comptes reliés et ce qui est à réparer.', 'At the very top, for parents: ⚙️ shows the linked accounts and what needs fixing.', 'Ganz oben, für die Eltern: ⚙️ zeigt die verbundenen Konten und was zu reparieren ist.', 'Helemaal bovenaan, voor de ouders: ⚙️ toont de gekoppelde accounts en wat er hersteld moet worden.'),
          why: L('À côté, 🔄 recharge l’écran et 🌙 l’éteint pour la nuit.', 'Beside it, 🔄 reloads the screen and 🌙 turns it off for the night.', 'Daneben lädt 🔄 den Bildschirm neu, und 🌙 macht ihn für die Nacht aus.', 'Ernaast laadt 🔄 het scherm opnieuw en zet 🌙 het uit voor de nacht.') },
        { side: 'kiosk', look: () => labelled(w.help),
          say: L('Perdu ? ❓ explique tout. Tu connais maintenant le Kiosk !', 'Lost? ❓ explains everything. Now you know the Kiosk!', 'Nicht weitergewusst? ❓ erklärt alles. Jetzt kennst du den Kiosk!', 'De weg kwijt? ❓ legt alles uit. Nu ken je de Kiosk!') },
      ],
    },
    {
      id: 'admin', icon: '📱', tour: true, title: L('La grande visite d’Admin', 'The big tour of Admin', 'Der große Rundgang durch Admin', 'De grote rondleiding door Admin'),
      steps: [
        { side: 'admin', look: () => button(w['tabs.family'])?.closest('nav') ?? null,
          say: L('Admin, c’est le côté des parents : cinq onglets, sur ton téléphone ou ton ordinateur.', 'Admin is the parents’ side: five tabs, on your phone or computer.', 'Admin ist die Seite der Eltern: fünf Bereiche, auf Handy oder Computer.', 'Admin is de kant van de ouders: vijf tabbladen, op je gsm of computer.'),
          why: L('Ce que tu règles ici arrive tout seul sur l’écran du salon.', 'What you set here shows up on the living room screen by itself.', 'Was du hier einstellst, erscheint von selbst auf dem Bildschirm im Wohnzimmer.', 'Wat je hier instelt, verschijnt vanzelf op het scherm in de woonkamer.') },
        { side: 'admin', at: () => button(w['tabs.today']), done: () => hash() === '' || hash().startsWith('today'),
          say: L('Commençons par le début de la journée.', 'Let’s start with the day at a glance.', 'Fangen wir mit dem Tag auf einen Blick an.', 'Laten we beginnen met de dag in één oogopslag.'), next: L('Ouvre Aujourd’hui.', 'Open Today.', 'Öffne Heute.', 'Open Vandaag.') },
        { side: 'admin', look: firstCard, ...go('family', 'lists'),
          say: L('Aujourd’hui : ce qui attend ta réponse, puis où en est chaque enfant.', 'Today: what waits for your answer, then how each child is doing.', 'Heute: was auf deine Antwort wartet, dann wie weit jedes Kind ist.', 'Vandaag: wat op je antwoord wacht, en hoe ver elk kind staat.'),
          next: L('Ouvre Famille, puis Listes.', 'Open Family, then Lists.', 'Öffne Familie, dann Listen.', 'Open Gezin, dan Lijsten.') },
        { side: 'admin', look: firstCard, ...go('family', 'screen'),
          say: L('Listes : les tâches de chaque enfant, et les jours où elles reviennent.', 'Lists: each child’s tasks, and the days they come back.', 'Listen: die Aufgaben jedes Kindes und an welchen Tagen sie wiederkommen.', 'Lijsten: de taken van elk kind, en de dagen waarop ze terugkomen.'),
          next: L('Ouvre Écrans.', 'Open Screens.', 'Öffne Bildschirm.', 'Open Schermen.') },
        { side: 'admin', look: firstCard, ...go('family', 'incentives'),
          say: L('Écrans : le temps de tablette, de PC et de Steam, et ce qu’une liste finie fait gagner.', 'Screens: time on the tablet, the PC and Steam, and what a finished list earns.', 'Bildschirm: Zeit für Tablet, PC und Steam, und was eine fertige Liste einbringt.', 'Schermen: de tijd op de tablet, de pc en Steam, en wat een afgewerkte lijst oplevert.'),
          next: L('Ouvre Cadeaux.', 'Open Rewards.', 'Öffne Prämien.', 'Open Beloningen.') },
        { side: 'admin', look: firstCard, ...go('family', 'stats'),
          say: L('Cadeaux : ce que les pièces achètent, et les bonus surprise.', 'Rewards: what coins can buy, and surprise bonuses.', 'Prämien: was man für Münzen bekommt, und Überraschungsboni.', 'Beloningen: wat je met munten kunt kopen, en verrassingsbonussen.'),
          next: L('Ouvre Stats.', 'Open Stats.', 'Öffne Statistik.', 'Open Statistieken.') },
        { side: 'admin', look: firstCard, ...go('homework', 'school'),
          say: L('Stats : les progrès, par semaine, par mois ou par an.', 'Stats: the progress, by week, month or year.', 'Statistik: die Fortschritte, nach Woche, Monat oder Jahr.', 'Statistieken: de vooruitgang per week, maand of jaar.'),
          next: L('Passe à l’école, dans le menu.', 'Go to School, in the menu.', 'Weiter zur Schule, im Menü.', 'Ga naar School, in het menu.') },
        { side: 'admin', look: firstCard, ...go('documents', 'scans'),
          say: L('L’école : la connexion à Pronote ou Schulmanager, et les pièces pour les bonnes notes.', 'School: the link to Pronote or Schulmanager, and the coins for good grades.', 'Schule: die Verbindung zu Pronote oder Schulmanager und Münzen für gute Noten.', 'School: de verbinding met Pronote of Schulmanager, en de munten voor goede punten.'),
          next: L('Ouvre Documents.', 'Open Documents.', 'Öffne Dokumente.', 'Open Papieren.') },
        { side: 'admin', look: firstCard, ...go('system', 'modules'),
          say: L('Documents : les papiers scannés, classés par enfant et par matière.', 'Documents: scanned papers, sorted by child and by subject.', 'Dokumente: gescannte Blätter, sortiert nach Kind und Fach.', 'Papieren: wat je scande, gesorteerd per kind en per vak.'),
          next: L('Ouvre Système, puis Modules.', 'Open System, then Modules.', 'Öffne System, dann Module.', 'Open Systeem, dan Modules.') },
        { side: 'admin', look: firstCard, ...go('system', 'security'),
          say: L('Modules : ce qui marche, ce qui est en option, et ce qui a besoin de toi.', 'Modules: what works, what is optional, and what needs you.', 'Module: was läuft, was freiwillig ist und was dich braucht.', 'Modules: wat werkt, wat optioneel is, en wat jou nodig heeft.'),
          next: L('Ouvre Sécurité.', 'Open Security.', 'Öffne Sicherheit.', 'Open Beveiliging.') },
        { side: 'admin', look: firstCard,
          say: L('Sécurité : un code à 6 chiffres, si tu veux, pour que les enfants n’entrent pas ici.', 'Security: a 6-digit code, if you like, so the children can’t get in here.', 'Sicherheit: auf Wunsch ein 6-stelliger Code, damit die Kinder hier nicht hineinkommen.', 'Beveiliging: een code van 6 cijfers, als je wilt, zodat de kinderen hier niet binnen kunnen.'),
          why: L('Tu connais maintenant les deux côtés. Les histoires de la liste les font travailler ensemble.', 'Now you know both sides. The stories in the list show them working together.', 'Jetzt kennst du beide Seiten. Die Geschichten in der Liste zeigen, wie sie zusammenspielen.', 'Nu ken je beide kanten. De verhalen in de lijst tonen hoe ze samenwerken.') },
      ],
    },
    {
      id: 'ice', icon: '🍦', title: L('Gagner une glace avec Papa', 'Earn an ice cream with Dad', 'Ein Eis mit Papa verdienen', 'Een ijsje met papa verdienen'),
      used: () => usedRewards().length > 0 || (s().coins.leo?.balance ?? 37) !== 37,
      steps: [
        { side: 'kiosk', at: todo('Leo', ['leo-lego']), look: coins('Leo'), done: ticked(['leo-lego']),
          say: L('Tu es Leo. Tu as 37 pièces, et la glace en coûte 40.', 'You are Leo. You have 37 coins, and the ice cream costs 40.', 'Du bist Leo. Du hast 37 Münzen, und das Eis kostet 40.', 'Je bent Leo. Je hebt 37 munten, en het ijsje kost er 40.'),
          next: L('Les Lego sont rangés ? Coche-les.', 'Lego tidied up? Tick it off.', 'Lego aufgeräumt? Hak es ab.', 'Lego opgeruimd? Vink het af.') },
        { side: 'kiosk', at: todo('Leo', legos), look: coins('Leo'), done: ticked(legos),
          say: L('Une pièce gagnée ! Regarde en haut, le compte a monté.', 'You earned a coin! Look up there, the count went up.', 'Eine Münze verdient! Schau nach oben, die Zahl ist gestiegen.', 'Je hebt een munt verdiend! Kijk daarboven, er is er een bij.'),
          why: L('Le serveur de la maison a noté la tâche, l’heure et la pièce.', 'The server at home wrote down the task, the time and the coin.', 'Der Server zu Hause hat Aufgabe, Uhrzeit und Münze notiert.', 'De server thuis heeft de taak, het uur en de munt genoteerd.'),
          next: L('Finis la liste « Après l’école ».', 'Finish the “After school” list.', 'Mach die Liste „Nach der Schule“ fertig.', 'Werk de lijst “Na school” af.') },
        { side: 'admin', ...go('family', 'incentives'),
          before: { look: () => withText('span.rounded-full', w.ice),
            say: L('40 pièces : la glace avec Papa passe au vert !', '40 coins: the ice cream with Dad turns green!', '40 Münzen: Das Eis mit Papa wird grün!', '40 munten: het ijsje met papa wordt groen!'),
            why: L('Leo ne peut pas la prendre tout seul. C’est un parent qui la donne, sur son téléphone.', 'Leo can’t take it himself. A parent gives it, on their phone.', 'Leo kann es sich nicht selbst nehmen. Ein Elternteil gibt es ihm, am Handy.', 'Leo kan het niet zelf nemen. Een ouder geeft het, op de gsm.') },
          say: L('Maintenant tu es Papa, sur ton téléphone.', 'Now you are Dad, on your phone.', 'Jetzt bist du Papa, an deinem Handy.', 'Nu ben je papa, op je gsm.'),
          next: L('Ouvre Famille, puis Cadeaux.', 'Open Family, then Rewards.', 'Öffne Familie, dann Prämien.', 'Open Gezin, dan Beloningen.') },
        { side: 'admin', at: () => withText('button', w.use, row(w.ice) ?? undefined), done: () => usedRewards().includes(ICE_CREAM),
          say: L('La glace de Leo attend. Son prix est en vert : il a assez de pièces.', 'Leo’s ice cream is waiting. Its price is green: he has enough coins.', 'Leos Eis wartet. Der Preis ist grün: Er hat genug Münzen.', 'Het ijsje van Leo staat klaar. De prijs is groen: hij heeft genoeg munten.'),
          next: L('Vous revenez du glacier ? Donne-la-lui.', 'Back from the ice cream parlour? Give it to him.', 'Zurück von der Eisdiele? Gib es ihm.', 'Terug van het ijssalon? Geef het hem.') },
        { side: 'kiosk', look: coins('Leo'),
          before: { say: L('40 pièces sont parties, et la glace est notée dans « Utilisées aujourd’hui ».', '40 coins are gone, and the ice cream is noted under “Used today”.', '40 Münzen sind weg, und das Eis steht unter „Heute eingelöst“.', '40 munten zijn weg, en het ijsje staat bij “Vandaag gebruikt”.'),
            why: L('Un clic de trop ? La flèche ↩ rend les pièces.', 'One tap too many? The ↩ arrow gives the coins back.', 'Einmal zu viel getippt? Der Pfeil ↩ gibt die Münzen zurück.', 'Per ongeluk getikt? Het pijltje ↩ geeft de munten terug.') },
          say: L('Leo voit que ses pièces sont dépensées, et son prochain but : la boîte de Lego.', 'Leo sees that his coins are spent, and his next goal: the Lego set.', 'Leo sieht, dass seine Münzen ausgegeben sind, und sein nächstes Ziel: das Lego-Set.', 'Leo ziet dat zijn munten op zijn, en zijn volgende doel: de doos Lego.') },
      ],
    },
    {
      id: 'pc', icon: '💻', title: L('Gagner du temps d’ordinateur (Family Safety)', 'Earn computer time (Family Safety)', 'Computerzeit verdienen (Family Safety)', 'Computertijd verdienen (Family Safety)'),
      steps: [
        { side: 'kiosk', at: todo('Leo', evening), done: ticked(evening),
          say: L('Quand Leo finit sa liste du soir, il gagne 20 minutes sur le PC.', 'When Leo finishes his evening list, he earns 20 minutes on the PC.', 'Wenn Leo seine Abendliste schafft, bekommt er 20 Minuten am PC.', 'Als Leo zijn avondlijst afwerkt, verdient hij 20 minuten op de pc.'),
          next: L('Coche les trois tâches du soir.', 'Tick the three evening tasks.', 'Hak die drei Abendaufgaben ab.', 'Vink de drie taken van de avond af.') },
        { side: 'kiosk', at: card('Leo'), done: granted('leo-evening'),
          say: L('Liste finie : une carte bleue apparaît.', 'List finished: a blue card appears.', 'Liste fertig: Eine blaue Karte erscheint.', 'Lijst klaar: er verschijnt een blauwe kaart.'),
          next: L('Touche-la pour prendre les minutes.', 'Tap it to take the minutes.', 'Tipp sie an, um die Minuten zu nehmen.', 'Tik erop om de minuten te nemen.') },
        { side: 'kiosk', at: openPlaytime('Leo'), done: () => playtime() !== null,
          say: L('C’est fait, sans qu’un parent s’en occupe.', 'Done, without a parent lifting a finger.', 'Erledigt, ohne dass Eltern etwas tun müssen.', 'Klaar, zonder dat een ouder iets moest doen.'),
          why: L('Kids-TaDa a demandé à Microsoft Family Safety d’ajouter 20 minutes, puis a vérifié.', 'Kids-TaDa asked Microsoft Family Safety to add 20 minutes, then checked.', 'Kids-TaDa hat Microsoft Family Safety um 20 Minuten mehr gebeten und es dann geprüft.', 'Kids-TaDa vroeg Microsoft Family Safety om 20 minuten toe te voegen en keek daarna of het klopte.'),
          next: L('Touche 🎮 à côté de Leo.', 'Tap 🎮 next to Leo.', 'Tipp auf 🎮 neben Leo.', 'Tik op 🎮 naast Leo.') },
        { side: 'kiosk', at: closePlaytime, done: () => playtime() === null,
          say: L('Le PC, Steam et la tablette : ce qui reste aujourd’hui, au même endroit.', 'PC, Steam and tablet: what is left today, all in one place.', 'PC, Steam und Tablet: was heute noch übrig ist, an einem Ort.', 'Pc, Steam en tablet: wat er vandaag nog overblijft, op één plaats.'),
          next: L('Regarde, puis ferme.', 'Have a look, then close.', 'Schau es dir an und schließ das Fenster.', 'Kijk even rond en sluit dan.') },
      ],
    },
    {
      id: 'choose', icon: '📱', title: L('Choisir où passer 30 minutes (Family Link)', 'Choose where to spend 30 minutes (Family Link)', 'Wählen, wofür 30 Minuten sind (Family Link)', 'Kiezen waaraan je 30 minuten besteedt (Family Link)'),
      steps: [
        { side: 'kiosk', at: todo('Emma', school), done: ticked(school),
          say: L('Emma rentre de l’école. Sa liste rapporte 30 minutes de tablette.', 'Emma is back from school. Her list earns 30 minutes on the tablet.', 'Emma kommt aus der Schule. Ihre Liste bringt 30 Minuten am Tablet.', 'Emma is terug van school. Haar lijst levert 30 minuten op de tablet op.'),
          next: L('Coche ses trois tâches.', 'Tick her three tasks.', 'Hak ihre drei Aufgaben ab.', 'Vink haar drie taken af.') },
        { side: 'kiosk', at: card('Emma'), done: granted('emma-school'),
          say: L('Cette fois, Emma a le choix.', 'This time, Emma can choose.', 'Diesmal darf Emma wählen.', 'Deze keer mag Emma kiezen.'),
          why: L('C’est un parent qui a choisi les applications proposées.', 'A parent picked the apps on offer.', 'Welche Apps zur Wahl stehen, hat ein Elternteil festgelegt.', 'Een ouder koos welke apps erbij staan.'),
          next: L('Minecraft, ou toute la tablette ?', 'Minecraft, or the whole tablet?', 'Minecraft oder das ganze Tablet?', 'Minecraft, of de hele tablet?') },
        { side: 'kiosk', look: () => column('Emma')?.querySelector('.border-sky-500') ?? null,
          at: openPlaytime('Emma'), done: () => playtime() !== null,
          say: L('Les 30 minutes sont ajoutées dans Google Family Link.', 'The 30 minutes are added in Google Family Link.', 'Die 30 Minuten sind in Google Family Link gutgeschrieben.', 'De 30 minuten komen erbij in Google Family Link.'),
          next: L('Vérifie : touche 🎮 à côté d’Emma.', 'Check it: tap 🎮 next to Emma.', 'Schau nach: Tipp auf 🎮 neben Emma.', 'Controleer het: tik op 🎮 naast Emma.') },
        { side: 'kiosk', look: () => { const box = playtime()?.parentElement?.parentElement; return box ? all('div', box).filter(e => e.textContent?.includes(w.earned) && e.textContent.includes('30')).pop() ?? null : null },
          say: L('C’est écrit : 30 minutes gagnées ! Dessous, le temps de tablette du jour a grandi.', 'There it is: 30 minutes earned! Below, today’s tablet time has grown.', 'Da steht es: 30 Minuten verdient! Darunter ist die Tablet-Zeit für heute gewachsen.', 'Daar staat het: 30 minuten verdiend! Daaronder is de tablettijd van vandaag gegroeid.') },
      ],
    },
    {
      id: 'homework', icon: '📚', title: L('Faire un devoir, avec la vidéo du professeur', 'Do homework, with the teacher’s video', 'Hausaufgabe mit dem Video der Lehrkraft', 'Huiswerk maken, met de video van de juf of meester'),
      steps: [
        { side: 'kiosk', at: () => inColumn('Emma', 'homework', col => withText('button:not([disabled])', w['hw-french'], col)),
          done: () => homeworkOpen() !== null || s().homeworkDone.includes('hw-french'),
          say: L('Les devoirs d’Emma viennent tout seuls de l’école, avec Pronote ou Schulmanager.', 'Emma’s homework comes straight from school, through Pronote or Schulmanager.', 'Emmas Hausaufgaben kommen direkt aus der Schule, über Pronote oder Schulmanager.', 'Het huiswerk van Emma komt rechtstreeks van school, via Pronote of Schulmanager.'),
          next: L('Ouvre son devoir de français.', 'Open her French homework.', 'Öffne ihre Französisch-Aufgabe.', 'Open haar huiswerk voor Frans.') },
        { side: 'kiosk', look: () => all('[role=dialog] svg.bg-white')[0] ?? null, link: { href: w.video, text: L('Pas de deuxième téléphone ? Ouvrir la vidéo', 'No second phone? Open the video', 'Kein zweites Handy? Video öffnen', 'Geen tweede gsm bij de hand? Open de video') },
          say: L('Le lien du professeur est devenu un QR code. Scanne-le avec ton téléphone : la fable se chante, et tu peux chanter avec Emma !', 'The teacher’s link has become a QR code. Scan it with your phone: the fable is a song, and you can sing along with Emma!', 'Der Link der Lehrkraft ist jetzt ein QR-Code. Scann ihn mit dem Handy: Die Fabel wird gesungen, und du kannst mit Emma mitsingen!', 'De link van de juf of meester is een QR-code geworden. Scan hem met je gsm: de fabel is een liedje, en je kunt meezingen met Emma!'),
          why: L('Tout lien mis par un professeur dans l’application de l’école arrive ainsi : vidéo, site ou document. L’écran du salon, lui, n’ouvre aucune page.', 'Any link a teacher puts in the school app arrives like this: video, website or document. The living room screen itself never opens a page.', 'So kommt jeder Link an, den eine Lehrkraft in die Schul-App stellt: Video, Webseite oder Dokument. Der Bildschirm im Wohnzimmer selbst öffnet keine Seite.', 'Elke link die een leerkracht in de schoolapp zet, komt zo binnen: video, website of document. Het scherm in de woonkamer opent zelf nooit een pagina.') },
        { side: 'kiosk', at: homeworkOpen, done: () => s().homeworkDone.includes('hw-french'),
          say: L('Emma connaît sa fable ?', 'Does Emma know her fable?', 'Kann Emma ihre Fabel?', 'Kent Emma haar fabel?'),
          next: L('Coche le devoir.', 'Tick the homework off.', 'Hak die Aufgabe ab.', 'Vink het huiswerk af.') },
        { side: 'kiosk', look: coins('Emma'),
          say: L('Un devoir fait, une pièce de plus.', 'Homework done, one more coin.', 'Hausaufgabe erledigt, eine Münze mehr.', 'Huiswerk klaar, een munt erbij.'),
          why: L('Le site de l’école n’est pas modifié : la coche reste à la maison.', 'The school’s site isn’t changed: the tick stays at home.', 'Auf der Seite der Schule ändert sich nichts: Der Haken bleibt zu Hause.', 'Op de site van de school verandert er niets: het vinkje blijft thuis.') },
      ],
    },
    {
      id: 'ahead', icon: '🚀', title: L('Prendre de l’avance sur les devoirs', 'Get ahead with homework', 'Bei den Hausaufgaben vorarbeiten', 'Vooruitwerken met huiswerk'),
      steps: [
        { side: 'kiosk', at: () => inColumn('Emma', 'homework', col => withText('button', w.seeAll, col)), done: () => withText('h2', w.homeworkMine) !== null,
          say: L('L’écran montre ce qui est à faire pour demain, pas plus.', 'The screen shows what is due tomorrow, no more.', 'Der Bildschirm zeigt, was bis morgen zu tun ist, mehr nicht.', 'Het scherm toont wat voor morgen is, meer niet.'),
          next: L('Ouvre tous les devoirs d’Emma.', 'Open all of Emma’s homework.', 'Öffne alle Hausaufgaben von Emma.', 'Open al het huiswerk van Emma.') },
        { side: 'kiosk', at: () => all('button.bg-amber-400')[0] ?? null, done: () => withText('button', w['hw-science']) !== null,
          say: L('Un devoir fait en avance rapporte plus.', 'Homework done early earns more.', 'Vorarbeiten bringt mehr Münzen.', 'Huiswerk dat vooraf klaar is, levert meer op.'),
          next: L('Touche le bouton jaune.', 'Tap the yellow button.', 'Tipp auf den gelben Knopf.', 'Tik op de gele knop.') },
        { side: 'kiosk', look: () => withText('button', w['hw-science']),
          say: L('Voilà la suite. Emma décide si elle s’y met ce soir.', 'Here is what comes next. Emma decides whether to start tonight.', 'Das kommt als Nächstes. Emma entscheidet, ob sie heute damit anfängt.', 'Dit komt er daarna. Emma beslist of ze er vanavond al aan begint.') },
      ],
    },
    {
      id: 'grade', icon: '🌟', title: L('Fêter une bonne note', 'Celebrate a good grade', 'Eine gute Note feiern', 'Een goed punt vieren'),
      steps: [
        { side: 'kiosk', at: () => inColumn('Emma', 'homework', col => withText('button', '17/20', col)), done: () => s().gradesAcknowledged.includes('grade-maths'),
          say: L('Une bonne note vient d’arriver de l’école.', 'A good grade has just come in from school.', 'Eine gute Note ist gerade aus der Schule gekommen.', 'Er is net een goed punt van school binnengekomen.'),
          next: L('Touche le 17/20 en maths.', 'Tap the 17/20 in maths.', 'Tipp auf die 17/20 in Mathe.', 'Tik op de 17/20 voor wiskunde.') },
        { side: 'kiosk', look: coins('Emma'), say: L('Bravo Emma : 2 pièces de plus !', 'Well done Emma: 2 more coins!', 'Bravo Emma: 2 Münzen mehr!', 'Goed zo Emma: 2 munten erbij!'),
          why: L('Les parents règlent à partir de quelle note, et combien de pièces.', 'Parents set which grades count, and how many coins they bring.', 'Ab welcher Note es wie viele Münzen gibt, stellen die Eltern ein.', 'De ouders bepalen welke punten tellen en hoeveel munten ze opleveren.') },
      ],
    },
    {
      id: 'bonus', icon: '⭐', title: L('Recevoir un bonus surprise', 'Get a surprise bonus', 'Einen Überraschungsbonus bekommen', 'Een verrassingsbonus krijgen'),
      steps: [
        { side: 'kiosk', at: () => all('button.animate-pulse', column('Leo') ?? undefined).find(e => e.className.includes('yellow')) ?? null, done: () => s().bonusesClaimed.includes(1),
          say: L('Leo a aidé à mettre la table. Maman l’a vu.', 'Leo helped set the table. Mum noticed.', 'Leo hat beim Tischdecken geholfen. Mama hat es gesehen.', 'Leo hielp de tafel dekken. Mama heeft het gezien.'),
          next: L('Prends les 5 pièces.', 'Take the 5 coins.', 'Nimm die 5 Münzen.', 'Neem de 5 munten.') },
        { side: 'kiosk', look: coins('Leo'), say: L('5 pièces, pour quelque chose qui n’était sur aucune liste.', '5 coins, for something that wasn’t on any list.', '5 Münzen für etwas, das auf keiner Liste stand.', '5 munten, voor iets wat op geen enkele lijst stond.'),
          why: L('Un parent l’envoie depuis Admin, avec un petit mot.', 'A parent sends it from Admin, with a few words.', 'Ein Elternteil schickt sie aus Admin, mit ein paar Worten dazu.', 'Een ouder stuurt ze vanuit Admin, met enkele woorden erbij.') },
      ],
    },
    {
      id: 'listen', icon: '🦸', who: 'parent', title: L('Lancer un Super j’écoute', 'Start a Super listen', 'Ein Super Zuhören starten', 'Super luisteren starten'),
      used: () => running('listen')() || ticked(['leo-shoes'])(),
      steps: [
        { side: 'kiosk', at: () => labelled(w.heroLeo), done: () => dialog() !== null || running('listen')(),
          say: L('Leo n’avance pas ? Un super-héros l’aide, avec un compte à rebours.', 'Leo is stuck? A superhero helps, with a countdown.', 'Leo kommt nicht voran? Ein Superheld hilft, mit einem Countdown.', 'Zit Leo vast? Een superheld helpt, met een aftelklok.'),
          next: L('Touche 🦸 à côté de Leo.', 'Tap 🦸 next to Leo.', 'Tipp auf 🦸 neben Leo.', 'Tik op 🦸 naast Leo.') },
        { side: 'kiosk', at: () => { const d = dialog(); return d && (!withText('button', w['leo-shoes'], d) ? withText('button', w.listenName, d) : withText('button', `✅ ${w['leo-shoes']}`, d) ? start() : withText('button', w['leo-shoes'], d)) },
          done: running('listen'),
          say: L('Tu choisis le héros, les tâches et le temps.', 'You choose the hero, the tasks and the time.', 'Du wählst den Helden, die Aufgaben und die Zeit.', 'Je kiest de held, de taken en de tijd.'),
          next: L('Suis le cadre jaune.', 'Follow the yellow frame.', 'Folge dem gelben Rahmen.', 'Volg het gele kader.') },
        { side: 'kiosk', at: todo('Leo', ['leo-shoes']), done: () => !running('listen')(),
          say: L('C’est parti, le temps file !', 'Off you go, the clock is ticking!', 'Los geht’s, die Zeit läuft!', 'Hup, de klok loopt!'),
          next: L('Range vite les chaussures de Leo.', 'Quick, put Leo’s shoes away.', 'Schnell, räum Leos Schuhe weg.', 'Snel, ruim de schoenen van Leo op.') },
        { side: 'kiosk', say: L('Mission accomplie, avant la fin du temps.', 'Mission accomplished, with time to spare.', 'Mission erfüllt, rechtzeitig.', 'Missie geslaagd, met tijd over.'),
          why: L('Trop tard, cela aurait coûté 3 pièces.', 'Too late would have cost 3 coins.', 'Zu spät hätte 3 Münzen gekostet.', 'Te laat had 3 munten gekost.') },
      ],
    },
    {
      id: 'stop', icon: '✋', who: 'parent', title: L('Arrêter quelque chose avec Super stop', 'Stop something with Super stop', 'Etwas beenden mit Super Stopp', 'Met iets stoppen dankzij Super stop'),
      steps: [
        { side: 'kiosk', at: () => labelled(w.heroLeo), done: () => dialog() !== null || running('stop')(),
          say: L('La console est encore allumée. Plutôt que de crier…', 'The console is still on. Rather than shouting…', 'Die Konsole läuft immer noch. Statt zu schimpfen …', 'De console staat nog aan. In plaats van te roepen…'),
          next: L('Touche 🦸 à côté de Leo.', 'Tap 🦸 next to Leo.', 'Tipp auf 🦸 neben Leo.', 'Tik op 🦸 naast Leo.') },
        { side: 'kiosk', at: () => { const d = dialog(); if (!d) return null; const pick = [...d.querySelectorAll('select')][2]; return !pick ? withText('button', w.stopName, d) : pick.value ? start() : pick }, done: running('stop'),
          say: L('Super stop dit ce qui doit s’arrêter, et pour combien de temps.', 'Super stop says what has to stop, and for how long.', 'Super Stopp sagt, was aufhören soll und wie lange.', 'Super stop zegt wat moet stoppen, en hoelang het nog mag.'),
          next: L('Suis le cadre jaune.', 'Follow the yellow frame.', 'Folge dem gelben Rahmen.', 'Volg het gele kader.') },
        { side: 'kiosk', say: L('Personne ne peut arrêter ce compte à rebours.', 'Nobody can stop this countdown.', 'Diesen Countdown kann niemand anhalten.', 'Deze aftelklok kan niemand stoppen.'),
          why: L('À la fin, Leo dit lui-même s’il a tenu. Tricher coûte le double.', 'At the end Leo says himself whether he kept to it. Cheating costs double.', 'Am Ende sagt Leo selbst, ob er durchgehalten hat. Schummeln kostet doppelt.', 'Op het einde zegt Leo zelf of het gelukt is. Vals spelen kost dubbel.') },
      ],
    },
    {
      id: 'decide', icon: '🔔', title: L('Répondre à une demande', 'Answer a request', 'Eine Anfrage beantworten', 'Op een vraag antwoorden'),
      steps: [
        { side: 'admin', at: () => button(w['tabs.today']), done: () => hash() === '' || hash().startsWith('today'),
          say: L('Tu es le parent, sur ton téléphone.', 'You are the parent, on your phone.', 'Du bist der Elternteil, am Handy.', 'Je bent de ouder, op je gsm.'), next: L('Ouvre Aujourd’hui.', 'Open Today.', 'Öffne Heute.', 'Open Vandaag.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Ici attend tout ce que Kids-TaDa n’a pas voulu décider seul.', 'Here waits everything Kids-TaDa didn’t want to decide by itself.', 'Hier wartet alles, was Kids-TaDa nicht allein entscheiden wollte.', 'Hier wacht alles wat Kids-TaDa niet zelf wilde beslissen.'),
          why: L('Par exemple du temps Steam un jour où Leo n’a pas le droit de jouer.', 'For example Steam time on a day when Leo isn’t allowed to play.', 'Zum Beispiel Steam-Zeit an einem Tag, an dem Leo nicht spielen darf.', 'Bijvoorbeeld Steam-tijd op een dag dat Leo niet mag spelen.') },
      ],
    },
    {
      id: 'lists', icon: '📋', title: L('Écrire les listes de tâches', 'Write the task lists', 'Die Aufgabenlisten schreiben', 'De takenlijsten maken'),
      steps: [
        { side: 'admin', ...go('family', 'lists'), say: L('Les listes se préparent sur ton téléphone.', 'You prepare the lists on your phone.', 'Die Listen bereitest du am Handy vor.', 'Je maakt de lijsten op je gsm.'), next: L('Ouvre Famille, puis Listes.', 'Open Family, then Lists.', 'Öffne Familie, dann Listen.', 'Open Gezin, dan Lijsten.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Un nom, des jours, des tâches : c’est tout.', 'A name, the days, the tasks: that’s all.', 'Ein Name, die Tage, die Aufgaben: Das ist alles.', 'Een naam, de dagen, de taken: meer is het niet.'),
          why: L('L’écran du mur suit en moins d’une minute. Tu utilises Google Tasks ? Kids-TaDa peut lire tes listes.', 'The wall screen follows within a minute. You use Google Tasks? Kids-TaDa can read your lists.', 'Der Wandbildschirm folgt in weniger als einer Minute. Du nutzt Google Tasks? Kids-TaDa kann deine Listen lesen.', 'Het scherm aan de muur volgt binnen een minuut. Gebruik je Google Tasks? Kids-TaDa kan je lijsten lezen.') },
      ],
    },
    {
      id: 'limits', icon: '⏱️', title: L('Régler le temps d’écran de la semaine', 'Set the week’s screen time', 'Die Bildschirmzeit der Woche einstellen', 'De schermtijd van de week instellen'),
      steps: [
        { side: 'admin', ...go('family', 'screen', 'family-safety'), say: L('Tablette, PC et Steam se règlent au même endroit.', 'Tablet, PC and Steam are set in one place.', 'Tablet, PC und Steam stellst du an einem Ort ein.', 'Tablet, pc en Steam stel je op één plaats in.'), next: L('Ouvre Famille, Écrans, puis Family Safety.', 'Open Family, Screens, then Family Safety.', 'Öffne Familie, Bildschirm, dann Family Safety.', 'Open Gezin, Schermen, dan Family Safety.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Combien de temps, et entre quelles heures, pour chaque jour.', 'How long, and between which hours, for each day.', 'Wie lange und zwischen welchen Uhrzeiten, für jeden Tag.', 'Hoelang, en tussen welke uren, voor elke dag.'),
          why: L('Kids-TaDa l’écrit dans Microsoft Family Safety. Plus besoin d’ouvrir trois applications.', 'Kids-TaDa writes it into Microsoft Family Safety. No more opening three apps.', 'Kids-TaDa trägt es in Microsoft Family Safety ein. Drei Apps zu öffnen ist nicht mehr nötig.', 'Kids-TaDa schrijft het in Microsoft Family Safety. Je hoeft geen drie apps meer te openen.') },
      ],
    },
    {
      id: 'gifs', icon: '🎞️', title: L('Installer les GIFs qui félicitent', 'Set up the GIFs that say well done', 'Die GIFs zum Loben einrichten', 'De gifs instellen die proficiat zeggen'),
      used: () => demoGifs().connected || school.some(id => !!s().done[id]),
      steps: [
        { side: 'admin', ...go('family', 'gifs'),
          say: L('Une tâche cochée peut faire apparaître un GIF joyeux. Installons-les.', 'Ticking a task can bring up a cheerful GIF. Let’s set them up.', 'Eine abgehakte Aufgabe kann ein fröhliches GIF zeigen. Richten wir das ein.', 'Wie een taak afvinkt, kan een vrolijke gif te zien krijgen. Laten we ze instellen.'),
          next: L('Ouvre Famille, puis GIFs.', 'Open Family, then GIFs.', 'Öffne Familie, dann GIFs.', 'Open Gezin, dan Gifs.') },
        { side: 'admin', at: keyField, paste: 'demo-0000-0000', done: () => demoGifs().connected || !!keyField()?.value,
          say: L('Les GIFs viennent de Giphy. Ce site demande une clé, une seule fois.', 'The GIFs come from Giphy. That site asks for a key, just once.', 'Die GIFs kommen von Giphy. Die Seite verlangt einmalig einen Schlüssel.', 'De gifs komen van Giphy. Die site vraagt een sleutel, maar één keer.'),
          why: L('Chez toi, tu la crées gratuitement sur le site de Giphy, en environ 3 minutes.', 'At home, you create it for free on Giphy’s site, in about 3 minutes.', 'Zu Hause legst du ihn kostenlos auf der Seite von Giphy an, in etwa 3 Minuten.', 'Thuis maak je die gratis aan op de site van Giphy, in ongeveer 3 minuten.'),
          next: L('Touche le champ : une fausse clé s’y écrit.', 'Tap the field: a fake key fills in.', 'Tipp auf das Feld: Ein falscher Schlüssel wird eingetragen.', 'Tik op het veld: er verschijnt een valse sleutel.') },
        { side: 'admin', at: () => withText('main button', w.connect), done: () => demoGifs().connected,
          say: L('La clé est là.', 'The key is there.', 'Der Schlüssel ist da.', 'De sleutel staat er.'),
          next: L('Touche « Connecter ».', 'Tap “Connect”.', 'Tipp auf „Verbinden“.', 'Tik op “Verbinden”.') },
        { side: 'admin', look: () => all('main input').find(e => (e as HTMLInputElement).value.includes('cat'))?.closest('.card') ?? null,
          say: L('Connecté ! Ces mots disent quoi chercher pour Emma : ici, des chats mignons.', 'Connected! These words say what to look for, for Emma: here, cute cats.', 'Verbunden! Diese Wörter sagen, was für Emma gesucht wird: hier süße Katzen.', 'Verbonden! Deze woorden zeggen wat er voor Emma gezocht wordt: hier schattige katten.'),
          why: L('Chaque enfant a ses mots : foot, licornes, dinosaures…', 'Each child has their own words: football, unicorns, dinosaurs…', 'Jedes Kind hat eigene Wörter: Fußball, Einhörner, Dinosaurier …', 'Elk kind heeft eigen woorden: voetbal, eenhoorns, dinosaurussen…') },
        { side: 'admin', at: () => withText('main button', w.download), done: () => emmasGifs().some(id => !!gifStatus(id)),
          say: L('De nouveaux GIFs arrivent chaque nuit. Pour ne pas attendre, demande-les tout de suite.', 'New GIFs arrive every night. No need to wait: ask for some now.', 'Jede Nacht kommen neue GIFs. Du musst nicht warten: Hol dir gleich welche.', 'Elke nacht komen er nieuwe gifs. Maar je hoeft niet te wachten: vraag er nu enkele.'),
          next: L('Télécharge des GIFs pour Emma.', 'Download some GIFs for Emma.', 'Lade GIFs für Emma herunter.', 'Download enkele gifs voor Emma.') },
        { side: 'admin', at: () => withText('main button', w.loadPending), done: () => all('main .card img').length > 0 || demoGifs().pending.length === 0,
          say: L('Quatre GIFs sont arrivés. Emma n’en voit encore aucun.', 'Four GIFs have arrived. Emma can’t see any of them yet.', 'Vier GIFs sind da. Emma sieht noch keines davon.', 'Er zijn vier gifs aangekomen. Emma ziet er nog geen enkele van.'),
          next: L('Regarde-les d’abord.', 'Look at them first.', 'Schau sie dir zuerst an.', 'Bekijk ze eerst.') },
        { side: 'admin', at: () => cat(gifsOf('child1')[0], w.keep), done: () => gifStatus(gifsOf('child1')[0]) !== 'pending',
          say: L('Rien n’arrive sur l’écran du salon sans ton accord.', 'Nothing reaches the living room screen without your approval.', 'Nichts kommt ohne dein Okay auf den Bildschirm im Wohnzimmer.', 'Niets komt op het scherm in de woonkamer zonder jouw goedkeuring.'),
          next: L('Le chat qui danse te plaît ? Garde-le.', 'You like the dancing cat? Keep it.', 'Die tanzende Katze gefällt dir? Behalte sie.', 'Vind je de dansende kat leuk? Hou hem.') },
        { side: 'admin', at: () => cat(SCARY, w.discard), done: () => gifStatus(SCARY) !== 'pending',
          say: L('Celui-ci, avec ses fantômes, fait un peu peur.', 'This one, with its ghosts, is a little scary.', 'Dieses hier mit den Gespenstern ist etwas gruselig.', 'Deze, met zijn spoken, is een beetje eng.'),
          next: L('Refuse-le : Emma ne le verra jamais.', 'Turn it down: Emma will never see it.', 'Lehne es ab: Emma wird es nie sehen.', 'Weiger hem: Emma krijgt hem nooit te zien.') },
        { side: 'admin', at: () => withText('button.btn-main', w.keepAll) ?? withText('main button', w.keepAll), done: () => demoGifs().pending.length === 0,
          say: L('Les deux derniers sont très bien.', 'The last two are just fine.', 'Die letzten beiden sind völlig in Ordnung.', 'De laatste twee zijn prima.'),
          next: L('Garde-les d’un coup, puis confirme.', 'Keep them both at once, then confirm.', 'Behalte beide auf einmal und bestätige.', 'Hou ze allebei in één keer, en bevestig dan.') },
        { side: 'kiosk', at: todo('Emma', school), done: () => school.some(id => !!s().done[id]),
          before: { say: L('C’est prêt. Allons voir ce qu’Emma voit.', 'All set. Let’s see what Emma sees.', 'Fertig. Schauen wir, was Emma sieht.', 'Alles staat klaar. Laten we kijken wat Emma ziet.') },
          say: L('Emma a fini une tâche.', 'Emma has finished a task.', 'Emma hat eine Aufgabe geschafft.', 'Emma heeft een taak afgewerkt.'),
          next: L('Coche-la, et regarde bien !', 'Tick it off, and watch!', 'Hak sie ab und schau genau hin!', 'Vink ze af, en kijk!') },
        { side: 'kiosk', look: () => all('img[src^="data:image/svg"]')[0] ?? null,
          say: L('Bravo Emma ! Un des GIFs que tu as gardés s’affiche quelques secondes.', 'Well done Emma! One of the GIFs you kept shows for a few seconds.', 'Bravo Emma! Eines der GIFs, die du behalten hast, erscheint ein paar Sekunden lang.', 'Goed zo Emma! Een van de gifs die je gehouden hebt, is enkele seconden te zien.'),
          why: L('Coche une autre tâche pour en voir un autre.', 'Tick another task to see another one.', 'Hak noch eine Aufgabe ab, um ein anderes zu sehen.', 'Vink nog een taak af om er nog een te zien.') },
      ],
    },
    {
      id: 'stats', icon: '📊', title: L('Voir les progrès au fil des semaines', 'See the progress over the weeks', 'Die Fortschritte über Wochen ansehen', 'De vooruitgang over de weken zien'),
      steps: [
        { side: 'admin', ...go('family', 'stats'), say: L('Est-ce que ça marche ? Regardons les chiffres.', 'Does it work? Let’s look at the figures.', 'Klappt es? Schauen wir auf die Zahlen.', 'Werkt het? Laten we naar de cijfers kijken.'), next: L('Ouvre Famille, puis Stats.', 'Open Family, then Stats.', 'Öffne Familie, dann Statistik.', 'Open Gezin, dan Statistieken.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Tâches, pièces et temps de jeu, par semaine, par mois ou par an.', 'Tasks, coins and play time, by week, month or year.', 'Aufgaben, Münzen und Spielzeit, nach Woche, Monat oder Jahr.', 'Taken, munten en speeltijd, per week, maand of jaar.'),
          why: L('À Noël, chaque enfant a même le bilan de son année.', 'At Christmas, each child even gets a review of their year.', 'Zu Weihnachten bekommt jedes Kind sogar seinen Jahresrückblick.', 'Met Kerstmis krijgt elk kind zelfs een overzicht van zijn jaar.') },
      ],
    },
    {
      id: 'modules', icon: '🧩', title: L('Voir de quoi Kids-TaDa est fait', 'See what Kids-TaDa is made of', 'Sehen, woraus Kids-TaDa besteht', 'Zien waaruit Kids-TaDa bestaat'),
      steps: [
        { side: 'admin', ...go('system', 'modules'), say: L('Kids-TaDa est fait de modules, chacun dans son conteneur Docker.', 'Kids-TaDa is made of modules, each in its own Docker container.', 'Kids-TaDa besteht aus Modulen, jedes in seinem eigenen Docker-Container.', 'Kids-TaDa bestaat uit modules, elk in een eigen Docker-container.'), next: L('Ouvre Système, puis Modules.', 'Open System, then Modules.', 'Öffne System, dann Module.', 'Open Systeem, dan Modules.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Une carte par module : ce qui marche, et ce qui a besoin de toi.', 'One card per module: what works, and what needs you.', 'Eine Karte pro Modul: was läuft und was dich braucht.', 'Eén kaart per module: wat werkt, en wat jou nodig heeft.'),
          why: L('École, Steam ou scanner sont facultatifs. La personne qui gère le NAS les ajoute.', 'School, Steam or scanner are optional. Whoever runs the NAS adds them.', 'Schule, Steam oder Scanner sind freiwillig. Wer das NAS betreut, fügt sie hinzu.', 'School, Steam of scanner zijn optioneel. Wie de NAS beheert, voegt ze toe.') },
      ],
    },
  ]
}
