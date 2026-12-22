# ADR-0065: Admin Dashboard — Five Main Tabs, Each in Its Own Colour, with Sub-Tabs

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20), **amended** (2026-12-21): four main tabs, see [the amendment](#amendment-2026-12-21-four-main-tabs); **navigation and phone layout replaced** (2026-12-22) by
[ADR-0067](0067-admin-phone-first.md)

**See also:**
- [ADR-0043](0043-admin-modules-panel-and-tabs.md): the status panel for every container, and one
  tab per module. This ADR keeps its "one tab per module" and moves its status panel into a tab.
- [ADR-0053](0053-admin-history-lists-paged.md): current items open, the rest folded.
- [ADR-0051](0051-multi-language-ui.md): texts in fr/en/de catalogs.
- [ADR-0060](0060-portrait-kiosk-one-line-top-bar.md): the kiosk's own buttons, which the Admin
  links now copy.

## Context

Admin is used by parents, most often **on a phone**. By December 2026 it had grown section by
section, and its shape no longer helped:

- **The modules panel sat at the top of every page.** Twelve container cards before the first tab:
  on a phone, a parent scrolled past the whole system's state to reach a child's coins.
- **The modules summary looked like buttons.** "1 en marche · 2 à surveiller · 7 non activés" were
  coloured pills — people tapped them, and nothing happened.
- **Sub-sections were loose pills** (Pièces, Incitations, GIFs, Tâches, Listes, Système) that wrapped
  onto two lines on a phone and didn't read as a menu.
- **"Principal" said nothing** about what was in it, and it held both the household's day and the
  settings for the whole system.
- **The top links were tiny text** (Écran kiosque, Code source, Architecture technique, Flux
  fonctionnels), easy to miss and hard to tap.
- **Everything was black** (`#0a0e17`, the kiosk's canvas). Every tab looked the same, so nothing
  told you where you were.
- **Long lists still ran long.** ADR-0053 folded the *history*, but "today" can be long too: one
  OneDrive sync can bring 50 files in a day, and the latest scans list had no end.

Before (Principal, desktop and phone):

| Desktop | Phone |
|---|---|
| ![Before, desktop](assets/0065/before-principal-desktop.webp) | ![Before, phone](assets/0065/before-principal-phone.webp) |

## Decision

### 1. Five main tabs, with sub-tabs

| Main tab | Colour | Sub-tabs |
|---|---|---|
| 👨‍👩‍👧 **Famille** (was "Principal") | amber | Pièces · Incitations · GIFs · Tâches · Listes |
| 📚 **Devoirs** | violet | École · Notes |
| 🖨️ **Scans** | emerald | Documents · Règles |
| ☁️ **Stockage** | sky | Fichiers récents (one section: no sub-tab bar) |
| 🧩 **Système** (new) | slate | Modules · Langue · Réglages · Hors ligne · Debug |

- **Famille** is the household's day: what a parent opens most. It is the first tab.
- **Système** takes the modules panel out of the header, together with what used to be
  Principal → Système (language, strict mode, offline pack, debug): everything that concerns all
  of Kids Tada rather than one child's day. Its tab carries the worst health dot of all containers,
  so a problem is still visible from every page.
- Every tab and sub-tab stays **mounted and hidden** (as before): forms keep what was typed and
  modules keep polling.
- The address is `#tab/sub`, **in English whatever the household language** — the tabs are
  `family`, `system`, `homework` and `documents` (`#homework/grades`), so a link means the same
  for everyone. Each main tab **remembers its last sub-tab** while the page is open. Old
  addresses still work and are rewritten once: `#devoirs/school` → `#homework/school` (the tabs'
  addresses were French until 2026-12-21), `#principal/gifs` → `#family/gifs`,
  `#principal/system` → `#system/language`.

### 2. Desktop: a row of tabs. Phone: a bottom bar.

- From 768 px (`md`), the five main tabs are one row of large tabs under the header: icon in the
  tab's colour, name, health dot, one-line hint.
- Below 768 px they are a **fixed bar at the bottom of the screen**, five icons with short names,
  under the thumb, the way phone apps do it. The page leaves room for it.
- **Sub-tabs** are one row with an underline in the tab's colour. On a phone the row scrolls
  sideways instead of wrapping.

### 3. Each main tab has its own colour

`frontend/apps/admin/src/theme.ts` gives each main tab an accent (an `R G B` triplet in the CSS
variable `--accent`). Switching tab changes:

- the glow at the top of the page (a radial gradient of the accent over the canvas);
- the active tab and its underline, and the sub-tab underline;
- the tab's header: its icon on a solid accent tile;
- the chevrons of folds, and the link buttons' hover border.

The **canvas is a deep navy (`#121a2e`), not black**. It stays dark on purpose: the existing cards
are white with dark text and the section headings white, so the redesign changes the frame, not
every component.

### 4. Plain information looks like information

The modules summary is now text with a coloured dot ("● 1 en marche ● 2 à surveiller"), no
background and no border. The same goes for container states in each tab's header. The only
thing styled as a button there is the real button, **↻ Vérifier**.

### 5. The links are buttons, like the kiosk's

The top links are white, rounded (`rounded-2xl`), bold buttons with an icon, the shape of the
kiosk's buttons, shrinking on a tap (`active:scale-95`). "Flux fonctionnels" is renamed
**Spécifications**, as the kiosk's Welcome screen already says ("Spécifications (as code)");
"Architecture technique" becomes **Architecture**. Two columns on a phone, one row on a desktop.
The page title is **"Kids Tada — Admin Dashboard"**.

### 6. Long lists fold, "today" included

ADR-0053 stays the rule for history. On top of it, a list that is already on the page but can be
long shows its **first five** items and one control, « Voir les N autres » / « Replier »
(`FoldedList` in `ui.tsx`). Applied to:

- Stockage → today's recent files (a sync can bring dozens);
- Scans → Documents (the latest scans).

And the optional modules fold (`Fold` in `ui.tsx`), **the running ones too**: core modules are
always open; "N modules optionnels activés" and "N modules optionnels non activés" are two closed
folds, the first showing one health dot per module in its title.

### 7. Texts

Everything this ADR adds or rewords is in the fr/en/de catalogs (`shell`, `tabs`, `subs`, `intro`,
`modules`, `fold`). The sections inside each tab keep their French texts until their own
migration (ADR-0051, step 3).

After, desktop:

| Famille | Devoirs |
|---|---|
| ![Famille](assets/0065/after-famille-desktop.webp) | ![Devoirs](assets/0065/after-devoirs-desktop.webp) |
| **Scans** | **Stockage** |
| ![Scans](assets/0065/after-scans-desktop.webp) | ![Stockage](assets/0065/after-stockage-desktop.webp) |
| **Système** | |
| ![Système](assets/0065/after-systeme-desktop.webp) | |

After, phone (390 px):

| Famille | Devoirs | Scans | Stockage | Système |
|---|---|---|---|---|
| ![](assets/0065/after-famille-phone.webp) | ![](assets/0065/after-devoirs-phone.webp) | ![](assets/0065/after-scans-phone.webp) | ![](assets/0065/after-stockage-phone.webp) | ![](assets/0065/after-systeme-phone.webp) |

The screenshots use a made-up household (Lina, Hugo) on a local backend; the optional modules
are not running there, which is why most dots are grey.

## Alternatives considered

- **A side menu (drawer) on a phone.** Hides the tabs behind a ☰; parents switch between Famille
  and Devoirs often, and a bottom bar keeps both one tap away.
- **A light theme.** Would mean re-colouring every component's text (`text-white/…` everywhere);
  a much larger change for the same goal of telling tabs apart.
- **Keeping the modules panel at the top, folded.** Still in the way on every page, and still the
  first thing a parent scrolls through. A tab with a health dot keeps the warning without the
  clutter.
- **Splitting Système out of Famille but leaving the modules on top.** Two places for "the
  machinery"; one tab is simpler to explain.

## Consequences

- How-tos that say "Admin → Principal → …" must say "Admin → Famille → …", and "Principal →
  Système" is now "Système". Updated in this change where they name a path; the how-tos'
  screenshots and step-by-step walkthroughs are refreshed in a follow-up.
- A new main tab or sub-tab is one entry in `NAV` (`App.tsx`), one colour in `theme.ts` for a
  main tab, and its label and hint in the three catalogs.
- The phone layout reserves space at the bottom for the bar (`pb-24`); anything fixed to the
  bottom of the page in a section must sit above it.
- `TabBar` and `useHashRoute` are replaced by `MainNav`, `SubNav` and `useNavRoute`.

## Amendment (2026-12-21): four main tabs

After a day of use, Scans and Stockage took two of five tabs for things a parent rarely opens, and
a switched-off module looked much like a working one. The table in section 1 becomes:

| Main tab | Colour | Sub-tabs | |
|---|---|---|---|
| 👨‍👩‍👧 **Famille** | amber | Tâches · Incitations · Listes · Stats · Pièces · GIFs | always there |
| 🧩 **Système** | slate | Modules · Langue · Réglages · Hors ligne · Debug | always there |
| 📚 **Devoirs** | violet | École · Notes | optional |
| 📄 **Documents** (was Scans + Stockage) | emerald | Scans · Règles · Fichiers récents | optional |

- **Tâches opens first**: what is done today is what a parent checks most. GIFs are last.
- **A switched-off tab stays, greyed out**, so a parent knows the feature exists. Opening it shows a
  large sign at the very top: not switched on, and the steps (guide, `.env` lines, command). Its
  usual content is hidden.
- **Documents can be half on.** Then only the sub-tabs of the missing half are greyed out and show
  the sign, and the tab opens on the half that works.
- **Switched on but not answering is another problem**, so another sign: red, with the commands to
  restart the container and read its log. The content stays, because undoing a ticked homework
  matters most when something went wrong.
- Old addresses still work: `#scans/documents` → `#documents/scans`, `#stockage/files` →
  `#documents/files`.
- The steps are in `modules/SetupNotice.tsx`; a new optional module adds its entry there.

The screenshots above show the five-tab version.
