# ADR-0069: Passwords in the Database Are Encrypted, and Their Key Is Kept Elsewhere

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [ADR-0068](0068-giphy-connected-from-admin.md) (the first password in the database) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (Admin has no login yet) ·
the [picture](../../doc-as-code-architecture/) (*Passwords and Keys*)

## Context

Settings move from `.env` to Admin, so passwords and keys start to live in the database, beginning with the
Giphy key. A database file travels: it is copied for a backup, or sent along to find a bug. Whoever had it could read
every password in it with any SQLite tool.

They can't be hashed, the way a website keeps its users' passwords: the backend must send the real value to
Giphy, so it has to be able to get it back.

## Decision

- **Encrypted in the file.** A column holding a password, key, token or cookie has the type `EncryptedString`
  (`backend/app/db/secret_store.py`). It uses Fernet from the `cryptography` library: AES, with a check that
  the value wasn't altered.
- **The key is elsewhere.** `secrets/database.key`, a folder beside `compose.yml`, not the database's volume.
  Copying the volume, as the backup guide does, doesn't take the key along. Its file is readable by the
  backend's user only and never enters git or an image.
- **Nothing to do for a parent.** The key makes itself the first time it is needed, and is never replaced.
- **No plain text as a fallback.** If the key file can't be used, the password is refused, not stored.
- **Older values** are encrypted at the next start, and the file is rewritten: SQLite keeps old values in its
  free pages.
- **A test keeps the rule:** a column whose name sounds like a password but isn't encrypted fails.

## What it protects against

| Somebody has | Can they read the passwords in the database? |
|---|---|
| The database file, or a backup of its volume | **No** |
| `secrets/database.key` alone | No, there is nothing in it to open |
| Both, or the whole NAS, or an administrator account on it | **Yes.** The backend has to open them without anyone typing a password, so whoever has everything it has can too. |
| Access to Admin on the home Wi-Fi | Can't read them, but can replace or erase them, until ADR-0049's parent lock exists |

What isn't a password stays readable in the file: task titles, coins, children's ids, screen time.

**Not covered here,** because they aren't in the database: the Google files in `secrets/`, and the sign-ins each
module keeps on its own volume (Family Link, Steam, Family Safety, OneDrive). They were plain text until
[ADR-0076](0076-sign-ins-in-files-are-encrypted.md), which encrypts all but OneDrive's. The school
passwords were in `.env`; [ADR-0071](0071-school-logins-entered-in-admin.md) encrypts them the same way. Against stolen
disks, an encrypted NAS volume protects all of it at once; Synology offers it when a volume is created (DSM 7.2 and
later).

## Alternatives

- **Encrypt the whole database** (SQLCipher): hides the task titles too, but needs another SQLite build on every
  NAS type and makes repairs by hand harder. The key would still have to be on the NAS.
- **A password typed at each start:** the only thing that would resist a stolen NAS that is switched off. After
  a power cut the kiosk would wait for a parent. Not worth it for this household screen.
- **The key in `.env`:** one more line to fill in by hand, in a file that is often opened and copied.

## Consequences

- Losing `database.key` loses only the passwords: Admin asks for them again.
- Restoring a database on another NAS: bring the key separately, or enter the passwords again.
- One direct dependency more, `cryptography`, which the Google libraries already installed.
