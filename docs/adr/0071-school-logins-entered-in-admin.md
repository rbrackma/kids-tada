# ADR-0071: School Logins Are Entered in Admin, Encrypted; No Password in `.env`

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [ADR-0069](0069-passwords-in-the-database-are-encrypted.md) (the encryption) ·
[ADR-0022](0022-pluggable-homework-provider-module.md) and [ADR-0055](0055-schulmanager-online-school-module.md)
(the two school modules) · [Security](../security.md) (for parents)

## Context

The Pronote and Schulmanager passwords were in `.env`, in plain text. `.env` is opened often, copied to ask for help,
and given to every container that reads its settings there, so the Steam module could read the school password. A
mistyped password only showed as a failed sync, half an hour later. `FAMILYLINK_INITIAL_COOKIE`, a cookie that opens a
whole Google account, could be there too: an exception to
[ADR-0046](0046-screen-time-rewards-and-family-link.md) to be reviewed by the end of 2026.

## Decision

- **The parent enters each child's login in Admin → École → Connexion.** It goes straight to the school module, as
  the rest of that page does (ADR-0022). The backend never sees it.
- **Tried before it is kept.** The module signs in at the school. Refused, unreachable, or a second code asked for:
  Admin says which, and what was there before stays.
- **The module that uses a login keeps it,** encrypted in its own database (table `school_logins`), username
  included. No endpoint returns either.
- **One key per module:** `secrets/pronote/database.key` and `secrets/schulmanager/database.key`. compose mounts only
  that sub-folder, so a school module sees neither the Google files nor the backend's key. The two folders are in
  git (empty), because Docker on Synology doesn't create a missing one.
- **No folder, no storing.** With an older `compose.yml` the folder isn't mounted. A key made inside the
  container would vanish with the next update, so the module refuses, and keeps reading `.env` meanwhile.
- **`.env` is read once more, to move.** At start, a login found there is stored encrypted. From then on Admin
  has the last word: a login disconnected there doesn't come back from `.env`. The lines can then be
  deleted ([how](../security.md#moving-away-from-an-older-set-up)). Admin first reminded of it; removed as noise.
- **Schulmanager asks what it needs to know.** When a login covers several children or schools, Admin shows them to
  choose from; no more ids to look up. A new password counts for every child on the same login.
- **`FAMILYLINK_INITIAL_COOKIE` is gone.** The cookie is pasted to the module only. A cookie already stored stays.

What stays in `.env` is settings: names, ids, addresses, which modules run.

## Alternatives

- **All passwords in the backend's database:** one key and one place, but the backend would have to hand the
  password to the module at each start, and would hold secrets it never uses.
- **Mount the whole `secrets/` folder in each module:** simpler, but gives the school module the Google files.
- **Docker secrets:** still plain files on the NAS outside Swarm, edited by hand.

## Consequences

- Admin travels over plain `http` on the home Wi-Fi, so a password can be seen there while it is typed. This was
  already so for the Giphy key; [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) is the place to fix it.
- Anyone who reaches Admin can replace or erase a login, but not read it.
- The Family Link, Steam and Family Safety sign-ins were still plain files at this point:
  [ADR-0076](0076-sign-ins-in-files-are-encrypted.md) encrypts them too. OneDrive's stays in plain text, and it says why.
- `secret_store.py` exists three times. Modules share no code on purpose (ADR-0022).
