# How-To: Set Up CI on GitHub

How [`.github/workflows/wf-2-build-and-publish.yml`](../../.github/workflows/wf-2-build-and-publish.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-2-build-and-publish.yml)
builds the nine images (one per container, each named exactly like its container —
[ADR-0042](../adr/0042-image-names-follow-container-names.md)) and publishes them to GitHub Container
Registry (GHCR), and the one-time repository configuration it needs to actually work.

This is a **private** repository. GHCR packages inherit a repo's visibility by default,
so every image this workflow produces starts out reachable only by the GitHub user who
pushed here (or anyone else explicitly given access to this repo) — nobody else can pull
them until a package's visibility is deliberately changed (see [Package visibility](#3-package-visibility-public-vs-private) below).

## The workflows

| Workflow | When | What |
|---|---|---|
| [`wf-1-tests.yml`](../../.github/workflows/wf-1-tests.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-1-tests.yml) | every pull request, every push to `main` | Every automated check: `python scripts/check.py <target>`, one job per Python project (ruff + pytest, Python 3.15 like the images) and one for the frontends (tsc + vite build). **No secrets**: every test is hermetic. |
| [`wf-2-build-and-publish.yml`](../../.github/workflows/wf-2-build-and-publish.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-2-build-and-publish.yml) | every push to `main` touching the app | Builds and publishes the images (below). |
| [`wf-3-pages.yml`](../../.github/workflows/wf-3-pages.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-3-pages.yml) | every pull request and push to `main` touching the kiosk | Builds the demo, and publishes it once Pages is on ([Publish the demo](publish-the-demo.md)). |
| [`wf-4-cla.yml`](../../.github/workflows/wf-4-cla.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-4-cla.yml) | every pull request from outside, and each change of its description | Is the [CLA](../../CLA.md)'s box ticked? The box comes from [`pull_request_template.md`](../../.github/pull_request_template.md). Skipped for the maintainer and bots. |

**A draft pull request runs none of them.** They start when it is marked *Ready for review*. How files, jobs and
steps are named: the [`github-actions-standards`](../../.claude/skills/github-actions-standards/SKILL.md) skill.

`wf-1-tests.yml` runs **exactly the command you run locally** ([Test locally](test-locally.md#6-run-the-test-suite)),
so the two can't drift: a new check goes into `scripts/check.py`, never into the workflow. A new
`modules/<name>` with a `pyproject.toml` is picked up automatically (the job list comes from
`scripts/check.py --list`).

### Make the tests required before merging (recommended, one-time)

Repository **Settings → Branches → Add branch ruleset** (or *branch protection rule*) for `main`:
**Require status checks to pass** → add **All tests passed** (the summary job of `wf-1-tests.yml`).
From then on GitHub refuses to merge a pull request whose tests failed, or haven't run yet.

### Updates that merge themselves

[Renovate](https://docs.renovatebot.com/) opens a pull request when a package, a base image or a GitHub Action has a newer
version, and merges it once the tests have passed ([ADR-0072](../adr/0072-dependencies-update-themselves.md)). It runs on its
own; there is no cron job to set up. Once, in this order:

1. **GitHub Actions must work.** On a private repository, check that minutes are left:
   [Billing](https://github.com/settings/billing).
2. **Install the app:** <https://github.com/apps/renovate> → **Install** → **Only select repositories** → `kids-tada`. The free
   plan covers private repositories.
3. **Nothing else.** The configuration is in the repository. An issue called **Dependency Dashboard** lists what is waiting;
   ticking a box there starts an update without waiting for Monday.

Renovate's pull requests are tested even with `CI_ON_GITHUB=off`. If a test fails, the pull request stays open and nothing
changes on the NAS.

## What the build workflow does

- **Triggers:** every push to `main` that touches `backend/**`, `modules/**`, `frontend/**`,
  `doc-as-code-architecture/**`, `doc-as-code-specifications/**`, `doc-as-code-database/**`, `docs/**`, `compose.yml`, or the workflow file
  itself — plus a manual `workflow_dispatch` (Actions tab → the workflow → **Run workflow**
  button, or `gh workflow run wf-2-build-and-publish.yml`).
- **Builds nine images** (a matrix job, one per container), `linux/amd64` only. The image is named
  exactly like the container that runs it:

  | Image = container | Build context | Dockerfile |
  |---|---|---|
  | `kids-tada-backend` | `./backend` | `backend/Dockerfile` |
  | `kids-tada-kiosk-ui` | `.` (repo root — also bundles the three `doc-as-code-*/` pages) | `frontend/apps/screen/Dockerfile` |
  | `kids-tada-admin-ui` | `.` (repo root — also bundles `doc-as-code-architecture/`, `doc-as-code-specifications/`, `doc-as-code-database/`, `docs/`) | `frontend/apps/admin/Dockerfile` |
  | `kids-tada-school-pronote` | `./modules/pronote` | `modules/pronote/Dockerfile` |
  | `kids-tada-scanner-scansnap` | `./modules/scan` | `modules/scan/Dockerfile` |
  | `kids-tada-scanner-classifier` | `./modules/classify` | `modules/classify/Dockerfile` |
  | `kids-tada-storage` | `./modules/storage` | `modules/storage/Dockerfile` |
  | `kids-tada-familylink` | `./modules/familylink` | `modules/familylink/Dockerfile` |
  | `kids-tada-steam` | `./modules/steam` | `modules/steam/Dockerfile` |

  `containrrr/watchtower` and `driveone/onedrive` are third-party images and are not built here.

- **Pushes each to** `ghcr.io/rbrackma/kids-tada/<container name>`, tagged three
  ways: `:latest`, `:<full commit SHA>` (what [manual rollback](deploy-on-synology-nas.md#8-manual-update-or-rollback)
  in the NAS guide pulls by name), and `:<version>` (e.g. `:1.2.0` — see
  [Versioning](#versioning) below).
- **Creates a GitHub Release** for that version's tag, once every image above has
  published successfully — see [Releases](#releases) below.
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

The first successful run creates four packages, all **private** by default (inherited
from this repo). Decide per package:

- **Keep private (default):** only accounts with access to this repo can `docker pull`
  them, and pulling requires `docker login ghcr.io` with a personal access token
  (`read:packages` scope) even for the account that already has repo access.

  > ⚠️ **It must be a token *(classic)*, and it cannot be scoped to this repo.** Two
  > limitations that come as a surprise, both from GitHub rather than from anything
  > here:
  >
  > 1. **Fine-grained tokens do not work with GHCR at all.** GitHub's
  >    [Container registry docs](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
  >    state plainly: *"GitHub Packages only supports authentication using a personal
  >    access token (classic)."* There is no permission you can add to a fine-grained
  >    token to make `docker login ghcr.io` succeed — it is the wrong token type. (A
  >    fine-grained token is still the right choice for `git pull` of the repo itself,
  >    which is a separate token — see
  >    [step 1a of the NAS guide](deploy-on-synology-nas.md#1a-github-access-for-a-private-repository).)
  > 2. **`read:packages` is account-wide.** Classic scopes cannot be limited to one
  >    repository or one package, so a token created "just for kids-tada" in fact
  >    grants read access to *every* package the account owns. Naming it narrowly does
  >    not narrow it.
  >
  > If least privilege matters to you, the way to get it here is to make these packages
  > public rather than to tighten the token — then the NAS needs no credential at all.
- **Make public (recommended for Watchtower):** the NAS's `docker compose pull` needs no
  `docker login` at all, and there's no long-lived credential on the NAS that could
  expire and silently stop Watchtower's auto-updates. Since no secrets are ever baked
  into any of these images (credentials/`.env` are always runtime volume mounts, never
  part of the build — see `.dockerignore`), there's nothing sensitive a public image
  would expose. See [the NAS deploy guide](deploy-on-synology-nas.md#3-pull-and-start-everything)
  for both options.

To change it, **after the first push has actually created the package** (an unpublished
package has no settings page yet): open the package from this repo's **Packages**
sidebar (or `https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2F<container name>`,
one per container — this link 404s until the first push completes) → **Package settings**
→ **Change visibility** → **Public**. Repeat for each of the nine images separately; visibility is per-package, not repo-wide.

## Downloading the images

Each image can be pulled directly, without cloning the repo — useful for inspecting an
image locally, or deploying somewhere other than the NAS guide's `docker compose` flow.
Requires `docker login ghcr.io` first unless the package has been made public (see
[Package visibility](#3-package-visibility-public-vs-private) above).

| Image (= container) | Latest | A specific version | Package page |
|---|---|---|---|
| `kids-tada-backend` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-backend:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-backend:1.0.0` | [Packages → kids-tada-backend](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-backend) |
| `kids-tada-kiosk-ui` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-kiosk-ui:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-kiosk-ui:1.0.0` | [Packages → kids-tada-kiosk-ui](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-kiosk-ui) |
| `kids-tada-admin-ui` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-admin-ui:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-admin-ui:1.0.0` | [Packages → kids-tada-admin-ui](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-admin-ui) |
| `kids-tada-school-pronote` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-school-pronote:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-school-pronote:1.0.0` | [Packages → kids-tada-school-pronote](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-school-pronote) |
| `kids-tada-scanner-scansnap` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-scansnap:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-scansnap:1.0.0` | [Packages → kids-tada-scanner-scansnap](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-scanner-scansnap) |
| `kids-tada-scanner-classifier` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-classifier:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-classifier:1.0.0` | [Packages → kids-tada-scanner-classifier](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-scanner-classifier) |
| `kids-tada-storage` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-storage:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-storage:1.0.0` | [Packages → kids-tada-storage](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-storage) |
| `kids-tada-familylink` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-familylink:latest` | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-familylink:1.0.0` | [Packages → kids-tada-familylink](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-familylink) |

Package page links (and the `:1.0.0` pulls above, which name the very first version)
only resolve once the workflow has actually run at least once — see
[Verifying a run](#verifying-a-run) below. To see every version that's ever been
published for one image, open its package page and check the **Versions** tab, or:
```bash
gh api /orgs/rbrackma/packages/container/kids-tada%2Fkids-tada-backend/versions 2>/dev/null \
  || gh api /users/rbrackma/packages/container/kids-tada%2Fkids-tada-backend/versions
```
(personal account vs. org account use different API paths — try both, as above).

## Releases

Every successful run also creates a [GitHub Release](https://github.com/rbrackma/kids-tada/releases)
for that version's tag — one page with both the changelog and where to actually get the
images, rather than the two living in unrelated places. Its body has two parts:

- **Container images** — a table of `docker pull` commands and package-page links, one
  row per image (named like its container, with what it is needed for), all pointing at this exact
  version. The list is checked against the build matrix, `compose.yml` and the Dockerfiles by
  `backend/tests/unit/test_release_images.py`, so an image cannot be built but left out of a release.
- **What changed** — GitHub's own auto-generated notes (`gh release create --generate-notes`):
  every PR merged since the previous release, grouped and linked, plus a full-diff link.
  Since every trigger of this workflow bumps the version (see below), this is effectively
  the changelog between consecutive versions, not just "since the last handwritten release".

The `wf-2-job-3-release` job runs **after** every image in the matrix has published — a failed build
means no Release appears at all that run, rather than one whose linked images don't exist
yet. Pushing a git tag alone (what happened before this) does not create a Release; GitHub
only shows an auto-generated tag page with source-code archives as its "assets", which is
what led to this addition — see [ADR-0029](../adr/0029-github-release-per-version.md).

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
  `workflow_dispatch` rerun — not just "real" feature merges. Every trigger gets its own
  version, and (as of [ADR-0029](../adr/0029-github-release-per-version.md)) its own
  GitHub Release.
- The `version` job in the workflow computes this and pushes the git tag *before* the
  matrix build runs, so if a build then fails, the git tag can end up slightly ahead of
  the last successfully *published* image version — a known, accepted trade-off (see the
  ADR's Consequences section). The Release is the more reliable signal of the two: it is
  only created once every image has actually published (see [Releases](#releases) above),
  so a tag with no matching Release means exactly that failure mode.

To see the current version without digging through tags:
```bash
git describe --tags --abbrev=0   # latest version tag reachable from the current commit
```

## Verifying a run

```bash
gh run list --workflow=wf-2-build-and-publish.yml
gh run watch          # follow the most recent run live
```
Or the **Actions** tab in the GitHub UI. A green run means all nine images were pushed;
click into it to see per-service build logs if one failed.

## Where this feeds into deployment

Once images are published (and public, if you've chosen that), the NAS just pulls them —
see [docs/how-to/deploy-on-synology-nas.md](deploy-on-synology-nas.md), step 3. Watchtower
then picks up every future push to `main` automatically, with no further CI-side action
needed beyond pushing code.
