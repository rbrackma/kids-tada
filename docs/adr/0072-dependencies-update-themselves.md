# ADR-0072: Dependencies Update Themselves, Once the Tests Have Passed

**Date:** 2026-12-23
**Status:** Accepted (runs once the Renovate app is installed and GitHub Actions works again)

**See also:** [Set up CI on GitHub](../how-to/setup-ci-on-github.md#updates-that-merge-themselves) (the one-time
steps) · [ADR-0057](0057-old-tablets-legacy-kiosk-build.md) (old tablets)

## Context

Nobody has time to follow a hundred packages. The Python projects only named minimum versions, so each image build
took whatever was newest that day: an update reached the NAS without a test having seen it. The frontend was locked,
but only moved when somebody thought of it, and was two major versions behind.

## Decision

- **Exact versions** for the direct Python dependencies (`==`). A new version now arrives through a pull request.
- **[Renovate](https://docs.renovatebot.com/)** looks for newer versions of Python and frontend packages, base images
  and GitHub Actions, early on Mondays ([`.github/renovate.json5`](../../.github/renovate.json5)). It is a free GitHub app: no
  cron job, no token, nothing on the NAS.
- **It merges by itself when the tests pass.** Then the images are built and Watchtower brings them to the NAS, as for
  any other change.
- **Its pull requests are always tested,** even with `CI_ON_GITHUB=off`. Renovate treats a skipped check like a passed
  one, so skipping would mean merging blindly. They also build every image, which other pull requests don't.
- **Seven days of patience.** A broken or hijacked version is usually withdrawn by then.
- **Small updates share one pull request.** A major version gets its own.

Not automatic, on purpose:

| What | Why |
|---|---|
| The scanner's image | Only a real scan proves it works: Renovate opens the pull request, a person merges |
| OneDrive's sync engine | It touches the children's files. It stays on the tested version |
| Tailwind 4 | Its CSS doesn't work on old tablets |
| Watchtower | Follows `latest`, as before |

## What the first big update showed

The new frontend build tool passed every check we had, and broke the kiosk on old iPads without a word: it wrote
syntax they can't read. `frontend/scripts/check-old-tablets.mjs` now fails in that case. Automatic merging is only as
good as the tests; what fails without a sound needs a check first.

## Alternatives

- **Dependabot** is built into GitHub, but merging needs a workflow of our own, and what that merges with the built-in
  token doesn't start the image build.
- **Renovate as our own scheduled workflow:** needs a personal token stored as a secret, and costs Actions minutes.
- **A person merges:** what we had. Updates piled up.

## Consequences

- Indirect Python packages (Starlette under FastAPI, for example) still follow the newest compatible version at each
  image build. A lock file would fix that; not worth a second tool yet.
- Each Monday costs Actions minutes: about one round of tests and one image build per pull request.
- To pause it: `"enabled": false` in the configuration, or suspend the app on GitHub.
