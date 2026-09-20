# ADR-0031: Classifying Scanned Documents — Keyword Rules First, Proposals Not Moves

**Date:** 2026-09-20
**Status:** Accepted (the engine; the service that runs it is [ADR-0032](0032-classify-service-and-filing.md) — see [What is built](#what-is-built-and-what-is-not))

**See also:** [ADR-0030](0030-scan-to-nas-module.md) (what produces the PDFs) ·
[Classify scans](../how-to/classify-scans.md) (running and tuning it) ·
[ADR-0022](0022-pluggable-homework-provider-module.md) (the module pattern the rest of the
plan follows)

## Context

Scans now land in a NAS folder as searchable PDFs ([ADR-0030](0030-scan-to-nas-module.md)).
They are school documents, and the ask is to sort them: **which child, and which subject.**
The intended experience is on the kiosk — the child is shown the subject the system thinks
a document belongs to and taps to accept, which files it; a wrong guess can be corrected
from the same screen.

Two constraints shaped the approach:

1. **It must stay local.** These are a family's school documents; nothing may leave the
   home network.
2. **The NAS is small.** The DS925+ has 3.8 GB of RAM, with about 1.4 GB available and swap
   already in use with the existing containers. A local language model of even 3B
   parameters needs roughly 2 GB or more and would push the kiosk's own containers into
   swap or out of memory. Running one is not realistic on this machine as it stands.

A language model was the first idea; a keyword rule-set was chosen instead. That is not a
compromise made only because of RAM: most of what is being asked does not need a model.

- The **child** is named on the page, and the household's names are known exactly.
  Matching a known name is more reliable than asking a model, and it cannot invent a
  child.
- The **age** is not in the document at all; it is a property of the child (their class
  for the school year, which the Pronote sync already holds).
- Only the **subject** is a genuine classification problem, and school documents are
  full of vocabulary that gives it away ("équation", "photosynthèse", "cantine").

## Decision

A new `modules/classify` package whose core is a pure function from text to a
`Classification`, driven by word lists.

- **Child by name.** Every configured child has a full name and optional nicknames. A full
  name (in either order — French forms print `MARTIN Lina`) is worth 3, a first name or
  nickname 2, a surname alone 1. A child is chosen only if they score at least 2 *and*
  beat the runner-up by 1.5×. Siblings sharing a surname are therefore told apart by first
  name, and a letter addressed to both — or a bare surname — is left **unassigned rather
  than guessed.**
- **Subject by weighted vocabulary.** Each category has *strong* words (its own name and
  abbreviations, worth 3 each) and plain *keywords* (worth 1). A word in the first 400
  characters counts double, because a document's title says what it is. Repeats count
  with diminishing returns (`1 + ln n`), so ten "équation" is not ten times the evidence
  of one. A category needs a score of at least 2 to be suggested at all, so a single weak
  word deep in the body is treated as noise.
- **Language as a cue.** A page mostly in English, Spanish or German points at that
  language's class with no keyword in it, by counting common function words. Only
  clearly-foreign pages qualify (at least 15% of tokens and twice the French share), so a
  French text quoting an English phrase does not.
- **Accents, case and OCR are normalised on both sides.** Rules are written in proper
  French; matching ignores accents, case, hyphens and a plural `-s`/`-x`, so a scan whose
  accents OCR dropped still matches.
- **Document type, separately.** A second, ordered list says *contrôle*, *corrigé*,
  *exercices*, and so on. The **first** type with enough evidence wins, not the highest
  score, because types nest: a test is full of the word "exercice" and a corrigé quotes
  the test it answers. (A first version used the highest score and filed a maths test as
  "Exercices"; a test caught it.)
- **Explainable by construction.** Every result carries the words that produced it. There
  is nothing to retrain: a wrong answer is fixed by editing a word list.
- **Tunable without a rebuild.** A `classify.toml` names the children and extends,
  replaces or adds categories. A misspelled key is an **error**, not silently ignored,
  because a rule that quietly does nothing is worse than none.
- **Proposals, not moves.** The engine never touches a file. Its output is a status that
  says what still needs a person: `ready`, `needs_child`, `needs_subject`, `needs_review`,
  or `no_text` (nothing readable — OCR off or failed).

## What is built, and what is not

**Built in this ADR:** the engine and a command-line tool (`python -m app <folder>`) that runs it
over real PDFs and prints each proposal with its reasons, so the word lists can be tuned
against the household's actual documents before any interface exists. On its own the engine
is a library and a CLI, not a service.

**Built afterwards, in [ADR-0032](0032-classify-service-and-filing.md):** the container
that watches the scans folder, keeps proposals in its own database, exposes them over HTTP,
takes the children from the backend rather than a file, and files a document on a child's
accept.

**Not built — the agreed direction, in this order:**

1. ~~The container~~ (done, see above).
2. The backend and kiosk: a "documents to file" strip showing the proposed subject; a tap
   accepts it and moves the PDF to `<child>/<subject>/`; the child can pick another
   subject from a fixed list to correct it. Subjects come from what Pronote already
   syncs for the child's school year, plus *Administratif* and *Bulletins*.
3. Admin: rule editing and a view of recent scans are built ([ADR-0034](0034-admin-classification.md)).
   Still to come: assigning a document to a child by hand, and a way to move a misfiled one back.

Decisions already made for those steps: a document with no identified child goes to the
Admin screen, not to any kiosk; a child can only choose within the fixed list and can
never delete; accepting **earns no coin** (blind-tapping accept would farm them, and
nothing can check the filing was right); Admin can undo any move.

## Consequences

**Good**

- No extra RAM, no model to host, nothing leaves the network, and no start-up cost.
- Every decision can be explained and corrected by editing a word list.
- A child can only be assigned on positive evidence, so a wrong kiosk is unlikely; the
  failure mode is "unassigned", which goes to a parent.
- The engine is fully covered by tests that need no scanner and no NAS.

**Costs and risks**

- **Accuracy is unknown until it meets real documents.** The built-in words were written
  from general knowledge of a French collège, not tuned on any scan. The
  `high`/`medium`/`low` confidence labels are likewise a first guess, not a calibrated
  probability. Tuning against the household's own scans is the next step, and the CLI
  exists for it.
- **It needs a name on the page.** A document with no printed name — or a handwritten one
  that OCR cannot read — is unassigned. Handwriting in general is beyond a text-only
  approach.
- **Vocabulary overlaps.** "Énergie" is physics and SVT; "Rome" is Latin and history. Such
  documents get a lower confidence and a visible runner-up rather than a wrong-but-sure
  answer, but some will need a person.
- **French-collège shaped.** Other levels or countries need different word lists; the
  file format allows that without code changes.
- **A model is not ruled out for good.** If more RAM is added later, a model could act as
  a fallback for low-confidence documents behind the same `Classification` result, and
  the rules would remain the first pass.
