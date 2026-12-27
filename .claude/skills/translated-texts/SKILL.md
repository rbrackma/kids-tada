---
name: translated-texts
description: Use whenever you add or change text a person reads on the kiosk (frontend/apps/screen) or in Admin (frontend/apps/admin) — labels, buttons, messages, titles, tooltips, aria-labels — or move a screen to the translation catalogs (ADR-0051). Keeps French, English, German and Dutch in step so the build stays green.
---

# Translated texts (French, English, German, Dutch)

The household picks one language in Admin (Système → 🌐 Langue); the kiosk and Admin read it
from `GET /config` (ADR-0051). Texts live in typed catalogs, not in the components.

## Where a text goes

| App | Catalogs | Hook |
|---|---|---|
| Kiosk | `frontend/apps/screen/src/i18n/{fr,en,de,nl}.ts` | `const t = useT()` from `./i18n` |
| Admin | `frontend/apps/admin/src/i18n/{fr,en,de,nl}.ts` | `const t = useT()` from `../i18n` (or `./i18n`) |

The shared helpers (`LANGUAGES`, `LANGUAGE_NAMES`, `useLocale`, `toLanguage`, `Plural`) are in
`frontend/packages/i18n`.

## Adding or changing a text

1. Add the key to `fr.ts` (the reference) — named for its meaning (`connections.steam.expired`),
   not its wording. Group it under the screen or component it belongs to.
2. Add the same key to `en.ts`, `de.ts` and `nl.ts`. The Dutch is the one of Belgium: gsm, boekentas, punten, je. Machine-written drafts are fine; no native review.
   A missing or extra key is a TypeScript error, so `python scripts/check.py frontend` fails.
3. In the component: `t('group.key')`, or `t('group.key', { name, date })` for `{name}` /
   `{date}` placeholders. A count-dependent text is a `{ one, other }` object, called with
   `{ count }`.
4. A sentence with a link, a bold word or a code in it is one key with a `{placeholder}`, filled by
   `<Rich text={t('…')} nodes={{ link: <a …/> }} />` (Admin, `ui.tsx`). Never glue pieces together:
   the word order differs per language.
5. Dates, times and numbers: `toLocaleDateString(useLocale(), …)`, never a hard-coded `'fr-FR'`.

Household data — task titles, homework, grades, children's names, reward titles — is never
translated. Documentation (`docs/`) stays English only.

## Text from the backend

Anything a person reads that the backend produces travels as a code and its params
(`{code: "steam_expiring", params: {days: 3}}`), translated in the frontend from the same
catalogs. Examples: `Note` in `backend/app/services/modules.py` with `noteText` in
`frontend/apps/admin/src/modules/ModulesPanel.tsx`; `ListIssue` with `issueReason` in
`main/tasks.tsx`. Add the code next to the existing text rather than replacing it, and show that
text for a code the screen doesn't know: the kiosk, Admin and backend are not updated at the same
second.

**A failed request** whose reason a parent should read: keep the English `detail` and add
`headers=coded("module_off")` (`backend/app/core/error_codes.py`; in a module,
`headers={"X-Error-Code": "…"}`), plus a sentence under `failure.code` in Admin's four catalogs. In Admin
use `call` and `errorText(e, t)` from `request.ts`, never `e.message`.

**Pages outside the two apps** keep their four languages next to them: `login_page.py` in the Steam and
Family Safety modules, `offline_readme.py` and `templates/offline_kiosk.html` in the backend.

**The demo** (ADR-0058) writes the made-up family itself in every language: `frontend/apps/screen/src/demo/fixtures.ts`,
`frontend/packages/demo-tour` and the table in `scripts/record_admin_demo.py`. The product page has its own texts in `site/page.js`.

## Migration status

The kiosk and Admin are done. `node frontend/scripts/check-texts.mjs` (part of
`python scripts/check.py frontend`, so also of CI) fails on a text written in a component. If it is
wrong about a line — a value a module stores in French — end the line with `// i18n-ok: why`.


Admin addresses (`#homework/school`) are ids, not texts: always English.
