# ADR-0067: Admin for a Phone First — a Today Page, Sections as Tiles, and Histories That Can Be Deleted

**Date:** 2026-12-22
**Status:** Accepted. Built (2026-12-22, PR #151), with additions on 2026-12-23.

**See also:**
- [ADR-0065](0065-admin-dashboard-themed-tabs.md): the tabs and colours this replaces in part.
- [ADR-0053](0053-admin-history-lists-paged.md): paged histories, now deletable too.
- [ADR-0028](0028-grades-on-the-kiosk.md): grades on the kiosk, whose scale gets two ends.
- [ADR-0047](0047-super-stop-and-super-listen.md): Super stop and Super j'écoute.

## Context

The kiosk is a big screen on the wall; Admin is a phone in a parent's hand. ADR-0065 gave it tabs and
colours but kept pages drawn for a computer, and using it meant zooming in and out. Measured at
390 px wide, in German, with a made-up family:

- **The incentives page was 16.5 screens long.** Superheroes, screen time, bonuses and rewards were
  all on it, and the superheroes were far down.
- **172 of its fields made an iPhone zoom in by itself**: Safari does that for any field with text
  smaller than 16 px. The page then stays zoomed.
- **319 of its 672 texts were small**, and 296 buttons were too small for a thumb.
- **The sub-tabs scrolled sideways**, so part of the menu was invisible.
- Histories only grew, and a superhero task typed on the kiosk could be any length.
- Grades had one number, "out of". That can't describe Germany, where 1 is the best and 6 the worst.

| Before: incentives | After: today | After: heroes | After: bonuses and rewards |
|---|---|---|---|
| ![](assets/0067/before-incentives.webp) | ![](assets/0067/after-today.webp) | ![](assets/0067/after-heroes.webp) | ![](assets/0067/after-incentives.webp) |

## Decision

### 1. Navigation

| Main tab | Address | Sections |
|---|---|---|
| 🏠 **Aujourd'hui** (new, opens first) | `#today` | what waits for a parent, each child's day, shortcuts |
| 👨‍👩‍👧 **Famille** | `#family/…` | tasks · heroes · screen · incentives · coins · lists · stats · gifs |
| 🎒 **École** (was Devoirs) | `#homework/…` | school · grades |
| 📄 **Documents** | `#documents/…` | scans · rules · files |
| ⚙️ **Système** | `#system/…` | modules · settings (language included) · offline · debug |

- **Superheroes and screen time have their own places** in Famille. "Incentives" keeps the
  rewards. Giving coins, at once or as a surprise the child taps, is one form under "Coins".
- **Phone:** main tabs in a bar at the bottom. The bar at the top names the page and holds ☰ (links,
  versions). **Sections are tiles on as many lines as needed: nothing scrolls sideways.**
- **From 1024 px:** one column on the left with every section.
- The Back button goes to the previous section. Old addresses still work, those of ADR-0065 included.
- **A tab shows a number when something waits, and a dot only when a container has a problem.** A green
  dot on every working tab said nothing.

### 2. Rules for every Admin page

- Fields have at least 16 px text, so the phone never zooms by itself. Users can still zoom.
- Reading text is 16 px, details 14 px; only tile, tab and chart labels are 13 px.
- Buttons are at least 44 px high.
- One column. A row's rare actions open under it instead of squeezing beside it.
- What is set once is folded; what is used daily is open. Explanations are behind a **?**.
- The parts are in `ui.tsx` (`Section`, `Field`, `Choice`, `RowFold`, `SubNav`…): use them, don't
  restyle.

### 3. Every history can be deleted

Each entry has a 🗑, today's included, and each history a « delete all » **beside its title, so it works
without opening it**. Both ask once more. **Coins and stats do not change.** « Delete all » takes only
what the folded history holds. The 🗑 of something still going on ends it first, and its question says
so: a running superhero is called off without penalty, a bonus not yet tapped is taken back. Screen
time has no 🗑 until it is given or refused. Rows that coins or stats are counted from are hidden (table
`hidden_history`) rather than deleted. `HistoryList` requires both functions, so a new history without
them doesn't compile; the skill `admin-history-lists` says the same.

**Used rewards** (added 2026-12-23): they stayed struck through in each child's list, and in the family
pot's, for ever. The list now holds only what can still be won, with what was used today below it; what
was used before is « Utilisées », a history like the others, one per list. A used reward is
really deleted, as coins and stats keep their own rows (`coin_transactions`, `reward_purchases`).

Latest scans and kept GIFs are deleted one by one only: they are the things themselves, not a log of them.

**Offline packs** (changed 2026-12-23) are only copies, and pile up. The newest stays open; the older ones are a
history like the others, with « Tout supprimer », which erases their files.

**The number beside a history** (added 2026-12-23) is the real one, never "10+": the backend sends it in
`X-Total-Count`. Its « ? » says that deleting it changes neither the statistics nor the coins.

### 4. A superhero's typed task: 100 characters

Letters and icons each count as one. The kiosk and Admin stop there and show the count; the backend
cuts anything longer.

### 5. The grade scale has a worst and a best grade

`scale_worst` joins `scale_max` (which holds the **best** grade; its name stays, for older screens).
One tap sets France (0 → 20) or Germany (6 → 1). The range that earns a coin is chosen on that scale
and follows it when the scale changes. Existing settings stay as they are, with 0 as the worst grade.
When the best grade is the smaller number, the kiosk shows the grade alone ("2+"), not "2/1".

### 6. How many GIFs to keep is set in Admin

It was a line in `.env`: changing it meant editing a file on the NAS and restarting.
It is now a field in Famille → GIFs → GIFs gardés, kept in the database (table `gif_settings`), 300 until
a parent changes it. At the limit downloads stop; no GIF is deleted.

The number of GIFs to download went the same way: Famille → GIFs has the number of new GIFs per child and per
download, nightly or with the button (15 to begin with). A free Giphy key allows 100 searches an hour, so
the most a parent can choose is 100 shared between the children with keywords, and the backend counts its
searches and stops at 100.

### 7. Every page says what it is for, and Écrans shows what the child sees

- Under the tiles, two lines say what the page is for (`pageIntro`, 140 characters at most).
- Écrans opens on each child's screen time today: the numbers behind the kiosk's 🎮, from the same
  endpoint. Reading them asks Steam, Microsoft and Google, so it happens on opening the page and on ↻,
  not on a timer.
- A rule reads as a sentence while closed: the child, on or paused, which list, what it gives and where.
  Open, it holds every action: minutes, pause, another place, delete.
- No child switch at the top of the pages. With one block per child everything fits below each other,
  and a hidden child is one a parent forgets. Changed for the limits of Écrans, one page per system
  ([ADR-0082](0082-screens-one-page-per-system.md)), and on 2026-12-24 for Devoirs: each child has their own login at the school,
  so the children are at the top, and what applies to all of them is at the bottom.
- On 2026-12-24 Système → Réglages was split up: « Sécurité » holds Admin's code, « Langue » the language and the time zone, and strict
  mode went to each child ([ADR-0010](0010-strict-mode-30s-confirmation.md)). « Installer comme appli » is a page behind its link on the
  left. The old address `#system/settings` opens « Langue ».

## Alternatives considered

- **Everything behind ☰.** One bar less, but every change of page costs two taps and nothing shows
  that something waits.
- **Sub-tabs that scroll sideways, with a hint.** The hidden part of a menu is not found.
- **Blocking zoom in the page.** It hides the symptom and takes zoom from those who need it.
- **Really deleting history rows.** The balance and the stats are counted from them.

## Consequences

- One more main tab, and "Devoirs" is now "École": how-tos name the new paths. The pictures in
  [the reward walkthrough](../how-to/reward-a-finished-list.md) still show the earlier layout.
- The Schulmanager scale has not been checked against a real German account (ADR-0055).
- `scripts/admin_demo_backend.py` runs the backend with a made-up family, to look at Admin without
  real data.
