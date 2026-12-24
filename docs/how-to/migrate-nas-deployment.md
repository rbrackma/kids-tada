# How-To: Migrate/Rename a NAS Deployment

How to move an existing running deployment to a new directory and/or a new Docker
Compose project name (e.g. after renaming the project) **without losing data**.

## Tidy an older `.env` (ADR-0078)

Children, accounts, coins and school logins moved to Admin. Their old lines in `.env` do nothing any more, but may still hold
passwords in plain text. On the NAS, in the project folder:

```bash
sudo sh scripts/check-env.sh
```

It shows names only, never values, and changes nothing. **CAN GO** lists a line only when what it is about is in
Admin, or when nothing ever reads it. Then:

```bash
sudo sh scripts/check-env.sh --clean
```

It asks first and keeps a copy, `.env.before-cleanup`. Restart (`sudo docker compose up -d`), look at Admin, then delete that
copy: `sudo rm .env.before-cleanup`.

**Never take out `DATABASE_URL`:** without it Kids-TaDa would start with an empty database.

> **Still on a version whose children are in `.env`?** Those lines are no longer copied into Admin. Add the children and their
> accounts there by hand, or start commit `343d50c` once first: it is the last one that copies them.

## Upgrading to the `secrets/` folder (ADR-0056)

`compose.yml` no longer mounts `google-api-*.json` one by one from the repository folder: it
mounts the whole `secrets/` folder. After a `git pull` that brings this change, move the files
**before** restarting, or every child's column says "Google token missing":

```bash
cd /volume1/docker/kids-tada
sudo mkdir -p secrets
sudo mv google-api-*.json secrets/
sudo docker compose up -d kids-tada-backend
```

`.env` doesn't change: a bare `CHILD_N_TOKEN_FILE=google-api-token-account1.json` is also looked
for in `secrets/`. Check: `sudo docker compose logs kids-tada-backend | grep "Google Tasks"` shows
"access verified" once per token.

## Upgrading to the renamed images and classifier (ADR-0042)

[ADR-0042](../adr/0042-image-names-follow-container-names.md) renamed **every image** on GHCR to the name of its container
(`…/kids-tada/backend` → `…/kids-tada/kids-tada-backend`, `screen` → `kids-tada-kiosk-ui`, and so on for all
seven) and renamed the classifier container to **`kids-tada-scanner-classifier`**, together with its data
volume. **Do this once, in this order** — the order matters more than usual:

**0. Wait for CI.** The new images do not exist on GHCR until the workflow has run once on `main`. Open the
repository's **Actions** tab and wait for the *wf-2-build-and-publish* run to finish green, and for the new
release to appear on the **Releases** page (its table lists all seven images by their new names). Pulling
before then fails with `manifest unknown`.

**1. Get the new `compose.yml` and script, and look before you leap.**
```bash
git pull
sudo ./scripts/migrate-container-names.sh --dry-run
```
It works from *any* earlier state: still on the very old names, or already on the ADR-0035 ones. For the
classifier it looks for `kids-tada-classify-data` first and the older `classify-data` second, and where both
exist it copies the **newer** one — the older is only the rollback copy the first migration left behind.

**2. Run it.** It asks before stopping anything, and only stops the *old classifier* on this upgrade — the
backend and the others keep running until step 3.
```bash
sudo ./scripts/migrate-container-names.sh
```

**3. Recreate everything on the new images.** Every container's image name changed, so Compose recreates
them all (a restart each); `--remove-orphans` clears anything left from the old names.
```bash
sudo docker compose pull && sudo docker compose up -d --remove-orphans
```
If `pull` says `unauthorized`, the new packages start **private** even if you made the old ones public —
`sudo docker login ghcr.io` again, or make them public as described in the
[CI how-to](setup-ci-on-github.md#3-package-visibility-public-vs-private).

**4. Check that it really moved.**
```bash
sudo docker ps --format '{{.Names}}\t{{.Image}}'      # every image is ...kids-tada/<the same name as the container>
sudo docker compose logs kids-tada-watchtower | tail    # it lists the kids-tada-* containers, with kids-tada-scanner-classifier
curl http://localhost:9999/api/modules/scans/health      # the classifier answers (only if you run it)
```
Then open the kiosk and Admin: **Classement des scans** should still show your rules, folder mapping and the
scans you had. A scan filed in the last minutes before the upgrade is still filed.

> **Why step 3 cannot be skipped.** Watchtower keeps updating a container from the image it was *created*
> from. A container still running `…/kids-tada/backend:latest` is tracking a name that is no longer
> published: it looks healthy and never updates again. Only `up -d` puts it on the new name.

**5. Only when everything works**, remove what is left behind. None of it is needed and none of it is
deleted for you:
```bash
sudo docker volume rm kids-tada-classify-data      # and classify-data / <project>_classify-data, if they exist
```
and, on GitHub, the **old packages** — `backend`, `screen`, `admin`, `pronote`, `scan`, `classify`, `storage`
under this repository's **Packages** — which still hold your old images and are now stale. Deleting a package
is irreversible; keep them for a few days if you might need to roll back, since old release versions still
point at them.

**If something is wrong**, the old classifier volume is untouched and the old packages still exist:
`git checkout <previous commit> -- compose.yml`, `sudo docker compose up -d`, and you are back on the old names.

## Upgrading from the old container names

Since [ADR-0035](../adr/0035-container-and-volume-naming.md) every container, compose service
and data volume is named `kids-tada-<role>`. **If you deployed before that, do this once** —
Docker cannot rename a volume, and Compose treats a differently-named volume as a *new, empty*
one, so starting the renamed stack without it would put the backend on a fresh database and
orphan your coins, tasks and history in the old volume.

| Old container | New container (= compose service) | Old volume | New volume |
|---|---|---|---|
| `backend` | `kids-tada-backend` | `kids-data` | `kids-tada-backend-data` |
| `screen` | `kids-tada-kiosk-ui` | | |
| `admin` | `kids-tada-admin-ui` | | |
| `pronote` | `kids-tada-school-pronote` | `pronote-data` | `kids-tada-school-pronote-data` |
| `scan` | `kids-tada-scanner-scansnap` | | |
| `classify` | `kids-tada-scanner-classifier` *(was `kids-tada-classify` for a while — see below)* | `classify-data` | `kids-tada-scanner-classifier-data` |
| `kids-tada-watchtower-1` | `kids-tada-watchtower` | | |

**Not renamed:** the feature profiles (`COMPOSE_PROFILES=scan,classify` still means what it did), and
every port. The container *images* on GHCR **were** renamed later, to match — see the next section.

On the NAS, in the deployment directory (SSH as in
[step 0 of the deploy how-to](deploy-on-synology-nas.md#0-ssh-account-and-docker-access-once-before-step-1)):

**1. Get the new `compose.yml` and the script.**
```bash
git pull
```

**2. Look before you leap** — a dry run stops and copies nothing:
```bash
sudo ./scripts/migrate-container-names.sh --dry-run
```
It lists the old containers it found and the old volume it matched to each new one. If it
says a volume name is *ambiguous* (say two projects each have a `kids-data`), it stops and
lists them — resolve that first rather than letting anything guess.

**3. Run it.** It asks before stopping anything:
```bash
sudo ./scripts/migrate-container-names.sh
```
It stops the old containers gracefully (SQLite must not be copied while the backend has it
open), copies each old volume into its new one, and **verifies each copy by checksum**. It
never deletes an old volume and never overwrites a new volume that already has data, so it is
safe to run again.

> **Do not run `docker compose up -d` before this step.** The old containers would still be
> running, so the new ones would fail on "port is already allocated" — and a backend that did
> start would create a new, empty database.

**4. Start the renamed stack.**
```bash
sudo docker compose pull && sudo docker compose up -d
```
Your `.env` needs **no changes**: `COMPOSE_PROFILES` still works, and any non-empty
`DOCUMENTS_PROVIDER_URL` (even the old `http://classify:8002`) is replaced by compose with the
right address.

**5. Verify the data really carried over** — a fresh empty database also answers `200`:
```bash
curl http://localhost:8000/children/child1/tasks     # a task you know was done still says completed
sudo docker ps --format '{{.Names}}'                  # only kids-tada-* names
sudo docker compose logs kids-tada-watchtower         # it now lists the kids-tada-* containers
```
Also open the kiosk and Admin as usual — coin balances should match what you had.

**6. Only when everything checks out**, remove the old volumes. The script prints the exact
commands but never runs them:
```bash
sudo docker volume rm <the old volume names it printed>
```

**If something is wrong**, nothing was lost: the old volumes are untouched. Check out the
previous `compose.yml` (`git checkout <previous commit> -- compose.yml`), `sudo docker compose up -d`, and
you are back on the old names with your data as it was at the moment you migrated. (Anything
written to the *new* volumes since then would not be in the old ones.)

## Moving a deployment to a different directory

Since ADR-0035 the data volumes have **explicit names**, so a deployment's volumes are called
exactly `kids-tada-backend-data` etc. whatever directory it runs from — moving the directory no
longer orphans them. To move one that is already on the new names: `docker compose down` (never
`-v`), copy the files, `docker compose up -d` in the new place.

The rest of this guide is for a deployment that **predates** ADR-0035, whose volumes were named
after the directory. It is kept because that is exactly the situation the upgrade above starts
from if you also want to move at the same time.

### Why the old layout needed more than copying files

Docker Compose derived a project name from the deployment directory's name unless one was
pinned explicitly, and `compose.yml`'s old `kids-data` volume had no `name:` override, so its
**real, full volume name was `<project-name>_kids-data`** — e.g. a deployment at
`/volume1/docker/kids-dashboard/` got the volume `kids-dashboard_kids-data`.

Copying the repo to a new directory and running `docker compose up -d` there computed a **new**
project name from the **new** directory, and therefore a **new, empty** volume — the existing
SQLite database (tasks, coins, bonus history) was silently orphaned in the old volume. The fix
was to copy the volume's data across as its own step.

## Prerequisites

- SSH access to the NAS with `sudo` (see
  [step 0 of the deploy how-to](deploy-on-synology-nas.md#0-ssh-account-and-docker-access-once-before-step-1)).
- The old deployment's exact volume name — confirm it rather than guessing:
  ```bash
  ssh nas "sudo docker volume ls | grep kids"
  ```

## Steps

**These steps use the pre-ADR-0035 volume names** (`<directory>_kids-data`). On the new names, skip step 4
entirely — the volume already has the same name in any directory.

Substitute your own old/new directory names and volume names throughout — this example
uses `kids-dashboard` → `kids-tada` (a real rename performed on this project).

**1. Stop the old stack — do NOT use `down -v`, which deletes volumes:**
```bash
ssh nas "cd /volume1/docker/kids-dashboard && sudo docker compose down"
```

**2. Copy the updated repo to the new directory** (from your dev machine, repo root;
excludes secrets on purpose — copy those separately in step 3, same reasoning as the
[deploy how-to's Build from Source section](deploy-on-synology-nas.md#build-from-source-advanced)):
```bash
ssh nas "mkdir -p /volume1/docker/kids-tada"
tar czf - --exclude=.git --exclude=node_modules --exclude=.venv --exclude=dist --exclude=.pnpm-store --exclude='.env' --exclude='google-api-credentials*.json' --exclude='google-api-token*.json' . | ssh nas "tar xzf - -C /volume1/docker/kids-tada"
```

**3. Copy credentials and `.env` to the new directory:**
```bash
scp .env google-api-credentials-*.json google-api-token-*.json nas:/volume1/docker/kids-tada/
```

**4. Create the new volume and copy the data across**, using a disposable `alpine`
container as the copy vehicle (nothing about this step is project-specific — it works
for any two named Docker volumes):
```bash
ssh nas "sudo docker volume create kids-tada_kids-data && sudo docker run --rm -v kids-dashboard_kids-data:/from -v kids-tada_kids-data:/to alpine sh -c 'cp -av /from/. /to/'"
```
Expect to see each file listed as it's copied (e.g. `'/from/./kids-tasks.db' ->
'/to/./kids-tasks.db'`) — if that list is empty, stop and check the old volume name from
the Prerequisites step before continuing.

**5. Bring up the new stack:**
```bash
ssh nas "cd /volume1/docker/kids-tada && sudo docker compose up -d --build"
```
(Or `sudo docker compose pull && sudo docker compose up -d` instead of `--build`, once
CI has published images under the new name — see
[setup-ci-on-github.md](setup-ci-on-github.md).)

**6. Verify the migrated data is really there** — don't just check the containers are
up, confirm the actual state carried over (a fresh empty DB would also return `200`):
```bash
curl http://localhost:8000/config                    # on the NAS: port 8000 answers there only
curl http://localhost:8000/children/child1/tasks
```
Compare against what you knew was true before the migration (e.g. a task that was
already marked completed should still show `"completed": true`, coin balances should
match).

**7. Clean up the old deployment — only after step 6 confirms the new one is good:**
```bash
# Remove the old directory (the new one is a full copy, nothing unique is lost)
ssh nas "rm -rf /volume1/docker/kids-dashboard"

# Optional — only once you're fully confident, since this is not reversible:
ssh nas "sudo docker volume rm kids-dashboard_kids-data"
```
Consider keeping the old volume around for a few days as a safety net before removing
it — it costs nothing to leave it unused, and `docker volume rm` can't be undone.

## What doesn't need migrating

- **GHCR images** — nothing to do; `${{ github.repository }}` in the CI workflow
  resolves to the current repo name automatically on every run.
- **The git remote** — update it once with `git remote set-url origin <new-url>` on your
  dev machine; nothing on the NAS depends on it (the NAS only ever pulls
  pre-built images or, for a from-source deploy, a one-time `git clone`/`rsync`/`tar`
  copy — see the [deploy how-to](deploy-on-synology-nas.md)).
- **`.env` contents** — child configuration, coin settings, etc. are unrelated to the
  project/directory name; copy the file as-is (step 3).
