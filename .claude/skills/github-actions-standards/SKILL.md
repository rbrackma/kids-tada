---
name: github-actions-standards
description: Use whenever you add, rename or change a GitHub Actions workflow in this repository (.github/workflows/**) — a trigger, a job, a step, a `run:` script. Covers the wf-<number> names of files, jobs and steps, no runs for draft pull requests, `set -euxo pipefail`, steps that print their own name, and URLs that are never hardcoded.
---

# GitHub Actions standards

## The workflows

| # | File | Purpose |
|---|---|---|
| 1 | `wf-1-tests.yml` | Every automated check (`scripts/check.py`) |
| 2 | `wf-2-build-and-publish.yml` | Builds and publishes the images, makes the release |
| 3 | `wf-3-pages.yml` | Builds the demo, publishes it once Pages is on |
| 4 | `wf-4-cla.yml` | The Contributor Licence Agreement |

A new workflow takes the next free number and gets its row here.

## Names

| What | Pattern | Example |
|---|---|---|
| File | `wf-<number>-<descriptive-name>.yml` | `wf-5-nightly-check.yml` |
| `name:` | the filename without `.yml` | `wf-5-nightly-check` |
| Job id | `wf-<number>-job-<number>-<descriptive-name>` | `wf-1-job-1-build` |
| Step `name:` and `id:`, the same | `wf-<number>-step-<number>-<descriptive-name>` | `wf-1-step-1-checkout` |

- Lowercase letters, digits and hyphens only: no spaces, no em-dashes.
- A matrix job adds its value in `name:`, so its runs can be told apart:
  `wf-1-job-2-python (${{ matrix.target }})`. No other job has a `name:`, except « All tests
  passed », the one name to require before merging: it must never change.
- Renaming a workflow breaks what names it: its own `paths:`, `backend/tests/unit/test_release_images.py`,
  and the docs (`git grep <old filename>`).
- Steps are numbered through the whole file, not from 1 again in each job, so a name in a log
  points to one step.
- `workflow_run:` names the other workflow by its exact `name:` value.
- An output is read as `${{ steps.wf-1-step-2-version.outputs.version }}`.

## Draft pull requests run nothing

Every job of a workflow triggered by `pull_request` or `pull_request_target` carries the guard,
also jobs that `needs:` another and jobs with `always()`:

```yaml
if: github.event.pull_request.draft != true
```

It is also true for a push or a manual run, which have no pull request. Join it to an existing
condition with `&&`, with the old condition in parentheses.

**Name the trigger's types too.** By default a pull request that leaves draft starts nothing, so
it would never be tested:

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
```

## Scripts

Every `run:` starts with these two lines, in this order:

```yaml
- name: wf-1-step-2-build
  id: wf-1-step-2-build
  run: |
    set -euxo pipefail
    echo "Executing step wf-1-step-2-build in WF ${GITHUB_WORKFLOW}"
```

- **`set -euxo pipefail`**: stop on an error, on an unset variable and on a failure inside a pipe,
  and print each command.
- **The step's own name**, written out, because GitHub's page doesn't let you copy a step's title.
  In `actions/github-script`: ``core.info(`Executing step wf-1-step-3-comment in WF ${context.workflow}`)``.
  Steps with only `uses:` have no script and need neither line.
- **A secret in the script:** `-x` prints it. GitHub masks the secret itself, not something made
  from it (encoded, cut, joined). Put `set +x` before such a line.
- **Adding `pipefail` to an old script:** check its pipes. `… | head -n1` can now fail when the
  first command is cut off (`sed -n 1p` reads it all), and `grep` without a match stops the step.
- **Text someone else wrote** (a title, a branch name, a comment) reaches the script through
  `env:`, never as `${{ … }}` inside it, where it would run as code.

## Never hardcode the repository or its site

```bash
OWNER="${GITHUB_REPOSITORY%%/*}"
REPO_NAME="${GITHUB_REPOSITORY##*/}"
```

- The site's address after a deployment: the `page_url` output of `actions/deploy-pages`, as in `wf-3-pages.yml`.
- Anywhere else, the repository variable `PAGES_BASE_URL` if set, or else the default address. It
  isn't set today; setting it means a row in the README (skill `github-repo-settings`). It is not
  `PAGES_BASE`, which is only the path the demo is built for.

  ```bash
  PAGES_BASE_URL="${PAGES_BASE_URL:-https://${OWNER}.github.io/${REPO_NAME}}"   # env: PAGES_BASE_URL: ${{ vars.PAGES_BASE_URL }}
  PAGES_BASE_URL="${PAGES_BASE_URL%/}"
  ```

- Not `gh api repos/…/pages`: the token of a `pull_request` run gets a 403.

## Before you open the pull request

- [ ] Every job of a pull request workflow has the draft guard, and the types include `ready_for_review`.
- [ ] Every `run:` starts with the two lines, with that step's own name.
- [ ] `docs/how-to/setup-ci-on-github.md` lists the workflow, linked as the skill
      `workflow-reference-links` says.
- [ ] Never say a workflow ran or passed without having read its run.
