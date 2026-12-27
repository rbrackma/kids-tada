---
name: on-off-switches
description: Use whenever a setting in Admin (frontend/apps/admin) or on the kiosk (frontend/apps/screen) has two answers — on or off, yes or no, « Kids Tada or only Steam » — or whenever you are about to add a checkbox, radio buttons or two choice cards with explanations. Such a setting is one small switch with one short line of text, the same for every module and system.
---

# On or off is a switch

**Two answers make one switch, not two cards.** Two cards with a paragraph each fill a phone's screen, and are read
once. First case: « Qui décide des limites ? » for Steam, Family Link and Family Safety (ADR-0070).

## Which control

| Case | Use, in `frontend/apps/admin/src/ui.tsx` |
|---|---|
| On or off, applied at once | `<Switch>` |
| On or off in a form with a « save » button, or several picks from a list | `<Check>`: nothing happens until it is saved |
| Two to five answers of equal weight, none of them « off » (Google Tasks or Kids-TaDa, a child, a day) | `<Choice>`, or the pair in `SourceChoice` |

## Rules for a switch

- **The title says what is true when it is on**, and doesn't change: « Kids Tada gère les limites ». Never a question,
  never « Désactiver … ».
- **One line under it, for the position it is in now**: two texts, `on` and `off`, of one or two short sentences. Say what
  changes for the family. The rest goes in the guide or the ADR.
- **Don't repeat it elsewhere.** A chip or notice is only for the unusual position (« ⏸ Sans Kids Tada »).
- **It moves when the backend has agreed.** Meanwhile it is `disabled`; if it fails, a `<Note>` under it says so.
- **Something is lost by switching?** Ask first, see `homemade-popups`. If switching back restores it, don't ask.
- **The same setting for several systems is one component** that takes the system's name, like
  `main/managed_by.tsx`. Never a copy per system.

On the kiosk, the same rules, with `role="switch"` and `aria-checked`, at least 44 px high.

## Check

At 360 px, in French, English, German and Dutch: the title fits beside the switch, on or off can be told without colour, and a
failed change leaves the switch where it was.
