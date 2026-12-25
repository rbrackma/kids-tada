# ADR-0074: Frequently Asked Questions, on the Kiosk and in Admin

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [Security](../security.md) · [ADR-0050](0050-help-and-assistance-on-the-kiosk.md) (Help on the kiosk) ·
[ADR-0051](0051-multi-language-ui.md) (languages)

## Context

« Where are my passwords, and are they safe? » had an answer, but in English, in a file on GitHub. Parents ask it in
front of the kiosk or with Admin in their hand.

## Decision

- **One list, shown in two places:** a « Questions » tab in the kiosk's « Aide », and Système → Questions in Admin, also
  in Admin's menu. It is written once, in `frontend/packages/i18n/src/faq/`, in French, English and German. A question
  missing in one language fails the build.
- **Six subjects:** before you start (since 2026-12-25: kidstada.fr and the project's Discussions send people here before
  they ask), my passwords, the home network, the family's data, updates, every day.
- **Short, and honest.** A few sentences each, folded until tapped. What isn't protected is said as plainly as what is.
- **More detail is one tap away:** some answers link to the database or architecture page.
- **Updates (2026-12-24)** say where a release comes from, what Watchtower does with it at home, and why the database
  may ask for an update, with a picture of that message. Links to GitHub are QR codes on the kiosk. The pictures are
  `public/faq/updates.database-<language>.png` in each app, taken from the real message with sample data: take them again when it changes.
- **Part of the app, not fetched:** it can be read when the backend is down.
- **No secret and no address in it:** children read the kiosk too. An answer says that Admin has no password; it doesn't
  say where Admin is.

## Alternatives

- **A page in `docs/`:** English only, and away from where the question comes up.
- **Two lists, one per app:** they would drift apart.

## Consequences

- An answer can become wrong when the code changes. The `sensitive-data` skill asks for it to be corrected in the same
  pull request.
