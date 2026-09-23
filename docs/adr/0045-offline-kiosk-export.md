# ADR-0045: Offline Kiosk Export — a Single Self-Contained Page for a Holiday With No Internet

**Date:** 2026-09-22
**Status:** Accepted

**See also:** [ADR-0044](0044-task-provider-seam.md) (the seam this reuses, unchanged, to read tasks) ·
[ADR-0021](0021-kiosk-offline-resilience.md) (a different offline problem — see Context) ·
[ADR-0002](0002-server-intermediary-pattern.md)-style reasoning on where credentials live ·
[Offline kiosk export](../how-to/offline-kiosk-export.md) (how to use it)

## Context

A household goes on holiday somewhere with no internet for a few weeks — a rural cabin, a
grandparent's house, wherever. They still want the kids ticking off their chores and homework and
still earning something for it, but:

- **The NAS stays home.** Nobody is taking the Synology, the touchscreen kiosk, or a laptop
  running Docker on holiday.
- **The person running it there may not be the parent.** It could be a grandparent — "not
  technically skilled" was the actual brief. No install step, no command line, no login.
- **Nothing that reaches Google, or anything else, should leave the house.** A Google Tasks
  credential or token is exactly the kind of thing that must never sit in a file someone else
  is holding for three weeks.

This is a different problem from [ADR-0021](0021-kiosk-offline-resilience.md), which is a
browser tab surviving a brief LAN blip *while the backend stays reachable* — a cached poll and a
"pas à jour" badge. Here the backend is not reachable at all, for weeks, from a place that may not
even have the same network.

Three designs were considered and rejected before this one:

- **A second, portable Docker deployment** (compose file + exported image tarballs) — rejected
  outright: "do not create a docker environment."
- **A live fallback mode on the same NAS** (the backend serves a cached snapshot when Google is
  unreachable) — doesn't fit either: the NAS and kiosk are not where this needs to run.
- **Carrying coin balances and the reward catalogue across** — rejected as unnecessary complexity:
  "that is easy to do by the admin once back home" with the existing manual coin-adjustment tool.

## Decision

**The export is one HTML file.** Every task for the chosen window and a batch of celebration GIFs
are embedded directly in it as JSON (tasks) and base64 `data:` URIs (GIFs) — no fetch, no
`Docker`, no build step, no external resource of any kind. Opening the file in any browser —
double-click, drag onto an open window, doesn't matter — is the entire deployment story. A child
ticking a task there writes only to *that page's own* `localStorage`; the page never talks to
anything.

### What is in it, and what is deliberately not

| In | Not in, on purpose |
|---|---|
| Each child's tasks for every day of the window (title, section, a time hint parsed from the title, same as the kiosk shows today) | Any Google credential, token, or account detail — the export *reads* Google Tasks to build the file; the file itself has no way to reach it |
| A batch of already-approved celebration GIFs, embedded as data URIs | Coin balances or the reward catalogue — the household reconciles the holiday's total by hand, once, with the existing manual coin-adjustment tool |
| The coin value and the reward-unit icon (🪙/⭐/❤️), so completing something feels the same | The Admin app, in any form — "if this is only possible by not implementing the admin page and interactions, go for that" |
| Nothing that identifies the household beyond first names and colours already visible on the kiosk | Any way back to the NAS — not a URL, not a hostname, nothing |

### How a day's tasks are decided

`build_offline_export()` (`backend/app/services/offline_export.py`) asks the **live task
provider** — `GoogleTasksProvider` today, the exact seam [ADR-0044](0044-task-provider-seam.md)
built — for each child, once per day of the window. That is what keeps the weekday-coded list
convention (ADR-0019) and every other Google-specific rule out of this feature entirely: it is
resolved once, at export time, by the code that already owns it, and the offline page only ever
sees the *result* — a plain `{date: [tasks]}` map. A future second provider (ADR-0044 step 2)
would need no change here at all.

### The page itself

`backend/app/templates/offline_kiosk.html` is a hand-written, dependency-free shell: inline CSS
matching the kiosk's own look (a colour wash over each child's own colour, white rounded task
cards, the same ✅/⬜ language), and vanilla JS with no framework and no build step — the export
does one `string.replace()` of a marker comment with `json.dumps(payload)`, nothing more.
Vanilla JS specifically because this file has to run **unmodified**, for years if need be, in
whatever browser a grandparent happens to have; nothing here can depend on npm being current or a
CDN being reachable, since neither may exist by the time it is opened.

- **"Today"** is the device's own `new Date()` — there is no server to ask. A day outside the
  exported window shows a friendly message with the window's start and end dates rather than
  nothing.
- **Completions live in `localStorage`**, keyed by child and date, so a reload never loses
  progress and a new day starts every task unchecked with no logic beyond "look up today's key."
- **A running coin total** is derived fresh from `localStorage` on every render (never a separately
  tracked counter that could drift from what was actually ticked), with a footer sentence telling
  the reader to note that number down for a parent to enter later.
- **No undo.** The real kiosk never had a self-undo either; this does not add one.

### The Admin side

A card in **Principal → Système** (`frontend/apps/admin/src/main/offline_export.tsx`): two number
inputs (days, GIF count) and a size estimate that updates as they change, a "Générer" button, and
a list of previously generated packs with delete buttons. The estimate is local-files-only (GIF
sizes actually on disk) and fast — no Google call, so it can update live as a number is typed.

**The zip lands on the NAS, and can be downloaded from Admin.** `POST /admin/offline-export`
writes `data/exports/kids-tada-offline-<timestamp>.zip` inside the backend's own data volume.
Originally nothing handed a browser the file's bytes (SFTP/File Station only); that was the
first cut, and `GET /admin/offline-export/{filename}/download` now streams it back so a parent
can save it from the Admin card directly. It goes through the same traversal/naming guard as
deletion, and exposes nothing new: the zip holds only non-secret task titles and GIFs, and the
endpoint is as unauthenticated as its siblings. Shipping the zip on to whoever is actually going
on holiday (email, a share link) remains a separate, deferred question.

### Safety and limits

- **`days` and `gif_count` are hard-capped** (60, 300) — this endpoint has no auth
  ([ADR-0002](0002-server-intermediary-pattern.md)-style reasoning), so nothing here should be
  able to hang a request or fill the disk.
- **A provider failure never writes a partial zip.** Materialising N days for every child is far
  more provider calls than a single kiosk poll ever makes, so a transient Google hiccup is more
  likely to be hit here than anywhere else that calls the provider. It is now a clean HTTP 503
  ("the task provider is unavailable") with nothing written to disk — found and fixed while
  building this, by actually running the real backend against real (deliberately broken) Google
  credentials rather than only a mocked provider.
- **Filenames are never trusted for deletion.** `DELETE /admin/offline-export/{filename}` resolves
  the path and refuses anything outside `data/exports/` or not matching the export naming
  convention — checked by a test that plants a real file outside the directory and confirms it
  survives the attempt.
- **A shared helper, not a duplicate.** The "split N evenly across children" logic already existed
  for the daily GIF download (`gifs.py`); it moved to `app/utils.py` as `split_evenly` (with its
  doctest) so this feature reuses it instead of a second copy that could drift from the first.

## Consequences

**Good**

- No credential, of any kind, can leave the house through this — the export code never imports
  anything that reads one, and a test asserts the two secret filenames a fixture deliberately sets
  never appear anywhere in the generated output.
- Works on hardware nobody has to set up: any browser, any OS, no install, no login, no network —
  ever, not even once, unlike a design that would need one `docker pull` before leaving.
- Reuses ADR-0044's seam rather than inventing a second way to read tasks, and reuses `gifs.py`'s
  even-split logic rather than a second copy of it.

**Costs and risks**

- **Nothing here reconciles back.** A parent reads the final coin total off the page by eye and
  types it into the real Admin by hand. That is deliberate (the user's own call, not an oversight),
  but it means a real number, read off a screen once, is the only record — miscounted or
  forgotten, and it is simply lost.
- **Base64 GIFs inflate the file by about a third.** A generous GIF count can make for a large
  single HTML file (megabytes, not kilobytes) — fine to unzip locally, more of a question if it is
  ever emailed rather than carried on a drive; exactly the "shipping" question left for later.
- **The device's own clock decides "today."** A phone or laptop with the wrong date or timezone
  shows the wrong day's tasks; nothing here can detect or correct that.
- **A large window plus several children is a lot of provider calls in one request** (`days ×
  children`, each a full list-tasks round trip) — the request can take real time, and nothing here
  makes it a background job. Acceptable for an occasional, deliberate action; would need revisiting
  if `days` or the number of children grows much further.
- **Exports are never cleaned up automatically.** Each one sits in `data/exports/` until a parent
  deletes it from the Admin list; nothing ages them out.
- **Verified locally, not on the NAS.** The service, the API, and the generated page's own
  behaviour (ticking, persistence, the celebration overlay, the provider-failure banner) were all
  exercised for real — the last of those against the real backend with deliberately broken Google
  credentials, not a mock — but none of it has run inside the actual Docker deployment yet.
