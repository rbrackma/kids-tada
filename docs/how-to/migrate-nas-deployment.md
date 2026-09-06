# How-To: Migrate/Rename a NAS Deployment

How to move an existing running deployment to a new directory and/or a new Docker
Compose project name (e.g. after renaming the project) **without losing data**.

## Why this needs more than just copying files

Docker Compose derives a project name from the deployment directory's name unless one
is pinned explicitly. `compose.yml`'s `kids-data` volume has no `name:` override, so its
**real, full volume name is `<project-name>_kids-data`** — e.g. a deployment at
`/volume1/docker/kids-dashboard/` gets the volume `kids-dashboard_kids-data`.

If you just copy the repo to a new directory and run `docker compose up -d` there,
Compose computes a **new** project name from the **new** directory, and therefore a
**new, empty** volume — your existing SQLite database (tasks, coins, bonus history) is
silently orphaned in the old volume, not carried over. The fix is to explicitly copy the
volume's data across as its own step.

## Prerequisites

- SSH access to the NAS with `sudo` (see
  [step 0 of the deploy how-to](deploy-on-synology-nas.md#0-ssh-account-and-docker-access-once-before-step-1)).
- The old deployment's exact volume name — confirm it rather than guessing:
  ```bash
  ssh nas "sudo docker volume ls | grep kids"
  ```

## Steps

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
curl http://nas-ip:8000/config
curl http://nas-ip:8000/children/child1/tasks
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
