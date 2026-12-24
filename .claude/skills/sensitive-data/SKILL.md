---
name: sensitive-data
description: Use whenever you add or change a module, feature, setting, endpoint, table or column in Kids-TaDa — above all when it signs in to a service or handles a password, key, token, cookie, username or a child's private data. Checks that secrets are encrypted before they are stored, never shown again or logged, and that the open stretch over plain http is said to the parent, with docs and FAQ kept true (ADR-0069, ADR-0071, ADR-0075, ADR-0080).
---

# Sensitive data in a new module or feature

Ask first, and answer in the pull request, even if the answer is "none":

1. **What sensitive data does it touch?** A secret (password, key, token, cookie, login name) or private data (homework,
   grades, file names, times)?
2. **Where does it rest, and where does it travel?**

## Secrets: rules

- **Entered in Admin, never in `.env`.** Tried with the service first; stored only if it works. A refused one leaves the
  old one in place.
- **Encrypted at rest.** Column type `EncryptedString`; call `ensure_key()` before accepting one, and refuse it when there is no
  key. Copy the pattern from `modules/pronote/app/db/secret_store.py`.
- **A key of its own.** A new module gets `secrets/<module>/`, mounted for it alone in `compose.yml`, never on the
  volume that holds its database.
- **A file instead of a column** (a session, a cookie jar): copy `modules/steam/app/services/secret_file.py` and its test
  (ADR-0076). The file and its key are never in the same place. No test finds a forgotten one, so look for
  `write_text`. If somebody else's program needs it plain, say so in `docs/security.md`, with what it opens.
- **Never given back. This rule never changes** (ADR-0080), whoever asks and however handy it would be. Once given, no page
  and no endpoint returns it, not even shortened, not even to the parent who typed it: only `ok`, `broken` or
  `disconnected`. Never in a log, an error message, a URL, a QR code, the browser's `localStorage`, or a screenshot.
- **Outside the house: HTTPS only,** with the certificate checked.
- **A connection that fails can still be understood.** Under its form, Admin says what is probably wrong (wrong file, expired) and
  shows what a right one looks like, with a made-up example: `<SecretHelp what="…" />`. As a last resort it explains
  how to read the value back **on the NAS**: `sudo sh scripts/show-secrets.sh <name>`, which runs `python -m app.show_secret` in
  the module's container. A new secret gets all three. The running app never imports `show_secret` (a test checks it).
- **Can be erased:** « Déconnecter » removes it from the NAS.

## The open stretch: plain http at home

From the phone to the NAS, Kids-TaDa uses `http` (ADR-0075). Anything typed in Admin can be read on the Wi-Fi while it
travels. So:

- Send a secret **once**, in the body of a request, straight to the part that needs it.
- Prefer a sign-in where no password crosses Kids-TaDa: the service's own page, a QR code, a token.
- Don't claim it is secure. Texts and docs say that this risk exists, and link to
  `docs/how-to/encrypt-home-traffic.md`.
- Don't invent encryption in the page: the key would travel the same way.

## Calls to an outside service

A page that asks again and again must not use up a quota or get the account locked (ADR-0081). A request that calls outside goes
through `app/services/pause.py`:

- **It reads:** `pause.once(key, call)`, or `Depends(get_reader)` in the screen-time modules. The key holds the kind of call and
  the child, never the time.
- **It tries a password or a key:** `pause.allow(key, times)`, then « wait a minute » in the three languages.
- **It changes something:** no pause, but `pause.forget()` afterwards.

## Private data

- Keep only what a screen shows. Children by id (`child1`), never by name, in databases and logs.
- The kiosk is read by everyone in the room, and Admin and every published port by everyone on the Wi-Fi (ADR-0049): "a child
  opens this address: what do they see, what can they change?"
- **A new address of the backend asks for Admin's code by itself.** Add it to `OPEN` (`backend/app/api/admin_code.py`) only if the kiosk
  or a module needs it, and it neither shows nor changes what is a parent's.
- **A module publishes no port** in `compose.yml`. What a parent needs of it goes under `/admin/…` in the module, and Admin reaches it
  through `backend/app/api/module_gate.py`, behind the code (ADR-0084).

## In the same pull request

- [ ] `doc-as-code-database/descriptions.toml` explains each new column, then `python scripts/database_docs.py`
- [ ] `docs/security.md`: a line in "Where everything is"
- [ ] *Passwords and Keys* in `doc-as-code-architecture/`, for a new secret; Flow 11 in `doc-as-code-specifications/` if the
      path differs
- [ ] The FAQ still tells the truth: `frontend/packages/i18n/src/faq/{fr,en,de}.ts`
- [ ] `app/show_secret.py` and its line in `scripts/show-secrets.sh`; `<SecretHelp>` under the form
- [ ] A new call to an outside service has its pause, and a test that asks three times and counts one call
- [ ] A test that reads the database **file** and doesn't find the secret in it, and one that no answer contains it
- [ ] Made-up values in tests and examples; no real name, id or secret in the repository
