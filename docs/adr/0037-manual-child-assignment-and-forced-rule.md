# ADR-0037: Assigning a Document to a Child by Hand, and a Forced-Child Rule

**Date:** 2026-09-20
**Status:** Accepted

**See also:** [ADR-0034](0034-admin-classification.md) (the screen this extends; its
"Not built" list named both of these) · [ADR-0031](0031-rule-based-document-classification.md)
(how a child is normally matched) · [ADR-0025](0025-additive-schema-repair.md) (the schema
repair this module now also has)

## Context

Name-matching ([ADR-0031](0031-rule-based-document-classification.md)) has two failure modes
[ADR-0034](0034-admin-classification.md) left unsolved:

- A document with **no name on the page at all** — a canteen letter, an administrative form —
  can never be assigned, however the word lists are tuned. It sits unassigned forever, and the
  kiosk gives nobody a way to claim it: only the child a document is already assigned to ever
  sees it there.
- A household where **only one child ever scans** (or where the classifier keeps guessing
  wrong for one) is paying for name-matching it does not need, one wrong guess at a time.

Both are asking for the same missing piece: a parent's word should be able to override the
classifier's, not just retrain it.

## Decision

Two additions to "🗂️ Classement des scans" in Admin.

**A parent can assign, or clear, any *pending* document's child by hand**, from the "Derniers
documents" list. This calls a new endpoint (`POST /admin/documents/{id}/child`) that sets the
child directly and marks the document `child_manual`. A manually-set child is not the
classifier's guess to overwrite: a later rule save or reclassify recomputes the subject as
usual but leaves the child alone. The lock is scoped to *this scan* of *this filename* — if
the file leaves the scans folder and comes back (filed and put back, or re-copied), it is
decided afresh, same as any other document reappearing. Only a pending document can be
reassigned; a filed one is history, matching how rule edits already treat it.

**A household can set a hard rule: every document goes to one named child, no matching.**
A `forced` flag on a child (`[[children]] forced = true`, or a checkbox next to their name in
Admin) makes `_match_child` return that child immediately, before any name is even looked for.
It is exclusive — the server rejects saving two forced children, and Admin's checkbox disables
the others once one is set — because "everything goes to Lina" and "everything goes to
Jade" cannot both be true. A forced child still needs a subject to reach `ready`; only the
child half is skipped.

The two do not conflict: a forced rule decides the common case, and a manual assignment on one
document (the exception – a form for the other sibling) is not the rule's to overwrite, by the
same `child_manual` lock.

**The classify container's own database gains a column** (`documents.child_manual`), which
`create_all()` cannot add to an existing deployment ([ADR-0025](0025-additive-schema-repair.md)).
Rather than ship a column that 500s on every household running the previous release, this
module gets the same additive repair the backend has — a `🗄️ Base du module de classement`
box in Admin, invisible unless the database is actually behind. [ADR-0025](0025-additive-schema-repair.md)
already named this gap on the classify module as something to close "if one of its tables
gains a column" — this is that.

## Consequences

**Good**

- The two failure modes named in [ADR-0034](0034-admin-classification.md) are closed: an
  unnamed document can be claimed, and a single-scanner household (or a stubbornly
  wrong guess) can be handled without endless word-list tuning.
- Both are corrections layered on top of the classifier, not a second classifier: the
  keyword rules still run, still produce a subject, still explain themselves in `reasons`.
- Existing deployments upgrade without a 500 on every request touching `documents`.

**Costs and risks**

- **A forced rule is easy to forget.** A household that sets it and then has a second child
  start scanning will see every one of that child's documents silently misfiled until someone
  remembers the checkbox exists. Nothing here warns about that beyond the checkbox's own label.
- **A manual assignment has no visible "why".** Unlike a classifier guess, it carries no
  `reasons` entry explaining itself — a parent looking at it later sees a plain assignment,
  not a trail.
- Same trust model as [ADR-0034](0034-admin-classification.md): no authentication, LAN-only,
  and the schema upgrade is additive-only for the same reasons ADR-0025 gives.
