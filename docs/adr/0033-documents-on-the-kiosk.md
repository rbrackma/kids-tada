# ADR-0033: Documents on the Kiosk — Accept or Correct a Proposed Subject

**Date:** 2026-09-20
**Status:** Accepted

**Amended 2026-09-21 by [ADR-0041](0041-scan-hints-course-colours-and-filing-coins.md):** filing under a
school course now **earns a coin**, and the kiosk is now sent a few topic words per document. Both are
struck through below.

**See also:** [ADR-0032](0032-classify-service-and-filing.md) (the service this shows) ·
[ADR-0031](0031-rule-based-document-classification.md) (how a proposal is decided) ·
[ADR-0028](0028-grades-on-the-kiosk.md) (the "strip that only exists while there is
something to do" this copies) · [ADR-0021](0021-kiosk-offline-resilience.md) (why its fetch is
isolated) · [Enable scanning](../how-to/enable-scanning.md#sorting-the-scans-optional)

## Context

[ADR-0032](0032-classify-service-and-filing.md) can hold a proposal for each scan and file
one on request. What was asked for is the moment in between: a child sees a document that is
theirs, with the subject the system thinks it belongs to, and either agrees or says it is
something else.

Two things make this different from the strips already on the kiosk. It **acts on a real
file** rather than a database row, and it has **no deadline and no reward**, so nothing
about it should compete with the timetable or homework for attention.

## Decision

**Backend: two endpoints in front of the module**, as for homework and the timetable, so
the kiosk never needs to know the module's address:
`GET /children/{id}/documents` and `POST /children/{id}/documents/{docId}/file`.

- **Off unless configured.** `DOCUMENTS_PROVIDER_URL` empty means the feature does not
  exist: the kiosk gets `enabled: false` and renders nothing. Enabling scanning is therefore
  two switches — the Compose profile that starts the container, and this URL that tells the
  backend where it is — documented together.
- **An unreachable module is not an error while reading.** It answers `available: false`
  with HTTP 200, the same degrading policy as the timetable, so the kiosk's minute-by-minute
  poll never shows a child a failure for a container that is briefly down.
- **A refusal keeps its meaning.** Filing passes the module's 403 / 404 / 409 / 410 / 422
  through unchanged, and turns "unreachable" into 503. The kiosk needs the difference:
  "someone already filed that" is not the child's mistake; "the module is down" is one
  they should retry.
- **The document id is quoted** before it goes into the module's URL, so an id shaped like
  `../subjects` stays one path segment instead of addressing another endpoint.
- **The kiosk is told what it needs and no more.** It gets the proposal, its runners-up,
  the fixed subject list and the document type. The words behind a proposal are for a parent
  tuning the rules and ~~are never sent~~ — *amended: a few of a **course's** own vocabulary
  words are sent as hints, never text from the page (ADR-0041)*.
- ~~**No coins.** Accepting would otherwise be a way to earn by blind-tapping, with nothing able
  to check the filing was right.~~ *Amended (ADR-0041): filing under a school course earns a coin,
  once per document, decided by the backend. The concern stands and is recorded there.*

**Kiosk: a "Documents à ranger" strip.**

- **It only exists while something is waiting**, like grades: no empty state, and it
  disappears once everything is filed. It sits *last* in the fixed top area, below the
  timetable and homework, because those have deadlines and this does not.
- **One tap accepts.** Each document is a card showing when it was scanned ("aujourd'hui à
  12:09", "hier à 18:42" — a child finds their paper by when they scanned it) and its type,
  with a large **"Ranger dans Mathématiques"** button.
- **A wrong guess is one more tap.** "Ce n'est pas ça" opens the subjects as chips, ordered
  so the likeliest correction is closest: the proposal (highlighted), then the runners-up,
  then everything else, with *Autre* last. A document with no proposal skips straight to
  the chips. A child can only ever pick from the list the backend sent.
- **Optimistic, and honest when it fails.** The card leaves the strip at once. If the server
  says it is already filed, or the file is gone (404 / 409 / 410), that is nothing the child
  did wrong, so the screen just re-syncs. Anything else — a refused subject, the module
  down — shows the existing "retape dessus" message and the re-sync **puts the document
  back**, so a failed tap never loses it. One retry absorbs a container restarting mid-tap.
- **Isolated like every other feed** ([ADR-0021](0021-kiosk-offline-resilience.md)): its
  fetch is caught on its own, so the module being down can never take chores or coins with
  it, and it is cached with the rest of the child's panel.

The one change to shared kiosk code is that its POST helper can now send a JSON body
(the chosen subject). That makes the browser send a CORS preflight, which the backend's
existing policy for the two frontend ports already permits.

## Consequences

**Good**

- A child files their own scans in one tap, and a wrong guess costs one more; the
  correction is recorded by the module for later tuning.
- With the module absent or down the kiosk looks exactly as it did before.
- A child sees only their own documents; unassigned ones and other children's never reach
  their screen.

**Costs and risks**

- **A tap cannot be undone from the kiosk.** Filing under the wrong subject leaves the
  PDF in the wrong folder until someone moves it on the share. Admin can now tune the
  rules ([ADR-0034](0034-admin-classification.md)) but does not yet offer an undo. This is why filing is limited to a fixed list and can never
  delete.
- **A child cannot see the document.** The card shows when it was scanned and what type it
  looks like, not a thumbnail, so two scans made in the same minute look alike. They will
  usually be holding the paper they just scanned; a preview would need the module to serve
  page images and is a later question.
- **Unassigned documents are invisible to children by design**, so they stay where the
  scanner put them until a parent teaches the classifier the child's name in Admin and the
  document is re-classified ([ADR-0034](0034-admin-classification.md)).
- **Verified in a browser, not on the kiosk hardware.** The strip was exercised in a real
  browser against a stand-in API (accept, correct, and a failing module), and the whole
  chain — real backend, real classify service, a real CORS preflight — was run end to end.
  How it feels on the wall-mounted touchscreen has not been tested.
