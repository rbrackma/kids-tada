# ADR-0022: Pluggable Homework Provider Module (Pronote)

**Date:** 2026-09-11
**Status:** Accepted

**See also:** [ADR-0023](0023-homework-on-the-kiosk.md) (what the kiosk does with it) ·
[Enable homework](../how-to/enable-homework.md) (how to switch it on) ·
[Homework Modules diagram](../../doc-as-code-architecture/#homework-modules) (the contract
and this implementation, node by node)

## Context

The kiosk's tasks come from Google Tasks — chores a parent types in. School
homework is a different kind of work with a different owner: the school
publishes it, the child completes it, and it already lives in a system the
family does not control. For this household that system is **Pronote**,
reached through the **Atrium Sud** ENT via **EduConnect**.

Getting a session at all turned out to be non-trivial, and none of it is
reusable outside France:

- `pronotepy.ent.atrium_sud` submits to the Atrium CAS page's *local account*
  form (`id="fm1"`). An EduConnect account has to go through the separate
  "EduConnect" delegation form on that same page, which pronotepy never
  touches.
- EduConnect's login is a three-step flow (local-storage probe → credentials
  with a `csrf_token` and a `typeUser` profile field → SAML assertion back to
  the CAS). pronotepy posts credentials to step one and fails with a
  misleading "probably wrong login information" —
  [bain3/pronotepy#341](https://github.com/bain3/pronotepy/issues/341), open
  and unfixed.
- The Atrium CAS binds its SSO cookie to the User-Agent, so the login chain
  and every later request must present the same one or the CAS silently
  serves its login page instead of issuing a ticket.
- Pronote's homework ids are session-scoped: the same item returns under a
  different `N` after each login, so an id is usable for `set_done` only
  within the session that produced it, and never as a stored key.

That is a lot of fragile, country-specific machinery. Another country's
family would need an entirely different implementation (and other countries'
schools use entirely different systems), while wanting the same kiosk
behaviour: "here is today's homework, tick it off."

## Decision

Homework is a **provider module running in its own container**, not a feature
baked into the backend.

- `modules/pronote/` is a standalone FastAPI service (own image, own SQLite
  database, own admin endpoints) exposing a small, deliberately
  country-agnostic contract: `GET /provider`, `GET /homework`,
  `POST /homework/{id}/completion`, `POST /sync`. Nothing in those shapes
  mentions Pronote, ENT or SAML.
- Supporting a different country means adding a sibling container that speaks
  the same contract. The kiosk does not change.
- The split is also a blast-radius decision: an ENT outage, a pronotepy
  regression, or a ratelimited login degrades homework only. Chores, coins
  and the kiosk keep working.
- **The module never learns about coins, and the kiosk never learns about ENT
  logins.** The module reports completion; awarding coins stays entirely on
  the kiosk side, where the existing ledger already lives (ADR-0003, ADR-0005).

### Completion is two-way, and the kiosk wins

Pronote has its own "done" checkbox, so a tick on the kiosk writes back with
`set_done`. Conflicts are resolved in favour of the kiosk, implemented with
three fields on `homework`:

- `done` — local truth, what the kiosk shows.
- `remote_done` — what Pronote last reported.
- `push_pending` — a local change that has not reached Pronote yet.

A pull adopts Pronote's state for any row that is **not** `push_pending`, so a
box ticked on the Pronote website still reaches the kiosk. A row that **is**
`push_pending` keeps its local value and re-pushes it. That is the only real
conflict, and it resolves kiosk-wins. An immediate push that fails is not an
error a child should ever see: the row stays pending and the next scheduled
sync retries it.

### Identity comes from content, not from Pronote's id

Because the upstream id rotates per session, rows are keyed by a hash of
`child_id | due date | subject | description`. Subject-plus-date is not
unique (a teacher can set two items in one subject for one day), so the
description is part of the key. The cost is that editing the text produces a
new row; each sync therefore prunes rows inside the synced window that the
run did not see — except rows with an unpushed completion, which are never
dropped.

## Consequences

- Another compose service, image and volume to operate, and a second place
  where `.env` is read. The module reads only its own `PRONOTE_*` keys; its
  database URL is deliberately `PRONOTE_DATABASE_URL`, since an unprefixed
  `DATABASE_URL` would silently adopt the kiosk's own database.
- Credentials stay in `.env` and never reach the module's database.
- Each sync is a full ENT login, so it is scheduled far less often than the
  Google Tasks poll (`PRONOTE_SYNC_INTERVAL_SECONDS`, default 30 min), with a
  cached client per child so a kiosk tick does not pay for a login.
- The pronotepy workarounds are pinned to upstream bugs. If #341 is fixed,
  `modules/pronote/app/services/pronote_client.py` is the single file to
  revisit.
- Homework is a separate, colour-coded kiosk surface rather than being mixed
  into the chore lists, but it does earn coins through the existing system —
  so school work counts without being indistinguishable from taking the bins
  out.
