# ADR-0058: A Public Demo of the Kiosk on GitHub Pages, With No Backend

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20); amended 2026-12-24: a whole site with Admin and 15 walkthroughs, which replaces sections 6 and 7

**See also:** [ADR-0021](0021-kiosk-offline-resilience.md) (the kiosk's offline cache) ·
[ADR-0047](0047-super-stop-and-super-listen.md) (Super stop & Super j'écoute) ·
[ADR-0051](0051-multi-language-ui.md) (three languages) ·
[ADR-0056](0056-first-run-onboarding.md) (DEMO_MODE and the sample child John) ·
[How-to: publish the demo](../how-to/publish-the-demo.md)

## Context

Once the repository is public, a family deciding whether to install Kids-TaDa wants to see the
wall screen first: what a child sees, how ticking feels, what the school strip, the rewards and
the Super j'écoute look like. Today that takes a NAS or Docker, `.env`, and — for anything past
ADR-0056's three-task sample child — a Google account, Pronote and Steam.

GitHub Pages serves static files for free on a public repository, so a demo there costs nothing
to run. But the kiosk is a client of the backend: some thirty endpoints, polled every few
seconds to every minute.

## Decision

### 1. A demo *build* of the real kiosk, not a mock-up

`vite build --mode demo` (`pnpm --filter screen build:demo`) builds the same `App.tsx` and the
same components. Only `main.tsx` differs, and only in that mode: before the first render it
installs `src/demo/fakeBackend.ts`, which replaces `window.fetch` for the kiosk's backend
(`<host>:8000`) and for `/version.json`. Everything else — scripts, images — goes to the
network as usual.

So the demo can't drift from the kiosk: a new component shows up in it as soon as its endpoint
has a fixture, and a broken component breaks the demo build too. Vite replaces
`import.meta.env.MODE` at build time, so in the normal build the demo branch is dead code and
`src/demo/` is not in the bundle at all.

### 2. A made-up household, in memory

`src/demo/fixtures.ts`: two sample children, **Emma** (with a Pronote-like timetable, homework
and grades, a 🎬 Cinema reward at 200 coins, and 30 min of tablet time for finishing a list) and
**Leo** (chores only, a bonus to claim, a Steam reward, and a **Super j'écoute** already
running when the page opens). Every name and title is invented (repository rule: never a real
household's names).

The visitor can do what a child does: tick tasks and homework, acknowledge a grade, claim a
bonus or screen time, answer a Super stop, start a new one from 🦸. The fake backend applies
the same rules as the real one where it is cheap (coins, list-completion rewards, the countdown
sweep, "a parent grants it" a few seconds after a claim). It keeps its state in
`sessionStorage`, so a language switch (a reload) keeps the ticks and a new tab starts over;
the banner also has **Start over**.

Household data is never translated on a real kiosk; the demo writes its fixtures in French,
English and German so a visitor reads one language. The language is `?lang=` first, then the
browser's, then English. Parts of the kiosk not yet moved to the catalogs (ADR-0051) stay French,
as on a real kiosk.

### 3. Its own cache, never a real kiosk's

The kiosk mirrors every poll into `localStorage` (`kiosk_cache_*`, ADR-0021). In the demo build
the prefix is `kiosk_demo_cache_` (`src/cachePrefix.ts`, read by `App.tsx` and
`KioskErrorBoundary`), so running the demo on the same origin as a dev kiosk
(`localhost:12345`) can't leave sample data in that kiosk's cache, and the error boundary of
either never clears the other's. On `rbrackma.github.io` there is no real kiosk anyway.

### 4. Served under `/kids-tada/`

A project site lives at `https://rbrackma.github.io/kids-tada/`. The demo build sets
`base: '/kids-tada/'` and writes to `dist-demo/`; the normal build keeps `/` and `dist/`.
A custom domain is served at the root instead, so the base comes from `DEMO_BASE` when set
(the repository variable `PAGES_BASE` in the workflow), e.g. `/`.
The superhero pictures now go through `import.meta.env.BASE_URL` (unchanged, `/`, in the kiosk).
No service worker in the demo: it would cache sample data for a site that has nothing to be
offline from.

Pages for `rbrackma/kids-tada` does not clash with the owner's other Pages site: there is no
`rbrackma.github.io` user site, and the custom domain of another repository only applies to
that repository.

### 5. Published by a workflow that stays green while Pages is off

`.github/workflows/wf-3-pages.yml` builds the demo on every pull request touching the kiosk (so it
can't silently break) and on main; it uploads and deploys (`upload-pages-artifact`,
`deploy-pages`) only when the repository variable `PAGES_DEMO` is `true`. Pages on the free plan
needs a public repository; until a maintainer turns it on, the deploy is *skipped*, not failed.

### 6. A banner says it's a demo

An indigo strip above the kiosk: *Demo — sample data*, a link to
[Get started](../how-to/get-started.md) and to the repository, FR / EN / DE, and Start over.
Its texts are in the kiosk's catalogs (`demoSite.*`).

### 7. It tells one story: finish a list, earn play time

A visitor needs one thing to try. A *Try it* card names it: tick everything in Leo's list 2
and it earns 15 min of Steam. When the list is done, a pop-up says so and points to the
claim card and to 🎮, which shows Steam and Family Link. In the demo a claim is granted
after 10 seconds, and the granted minutes are added to the day's time, as a parent's grant
does. Task titles carry no emoji: the real ones come from Google Tasks.

### 8. One language at a time

A demo in English must read English everywhere. So this change moves the kiosk's last
hard-coded French texts into the catalogs, under `kiosk.*`. These include the Super stop and
Super listen banners and dialog, the homework, timetable, grades, bonuses, screen time and
tasks. Dates and times use the household language's locale. Household data (names, lists,
subjects) stays as typed (ADR-0051). The crash screen (`KioskErrorBoundary`) sits above the
language context, so it uses the language App last cached. Still French: the Super listen
picture, which has its title drawn in.

## Amendment (2026-12-24): a site, Admin too, and 15 things to try

- **The site.** `site/build.py` builds a product page at the root, the kiosk demo under `demo/` and an Admin demo under
  `admin/`. `wf-3-pages` publishes the three together.
- **Admin without a backend.** `scripts/record_admin_demo.py` opens every page of the real Admin on the made-up backend and keeps
  the answers. The demo plays them back, moved to today. A write is refused with a short note, except giving a reward.
- **One family.** Emma and Leo in both. The two demos share an address, so the kiosk leaves the children's tasks, coins and
  rewards in `sessionStorage` for Admin, and Admin leaves the rewards given. Nothing goes over the network.
- **Two big buttons instead of the banner.** *Kids-TaDa Kiosk, on a tablet in your living room* and *Kids-TaDa Admin, on your
  phone*, with the language and Start over beside them.
- **« What do you want to try? »** A numbered list of 15 short stories, ticked once seen, replaces the *Try it* card. The first is
  an ice cream with Dad: Leo earns it on the kiosk, a parent gives it in Admin. Each step says what just happened, points at what
  to click, and goes away by itself once it is done.
- **Since then, 17 stories in three groups:** a big tour of the Kiosk and one of Admin first, then what the child starts beside
  what the parent starts. The dashboard you are on wears a yellow circle and « You are here », each step names it, and crossing
  over says so in large letters.
- **GIFs can be set up in the Admin demo:** a fake key, a download and the approval, kept in the tab. Then they show on the kiosk
  demo. The pictures are drawn in the code, because Giphy's may not be republished.
- **Flags for the languages, and Dutch (2026-12-27):** the bar shows drawn flags instead of FR, EN and DE, as the product page
  does. A tap on a flag in the Admin demo's own System → Language switches the demo too.
- All of it is in `frontend/packages/demo-tour`, which neither real app contains. It finds buttons by the text the app shows, so
  a renamed button follows along, but a redesigned page can leave a step without its ring: play the list through after one.

## Alternatives considered

- **Screenshots or a video only.** Cheap, but nothing to tick; a visitor can't feel the Super
  j'écoute or the coin counting. The README keeps its screenshots anyway.
- **A hosted backend in DEMO_MODE.** Real code paths, but it costs a server, and one shared
  household would be ticked by every visitor at once.
- **Mock Service Worker.** Same idea as the fake `fetch`, with one more dependency and a
  service worker to scope under `/kids-tada/`. A plain `fetch` replacement is ~400 lines with
  no dependency.

## Consequences

- A new kiosk endpoint without a fixture answers 404 or 503 in the demo, which the kiosk
  already treats as "module off" or "backend down": the demo degrades, it doesn't break. Adding
  the fixture is part of making the feature visible in the demo.
- The demo's fixtures are a second description of the API's shapes. The demo build (`tsc`)
  checks them only as far as `fakeBackend.ts` is typed; a renamed field shows up on screen, not
  at compile time.
- Links in the banner and in ❓ Help that point into the repository work once it is public.
  The ❓ Help tiles for the doc-as-code pages point at `:9999`, which the demo does not have.
