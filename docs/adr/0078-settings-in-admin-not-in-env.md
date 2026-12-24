# ADR-0078: Settings Live in Admin, `.env` Only Says What to Start

**Date:** 2026-12-23
**Status:** Accepted

**Supersedes:** [ADR-0011](0011-configurable-children-via-env.md) (children in `.env`), and the way
[ADR-0013](0013-configurable-coin-pooling.md) and [ADR-0055](0055-schulmanager-online-school-module.md) are switched on ·
**See also:** [ADR-0043](0043-admin-modules-panel-and-tabs.md) (modules panel) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (nothing from Admin on the kiosk) ·
[ADR-0071](0071-school-logins-entered-in-admin.md) (logins in Admin)

## Context

Adding a child meant editing `.env` over SSH, with a number, an id, a prefix and two file names, then restarting.
Linking that child to Steam meant copying a 17-digit number by hand. Turning a module on took two lines that had to
agree. One wrong line, and the module was red in Admin without saying what to do about it.

## Decision

**One question decides where a setting lives: does Docker need it before Kids-TaDa runs?** If yes, `.env`. If no, Admin.

| Setting | Where |
|---|---|
| Children: name, colour, coin pot, Google connection, list prefix | Admin → Système → 👧 Enfants |
| Which Steam, Microsoft or Google account belongs to which child | Admin → 📱 Écrans → the system's section, chosen from a list |
| Coins per task, homework, grade, filed scan | Admin → 🪙 Pièces |
| Days of homework shown; which school module the kiosk reads | Admin → École → Devoirs |
| Which optional modules run | `.env`: `COMPOSE_PROFILES`, and nothing else |
| NAS folders, user ids, the OneDrive folder | `.env`: Docker mounts them |
| `TIMEZONE` | `.env`: every container reads it as it starts. Admin shows it |
| Expert options (`STEAM_GRANT_METHOD`, scan resolution, intervals) | `.env`: rarely touched, and Admin stays short |

**A profile is the only switch.** The backend finds a module by its container name, so the `*_PROVIDER_URL` lines and
`SCHOOL_MODULE_URL` are gone. They still work outside Docker, for development.

**Nothing is copied from an older `.env`.** Until 2026-12-23 its values were copied into the databases once, at the first start.
The household had made that start, so the copying was taken out: two places for one setting is what this ADR is against.
`scripts/check-env.sh` says which old lines can be deleted.

**A problem leads to its repair.** The same check feeds two screens:

- **Admin → Modules** puts what's broken first (« 🔧 À réparer »), with one button that opens the exact section where it
  is put right. What only the NAS can fix shows the command and the guide.
- **The kiosk's ⚙️** shows one card per module with a problem: what is wrong, the path in Admin in words, and a QR code to the
  guide. No link into Admin: a child uses this screen. A module that stops answering is reported at the
  second look, not during a restart.

## Alternatives considered

- **Admin writes `.env` and restarts containers.** It would need access to Docker, which amounts to full control of
  the NAS, behind a page that has no password yet.
- **Keep the children in `.env`, move the rest.** The children are what a family changes first.
- **One database for all modules.** Each module keeps its own accounts, so it still works, and still can be removed, alone.

**Removing a child** (added 2026-12-23) takes them off the screens and deletes nothing. The button and « Enfants retirés » share the 📦 sign, not a bin. It needs the child's name typed, checked by the backend too. `CHILD_DELETION_ONLY_ON_NAS=true`
locks it: Admin and its API refuse, and `scripts/remove-child.sh` does it on the NAS. This one setting is in `.env` on
purpose: Admin has no password, so a lock kept there could be opened by whoever it should stop.

**Every line of `.env` is optional** (added 2026-12-24). Without them: `Europe/Paris`, no demo child, and the database in
`data/kids-tasks.db`. The file is only for what is different in a house. Docker still wants it to exist, even empty: saying
« not required » needs a newer Docker Compose than many NAS have. `scripts/build-from-source.sh` makes one if there is none, and
`scripts/check-env.sh` names the lines that only repeat what happens without them.

## Consequences

- Nothing to restart after a change in Admin.
- The children's names and accounts are now in the databases: a backup must include them ([Security](../security.md)).
- Removing a child only hides them. Coins and history stay, and « Remettre » brings them back.
- **The name is written twice with OneDrive:** Docker mounts the child's folder before Kids-TaDa runs, so
  `STORAGE_CHILD1_FOLDER` (`CHILD_1_NAME` until 2026-12-24) stays in `.env` and must match Admin.
- A child's account can't be changed while extra time given today still has to be taken back on it.
- Admin still has no password ([ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md)): whoever opens it can now
  change more than before.
