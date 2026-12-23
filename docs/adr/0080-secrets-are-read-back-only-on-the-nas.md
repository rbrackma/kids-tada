# ADR-0080: Secrets Are Read Back Only on the NAS

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (who can open Admin) ·
[ADR-0069](0069-passwords-in-the-database-are-encrypted.md) and
[ADR-0076](0076-sign-ins-in-files-are-encrypted.md) (encryption) · [Security](../security.md)

## Context

A parent types passwords, keys and tokens in Admin. Anybody on the home Wi-Fi can open Admin, a child included, and what
it shows crosses the Wi-Fi without encryption. So Admin must never show them again.

But a connection can fail, and then a parent needs to know whether the right thing was given: the wrong one of
Google's two files, half a cookie, an old key. With everything encrypted, even the owner of the NAS had no way to look.

## Decision

1. **No page and no endpoint ever gives a secret back**, whole or shortened. This doesn't change later, not even with a
   password on Admin.
2. **What is given is tried first**, and refused with the reason. A file that isn't a Google token, or Google's *app* file
   given in its place, is recognised and named.
3. **Under each form, « Ça ne marche pas ? »** says what is probably wrong and shows a made-up example of a right one.
4. **As a last resort, the NAS shows it.** `scripts/show-secrets.sh`, run there by an administrator, asks the container
   that holds the secret (`python -m app.show_secret`). Without a name it only says what is kept and whether it can still be opened.

## Consequences

- Reading a secret needs an administrator account on the NAS. Whoever has one could already read everything
  ([Security](../security.md)), so this opens nothing new.
- `show_secret.py` is in each image, but nothing in the running app imports it; a test in the backend checks that.
- A new module with a secret brings its own `show_secret.py`, its line in the script and its help in Admin
  (skill `sensitive-data`).
- The values appear on the screen of whoever runs the command. The script says to close the window and send them to nobody.
