# ADR-0040: Deleting a Scan — a Trash with a Retention, Not a Delete

**Date:** 2026-09-21
**Status:** Accepted

**Amends:** [ADR-0032](0032-classify-service-and-filing.md), which said there is "no delete anywhere
in the API".

**See also:** [ADR-0033](0033-documents-on-the-kiosk.md) (the kiosk strip a delete button now lives
on) · [ADR-0034](0034-admin-classification.md) (the Admin list it is also in) ·
[ADR-0038](0038-external-storage-module.md) (why deleting a *filed* scan reaches OneDrive) ·
[Enable scanning](../how-to/enable-scanning.md#deleting-a-scan)

## Context

ADR-0032 gave the classify service no delete on purpose. Filing moves a family's real documents on
a child's tap, and the safest possible answer to "what if that goes wrong" was that nothing could
ever be destroyed.

Living with it showed the other side. Scans are not always good: a blank page, the wrong paper, the
same sheet twice, a letter that was never meant for the child whose strip it appears in. With no way
to remove one, it stays in the kiosk strip and in Admin until someone goes to the NAS and deletes
the PDF by hand — and a document a child cannot get rid of tends to be *filed somewhere, anywhere,
just to make it go away*, which fills their folders (and, through the sync, their OneDrive) with junk.

Two things make a delete more serious than it looks:

- **The kiosk is a wall touchscreen tapped by children**, by mistake and by a sibling. A button
  there must not be able to destroy a document.
- **A filed document lives in the child's folder, which the sync engine mirrors to OneDrive in both
  directions** ([ADR-0038](0038-external-storage-module.md)). Removing it there removes it from their
  OneDrive too.

## Decision

**A delete moves the file to a trash. It never erases on the spot.**

**The trash.** A hidden folder `.trash` at the top of the scans share, and one folder per deleted
scan inside it, named `<UTC time>_<document id>/`. It is deliberately:

- **outside every child's folder**, so the sync engine never uploads it and the storage observer
  never lists it — both look only inside a child's folder;
- **hidden** (a leading dot), so this module's own scan pass ignores it (that pass reads the top of
  the share for `*.pdf` files only) and people browsing the share do not stumble on it;
- reached by **one `os.replace` on one volume**, like filing: the file is never in two places.

**Who may delete what.**

| Who | Where | Which scans | Guard |
|---|---|---|---|
| A child | The kiosk, under a waiting document | Only **their own, still-waiting** scans | Two taps: *Supprimer ce scan* → *Supprimer ce scan ? Oui / Non*. The same guards as filing: it must be assigned to that child and still waiting |
| A parent | Admin → *Derniers documents* | A **waiting or a filed** scan | A confirmation. For a filed scan it says beforehand that the file leaves the child's OneDrive too |

A filed document can **never** be deleted from the kiosk: it sits in a synced folder, and taking it
out is a parent's decision, not something to leave a tap away from a child.

**Restore** is a parent's action in Admin. It puts the scan back **exactly where it came from**: a
waiting one to the top of the share, waiting again; a filed one to the folder it was filed into
(re-created if it has since gone), filed again. A name that is already taken gets `-2`; **nothing is
ever overwritten.**

**A filed delete has two safety nets.** The file leaves the child's folder, so the sync engine
removes it from OneDrive — into *OneDrive's* recycle bin — while the original stays in this trash.
Restoring puts it back and the sync uploads it again.

**It ages out.** After `CLASSIFY_TRASH_DAYS` (default **30**; `0` keeps the trash forever) a trash
folder is erased. **That is the only place in the module a file is destroyed**, and it is narrow:

- only a *direct child* of `.trash`,
- named **exactly** `<time>_<16 hex digits>`,
- that is a real folder (never a link),
- and is **older than the retention**.

Anything else in there — a stray file, a hand-made folder, a link — is left alone.

**No database change.** A document gains the state `trashed`. *When* it went in is read from its trash
folder's name, and *where it came from* is the `filed_path` it already has. A new column would leave
every existing deployment failing until Admin's schema upgrade is run ([ADR-0025](0025-additive-schema-repair.md));
a new value of an existing text column needs nothing.

**Endpoints.** The classify module: `POST /documents/{id}/trash {child_id}` for the kiosk, and
`POST /admin/documents/{id}/trash` and `…/restore` for Admin. The backend proxies the kiosk's:
`POST /children/{id}/documents/{docId}/trash`. Refusals keep the meanings filing uses: 403 someone
else's, 404 no such document, 409 no longer waiting (or not in the trash), 410 the file is gone.

## Consequences

**Good**

- A mis-scan disappears in two taps, and a mis-tap costs nothing for 30 days.
- A filed delete is recoverable from two independent places.
- No schema change, so nothing breaks at deploy time.
- Every guard was tested by breaking it on purpose: a child deleting someone else's scan, a child
  deleting a *filed* scan, a stored path pointing outside the share, erasing regardless of age,
  trusting any folder name in the trash, and erasing when the retention is `0` — each fails a test.

**Costs and risks**

- **A child can still delete their own waiting scan.** It is recoverable, but a parent has to
  notice: there is no notification. Showing the trash count in Admin is a natural follow-up.
- **A filed delete reaches OneDrive at the next sync**, and a restore re-uploads it. Admin says so
  before it happens.
- **The trash takes NAS space for up to 30 days** and nothing shows how much. A lower
  `CLASSIFY_TRASH_DAYS` shrinks it.
- **`.trash` is visible to SMB clients that show hidden files.** It is a plain folder; nothing else
  reads it.
- **There is no "empty the trash now".** That is deliberate: the only erasing is by age. To free the
  space sooner, lower the retention or delete the folder by hand.
- **Restoring a waiting scan whose name is taken gives it a `-2` name**, which is a new document to
  the scan pass, so it appears as newly scanned.
- **A trash folder renamed by hand is never erased and never restorable from Admin**, because its
  name is how the module recognises it.
