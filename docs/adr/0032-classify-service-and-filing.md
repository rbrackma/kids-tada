# ADR-0032: The Classify Service — Proposals Kept, Filing Only on a Child's Accept

**Date:** 2026-09-20
**Status:** Accepted (the service; the kiosk strip that uses it is [ADR-0033](0033-documents-on-the-kiosk.md), the Admin screen is [ADR-0034](0034-admin-classification.md))

**See also:** [ADR-0031](0031-rule-based-document-classification.md) (the rules engine this
runs) · [ADR-0030](0030-scan-to-nas-module.md) (what produces the PDFs) ·
[ADR-0022](0022-pluggable-homework-provider-module.md) (the module pattern) ·
[Enable scanning](../how-to/enable-scanning.md#sorting-the-scans-optional) (turning it on)

## Context

[ADR-0031](0031-rule-based-document-classification.md) decides *which child and which
subject* a scan probably belongs to. The intended experience is on the kiosk: a child sees
the proposed subject for one of their documents and taps to accept, which files it; if the
guess is wrong they pick the right subject instead. That needs something that watches the
scans folder, remembers what it proposed, and — only when told to — moves the file.

Filing moves real documents on the family's NAS, on a child's tap. That makes the safety
of the move the main design concern, more than the classification itself.

## Decision

A new **`classify` container** (`modules/classify`), following the Pronote pattern: its own
image, its own SQLite volume, and a small HTTP API that the backend (and later Admin) calls.
The kiosk never talks to it directly.

**Finding and remembering proposals.** A background loop looks at the top of the scans
folder every 30 s. Each new PDF is text-extracted and classified once, and the result is
stored — child, subject, confidence, runners-up and the words behind it. It is *kept*, not
recomputed, so a proposal does not shift under a child's finger between two looks at the
screen. Files younger than 5 s and the scan module's dot-named half-written files are
ignored. A document removed from the folder is marked `gone`; one put back is decided afresh.

**Children come from the backend**, via `GET /config`, not from configuration of its own.
The ids therefore cannot drift from the ones the kiosk uses — the mismatch the Pronote
module has to warn about. The last answer is kept if the backend goes away, and with none
at all documents are still classified by subject but never assigned to a child. That is the
safe direction to fail in. When the children become known, pending documents are
re-classified.

**Filing is one action, guarded on every side.**
`POST /documents/{id}/file {child_id, subject}` moves a pending document to
`<scans>/<child name>/<subject>/`. Before anything moves:

- the subject must be one of a **fixed list** — the rules' subjects plus `Autre`, so a
  document is never stuck. It is compared exactly, never used as a path fragment, so
  `../../etc` is refused;
- the document must be **assigned to the child asking**. An unassigned document cannot be
  filed by any child, and one child cannot file another's;
- it must still be pending, and its file must still be there. Each failure has its own
  status (403 / 422 / 409 / 410 / 404), so the kiosk can tell them apart.

The move itself is a rename on one volume, so the file is never in two places and never
half-written at the destination. A name already taken at the destination gets a `-2`
suffix instead of overwriting. Folder names come from the child's display name with path
characters stripped, and every level created is group-writable and, if configured, handed to
the household's account (the same `SCAN_OUTPUT_UID/GID` the scanner uses). There is **no
delete** anywhere in the API. *(Amended by [ADR-0040](0040-deleting-scans-a-trash.md): a scan can
now be deleted into a restorable trash, and only ages out of it after 30 days. Filing itself still
never erases anything.)*

**A scan pass and a filing never overlap.** They share one lock. Without it, a pass that
listed the folder just before a file was moved could resurrect it as a phantom pending
document, or overwrite `filed` with `gone`. A test forces exactly that interleaving.

**It records what was chosen as well as what was proposed.** A filed document stores both
`subject` and `filed_subject`; the API reports `accepted_proposal`. A correction is
therefore visible later, when the rules are tuned, instead of vanishing into a folder.

**Opt-in and least privilege.** It sits behind its own Compose profile
(`COMPOSE_PROFILES=scan,classify`), because a household with no scanner has no scans to
sort. Like the scanner it takes **no `.env` mount and no `env_file:`** — it is the one
container besides the scanner that can write to the scans folder, so it holds none of the
household's secrets. (It first published no port at all, since only the backend called it;
[ADR-0034](0034-admin-classification.md) later published 8002 so the Admin app can reach it
directly, exactly as it reaches the homework module. The kiosk still goes through the
backend.)

## Consequences

**Good**

- The dangerous action (moving a family's documents) is small, has one entry point, and every
  refusal path is tested to leave the file where it was.
- A wrong guess costs a child one tap, and the correction is recorded.
- The service degrades to "unassigned" — a parent's job — rather than to a wrong child.
- Verified end to end against the real service: a scan that appeared *after* start-up was
  found by the real background loop, assigned via a real HTTP call to a stand-in backend,
  accepted, and moved on disk.

**Costs and risks**

- **Unassigned documents wait for a parent.** A document with no child in it is on no
  kiosk (see [ADR-0033](0033-documents-on-the-kiosk.md)) and stays where the scanner put it
  until the rules learn the child's name ([ADR-0034](0034-admin-classification.md)).
- **The kiosk's display name is what it matches on.** If `CHILD_N_NAME` is a first name
  only, a document is matched on that first name — enough to assign it — but a nickname
  or full name is added as a nickname in Admin ([ADR-0034](0034-admin-classification.md)).
- **Renaming a child changes their folder.** Folders are named from the display name at
  the time of filing, so a rename starts a new one; existing files are not moved.
- **Subjects are the built-in list for now.** Taking them from what Pronote syncs for the
  child's school year is a later step; a parent can now edit the words in Admin
  ([ADR-0034](0034-admin-classification.md)).
- **Runs as root in its container**, like the scanner, so ownership on the share depends on
  `SCAN_OUTPUT_UID/GID` being set; the rename itself preserves the file's existing owner.
