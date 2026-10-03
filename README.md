# Kids-TaDa

Kids-TaDa a.k.a. "Kids Task Dashboard" is an interactive and fun family task screen for children. Goal is to motivate the children to tick themselves there task on a mural touchscreen & an extremly simple way for parents to manage those tasks via Google Tasks. The system tracks completion, sums up coins, display happy GIFs, and manages rewards for the coins to trade in.

## Architecture

```mermaid
flowchart TD
    subgraph cloud["☁️ Cloud"]
        gtasks["Google Tasks<br/>lists, prefix-mapped per child"]
        onedrive["OneDrive<br/>each child's personal account"]
    end

    subgraph server["🖥️ FastAPI backend · :8000"]
        api["REST API"]
        db[("SQLite<br/>tasks · coins · bonuses")]
        api <--> db
    end

    subgraph clients["Frontends"]
        screen["📺 Screen<br/>kiosk display"]
        admin["📱 Admin<br/>home network, no auth"]
    end

    subgraph modules["🧩 Optional modules — each its own container, off by default"]
        pronote["Pronote · :8001<br/>homework, timetable, grades"]
        scan["Scan<br/>ScanSnap button to searchable PDF"]
        classify["Classify · :8002<br/>proposes child + folder,<br/>files on a child's accept"]
        engine["OneDrive sync<br/>one engine per child"]
        storage["Storage · :8003<br/>what changed in a folder,<br/>read-only"]
    end

    nas[("🗄️ NAS scans share<br/>one folder per child,<br/>a sub-folder per course")]

    gtasks <-->|"live read + write<br/>on every request"| api
    screen -->|"poll every 60s<br/>+ tap to complete"| api
    admin -->|"poll every 60s<br/>+ manage bonuses/undo"| api
    api -.->|"provider contract"| pronote
    api -.->|"documents strip"| classify
    admin -.->|"direct"| classify
    admin -.->|"direct"| storage
    scan -->|"PDFs"| nas
    classify -->|"files on accept"| nas
    nas <-->|"two-way sync"| engine
    engine <-->|"OAuth"| onedrive
    storage -.->|"reads, read-only"| nas
```

No background sync job for tasks — every request to the backend reads Google Tasks live
(and writes back on completion), so there's no cache to go stale. The one background job
that does exist is unrelated: an APScheduler cron in the backend downloads new celebration
GIFs from Giphy once a day, per child, based on `CHILD_N_GIPHY_KEYWORDS` in `.env` (or a
later override set from the Admin app itself, see ADR-0017) — a parent
reviews each new GIF (keep/discard) from the Admin app before it's ever shown on the kiosk.
See [Technical Architecture](#interactive-documentation-pages) below for the full,
clickable breakdown of every component.

The **optional modules** (see [Modules](#modules)) each run in their own container and are off
by default. **Pronote** feeds school homework, timetable and grades to the kiosk. **Scan**
turns a ScanSnap button press into a searchable PDF on the NAS. **Classify** proposes which
child and which folder it belongs to and files it when a child accepts on the kiosk. **OneDrive
sync** keeps each child's school folder in step with their OneDrive, in both directions, and
**Storage** shows parents what changed. The last three meet in one NAS folder — `<child>/<course>/`
— rather than calling each other, and none of them touches chores or homework. (The kiosk's backend
pays a coin when a child files a scan under a school course; the modules themselves know nothing about
coins or colours.) A delete on the
child's computer reaches the NAS too, so that folder is **not a backup**: recovery is OneDrive's
own recycle bin. See the [Scanning, Sorting & OneDrive Sync](#interactive-documentation-pages)
diagram for how a document travels from the button to the child's OneDrive.

**Seeing what is running.** The top of the Admin app shows one card per container above — running,
not answering, switched off, or "cannot be checked" (the scanner, Watchtower and the sync engines have no
network interface) — with the commands to stop or start each. Below it, one tab per module:
**Principal** (the main module: coins, incentives, GIFs, tasks, system), **Devoirs**, **Scans** and
**Stockage**. See [ADR-0043](docs/adr/0043-admin-modules-panel-and-tabs.md).

## Modules

Most of kids-tada is one backend plus two frontends. Some capabilities instead run as a
**module**: a separate container the backend talks to over a small, deliberately
country-agnostic HTTP contract. The backend never learns what is behind it, so swapping
the implementation changes nothing else.

| Module | Status | What it adds | Implementation |
|---|---|---|---|
| **Homework** | Optional, off by default | School homework on the kiosk — a strip in the timeline (tap to read an item large, then **Terminé** to tick it), a detail panel, coins on completion, and a bonus for working ahead | [`modules/pronote`](modules/pronote/) — Pronote via the Atrium Sud ENT and EduConnect (France) |
| **Timetable** | Optional, off by default (same module) | Today's and the next school day's class periods, side by side above the homework strip, colour-coded by subject so a child can see which books to pack at a glance | Same [`modules/pronote`](modules/pronote/) — a second, read-only endpoint on the same login |
| **Grades** | Optional, off by default (same module) | New grades from "Mes notes" that fall inside an admin-configured range (a grading scale plus a coin-eligible slider, default 16–20 on 0–20) surface at the very top of the kiosk — tap to acknowledge for a coin, and the strip disappears once nothing new/good remains | Same [`modules/pronote`](modules/pronote/) — a third, read-only endpoint on the same login; filtering, coins and settings live on the backend |
| **Scanning** | Optional, off by default (`COMPOSE_PROFILES=scan`) | Press a ScanSnap iX500's button and a searchable PDF appears in a NAS folder. Unlike the rows above it has **no link to the kiosk** and does not use the provider contract — it shares only the NAS and the deployment | [`modules/scan`](modules/scan/) — SANE (`scanimage`) driving the scanner over USB, `img2pdf` + `ocrmypdf` |
| **Sorting scans** | Optional, off by default (`COMPOSE_PROFILES=scan,classify`) | Proposes which child and subject each scan belongs to, from its text and with no language model, and files it into `<child>/<subject>/` when a child accepts. **The kiosk shows each child their own documents with a one-tap accept or a correction**; parents tune the rules and review recent scans in Admin (**🗂️ Classement des scans**). A bad scan can be deleted — from the kiosk (two taps, own waiting scans only) or from Admin — into a restorable trash that is only erased after 30 days | [`modules/classify`](modules/classify/) — keyword rules over the OCR text; children's names come from the backend |
| **OneDrive sync** | Optional, off by default (`COMPOSE_PROFILES=storage`) | Each child's school folder on the NAS is kept in step with their OneDrive **in both directions** — a file the child saves on their PC appears on the NAS, one filed from the kiosk (a scan a child accepts) reaches OneDrive. **Admin shows which files were added, changed or removed** (**☁️ Fichiers récents**). Like scanning it has **no link to the kiosk** | [`modules/storage`](modules/storage/) — a read-only folder observer, plus the off-the-shelf [`abraunegg/onedrive`](https://github.com/abraunegg/onedrive) client per child ([`compose.storage.yml`](compose.storage.yml)) |

- **Turn it on:** [Enable homework](docs/how-to/enable-homework.md) (the timetable and grades strips need no extra module config — grade filtering is set from Admin)
- **How it fits together:** [Homework, Timetable & Grades Modules diagram](#interactive-documentation-pages) — the contract, the Pronote implementation, and the upstream systems, node by node
- **Why it is a module at all:** [ADR-0022](docs/adr/0022-pluggable-homework-provider-module.md)
- **What the kiosk does with it:** [ADR-0023](docs/adr/0023-homework-on-the-kiosk.md) (homework) · [ADR-0026](docs/adr/0026-timetable-on-the-kiosk.md) (timetable) · [ADR-0028](docs/adr/0028-grades-on-the-kiosk.md) (grades)
- **Scanning:** [Enable scanning](docs/how-to/enable-scanning.md) to set it up, [ADR-0030](docs/adr/0030-scan-to-nas-module.md) for why it works the way it does

- **Turn it on:** [Enable OneDrive sync](docs/how-to/enable-storage.md) · **Why it is built this way:** [ADR-0038](docs/adr/0038-external-storage-module.md)

Supporting a different country's school system means writing a sibling container that
serves the same four required endpoints (`GET /provider`, `GET /homework`,
`POST /homework/{id}/completion`, `POST /sync`), plus two further **optional** ones: `GET
/timetable` if it should also drive the timetable strip, and `GET /grades` if it should
also drive grade compensation, and pointing `HOMEWORK_PROVIDER_URL` at it. No backend or
frontend change. Running a module is never required: leave `HOMEWORK_PROVIDER_URL` empty
and the kiosk looks exactly as it did before.

## Docs

| Doc | What it covers |
|---|---|
| [Architecture decisions](docs/adr/README.md) | All 42 ADRs — the *why* behind every non-obvious design choice |
| [Functional spec](docs/spec/functional-spec.md) | Static snapshot — the living version is the [interactive Functional Flows page](#interactive-documentation-pages) |
| [Modules](#modules) | Optional capabilities that run as their own container — currently homework, timetable and grades |
| [Enable homework](docs/how-to/enable-homework.md) | Turn the homework module on: `.env`, one extra container, and what the kiosk then shows (timetable and grades included) |
| [Classify scans](docs/how-to/classify-scans.md) | Run the rule-based document classifier over your scanned PDFs and tune it: which child, which subject, and exactly why (not yet part of the running stack) |
| [Enable OneDrive sync](docs/how-to/enable-storage.md) | Keep each child's school folder on the NAS and in their OneDrive in step, both ways, and see what changed in Admin: sign-in, the safe first sync, permissions, what to verify |
| [Enable scanning](docs/how-to/enable-scanning.md) | Press a ScanSnap iX500's button, get a searchable PDF in a NAS folder: USB check, share folder, `.env`, first-scan checklist |
| [Test locally](docs/how-to/test-locally.md) | Run backend + frontend without containers, including Google OAuth setup |
| [Add an extra child](docs/how-to/add-an-extra-child.md) | New Google Tasks lists + one `.env` block, no code changes |
| [Set up CI on GitHub](docs/how-to/setup-ci-on-github.md) | One-time repo config for the image-publishing workflow, plus the image download table |
| [Deploy on Synology NAS](docs/how-to/deploy-on-synology-nas.md) | Full walkthrough: SSH/Docker access, credentials, Watchtower, backups, troubleshooting |
| [Migrate/rename a NAS deployment](docs/how-to/migrate-nas-deployment.md) | Move to a new directory/project name **without losing the database** — the volume-rename gotcha and its fix |
| [Set up a Chromebook kiosk](docs/how-to/setup-chromebook.md) | Thin-client kiosk display, no Linux needed |
| [Set up an Android tablet kiosk](docs/how-to/setup-android-tablet.md) | Fully Kiosk Browser setup, plus turning the screen off without the power button: 🌙 Dodo button, schedule, motion wake, a USB button on the dock |
| [Offline kiosk export](docs/how-to/offline-kiosk-export.md) | Generate a single self-contained page for a holiday with no internet — no NAS, no Docker, no credentials |
| [Early design notes](docs/mindmap/) | Raw brainstorming that shaped ADR-0001–0004 — **historical**, describes a Google Calendar-based design later superseded by Google Tasks (ADR-0012); kept for context, not as current architecture |

## API documentation and task payloads

The backend is a thin layer over Google Tasks. It reads the live Google Tasks API for the task list,
then transforms that raw data into a child-facing response for the kiosk and admin UI.

### Swagger / OpenAPI

When the backend is running locally:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI JSON: http://localhost:8000/openapi.json

### Raw Google Tasks response

Example of the upstream payload returned by Google Tasks:

```json
{
  "kind": "tasks#task",
  "id": "abc123",
  "etag": "\"abc123\"",
  "title": "Brush teeth",
  "updated": "2026-09-08T07:10:00.000Z",
  "selfLink": "https://www.googleapis.com/tasks/v1/lists/123/tasks/abc123",
  "status": "needsAction",
  "due": "2026-09-08T00:00:00.000Z"
}
```

This payload is provided by Google and contains the task metadata, but it does not include our app's
child-local completion state, coin balance, or the UI grouping logic used on the screen.

### App response returned to the screen

The app flattens and enriches the Google data before returning it to the frontend:

```bash
curl http://localhost:8000/children/child1/tasks
```

Example response:

```json
{
  "tasks": [
    {
      "id": "evt_a_2026-09-08",
      "summary": "Brush teeth",
      "completed": false,
      "start_iso": "2026-09-08T07:30:00",
      "section_label": "Morning",
      "section_id": "MTlisttaskslistid123"
    },
    {
      "id": "evt_b_2026-09-08",
      "summary": "Get dressed",
      "completed": true,
      "start_iso": null,
      "section_label": "Morning",
      "section_id": "MTlisttaskslistid123"
    }
  ],
  "coins": 27,
  "coins_gained_today": 4,
  "coins_lost_today": 0,
  "list_issues": []
}
```

The app adds the fields the UI actually needs:

- `completed`: whether this task occurrence has already been completed in our local database
- `start_iso`: a synthetic start time, parsed from the task's own title (e.g. "à 7h30") — `null` when its title carries no time hint; Google Tasks has no time-of-day field of its own
- `section_label`: grouping label, taken from the containing Google Tasks list's title, for example `Morning`
- `section_id`: the containing Google Tasks list's own id — which section a task groups into
- `list_issues`: any Google Tasks lists matched to this child whose title doesn't follow the `DAYCODE - Childname - Label` convention (see [ADR-0019](docs/adr/0019-weekday-coded-task-list-titles.md)), each as `{list_title, reason, suggestion}`
- `coins`, `coins_gained_today` and `coins_lost_today`: local account totals derived from our own ledger, not from Google — gained/lost are reported separately rather than netted, so a same-day loss (a reward redemption, a countdown penalty) doesn't cancel out what was earned

In short: Google provides the raw task list, while the app layer adds the family-specific completion and reward logic that the screen renders.

### Interactive documentation pages

Two self-contained HTML pages describe the project visually with clickable Mermaid diagrams.
They must be served over HTTP (not opened as `file://`) so the browser can fetch the `.mmd` files.

```bash
# From the repo root — defaults to port 9998, or pass any free port
python3 scripts/serve-docs.py
```

> Don't use plain `python3 -m http.server` from the repo root for this — it serves
> every file in the working directory, including `.env` and the gitignored Google
> credential/token JSON files, with a raw directory listing at `/`.
> `scripts/serve-docs.py` only ever serves `doc-as-code-architecture/`, `doc-as-code-specifications/` and `docs/`
> (the last one so the ADR/how-to links inside the tables resolve).

Then open in a browser:

| Page | URL | What it shows |
|------|-----|---------------|
| **Technical Architecture** | <http://localhost:9998/doc-as-code-architecture/> | Technical building blocks: backend, frontend, DB, infra, tests, and the optional modules |
| **Homework, Timetable & Grades Modules** | <http://localhost:9998/doc-as-code-architecture/#homework-modules> | The homework + timetable + grades module contract and its Pronote implementation — see [Modules](#modules) |
| **Scanning, Sorting & OneDrive Sync Modules** | <http://localhost:9998/doc-as-code-architecture/#documents-modules> | How a scan travels from the ScanSnap's button to the child's OneDrive: the scan, classify and storage modules, the sync engine, and the NAS folder they meet in — see [Modules](#modules) |
| **NAS Deployment** | <http://localhost:9998/doc-as-code-architecture/#nas-deployment> | How the system is actually deployed on a Synology NAS today, including the scanner, classify, storage and OneDrive sync containers |
| **Functional Flows** | <http://localhost:9998/doc-as-code-specifications/> | The 9 flows (tasks through to scan-and-sync) + race conditions + strict mode detail |

Click any node in a diagram to jump to its description in the table below the diagram.  
To change a diagram, edit the `.mmd` file in the corresponding `assets/` folder — never the HTML shell.

## Repository Structure

```
kids-tada/
├── doc-as-code-architecture/                         # Interactive architecture + deployment diagrams (serve with scripts/serve-docs.py)
│   ├── index.html                       # Diagram shell — do not edit the MMD here
│   └── assets/
│       ├── mermaid-tech-architecture-diagram.mmd
│       ├── mermaid-tech-architecture-table.md
│       ├── mermaid-homework-modules-diagram.mmd
│       ├── mermaid-homework-modules-table.md
│       ├── mermaid-documents-modules-diagram.mmd
│       ├── mermaid-documents-modules-table.md
│       ├── mermaid-nas-deployment-diagram.mmd
│       └── mermaid-nas-deployment-table.md
├── doc-as-code-specifications/                        # Interactive functional spec (9 flows, race conditions)
│   ├── index.html
│   └── assets/
│       ├── mermaid-functional-flows-diagram.mmd
│       └── mermaid-functional-flows-table.md
├── backend/
│   ├── app/
│   │   ├── main.py                      # FastAPI app + CORS + health
│   │   ├── utils.py                     # Pure helpers with doctests
│   │   └── services/                    # gtasks_sync, tasks, coins, rewards (stubs)
│   ├── tests/
│   ├── Dockerfile                       # python:3.11-slim, single-stage
│   └── pyproject.toml
├── modules/                             # Optional capabilities, each its own container (see "Modules")
│   ├── pronote/                         # Homework + timetable + grades provider — Pronote via Atrium Sud + EduConnect
│   │   ├── app/
│   │   │   ├── api/                     # Provider contract (homework.py, timetable.py, grades.py) + module admin (admin.py)
│   │   │   └── services/                # pronote_client.py (ENT login), sync.py (reconciliation)
│   │   ├── tests/
│   │   ├── Dockerfile                   # python:3.11-slim, own image and kids-tada-school-pronote-data volume
│   │   └── pyproject.toml
│   ├── scan/                            # ScanSnap iX500 button → searchable PDF on the NAS (no link to the kiosk)
│   │   ├── app/                         # scanner.py (SANE via scanimage), pdf.py (blank skip, img2pdf, OCR), watcher.py (poll loop)
│   │   ├── tests/
│   │   ├── Dockerfile                   # debian:12-slim + sane-utils + ocrmypdf, own image
│   │   └── pyproject.toml
│   ├── classify/                        # Which child, which subject: keyword rules over the scans' OCR text, proposals kept, filed on a child's accept
│       ├── app/                         # classifier.py, rules.py, taxonomy.py (the rules); service.py, api.py, main.py (the container); cli.py (tuning)
│       ├── tests/
│       └── pyproject.toml
│   └── storage/                         # Read-only observer of each child's synced folder: what was added, changed or removed (feeds Admin's Fichiers récents)
│       ├── app/                         # walker.py (read a tree without touching it), service.py (settle, baseline, removals), api.py, main.py
│       ├── tests/
│       └── pyproject.toml
├── compose.yml                          # The always-on stack, plus the optional modules behind compose profiles
├── compose.storage.yml                  # One OneDrive sync engine per child (pinned image) — loaded only via COMPOSE_FILE
├── frontend/
│   ├── apps/
│   │   ├── screen/                      # Child kiosk UI — localhost:12345
│   │   │   ├── Dockerfile               # node:20-alpine build → nginx:1.27-alpine
│   │   │   └── nginx.conf
│   │   └── admin/                       # Parent admin panel — localhost:9999 (also serves the docs pages)
│   │       ├── Dockerfile               # build context is the REPO ROOT — bundles doc-as-code-architecture/, doc-as-code-specifications/, docs/
│   │       └── nginx.conf
│   └── packages/
│       ├── types/                       # Shared TypeScript interfaces
│       └── ui/                          # Shared React components
├── docs/
│   ├── adr/                             # Architecture Decision Records (0001–0028)
│   ├── how-to/
│   │   ├── test-locally.md              # Run backend + frontend without containers
│   │   ├── add-an-extra-child.md        # New Google Tasks lists + one .env block
│   │   ├── enable-homework.md           # Turn the homework module on (.env + one extra container)
│   │   ├── setup-ci-on-github.md        # One-time GitHub repo config for the CI workflow
│   │   ├── deploy-on-synology-nas.md    # NAS deployment — pulls pre-built images from GHCR by default
│   │   ├── migrate-nas-deployment.md    # Rename/move a deployment without losing the DB
│   │   └── setup-chromebook.md          # Chromebook kiosk setup (Option A: thin client, no Linux)
│   ├── mindmap/                         # Historical — early Calendar-based brainstorming, superseded by ADR-0012
│   └── spec/
│       └── functional-spec.md           # Static spec — living version is doc-as-code-specifications/
├── .github/
│   └── workflows/
│       └── build-and-publish.yml        # Builds all seven images, pushes to ghcr.io and cuts a release on push to main
├── compose.yml                          # backend + pronote + screen + admin + watchtower — pulls from GHCR by default, --build for local source
├── .dockerignore                        # Repo-root build context (used by the admin service)
├── .env.example                         # All config vars documented inline
└── README.md
```

## Development

```bash
# Backend
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload

# Frontend
cd frontend
pnpm install
pnpm --filter screen dev   # kiosk UI — one column per child
pnpm --filter admin dev    # parent admin
```

## GitHub repository setup

**Automatically delete head branches** — enabled under repo Settings → General →
Pull Requests. When a PR merges, GitHub deletes its source branch automatically
(the commits already live on via the merge commit, so nothing is lost). Keeps the
branch list free of stale one-off branches like `claude/*` task branches after
their PRs merge.

## Deployment

### Continuous Integration

[`.github/workflows/build-and-publish.yml`](.github/workflows/build-and-publish.yml)
builds and publishes seven images to GitHub Container Registry on every push to `main`
(or manually via `workflow_dispatch`), using the built-in `GITHUB_TOKEN` — no secrets to
configure. Each image also gets a version tag — a minor-only counter starting at
`1.0.0` (see [ADR-0015](docs/adr/0015-minor-only-version-tagging.md)), no changelog
semantics, just an ordered, human-readable name alongside `:latest`/`:<sha>`. Repository
setup (Actions permissions, workflow permissions, package visibility) and the full image
download table are documented in
[docs/how-to/setup-ci-on-github.md](docs/how-to/setup-ci-on-github.md).

| Image (= container) | Registry | Pull latest |
|---|---|---|
| `kids-tada-backend` | [ghcr.io/rbrackma/kids-tada/kids-tada-backend](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-backend) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-backend:latest` |
| `kids-tada-kiosk-ui` | [ghcr.io/rbrackma/kids-tada/kids-tada-kiosk-ui](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-kiosk-ui) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-kiosk-ui:latest` |
| `kids-tada-admin-ui` | [ghcr.io/rbrackma/kids-tada/kids-tada-admin-ui](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-admin-ui) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-admin-ui:latest` |
| `kids-tada-school-pronote` | [ghcr.io/rbrackma/kids-tada/kids-tada-school-pronote](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-school-pronote) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-school-pronote:latest` — optional, see [Modules](#modules) |
| `kids-tada-scanner-scansnap` | [ghcr.io/rbrackma/kids-tada/kids-tada-scanner-scansnap](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-scanner-scansnap) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-scansnap:latest` — optional, see [Modules](#modules) |
| `kids-tada-scanner-classifier` | [ghcr.io/rbrackma/kids-tada/kids-tada-scanner-classifier](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-scanner-classifier) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-classifier:latest` — optional, see [Modules](#modules) |
| `kids-tada-storage` | [ghcr.io/rbrackma/kids-tada/kids-tada-storage](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-storage) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-storage:latest` — optional, see [Modules](#modules) |

(`compose.yml`'s other service, `kids-tada-watchtower`, and the per-child OneDrive sync engine are
third-party images, not something this repo builds or publishes. Every image above is named exactly
like the container that runs it — see [ADR-0042](docs/adr/0042-image-names-follow-container-names.md).
Each release lists all of them.) This repo is
**private**, so these packages default to private too — see the how-to above for making
them public, which is what lets the NAS `docker compose pull` without a `docker login`.
The links above go live after the first successful workflow run.

### What it costs to run

What each container needs to download and to run, measured on the author's Synology DS925+
(4 GB of RAM, no GPU) on 2026-09-20 with images built from `main`. All figures are in MiB.

| Container = image | Needed when | Download | RAM idle | RAM peak so far |
|---|---|---:|---:|---:|
| `kids-tada-backend` | Always | 92 | 77 | 89 |
| `kids-tada-kiosk-ui` | Always | 19 | 10 | 11 |
| `kids-tada-admin-ui` | Always | 20 | 10 | 10 |
| `kids-tada-watchtower` (image `containrrr/watchtower`) | Always (automatic updates) | 5 | 11 | 17 |
| `kids-tada-school-pronote` | Homework, timetable and grades | 70 | 73 | 94 |
| `kids-tada-scanner-scansnap` | Scanning | 185 | 37 | 43 \* |
| `kids-tada-scanner-classifier` | Sorting scans | 67 | 91 | 109 |
| `kids-tada-storage` | OneDrive sync (Admin's *Fichiers récents*) | 66 | 59 | 69 |
| `kids-tada-storage-onedrive-<id>` — **one per child** (image `driveone/onedrive`, pinned by digest) | OneDrive sync | 39 | *not measured* | *not measured* |
| **Everything except the sync engine** (its RAM is not measured yet) |  | **525** | **368** | **443** |
| **Without the optional modules** (first four rows) |  | **136** | **108** | **127** |

The two OneDrive rows were measured a day later (2026-09-21), on the same NAS. `kids-tada-storage`
is a small read-only Python service (like `classify` without its OCR and PDF libraries). The sync
engine is a third-party image and there is **one per child**, so its cost is multiplied by the number
of children; its download is measured, but its **RAM is not yet** — a first reading was taken while it
was still settling, so it is left out rather than guessed. See
[Measuring your own NAS](#measuring-your-own-nas) to get real numbers — **measure the engine once
it has finished its first sync and been idle for a while**, because a sync in progress uses far
more memory than a resting one.

\* **Not a real peak for the scanner.** It was read before any document had been scanned, so it
does not include OCR (Ghostscript and Tesseract), which is when this container uses the most
memory. Treat 43 MiB as a floor, not a ceiling, until it is measured under load.

How these were measured, so you can compare against your own machine:

- **Download** is the compressed size of each image (`docker save <image> | gzip | wc -c`), which
  is about what a first `docker pull` transfers. An *update* is far smaller, because layers you
  already have (the Python and Debian base layers, most of a dependency install) are not fetched
  again.
- **RAM idle** is a `docker stats --no-stream` snapshot with nothing happening.
- **RAM peak so far** is the container's cgroup high-water mark since it last started
  (`memory.max_usage_in_bytes`). It **includes file cache**, so it is an upper bound on what the
  container really needs, and it only reflects what has happened since the container started.
- Totals are computed from the unrounded figures, so they may differ by a MiB from the sum of the
  rounded rows above.
- **Disk space used** by the images once unpacked is larger than the download and is not listed
  here; it has not been measured.

The whole stack sits at roughly a third of a GB of RAM, which matters on a small NAS.

#### Measuring your own NAS

Run these over SSH (each needs `sudo` on stock DSM). Send the output along with the NAS model and
its RAM if you want the table above updated.

```bash
# RAM idle: one snapshot for every kids-tada container that is running
sudo docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' $(sudo docker ps --filter name=kids-tada -q)
```

```bash
# RAM peak so far (cgroup high-water mark, includes file cache), in MiB
for c in $(sudo docker ps --filter name=kids-tada --format '{{.Names}}'); do
  id=$(sudo docker inspect -f '{{.Id}}' "$c")
  f=$(ls /sys/fs/cgroup/memory/docker/$id/memory.max_usage_in_bytes /sys/fs/cgroup/system.slice/docker-$id.scope/memory.peak 2>/dev/null | head -1)
  printf '%-45s peak MiB: %s\n' "$c" "$([ -n "$f" ] && sudo awk '{printf "%.0f", $1/1048576}' "$f" || echo n/a)"
done
```

```bash
# Download: compressed size of the two OneDrive images, about what a first pull transfers (MiB)
for img in ghcr.io/rbrackma/kids-tada/kids-tada-storage:latest "$(sudo docker images -q driveone/onedrive | head -1)"; do
  printf '%-50s ' "$img"; sudo docker save "$img" | gzip | wc -c | awk '{printf "%.0f MiB\n", $1/1048576}'
done
```

```bash
# Disk the images occupy once unpacked, and the volumes' share of it
sudo docker system df
```

`n/a` in the peak means this NAS keeps its cgroup files somewhere else; the `docker stats` figure
is still valid.

### Running It

`compose.yml` sets both `image:` (pulled from GHCR by default) and `build:` (local
source, via `docker compose up -d --build`) for each of the app services above, plus
a `kids-tada-watchtower` service that auto-updates containers when a newer image is published. Containers and volumes are named `kids-tada-<role>` ([ADR-0035](docs/adr/0035-container-and-volume-naming.md)).

```bash
docker compose pull && docker compose up -d   # pull pre-built images (default)
# or
docker compose up -d --build                  # build from local source instead
```

**Watchtower only updates containers that already exist** — the command above (a
human, once) is what creates and starts all four containers together, including
Watchtower itself; there's no way to skip straight to "just start Watchtower and let
it install the rest." After that one-time bootstrap, Watchtower alone handles routine
updates with no further manual step. On Synology DSM specifically, this also needs
`sudo` on every `docker`/`docker compose` command (no separate `docker` group by
default) and an SSH account in DSM's `administrators` group — see the how-to below.

Full NAS walkthrough (SSH/Docker access setup, OAuth setup, credentials, auto-start,
Watchtower, backups, troubleshooting):
[docs/how-to/deploy-on-synology-nas.md](docs/how-to/deploy-on-synology-nas.md).

## Hardware

Raspberry Pi 4 + 10–13" touchscreen + PIR sensor. See [hardware/README.md](hardware/README.md).
