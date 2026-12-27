// The made-up household of the public demo (ADR-0058): two sample children, Emma and Leo, with
// chores, school data, rewards and a running Super j'écoute. Names, tasks and grades are all
// invented; nothing here comes from a real family.
//
// Household data (task titles, subjects, reward names) is never translated on a real kiosk —
// it is whatever the parents typed. The demo writes it in the visitor's language instead, so
// a visitor reads the whole screen in one language.
import type { Language } from '@kids-tada/i18n'

export type Text = Record<Language, string>

export const EMMA = 'emma'
export const LEO = 'leo'

export const CHILDREN = [
  { id: EMMA, name: 'Emma', color: '#8e24aa' },
  { id: LEO, name: 'Leo', color: '#0288d1' },
]

// ─── Chores (one Google Tasks list per section) ──────────────────────────────

export type DemoList = { id: string; childId: string; label: Text; tasks: { id: string; title: Text }[] }

export const LISTS: DemoList[] = [
  {
    id: 'emma-morning', childId: EMMA,
    label: { fr: 'Matin', en: 'Morning', de: 'Morgen', nl: 'Ochtend' },
    tasks: [
      { id: 'emma-teeth', title: { fr: 'Se brosser les dents', en: 'Brush your teeth', de: 'Zähne putzen', nl: 'Tanden poetsen' } },
      { id: 'emma-dressed', title: { fr: "S'habiller", en: 'Get dressed', de: 'Anziehen', nl: 'Aankleden' } },
      { id: 'emma-bed', title: { fr: 'Faire son lit', en: 'Make your bed', de: 'Bett machen', nl: 'Je bed opmaken' } },
    ],
  },
  {
    id: 'emma-school', childId: EMMA,
    label: { fr: "Après l'école", en: 'After school', de: 'Nach der Schule', nl: 'Na school' },
    tasks: [
      { id: 'emma-bag', title: { fr: 'Vider son cartable', en: 'Unpack your school bag', de: 'Schulranzen auspacken', nl: 'Je boekentas leegmaken' } },
      { id: 'emma-cat', title: { fr: 'Nourrir le chat', en: 'Feed the cat', de: 'Die Katze füttern', nl: 'De kat eten geven' } },
      { id: 'emma-piano', title: { fr: 'Piano, 15 min', en: 'Piano practice, 15 min', de: 'Klavier üben, 15 Min.', nl: 'Piano oefenen, 15 min' } },
    ],
  },
  {
    id: 'emma-evening', childId: EMMA,
    label: { fr: 'Soir', en: 'Evening', de: 'Abend', nl: 'Avond' },
    tasks: [
      { id: 'emma-shower', title: { fr: 'Douche', en: 'Shower', de: 'Duschen', nl: 'Douchen' } },
      { id: 'emma-clothes', title: { fr: 'Préparer ses habits pour demain', en: "Lay out tomorrow's clothes", de: 'Kleidung für morgen bereitlegen', nl: 'Je kleren voor morgen klaarleggen' } },
      { id: 'emma-read', title: { fr: 'Lire 20 min', en: 'Read for 20 min', de: '20 Min. lesen', nl: '20 min lezen' } },
    ],
  },
  {
    id: 'leo-morning', childId: LEO,
    label: { fr: 'Matin', en: 'Morning', de: 'Morgen', nl: 'Ochtend' },
    tasks: [
      { id: 'leo-teeth', title: { fr: 'Se brosser les dents', en: 'Brush your teeth', de: 'Zähne putzen', nl: 'Tanden poetsen' } },
      { id: 'leo-dressed', title: { fr: "S'habiller", en: 'Get dressed', de: 'Anziehen', nl: 'Aankleden' } },
      { id: 'leo-plate', title: { fr: "Mettre son bol dans l'évier", en: 'Put your bowl in the sink', de: 'Schüssel in die Spüle stellen', nl: 'Je kommetje in de gootsteen zetten' } },
    ],
  },
  {
    id: 'leo-afternoon', childId: LEO,
    label: { fr: "Après l'école", en: 'After school', de: 'Nach der Schule', nl: 'Na school' },
    tasks: [
      { id: 'leo-shoes', title: { fr: 'Ranger ses chaussures', en: 'Put your shoes away', de: 'Schuhe wegräumen', nl: 'Je schoenen opruimen' } },
      { id: 'leo-lego', title: { fr: 'Ranger les Lego', en: 'Tidy up the Lego', de: 'Lego aufräumen', nl: 'De Lego opruimen' } },
      { id: 'leo-plants', title: { fr: 'Arroser les plantes', en: 'Water the plants', de: 'Pflanzen gießen', nl: 'De planten water geven' } },
    ],
  },
  {
    id: 'leo-evening', childId: LEO,
    label: { fr: 'Soir', en: 'Evening', de: 'Abend', nl: 'Avond' },
    tasks: [
      { id: 'leo-pyjamas', title: { fr: 'Mettre son pyjama', en: 'Put your pyjamas on', de: 'Schlafanzug anziehen', nl: 'Je pyjama aandoen' } },
      { id: 'leo-teeth-evening', title: { fr: 'Se brosser les dents', en: 'Brush your teeth', de: 'Zähne putzen', nl: 'Tanden poetsen' } },
      { id: 'leo-story', title: { fr: "Choisir l'histoire du soir", en: 'Pick a bedtime story', de: 'Gute-Nacht-Geschichte aussuchen', nl: 'Een verhaaltje kiezen' } },
    ],
  },
]

/** Ticked before the visitor arrives, at this time today (or just before now, for an early visitor). */
export const DONE_AT_START: Record<string, string> = {
  'emma-teeth': '07:12', 'emma-dressed': '07:18', 'emma-bed': '07:25',
  'leo-teeth': '07:08', 'leo-dressed': '07:15', 'leo-plate': '07:31',
}

// ─── Coins, rewards, bonuses ─────────────────────────────────────────────────

export const START_COINS: Record<string, { balance: number; gained: number; lost: number }> = {
  [EMMA]: { balance: 168, gained: 4, lost: 0 },
  [LEO]: { balance: 37, gained: 3, lost: 0 } // three ticks away from his ice cream,
}

export const REWARDS: { id: number; childId: string; title: Text; cost: number }[] = [
  { id: 1, childId: EMMA, title: { fr: 'Cinéma 🎬', en: 'Cinema 🎬', de: 'Kino 🎬', nl: 'Cinema 🎬' }, cost: 200 },
  { id: 2, childId: EMMA, title: { fr: 'Soirée pyjama 🏕️', en: 'Sleepover 🏕️', de: 'Übernachtungsparty 🏕️', nl: 'Slaapfeestje 🏕️' }, cost: 350 },
  { id: 3, childId: LEO, title: { fr: 'Une glace avec Papa en ville 🍦', en: 'Ice cream with Dad in town 🍦', de: 'Ein Eis mit Papa in der Stadt 🍦', nl: 'Een ijsje met papa in de stad 🍦' }, cost: 40 },
  { id: 4, childId: LEO, title: { fr: 'Boîte de Lego 🧱', en: 'Lego set 🧱', de: 'Lego-Set 🧱', nl: 'Doos Lego 🧱' }, cost: 150 },
]

export const BONUSES: { id: number; childId: string; amount: number; timeBand: string; message: Text }[] = [
  {
    id: 1, childId: LEO, amount: 5, timeBand: '12:00',
    message: { fr: 'tu as aidé à mettre la table', en: 'you helped set the table', de: 'du hast beim Tischdecken geholfen', nl: 'je hebt geholpen om de tafel te dekken' },
  },
]

// ─── Screen time earned by finishing a list (ADR-0046, ADR-0048) ─────────────

export type ScreenTimeRule = {
  listId: string; provider: 'family_link' | 'steam' | 'family_safety'; minutes: number; device: string; app: string | null
  appChoices: { package: string; label: string }[]; offerWholeDevice: boolean
}

export const SCREEN_TIME_RULES: ScreenTimeRule[] = [
  {
    listId: 'emma-school', provider: 'family_link', minutes: 30, device: 'Tablet', app: null,
    appChoices: [{ package: 'demo.minecraft', label: 'Minecraft' }, { package: 'demo.duolingo', label: 'Duolingo' }],
    offerWholeDevice: true,
  },
  { listId: 'leo-morning', provider: 'family_link', minutes: 20, device: 'Tablet', app: null, appChoices: [], offerWholeDevice: false },
  { listId: 'leo-afternoon', provider: 'steam', minutes: 15, device: 'Steam', app: 'Rocket League', appChoices: [], offerWholeDevice: false },
  { listId: 'leo-evening', provider: 'family_safety', minutes: 20, device: 'PC', app: null, appChoices: [], offerWholeDevice: false },
]

/** Already earned before the visitor arrives: Leo finished his morning and asked for it. */
// Already added to the tablet's time when the demo opens: what a finished list looks like.
export const SCREEN_TIME_AT_START: { listId: string; status: 'granted' }[] = [{ listId: 'leo-morning', status: 'granted' }]

// ─── Super stop / Super j'écoute (ADR-0047) ──────────────────────────────────

export const SUPER_STOP_OPTIONS: { childId: string; label: Text }[] = [
  { childId: EMMA, label: { fr: 'la tablette', en: 'the tablet', de: 'das Tablet', nl: 'de tablet' } },
  { childId: EMMA, label: { fr: 'la télé', en: 'the TV', de: 'den Fernseher', nl: 'de tv' } },
  { childId: LEO, label: { fr: 'les jeux vidéo', en: 'video games', de: 'die Videospiele', nl: 'de videogames' } },
  { childId: LEO, label: { fr: 'la télé', en: 'the TV', de: 'den Fernseher', nl: 'de tv' } },
]

/** Running on the product page's picture only, where nobody is being guided: Leo has 12 minutes to tidy up. */
export const LISTEN_AT_START = {
  childId: LEO, minutes: 12, penalty: 3,
  taskIds: ['leo-shoes', 'leo-lego'],
  extras: [{ fr: 'Ramener le panier à linge', en: 'Bring the laundry basket down', de: 'Den Wäschekorb runterbringen', nl: 'De wasmand naar beneden brengen' }] as Text[],
}

// ─── School: timetable, homework, grades (Pronote-like, Emma only) ───────────

type Subject = { name: Text; color: string }
const S = {
  maths: { name: { fr: 'Mathématiques', en: 'Maths', de: 'Mathematik', nl: 'Wiskunde' }, color: '#1e88e5' },
  english: { name: { fr: 'Anglais', en: 'English', de: 'Englisch', nl: 'Engels' }, color: '#e53935' },
  french: { name: { fr: 'Français', en: 'French', de: 'Französisch', nl: 'Frans' }, color: '#fbc02d' },
  history: { name: { fr: 'Histoire-Géo', en: 'History', de: 'Geschichte', nl: 'Geschiedenis' }, color: '#fb8c00' },
  science: { name: { fr: 'SVT', en: 'Science', de: 'Biologie', nl: 'Biologie' }, color: '#43a047' },
  pe: { name: { fr: 'EPS', en: 'PE', de: 'Sport', nl: 'LO' }, color: '#8d6e63' },
  music: { name: { fr: 'Musique', en: 'Music', de: 'Musik', nl: 'Muziek' }, color: '#ec407a' },
} satisfies Record<string, Subject>

export type DemoLesson = { subject: Subject; start: string; end: string; room: string; canceled?: boolean }

export const TIMETABLE_TODAY: DemoLesson[] = [
  { subject: S.maths, start: '08:30', end: '09:25', room: 'B12' },
  { subject: S.english, start: '09:30', end: '10:25', room: 'B12' },
  { subject: S.history, start: '10:40', end: '11:35', room: 'C03' },
  { subject: S.science, start: '13:30', end: '14:25', room: 'Lab 2' },
  { subject: S.pe, start: '14:30', end: '15:25', room: 'Gym', canceled: true },
  { subject: S.music, start: '15:30', end: '16:25', room: 'A01' },
]

export const TIMETABLE_NEXT: DemoLesson[] = [
  { subject: S.french, start: '08:30', end: '09:25', room: 'B12' },
  { subject: S.maths, start: '09:30', end: '10:25', room: 'B12' },
  { subject: S.science, start: '10:40', end: '11:35', room: 'Lab 2' },
  { subject: S.english, start: '13:30', end: '14:25', room: 'B12' },
  { subject: S.pe, start: '14:30', end: '16:25', room: 'Gym' },
]

export type DemoHomework = { id: string; subject: Subject; text: Text; dueInDays: number; doneAtStart?: boolean; links?: string[] }

/** La Fontaine's fable sung for children (« Le Monde de Mino » on YouTube): what a teacher's link looks like. */
export const FABLE_SONG = 'https://www.youtube.com/watch?v=ESTXYthsSlw'

export const HOMEWORK: DemoHomework[] = [
  {
    id: 'hw-history', subject: S.history, dueInDays: 0, doneAtStart: true,
    text: { fr: 'Lire le chapitre 3', en: 'Read chapter 3', de: 'Kapitel 3 lesen', nl: 'Hoofdstuk 3 lezen' },
  },
  {
    id: 'hw-maths', subject: S.maths, dueInDays: 1,
    text: { fr: 'Exercices 4 et 5 page 82', en: 'Exercises 4 and 5, page 82', de: 'Aufgaben 4 und 5, Seite 82', nl: 'Oefeningen 4 en 5, pagina 82' },
  },
  {
    id: 'hw-french', subject: S.french, dueInDays: 1,
    text: { fr: 'Apprendre « Le Corbeau et le Renard », en chanson', en: 'Learn “Le Corbeau et le Renard”, as a song', de: '„Le Corbeau et le Renard“ lernen, als Lied', nl: '“Le Corbeau et le Renard” leren, als liedje' },
    links: [FABLE_SONG],
  },
  {
    id: 'hw-science', subject: S.science, dueInDays: 3,
    text: { fr: "Apporter une feuille d'arbre pour l'herbier", en: 'Bring a tree leaf for the herbarium', de: 'Ein Baumblatt für das Herbarium mitbringen', nl: 'Een boomblad meebrengen voor het herbarium' },
  },
  {
    id: 'hw-english', subject: S.english, dueInDays: 4,
    text: { fr: 'Vocabulaire, liste 6', en: 'Vocabulary, list 6', de: 'Vokabeln, Liste 6', nl: 'Woordenschat, lijst 6' },
  },
]

/** Homework due by tomorrow is always shown; the child can reveal up to this many days more. */
export const HOMEWORK_MAX_EXTRA_DAYS = 5
/** Coins for homework done ahead of time (revealed beyond tomorrow). */
export const HOMEWORK_AHEAD_COINS = 2

export const GRADES: { id: string; subject: Subject; value: number; outOf: number; coins: number; daysAgo: number }[] = [
  { id: 'grade-maths', subject: S.maths, value: 17, outOf: 20, coins: 2, daysAgo: 1 },
  { id: 'grade-english', subject: S.english, value: 18.5, outOf: 20, coins: 3, daysAgo: 2 },
]
