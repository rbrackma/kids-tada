---
name: homemade-popups
description: Use whenever Admin (frontend/apps/admin) or the kiosk (frontend/apps/screen) has to ask « are you sure? », announce an error or show anything on top of the page — a confirmation before deleting, resetting or disconnecting, a message, a dialog — or whenever you are about to write confirm(), alert() or prompt(). Kids-TaDa shows its own pop-ups, never the browser's.
---

# Pop-ups are Kids-TaDa's own

**Never `confirm()`, `alert()` or `prompt()`.** The browser's pop-up starts with the NAS's address, looks like a warning from
somewhere else, says « OK » whatever it does, and can be blocked by the browser. `node frontend/scripts/check-texts.mjs`
(part of `python scripts/check.py frontend`) fails on one.

## First: is a pop-up needed?

| Case | Use |
|---|---|
| Deleting one line | `<DeleteButton>` in `ui.tsx`: two taps on the 🗑, no pop-up |
| Emptying a history | `<DeleteAllButton>` or `<HistoryList>`: they ask by themselves |
| An error or a success beside a form | `<Note>`: it stays where the person looks |
| Something that can't be undone, or touches many things | `ask`, below |
| Removing a child, or as serious | Type the name to confirm, see `RemoveChild` in `children.tsx` |

## In Admin: `ask` and `tell` (`frontend/apps/admin/src/dialog.tsx`)

```tsx
if (!await ask(t('rewards.confirmDelete'), { yes: t('common.delete'), danger: true })) return
tell(t('common.failed'))
```

- **`yes` says what happens** (« Tout supprimer »), never « OK » or « Oui ».
- **`danger: true`** when something is lost: red button and 🗑️.
- **The text** starts with the question, then says what is lost and what stays: « Vider tout cet historique ? Les pièces ne
  changent pas. » Up to the first « ? » is the title, the rest goes under it.
- Cancel has the focus; Escape, a tap beside the card and « back » all mean no. Keep it so.
- `ask` waits: a value read before it can be old after it.

## On the kiosk

It has no `ask`, and old tablets don't know `<dialog>`. Do as `GoogleConnection.tsx`: a portal, `role="dialog"`,
`aria-modal="true"`, a white rounded card on a dark veil. A child reads it: short words, big buttons, nothing that is
destroyed by one tap. If a second one is needed, share that card rather than copy it.

## Check

At 360 px and on a computer: the buttons fit, Escape cancels, and the action runs only on the named button.
