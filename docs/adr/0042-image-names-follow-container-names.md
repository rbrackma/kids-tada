# ADR-0042: Image Names Follow Container Names, the Classifier Becomes `kids-tada-scanner-classifier`, and Every Image Is Released

**Date:** 2026-09-21
**Status:** Accepted

**Amends:** [ADR-0035](0035-container-and-volume-naming.md), which deliberately left the GHCR image
names alone, and named the classifier `kids-tada-classify`.

**See also:** [ADR-0015](0015-minor-only-version-tagging.md) (the version tags) ·
[ADR-0029](0029-github-release-per-version.md) (the release these images are listed in) ·
[Upgrading to the renamed images](../how-to/migrate-nas-deployment.md#upgrading-to-the-renamed-images-and-classifier-adr-0042)

## Context

ADR-0035 gave every container a `kids-tada-<role>` name and left the images as they were, on the
grounds that they are published packages with their own settings. In use that half-rename shows: the
same thing is called `kids-tada-kiosk-ui` in `docker ps` and `screen` on GitHub, and a table that
lists both (the README's cost table) has to translate. The GHCR package list of one account is a flat
list, where `backend`, `admin` and `scan` say nothing about whose they are — the collision ADR-0035
was written to avoid, one layer down.

Two smaller things came with it:

- **The classifier is the second half of scanning**, and `kids-tada-classify` reads as a separate
  feature next to `kids-tada-scanner-scansnap`. It should sort with the scanner.
- **The release notes listed the images by their old short names**, from a list kept by hand in the
  workflow next to the build matrix, with nothing making the two agree. (The docs had also fallen
  behind: they still said the workflow builds three images.)

## Decision

**An image is named exactly like the container that runs it:** `ghcr.io/rbrackma/kids-tada/<container>`.

| Container = image | Was |
|---|---|
| `kids-tada-backend` | `backend` |
| `kids-tada-kiosk-ui` | `screen` |
| `kids-tada-admin-ui` | `admin` |
| `kids-tada-school-pronote` | `pronote` |
| `kids-tada-scanner-scansnap` | `scan` |
| `kids-tada-scanner-classifier` | `classify` |
| `kids-tada-storage` | `storage` |

The path keeps the repository as its first segment (`…/kids-tada/kids-tada-backend`). That reads
redundantly, and is deliberate: it is the path every image has been published under so far, and new
package names under it (`classify`, `storage`) have already been created by the workflow's own token
with no setup. A shorter path (`ghcr.io/rbrackma/kids-tada-backend`) may work just as well, but
nothing here could confirm it, and a wrong guess would be found only when a release fails to publish.

**The classifier is `kids-tada-scanner-classifier`** — container, compose service, hostname
(`http://kids-tada-scanner-classifier:8002`, supplied by compose, so a household's `.env` is untouched),
data volume `kids-tada-scanner-classifier-data`, Watchtower entry and image. What stays: the feature
**profile** `classify` (`COMPOSE_PROFILES=scan,classify` is already in households' `.env`), the module's
directory `modules/classify`, its `CLASSIFY_*` settings and its port. Those name the *feature*, and
renaming them would break an existing `.env` for a name nobody types.

**Every image is built, released and checked against the others.** The release notes now list each image
under its real name with what it is needed for, and say which two images are third-party
(`containrrr/watchtower`, `driveone/onedrive`). The build matrix, the release list, `compose.yml` and
the Dockerfiles on disk name the same seven images by construction of a test
(`backend/tests/unit/test_release_images.py`): a service added to one and not the others fails the test
rather than quietly missing from a release. It also asserts the three tags every image gets and that a
release waits for every build.

**The migration script moves the classifier's volume.** `scripts/migrate-container-names.sh` gained
`kids-tada-classify-data → kids-tada-scanner-classifier-data`, and the old container to stop. A
deployment can be at either earlier name; where both old volumes exist the **newer wins**, because the
older is only the rollback copy the first migration left behind and copying it would silently roll
back the household's rules, folder mapping and every scan's state. The script's existing guarantees
hold: it never deletes, never overwrites a volume that has data, verifies by checksum, and is safe to
re-run.

## Consequences

**Good**

- One word per thing across `docker ps`, `docker compose`, the GHCR package list, Watchtower, the
  release notes and the docs. The README's cost table no longer needs an image column to translate.
- A release cannot omit an image, or list one that is not built, without a failing test.

**Costs and risks — read before deploying**

- **The new packages do not exist until CI has run once on `main`.** Merging changes `compose.yml`
  to image names that are not on GHCR yet. **Wait for the workflow to finish (and the release to
  appear) before running `docker compose pull` on the NAS**; before that it fails with
  `manifest unknown`.
- **Watchtower silently stops updating a container that still runs an old image.** A container created
  from `…/kids-tada/backend:latest` keeps tracking that name, which is no longer published, so it looks
  healthy and never updates. It is only recreated on the new name by `docker compose pull && up -d`.
  Until that is run on the NAS, nothing there updates.
- **The old packages stay on GHCR**, unchanged and stale, until someone deletes them. Old releases
  (v1.x) still list them, and pulling an old version by its old name still works — that is the rollback
  for a deployment on old names. Deleting them is irreversible and is left to the household.
- **The new packages start private** (inherited from the private repository), whatever the old ones
  were set to. A household that made the old ones public must do it again, or keep the `docker login`.
- **One-time downtime for the classifier** while its volume is copied and its container recreated.
  Every other container is recreated because its image changed, which is a restart.
- **Not verified end to end.** The compose file, the workflow YAML and the release-notes step were
  checked locally (the release-notes shell was run with `gh` stubbed), and the migration script runs
  against a stand-in `docker`. Neither the CI run that publishes the new packages nor the NAS upgrade
  has happened yet.
- **`kids-tada/kids-tada-backend` repeats itself.** That is the price of the path that is known to
  work; it can be shortened later, package by package, without touching this convention.
