# ADR-0043: Admin — a Status Panel for Every Container, and One Tab per Module

**Date:** 2026-09-22
**Status:** Accepted

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the module pattern this makes visible) ·
[ADR-0030](0030-scan-to-nas-module.md), [ADR-0032](0032-classify-service-and-filing.md),
[ADR-0038](0038-external-storage-module.md) (the optional modules) ·
[ADR-0042](0042-image-names-follow-container-names.md) (the container names it shows) ·
[ADR-0025](0025-additive-schema-repair.md) and [ADR-0034](0034-admin-classification.md) (the Admin and
its ports have no authentication, which is why nothing here may change a container)

## Context

The Admin was one page, roughly twenty sections long, in one 2,685-line file. Two things were wrong with
it for anyone who was not the person who built it:

- **There was no way to see what was running.** The header said `Backend: ok` and nothing else. Whether
  the classifier was up, whether the storage observer was switched on at all, whether the scanner was
  plugged in — each meant SSH and `docker ps`. A new user could not tell that Kids Tada is *nine
  containers*, three of them optional and each switched on separately.
- **Nothing showed what belonged to what.** Coins, bonuses, GIFs, countdowns and rewards sat between the
  homework module's settings and the scanner's rules with no boundary, although the first group is the
  main module and the others are separate containers that may not even be running.

## Decision

### 1. A status panel at the very top, from one backend endpoint

`GET /modules` (`backend/app/services/modules.py`) returns one status per container of the README's cost
table. The **backend asks the others** over the Docker network — a browser cannot — and reports what they
said. It is read-only: it sends `GET`s and never changes a container.

| State | Meaning | How it is decided |
|---|---|---|
| `up` | switched on and answering | the probe succeeded |
| `down` | switched on and **not** answering | enabled, and the probe failed |
| `off` | not switched on | `COMPOSE_PROFILES` lacks its profile; **never probed** |
| `unknown` | nothing can be asked of it | the container has no network interface |

- **What can be asked.** The backend answers for itself. The two web UIs are asked for their
  `version.json` (proof they are up *and* their version). The homework, classifier and storage modules are
  asked for `/health`. So is the **scanner** since 2026-12-20: a tiny read-only page of its own on port 8007,
  compose network only, saying whether the ScanSnap is on, whether it is scanning, and how the last scan went.
  Before, it had no network interface ([ADR-0030](0030-scan-to-nas-module.md)) and a parent needed SSH and
  `docker ps` to know it was alive.
- **What cannot, and is never shown green.** **Watchtower** and the **OneDrive sync engines** are third-party
  images with no network interface. They are `unknown`, with the reason and the `docker ps` hint. *A light nobody checked
  is worse than a grey one.*
- **Switched on** comes from `COMPOSE_PROFILES`, which the household's `.env` already sets and compose
  passes into the backend. Homework is on when the backend has a provider. Without that variable (local
  development) an unreachable optional module is `off`, since nothing says it was ever meant to run.
- **Running is not the same as working.** A green light hides the failure this project has actually hit:
  the classifier container up, but `DOCUMENTS_PROVIDER_URL` empty in `.env`, so the kiosk shows nothing.
  That is reported as a **warning** on an otherwise `up` card, as are a classifier that cannot see the scans
  folder and a storage observer that cannot see the synced folder.
- **The list cannot drift from compose.** A test checks the registry against `compose.yml` (every
  container present, each profile the one compose gives it, each probed address a container that listens on
  that port), so a container added there cannot be left out of the panel.

The probes run in parallel with a 2-second timeout, so one dead module does not make the panel wait, and a
failing probe is a state, never an error.

### 2. Tabs that mirror the modules

Under the panel: **Principal · Devoirs · Scans · Stockage**.

- **Principal** is the main module, `kids-tada-backend`, and says so in a banner. Everything that is not an
  optional module is in it, in five sub-tabs so that it is clear they are one module: **Pièces** (balances,
  adjustments, the reward icon), **Incitations** (bonuses, rewards, countdown timers), **GIFs**, **Tâches**
  (today's tasks, the Google Tasks list warnings) and **Système** (kiosk behaviour, database schema, debug).
- **Devoirs, Scans, Stockage** are the optional modules. Each opens with a line naming its container(s) and
  their state; if the module is off it says how to switch it on and links the guide, instead of showing an
  empty page. Scans covers two containers (scanner + classifier), Stockage the observer and the sync engines.
- **A dot on each tab** is the worst state among its containers: red if any is down, amber if any warns,
  green if any answers, grey if all are off.
- **Every tab stays mounted and is only hidden**, so polling, and a half-typed form, survive a tab change.
- **The address bar remembers where you are** (`#scans`, `#principal/gifs`), so a refresh, or a link sent to
  the other parent, lands on the same tab.

### 3. The code follows the same boundaries

`App.tsx` is now about 150 lines. Each module has its own folder (`main/`, `homework/`, `scans/`,
`storage/`, `modules/`) and `shared.tsx` holds what every part uses. The split was **mechanical**: a script
sliced the original by line range, and every non-blank line of the original was then checked to be present
in the new files. The only differences are the old `Backend: ok` chip (replaced by the panel) and the calls
that arrange the tabs.

### 4. Starting and stopping modules: not built — commands instead

The panel shows, under every card, the exact `sudo docker compose stop | start | restart | logs` commands
for that container, and for an off module how to switch it on.

Starting and stopping *from the page* is possible but was **deliberately not built**:

- It needs a container with the **Docker socket**, which is root on the NAS. Watchtower already has it,
  but it is not reachable from a browser.
- The Admin has **no authentication** (recorded in ADR-0025 and ADR-0034). A "stop" button would let anyone
  on the LAN — a child on a laptop included — stop the backend.

If it is wanted, the smallest defensible shape is an **opt-in `control` container behind its own profile**,
off by default, that only accepts `start`, `stop` and `restart` of an allow-listed set of container names
(never itself, never Watchtower), with a confirmation in the UI. **It should wait for an authentication
model**; until then the commands above are the honest answer.

## Consequences

**Good**

- A new user sees in one glance what the system is made of, what is switched on, and what is not answering —
  and the classifier-not-wired trap is visible instead of silent.
- The optional modules stop looking like part of the core, and the core stops looking like a pile.
- The next module (or a different school-system provider) is one more folder, one more tab and one more
  registry entry, checked against compose.

**Costs and risks**

- **Not verified on the NAS.** The probes use the containers' internal hostnames, read `COMPOSE_PROFILES`
  from the backend's environment, and expect a `version.json` from both web UIs. All of it is tested against
  a stand-in and against `compose.yml`; none of it has run in the real Docker network.
- **Three of nine rows can never be checked** (scanner, Watchtower, sync engines). A heartbeat file the
  scanner writes into the shared folder, read by the classifier, would let the scanner be checked; it was
  left out because it is a write to the NAS every few seconds for a status light.
- **Coupling.** The backend now knows the other containers' hostnames and ports. The compose test is what
  keeps that honest.
- **Every tab polls even when hidden**, as before; the Admin is one open browser tab, so the extra load is a
  handful of requests a minute.
- **The layout was checked on a desktop width only.** It uses a responsive grid, but it was not looked at
  on a phone.
- **The architecture diagrams** still describe the Admin as one page; they were not redrawn.
