# ADR-0082: Écrans — One Page per System, and One Setting for the Whole Week

**Date:** 2026-12-24
**Status:** Accepted. Steps 1 and 2 built, and step 3 to look at; changing a Family Safety app from here is still to be tried, see [Progress](#progress).

**See also:**
- [ADR-0067](0067-admin-phone-first.md): the Admin pages this changes, §7 above all.
- [ADR-0046](0046-screen-time-rewards-and-family-link.md), [ADR-0048](0048-steam-playtime-rewards.md),
  [ADR-0066](0066-microsoft-family-safety-and-combined-rewards.md): Family Link, Steam and Family Safety.
- [ADR-0070](0070-hand-a-screen-time-system-back-to-its-own-app.md): who decides a system's limits.
- [ADR-0081](0081-protection-against-floods-of-requests.md): fewer calls to outside services.

## Context

Famille → Écrans held everything on one page: what waits for a parent, today's time, the reward rules, the
history, then Steam, Family Safety and Family Link, each with every child under each other.

- **The same hours for the whole week took seven changes**, one per day, per child, per system.
- Signing in and linking accounts, done once, came before the limits, which are changed more often.
- Family Safety was called "Windows" or "computer time". It is the name of Microsoft's app, which can cover
  more than a PC.
- Limits per app, which Family Link has, were not in Admin at all.

## Decision

### 1. Four buttons: Aujourd'hui, then the systems in alphabetical order

| Button | Address | What is there |
|---|---|---|
| 📅 Aujourd'hui | `#family/screen` | to grant, every child's time today, the rules, what was earned |
| 📱 Family Link | `#family/screen/familylink` | the limits there |
| 💻 Family Safety | `#family/screen/family-safety` | the limits there |
| 🎮 Steam | `#family/screen/steam` | the limits there |

- A system whose module isn't set up has no button. `GET /screen-time/providers` says so (`configured`).
- A system's page is loaded when it is first opened, so Écrans no longer asks all three services at once.
- **One child at a time on a system's page.** ADR-0067 §7 wanted no child switch, because a hidden child is
  one a parent forgets. That still holds for Aujourd'hui, which shows every child.

**The three pages are built the same way** (`system_page.tsx`), as other management tools are: the account that
manages, then those it manages.

1. **« Compte parent »** comes first: one folded line that says whether it is connected and whom it manages. Inside:
   the sign-in, whose account is whose, and who decides the limits. It opens by itself when the sign-in is missing
   or Kids-TaDa isn't in charge. (Until 2026-12-24 this was « Connexion et comptes », folded at the end.)
2. **Every child has a button**, linked or not; one without an account is marked « à relier ». At first only linked
   children had one, so a parent looking for the others found nothing.
3. **Behind an unlinked child's button are the steps to link them**: connect the parent account, add the child to the
   family there, tap their account. Steps already done are ticked, and only the current one is opened.

Admin → Système → Enfants has no linking of its own any more: each of its lines opens that child on the system's page.

**One parent account per system.** Each module keeps one sign-in, and every call uses it. That covers a household
whose children are in one family at the service, also with two parents in it. Children in two separate families
would need a second sign-in: its own encrypted file, its own renewal, and every link saying which one it belongs to,
in all three modules. Not built, because nobody has needed it; the page says so to a parent who looks for it. Its layout
leaves room for a second « Compte parent », with its children underneath.

**Connexions** says whom each account manages. The kiosk's ⚙️ names the children under each connection, and Admin →
Système → 🔌 Connexions shows the same list: Family Link, Family Safety, Giphy (for all the children) and Steam. It
repairs nothing itself: an account leads to « Compte parent », a child to their own steps or limits. The modules give
the children's ids in `/health` (`child_ids`), which the kiosk turns into the names it already has.

### 2. The week: whole, school and weekend, or day by day

- The page opens on the widest choice that is true for the saved limits.
- Choosing a wider one copies one day to the others, **on the page only**: nothing is sent before
  « Enregistrer », and going back brings the days back.
- The services still keep seven days, and saving sends seven. No new setting is stored.
- **Family Link** keeps bedtimes, not play hours. A day without a bedtime can't be given one from here, so it
  keeps its hours, and the page names it.
- **Steam and Family Safety** can hold several ranges in a day, set there. They are kept as they are. Making the
  whole week the same copies a day without them, or else the stretch from the first hour to the last.

### 3. The name is Family Safety

Everywhere a parent or a child reads it, instead of "Windows" or "computer time". The rewards it gives still
open Windows PCs only.

### 4. Limits per app, read on request (steps 2 and 3)

A button on the system's page reads the apps and their limits; they are not read on opening the page.

- **Family Link:** reading and writing a limit were tried on a real account
  ([spike](../spikes/familylink-write-spike.md)). The apps are grouped as there: with a limit, always allowed,
  blocked, and the others folded. A limit is set or taken away. Blocking an app, or always allowing it, stays in
  Family Link, and a limit is refused on such an app, because writing one would undo that choice.
- **Time earned today is shown apart.** A finished list raises an app's limit until midnight (ADR-0046). The
  parent sees and sets the limit without it; the earned minutes stay for today, and the new limit is what comes back
  at midnight.
- The list of apps is neither stored nor logged. Their pictures come from Google, as in Family Link.
- **Family Safety:** other projects read them with the sign-in Kids-TaDa already has, from an activity
  report. Their notes say it also lists apps that weren't used, but can miss one. Tried on a real family with
  `scripts/familysafety_apps_check.py`, which only reads (2026-12-24), then built **to look at only**: a limit or a block is changed in
  Family Safety, until writing one has been tried.
- **Steam:** Kids-TaDa handles the playtime of the whole account, not of one game.
- **Xbox stays out.** It needs a second sign-in, which Microsoft can ask for every day.

## Alternatives considered

- **« Écran – Steam », « Écran – Family Link »… as tiles of Famille.** Three more tiles beside the eight, for
  pages that belong together.
- **Buttons that copy a day to the others.** One more thing to understand, and the page stays seven lines long.

## Consequences

- Links to `#family/screen/steam` and the like open that page, `…/steam/<child>` that child on it, and `…/steam/accounts`
  « Compte parent ». A child tapped on the page is put
  in the address, so reloading keeps it.
- Saving a whole week in Family Link can be 14 writes, one after the other: the backend waits up to 90 seconds.

## Progress

- **Step 1 (2026-12-24):** the pages, the week and the name. Looked at in three languages with made-up data; not yet
  saved to real accounts.
- **Step 2 (2026-12-24):** Family Link's apps (`GET` and `PUT /people/{child}/apps` in the module). Tested against a
  made-up Google; the minutes used today and the pictures are read by the names other projects use, not yet seen on
  a real account. Two rewards on the same app on one day could leave part of the time after midnight: put right.
- **Every child and the parent account on each page, and Connexions (2026-12-24):** looked at with made-up data, three
  languages.
- **The app list folds back to one line** (2026-12-24), and opens again without another call to Google.
- **Step 3, to look at (2026-12-24):** Family Safety's Windows apps (`GET /people/{child}/apps` in the module), with the same fold.
  - The check on a real family gave the same apps over one day and over six, used or not, each with its rule. A limit is one allowance per
    weekday, as for the whole PC. Xbox listed nothing, and phones were refused (HTTP 400).
  - A rule can be empty, or switched off: such an app is shown without a limit. A limit that can't be read says so, instead of
    passing for none.
  - **Not known yet:** whether the list matches the Family Safety app name by name, what the minutes used look like (not shown), and
    whether a limit can be written.
