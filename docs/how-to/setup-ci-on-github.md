# How-To: Set Up CI on GitHub

How [`.github/workflows/build-and-publish.yml`](../../.github/workflows/build-and-publish.yml)
builds the `backend`, `screen` and `admin` images and publishes them to GitHub Container
Registry (GHCR), and the one-time repository configuration it needs to actually work.

This is a **private** repository. GHCR packages inherit a repo's visibility by default,
so every image this workflow produces starts out reachable only by the GitHub user who
pushed here (or anyone else explicitly given access to this repo) — nobody else can pull
them until a package's visibility is deliberately changed (see [Package visibility](#3-package-visibility-public-vs-private) below).

## What the workflow does

- **Triggers:** every push to `main` that touches `backend/**`, `frontend/**`,
  `doc-as-code-architecture/**`, `doc-as-code-specifications/**`, `docs/**`, `compose.yml`, or the workflow file
  itself — plus a manual `workflow_dispatch` (Actions tab → the workflow → **Run workflow**
  button, or `gh workflow run build-and-publish.yml`).
- **Builds three images** (a matrix job, one per service), `linux/amd64` only:

  | Service | Build context | Dockerfile |
  |---|---|---|
  | `backend` | `./backend` | `backend/Dockerfile` |
  | `screen` | `./frontend` | `frontend/apps/screen/Dockerfile` |
  | `admin` | `.` (repo root — also bundles `doc-as-code-architecture/`, `doc-as-code-specifications/`, `docs/`) | `frontend/apps/admin/Dockerfile` |

- **Pushes each to** `ghcr.io/rbrackma/kids-tada/<service>`, tagged three
  ways: `:latest`, `:<full commit SHA>` (what [manual rollback](deploy-on-synology-nas.md#8-manual-update-or-rollback)
  in the NAS guide pulls by name), and `:<version>` (e.g. `:1.2.0` — see
  [Versioning](#versioning) below).
- **Authenticates with the built-in `GITHUB_TOKEN`** — a short-lived token GitHub
  generates automatically for every workflow run. No personal access token, no repo
  secret to create; this is why the workflow has no `secrets.*` reference besides
  `secrets.GITHUB_TOKEN`.

## One-time repository setup

### 1. Confirm Actions is enabled

New repos have this on by default, but worth checking once:
**Settings → Actions → General → Actions permissions** — should allow running workflows
(e.g. "Allow all actions and reusable workflows", or a narrower allowlist that at least
covers `actions/checkout`, `docker/setup-buildx-action`, `docker/login-action`,
`docker/build-push-action`, all used here).

### 2. Workflow permissions

The workflow declares what it needs directly in its own YAML:
```yaml
permissions:
  contents: read
  packages: write
```
This is normally sufficient on its own — a workflow can request permissions up to
whatever the repository allows, regardless of the repo's *default*. If the push step
still fails with a `403`/`denied` error, the repo-level ceiling is set too low; raise it
at **Settings → Actions → General → Workflow permissions** → **Read and write
permissions**.

### 3. Package visibility (public vs private)

The first successful run creates three packages, all **private** by default (inherited
from this repo). Decide per package:

- **Keep private (default):** only accounts with access to this repo can `docker pull`
  them, and pulling requires `docker login ghcr.io` with a personal access token
  (`read:packages` scope) even for the account that already has repo access.
- **Make public (recommended for Watchtower):** the NAS's `docker compose pull` needs no
  `docker login` at all, and there's no long-lived credential on the NAS that could
  expire and silently stop Watchtower's auto-updates. Since no secrets are ever baked
  into any of these images (credentials/`.env` are always runtime volume mounts, never
  part of the build — see `.dockerignore`), there's nothing sensitive a public image
  would expose. See [the NAS deploy guide](deploy-on-synology-nas.md#3-pull-and-start-everything)
  for both options.

To change it, **after the first push has actually created the package** (an unpublished
package has no settings page yet): open the package from this repo's **Packages**
sidebar (or `https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2F<service>`,
one per service — this link 404s until the first push completes) → **Package settings**
→ **Change visibility** → **Public**. Repeat for `backend`, `screen`, and `admin`
separately; visibility is per-package, not repo-wide.

## Downloading the images

Each image can be pulled directly, without cloning the repo — useful for inspecting an
image locally, or deploying somewhere other than the NAS guide's `docker compose` flow.
Requires `docker login ghcr.io` first unless the package has been made public (see
[Package visibility](#3-package-visibility-public-vs-private) above).

| Image | Latest | A specific version | Package page |
|---|---|---|---|
| `backend` | `docker pull ghcr.io/rbrackma/kids-tada/backend:latest` | `docker pull ghcr.io/rbrackma/kids-tada/backend:1.0.0` | [Packages → backend](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fbackend) |
| `screen` | `docker pull ghcr.io/rbrackma/kids-tada/screen:latest` | `docker pull ghcr.io/rbrackma/kids-tada/screen:1.0.0` | [Packages → screen](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fscreen) |
| `admin` | `docker pull ghcr.io/rbrackma/kids-tada/admin:latest` | `docker pull ghcr.io/rbrackma/kids-tada/admin:1.0.0` | [Packages → admin](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fadmin) |
| `pronote` | `docker pull ghcr.io/rbrackma/kids-tada/pronote:latest` | `docker pull ghcr.io/rbrackma/kids-tada/pronote:1.0.0` | [Packages → pronote](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fpronote) |

Package page links (and the `:1.0.0` pulls above, which name the very first version)
only resolve once the workflow has actually run at least once — see
[Verifying a run](#verifying-a-run) below. To see every version that's ever been
published for one image, open its package page and check the **Versions** tab, or:
```bash
gh api /orgs/rbrackma/packages/container/kids-tada%2Fbackend/versions 2>/dev/null \
  || gh api /users/rbrackma/packages/container/kids-tada%2Fbackend/versions
```
(personal account vs. org account use different API paths — try both, as above).

## Versioning

There was no version scheme before this — images only ever carried `:latest` and a raw
git SHA. [ADR-0015](../adr/0015-minor-only-version-tagging.md) covers the full reasoning;
the short version:

- **First-ever run:** tags `v1.0.0` (as a git tag) and `:1.0.0` (as a Docker tag, no `v`
  prefix — Docker convention drops it even though the git tag keeps it).
- **Every run after that:** bumps the **minor** number only — `v1.0.0` → `v1.1.0` →
  `v1.2.0` → … The patch digit is always `0`; there's no automatic patch or major bump.
  A major bump (a breaking change) would be a **manual** git tag pushed by a human, not
  something CI infers.
- This happens on **every** trigger of the workflow — a real push to `main`, or a manual
  `workflow_dispatch` rerun — not just "real" feature merges. There's no branch/PR
  process on this repo yet for CI to distinguish those from, so every trigger is treated
  as one release.
- The `version` job in the workflow computes this and pushes the git tag *before* the
  matrix build runs, so if a build then fails, the git tag can end up slightly ahead of
  the last successfully *published* image version — a known, accepted trade-off (see the
  ADR's Consequences section).

To see the current version without digging through tags:
```bash
git describe --tags --abbrev=0   # latest version tag reachable from the current commit
```

## Verifying a run

```bash
gh run list --workflow=build-and-publish.yml
gh run watch          # follow the most recent run live
```
Or the **Actions** tab in the GitHub UI. A green run means all three images were pushed;
click into it to see per-service build logs if one failed.

## Where this feeds into deployment

Once images are published (and public, if you've chosen that), the NAS just pulls them —
see [docs/how-to/deploy-on-synology-nas.md](deploy-on-synology-nas.md), step 3. Watchtower
then picks up every future push to `main` automatically, with no further CI-side action
needed beyond pushing code.
