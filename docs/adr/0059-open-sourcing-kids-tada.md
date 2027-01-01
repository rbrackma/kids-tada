# ADR-0059: Open-Sourcing Kids-TaDa — a Fresh Public Repository, a Clean History, and kidstada.fr

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20). The steps below are a checklist. **Done on 2026-12-24:** A, B, D, and C without the
container images. The repository is public, with the demo at <https://kidstada.fr>.
Pull request numbers up to #210 belong to `kids-tada-private`.
**Amended on 2026-12-25:** contributors accept the CLA by ticking a box in the pull request, which a small check of our own reads.
The ready-made bot never started: GitHub blocks its trigger (`pull_request_target`) on public repositories, and its authors
archived it. The branch `cla-signatures`, where nobody had signed, was deleted.
**Done on 2027-01-01:** the container images (step C, 5 to 7). The old packages were deleted instead of handed over, because making
them public would have shown every old version. The first build here, v1.139.0, made them anew, public from the start.

**See also:**
- **Licence and contributions:** `LICENSE` (AGPL-3.0), `CLA.md`, `.github/workflows/wf-4-cla.yml`, `CONTRIBUTING.md` (PR #112).
- **Earlier plans to open-source:** [ADR-0050](0050-help-and-assistance-on-the-kiosk.md) and [ADR-0056](0056-first-run-onboarding.md) (the GitHub tile that answers 404 until then).
- **The kiosk demo** on GitHub Pages: ADR-0058.
- **Image names:** [ADR-0042](0042-image-names-follow-container-names.md). **Version tags and releases:** [ADR-0015](0015-minor-only-version-tagging.md) and [ADR-0029](0029-github-release-per-version.md).

## Context

Kids-TaDa has been a private repository, `rbrackma/kids-tada`, since the start. The household
wants it public: anyone can use it, fork it and send ideas back (see `CONTRIBUTING.md`). It
also wants a live demo of the kiosk at its own domain, **kidstada.fr**. The domain is reserved,
and its DNS is being set up.

A scan of the whole history before going public (2026-12-20) found:

| Finding | Where | Status |
|---|---|---|
| The children's real first names | Today's files (tests, docs, samples, about 650 times) and 25 past commits | Today's files: fixed in PR #114 (made-up names Lina and Hugo). **Past commits and the diffs of the 113 PRs: still there** |
| The school's Pronote ID | One doc, `enable-homework.md` | Today's file: fixed in PR #114. Past commits: still there |
| The maintainer's personal Gmail address | Author of 327 commits | Still there |
| Secrets (tokens, client secrets, cookies, keys, passwords) | — | **None.** `.env.example` holds placeholders only. The `AIza…` key in the Family Link code is Google's public key from its own Family Link web page |
| Account identifiers (ÉduConnect username, Steam ID, Family Link person and device IDs) | — | None |
| Screenshots (`docs/how-to/assets/steam/`) | — | Account names, email and QR codes are blacked out |
| Third-party pictures: 13 Giphy GIFs in `frontend/apps/screen/public/gifs/` and the super-hero pictures | Today's files | **To check:** the AGPL can't cover pictures the project has no rights to |

Making the private repository public would publish every past commit, so it can't simply be
flipped to public. GitHub also keeps the diffs of past pull requests visible even after a
history rewrite. So rewriting this repository's history isn't enough either.

## Decision

1. **The public project is a new repository** with a rewritten history:
   - The real names and the school ID are replaced in every past commit.
   - The maintainer's email is replaced by the GitHub no-reply address.
   - It takes the name `rbrackma/kids-tada`. The current repository is first renamed
     `rbrackma/kids-tada-private` and stays private, with its 113 PRs, as the archive.
2. **Container image names don't change** (`ghcr.io/rbrackma/kids-tada/…`). The NAS and
   Watchtower keep pulling the same names. The new repository is given write access to the
   existing packages, which are then made public.
3. **kidstada.fr is the project's home**:
   - It's the GitHub Pages custom domain of the new repository and serves the kiosk demo
     (ADR-0058).
   - `rbrackma.github.io/kids-tada/` redirects to it. A repository's Pages site has one
     address.
   - The household's other site on GitHub Pages isn't affected. Each
     repository has its own Pages domain, and there is no `rbrackma.github.io` user site.
4. **Every "where is the project" link** points to `https://kidstada.fr` (demo and overview) or
   `https://github.com/rbrackma/kids-tada` (code, issues, contributing). See step F.

## The steps

**Looked at again on 2026-12-24** (every line of every commit, against `.env` and the usual shapes of keys and tokens):

- Today's files are clean. The history still holds the names (about 25 commits) and the school's ID (2 commits). No secret, except Google's
  public key named above.
- The 13 Giphy GIFs are gone from today's files, not from the history: step B removes them there too.
- A child added in Admin isn't in `.env`, so no scan knows that name. The household looks for it once by hand (step A).
- The NAS now builds from source, so step D ends with `scripts/build-from-source.sh`.
- The three super-hero pictures belonged to others: a stock photo with its watermark, a well-known elephant from children's stories, and a boy
  who looks like a comic-book hero. Three pictures drawn for Kids-TaDa replace them, also in the screenshots. Step B removes the old ones from the
  history.
- `kidstada.fr` still leads to the registrar's server.

Run them in this order. Steps B and C happen on the maintainer's PC. The household's `.env`
never leaves it.

### A. Before the switch

- [x] Merge PR #114 (made-up names in today's files).
- [x] Merge the kiosk demo PR (ADR-0058, PR #116). The demo uses made-up children only.
- [x] **Pictures** (2026-12-24):
  - The 13 bundled Giphy GIFs: done, the backend fetches GIFs at runtime.
  - The super-hero pictures: done, drawn for this project as SVG files, so the AGPL covers them.
- [x] **GitHub email settings** (github.com → Settings → Emails):
  - Tick **Keep my email addresses private** and **Block command line pushes that expose
    my email**.
  - Set the PC's git email to the no-reply address:
    `git config --global user.email "6652644+rbrackma@users.noreply.github.com"`
- [x] Look for the names no scan knows (a child added in Admin, the family's name): `git log --all --oneline -i -G "<name>"` must
      list nothing, or only commits that step B cleans. A name that is found gets its lines in `replacements.txt` too.
- [x] Run the personal-data scan again on `main`: the household's `.env` values and the secret
      patterns, as in the scan of 2026-12-20. Nothing may be left.

### B. Rewrite a copy of the history (done 2026-12-24)

Use [`git filter-repo`](https://github.com/newren/git-filter-repo) (`pip install git-filter-repo`)
on a fresh bare clone, never on the working copy. A bare clone leaves out the read-only copies of the pull requests that
`--mirror` would bring:

```bash
git clone --bare https://github.com/rbrackma/kids-tada.git kids-tada-public.git
cd kids-tada-public.git
git update-ref -d refs/heads/cla-signatures   # starts fresh
```

1. **`../replacements.txt`.** Write it outside any repository and never commit it. It has one
   line per form of each real value: `literal==>replacement`.
   - Each name needs three lines: `RealName==>Lina`, `realname==>lina`, `REALNAME==>LINA`.
     The same for child 2 with `Hugo`.
   - The school's Pronote ID: `<school-id>==>0000000a`.
   - Generate the file from `.env` (`CHILD_1_NAME`, `CHILD_2_NAME`, the first label of
     `PRONOTE_CHILD_1_URL`) so the values are never typed.
   - Personal details found by reading get a line too. A made-up name that sorts like the real one keeps the imports in order.
2. **`../mailmap`**, also outside the repository:
   `rbrackma <6652644+rbrackma@users.noreply.github.com> <the-old-gmail-address>`
3. Rewrite:
   ```bash
   git filter-repo --replace-text ../replacements.txt --replace-message ../replacements.txt --mailmap ../mailmap \
     --strip-blobs-with-ids ../old-pictures.txt
   ```
   - `--replace-message` also cleans commit messages.
   - `../old-pictures.txt` lists every picture in the history that today's `main` no longer has, one id per line: the Giphy GIFs, the
     borrowed super-heroes and the screenshots that showed them (31 in all).
4. **Verify the rewrite.** Rerun the scan on every object of the copy: files, file names and messages. It must find
   none of the replaced values and no Gmail address, and `git log --format='%ae' | sort -u` must
   list only no-reply addresses. Then build it once: `python scripts/check.py` on a checkout
   of the rewritten `main`.

Commit IDs and the `v1.x.0` tags are rewritten too. The version numbers stay. Only the
commits they point to get new IDs.

### C. Switch the repositories

Steps 1 to 4 were done on 2026-12-24. The repository was private at first, so that the household could look through it. After a last scan of
everything GitHub held, it was made public. Left: the packages, the first build and the first release (steps 5 to 7); *wf-2-build-and-publish* is
switched off until then. The required checks on `main` and the website wait too.

1. **Rename** the current repository on GitHub (Settings → General → Repository name):
   `kids-tada` → **`kids-tada-private`**. It stays private.
2. **Create** a new, empty, private repository `rbrackma/kids-tada`, with no README and no
   licence, since both come with the push.
3. **Push** the rewritten mirror:
   ```bash
   git push https://github.com/rbrackma/kids-tada.git --mirror
   ```
4. **Make it public** (Settings → General → Danger Zone), on the household's word only. Then its settings:
   - **About:**
     - Website `https://kidstada.fr`.
     - Description: "A wall-mounted task board that makes children autonomous".
     - Topics: `kiosk`, `family`, `chores`, `google-tasks`, `pronote`, `self-hosted`.
   - **Branch protection on `main`:** pull requests required, with the **All tests passed** and
     **wf-4-job-1-cla** checks required.
   - **Actions:**
     - Switch them on (Settings → Actions → General), after step 5's **Write** access.
     - Workflow permissions "Read and write" (the version tag job needs it, see ADR-0015).
     - Fork pull requests need approval.
   - **Variables** (Settings → Secrets and variables → Actions → Variables):
     `PAGES_DEMO=true`, `PAGES_BASE=/`. Leave out `CI_ON_GITHUB=off`: GitHub's standard machines are free for a public repository.
   - **Security** (free for public repositories): secret scanning, push protection, private
     vulnerability reporting, Dependabot alerts.
   - **Features:** Issues on. Discussions optional.
5. **Container packages** (github.com/rbrackma?tab=packages):
   - For each `kids-tada/…` package, open Package settings → **Manage Actions access**, add
     `rbrackma/kids-tada` with **Write**, and remove `kids-tada-private` once the first build
     succeeds.
   - Then set **Change visibility → Public**, so anyone can `docker compose pull` without
     signing in.
6. **First build:** run *wf-2-build-and-publish* once by hand (`workflow_dispatch`). Check
   that the images and the next version tag appear.
7. **Releases:** the old GitHub releases (ADR-0029) stay in `kids-tada-private`. The new
   repository starts its releases with its next version.

### D. The household's own deployment (the NAS)

The NAS clone points at `rbrackma/kids-tada`, which now has a different history, so a
`git pull` refuses it. Once, on the NAS:

```bash
cd /volume1/docker/kids-tada        # the deployment folder
git fetch origin
git reset --hard origin/main        # .env and secrets/ are git-ignored: untouched
sudo sh scripts/build-from-source.sh
```

The clone on the maintainer's PC needs the same `fetch` and `reset`, or a fresh clone (done 2026-12-24). Delete its old tags first:
`git tag | xargs git tag -d`, so that the old history can't be pushed by accident.

Image names haven't changed. Once the packages are public and up to date, `docker compose pull && docker compose up -d` and Watchtower
can take over again, without a registry login.

### E. kidstada.fr

GitHub's documentation:
[managing a custom domain](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site)
and
[verifying it](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages).

1. **Verify the domain for the account first.** This stops anyone else's repository from
   claiming it.
   - Go to github.com → Settings (the account's, not the repository's) → Pages → **Add a
     domain**: `kidstada.fr`.
   - GitHub shows a TXT record, `_github-pages-challenge-rbrackma.kidstada.fr`, with a
     value. Add it at the registrar, then press **Verify**. Keep the TXT record afterwards.
2. **DNS records at the registrar:**

   | Name | Type | Value |
   |---|---|---|
   | `kidstada.fr` (apex, `@`) | A | `185.199.108.153` |
   | `kidstada.fr` | A | `185.199.109.153` |
   | `kidstada.fr` | A | `185.199.110.153` |
   | `kidstada.fr` | A | `185.199.111.153` |
   | `kidstada.fr` | AAAA | `2606:50c0:8000::153` |
   | `kidstada.fr` | AAAA | `2606:50c0:8001::153` |
   | `kidstada.fr` | AAAA | `2606:50c0:8002::153` |
   | `kidstada.fr` | AAAA | `2606:50c0:8003::153` |
   | `www` | CNAME | `rbrackma.github.io` |

   - Remove the registrar's own parking or redirect records for `@` and `www`.
   - Never add a wildcard (`*`) record that points at GitHub. Someone else could take a
     subdomain.
3. **In the new repository:**
   - Settings → Pages → Source **GitHub Actions**.
   - Custom domain `kidstada.fr`, then **Save**. GitHub checks DNS, which can take up to 24 h.
   - Once the certificate is issued, tick **Enforce HTTPS**.
   - With the Actions source, a `CNAME` file in the build is ignored. This setting is what
     counts.
4. **The demo's base path:** `PAGES_BASE=/`, set in step C.4, because a custom domain serves
   the site at the root. Re-run the Pages workflow.
5. **Check:**
   ```bash
   nslookup kidstada.fr                                   # the four 185.199.x.153 addresses
   nslookup -type=TXT _github-pages-challenge-rbrackma.kidstada.fr
   curl -sI https://kidstada.fr | head -1                 # HTTP/2 200
   curl -sI https://www.kidstada.fr | grep -i location    # → https://kidstada.fr/
   curl -sI https://rbrackma.github.io/kids-tada/ | grep -i location   # → https://kidstada.fr/
   ```
   Also open the household's other site on GitHub Pages: it must look as before.

### F. Cross-references: where the project points to itself

| Place | Points to |
|---|---|
| `README.md`, top | A one-line pitch, **[Live demo](https://kidstada.fr)**, licence AGPL-3.0, and a link to `CONTRIBUTING.md` |
| `README.md` → Getting started, `docs/how-to/get-started.md` | "Try the demo first: https://kidstada.fr" |
| Kiosk Welcome screen (`Onboarding.tsx`, `REPO`) | The GitHub tile already points to `https://github.com/rbrackma/kids-tada/blob/main/CONTRIBUTING.md`. That's right from the switch on, with no change. A kidstada.fr tile is optional |
| The demo's banner (ADR-0058) | The repository and `get-started.md` on GitHub |
| `CONTRIBUTING.md` | The demo, to see a change in action before installing |
| `CLA.md`, `.github/workflows/wf-4-cla.yml` | The new repository (the workflow reads `github.repository`: nothing to change) |
| ADR-0050 and ADR-0056 | Their notes "until the repository is open-sourced" / "404 until then": add "done, see ADR-0059" |
| GitHub *About* → Website | `https://kidstada.fr` |
| `compose.yml`, `docs/how-to/setup-ci-on-github.md`, `deploy-on-synology-nas.md` | Already `rbrackma/kids-tada` and `ghcr.io/rbrackma/kids-tada/…`: unchanged |

### G. Afterwards

- [ ] Announce it wherever families or self-hosters would find it, linking to `https://kidstada.fr`.
- [ ] Optional: a `SECURITY.md` (how to report a vulnerability privately) and issue templates
      (bug, idea, "stuck setting up").
- [ ] Optional, later: publish the two doc-as-code sites (`doc-as-code-architecture`,
      `doc-as-code-specifications`) under `kidstada.fr/docs/` or a subdomain, which ADR-0050
      left out.

## Consequences

- The public repository has the full commit history, cleaned, but none of the 210 past PR
  pages and none of the old releases. Those stay in `kids-tada-private`.
- Commit IDs and tags change once. Anything that pinned a commit ID, such as a link in an
  issue or a note, points into the private archive.
- The NAS needs one `git reset --hard origin/main`. The images and Watchtower don't change.
- From the switch on, personal data stays out of the repository by rule, as before: names,
  IDs and addresses live in `.env` only. Push protection and secret scanning add a safety net
  on GitHub's side.
- kidstada.fr depends on the domain staying registered. If it lapses, the demo is still
  reachable at `rbrackma.github.io/kids-tada/` once the custom domain is removed from the Pages
  settings.
