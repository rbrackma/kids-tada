# ADR-0076: The Sign-Ins Kept in Files Are Encrypted Too

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [ADR-0069](0069-passwords-in-the-database-are-encrypted.md) and
[ADR-0071](0071-school-logins-entered-in-admin.md) (passwords in the databases) · [Security](../security.md)

## Context

Five sign-ins were plain files: Google Tasks in `secrets/`, and Family Link, Steam, Family Safety and OneDrive on their
own volumes. A backup of a volume gave them away. Family Link's is the worst: it opens the parent's Google account.

## Decision

| Sign-in | File | Key |
|---|---|---|
| Family Link, Steam (and its PIN), Family Safety | On the module's volume, encrypted | `signin.key` in `secrets/<module>/`, given to that module only |
| Google Tasks token | In `secrets/`, encrypted | `google.key` on the backend's volume, beside the database |
| OneDrive | **Stays in plain text** | None, see below |

- **The file and its key are never in the same place.** The Google token is already in `secrets/`, so its key goes to the
  other side.
- **Existing files are encrypted at the first start,** in place. Nobody signs in again. A Google token copied into `secrets/`
  later is encrypted the first time it is used.
- **No key, no new sign-in.** With an older `compose.yml` the key's folder isn't there: the module refuses a new sign-in
  and says what to do. One that already works goes on working in plain text, renewals included, and the log says so.
- **A lost key means signing in again.** For Google: copy the token from your computer again, or make a new one.

## OneDrive stays in plain text

Its sync engine is somebody else's program (`driveone/onedrive`). It reads its token file and replaces it by itself, and
can't open an encrypted one. Decrypting it at each start and encrypting it back at each change would work until the
first power cut at the wrong moment, and then the child has to sign in again. The token opens that child's OneDrive,
and can be cancelled from the Microsoft account.

## Also in plain text

`google-api-credentials-….json` names the app, and opens no account by itself. Kids-TaDa on the NAS never reads it: it
is only needed on the computer that makes the token, and can be deleted from the NAS.

## Alternatives

- **Moving the sign-ins into the databases:** more change, for the same protection.
- **One key for everything:** each module could then open the others' sign-ins.

## Consequences

- Going back to an older version means signing in again: it can't read the encrypted files.
- Old backups, and possibly freed parts of the disk, still hold the plain files.
- Somebody with the whole NAS can still read everything.
