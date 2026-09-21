# ADR-0041: Scans on the Kiosk — Hints, Course Colours, and a Coin for Filing

**Date:** 2026-09-21
**Status:** Accepted

**Amends:** [ADR-0033](0033-documents-on-the-kiosk.md), which said filing earns **no coins**, and
that the words behind a proposal are **never sent** to the kiosk.

**See also:** [ADR-0039](0039-classify-files-into-course-folders.md) (the child's own folders this
is about) · [ADR-0040](0040-deleting-scans-a-trash.md) (deleting, which earns nothing) ·
[ADR-0022](0022-pluggable-homework-provider-module.md) (why the scanning and the homework modules stay independent) ·
[ADR-0028](0028-grades-on-the-kiosk.md) (the once-per-item coin this copies) ·
[Enable scanning](../how-to/enable-scanning.md#what-the-kiosk-shows-hints-colours-and-a-coin)

## Context

Once the kiosk offered a child's own course folders, three things were missing on the card:

1. **A hint of what the sheet is about.** "Scan jeudi à 13:09 · Contrôle" tells a child little about
   *which* of two similar sheets they are looking at.
2. **The colours they already know.** Homework, the timetable and grades all colour a subject the way
   the school's system does. The folder list was grey.
3. **A reason to do it.** Filing a scan is a chore nobody ticks, so it gets left. Tasks, homework and
   grades all pay a coin; this did not, by [ADR-0033](0033-documents-on-the-kiosk.md)'s choice — on the
   grounds that accepting a proposal would be a way to earn by blind-tapping.

The constraint on all three: **the scanning modules must stay independent of homework and of the
coins** — a household should be able to use one, the other, both, or remove either later without the
other noticing.

## Decision

**The scanning module publishes facts. The backend decides what a fact is worth. The kiosk joins the
colours.** Nothing in `modules/classify` mentions a coin or a colour.

### 1. Hints — a few words, only from a course's vocabulary

For each waiting document the module keeps up to **three words** from the winning subject's own
vocabulary that were found in the text ("équation", "triangle", "aire"), best first, and the kiosk shows
them as *Ça parle de équation · triangle · aire*, beside the document type it already showed.

This ends up on a **wall screen**, so the rules are narrow:

- **Only words from the rules' own vocabulary — never a line, number or name from the page.** A
  scan of a letter with a social-security number cannot leak it through here, because nothing that
  is not already in a keyword list can be shown.
- **Only for a *course*.** Paperwork — `Bulletins` and `Administratif` — gets no hints even though its
  words are matched. A medical certificate or a report card's remarks are exactly the vocabulary that
  must not appear on a hall wall. (Their *category* is still shown, as before.)
- **A subject's own name-words are left out.** "mathématiques" says nothing "Mathématiques" does not.
  Only the plain vocabulary counts, which is what makes the hint informative.

Hints are stored in a **table of its own**, `document_hints`, and not as a column of `documents`: a new
column would leave every running deployment failing until Admin's schema upgrade is run
([ADR-0025](0025-additive-schema-repair.md)); a new table is created at start-up. They are replaced
whenever a document is classified again (a rule edited, a folder added). **Scans that were already
waiting when this shipped simply have none** until the next time they are classified.

### 2. What a folder *is* — a fact, published, not acted on

`GET /subjects` gains a `folders` list beside the `subjects` it already returned (same order):
for each place a document can go, `{name, subject, course}`.

- **`subject`** — the built-in subject the folder holds (`deutsch-plank` → *Allemand*), from the same
  mapping filing already uses ([ADR-0039](0039-classify-files-into-course-folders.md)), or none.
- **`course`** — whether that is a **school course**, as opposed to paperwork or "other". It is a
  property of the subject (`Category.course`); `Bulletins` and `Administratif` are not, every other
  built-in is, and a subject a household adds is. A folder held by several subjects is a course if any
  of them is. **`Autre`, and a folder no subject maps to, are not courses.** A parent can change what
  counts by mapping the folder to a different subject in Admin (*Dossiers par matière*).

The answer to a filing also carries `course` — whether the folder the document went into is one.

### 3. Colours — joined in the screen, from what the kiosk already has

The colours belong to the school's system: every homework item, lesson and grade already carries one
next to its subject's name. The **screen** builds a palette from those, and a folder wears the colour
of its subject's entry. The scanning module and the backend know nothing about it.

- **Matching** is by the subject's plain name — accents, capitals and punctuation ignored — plus a short
  list of what a school calls a subject differently (`SVT` ↔ *Sciences de la vie et de la Terre*,
  `EPS` ↔ *Éd. physique*, `Musique` ↔ *Éducation musicale*…), and a label may continue with a suffix
  (`ANGLAIS LV1`). *Physique-Chimie* is never confused with *Éd. physique*.
- **No match means neutral**, never a wrong colour. A value that is not a plain `#hex` is not applied.
- **No homework module means no palette**, so every folder is simply neutral. Nothing breaks either way.
- It is a small file of its own in the screen (`documentColours.ts`), with no import from the homework
  code, so it can be deleted with the feature.

### 4. Coins — decided in the backend

**A child earns a coin when they file a scan under a school course.** Nothing else earns one:

| Action | Coin |
|---|---|
| Child files a scan into a **course** folder | **+1** (`DOCUMENT_FILING_COINS`, `0` turns it off) |
| Child files into `Autre`, `Administratif`, `Bulletins`, or a folder no subject maps to | 0 |
| Child **deletes** a scan ([ADR-0040](0040-deleting-scans-a-trash.md)) | 0 |
| A parent does **anything** in Admin — assign, delete, restore | 0 |

- **Once per document.** The backend records each paid document in `document_filing_awards`, keyed by
  the document's id, in the same commit as the ledger entry — the primary key is the guard, the same as
  grades ([ADR-0028](0028-grades-on-the-kiosk.md)). A scan put back in the folder under the same name is
  the same document and cannot be turned into a second coin.
- **Admin cannot pay, by construction.** Admin talks to the module directly and never to the backend's
  filing route; the only code that awards is called from that route. A test asserts the backend exposes
  no other documents route.
- **Unknown means no coin.** A module that does not say whether a folder is a course (an older
  container) never earns anyone a coin.
- **A failure costs the coin, not the filing.** By then the document has moved, and an error would show
  the child a document that is no longer there. The problem is logged.
- The filing answer carries the balance and today's totals **whether or not a coin was paid**, so the
  kiosk shows the true figure; only an actual coin plays the celebration.

`coin_transactions.reason` is `document_filing`.

## Consequences

**Good**

- A child can tell two sheets apart, and the folder list looks like the rest of the kiosk.
- The coin rule can be changed, tightened or removed without touching the scanning module, and the
  scanning module can be removed without leaving a coin rule behind.
- Nothing about the page beyond a keyword list can reach the wall.
- Every guard was tested by breaking it on purpose: paying for any folder, paying when the module does
  not say, paying twice for one document, letting a ledger failure escape, hints for paperwork, a
  `replace` rule turning paperwork into a course, strong words as topics, and hints not being replaced
  on re-classification — each fails a test.

**Costs and risks**

- **This reverses ADR-0033's reasoning, and the concern is real.** Nothing checks the filing was
  *right*, so a child can tap any course folder for a coin. Two things bound it: it needs a **physical
  scan** (one coin per document, never per tap), and a parent can take a coin back with the manual
  adjustment in Admin. **It is not bounded against re-scanning the same sheet**, which makes a new
  document each time. If that is ever abused, a daily cap is the natural next step; it is deliberately
  not built yet.
- **A wrong filing still pays.** Correcting one in Admin does not take the coin back.
- **A folder can be neutral even though it is a course**, when no homework, lesson or grade the kiosk
  has *right now* mentions its subject. A subject shows its colour once it has appeared in the data the
  kiosk holds.
- **The subject-name aliases are a hand-kept list** and will miss a school's unusual spelling; it fails
  to neutral, not to a wrong colour.
- **Hints only exist for documents classified after this shipped**, and never for paperwork or when
  only a subject's own name was found.
- **A document filed while the backend cannot write its ledger is filed and unpaid.** It is logged,
  and there is no retry: it would need the document id remembered somewhere other than the record that
  just failed to save.
