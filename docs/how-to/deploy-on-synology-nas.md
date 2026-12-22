# How-To: Deploy on Synology NAS

Synology's **Container Manager** is Docker-compatible. All commands use standard Docker/Compose syntax over SSH.

Seven images — `kids-tada-backend`, `kids-tada-kiosk-ui` and `kids-tada-admin-ui` (the docs pages are folded
into the admin one, not a separate image), plus the optional `kids-tada-school-pronote` homework module (see
[Enable homework](enable-homework.md)), `kids-tada-scanner-scansnap` and `kids-tada-scanner-classifier`
(see [Enable scanning](enable-scanning.md)) and `kids-tada-storage` (see [Enable storage](enable-storage.md)) —
each named exactly like the container that runs it ([ADR-0042](../adr/0042-image-names-follow-container-names.md)), are built and published to GitHub Container
Registry (GHCR) by
[`.github/workflows/build-and-publish.yml`](../../.github/workflows/build-and-publish.yml)
on every push to `main`. Once that's run at least once, the NAS just pulls these
pre-built images — it never needs the source tree or a build toolchain. One-time GitHub
repo setup for this workflow (Actions permissions, package visibility, etc.) is covered
separately in [setup-ci-on-github.md](setup-ci-on-github.md).

> **Deploying for the very first time, before anything has been pushed to GitHub?**
> `git clone` (step 1) needs the code pushed to GitHub at all, and `docker compose pull`
> (step 3) needs CI to have actually run and published images — neither works yet. Use
> [Build from source via rsync](#build-from-source-advanced) instead for this one
> initial deployment; switch to the git-clone-then-pull flow above once you've pushed
> and CI has published images.

> **Already deployed, and moving to a new directory or project name instead?** Don't
> just copy files — see [migrate-nas-deployment.md](migrate-nas-deployment.md) first.
> Docker Compose derives the data volume's name from the directory name, so a plain
> copy silently starts you on a brand-new, empty database.

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| Synology DSM 7.2+ | Container Manager package installed from Package Center — during installation, leave the **bridge network subnet on its default** (`172.17.0.0/16`); changing it can break inter-container routing |
| SSH enabled | DSM → Control Panel → Terminal & SNMP |
| `docker` in PATH | Available automatically with Container Manager |
| `git` in PATH | Package Center → search **Git Server** → install. This also installs the plain `git` command line tool used in step 1 below — if `git: command not found` right after installing, just reconnect the SSH session (a fresh login picks up the updated `PATH`). |

---

## 0. SSH Account and Docker Access (once, before step 1)

If you're using a dedicated account rather than your everyday DSM admin login for
deployment (recommended — keep it separate from your personal login), two DSM
behaviors will otherwise cost you real debugging time:

- **The account needs to be in the `administrators` group.** DSM only grants a real
  login shell to `administrators`-group accounts by default — a regular user can log
  into the DSM *web portal* fine with the exact same password and still get bounced
  from SSH with `Permission denied`, which looks exactly like a wrong password but
  isn't. Control Panel → User & Group → your account → Edit → Group tab.
- **Every `docker` / `docker compose` command needs `sudo`.** On stock DSM,
  `/var/run/docker.sock` is owned by `root:root` with mode `660` — there's no separate
  `docker` group to add a user to, even in `administrators`. Every command from here on
  assumes `sudo docker ...` / `sudo docker compose ...`; if you get
  `permission denied while trying to connect to the Docker daemon socket`, that's why.
  (`sudo` asks for **that account's own password** — the same one you SSH in with, not
  a different admin account's password.)

> **Want passwordless SSH (a key instead of typing the password every time)?** It's
> possible but fights DSM here: the home-service resets `/var/services/homes/<user>` to
> `777` (world-writable), and OpenSSH's default `StrictModes` then silently refuses to
> trust that account's `authorized_keys` no matter how correctly it's set up — a plain
> `chmod` fix won't stick since DSM re-applies `777`. The real fix (`StrictModes no` in
> `/etc/ssh/sshd_config`, restart `sshd`) is a **global** setting affecting every DSM
> user's SSH, not just this account — reasonable to skip for a personal NAS and just
> type the password each time, which is what this guide assumes throughout.

---

## 1. Get the Repository onto the NAS

```bash
ssh your-user@nas-ip
mkdir -p /volume1/docker
cd /volume1/docker
git clone https://github.com/rbrackma/kids-tada.git kids-tada
cd kids-tada
```

This is a normal `git clone` — it gets `compose.yml` and everything else (docs, scripts)
in one step, no need to `scp` individual files. The NAS still only ever *pulls* the
pre-built images in step 3 below (`node_modules`, a Python venv, etc. are never needed
here) — cloning the source tree is just the simplest way to get `compose.yml` onto the
NAS, not a switch to building from source. Needs the `git` command — see Prerequisites.

### 1a. GitHub access for a private repository

`kids-tada` is a **private** repo, so both the clone above and every later `git pull`
will ask for credentials. GitHub stopped accepting account passwords over HTTPS long
ago — the "password" is a personal access token.

> ⚠️ **Repository access is a separate setting from permissions**, and missing it is the
> single most common cause of failure here. A token with perfect permissions but no
> repository selected fails with a *misleading* error:
>
> ```
> remote: Write access to repository not granted.
> fatal: unable to access 'https://github.com/rbrackma/kids-tada.git/':
>        The requested URL returned error: 403
> ```
>
> That message mentions *write* access, but the NAS only ever reads. It is GitHub's
> generic 403 for "this token has no usable access to this repo at all". Do **not**
> grant write to fix it.

At [github.com/settings/personal-access-tokens](https://github.com/settings/personal-access-tokens)
→ **Generate new token** (fine-grained), set exactly two things:

| Setting | Value |
|---|---|
| **Repository access** | **Only select repositories** → add `rbrackma/kids-tada` (or "All repositories") |
| **Permissions → Repository permissions → Contents** | **Read-only** |

`Metadata: Read-only` is added automatically — that is expected, leave it. Nothing else
is needed: no `Administration`, and no write permission anywhere.

Because `kids-tada` is a personal repo rather than an organisation's, there is no
org-approval step — the token works the moment you save it.

#### Making it persist

Typing the token on every `git pull` defeats the point. Pick one:

**Option A — credential store (simplest, survives reboots).** Git writes the token to a
plain file, so lock it down:

```bash
git config --global credential.helper store
git pull                       # username: rbrackma, password: <the token>
chmod 600 ~/.git-credentials   # it is stored in plaintext — this matters
```

Every later `git pull` is then non-interactive.

**Option B — SSH deploy key (no expiry to forget).** Avoids tokens entirely for git, and
a deploy key can be scoped read-only to this one repo:

```bash
ssh-keygen -t ed25519 -C "kids-tada-nas" -f ~/.ssh/kids_tada_nas -N ""
cat ~/.ssh/kids_tada_nas.pub
```

Add that public key at **repo → Settings → Deploy keys → Add deploy key** (leave
*Allow write access* unchecked). Then point SSH at the key and switch the remote:

```bash
chmod 600 ~/.ssh/kids_tada_nas
cat >> ~/.ssh/config <<'EOF'
Host github.com
  IdentityFile ~/.ssh/kids_tada_nas
  IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config

git -C /volume1/docker/kids-tada remote set-url origin git@github.com:rbrackma/kids-tada.git
git -C /volume1/docker/kids-tada pull   # accept the host key on first connect
```

> The `~/.ssh/config` entry is **not optional** with a non-default key filename: without
> it SSH only offers `id_rsa`/`id_ed25519` and GitHub rejects the connection. This is
> *outbound* SSH from the NAS, so the DSM `StrictModes` / world-writable-home problem
> described in [step 0](#0-ssh-account-and-docker-access-once-before-step-1) does not
> apply here — that one only affects logging *in* to the NAS. The `chmod 600` on the
> private key still matters: SSH refuses to use a key others can read.

**Avoid** `credential.helper cache` — it keeps the token in memory only, so it is gone
after a NAS reboot, which is the opposite of what an unattended box needs. Avoid
embedding the token in the remote URL too (`https://<token>@github.com/...`): it lands
in `.git/config` in plaintext *and* leaks into the output of anything that prints the
remote.

> **Expiry.** A fine-grained token has a maximum lifetime (1 year, or whatever you pick).
> When it lapses, `git pull` fails loudly — easy to diagnose. A deploy key (Option B)
> never expires, which is why it is the lower-maintenance choice for a NAS you would
> rather not think about.

> **This token does not cover the container images.** GHCR does not accept fine-grained
> tokens at all — GitHub's
> [Container registry docs](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
> state *"GitHub Packages only supports authentication using a personal access token
> (classic)."* So if your GHCR packages are private you also need a **classic** token
> with `read:packages` — see [step 3](#3-pull-and-start-everything). Two tokens on the
> NAS is normal and fine: the fine-grained one for `git pull`, the classic one for image
> pulls and Watchtower.

---

## 2. Set Up Credentials and Environment

> **Google is optional.** Steps 2a to 2c's Google files are only for a household that wants its
> task lists in Google Tasks. Without Google, the lists are made in Admin → Famille → 📋 Listes: skip 2a and
> 2b, and in 2c copy no Google files and leave the `CHILD_N_*_FILE` lines out
> ([ADR-0063](../adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)).

### 2a. Google Tasks API credentials (only with Google Tasks)

You need OAuth2 credentials for a Google Cloud project with the Google Tasks API enabled. Do this **on a machine with a browser** (your dev machine, not the NAS).

> **Already have a project with the Google Tasks API and an OAuth consent screen?** Skip to
> "**Step 4 — Create an OAuth 2.0 Client ID**" below (not the top-level guide section 4).
> **Already have working `google-api-credentials-*.json` / `google-api-token-*.json` files
> from local dev?** Skip this whole section 2a/2b — just copy those exact files in step 2c.

**Step 1 — Create a Google Cloud project**

1. Go to [console.cloud.google.com](https://console.cloud.google.com).
2. Click the project selector (top-left) → **"New Project"**.
3. Give it a name (e.g. `Kids Tada`) and click **Create**.
4. Make sure the new project is selected.

**Step 2 — Enable the Google Tasks API**

1. Go to **APIs & Services → Library**.
2. Search for `Google Tasks API` and click **Enable**.
3. Wait a few minutes for Google to apply the change before generating or testing an OAuth token.

> If this API is disabled, a valid token will still fail with `Error 403: accessNotConfigured`.

**Step 3 — Configure the OAuth consent screen**

1. Go to **APIs & Services → OAuth consent screen**.
2. User type: **External** → **Create**.
3. Fill in **App name** (e.g. `Kids Tada`), **User support email**, and **Developer contact**.
4. Click **Save and Continue** through Scopes and Optional Info (no changes needed).
5. On **Test users**, add the Google account(s) that own the children's task lists.
6. Click **Save and Continue**, then **Back to Dashboard**.

**Choose an access mode**

- **Testing (recommended for one household):** Every Google account that authorizes this app must be listed as a test user. This fixes the `Error 403: access_denied` message for those accounts.
- **Production:** In **Google Auth Platform → Audience** (or **APIs & Services → OAuth consent screen**), find **Publishing status** and click **Publish app** / **Push to production**, then confirm. External production apps can be used by any Google account, but Google may show an unverified-app warning. To remove that warning for the sensitive Tasks scope, submit the app for Google's verification process and provide the requested app details, privacy policy, and domain verification.

**Step 4 — Create an OAuth 2.0 Client ID**

1. Go to **APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client ID**.
2. Application type: **Desktop app** → give it any name → **Create**.
3. Click **Download JSON** and save it. Every child needs `CHILD_N_CREDENTIALS_FILE` set
   explicitly in `.env` — there's no shared/global default (see `.env.example`). If every
   child shares one Google account, the generic `google-api-credentials.json` is fine —
   just point every child's `CHILD_N_CREDENTIALS_FILE` at that same filename. If
   different children use different Google accounts, name it per-account instead — e.g.
   `google-api-credentials-account1.json`. Whatever name(s) you pick, the files go in the
   `secrets/` folder next to `compose.yml` (step 2c), which compose mounts as a whole.

### 2b. Generate the OAuth token (only with Google Tasks; one-time, on your dev machine)

Replace `google-api-credentials.json` / `google-api-token.json` below with whatever
filenames you chose in step 4 above (e.g. the `-account1` suffixed form) — the
credentials file must already exist at the repo root before running this.

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -c "from google_auth_oauthlib.flow import InstalledAppFlow; flow = InstalledAppFlow.from_client_secrets_file('../google-api-credentials.json', ['https://www.googleapis.com/auth/tasks']); creds = flow.run_local_server(port=0); import json; open('../google-api-token.json','w').write(creds.to_json()); print('google-api-token.json written')"
```

**macOS/Linux:**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -c "
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file('../google-api-credentials.json', ['https://www.googleapis.com/auth/tasks'])
creds = flow.run_local_server(port=0)
import json; open('../google-api-token.json','w').write(creds.to_json())
print('google-api-token.json written')
"
```

A browser window opens — log in with the Google account that owns the children's task lists.
This writes `google-api-token.json` next to `google-api-credentials.json` at the repo root.
Keep both files safe; they grant read access to the task lists. Repeat this whole step once
per distinct Google account if different children use different accounts.

### 2c. Copy credentials and environment to the NAS

```bash
# From your dev machine — repeat for every credentials/token file pair you have.
# They go in secrets/: compose mounts that whole folder (ADR-0056).
ssh your-user@nas-ip mkdir -p /volume1/docker/kids-tada/secrets
scp google-api-credentials-account1.json google-api-token-account1.json your-user@nas-ip:/volume1/docker/kids-tada/secrets/

ssh your-user@nas-ip
cd /volume1/docker/kids-tada
cp .env.example .env
nano .env   # fill in the CHILD_N_* blocks and anything else you need
```

Fill in at minimum one `CHILD_N_*` block per child. With Google Tasks, set `CHILD_N_TASK_LIST_PREFIX` to the exact prefix
used by that child's Google Tasks list titles, for example `Child 1 - `. Empty prefixes match no lists.
See [add-an-extra-child.md](add-an-extra-child.md#naming-your-task-lists-adr-0019) for how to name the
lists themselves — `DAYCODE - Childname - Label` is the recommended convention.

See `.env.example` in the repo for the full list of available variables.

### 2d. Giphy API key (for daily celebration GIF downloads)

Every night the backend downloads a batch of new celebration GIFs from Giphy, for every child
that has keywords, for a parent to review
(keep/discard) from the Admin app before they ever show up on the kiosk. This needs a
free Giphy API key.

1. Go to [developers.giphy.com](https://developers.giphy.com/) and sign in (or create an
   account) with any Google/GitHub/email login.
2. Click **Create an App**.
3. Choose **API** — not **SDK** (SDK is for mobile apps; this project makes plain HTTP
   calls from the backend, same as the API option).
4. Give it any name (e.g. `Kids Tada`) and confirm.
5. Copy the **API Key** shown on the app's page.

Unlike the Google OAuth credentials in step 2a, this is a single value with no separate
token-generation step and no file to copy to the NAS — just set it directly in `.env`:

```
GIPHY_API_KEY=<the key you copied>
CHILD_1_GIPHY_KEYWORDS=ferrari lamborgini
CHILD_2_GIPHY_KEYWORDS=super minions
```

Set in Admin → Famille → GIFs: how many GIFs each download brings per child (15 to begin with), and how
many are kept at most (300 to begin with).

A free Giphy key allows [100 calls an hour](https://developers.giphy.com/docs/api). Each search is one
call and brings up to 25 GIFs. Kids Tada never sends more than 100 an hour, and shares them between the
children: at most 100 GIFs per download with one child, 50 each with two, 33 with three. See `.env.example` for
what each of these variables does and their defaults.

---

## 3. Pull and Start Everything

This one `docker compose up -d` creates and starts **every** container of the default
set — `kids-tada-backend`, `kids-tada-kiosk-ui`, `kids-tada-admin-ui`,
`kids-tada-school-pronote` and `kids-tada-watchtower` — see step 6 for why this first run
can't be skipped or narrowed down to just one of them, even though only
`kids-tada-watchtower` runs continuously "watching" afterward. (Container names follow
[ADR-0035](../adr/0035-container-and-volume-naming.md); already running an older
deployment? See [Upgrading from the old container names](migrate-nas-deployment.md#upgrading-from-the-old-container-names).)

```bash
cd /volume1/docker/kids-tada
sudo docker compose pull
sudo docker compose up -d
```

Verify all containers are running:
```bash
sudo docker compose ps
sudo docker compose logs kids-tada-backend
curl http://localhost:8000/health   # from within the NAS
```

> This repository is private, and GHCR packages inherit that visibility by default
> (see `docs/how-to/setup-ci-on-github.md`) — so the very first `docker compose pull`
> fails with `unauthorized` until you pick one of these:
>
> **Option A — make the packages public (recommended for Watchtower):** open each
> package's GitHub Settings page — [`kids-tada-backend`](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-backend),
> [`kids-tada-kiosk-ui`](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-kiosk-ui),
> [`kids-tada-admin-ui`](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-admin-ui),
> and the optional modules you run —
> → **Package settings** → **Change visibility** → **Public**, for each. No
> secrets are ever baked into an image, so this is safe, and it avoids a login token
> on the NAS that could later expire and silently stop Watchtower's auto-updates.
>
> **Option B — keep them private, log in from the NAS:**
> 1. Create a token at [github.com/settings/tokens](https://github.com/settings/tokens)
>    → **Generate new token (classic)** → check `read:packages` → generate.
>    It must be a token **(classic)** — the fine-grained token from
>    [step 1a](#1a-github-access-for-a-private-repository) cannot work here, whatever
>    permissions you give it, because
>    [GitHub Packages only supports classic tokens](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
>    Keeping two tokens on the NAS — fine-grained for `git pull`, classic for images —
>    is normal.
>
>    Note that `read:packages` is **account-wide**: classic scopes cannot be restricted
>    to one repository or one package, so this token can read *every* package the
>    account owns. That is a good reason to prefer Option A above if the packages have
>    no reason to be private.
> 2. On the NAS: `sudo docker login ghcr.io -u <github-username>`. This prompts for
>    **two** passwords in a row, both just labeled `Password:` with no other hint —
>    the first is `sudo`'s own prompt for **your NAS account's login password**, the
>    second is `docker login`'s prompt for the **GitHub token** you just generated.
>    Typing the token into the first prompt (easy to do, since both look identical)
>    fails `sudo` itself before `docker login` even runs.
> 3. Retry `sudo docker compose pull`.
> 4. **Watchtower needs this too, separately.** `docker login` only writes
>    credentials to `/root/.docker/config.json` on the NAS host — Watchtower runs in
>    its own container and never sees that file unless it's mounted in, which is why
>    `compose.yml`'s `kids-tada-watchtower` service already bind-mounts
>    `/root/.docker/config.json:/config.json:ro`. If Watchtower was already running
>    *before* you pulled this `compose.yml`, apply the new mount once:
>    `sudo docker compose up -d kids-tada-watchtower` — otherwise it keeps failing every check
>    with `unauthorized`/`403` in its logs even though `docker pull` on the host
>    works fine. This login is then a one-time step for both; it keeps working
>    unattended unless the token is later revoked or expires.

---

## 4. Verify from Your Browser

Open these from any device on your home network:

| App | URL |
|-----|-----|
| Admin dashboard | `http://nas-ip:9999/` |
| Technical docs (doc-as-code-architecture / doc-as-code-specifications) | `http://nas-ip:9999/doc-as-code-architecture/` |
| Screen kiosk | `http://nas-ip:12345/` |
| Backend health check | `http://nas-ip:8000/health` |

> If the Admin dashboard's header shows **"Backend: down"** but `curl http://nas-ip:8000/health`
> works fine from your machine, check for a browser extension (ad blocker, privacy/VPN
> shield) blocking requests to private/local IP addresses — some block this by default
> as an anti-SSRF measure. Try a different browser or disable the extension for this site.

---

## 5. Auto-Start on NAS Reboot

The `compose.yml` already includes `restart: unless-stopped` on every service. Containers start automatically when the Docker daemon starts, which happens automatically with Container Manager after a NAS reboot.

To confirm auto-restart is enabled:
```bash
sudo docker inspect kids-tada-backend | grep RestartPolicy
# Should show: "Name": "unless-stopped"
```

---

## 6. Automatic Updates (Watchtower)

**Watchtower only *updates* containers that already exist — it never creates the first
one.** It works by polling GHCR and, when it finds a newer image than the one a running
container is using, swapping that container to the new image and restarting it. If
the app containers were never started in the first place, there's nothing for it
to swap — it has no bootstrap capability at all, by design (it deliberately doesn't have
`docker compose`'s own privileges to create new services from a compose file).

That's *why* step 3's one `docker compose up -d` has to bring up all the containers
together, including `kids-tada-watchtower` itself: a human has to do that once, on every
from-scratch deployment, no way around it. After that one-time step, Watchtower takes
over completely for the app containers (the backend, kiosk, admin, homework module and,
if enabled, the scanner and classifier) — polling GHCR every 5 min and auto-restarting
whichever has a newer image published, with **no further SSH session ever required** for
routine updates. (`kids-tada-watchtower` doesn't watch itself — updating Watchtower's own
image, if ever needed, is a manual `docker compose pull kids-tada-watchtower && docker
compose up -d kids-tada-watchtower`.) Watchtower matches by **container name**, so the list
in `compose.yml` must always be exactly the app containers' names; a test enforces that.

Check it's working:
```bash
sudo docker compose logs kids-tada-watchtower
```

To change the poll interval, edit the `--interval` value (seconds) in `compose.yml`'s
`kids-tada-watchtower` service and re-run `sudo docker compose up -d`. To update immediately
instead of waiting for the next poll, see step 8 below.

---

## 7. Optional: Reverse Proxy for a Clean URL

If you want `http://tasks.local` instead of `http://nas-ip:9999`, use Synology's built-in reverse proxy:

1. DSM → **Control Panel → Login Portal → Advanced → Reverse Proxy**.
2. Click **Create**:
   - Source: `http`, hostname `tasks.local`, port `80`
   - Destination: `http`, hostname `localhost`, port `9999`
3. Add `tasks.local` to your router's DNS or to `/etc/hosts` on devices that need it.

---

## 8. Manual Update or Rollback

Watchtower updates automatically (step 6), but you can also do it by hand:

```bash
ssh your-user@nas-ip
cd /volume1/docker/kids-tada
sudo docker compose pull
sudo docker compose up -d
```

To roll back to a specific previous build, every image is also tagged with the git
commit SHA that built it — pull that tag instead of `:latest`:
```bash
sudo docker pull ghcr.io/rbrackma/kids-tada/kids-tada-backend:<commit-sha>
```
then point that service's `image:` line in `compose.yml` at the same tag and run
`sudo docker compose up -d`.

---

## 9. Backup

The SQLite database lives in the `kids-tada-backend-data` Docker volume (its name is
pinned in `compose.yml`, so it is the same whatever directory you deploy from):

```bash
# Locate the volume on disk rather than guessing the path:
mountpoint="$(sudo docker volume inspect kids-tada-backend-data --format '{{ .Mountpoint }}')"

# Back it up, using that discovered path
mkdir -p "/volume1/backup/kids-tada/$(date +%Y%m%d)"
sudo cp -r "$mountpoint/" "/volume1/backup/kids-tada/$(date +%Y%m%d)/"
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| SSH `Permission denied` with a password you're sure is correct | The account isn't in DSM's `administrators` group — DSM only grants a real login shell to that group by default, even though the same password works fine for the web portal. See [step 0](#0-ssh-account-and-docker-access-once-before-step-1). |
| `permission denied while trying to connect to the Docker daemon socket` | Prefix the command with `sudo` — stock DSM has no separate `docker` group, `docker.sock` is `root:root` only. See [step 0](#0-ssh-account-and-docker-access-once-before-step-1). |
| SSH key auth rejected even though `authorized_keys` looks correct | DSM's home-service resets the home directory to `777`, and OpenSSH's `StrictModes` then refuses to trust it — a `chmod` fix won't stick. See the callout in [step 0](#0-ssh-account-and-docker-access-once-before-step-1); simplest is to just use password auth. |
| Admin dashboard shows "Backend: down" but `curl .../health` works | A browser extension (ad blocker, privacy/VPN shield) is blocking requests to the private NAS IP — see the note under [step 4](#4-verify-from-your-browser). |
| `/config` returns `{"children": []}` despite a filled-in `.env` | `.env` isn't reaching the container as an actual file — confirm `compose.yml`'s backend service still has the `./.env:/app/.env:ro` volume mount (pydantic-settings only reads the dynamic `CHILD_N_*` fields from a real file, not from `env_file:`-injected process env vars alone). |
| Port 8000, 9999 or 12345 already in use | Change the left-hand port in `compose.yml`, e.g. `"8080:8000"` |
| Container exits immediately | `sudo docker compose logs <service>` — usually a missing `.env` or bad credentials path |
| `permission denied` on volume | `sudo chown -R your-user:users /volume1/docker/kids-tada` |
| Task sync not working | Verify your `google-api-token-*.json` file is present in the deployment directory and not expired — regenerate on your dev machine and re-copy |
| `docker compose pull` fails with `unauthorized` | The GHCR packages are private — `sudo docker login ghcr.io` first (see step 3), or make them public from the package's GitHub Settings page |
| `sudo docker login ghcr.io` fails even with a correct token | It prompts for two passwords in a row, both labeled just `Password:` — the first is `sudo`'s prompt for your NAS login password, the second is `docker login`'s prompt for the token. Typing the token into the first one fails silently before Docker ever sees it. |
| Watchtower isn't picking up a new image | `sudo docker compose logs kids-tada-watchtower` — confirm it lists the app containers by the exact `container_name` set in `compose.yml` (`kids-tada-backend`, `kids-tada-kiosk-ui`, …) |
| Watchtower logs `unauthorized`/`403 Forbidden` on every check, but `sudo docker pull <image>` works fine on the host | The GHCR packages are private and Watchtower isn't sharing the host's login — see step 3, Option B, point 4. `sudo docker compose up -d kids-tada-watchtower` to apply `compose.yml`'s `/root/.docker/config.json` mount if it was added after Watchtower was already running. |

---

## Build from Source (Advanced)

Prefer to build on the NAS instead of pulling from GHCR — e.g. testing an unpushed
change, working fully offline, or this is your **very first** deployment and nothing
has been pushed to GitHub yet (so there's nothing to `git clone` or pull either)?

**Already have the repo cloned from step 1?** You already have the source — skip
straight to the "Either way, finish with" block below.

**Nothing pushed to GitHub yet, so step 1's `git clone` isn't an option either?** Copy
your local working tree directly instead. Both options below deliberately exclude
`.env` and the Google credential/token files — copy those separately in step 2c, once
you've reviewed exactly what's being sent, rather than as a side effect of copying the
code.

**Option A — `rsync` the local working tree (works even with nothing pushed yet):**
```bash
# From your dev machine, repo root
ssh your-user@nas-ip "mkdir -p /volume1/docker/kids-tada"
rsync -avz --exclude='.git' --exclude='node_modules' --exclude='.venv' --exclude='dist' \
  --exclude='.env' --exclude='google-api-credentials*.json' --exclude='google-api-token*.json' \
  ./ your-user@nas-ip:/volume1/docker/kids-tada/
```

**Option A (no `rsync`, e.g. stock Windows/Git Bash) — `tar` piped over SSH:**
```bash
# From your dev machine, repo root
ssh your-user@nas-ip "mkdir -p /volume1/docker/kids-tada"
tar czf - --exclude=.git --exclude=node_modules --exclude=.venv --exclude=dist --exclude=.pnpm-store \
  --exclude='.env' --exclude='google-api-credentials*.json' --exclude='google-api-token*.json' . \
  | ssh your-user@nas-ip "tar xzf - -C /volume1/docker/kids-tada"
```

Either way, finish with:
```bash
ssh your-user@nas-ip
cd /volume1/docker/kids-tada
# ...complete steps 2a-2c above, copying credentials and filling in .env...
sudo sh scripts/build-from-source.sh
```

`compose.yml` defines a `build:` alongside every `image:`, so the script builds from the
local source tree instead of pulling — the rest of this guide (verifying, auto-start,
updating) works the same way either way. Once you've pushed to `main` and CI has published
images at least once, switch back to the pull-based flow (step 3) for future updates —
Watchtower only watches for new *images*, not new commits.

### Running `main` before it is released

To try what is on `main` (or any branch) before CI publishes it:

```bash
cd /volume1/docker/kids-tada
git pull
sudo sh scripts/build-from-source.sh            # add e.g. --profile scan for an extra service
```

Admin's header then says **« kids-tada-backend : build de main (51ed66c) · déployé à
l'instant »** instead of a release number, so you can always tell a local build from a
release. When the checkout sits exactly on a release tag, it shows that release (`v1.138.0`).

Use the script rather than a bare `docker compose up -d`, which is what makes a `git pull`
look like it changed nothing:

- **`up -d` without `--build` does not build.** It starts the image already pulled from
  GHCR, so Admin keeps showing the last release, « déployé à l'instant » included (the
  container did restart).
- **A bare `--build` stamps no version.** The images say `build local`: you can tell it
  is not a release, but not which commit it is.
- **Watchtower undoes a local build.** Within 5 minutes it sees that the running image is
  not GHCR's `latest` and puts the release back. The script stops Watchtower and prints how
  to turn it back on:

  ```bash
  sudo docker compose pull && sudo docker compose up -d    # back to releases, Watchtower on
  ```
