// What stands around the two public demos: the bar with the two big buttons, the numbered list of things to try, and the
// walkthrough. Plain DOM beside the app, so the wall screen and Admin get exactly the same one, and the app stays untouched.
import { read, resetFamily, write, type Lang, type Side } from './shared'
import { startedBy, tripsFor, type Step, type Trip, type Words } from './trips'

const GUIDE = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/get-started.md'
const REPO = 'https://github.com/rbrackma/kids-tada'
const NOW = 'kids_tada_tour_now'
const SEEN = 'kids_tada_tour_seen'
const LAST_SIDE = 'kids_tada_tour_last_side'
const WELCOMED = 'kids_tada_tour_welcomed'
// Drawn, not emoji: Windows shows an emoji flag as two letters.
const FLAG = (bands: string) => `<svg viewBox="0 0 60 40" aria-hidden="true">${bands}</svg>`
const LANGS: { id: Lang; name: string; flag: string }[] = [
  { id: 'fr', name: 'Français', flag: FLAG('<path fill="#fff" d="M0 0h60v40H0z"/><path fill="#0055a4" d="M0 0h20v40H0z"/><path fill="#ef4135" d="M40 0h20v40H40z"/>') },
  { id: 'en', name: 'English', flag: FLAG('<path fill="#012169" d="M0 0h60v40H0z"/><path d="M0 0l60 40M60 0L0 40" stroke="#fff" stroke-width="8"/><path d="M0 0l60 40M60 0L0 40" stroke="#c8102e" stroke-width="3"/><path d="M30 0v40M0 20h60" stroke="#fff" stroke-width="13"/><path d="M30 0v40M0 20h60" stroke="#c8102e" stroke-width="8"/>') },
  { id: 'de', name: 'Deutsch', flag: FLAG('<path d="M0 0h60v14H0z"/><path fill="#d00" d="M0 13.3h60v14H0z"/><path fill="#ffce00" d="M0 26.7h60V40H0z"/>') },
  { id: 'nl', name: 'Nederlands', flag: FLAG('<path fill="#fff" d="M0 0h60v40H0z"/><path fill="#ae1c28" d="M0 0h60v13.3H0z"/><path fill="#21468b" d="M0 26.7h60V40H0z"/>') },
]

const TEXTS = {
  fr: {
    demo: 'Démo : une famille inventée. Rien ne quitte ton navigateur.', kiosk: 'sur une tablette dans ton salon', admin: 'sur ton téléphone',
    home: 'Retour au site', what: 'Que veux-tu essayer ?', language: 'Langue', again: 'Recommencer', install: 'L’installer chez soi',
    hello: 'Bienvenue chez Emma et Leo !', left: 'À gauche, ce que les enfants voient : l’écran du salon.', right: 'À droite, ce que toi, parent, tu vois : Admin, sur ton téléphone.',
    any: 'Tu passes de l’un à l’autre quand tu veux, avec ces deux grands boutons.', show: 'Montre-moi quoi essayer', alone: 'Je regarde seul',
    list: 'Choisis une histoire : je te guide pas à pas. Tu ne sais pas où commencer ? Prends la première.', first: 'Commence ici', seen: '{n} sur {all} déjà vues', bravo: 'Bravo, c’est vu !',
    behind: 'En coulisses', go: 'Continuer', next: 'Et ensuite ?', skip: 'Passer', stop: 'Arrêter la visite', close: 'Fermer', step: 'Étape {n} sur {all}',
    here: 'Tu es ici', now: 'Te voilà sur', child: 'L’enfant commence', childText: 'sur l’écran du salon', parent: 'Le parent commence', parentText: 'dans Admin, ou devant l’écran du salon', tours: 'Pour commencer : fais le tour',
    toAdmin: 'Passer sur ton téléphone', toKiosk: 'Retourner à l’écran du salon', over: 'La suite se passe de l’autre côté.',
  },
  en: {
    demo: 'Demo: a made-up family. Nothing leaves your browser.', kiosk: 'on a tablet in your living room', admin: 'on your phone',
    home: 'Back to the site', what: 'What do you want to try?', language: 'Language', again: 'Start over', install: 'Install it at home',
    hello: 'Welcome to Emma and Leo’s home!', left: 'On the left, what the children see: the screen in the living room.', right: 'On the right, what you see as a parent: Admin, on your phone.',
    any: 'Switch from one to the other whenever you like, with these two big buttons.', show: 'Show me what to try', alone: 'I’ll look around myself',
    list: 'Pick a story and I’ll guide you step by step. Not sure where to start? Take the first one.', first: 'Start here', seen: '{n} of {all} seen', bravo: 'Well done, that’s one more!',
    behind: 'Behind the scenes', go: 'Continue', next: 'What’s next?', skip: 'Skip', stop: 'Stop the tour', close: 'Close', step: 'Step {n} of {all}',
    here: 'You are here', now: 'You are now on', child: 'The child starts', childText: 'on the living room screen', parent: 'The parent starts', parentText: 'in Admin, or at the living room screen', tours: 'To begin with: take the tour',
    toAdmin: 'Switch to your phone', toKiosk: 'Back to the living room', over: 'The story goes on over there.',
  },
  de: {
    demo: 'Demo: eine erfundene Familie. Nichts verlässt deinen Browser.', kiosk: 'auf einem Tablet im Wohnzimmer', admin: 'auf deinem Handy',
    home: 'Zurück zur Webseite', what: 'Was möchtest du ausprobieren?', language: 'Sprache', again: 'Von vorn', install: 'Zu Hause installieren',
    hello: 'Willkommen bei Emma und Leo!', left: 'Links siehst du, was die Kinder sehen: den Bildschirm im Wohnzimmer.', right: 'Rechts siehst du, was du als Elternteil siehst: Admin auf deinem Handy.',
    any: 'Mit diesen zwei großen Knöpfen wechselst du jederzeit hin und her.', show: 'Zeig mir, was ich ausprobieren kann', alone: 'Ich schaue mich allein um',
    list: 'Such dir eine Geschichte aus, ich führe dich Schritt für Schritt. Du weißt nicht, wo anfangen? Nimm die erste.', first: 'Fang hier an', seen: '{n} von {all} gesehen', bravo: 'Super, wieder eine geschafft!',
    behind: 'Hinter den Kulissen', go: 'Weiter', next: 'Und jetzt?', skip: 'Überspringen', stop: 'Rundgang beenden', close: 'Schließen', step: 'Schritt {n} von {all}',
    here: 'Du bist hier', now: 'Du bist jetzt hier:', child: 'Das Kind fängt an', childText: 'am Bildschirm im Wohnzimmer', parent: 'Die Eltern fangen an', parentText: 'in Admin oder am Bildschirm im Wohnzimmer', tours: 'Zum Einstieg: einmal rundherum',
    toAdmin: 'Zu deinem Handy wechseln', toKiosk: 'Zurück ins Wohnzimmer', over: 'Dort geht es weiter.',
  },
  nl: {
    demo: 'Demo: een verzonnen gezin. Niets verlaat je browser.', kiosk: 'op een tablet in je woonkamer', admin: 'op je gsm',
    home: 'Terug naar de site', what: 'Wat wil je proberen?', language: 'Taal', again: 'Opnieuw beginnen', install: 'Thuis installeren',
    hello: 'Welkom bij Emma en Leo!', left: 'Links zie je wat de kinderen zien: het scherm in de woonkamer.', right: 'Rechts zie je wat jij als ouder ziet: Admin, op je gsm.',
    any: 'Met deze twee grote knoppen ga je van de ene naar de andere, wanneer je wilt.', show: 'Toon me wat ik kan proberen', alone: 'Ik kijk zelf wel rond',
    list: 'Kies een verhaal: ik begeleid je stap voor stap. Weet je niet waar te beginnen? Neem het eerste.', first: 'Begin hier', seen: '{n} van de {all} gezien', bravo: 'Goed zo, weer een gezien!',
    behind: 'Achter de schermen', go: 'Verder', next: 'En nu?', skip: 'Overslaan', stop: 'De rondleiding stoppen', close: 'Sluiten', step: 'Stap {n} van {all}',
    here: 'Je bent hier', now: 'Je bent nu op', child: 'Het kind begint', childText: 'op het scherm in de woonkamer', parent: 'De ouder begint', parentText: 'in Admin, of bij het scherm in de woonkamer', tours: 'Om te beginnen: de rondleiding',
    toAdmin: 'Naar je gsm gaan', toKiosk: 'Terug naar de woonkamer', over: 'Daar gaat het verhaal verder.',
  },
} satisfies Record<Lang, Record<string, string>>

const CSS = `
[data-demo],[data-demo] *{box-sizing:border-box}
[data-demo]{font:500 16px/1.4 system-ui,sans-serif;color:#fff}
[data-demo] button,[data-demo] a{font:inherit;color:inherit;cursor:pointer;border:0;background:none;text-decoration:none}
[data-demo] :focus-visible{outline:3px solid #fcd34d;outline-offset:2px}
.dt-bar{zoom:var(--z,1);position:sticky;top:0;z-index:40;flex:none;background:#1e1b4b;padding:8px 10px 14px;display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:8px 14px}
.dt-home{flex:none;display:flex;align-items:center;gap:7px;min-height:40px;padding:6px 14px!important;border:2px solid rgba(255,255,255,.55)!important;border-radius:99px;font-size:15px!important;font-weight:700!important;white-space:nowrap}
.dt-home:hover{background:rgba(255,255,255,.18)!important}
.dt-sides{display:flex;gap:8px;flex:1 1 420px;max-width:620px}
.dt-sides a{position:relative;flex:1;min-width:0;display:flex;align-items:center;gap:10px;padding:7px 12px;border-radius:14px;background:rgba(255,255,255,.12)!important;line-height:1.2}
.dt-sides a:hover{background:rgba(255,255,255,.22)!important}
.dt-sides a[aria-current]{background:#fff!important;color:#1e1b4b!important;outline:4px solid #fbbf24;outline-offset:2px}
.dt-sides em{position:absolute;right:12px;bottom:-12px;font-style:normal;font-size:12.5px;line-height:1;font-weight:800;white-space:nowrap;background:#fbbf24;color:#451a03;border-radius:99px;padding:4px 10px}
.dt-sides b{display:block;font-size:17px;font-weight:800}.dt-sides small{font-size:13px;display:block}.dt-sides i{font-style:normal;font-size:26px}
.dt-more span{white-space:nowrap}.dt-more{display:flex;align-items:center;gap:6px;flex-wrap:wrap;justify-content:center;font-size:14px}
.dt-more button,.dt-more a{min-height:34px;padding:4px 10px!important;border-radius:99px}
.dt-more button:hover,.dt-more a:hover{background:rgba(255,255,255,.18)!important}
.dt-langs{display:flex;gap:2px}.dt-langs button{display:flex;align-items:center;justify-content:center;padding:4px 6px!important;border-radius:9px!important}
.dt-langs svg{display:block;width:27px;height:18px;border-radius:3px;box-shadow:0 0 0 1px rgba(255,255,255,.45);opacity:.75}.dt-langs button:hover svg,.dt-langs [aria-pressed=true] svg{opacity:1}
.dt-langs [aria-pressed=true]{background:rgba(255,255,255,.2)!important;box-shadow:inset 0 0 0 2px #fbbf24}
[data-demo] .dt-sun{background:#fbbf24!important;color:#451a03!important;font-weight:800!important;padding:8px 16px!important;border-radius:99px;min-height:40px}
[data-demo] .dt-sun:hover{background:#fcd34d!important}
.dt-card{position:fixed;z-index:10001;left:50%;transform:translateX(-50%);zoom:var(--z,1);width:min(560px,calc(100vw / var(--z,1) - 20px));background:#1e1b4b;border:3px solid #fbbf24;border-radius:20px;padding:14px 16px;box-shadow:0 12px 40px rgba(0,0,0,.55)}
.dt-card p{margin:0 0 8px}.dt-card .dt-where{display:inline-block;margin:0 0 8px;font-size:13.5px;font-weight:800;background:#fbbf24;color:#451a03;border-radius:99px;padding:2px 12px}
.dt-card a{display:inline-block;margin:0 0 10px;font-weight:700;text-decoration:underline;text-underline-offset:3px}
.dt-now{position:fixed;z-index:10003;pointer-events:none;zoom:var(--z,1);left:50%;top:32%;transform:translate(-50%,-50%);width:max-content;max-width:92vw;text-align:center;background:#fbbf24;color:#451a03!important;border:4px solid #fff;border-radius:24px;padding:14px 26px;box-shadow:0 12px 50px rgba(0,0,0,.6);transition:opacity .4s}
.dt-now b{display:block;font-size:28px;line-height:1.2;font-weight:800}.dt-say{font-size:18px;font-weight:700}.dt-why{font-size:14.5px;color:#c7d2fe}.dt-why b{color:#e0e7ff}
.dt-next{font-weight:700;color:#fde68a}
.dt-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.dt-row span{flex:1;white-space:nowrap;font-size:13px;color:#c7d2fe}
.dt-row button:not(.dt-sun){padding:8px 10px;font-size:14px;color:#c7d2fe;text-decoration:underline;text-underline-offset:3px}
.dt-ring{position:fixed;z-index:10000;pointer-events:none;border:4px solid #fbbf24;border-radius:16px;box-shadow:0 0 0 4px rgba(0,0,0,.35);animation:dt-pulse 1.1s ease-in-out infinite alternate}
.dt-ring.look{border-color:#34d399}
@keyframes dt-pulse{to{box-shadow:0 0 0 9px rgba(251,191,36,.4)}}
@media (prefers-reduced-motion:reduce){.dt-ring{animation:none}}
.dt-back{position:fixed;inset:0;z-index:10002;background:rgba(0,0,0,.65);display:flex;align-items:center;justify-content:center;padding:10px}
.dt-list{background:#fff;color:#1e1b4b;border-radius:24px;zoom:var(--z,1);width:min(860px,100%);max-height:calc(94vh / var(--z,1));overflow:auto;padding:18px}
.dt-list h2{font-size:23px;font-weight:800;margin:0;flex:1}.dt-list>p{margin:6px 0 12px}
.dt-list ol{list-style:none;margin:0;padding:0;display:grid;gap:6px}.dt-list ol.two,.dt-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:6px 14px;align-items:start}
.dt-list h3{font-size:18px;font-weight:800;margin:16px 0 6px}.dt-list h3 small{display:block;font-size:13.5px;font-weight:500;color:#4b5563}
.dt-list li button{width:100%;min-height:52px;display:flex;align-items:center;gap:9px;text-align:left;padding:7px 10px;border-radius:14px;background:#eef2ff}
.dt-list li button:hover{background:#e0e7ff}.dt-list li button.seen{background:#ecfdf5}
.dt-list li b{width:24px;text-align:right;font-weight:800}.dt-list li span{flex:1;line-height:1.25}.dt-list li small{display:block;font-size:12.5px;color:#4338ca}.dt-list ol.two button{background:#fef3c7}.dt-list ol.two button:hover{background:#fde68a}.dt-list ol.two button.seen{background:#ecfdf5}
.dt-list li em{display:inline-block;font-style:normal;font-size:12px;font-weight:800;background:#fbbf24;color:#451a03;border-radius:99px;padding:1px 8px}
.dt-phone .dt-bar{gap:7px}.dt-phone .dt-sides{margin-bottom:9px}.dt-phone .dt-sides em{bottom:-13px}.dt-phone .dt-home{margin-right:auto;min-height:32px;padding:3px 12px!important;font-size:14px!important}.dt-phone .dt-sides{flex-basis:100%}.dt-phone .dt-sides a{padding:6px 9px;gap:7px}.dt-phone .dt-sides b{font-size:14.5px}.dt-phone .dt-sides small{font-size:12px}.dt-phone .dt-sides em{font-size:11.5px;right:8px}.dt-phone .dt-sides i{font-size:21px}.dt-phone .dt-wide{display:none!important}.dt-phone .dt-more{flex-wrap:nowrap;gap:2px}.dt-phone .dt-more button{padding:4px 7px!important;min-width:32px}.dt-phone [data-demo] .dt-sun,.dt-phone[data-demo] .dt-sun{padding:7px 12px!important;font-size:14px}
`
const LAYOUT: Record<Side, string> = {
  // The wall screen fills what the bar leaves; Admin scrolls under it, and its own header stops below it.
  kiosk: 'body{display:flex;flex-direction:column;height:100%}#root{flex:1;min-height:0;height:auto}',
  admin: 'body{height:auto;min-height:100%}#root header.sticky{top:var(--demo-bar)}#root aside.sticky{top:calc(var(--demo-bar) + 2rem);max-height:calc(100vh - var(--demo-bar) - 4rem)}',
}

// The wall screen is a tablet: on a phone it is shown whole, as wide as a small tablet, and what belongs to the tour is enlarged back.
const TABLET_WIDTH = 760

type Now = { trip: string; step: number }

/** `?lang=de` first, then the browser's own language, then English. */
export function demoLang(): Lang {
  const asked = new URLSearchParams(window.location.search).get('lang') ?? (navigator.language || '').slice(0, 2).toLowerCase()
  return LANGS.find(l => l.id === asked)?.id ?? 'en'
}

const local = () => localStorage
const fill = (text: string, n: number, all: number) => text.replace('{n}', String(n)).replace('{all}', String(all))

export function startTour(side: Side, words: Words): void {
  const lang = demoLang()
  const t = TEXTS[lang]
  const trips = tripsFor(words, lang)
  const NAMES: Record<Side, string> = { kiosk: '📺 Kids-TaDa Kiosk', admin: '📱 Kids-TaDa Admin' }
  const other: Side = side === 'kiosk' ? 'admin' : 'kiosk'
  const address = (where: Side) => `../${where === 'kiosk' ? 'demo' : 'admin'}/?lang=${lang}`
  const seen = () => read<string[]>(SEEN, local) ?? []

  const width = Math.min(window.screen.width, window.innerWidth)
  const phone = width < 640
  document.documentElement.classList.toggle('dt-phone', phone)
  if (phone && side === 'kiosk') {
    document.querySelector('meta[name=viewport]')?.setAttribute('content', `width=${TABLET_WIDTH}`)
    document.documentElement.style.setProperty('--z', String(TABLET_WIDTH / width))
  }

  const style = document.createElement('style')
  style.textContent = CSS + LAYOUT[side]
  document.head.append(style)
  const add = (tag: string, name: string) => {
    const el = document.createElement(tag)
    el.className = name
    el.dataset.demo = ''
    return el
  }

  // ── the bar ──
  const bar = add('div', 'dt-bar')
  const sideButton = (where: Side, icon: string, name: string, text: string) =>
    `<a href="${address(where)}" data-side="${where}" ${where === side ? 'aria-current="page"' : ''}><i aria-hidden="true">${icon}</i><span><b>Kids-TaDa ${name}</b><small>${text}</small></span>${where === side ? `<em>📍 ${t.here}</em>` : ''}</a>`
  bar.innerHTML = `<a class="dt-home" href="../?lang=${lang}"><span aria-hidden="true">←</span> ${t.home}</a><nav class="dt-sides">${sideButton('kiosk', '📺', 'Kiosk', t.kiosk)}${sideButton('admin', '📱', 'Admin', t.admin)}</nav>
    <div class="dt-more"><button class="dt-sun" data-do="list">🎯 ${t.what}</button>
    <span class="dt-langs" role="group" aria-label="${t.language}">${LANGS.map(l => `<button data-lang="${l.id}" lang="${l.id}" title="${l.name}" aria-label="${l.name}" aria-pressed="${l.id === lang}">${l.flag}</button>`).join('')}</span>
    <button data-do="again" title="${t.again}" aria-label="${t.again}">↺</button>
    <a class="dt-wide" href="${GUIDE}" target="_blank" rel="noreferrer">${t.install}</a><a class="dt-wide" href="${REPO}" target="_blank" rel="noreferrer">GitHub</a></div>`
  bar.title = t.demo
  document.body.prepend(bar)
  const barHeight = () => bar.getBoundingClientRect().height
  const measure = () => document.documentElement.style.setProperty('--demo-bar', `${barHeight()}px`)
  measure()
  window.addEventListener('resize', measure)
  const sideLink = (where: Side) => bar.querySelector(`[data-side=${where}]`)

  const card = add('div', 'dt-card')
  card.setAttribute('role', 'status')
  const ring = add('div', 'dt-ring')
  const glow = add('div', 'dt-ring look')
  const rings = [ring, glow]
  document.body.append(card, ...rings)

  // Just come over from the other one: said large, for a moment.
  if ((read<Side>(LAST_SIDE) ?? side) !== side) {
    const said = add('div', 'dt-now')
    said.setAttribute('role', 'status')
    said.innerHTML = `${t.now}<b>${NAMES[side]}</b>${t[side]}`
    document.body.append(said)
    window.setTimeout(() => { said.style.opacity = '0' }, 1800)
    window.setTimeout(() => said.remove(), 2300)
  }
  write(LAST_SIDE, side)

  // ── where the visitor is ──
  let now = read<Now>(NOW)
  let welcome = !now && !read<boolean>(WELCOMED)
  let list: HTMLElement | null = null
  let shown = ''
  let last: Element | null = null
  let scrolled = 0
  let tries = 0

  const move = (to: Now | null) => { now = to; write(NOW, to); draw() }
  const trip = (): Trip | undefined => trips.find(x => x.id === now?.trip)
  const step = (): Step | undefined => trip()?.steps[now?.step ?? 0]
  const cross = () => { window.location.href = address(other) }

  function start(chosen: Trip): void {
    const used = chosen.used ?? (() => chosen.steps.some(x => x.side === 'kiosk' && x.done?.()))
    const afresh = used()
    if (afresh) resetFamily()
    write(NOW, { trip: chosen.id, step: 0 })
    closeList()
    if (chosen.steps[0].side !== side) cross()
    else if (afresh || side === 'kiosk') window.location.reload() // also closes a window left open
    else move({ trip: chosen.id, step: 0 })
  }

  function forward(): void {
    const of = trip()
    if (!now || !of) return
    if (now.step + 1 < of.steps.length) return move({ trip: of.id, step: now.step + 1 })
    write(SEEN, [...new Set([...seen(), of.id])], local)
    move(null)
    openList(t.bravo)
  }

  // ── the list ──
  /** Where a story happens, from where it starts: « 📺 Kiosk → 📱 Admin ». */
  const route = (of: Trip) => of.steps.map(x => x.side).filter((x, i, all) => x !== all[i - 1]).map(x => NAMES[x].replace('Kids-TaDa ', '')).join(' → ')
  function closeList(): void { list?.remove(); list = null }
  function openList(title = t.what): void {
    closeList()
    welcome = false
    write(WELCOMED, true)
    const done = seen()
    list = add('div', 'dt-back')
    const suggested = trips.find(x => !done.includes(x.id))?.id
    const rows = (who: ReturnType<typeof startedBy>) => trips.map((x, i) => (startedBy(x) !== who ? '' : `<li><button data-trip="${x.id}" class="${done.includes(x.id) ? 'seen' : ''}"><b>${i + 1}</b><i aria-hidden="true">${x.icon}</i>
      <span>${x.title[lang]}${x.id === suggested && done.length === 0 ? ` <em>${t.first}</em>` : ''}<small>${route(x)}</small></span>${done.includes(x.id) ? '✅' : ''}</button></li>`)).join('')
    list.innerHTML = `<div class="dt-list" role="dialog" aria-modal="true" aria-label="${t.what}">
      <div class="dt-row"><h2>🎯 ${title}</h2><button data-do="close" aria-label="${t.close}">✕</button></div>
      <p>${done.length ? `<b>${fill(t.seen, done.length, trips.length)}.</b> ` : ''}${done.length < trips.length ? t.list : ''}</p>
      <h3>${t.tours}</h3><ol class="two">${rows('tour')}</ol>
      <div class="dt-cols"><div><h3>🧒 ${t.child}<small>${t.childText}</small></h3><ol>${rows('child')}</ol></div>
      <div><h3>👨‍👩‍👧 ${t.parent}<small>${t.parentText}</small></h3><ol>${rows('parent')}</ol></div></div></div>`
    document.body.append(list)
    list.querySelector<HTMLElement>(`[data-trip=${suggested ?? trips[0].id}]`)?.focus()
    draw()
  }

  // ── the card ──
  const button = (what: string, text: string, main = false) => `<button data-do="${what}" ${main ? 'class="dt-sun"' : ''}>${text}</button>`
  function content(): string {
    if (welcome) {
      return `<p class="dt-say">👋 ${t.hello}</p><p>📺 ${t.left}</p><p>📱 ${t.right}</p><p>${t.any}</p>
        <div class="dt-row">${button('list', t.show, true)}${button('alone', t.alone)}</div><p class="dt-why" style="margin:8px 0 0">🧪 ${t.demo}</p>`
    }
    const at = step()
    const of = trip()
    if (!now || !at || !of) return ''
    const over = at.side !== side
    const say = over ? at.before?.say[lang] ?? t.over : at.say[lang]
    const why = over ? at.before?.why?.[lang] : at.why?.[lang]
    const ends = now.step === of.steps.length - 1
    const where = over ? `${NAMES[side]} → ${NAMES[other]}`.replace(/Kids-TaDa /g, '') : `📍 ${t.here}${lang === 'fr' ? ' ' : ''}: ${NAMES[side]}`
    return `<p class="dt-where">${where}</p><p class="dt-say">${of.icon} ${say}</p>${why ? `<p class="dt-why"><b>${t.behind} :</b> ${why}</p>`.replace(' :</b>', lang === 'fr' ? ' :</b>' : ':</b>') : ''}
      ${!over && at.link ? `<a href="${at.link.href}" target="_blank" rel="noreferrer">▶ ${at.link.text[lang]} ↗</a>` : ''}
      ${!over && at.next ? `<p class="dt-next">👉 ${at.next[lang]}</p>` : ''}
      <div class="dt-row"><span>${fill(t.step, now.step + 1, of.steps.length)}</span>${button('stop', t.stop)}
      ${over ? button('cross', other === 'admin' ? t.toAdmin : t.toKiosk, true) : at.done ? button('skip', t.skip) : button('skip', ends ? t.next : t.go, true)}</div>`
  }

  function put(el: HTMLElement, target: Element | null): void {
    const box = target?.getBoundingClientRect()
    el.hidden = !box || box.width === 0
    if (!box || el.hidden) return
    const gap = 5
    Object.assign(el.style, { left: `${box.left - gap}px`, top: `${box.top - gap}px`, width: `${box.width + 2 * gap}px`, height: `${box.height + 2 * gap}px` })
  }

  function draw(): void {
    const html = list ? '' : content()
    if (html !== shown) {
      shown = html
      card.innerHTML = lang === 'fr' ? html.replace(/« /g, '«\u00a0').replace(/ ([»:?!])/g, '\u00a0$1') : html
    }
    card.hidden = !html
    const at = step()
    const over = at && at.side !== side
    const target = !html ? null : welcome ? sideLink('kiosk') : over ? sideLink(other) : at?.at?.() ?? null
    const look = !html ? null : welcome ? sideLink('admin') : over ? at.before?.look?.() ?? null : at?.look?.() ?? null
    put(ring, target)
    put(glow, look)
    const main = target ?? look
    const box = main?.getBoundingClientRect()
    if (main && box && !bar.contains(main) && Date.now() - scrolled > 1200 && (main !== last || tries < 4) && !reachable(box, main)) {
      tries = main === last ? tries + 1 : 0
      main.scrollIntoView({ block: 'center', behavior: 'smooth' })
      last = main
      scrolled = Date.now()
    }
    // At the bottom, unless that is where to click.
    const own = card.getBoundingClientRect().height
    const top = !!box && box.bottom > window.innerHeight - own - 24 && box.top > window.innerHeight / 3
    const zoom = Number(getComputedStyle(document.documentElement).getPropertyValue('--z')) || 1
    card.style.top = top ? `${(barHeight() + 10) / zoom}px` : ''
    card.style.bottom = top ? '' : '12px'
  }

  /** Can it be clicked, or is it scrolled away or under something of the app? */
  function reachable(box: DOMRect, el: Element): boolean {
    const [x, y] = [box.left + box.width / 2, box.top + box.height / 2]
    if (box.top < barHeight() || box.bottom > window.innerHeight) return false
    const hit = document.elementsFromPoint(x, y).find(e => !e.closest('[data-demo]'))
    return !!hit && el.contains(hit)
  }

  window.setInterval(() => {
    const at = step()
    if (!list && at && at.side === side && at.done?.()) forward()
    else draw()
  }, 150)

  /** A field that fills itself: set as if typed, so that the app notices. */
  function paste(into: Element | null, text: string): void {
    if (!(into instanceof HTMLInputElement) || into.value) return
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(into, text)
    into.dispatchEvent(new Event('input', { bubbles: true }))
  }

  document.addEventListener('click', e => {
    const at = step()
    if (at?.paste && at.side === side && at.at?.()?.contains(e.target as Node)) paste(at.at(), at.paste)
    const hit = (e.target as Element).closest?.('[data-demo] button, [data-demo] a')
    if (!hit) {
      if (e.target === list) closeList()
      return
    }
    const { lang: to, trip: id, do: what } = (hit as HTMLElement).dataset
    if (to) {
      const query = new URLSearchParams(window.location.search)
      query.set('lang', to)
      window.location.search = query.toString()
    }
    const chosen = trips.find(x => x.id === id)
    if (chosen) start(chosen)
    if (what === 'list') openList()
    if (what === 'close') closeList()
    if (what === 'alone') { welcome = false; write(WELCOMED, true); draw() }
    if (what === 'stop') move(null)
    if (what === 'skip') forward()
    if (what === 'cross') cross()
    if (what === 'again') {
      resetFamily()
      for (const key of [NOW, WELCOMED]) write(key, null)
      write(SEEN, null, local)
      window.location.reload()
    }
  })
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeList() })
  draw()
}
