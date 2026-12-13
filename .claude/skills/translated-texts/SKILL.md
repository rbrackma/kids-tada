---
name: translated-texts
description: Use whenever you add or change text a person reads on the kiosk (frontend/apps/screen) or in Admin (frontend/apps/admin) — labels, buttons, messages, titles, tooltips, aria-labels — or move a screen to the translation catalogs (ADR-0051). Keeps French, English and German in step so the build stays green.
---

# Translated texts (French, English, German)

The household picks one language in Admin (Système → 🌐 Langue); the kiosk and Admin read it
from `GET /config` (ADR-0051). Texts live in typed catalogs, not in the components.

## Where a text goes

| App | Catalogs | Hook |
|---|---|---|
| Kiosk | `frontend/apps/screen/src/i18n/{fr,en,de}.ts` | `const t = useT()` from `./i18n` |
| Admin | `frontend/apps/admin/src/i18n/{fr,en,de}.ts` | `const t = useT()` from `../i18n` (or `./i18n`) |

The shared helpers (`LANGUAGES`, `LANGUAGE_NAMES`, `useLocale`, `toLanguage`, `Plural`) are in
`frontend/packages/i18n`.

## Adding or changing a text

1. Add the key to `fr.ts` (the reference) — named for its meaning (`connections.steam.expired`),
   not its wording. Group it under the screen or component it belongs to.
2. Add the same key to `en.ts` and `de.ts`. Machine-written drafts are fine; no native review.
   A missing or extra key is a TypeScript error, so `python scripts/check.py frontend` fails.
3. In the component: `t('group.key')`, or `t('group.key', { name, date })` for `{name}` /
   `{date}` placeholders. A count-dependent text is a `{ one, other }` object, called with
   `{ count }`.
4. Dates, times and numbers: `toLocaleDateString(useLocale(), …)`, never a hard-coded `'fr-FR'`.

Household data — task titles, homework, grades, children's names, reward titles — is never
translated. Documentation (`docs/`) stays English only.

## Text from the backend

Anything a person reads that the backend produces should travel as a code and its params
(`{code: "steam.sign_in_expiring", params: {days: 3}}`), translated in the frontend from the
same catalogs. Not migrated yet (ADR-0051, step 4): until then it stays French.

## Migration status

Kiosk: the top bar and the ⚙️ Connexions dialog. Admin: the 🌐 Langue section. Everything
else is still French in the components; move a whole screen at a time, one PR each.
