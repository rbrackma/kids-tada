# How-To: Add an Extra Child (Task List + Screen Column)

Adding a new child: add a `CHILD_N_*` block to `.env` (step 2), restart the backend, and give
the child their task lists. No code changes needed.

> **With Kids-TaDa lists (no Google):** the `.env` block needs only `CHILD_N_ID`, `CHILD_N_NAME`
> and `CHILD_N_COLOR`. After the restart, create the child's lists in Admin → Module principal →
> 📋 Listes, and skip step 1 and the Google sections below
> ([ADR-0063](../adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)).
>
> **With Google Tasks as the source:** follow every step below.

---

## Step 1 — Create child task lists (Google Tasks only)

1. Open [Google Tasks](https://tasks.google.com) with an OAuth-authorized Google account.
2. Choose a dedicated prefix, for example `Charlie - `.
3. Create one or more task lists whose titles begin with that prefix, such as `Charlie - Chores`.

Name each list following the convention below (recommended — see "Naming your task lists" for the full rules and what happens if you skip it).

### Naming your task lists (ADR-0019)

A list's title tells kids-tada three things: which child it belongs to, which
days of the week it's active, and the label shown as its section header on
the kiosk and Admin. The format is:

```
DAYCODE - Childname - Label
```

For example: `LM-JV-- - Charlie - Ranger sa chambre` (active Monday, Tuesday,
Thursday, Friday — no Wednesday, Saturday, or Sunday).

**`DAYCODE`** is exactly 7 letters, one per weekday **Monday through Sunday**,
in that order. Each position is either that day's own initial (to make the
list active that day) or `-` (to make it inactive). You can write the initial
in French or English — pick whichever you find easier to remember, even
mixing them across positions if you like, kids-tada checks both:

| Day | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|-----|-----|-----|-----|-----|-----|-----|-----|
| French  | `L` | `M` | `M` | `J` | `V` | `S` | `D` |
| English | `M` | `T` | `W` | `T` | `F` | `S` | `S` |

Some examples:

| Title | Meaning |
|-------|---------|
| `LMMJVSD - Charlie - Petit-déjeuner` | Active every day |
| `LM-JV-- - Charlie - Devoirs` | Active Mon/Tue/Thu/Fri (school days, no Wednesday) |
| `MTWTF-- - Charlie - Cartable` | Same days, written in English |
| `-----SD - Charlie - Grasse matinée` | Active weekends only |

**`Childname`** is matched the same way as the plain prefix above (trimmed,
case-insensitive). **`Label`** is free text shown as the section header — it
can itself contain " - ", e.g. `Devoirs - Maths`.

There is no time-of-day segment. Google Tasks has no per-task time field, so
a schedule time no longer belongs on the list title — if one task genuinely
needs a precise time, put it directly in *that task's own* title instead
(e.g. "Se coucher à 19h25"), same as before.

**What if I don't rename my existing lists?** Nothing breaks. A list not in
this format still gets matched to its child (via the plain prefix, as
above) and keeps showing up every day — kids-tada just can't tell which days
it should run on until you rename it. The kiosk shows a small nudge to that
child ("Demande à un parent de vérifier tes tâches") and the Admin app shows
an explicit banner at the top of the page naming exactly which list to
rename and what to rename it to.

## Alternative: task lists on a separate Google account

If the new child's calendar lives on a **different Google account** (one that cannot be shared to your main OAuth account), use per-child credentials files instead of the sharing approach above.

### 2b-1. Create separate credentials for the second account

Follow steps 1–4 of [test-locally.md](test-locally.md#1-google-tasks-api-credentials) using the second Google account. You can reuse the same GCP project — just download a new OAuth client and save it under a different name, e.g. `google-api-credentials-account2.json`.

### 2b-2. Generate a token for the second account

```bash
cd backend
source .venv/bin/activate
python3 -c "
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file(
    '../google-api-credentials-account2.json',
    ['https://www.googleapis.com/auth/tasks']
)
creds = flow.run_local_server(port=0)
import json; open('../google-api-token-account2.json','w').write(creds.to_json())
print('google-api-token-account2.json written')
"
```

Log in with the **second** Google account when the browser opens.

### 2b-3. Point the child at its own credentials

Add `CHILD_N_CREDENTIALS_FILE` and `CHILD_N_TOKEN_FILE` to the child's block in `.env`:

```dotenv
CHILD_3_ID=child3
CHILD_3_NAME=Charlie
CHILD_3_TASK_LIST_PREFIX=Charlie - 
CHILD_3_COLOR=#34a853
CHILD_3_CREDENTIALS_FILE=google-api-credentials-account2.json
CHILD_3_TOKEN_FILE=google-api-token-account2.json
```

These two vars are **required for every child**, not just this alternative path — there's
no shared/global default to fall back to. If this child shares an account with an
existing one instead, just point `CHILD_N_CREDENTIALS_FILE`/`CHILD_N_TOKEN_FILE` at that
same existing filename rather than generating a new pair.

> Place all credentials and token files in the **repo root** (same directory as `.env`). They are listed in `.gitignore` and must never be committed.

---

## Step 2 — Add a `CHILD_N_*` block to `.env`

Open your `.env` file and add the next numbered block. If you already have two children (`CHILD_1_*` and `CHILD_2_*`), add:

```dotenv
CHILD_3_ID=child3
CHILD_3_NAME=Charlie
CHILD_3_TASK_LIST_PREFIX=Charlie - 
CHILD_3_COLOR=#34a853
CHILD_3_CREDENTIALS_FILE=google-api-credentials.json
CHILD_3_TOKEN_FILE=google-api-token.json
```

`CHILD_3_CREDENTIALS_FILE`/`CHILD_3_TOKEN_FILE` above assume Charlie shares the same
Google account (and so the same credentials/token files) as an existing child — point
them at whatever filenames that child already uses. Using a **separate** Google account
instead? See "Alternative: task lists on a separate Google account" above first, then
use the filenames from that section here.

| Variable | Required | Description |
|----------|----------|-------------|
| `CHILD_N_ID` | Yes | URL-safe slug. Used in API paths (`/children/{id}/tasks/…`) and stored in the database. Use lowercase letters and digits only (e.g. `child3`). |
| `CHILD_N_NAME` | Yes | Display name shown in the UI (stays in `.env` only — never tracked in git). |
| `CHILD_N_TASK_LIST_PREFIX` | Yes | Non-empty prefix used to match a not-yet-renamed list (the plain-prefix fallback), for example `Charlie - `. Lists following the recommended `DAYCODE - Childname - Label` convention (see "Naming your task lists" above) are matched by the child-name segment instead — this prefix still needs to be set, but doesn't need to appear verbatim in every list title once you've renamed them. |
| `CHILD_N_COLOR` | Yes | Hex colour for the child's column background. Pick any distinct colour. |
| `CHILD_N_CREDENTIALS_FILE` | Yes | Path to this child's Google OAuth credentials file — no shared/global default. |
| `CHILD_N_TOKEN_FILE` | Yes | Path to this child's Google OAuth token file — no shared/global default. |

> **ID stability:** Once set, do not change `CHILD_N_ID`. The `child_id` value is stored in the SQLite database for every task occurrence and coin transaction. Changing it would orphan all historical records.

---

## Step 3 — Restart the backend

The backend reads `.env` at startup only.

**Docker / Podman Compose (production):**
```bash
docker compose restart kids-tada-backend
# or: podman compose restart kids-tada-backend
```

**Direct (dev):**
```bash
# Stop the running uvicorn process, then:
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Verify the new child appears:
```bash
curl http://localhost:8000/config
# → {"children": [..., {"id": "child3", "name": "Charlie", "color": "#34a853"}]}
```

---

## Step 4 — Reload the frontend

The Screen and Admin apps fetch `GET /config` on every page load. Simply **reload the browser tab** (or restart the kiosk browser) — no frontend rebuild needed.

The new child's column will appear automatically on the Screen app.

---

## Removing a child

1. Delete the `CHILD_N_*` block from `.env`.
2. Renumber any higher-numbered blocks so the sequence is unbroken (e.g. if you remove `CHILD_2_*`, rename `CHILD_3_*` → `CHILD_2_*`).
3. Restart the backend.

> Historical task occurrences and coin transactions for the removed child remain in the database for audit purposes. They are simply no longer visible in the UI.
