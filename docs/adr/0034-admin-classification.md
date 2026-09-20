# ADR-0034: Classification in Admin — Editing the Rules and Reviewing Recent Scans

**Date:** 2026-09-20
**Status:** Accepted

**See also:** [ADR-0031](0031-rule-based-document-classification.md) (the rules being edited) ·
[ADR-0032](0032-classify-service-and-filing.md) (the service that stores them) ·
[ADR-0033](0033-documents-on-the-kiosk.md) (what a child sees) ·
[Classify scans](../how-to/classify-scans.md) (the command-line tuning tool this replaces for everyday use)

## Context

The classifier's built-in word lists were written from general knowledge of a French
collège, not tuned on the household's scans ([ADR-0031](0031-rule-based-document-classification.md)).
They will be wrong sometimes, and the fix — a nickname it does not know, a word that misleads,
a subject it does not have — is something a parent should be able to do from the app they
already use to run the household, not by editing a `classify.toml` on a NAS and restarting.

A parent also needs to *see* the effect: which scans it recognised, which it did not, and the
words behind each decision, so a rule can be judged by what it does to real documents.

## Decision

A **"🗂️ Classement des scans"** section in Admin, in two halves: the rules, and recent scans.

**The rules are stored in the classify container's own database, in the same shape a
`classify.toml` has.** One document holds the household's *edits* — extra nicknames per
child, and per subject the words added, words removed, and any subject the built-ins lack.
Because both sources go through one function (`rules_from_data`), a rule means the same
thing whether it came from the file or from Admin, and the command-line tool still works
against the same rules. Only the edits are stored, never the built-in words, so a later
improvement to the built-ins reaches every household except where they have overridden it.

**Admin can remove a built-in word, not only add.** A new `remove` key drops words (matched
ignoring accents and case) after any additions. A removed built-in word is shown struck
through and can be put back with one tap; a word the household added is simply deleted. This
was needed because the failure a parent actually hits is a *misleading* word — "volume" in a
soup recipe filed as maths — not a missing one.

**What the screen shows is what the engine does.** The screen is drawn from a description of
the rules built next to the code that applies them, and a test asserts, over several edit
combinations, that the words shown as live are exactly the words the classifier uses. (It
caught a real disagreement while this was built: a removed word on a custom subject was
still drawn as live.)

**Saving applies at once — to what is waiting, and only that.** A parent who has just fixed a
rule expects to see the effect, and a proposal that is now wrong should not stay on a child's
screen, so every save re-classifies the documents still pending and reports how many it looked
at and how many changed. Documents already filed are history and are never touched.

**Every edit is validated on the server, and a rule that would quietly do nothing is refused.**
An unknown key or an undetectable language is an error, not ignored. A new subject's name
becomes a **folder on the NAS**, so it must be a safe folder name (no path characters, not
`..`, at most 60 characters) and cannot be **"Autre"**, which is what a child picks when
nothing fits. Sizes are capped. The screen shows the server's own explanation in plain words.

**Bad stored rules cannot stop scanning.** If the stored edits ever stop validating (a later
version, or a hand edit of the database), the service falls back to the built-in words and
logs it, rather than failing every scan over a rules problem.

**A new subject is real everywhere.** Once created it appears in the list offered to children
on the kiosk (just before "Autre") and can be filed under; deleting it removes it from both.

**Admin calls the module directly**, as it does the homework module, because the rules are
this module's own and not part of any shared contract. That means the classify container now
**publishes port 8002** — [ADR-0032](0032-classify-service-and-filing.md) had said it published
none. The kiosk still goes through the backend; only Admin uses this port.

## Consequences

**Good**

- A parent can teach it a nickname, drop a misleading word, or add a subject in seconds and
  watch what changes, with no file editing and no restart.
- A mistaken edit is cheap: chips restore, a subject resets to its defaults, and everything
  can be reset at once.
- Tuning happens against the household's real scans, which is the only thing that will make
  the classifier accurate.

**Costs and risks**

- **The port has no authentication**, like every other port here: anything on the LAN can
  edit the rules or trigger a re-classification. The worst it can do is change proposals and
  add or remove subjects; it cannot delete a file, and filing is separate and guarded
  ([ADR-0032](0032-classify-service-and-filing.md)).
- **A save can change what a child is looking at.** The kiosk polls once a minute, so a
  proposal can change between two looks at the screen. Filing is still checked against the
  fixed subject list, so a stale tap is at worst filed under a subject that no longer suits.
- **Edits have no history.** There is no undo of a rules change beyond the per-word restore
  and the resets; the previous state is not kept.
- **Not built:** assigning a document to a child by hand (an unassigned scan is fixed by
  teaching it the name, then re-classifying), undoing a misfiled document, and editing a
  subject's language. Documents with no printed name at all still cannot be assigned.
- **Verified against the real service in a browser, not on the NAS.** The screen was driven
  against the real classify service — a nickname taught (the bulletin then reached the
  kiosk's list for that child), a misleading word removed (a wrongly-filed page became
  "no subject"), the reserved name refused with its explanation, a subject created and
  deleted, and each reset. The browser's visual rendering could not be captured in this
  session, so layout was checked structurally rather than by eye.
