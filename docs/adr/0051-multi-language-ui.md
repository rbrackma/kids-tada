# ADR-0051: Multi-language Kiosk and Admin — French, English, German

**Date:** 2026-12-13
**Status:** **Accepted** (2026-12-13), with the household's answers to the open questions
recorded under [Decisions taken](#decisions-taken). **Built**, see
[Progress](#progress).

**See also:** [ADR-0036](0036-configurable-reward-unit-icon.md) (an Admin-chosen household setting,
the same pattern) · [ADR-0050](0050-help-and-assistance-on-the-kiosk.md) (help texts) ·
[ADR-0043](0043-admin-modules-panel-and-tabs.md) (module panel texts from the backend)

## Context

Every screen is in French today, written straight into the components: roughly **400–600
strings** across the kiosk and Admin, plus some French text produced by the backend. Examples:
the module panel's titles and warnings in `backend/app/services/modules.py`, error details, and
the Steam and Family Link modules' messages. The household wants **French, English and German**,
chosen in Admin.

This touches every screen and every future change, so the design is mostly about maintenance:

- A string added in one language and forgotten in another must be **caught by the build**, not
  found by a parent.
- Adding a string must stay one obvious step.
- There must be no new runtime service and no extraction tool to run by hand.

## Decision

### Scope

| Translated | Not translated |
|---|---|
| Kiosk and Admin interface text, kiosk messages and cards, the help and "ask an AI" texts (ADR-0050), dates and numbers | **Documentation** (`docs/`, doc-as-code pages): English only; translating it would double its maintenance |
| | **Household data**: task titles from Google Tasks, homework and grades from Pronote, children's names, reward titles |
| | Logs, ADRs, code comments |

### The setting

- **One household language** (`fr`, `en` or `de`), chosen in Admin (**Paramètres → Langue**) and
  stored by the backend like the reward-unit icon (ADR-0036).
- **It reaches the screens through `/config`:** the kiosk and Admin follow it, with no reload
  needed beyond their usual poll.
- **The default is `fr`,** so nothing changes for the household until someone changes it.
- **Optional later:** a per-browser override for Admin, stored only in that browser.
- **Kiosk cache:** a cache from before this change has no `language`, and reads as `fr`
  (kiosk-cache-safe-changes).

### The mechanism: typed catalogs, checked by the build

- **A small shared package, `frontend/packages/i18n`.** It provides `t(key, params)`, a
  `useT()` hook bound to the household language, and `{name}` interpolation. Plurals use
  `Intl.PluralRules`, dates and numbers `Intl.DateTimeFormat` / `NumberFormat`, all built into
  the browser.
- **The catalogs are TypeScript objects**, one per app plus a shared one: `fr.ts` is the
  reference; `en.ts` and `de.ts` are typed as "the same keys as `fr`".
- **The build catches gaps:** a key missing in English or German, or one that no longer exists
  in French, is a **TypeScript error**. It fails `tsc`, so `python scripts/check.py frontend` and
  CI fail too. No separate checker to maintain.
- **Keys name a meaning, not a sentence:** for example `rewards.claim` or `steam.connected_until`.
  A wording change then touches only the catalogs.
- **Why not i18next / FormatJS:** at a few hundred strings, compile-time completeness beats
  runtime "missing key" warnings, and a 100-line helper costs less to own than a library and its
  extraction tooling. It can still be swapped for one later, since the components only see
  `t()`.

### Text that comes from the backend

- **The backend sends codes, not sentences**, for anything a person reads. For example a module
  warning becomes `{code: "steam.sign_in_expiring", params: {days: 3}}`, translated by the
  frontend from the same catalogs.
- **Migration is gradual:** the module panel first (ADR-0050 needs it), then error messages.
  Until a message is migrated it stays in French. The ADR records it as a known gap, not a
  silent one.
- **Exception:** the "ask an AI" question is built by the kiosk in the household language, and
  asks the assistant to answer in that language.

### Process

- **Every PR that adds a string adds it in all three catalogs.** The build refuses otherwise.
- **The English and German texts are machine-written** and ship as they are, without a
  native-speaker review. A wording a parent finds odd is fixed in the catalog like any other
  change.
- **A short checklist** (a repo instruction file) says where a new string goes, and how to turn
  a backend message into a code.

### Migration, in reviewable steps

| Step | Content |
|---|---|
| 1 | The `i18n` package, the household language setting (backend, `/config`, Admin → Paramètres), the kiosk's top bar and ADR-0050's help |
| 2 | The rest of the kiosk |
| 3 | Admin, one tab per PR |
| 4 | Backend messages as codes: module panel, errors, then the modules' messages |

Each step is a PR on its own, with the checks green. Until step 3 ends, Admin is a mix of
languages, but never in a broken state: an untranslated screen stays in French.

### Progress

- **Step 1, part one (2026-12-13):** the `@kids-tada/i18n` package (`frontend/packages/i18n`),
  the household language (`language_settings` table, `GET`/`PUT /admin/language`, `language` in
  `/config`), Admin → Système → 🌐 Langue, and the kiosk's top bar and ⚙️ Connexions dialog in
  three languages. The checklist for new texts is the `translated-texts` skill
  (`.claude/skills/translated-texts/SKILL.md`). Still to come in step 1: ADR-0050's help.
- **Step 2:** the rest of the kiosk.
- **Step 3 (2026-12-21):** all of Admin, in one go rather than one tab per PR, together with
  English addresses (ADR-0065). `frontend/scripts/check-texts.mjs`, part of
  `scripts/check.py frontend`, now refuses a text written in a component: the type-check only
  sees keys, so a sentence that never reached a catalog used to stay French unnoticed.
- **Step 4, part one (2026-12-21):** codes next to the French text for the modules panel
  (`detail_notes`, `warning_note`), the Google Tasks list warnings (`code`, `params`) and Family
  Link's schedule (`error_code`). Fields are added, none removed, so an older screen still works.
  Still text then: the error `detail` of failed requests, the Steam module's own sign-in page, and
  the read-me inside the offline pack.
- **Step 4, part two (2026-12-24):**
  - **Failed requests carry a code in a header, `X-Error-Code`** (`backend/app/core/error_codes.py`), next to
    the unchanged English `detail`. The Steam, Family Link, Family Safety and scan modules send it too, and
    the backend passes theirs on. A header, not a field, because `detail` had to keep its shape for older
    screens. Admin turns it into a sentence in `frontend/apps/admin/src/request.ts`. Without a code it knows,
    Admin shows a general sentence for that kind of refusal, then the server's words in brackets. A test fails
    when a code has no sentence.
  - **The sign-in pages of Steam and Family Safety** (the second was missing from this list) follow
    `?lang=`, which Admin's link adds. Opened by hand, they follow the browser's language.
  - **The whole offline pack**, not only its read-me: the page itself was French too. It keeps the language
    chosen in Admin when it was made.
  - Not translated on purpose: technical reasons in brackets, logs, and answers no screen shows.
- **A fourth language, Dutch (2026-12-27):** `nl`, worded as in Belgium and shown with the flag of the Netherlands. It is
  everywhere the other three are: kiosk, Admin, questions and answers, the demos, the sign-in pages, the offline pack and the
  "screen too old" banner. Machine-written like English and German. Task lists in Google keep their French or English day codes.

## Consequences

- Three languages for everything a person reads on the screens; documentation and household data
  stay as they are.
- **Every future UI change costs about three times the strings.** It's caught by the build, so
  it can't silently drift.
- **Components change shape:** visible text becomes `t('…')`. The migration touches nearly every
  screen file once.
- **No new service or runtime dependency;** the language travels in `/config`.
- **Not addressed:** right-to-left languages; translating household data; a per-child language
  (decided against, below).

## Decisions taken

The household's answers to the questions this ADR asked when proposed (2026-12-13):

1. **One language for the whole household**, chosen in Admin. No per-child kiosk language.
2. **Machine-written German (and English) texts are fine**; no native-speaker review before
   release.
