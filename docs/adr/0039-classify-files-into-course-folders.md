# ADR-0039: Classify Files Into the Child's Own Course Folders

**Date:** 2026-09-20
**Status:** Accepted. Built (2026-09-20), off by default (`CLASSIFY_COURSE_FOLDERS`).

**See also:** [ADR-0032](0032-classify-service-and-filing.md) (the fixed subject list and the
filing move this changes) · [ADR-0031](0031-rule-based-document-classification.md) (how a
proposal is decided — unchanged) · [ADR-0034](0034-admin-classification.md) (the Admin screen
that gains the mapping) · [ADR-0038](0038-external-storage-module.md) (the OneDrive sync that
makes this necessary)

## Context

Classify files an accepted scan into `<scans>/<child name>/<subject>/`, where `<subject>` comes
from **one fixed list for everyone**: `Mathématiques`, `Français`, `Histoire-Géographie`,
`Anglais`, `Allemand`, …, plus `Autre` (ADR-0032). Edits in Admin can add or reword subjects, but
the list is still global, and a subject is used verbatim as a folder name.

With the OneDrive sync of ADR-0038 in its default layout, that folder is the child's school-year
folder in OneDrive, and the family already has folders there, named their own way:
`maths`, `francais`, `hist-geo`, `english`, `physique-chimie`, `svt`, `technologie`,
`deutsch-plank`, `deutsch-wolf-von-der-sahl`, `templates`, … Filing under classify's names would
create a second, parallel set of folders in the child's OneDrive, and — because OneDrive is
case-insensitive and the NAS is not — could collide with the real ones.

The child's folders are the truth: the family made them, the child works in them, and they
change every school year (`2026-2027-quatrieme` → next year's) and differ per child. It was
decided that **classify adopts the course folder names** rather than the reverse.

The classifier itself is not the problem. It decides *which subject a document is about*
("this is French"), and that is independent of what a household calls the folder. The two ideas
just need to be kept apart.

## Decision

**A subject stays a meaning; a folder is where it goes. The folders that exist on disk for the
child are the filing targets, and a per-child mapping connects the two.**

- **The choices a child sees are the folders that exist.** For a child, the filing targets are
  the immediate subfolders of `<scans>/<child name>/`, read from disk when needed. Hidden
  folders (leading `.`), symlinks and a configurable ignore list (default: `templates`) are not
  offered. **Filing never creates a new subject folder** — except the existing `Autre`, kept as
  the "nothing fits" escape (ADR-0032), which is created on first use.
- **A mapping turns the classifier's subject into folders.** Per child, each built-in subject
  maps to zero, one or several of that child's folders. It starts as a **suggestion** computed
  from the names — case, accents and separators ignored, plus a small alias table
  (`Histoire-Géographie` ↔ `hist-geo`, `Anglais` ↔ `english`, `Mathématiques` ↔ `maths`,
  `Physique-Chimie` ↔ `physique-chimie`, `Allemand` ↔ `deutsch-*`) — and a parent corrects it in
  Admin, next to the rules of ADR-0034, stored in the same database and validated the same way.
- **One folder → that is the proposal.** `Français` maps to `francais`, so a French document
  proposes `francais`.
- **Several folders → no proposal, the child chooses.** Two German folders match `Allemand`; the
  system cannot know which teacher's it is, so it offers both as the runners-up and does not
  pick. It never guesses between folders.
- **No folder → no proposal, the child chooses** from what exists (with `Autre`). A subject
  with no folder for this child is a nudge to the parent in Admin ("no folder for
  `Musique`"), not a folder that appears by itself.
- **The safety rule of ADR-0032 is kept, not loosened.** The subject the kiosk sends is compared
  **exactly** against a fresh listing of the child's real subfolders, and never used as a path
  fragment beyond that, so `../../etc` is still refused. Symlinked folders are refused, so a
  link inside the synced tree cannot redirect a move elsewhere.
- **Opt-in, off by default** (`CLASSIFY_COURSE_FOLDERS`). Off, classify behaves exactly as in
  ADR-0032. A household with no OneDrive, or one that likes the built-in names, is untouched.
- **The kiosk needs no change beyond the list it is given.** `GET /subjects` becomes
  per-child (the folders, not the global names). The document's recorded `subject` (what was
  proposed) and `filed_subject` (what was chosen) stay as they are, so corrections remain
  visible when the mapping is tuned.

## Consequences

**Good**
- Filing lands in the folders the child already uses, so OneDrive shows one tidy tree, and
  no case-collision between two spellings is possible: classify never invents a name.
- The classifier and its keyword rules are untouched; only where a result goes changes.
- A different child, a different school, or next year's folders need no code — only a fresh
  mapping suggestion.

**Costs and risks**
- **The folders must exist before a child can file into them.** The first sync has to have
  happened, and a new subject needs a new folder made by a person (on the PC or the NAS).
  Until then the child picks another folder or `Autre`.
- **Every school year the folders are new.** The engine's remote folder (ADR-0038) and the
  child's target folder change at the rentrée; the mapping carries over only where names repeat,
  so the suggestion is recomputed and reviewed then.
- **`Autre` is the one folder classify can add to a child's OneDrive.** Acceptable, and named
  so a parent can spot it; a household that does not want it can map it away.
- **More moving parts in Admin**: a per-child mapping card beside the word lists. The stored
  edits live in a new table (`course_overrides`), which `create_all` adds on start-up, so no
  column repair (ADR-0025) is needed for it.
- **`Autre` versus an existing `autre` folder.** If the child already has a folder that reads as
  `Autre` (ignoring case), that folder is offered under its own spelling instead of a second one.
- **Ambiguous subjects cost a tap.** Two German folders never get auto-filed. That is the
  intended trade: a wrongly filed document is worse than a tap.

**Tests this needs** (so the change is verifiable before it is trusted): name matching and the
alias table; one / several / no folder outcomes; traversal and symlink refusal against a real
directory; ignore list and hidden folders; the opt-in flag off leaves ADR-0032 behaviour
byte-for-byte; a rename of a folder between listing and filing is a clean refusal, not a
new folder.
