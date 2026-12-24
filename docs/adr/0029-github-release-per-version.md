# ADR-0029: A GitHub Release Per Version — Changelog and Images on One Page

**Date:** 2026-09-15
**Status:** Accepted

**See also:** [ADR-0015](0015-minor-only-version-tagging.md) (the version number this
release is *for*) · [Set up CI on GitHub](../how-to/setup-ci-on-github.md#releases)
(configuration reference)

## Context

[ADR-0015](0015-minor-only-version-tagging.md) gave every published image a version
number (`vX.Y.0`, minor-only) by pushing a git tag. That is all it ever did — no GitHub
Release object was created. Visiting `/releases/tag/vX.Y.0` still shows *something*,
because GitHub renders an automatic page for any pushed tag even without a Release behind
it, but its only "assets" are the source-code archives GitHub attaches to every tag. There
is no changelog there, and no pointer to the images that version actually published —
those live under the repo's **Packages** tab, a completely separate GitHub feature with no
link back to the tag. A person looking at a version had to know to check two unrelated
places, and one of them (the tag page) offered nothing useful once they got there.

Two things changed since ADR-0015 was written that make fixing this easy: the project now
merges through pull requests rather than committing straight to `main` (ADR-0015 explicitly
called out having "no release/PR process yet" as a reason not to attempt a real changelog),
and GitHub's own release-notes generation (`gh release create --generate-notes`) builds a
changelog from exactly that — PRs merged since the previous release. That was never
available before; it is now, for free.

## Decision

A new release job (`wf-2-job-3-release`) in `.github/workflows/wf-2-build-and-publish.yml`, after every image in the
`build-and-push` matrix has published, creates a GitHub Release for the tag `version`
already pushed:

```bash
gh release create "v${VERSION}" --verify-tag --title "v${VERSION}" \
  --notes "$(cat release-notes.md)" --generate-notes
```

- **`--generate-notes`** produces the changelog half: every PR merged since the previous
  release, grouped and linked, plus a full-diff link — no custom scripting, no commit-message
  convention to maintain.
- **`--notes`** *prepends* a hand-built "Container images" table — one row per service, a
  `docker pull ghcr.io/.../<container name>:<version>` command (images carry their container's name since [ADR-0042](0042-image-names-follow-container-names.md)) and a link to that package's page —
  ahead of the generated changelog. This is the piece `--generate-notes` alone could never
  produce, since GHCR packages and GitHub Releases are unrelated features with no automatic
  cross-linking.
- **`--verify-tag`** refuses to run if the expected tag is somehow missing, rather than
  silently creating a fresh one from `main`'s current HEAD (which `gh release create` does
  by default when no matching tag exists) — a mismatch here should fail loudly, not produce
  a Release for the wrong commit.
- **Runs last, gated on every matrix leg succeeding** (`needs: [version, build-and-push]`).
  This is the actual point, more than the changelog itself: a Release's mere existence
  becomes a reliable signal that every image for that version is actually available. The
  git tag alone was never that signal — ADR-0015 already accepts that a tag can exist with
  a failed build behind it — but now there is a place to look that only appears once
  publishing genuinely succeeded.

## Consequences

- One page — `/releases/tag/vX.Y.0` — now answers both "what changed" and "where do I get
  it" for any version, instead of a bare tag page with nothing useful and a separate,
  unlinked Packages tab.
- No new third-party Action and no new secret: `gh` is preinstalled on GitHub-hosted
  runners and authenticates with the same `secrets.GITHUB_TOKEN` every other step already
  uses; `contents: write` (already granted, for pushing the tag) is also what the Releases
  API needs.
- The changelog quality now depends on PR hygiene (titles, and GitHub's own categorization)
  rather than anything this project controls directly — a side effect of relying on
  `--generate-notes` instead of writing a custom summarizer. Considered a reasonable trade:
  free, decent output beats a bespoke script this project would have to maintain.
- A manual `workflow_dispatch` rerun with no new commits still produces a version, an image
  set, and now a Release — unchanged from ADR-0015's existing behavior, just one more
  artifact per no-op rerun. Not worth special-casing, for the same reason ADR-0015 didn't.
- Does not retroactively create Releases for versions published before this change; the
  existing tag pages for those stay exactly as they were.
