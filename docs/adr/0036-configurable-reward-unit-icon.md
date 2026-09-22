# ADR-0036: Configurable Reward-Unit Icon (Coin / Star / Heart)

**Date:** 2026-09-20
**Status:** Accepted

**See also:** [ADR-0028](0028-grades-on-the-kiosk.md) (the `GradeSettings` singleton-row pattern
this reuses)

## Context

The kiosk and Admin hardcode 🪙 everywhere a coin balance, cost, or penalty is shown. A parent
asked to pick a different symbol — a star or a heart — for the household's reward currency
instead. The word "coin"/"pièce" never actually appears as text on the kiosk (only the emoji
does), so this is purely a glyph swap: no coin math, ledger, or French copy changes.

## Decision

**A new household-wide singleton row**, `RewardUnitSettings` (`app/models.py`), same shape as
`GradeSettings`: one row, id `"global"`, a single `unit` column (`"coin" | "star" | "heart"`,
default `"coin"`). `app/services/reward_unit.py` exposes `get_reward_unit`/`update_reward_unit`,
and `GET`/`PUT /admin/reward-unit` (`app/api/reward_unit.py`) let Admin read and change it.

**`GET /config` also carries `reward_unit`.** Both frontends already fetch `/config` once at
startup for the children list — piggybacking the unit there means neither app needs a second
request just for this.

**The unit → glyph mapping lives in each frontend**, not the backend: `{coin: '🪙', star: '⭐',
heart: '❤️'}`. The backend only ever hands out the enum value; rendering is a UI concern. Each
app provides the resolved icon through a small React context (`RewardUnitContext`) so the ~15
components that render the glyph read it with a one-line hook instead of threading it through
props.

**Scope: icon only.** Every French label that spells out "pièce(s)" (e.g. "Ajuster les pièces")
is untouched — rewriting them for "étoile(s)"/"cœur(s)" would also need correct grammatical
gender agreement throughout Admin, which was explicitly declined as out of scope.

## Consequences

- Changing the unit in Admin is a two-field PUT; both apps pick it up on their next `/config`
  fetch (page load for Admin, page load or the kiosk's own "🔄 Rafraîchir" for the kiosk — neither
  app currently polls `/config` on an interval, consistent with how the children list itself
  already behaves).
- Admin's own reflection of a saved change is immediate (the save handler updates the same
  top-level state that feeds the context), without a page reload.

## Addendum (2026-09-22): adding a unit

A 💩 `poop` unit ("Cacas") was added on request. Adding another unit means adding its key in
five places, all of which must agree:

1. `backend/app/services/reward_unit.py` — `UNITS` (the allow-list the PUT validates against)
2. `frontend/apps/admin/src/shared.tsx` — `UNIT_ICONS` (key → emoji)
3. `frontend/apps/admin/src/main/coins.tsx` — `REWARD_UNIT_OPTIONS` (the Admin dropdown label)
4. `frontend/apps/screen/src/App.tsx` and `backend/app/templates/offline_kiosk.html` — their own
   `UNIT_ICONS` copies for the kiosk and the offline kiosk

## Addendum (2026-09-22): custom emoji

Admin's dropdown also offers **✏️ Personnalisé…**, which reveals a text field for any emoji. A
custom unit is stored in the same `unit` column as the emoji itself (not as a key), so no schema
change was needed. `update_reward_unit` accepts either a preset key or a custom value of 1–16
characters containing no ASCII, whitespace or control characters — enough for ZWJ sequences,
flags and skin tones, while rejecting plain text and mistyped keys. Each frontend resolves the
stored value with `unitIcon()`: preset key → its emoji, other non-ASCII value → shown as-is,
anything else → 🪙. The kiosk and offline kiosk render it through `textContent`/React text, never
as HTML.
