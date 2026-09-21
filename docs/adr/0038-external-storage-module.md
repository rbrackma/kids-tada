# ADR-0038: External Storage Module — a Two-Way OneDrive Sync, Observed Read-Only

**Date:** 2026-09-20
**Status:** Accepted — implemented in `modules/storage`; the spike's results are at the end, with what is still to confirm at first deployment

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the optional-module
pattern) · [ADR-0030](0030-scan-to-nas-module.md) (the scanner that writes to the NAS) ·
[ADR-0032](0032-classify-service-and-filing.md) (the closest sibling: a module that watches a
NAS folder, takes its children from the backend, and files documents into per-child folders) ·
[ADR-0034](0034-admin-classification.md) (an Admin screen that talks to a module directly) ·
[ADR-0035](0035-container-and-volume-naming.md) (naming and the compose tests this must obey)

## Context

Each child works on a computer, and their files are synced to a **personal Microsoft
account's OneDrive**. The parents want those files on the NAS too, and want to change things
from either side: a file added or edited on the child's PC must appear on the NAS, and a file
dropped into the NAS folder must appear in the child's OneDrive. In Admin, a parent should be
able to see **which files were added or updated recently**, per child.

Further facts shape the design:

- The audience is **parents only** (Admin). Nothing here appears on the kiosk today, so file
  names never show on a screen the children and visitors can see.
- **The NAS already holds a per-child folder tree.** The scan module (ADR-0030) drops PDFs in
  a shared scans folder, and the classify service (ADR-0032) files each one, on the child's
  tap, into `<scans>/<child name>/<subject>/`. Sending a file into a child's OneDrive is
  therefore already half-built: it is a file arriving in a folder that a sync engine watches.
- A **kiosk-driven push** of files to each child's OneDrive was mentioned as a possible later
  use. It must not be made hard, but it is not built now.
- The account type matters: with a *personal* account a third-party sync client can obtain an
  OAuth token by itself. A school or Microsoft 365 tenant often blocks that without admin
  consent, so this ADR assumes personal accounts only.

Synchronising two file trees in both directions is a solved but subtle problem — conflicts,
half-written files, propagated deletes, token refresh. None of it is worth reimplementing
inside kids-tada.

## Decision

Split the feature into **a sync engine we run but do not write**, and **a small observer we
do write**.

### 1. The sync engine — off the shelf, one container per child

A two-way OneDrive client in monitor mode — currently the `abraunegg/onedrive` image
(`driveone/onedrive`) — syncs one child's OneDrive to one NAS folder. It owns everything
two-way: change detection on both sides, conflict copies, retries, token refresh. The client
is single-account, so there is **one engine container per child**, named
`kids-tada-storage-onedrive-<child id>` (ADR-0035: the technology suffix appears where it is
what distinguishes the container), with its token in a pinned volume
`kids-tada-storage-onedrive-<child id>-data`.

- It is a **third-party image on a pinned tag and is deliberately not in Watchtower's list**:
  an unattended update of a sync client that can delete files is not wanted. Watchtower's list
  is asserted exactly by `backend/tests/unit/test_compose.py` (ADR-0035), so that test is
  updated in the same change, on purpose.
- **Only one OneDrive folder is synced per child, not the whole OneDrive.** The engine's
  selective-sync list restricts it to a per-child setting — for this household the school-year
  folder (`<child folder>/2026-2027-quatrieme`, from the OneDrive root), whose subfolders are the courses.
  The sign-in is that of the account that *owns* the folder, done once, and the token stays in
  the engine's volume; nothing secret goes in `.env`. The client mirrors the **whole remote
  path** under its sync directory (`/onedrive/data/<child folder>/<year>/…`), not just
  the chosen folder, so to get the course folders directly under `<scans>/<child name>` the
  child's folder is bind-mounted at that path inside the container. That mount is what the
  spike ([runbook](../spikes/onedrive-sync-spike.md), step 3) has to prove; if it does not work,
  classify gets a configurable course root instead.
- **A sharing link (`1drv.ms/...`) cannot be used instead of a sign-in.** It lets a person open
  the folder in a browser, but the same address asked through the API is refused as
  unauthenticated (tested), and a link gives no way to sync in both directions in any case.
- Because Compose services are static, adding a child means adding an engine service — unlike
  the `.env`-only "add an extra child" flow. The how-to documents a copy-paste block.
- `rclone bisync` was considered and not chosen: it is a scheduled job rather than a live
  watcher and needs a careful initial `--resync`. Synology's native Cloud Sync is a valid
  substitute for the engine, since the observer only needs a folder.
- No `env_file:` and no `.env` mount: it holds a Microsoft refresh token and needs none of the
  household's Google or school credentials (the rule ADR-0030 and ADR-0032 set).

### 2. The observer — `modules/storage`, read-only

A new container **`kids-tada-storage`** (image `ghcr.io/rbrackma/kids-tada/kids-tada-storage` since ADR-0042, own SQLite
volume `kids-tada-storage-data`) that mounts the storage root **read-only** and reports what
changed. It never writes to the tree, so a bug in it cannot delete a child's homework.

- **Children come from the backend**, via `GET /config`, exactly as classify does (ADR-0032) —
  no `STORAGE_CHILD_N_*` block in `.env`, so the ids cannot drift from the kiosk's. Each
  child's folder is `<root>/<child name>` with the same path-character stripping classify
  applies. A child with no such folder is simply not watched. The last `/config` answer is
  kept if the backend goes away.
- **It scans on an interval and keeps a snapshot per child:**
  `child_id, rel_path, size, mtime, first_seen_at, last_changed_at, state`. Comparing a scan
  with the snapshot yields **new**, **updated** and **removed**. (mtime alone cannot tell new
  from updated, because sync engines preserve source mtimes.)
- **First scan is a baseline**, not a burst of "new" files: everything present when a child's
  folder is first seen is recorded as already seen.
- **A file is reported only once it has been stable** — same size and mtime across two scans —
  so a half-synced download is not announced.
- **Ignore patterns** (configurable) drop Office lock/temp files (`~$*`, `*.tmp`) and the
  engine's bookkeeping files. Conflict copies are *not* hidden: they are real files a parent
  will want to notice.
- **Removals are recorded and shown**, because two-way sync propagates deletes and that is the
  event a parent most needs to see.
- Its database is created on start-up. A later release that *adds a column* would need the
  additive repair of ADR-0025, which is not built here because there is nothing to repair yet.
  Like classify it takes no `.env`; it needs only `STORAGE_BACKEND_URL`.

### 3. Admin talks to it directly; the backend is not involved

Admin already reaches modules straight from the browser at `hostname:800x` (homework on 8001,
classify on 8002). The observer follows that precedent: it publishes **8003** and serves
`GET /admin/files?child_id=&since=&limit=`, `POST /admin/scan` and `GET /admin/provider`, and
a **"Fichiers récents"** section in Admin renders them. There is no backend proxy and no
`*_PROVIDER_URL` switch, because the kiosk does not use it — the feature exists when the
`storage` profile is running, and Admin hides the section when the module does not answer.
Nothing in the contract says OneDrive: a different provider is a different engine feeding the
same observer. A backend proxy would be added only if a kiosk surface is.

### 4. How it meets the scanner

**The default is the shared layout.** `STORAGE_SHARE_PATH` defaults to `SCAN_SHARE_PATH`, so
the storage root *is* the scans tree, and each child's engine syncs `<scans>/<child name>` —
the folder where classify files that child's accepted scans. **A child tapping "accept" on the
kiosk then puts a document in their OneDrive with no new code** — this is the "push" that was
asked for — and the observer shows each filed scan in Admin as a new file, next to whatever
the child added from their PC. Unfiled scans at the top of the share are unaffected, because
neither the engine nor the observer looks there. It also means a child's subject folders
(`Maths/`, `Français/`, …) appear in their OneDrive, and anything they save into those
folders from the PC lands on the NAS.

The observer is agnostic about who puts files in a folder, so a household that does *not*
want scans in OneDrive can set `STORAGE_SHARE_PATH` to its own folder (`/volume1/onedrive`)
and the two never touch. That is the documented alternative, not the default.

### 5. Recovery is OneDrive's, and nothing is built on top

A delete on the child's PC deletes the file on the NAS once synced. **Accepted as is:**
recovery relies on OneDrive's own recycle bin and version history (roughly 30 days for
deleted files on personal accounts). There are no NAS snapshots, no Hyper Backup, no trash
folder and no restore feature in kids-tada. The how-to states plainly that recovery happens
in OneDrive, and for how long.

### 6. Opt-in

Profile `storage` (`COMPOSE_PROFILES=…,storage`), like `scan` and `classify`: the engine
needs a one-time interactive sign-in per child, and a household without it must not have
`docker compose up` fail on it. The new image joins the GitHub Actions build matrix, the
README container table, and the compose tests (names `kids-tada-*`, service = container,
volumes pinned, `depends_on` and inter-container URLs resolving).

## Consequences

**Good**
- kids-tada contains no sync logic and no Microsoft API code; the hard parts are delegated to
  a maintained client.
- The observer is read-only by construction, and the whole feature is removed by dropping the
  profile.
- It reuses two patterns already proven here — children from the backend, and Admin talking to
  a module directly — instead of adding a third.

**Costs and risks**
- **The NAS folder is not a backup** (§5), and a mistaken delete is found and fixed in
  OneDrive, not here.
- **One engine container, sign-in and token volume per child**, and editing the compose file to
  add one.
- **Origin is unknowable.** A file from the PC and one from the NAS look the same in the
  folder, so Admin can say "new" or "updated", not "added by the child".
- **Renaming a child changes their folder** (the same gotcha as ADR-0032): the observer looks
  for the new name, and the engine's bind path has to be changed by hand.
- **Ownership must line up.** In the default shared layout, classify writes as
  `CLASSIFY_OUTPUT_UID/GID` and the engine runs as its own UID/GID; if they differ, files
  filed by classify may be unreadable to the engine, or the reverse. The how-to sets the
  engine's UID/GID from the same `SCAN_OUTPUT_UID/GID`. Narrower than first feared (spike):
  the scan module sets every PDF to mode 664, so a root-owned scan is still readable and
  uploadable by the engine; what breaks is a folder classify *creates* — only `Autre`, ADR-0039 —
  which is `775` root-owned and so not writable by the engine unless `SCAN_OUTPUT_UID/GID` is set.
- **The engine's default file modes are owner-only, and must be relaxed.** Found in the spike:
  the client creates folders `700` and files `600`, so any other DSM account, SMB user or
  non-root container (the observer) cannot read what it syncs. The engine's config sets
  `sync_dir_permissions = "775"` and `sync_file_permissions = "664"`. They apply only to files
  and folders created *afterwards*, so they must be in place before the first sync.
- **Course folders and classify's subjects do not match, and must before this ships.** The
  child's OneDrive has one folder per course, named by the family (`francais`, `hist-geo`,
  `english`, two separate German folders, `physique-chimie`, `templates`, …), while classify
  files into its own names (`Français`, `Histoire-Géographie`, `Anglais`, `Allemand`, …;
  ADR-0031/0034). Left alone, the shared layout would put a second, parallel set of subject
  folders next to the courses. Worse, OneDrive is case-insensitive and the NAS is not, so a
  pair like `Maths`/`maths` would collide. The decided fix is that
  **classify adopts the child's own course folders** as its filing targets, through a per-child
  subject → folder mapping ([ADR-0039](0039-classify-files-into-course-folders.md)), built
  before the storage module. Until that ships, the separate layout (§4) is the safe one to run.
- **Deleting a filed scan in OneDrive deletes it on the NAS.** Classify treats a document as
  history once it is filed and never looks at it again, so nothing breaks — but the scan is
  gone from the NAS as well.
- **Sign-in expiry is not visible in Admin.** A refresh token that lapses shows up in the
  engine's logs; the observer only sees that nothing changes. Surfacing it is a follow-up.
- **Snapshot cost.** Scans stat every file; fine for homework folders, worth a depth or
  file-count cap if someone points it at a photo library.

## Spike results (2026-09-21)

Run on the household's NAS, with a personal Microsoft account, from the
[runbook](../spikes/onedrive-sync-spike.md). Nothing in it touched OneDrive until the two-way steps,
and those only ever created `zz-spike-*` test files.

**Verified**

- **Sign-in works headless over SSH**: the client prints a link, the redirect address is pasted at
  its prompt (the app is the client's documented default application ID, redirect on Microsoft's own
  `nativeclient` page). The token survives a re-run without a second sign-in.
- **The remote path is kept from the OneDrive root** — `<folder>/<year>/…`, with **no** `Documents/`
  prefix (that word in a OneDrive web address is the library, which *is* the root).
- **The flat layout works.** Bind-mounting the child's NAS folder at the path the client expects
  the remote folder gives `<child>/<course>/…` directly, identical to a plain download. No
  configurable course root is needed in classify.
- **Default modes are owner-only** (`700` folders, `600` files) and must be relaxed with
  `sync_dir_permissions = "775"` and `sync_file_permissions = "664"` — set before the first sync.
- **A two-way dry run plans nothing** after a complete download.
- **NAS → OneDrive uploads work** for a file the way the scan module writes it (mode `664`, even
  root-owned). A root-owned `600` file fails with "Failed to upload": an artefact of the test file,
  not of real scans.
- The client will **create the single folder online if it cannot find it**, so a mistyped remote
  folder in two-way mode makes a stray empty folder rather than an error.

**Not verified — to confirm at first deployment** (each is in the how-to's checklist)

- OneDrive → NAS arriving as a file (the log counted the new item; the listing was not seen).
- A rename on the NAS reaching OneDrive as a *move*, not a delete plus a copy.
- A deleted file being recoverable from OneDrive's recycle bin — the recovery this ADR relies on.
- What the client does with a `Maths`/`maths` case collision.
- Live (monitor) mode: how soon it notices a change, surviving a restart, its idle cost, and two
  engines side by side.
