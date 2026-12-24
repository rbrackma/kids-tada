# ADR-0015: Minor-Only Version Tagging

**Date:** 2026-09-06
**Status:** Accepted

## Context

Images published to GHCR by
[`.github/workflows/wf-2-build-and-publish.yml`](../../.github/workflows/wf-2-build-and-publish.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-2-build-and-publish.yml)
were only ever tagged `:latest` and `:<git-sha>` (see [setup-ci-on-github.md](../how-to/setup-ci-on-github.md)) —
there was no human-readable version number anywhere: not on the images, not as a git tag,
nothing in a changelog. `:latest` always means "whatever's newest," and a 40-character
SHA tells a person nothing about how far along the project is or lets them casually
compare "what changed between this deploy and the last one." The project also has no
release/PR process yet — every change lands on `main` directly — so a version needs a
trigger that already exists (a push to `main`) rather than something tied to a PR-merge
event that doesn't happen here today.

## Decision

Every time the publish workflow runs (`push` to `main` matching its path filters, or a
manual `workflow_dispatch`), a new job (`version`) computes and pushes a git tag before
the images build:

- **No `vX.Y.Z` tag exists yet** → `v1.0.0`.
- **Otherwise** → bump the **minor** version only: `v1.0.0` → `v1.1.0` → `v1.2.0` … The
  patch component is always `0`; the major component only ever changes by hand (deleting
  or force-moving a tag manually if a genuine breaking change ever warrants a major bump —
  not automated).

This is deliberately **not** full semver-with-meaning — there's no way for the CI script
to know whether a given push is a "real" feature vs. a fix vs. a docs tweak, so it doesn't
try to guess via commit-message parsing (`feat:`/`fix:` conventions, etc.). It's a simple
incrementing counter that happens to look like a version number, giving every deploy a
short, ordered, human-referenceable name.

The computed version becomes a **third** Docker tag alongside the existing two (e.g.
`ghcr.io/rbrackma/kids-tada/backend:1.1.0` (since [ADR-0042](0042-image-names-follow-container-names.md): `…/kids-tada-backend:1.1.0`), no `v` prefix — Docker tags
conventionally drop it even though the git tag keeps it) — see
[setup-ci-on-github.md](../how-to/setup-ci-on-github.md) for the full tag reference.

Tagging runs as its own job, ahead of and independent from the image builds
(`build-and-push` declares `needs: version` purely to consume its output) — sorting tags
with `git tag --sort=-v:refname` (correct numeric ordering, e.g. `v1.10.0` sorts after
`v1.9.0`, not before it lexically) and pushing with `contents: write` (bumped from
`contents: read`, the only permission change this ADR requires).

## Consequences

- Every image now has one clear, ordered, human-friendly reference beyond `:latest`/`:sha`
  — `docker pull .../backend:1.4.0` is meaningful in a way a SHA isn't.
- **Known limitation, accepted as a trade-off:** the tag is pushed *before* the matching
  build-and-push job's outcome is known. If a build then fails, a version tag can exist
  with no successfully-published image behind it for that exact version. This is
  considered acceptable — a rare failure case, and the *next* successful run just
  produces the next minor version as normal; nothing is silently wrong or mismatched, the
  gap is just visible in the tag history.
- A manual `workflow_dispatch` rerun **also** bumps the version, even with no new commit
  — kept simple on purpose rather than adding logic to distinguish "a real change landed"
  from "someone re-ran the workflow." In practice this project has no branch/PR workflow
  yet, so every trigger already corresponds to real, intentional work.
- No breaking-change signal exists in the numbering — a major-version bump, if ever
  needed, is a manual git tag pushed by a human, not something CI infers on its own.
