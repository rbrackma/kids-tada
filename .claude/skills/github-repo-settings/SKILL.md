---
name: github-repo-settings
description: Use whenever you change how this GitHub repository is configured — through the GitHub API (`gh api -X POST/PATCH/PUT/DELETE repos/rbrackma/kids-tada/...`), `gh repo edit`, `gh variable set/delete`, `gh secret set/delete`, a package's visibility, Pages, rulesets, webhooks, or a Settings page in the browser — or when the user says they changed one. Keeps README.md's "How this GitHub repository is configured" table in step with GitHub, in the same pull request.
---

# GitHub repository settings live in the README

README.md has a section, **"How this GitHub repository is configured"**: one table row per
setting that lives on GitHub rather than in the code (repository settings, Actions variables and
secrets, packages, Pages, rules). It is the only place a person can see them without clicking
through every Settings page, so it must never drift from GitHub.

## Every time you change a setting on GitHub

1. Make the change (API, `gh`, or ask the user to do it on the Settings page).
2. **Read it back from GitHub** — never write the table from what you meant to set:

   ```bash
   R=repos/rbrackma/kids-tada
   gh api $R -q '{visibility, delete_branch_on_merge, allow_squash_merge, allow_merge_commit, allow_rebase_merge, allow_auto_merge, allow_update_branch, has_issues, has_projects, has_wiki, has_discussions}'
   gh api $R/actions/variables -q '.variables[] | "\(.name)=\(.value)"'
   gh api $R/actions/secrets -q '.secrets[].name'          # names only, never values
   gh api $R/actions/permissions; gh api $R/actions/permissions/workflow
   gh api $R/rulesets; gh api $R/pages                     # 403 / 404 = not available / off
   ```

3. Update that setting's row in README.md — **Current value**, the direct Settings link
   (for example `https://github.com/rbrackma/kids-tada/settings/variables/actions`), and what it
   means in a sentence or two. A new setting gets a new row. Update the "Read from GitHub's API
   on …" date.
4. Ship the README change in a pull request (the repository is never changed in place on `main`).
   If the setting was changed in the middle of other work, put the row in that work's PR.
5. Tell the user which setting changed, from what to what, and that the README says so.

## What never goes in the table

- **Secret values** — names only. The same goes for tokens, cookies, passwords.
- **Personal details** — names, e-mail addresses, home-network addresses (the Website row says
  "the household's own page on the home network", not the IP). See the repo rule: personal info
  lives in `.env` only.

## Reading a setting someone else changed

When the user says "I changed X on GitHub", or a workflow behaves unexpectedly (a skipped job,
a 403), run the read-back commands above, compare with the table, and fix whichever row is out of
date — even when you changed nothing yourself.
