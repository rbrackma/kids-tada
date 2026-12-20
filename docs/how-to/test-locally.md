# How-To: Test the Setup Locally

The primary dev workflow runs everything directly in a venv + pnpm — no container required.
Podman / Docker Compose is available as an alternative if you prefer an isolated container for the backend.

## Prerequisites

| Tool | Version | Install |
|------|---------|---------|
| Python | 3.11+ | `brew install python@3.11` |
| pnpm | 9+ | `npm install -g pnpm` |
| Podman *(optional)* | 4.0+ | `brew install podman` |
| Podman Compose *(optional)* | any | bundled in Podman 4.4+, or `pip install podman-compose` |

> **Podman vs Docker:** `compose.yml` works with both. Replace `podman` with `docker` if you prefer Docker Desktop.

---

## 1. Google Tasks API Credentials

This is the only non-trivial setup step. You need OAuth2 credentials for a Google Cloud project that has the Google Tasks API enabled.

> **Already have a project with the Google Tasks API and an OAuth consent screen?** Skip to step 4.

**Step 1 — Create a Google Cloud project**

1. Go to [console.cloud.google.com](https://console.cloud.google.com).
2. Click the project selector (top-left) → **"New Project"**.
3. Give it a name (e.g. `Kids Tada`) and click **Create**.
4. Make sure the new project is selected in the project selector.

**Step 2 — Enable the Google Tasks API**

1. Go to **APIs & Services → Library**.
2. Search for `Google Tasks API` and click it.
3. Click **Enable**.
4. Wait a few minutes for Google to apply the change before generating or testing an OAuth token.

> If this API is disabled, a valid token will still fail with `Error 403: accessNotConfigured`.

**Step 3 — Configure the OAuth consent screen**

Google requires this before you can create an OAuth client.

1. Go to **APIs & Services → OAuth consent screen**.
2. User type: **External** → **Create**.
3. Fill in:
   - **App name**: anything (e.g. `Kids Tada`)
   - **User support email**: your Google account
   - **Developer contact information**: your email
4. Click **Save and Continue** through the Scopes and Optional Info screens (no changes needed).
5. On the **Test users** screen, click **Add users** and add the Google account(s) that own the children's task lists.
6. Click **Save and Continue**, then **Back to Dashboard**.

**Choose an access mode**

- **Testing (recommended for one household):** Every Google account that authorizes this app must be listed as a test user. This fixes the `Error 403: access_denied` message for those accounts.
- **Production:** In **Google Auth Platform → Audience** (or **APIs & Services → OAuth consent screen**), find **Publishing status** and click **Publish app** / **Push to production**, then confirm. External production apps can be used by any Google account, but Google may show an unverified-app warning. To remove that warning for the sensitive Tasks scope, submit the app for Google's verification process and provide the requested app details, privacy policy, and domain verification.

**Step 4 — Create an OAuth 2.0 Client ID**

1. Go to **APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client ID**.
2. Application type: **Desktop app**.
3. Name: anything (e.g. `Kids Tada CLI`).
4. Click **Create**, then **Download JSON**.
5. Save the downloaded file as **`google-api-credentials.json`** in the repo root.

**Step 5 — Create and name task lists**

- Open [Google Tasks](https://tasks.google.com) with the authorized account.
- Create one or more lists for each child. Name each list with that child's chosen prefix, such as `Child 1 - Chores` and `Child 1 - School`.
- Record the exact common prefix, including its delimiter, for example `Child 1 - `.

---

## 2. Environment Variables

Copy the example file and fill in each child's task-list prefix from step 5:

```bash
cp .env.example .env
# Edit .env with your task-list prefixes
```

### Reloading after .env changes

`.env` is read once, into a single `Settings` object, when the backend process starts
(`backend/app/core/config.py`) — there is no file watcher on it, even when `uvicorn`
itself is running with `--reload`. `--reload` only restarts the process when a **Python
source file** changes; it does not know to watch `.env` too. So after editing `.env`
(adding a `CHILD_N_*` block, changing a prefix, changing `DEFAULT_COIN_VALUE`, etc.)
you must **fully restart the backend process** — stop `uvicorn` (`Ctrl+C`) and run it
again, or `podman compose restart kids-tada-backend` / `docker compose restart kids-tada-backend` if you're
running in a container. A plain page refresh in the browser is not enough on its own,
since it's the backend process — not the frontend — that's holding the stale config.

The frontend apps don't need a restart for `.env` child changes: they always read the
current child list from `GET /config` at runtime, so once the backend is restarted with
the new config, reloading the Screen or Admin page in the browser is enough to pick it up.

---

## 3. First-Time OAuth Token

The backend needs a one-time interactive OAuth flow to generate `google-api-token.json`:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -c "
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file('google-api-credentials.json', ['https://www.googleapis.com/auth/tasks'])
creds = flow.run_local_server(port=0)
import json; open('../google-api-token.json','w').write(creds.to_json())
print('google-api-token.json written')
"
```

This opens a browser window. Log in with the Google account that owns the children's task lists.

---

## 4. Run the Backend

**Direct (recommended for dev — faster, no container build):**

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

**With Podman / Docker (optional — closer to production):**

```bash
# From repo root
podman compose up --build kids-tada-backend
# or: docker compose up --build kids-tada-backend
```

Verify it's up:
```bash
curl http://localhost:8000/health
# → {"status":"ok"}
```

---

## 5. Run the Frontend Apps

In two separate terminals:

```bash
# Terminal 1 — child kiosk screen
cd frontend && pnpm install
pnpm --filter screen dev
# → http://localhost:12345

# Terminal 2 — parent admin
pnpm --filter admin dev
# → http://localhost:9999
```

---

## 6. Run the Test Suite

**One command runs every check — the same one GitHub runs on each pull request**
(`.github/workflows/tests.yml`, unless it is [switched off](#saving-github-actions-minutes-ci-off-on-github)):

```bash
python scripts/check.py --install   # first time, or after a dependency changed: creates each .venv
python scripts/check.py             # everything: ruff + pytest for the backend and every module,
                                    # tsc + vite build for the kiosk and Admin
python scripts/check.py backend modules/steam   # only some targets (see --list)
```

It ends with a PASS/FAIL line per check. Every test is hermetic: no Google, Pronote, Family
Link or Steam account, and no test reads your `.env` (each `conftest.py` points
`KIDS_TADA_ENV_FILE` at an empty file). The live checks against real accounts are the spikes in
`docs/spikes/`, run by hand.

### Saving GitHub Actions minutes: CI off on GitHub

The repository is private, so every Actions minute counts against the account's monthly
allowance. Measured over 1–20 December 2026 (job durations rounded up to the minute, as GitHub
bills them), the split was:

| Workflow | Share | What it does |
|---|---|---|
| **Tests** (this check, on every PR and every push to `main`) | ~64 % | the same `check.py` you run here |
| Build and publish images | ~32 % | the images Watchtower deploys to the NAS: needed |
| CLA, Demo on GitHub Pages | ~5 % | small |

Since `check.py` runs here anyway, the Tests workflow can be switched off on GitHub:

1. GitHub → the repository → **Settings → Secrets and variables → Actions → Variables** →
   **New repository variable**: name `CI_ON_GITHUB`, value `off`.
2. From then on, pull requests and pushes to `main` show the Tests jobs as *skipped*. A skipped
   job starts no runner, so it costs no minutes. Nothing blocks a merge: the repository has no
   required checks.
3. **Run `python scripts/check.py` before every merge.** It is now the only check.
4. Need GitHub's run anyway, say for a big change? **Actions → Tests → Run workflow** runs
   everything whatever the variable says.

To switch CI back on, delete the variable or set it to anything other than `off`. Its current value, with every other GitHub setting, is in the README's
[How this GitHub repository is configured](../../README.md#how-this-github-repository-is-configured). The image
build is not affected: it is what deploys to the NAS.

The backend alone, by hand:

```bash
cd backend
source .venv/bin/activate

# All tests
pytest

# With coverage report
pytest --cov=app --cov-report=term-missing

# Unit tests only
pytest tests/unit/

# Integration tests only
pytest tests/integration/

# A specific test file
pytest tests/unit/test_coins.py -v
```

Tests that require unimplemented models are marked `skip` — they will appear as `s` in the output and will automatically un-skip as you implement the services.

---

## 7. Useful Shortcuts

```bash
# Tail backend logs
podman compose logs -f kids-tada-backend

# Open a shell inside the container
podman compose exec kids-tada-backend bash

# Stop everything
podman compose down

# Rebuild after code changes
podman compose up --build
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `google-api-credentials.json not found` | Place it in the repo root, not inside `backend/` |
| `google-api-token.json expired` | Delete `google-api-token.json` and re-run the OAuth flow (step 3) |
| No child tasks appear | Verify the list title begins with the configured non-empty `CHILD_N_TASK_LIST_PREFIX` (or follows the `DAYCODE - Childname - Label` convention, see [add-an-extra-child.md](add-an-extra-child.md#naming-your-task-lists-adr-0019)) and re-authorize the account with the Tasks readonly scope |
| A task list's tasks never show up on some days | Check the Admin app's compliance banner — the list's `DAYCODE` prefix may not mark today active, or may be malformed |
| `pnpm: command not found` | `npm install -g pnpm` |
