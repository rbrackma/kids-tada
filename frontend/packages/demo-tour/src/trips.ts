// The things to try in the demo, each a short walkthrough on the wall screen, in Admin or on both.
import { KIOSK_STATE, read, usedRewards, type Lang, type Side } from './shared'

type Text = Record<Lang, string>
const L = (fr: string, en: string, de: string): Text => ({ fr, en, de })

export type Step = {
  side: Side
  at?: () => Element | null // what to click: it gets a ring
  look?: () => Element | null // what just changed: it gets a second one
  done?: () => boolean // the step ends by itself; without it, a button ends it
  say: Text // what just happened, or where you are
  why?: Text // behind the scenes
  next?: Text // what to do now
  before?: { say: Text; why?: Text; look?: () => Element | null } // said on the other screen, before switching over
}
export type Trip = {
  id: string; icon: string; title: Text; steps: Step[]
  used?: () => boolean // the visitor has already done some of it: the family starts afresh first
}

/** Words and titles as the app shows them, so that a button can be found by its text. */
export type Words = Record<string, string>

type KioskState = {
  coins: Record<string, { balance: number }>; done: Record<string, string>; homeworkDone: string[]; gradesAcknowledged: string[]; bonusesClaimed: number[]
  screenTime: { listId: string; status: string }[]; countdowns: { mode: string; acknowledged: boolean; penaltyApplied: boolean }[]
}

export const ICE_CREAM = 3 // its number in the wall screen's fixtures

export function tripsFor(w: Words): Trip[] {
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
  const row = (title: string) => withText('li', title)

  const legos = ['leo-lego', 'leo-shoes', 'leo-plants']
  const evening = ['leo-pyjamas', 'leo-teeth-evening', 'leo-story']
  const school = ['emma-bag', 'emma-cat', 'emma-piano']

  return [
    {
      id: 'ice', icon: '🍦', title: L('Gagner une glace avec Papa', 'Earn an ice cream with Dad', 'Ein Eis mit Papa verdienen'),
      used: () => usedRewards().length > 0 || (s().coins.leo?.balance ?? 37) !== 37,
      steps: [
        { side: 'kiosk', at: todo('Leo', ['leo-lego']), look: coins('Leo'), done: ticked(['leo-lego']),
          say: L('Tu es Leo. Tu as 37 pièces, et la glace en coûte 40.', 'You are Leo. You have 37 coins, and the ice cream costs 40.', 'Du bist Leo. Du hast 37 Münzen, und das Eis kostet 40.'),
          next: L('Les Lego sont rangés ? Coche-les.', 'Lego tidied up? Tick it off.', 'Lego aufgeräumt? Hak es ab.') },
        { side: 'kiosk', at: todo('Leo', legos), look: coins('Leo'), done: ticked(legos),
          say: L('Une pièce gagnée ! Regarde en haut, le compte a monté.', 'You earned a coin! Look up there, the count went up.', 'Eine Münze verdient! Schau nach oben, die Zahl ist gestiegen.'),
          why: L('Le serveur de la maison a noté la tâche, l’heure et la pièce.', 'The server at home wrote down the task, the time and the coin.', 'Der Server zu Hause hat Aufgabe, Uhrzeit und Münze notiert.'),
          next: L('Finis la liste « Après l’école ».', 'Finish the “After school” list.', 'Mach die Liste „Nach der Schule“ fertig.') },
        { side: 'admin', ...go('family', 'incentives'),
          before: { look: () => withText('span.rounded-full', w.ice),
            say: L('40 pièces : la glace avec Papa passe au vert !', '40 coins: the ice cream with Dad turns green!', '40 Münzen: Das Eis mit Papa wird grün!'),
            why: L('Leo ne peut pas la prendre tout seul. C’est un parent qui la donne, sur son téléphone.', 'Leo can’t take it himself. A parent gives it, on their phone.', 'Leo kann es sich nicht selbst nehmen. Ein Elternteil gibt es ihm, am Handy.') },
          say: L('Maintenant tu es Papa, sur ton téléphone.', 'Now you are Dad, on your phone.', 'Jetzt bist du Papa, an deinem Handy.'),
          next: L('Ouvre Famille, puis Cadeaux.', 'Open Family, then Rewards.', 'Öffne Familie, dann Prämien.') },
        { side: 'admin', at: () => withText('button', w.use, row(w.ice) ?? undefined), done: () => usedRewards().includes(ICE_CREAM),
          say: L('La glace de Leo attend. Son prix est en vert : il a assez de pièces.', 'Leo’s ice cream is waiting. Its price is green: he has enough coins.', 'Leos Eis wartet. Der Preis ist grün: Er hat genug Münzen.'),
          next: L('Vous revenez du glacier ? Donne-la-lui.', 'Back from the ice cream parlour? Give it to him.', 'Zurück von der Eisdiele? Gib es ihm.') },
        { side: 'kiosk', look: coins('Leo'),
          before: { say: L('40 pièces sont parties, et la glace est notée dans « Utilisées aujourd’hui ».', '40 coins are gone, and the ice cream is noted under “Used today”.', '40 Münzen sind weg, und das Eis steht unter „Heute eingelöst“.'),
            why: L('Un clic de trop ? La flèche ↩ rend les pièces.', 'One tap too many? The ↩ arrow gives the coins back.', 'Einmal zu viel getippt? Der Pfeil ↩ gibt die Münzen zurück.') },
          say: L('Leo voit que ses pièces sont dépensées, et son prochain but : la boîte de Lego.', 'Leo sees that his coins are spent, and his next goal: the Lego set.', 'Leo sieht, dass seine Münzen ausgegeben sind, und sein nächstes Ziel: das Lego-Set.') },
      ],
    },
    {
      id: 'pc', icon: '💻', title: L('Gagner du temps d’ordinateur (Family Safety)', 'Earn computer time (Family Safety)', 'Computerzeit verdienen (Family Safety)'),
      steps: [
        { side: 'kiosk', at: todo('Leo', evening), done: ticked(evening),
          say: L('Quand Leo finit sa liste du soir, il gagne 20 minutes sur le PC.', 'When Leo finishes his evening list, he earns 20 minutes on the PC.', 'Wenn Leo seine Abendliste schafft, bekommt er 20 Minuten am PC.'),
          next: L('Coche les trois tâches du soir.', 'Tick the three evening tasks.', 'Hak die drei Abendaufgaben ab.') },
        { side: 'kiosk', at: card('Leo'), done: granted('leo-evening'),
          say: L('Liste finie : une carte bleue apparaît.', 'List finished: a blue card appears.', 'Liste fertig: Eine blaue Karte erscheint.'),
          next: L('Touche-la pour prendre les minutes.', 'Tap it to take the minutes.', 'Tipp sie an, um die Minuten zu nehmen.') },
        { side: 'kiosk', at: () => labelled(w.playtimeButton, column('Leo') ?? undefined), done: () => playtime() !== null,
          say: L('C’est fait, sans qu’un parent s’en occupe.', 'Done, without a parent lifting a finger.', 'Erledigt, ohne dass Eltern etwas tun müssen.'),
          why: L('Kids-TaDa a demandé à Microsoft Family Safety d’ajouter 20 minutes, puis a vérifié.', 'Kids-TaDa asked Microsoft Family Safety to add 20 minutes, then checked.', 'Kids-TaDa hat Microsoft Family Safety um 20 Minuten mehr gebeten und es dann geprüft.'),
          next: L('Touche 🎮 à côté de Leo.', 'Tap 🎮 next to Leo.', 'Tipp auf 🎮 neben Leo.') },
        { side: 'kiosk', at: () => playtime()?.parentElement?.querySelector('button') ?? null, done: () => playtime() === null,
          say: L('Le PC, Steam et la tablette : ce qui reste aujourd’hui, au même endroit.', 'PC, Steam and tablet: what is left today, all in one place.', 'PC, Steam und Tablet: was heute noch übrig ist, an einem Ort.'),
          next: L('Regarde, puis ferme.', 'Have a look, then close.', 'Schau es dir an und schließ das Fenster.') },
      ],
    },
    {
      id: 'choose', icon: '📱', title: L('Choisir où passer 30 minutes (Family Link)', 'Choose where to spend 30 minutes (Family Link)', 'Wählen, wofür 30 Minuten sind (Family Link)'),
      steps: [
        { side: 'kiosk', at: todo('Emma', school), done: ticked(school),
          say: L('Emma rentre de l’école. Sa liste rapporte 30 minutes de tablette.', 'Emma is back from school. Her list earns 30 minutes on the tablet.', 'Emma kommt aus der Schule. Ihre Liste bringt 30 Minuten am Tablet.'),
          next: L('Coche ses trois tâches.', 'Tick her three tasks.', 'Hak ihre drei Aufgaben ab.') },
        { side: 'kiosk', at: card('Emma'), done: granted('emma-school'),
          say: L('Cette fois, Emma a le choix.', 'This time, Emma can choose.', 'Diesmal darf Emma wählen.'),
          why: L('C’est un parent qui a choisi les applications proposées.', 'A parent picked the apps on offer.', 'Welche Apps zur Wahl stehen, hat ein Elternteil festgelegt.'),
          next: L('Minecraft, ou toute la tablette ?', 'Minecraft, or the whole tablet?', 'Minecraft oder das ganze Tablet?') },
        { side: 'kiosk', look: () => column('Emma')?.querySelector('.border-sky-500') ?? null,
          say: L('Les 30 minutes sont ajoutées dans Google Family Link.', 'The 30 minutes are added in Google Family Link.', 'Die 30 Minuten sind in Google Family Link gutgeschrieben.') },
      ],
    },
    {
      id: 'homework', icon: '📚', title: L('Faire un devoir', 'Do some homework', 'Eine Hausaufgabe machen'),
      steps: [
        { side: 'kiosk', at: () => inColumn('Emma', 'homework', col => withText('button:not([disabled])', w['hw-maths'], col)),
          done: () => withText('button', w.homeworkDone) !== null || s().homeworkDone.includes('hw-maths'),
          say: L('Les devoirs d’Emma viennent tout seuls de l’école, avec Pronote ou Schulmanager.', 'Emma’s homework comes straight from school, through Pronote or Schulmanager.', 'Emmas Hausaufgaben kommen direkt aus der Schule, über Pronote oder Schulmanager.'),
          next: L('Ouvre ses maths pour demain.', 'Open her maths for tomorrow.', 'Öffne ihre Mathe-Aufgabe für morgen.') },
        { side: 'kiosk', at: () => withText('button', w.homeworkDone), done: () => s().homeworkDone.includes('hw-maths'),
          say: L('Voilà le devoir en grand, lisible de loin.', 'Here it is, large enough to read from afar.', 'Hier steht sie groß, auch von Weitem lesbar.'),
          next: L('Fini ? Coche-le.', 'Finished? Tick it off.', 'Fertig? Hak sie ab.') },
        { side: 'kiosk', look: coins('Emma'),
          say: L('Un devoir fait, une pièce de plus.', 'Homework done, one more coin.', 'Hausaufgabe erledigt, eine Münze mehr.'),
          why: L('Le site de l’école n’est pas modifié : la coche reste à la maison.', 'The school’s site isn’t changed: the tick stays at home.', 'Auf der Seite der Schule ändert sich nichts: Der Haken bleibt zu Hause.') },
      ],
    },
    {
      id: 'ahead', icon: '🚀', title: L('Prendre de l’avance sur les devoirs', 'Get ahead with homework', 'Bei den Hausaufgaben vorarbeiten'),
      steps: [
        { side: 'kiosk', at: () => inColumn('Emma', 'homework', col => withText('button', w.seeAll, col)), done: () => withText('h2', w.homeworkMine) !== null,
          say: L('L’écran montre ce qui est à faire pour demain, pas plus.', 'The screen shows what is due tomorrow, no more.', 'Der Bildschirm zeigt, was bis morgen zu tun ist, mehr nicht.'),
          next: L('Ouvre tous les devoirs d’Emma.', 'Open all of Emma’s homework.', 'Öffne alle Hausaufgaben von Emma.') },
        { side: 'kiosk', at: () => all('button.bg-amber-400')[0] ?? null, done: () => withText('button', w['hw-science']) !== null,
          say: L('Un devoir fait en avance rapporte plus.', 'Homework done early earns more.', 'Vorarbeiten bringt mehr Münzen.'),
          next: L('Touche le bouton jaune.', 'Tap the yellow button.', 'Tipp auf den gelben Knopf.') },
        { side: 'kiosk', look: () => withText('button', w['hw-science']),
          say: L('Voilà la suite. Emma décide si elle s’y met ce soir.', 'Here is what comes next. Emma decides whether to start tonight.', 'Das kommt als Nächstes. Emma entscheidet, ob sie heute damit anfängt.') },
      ],
    },
    {
      id: 'grade', icon: '🌟', title: L('Fêter une bonne note', 'Celebrate a good grade', 'Eine gute Note feiern'),
      steps: [
        { side: 'kiosk', at: () => inColumn('Emma', 'homework', col => withText('button', '17/20', col)), done: () => s().gradesAcknowledged.includes('grade-maths'),
          say: L('Une bonne note vient d’arriver de l’école.', 'A good grade has just come in from school.', 'Eine gute Note ist gerade aus der Schule gekommen.'),
          next: L('Touche le 17/20 en maths.', 'Tap the 17/20 in maths.', 'Tipp auf die 17/20 in Mathe.') },
        { side: 'kiosk', look: coins('Emma'), say: L('Bravo Emma : 2 pièces de plus !', 'Well done Emma: 2 more coins!', 'Bravo Emma: 2 Münzen mehr!'),
          why: L('Les parents règlent à partir de quelle note, et combien de pièces.', 'Parents set which grades count, and how many coins they bring.', 'Ab welcher Note es wie viele Münzen gibt, stellen die Eltern ein.') },
      ],
    },
    {
      id: 'bonus', icon: '⭐', title: L('Recevoir un bonus surprise', 'Get a surprise bonus', 'Einen Überraschungsbonus bekommen'),
      steps: [
        { side: 'kiosk', at: () => all('button.animate-pulse', column('Leo') ?? undefined).find(e => e.className.includes('yellow')) ?? null, done: () => s().bonusesClaimed.includes(1),
          say: L('Leo a aidé à mettre la table. Maman l’a vu.', 'Leo helped set the table. Mum noticed.', 'Leo hat beim Tischdecken geholfen. Mama hat es gesehen.'),
          next: L('Prends les 5 pièces.', 'Take the 5 coins.', 'Nimm die 5 Münzen.') },
        { side: 'kiosk', look: coins('Leo'), say: L('5 pièces, pour quelque chose qui n’était sur aucune liste.', '5 coins, for something that wasn’t on any list.', '5 Münzen für etwas, das auf keiner Liste stand.'),
          why: L('Un parent l’envoie depuis Admin, avec un petit mot.', 'A parent sends it from Admin, with a few words.', 'Ein Elternteil schickt sie aus Admin, mit ein paar Worten dazu.') },
      ],
    },
    {
      id: 'listen', icon: '🦸', title: L('Lancer un Super j’écoute', 'Start a Super listen', 'Ein Super Zuhören starten'),
      used: () => running('listen')() || ticked(['leo-shoes'])(),
      steps: [
        { side: 'kiosk', at: () => labelled(w.heroLeo), done: () => dialog() !== null || running('listen')(),
          say: L('Leo n’avance pas ? Un super-héros l’aide, avec un compte à rebours.', 'Leo is stuck? A superhero helps, with a countdown.', 'Leo kommt nicht voran? Ein Superheld hilft, mit einem Countdown.'),
          next: L('Touche 🦸 à côté de Leo.', 'Tap 🦸 next to Leo.', 'Tipp auf 🦸 neben Leo.') },
        { side: 'kiosk', at: () => { const d = dialog(); return d && (!withText('button', w['leo-shoes'], d) ? withText('button', w.listenName, d) : withText('button', `✅ ${w['leo-shoes']}`, d) ? start() : withText('button', w['leo-shoes'], d)) },
          done: running('listen'),
          say: L('Tu choisis le héros, les tâches et le temps.', 'You choose the hero, the tasks and the time.', 'Du wählst den Helden, die Aufgaben und die Zeit.'),
          next: L('Suis le cadre jaune.', 'Follow the yellow frame.', 'Folge dem gelben Rahmen.') },
        { side: 'kiosk', at: todo('Leo', ['leo-shoes']), done: () => !running('listen')(),
          say: L('C’est parti, le temps file !', 'Off you go, the clock is ticking!', 'Los geht’s, die Zeit läuft!'),
          next: L('Range vite les chaussures de Leo.', 'Quick, put Leo’s shoes away.', 'Schnell, räum Leos Schuhe weg.') },
        { side: 'kiosk', say: L('Mission accomplie, avant la fin du temps.', 'Mission accomplished, with time to spare.', 'Mission erfüllt, rechtzeitig.'),
          why: L('Trop tard, cela aurait coûté 3 pièces.', 'Too late would have cost 3 coins.', 'Zu spät hätte 3 Münzen gekostet.') },
      ],
    },
    {
      id: 'stop', icon: '✋', title: L('Arrêter quelque chose avec Super stop', 'Stop something with Super stop', 'Etwas beenden mit Super Stopp'),
      steps: [
        { side: 'kiosk', at: () => labelled(w.heroLeo), done: () => dialog() !== null || running('stop')(),
          say: L('La console est encore allumée. Plutôt que de crier…', 'The console is still on. Rather than shouting…', 'Die Konsole läuft immer noch. Statt zu schimpfen …'),
          next: L('Touche 🦸 à côté de Leo.', 'Tap 🦸 next to Leo.', 'Tipp auf 🦸 neben Leo.') },
        { side: 'kiosk', at: () => { const d = dialog(); if (!d) return null; const pick = [...d.querySelectorAll('select')][2]; return !pick ? withText('button', w.stopName, d) : pick.value ? start() : pick }, done: running('stop'),
          say: L('Super stop dit ce qui doit s’arrêter, et pour combien de temps.', 'Super stop says what has to stop, and for how long.', 'Super Stopp sagt, was aufhören soll und wie lange.'),
          next: L('Suis le cadre jaune.', 'Follow the yellow frame.', 'Folge dem gelben Rahmen.') },
        { side: 'kiosk', say: L('Personne ne peut arrêter ce compte à rebours.', 'Nobody can stop this countdown.', 'Diesen Countdown kann niemand anhalten.'),
          why: L('À la fin, Leo dit lui-même s’il a tenu. Tricher coûte le double.', 'At the end Leo says himself whether he kept to it. Cheating costs double.', 'Am Ende sagt Leo selbst, ob er durchgehalten hat. Schummeln kostet doppelt.') },
      ],
    },
    {
      id: 'decide', icon: '🔔', title: L('Répondre à une demande', 'Answer a request', 'Eine Anfrage beantworten'),
      steps: [
        { side: 'admin', at: () => button(w['tabs.today']), done: () => hash() === '' || hash().startsWith('today'),
          say: L('Tu es le parent, sur ton téléphone.', 'You are the parent, on your phone.', 'Du bist der Elternteil, am Handy.'), next: L('Ouvre Aujourd’hui.', 'Open Today.', 'Öffne Heute.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Ici attend tout ce que Kids-TaDa n’a pas voulu décider seul.', 'Here waits everything Kids-TaDa didn’t want to decide by itself.', 'Hier wartet alles, was Kids-TaDa nicht allein entscheiden wollte.'),
          why: L('Par exemple du temps Steam un jour où Leo n’a pas le droit de jouer.', 'For example Steam time on a day when Leo isn’t allowed to play.', 'Zum Beispiel Steam-Zeit an einem Tag, an dem Leo nicht spielen darf.') },
      ],
    },
    {
      id: 'lists', icon: '📋', title: L('Écrire les listes de tâches', 'Write the task lists', 'Die Aufgabenlisten schreiben'),
      steps: [
        { side: 'admin', ...go('family', 'lists'), say: L('Les listes se préparent sur ton téléphone.', 'You prepare the lists on your phone.', 'Die Listen bereitest du am Handy vor.'), next: L('Ouvre Famille, puis Listes.', 'Open Family, then Lists.', 'Öffne Familie, dann Listen.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Un nom, des jours, des tâches : c’est tout.', 'A name, the days, the tasks: that’s all.', 'Ein Name, die Tage, die Aufgaben: Das ist alles.'),
          why: L('L’écran du mur suit en moins d’une minute. Tu utilises Google Tasks ? Kids-TaDa peut lire tes listes.', 'The wall screen follows within a minute. You use Google Tasks? Kids-TaDa can read your lists.', 'Der Wandbildschirm folgt in weniger als einer Minute. Du nutzt Google Tasks? Kids-TaDa kann deine Listen lesen.') },
      ],
    },
    {
      id: 'limits', icon: '⏱️', title: L('Régler le temps d’écran de la semaine', 'Set the week’s screen time', 'Die Bildschirmzeit der Woche einstellen'),
      steps: [
        { side: 'admin', ...go('family', 'screen', 'family-safety'), say: L('Tablette, PC et Steam se règlent au même endroit.', 'Tablet, PC and Steam are set in one place.', 'Tablet, PC und Steam stellst du an einem Ort ein.'), next: L('Ouvre Famille, Écrans, puis Family Safety.', 'Open Family, Screens, then Family Safety.', 'Öffne Familie, Bildschirm, dann Family Safety.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Combien de temps, et entre quelles heures, pour chaque jour.', 'How long, and between which hours, for each day.', 'Wie lange und zwischen welchen Uhrzeiten, für jeden Tag.'),
          why: L('Kids-TaDa l’écrit dans Microsoft Family Safety. Plus besoin d’ouvrir trois applications.', 'Kids-TaDa writes it into Microsoft Family Safety. No more opening three apps.', 'Kids-TaDa trägt es in Microsoft Family Safety ein. Drei Apps zu öffnen ist nicht mehr nötig.') },
      ],
    },
    {
      id: 'gifs', icon: '🎞️', title: L('Choisir les GIFs qui félicitent', 'Pick the GIFs that say well done', 'Die GIFs zum Loben aussuchen'),
      steps: [
        { side: 'admin', ...go('family', 'gifs'), say: L('Une tâche cochée fait apparaître un GIF.', 'Ticking a task brings up a GIF.', 'Eine abgehakte Aufgabe zeigt ein GIF.'), next: L('Ouvre Famille, puis GIFs.', 'Open Family, then GIFs.', 'Öffne Familie, dann GIFs.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Aucun GIF n’arrive à l’écran sans ton accord.', 'No GIF reaches the screen without your approval.', 'Kein GIF kommt ohne dein Okay auf den Bildschirm.'),
          why: L('Tu donnes les sujets que ton enfant aime, chats ou foot, et Kids-TaDa en propose.', 'You give the topics your child loves, cats or football, and Kids-TaDa suggests some.', 'Du nennst Themen, die dein Kind mag, Katzen oder Fußball, und Kids-TaDa schlägt welche vor.') },
      ],
    },
    {
      id: 'stats', icon: '📊', title: L('Voir les progrès au fil des semaines', 'See the progress over the weeks', 'Die Fortschritte über Wochen ansehen'),
      steps: [
        { side: 'admin', ...go('family', 'stats'), say: L('Est-ce que ça marche ? Regardons les chiffres.', 'Does it work? Let’s look at the figures.', 'Klappt es? Schauen wir auf die Zahlen.'), next: L('Ouvre Famille, puis Stats.', 'Open Family, then Stats.', 'Öffne Familie, dann Statistik.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Tâches, pièces et temps de jeu, par semaine, par mois ou par an.', 'Tasks, coins and play time, by week, month or year.', 'Aufgaben, Münzen und Spielzeit, nach Woche, Monat oder Jahr.'),
          why: L('À Noël, chaque enfant a même le bilan de son année.', 'At Christmas, each child even gets a review of their year.', 'Zu Weihnachten bekommt jedes Kind sogar seinen Jahresrückblick.') },
      ],
    },
    {
      id: 'modules', icon: '🧩', title: L('Voir de quoi Kids-TaDa est fait', 'See what Kids-TaDa is made of', 'Sehen, woraus Kids-TaDa besteht'),
      steps: [
        { side: 'admin', ...go('system', 'modules'), say: L('Kids-TaDa est fait de modules, chacun dans son conteneur Docker.', 'Kids-TaDa is made of modules, each in its own Docker container.', 'Kids-TaDa besteht aus Modulen, jedes in seinem eigenen Docker-Container.'), next: L('Ouvre Système, puis Modules.', 'Open System, then Modules.', 'Öffne System, dann Module.') },
        { side: 'admin', look: () => all('main .card')[0] ?? null,
          say: L('Une carte par module : ce qui marche, et ce qui a besoin de toi.', 'One card per module: what works, and what needs you.', 'Eine Karte pro Modul: was läuft und was dich braucht.'),
          why: L('École, Steam ou scanner sont facultatifs. La personne qui gère le NAS les ajoute.', 'School, Steam or scanner are optional. Whoever runs the NAS adds them.', 'Schule, Steam oder Scanner sind freiwillig. Wer das NAS betreut, fügt sie hinzu.') },
      ],
    },
  ]
}
