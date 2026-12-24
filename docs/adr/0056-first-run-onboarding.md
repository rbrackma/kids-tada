# ADR-0056: First-Run Onboarding — a Welcome Kiosk, a Live Setup Checklist, and "Why Don't I See My Tasks?"

**Date:** 2026-12-19
**Status:** **Accepted** (2026-12-19), with the household's answers recorded under
[Decisions taken](#decisions-taken).

**See also:** [ADR-0011](0011-configurable-children-via-env.md) (children come from `.env`) ·
[ADR-0012](0012-google-tasks-list-prefix-mapping.md) and
[ADR-0019](0019-weekday-coded-task-list-titles.md) (how a list finds its child) ·
[ADR-0044](0044-task-provider-seam.md) (the task provider seam) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (what a child's screen may show) ·
[ADR-0050](0050-help-and-assistance-on-the-kiosk.md) (the ❓ Aide button) ·
[ADR-0051](0051-multi-language-ui.md) (three languages)

## Context

A new household should get from "I have a NAS" to "my child ticks a task on the wall" without
getting stuck. What exists today, and where it falls short:

| Need | Today | Gap |
|---|---|---|
| "Step 1: start the containers" | In [deploy-on-synology-nas.md](../how-to/deploy-on-synology-nas.md) §3 and [test-locally.md](../how-to/test-locally.md) §4 | No single *getting started* page. And step 1 can't really come first: `compose.yml` bind-mounts `google-api-*.json`, so without those files Docker creates **directories** in their place and the backend fails. Google setup is forced *before* anything is visible. |
| A first screen that says what to do | With no child in `.env`, the kiosk shows a top bar, an empty middle and the version badges | A blank screen. Nothing says "you're halfway, here's the next step". |
| Adding the first child | Only by editing `CHILD_1_*` in `.env` and restarting the backend | Fine for now, but nobody tells you so on screen. |
| The task-list name | A list is assigned only if its title matches `CHILD_N_TASK_LIST_PREFIX` (or `DAY - Name - Label`) | **A list that matches nothing is silently ignored.** The child's column stays empty, no error anywhere. This is the #1 way to get stuck. |
| Finding help later | ADR-0050's ❓ Aide is accepted but not built | Nothing teaches a parent that help lives top-right. |
| Links to spec, docs, GitHub | Doc-as-code pages served by Admin (`:9999/doc-as-code-*`); GitHub only from the README | Not on the kiosk. |

## Decision (proposed)

Three kiosk **states**, decided from data the backend already has, plus one new read-only
endpoint and one new doc page.

### 1. One getting-started page: `docs/how-to/get-started.md`

The single entry point, linked first from the README. Each step ends with **"How to check it
worked"** and **"If it didn't"**:

| Step | What | Check it worked |
|---|---|---|
| 1 | **Start the containers** — locally (`docker compose up -d`) or on the NAS (`sudo docker compose up -d`). Works with an empty `.env` (see §5). | Open `http://<host>:12345` → the **Welcome** screen (screenshot 1) |
| 2 | **Google account**: create the OAuth client, generate the token (moved from the two existing how-tos, which then link here) | Welcome checklist: "Google connected ✅" |
| 3 | **Add your first child** in `.env` — the example uses `John`: `CHILD_1_NAME=John`, `CHILD_1_TASK_LIST_PREFIX=John` — and restart the backend | Kiosk switches to John's column (screenshot 2) |
| 4 | **Create the task list in Google Tasks** named `MON - John - Morning` (or `John - Chores`), add one task | John's column shows the task (screenshot 3). If not: the column itself says why (§3) |
| 5 | **Tick it on the kiosk** | Coin + GIF; the task shows completed in Google Tasks |
| 6 | **Where help lives from now on**: ❓ top right (screenshots 4–6) | — |
| 7 | Optional modules, one line each, linking the existing `enable-*.md` | Each module's card in ❓ Aide → Modules |

A **troubleshooting table** at the end, symptom → cause → fix, starting with "my child's column
is empty".

### 2. Welcome state (no child configured, or nothing working yet)

Shown when `/config` returns **zero children**. Full screen, in the household language:

- **Title:** "Welcome to Kids-TaDa 👋"
- **Three big buttons across the top**, each with a QR code (the kiosk is a touchscreen; a parent
  reads it on their phone):
  - 📐 **Specifications as code** → `:9999/doc-as-code-specifications/`
  - 🏗️ **Documentation as code** → `:9999/doc-as-code-architecture/`
  - 🐙 **GitHub: contribute, report an issue** → `github.com/rbrackma/kids-tada` (and `/issues`)
- **Below: "Next steps"**, the get-started checklist with a **live ✅ / ⏳ / ❌** per step, read
  from §4, each with a one-line "what to do" and a QR to that step in `get-started.md`.

The doc pages open in the kiosk's own viewer (the one ADR-0050's Documentation tab needs anyway);
GitHub only as a QR, since the kiosk must never lead off to the web (ADR-0049).

Once a child exists, the welcome screen goes away for good. Its content stays reachable from
❓ Aide → **Getting started**.

### 3. "Configured, but no tasks" — the column explains itself

The fix for the silent-ignore problem. When a child has **zero matching lists**, their column
shows a diagnostic card instead of an empty list:

> **No Google Tasks list found for John.**
> A list must be named `John - …` or `MON - John - …`.
> Lists in this Google account: `Groceries`, `Jon - Chores` ← *closest match*, `Work`
> → Rename one in Google Tasks. This screen refreshes within a minute.

And distinct messages for the other failure points, each a different cause:

| Shown | Cause |
|---|---|
| Google token missing / expired / revoked | Token file absent or refresh fails |
| Tasks API not enabled | 403 from Google |
| Lists found, but none for today | Weekday code (`MON`…) doesn't include today — "this list shows on Monday" |
| List found, it has no tasks | Says so, rather than looking broken |

Child-reachability (ADR-0049): list **titles** only, no task content of other lists, no tokens,
no paths. Shown only while the column would otherwise be empty. Admin gets the same diagnostic,
permanently, under Modules → Google Tasks.

### 4. `GET /setup/status` — one read-only endpoint behind §2 and §3

```json
{
  "children": 1,
  "google": [{ "token": "account1", "state": "ok" }],
  "per_child": [{
    "id": "child1", "name": "John", "match_rule": "John",
    "matched_lists": [], "lists_seen": ["Groceries", "Jon - Chores", "Work"],
    "closest": "Jon - Chores", "state": "no_matching_list"
  }]
}
```

Built on the existing `map_task_lists_to_children` / `_list_matches_child` in
`gtasks_sync.py` — the diagnostic uses the **same** matching code, so it can't disagree with
what the kiosk does. Cached ~60 s so the welcome screen polling doesn't hit Google every time.

### 5. Containers start before Google is set up

So step 1 really is step 1:

- `.env.example` ships with **no** `CHILD_N_*` block active (commented example for John).
- The `google-api-*.json` bind mounts move to a `./secrets/` **folder** mount, so a missing file
  doesn't become a directory and the backend starts with zero children.
- The backend logs, at startup, one line per child: lists matched, or the same diagnostic as §3.

### 6. Help after setup: ❓ Aide, plus a one-time pointer

Builds ADR-0050's ❓ Aide (top right, next to ⚙️), with a fourth tab **Getting started** (the
§2 checklist, still live). After the first child appears, the kiosk shows **once** a small
banner with an arrow toward ❓: *"Help, modules and docs live here →"* — dismissed on tap,
remembered on the kiosk.

### 7. Screenshots, not GIFs

Six static images in `docs/how-to/assets/get-started/`, **WebP, ~1280 px wide, < 80 KB each**
(< 500 KB in total), generated by a script against a demo `.env` with a child named John — so
they're reproducible and contain no real names:

1. Welcome screen, empty
2. Welcome checklist after Google is connected
3. John's column with the "no list found" diagnostic
4. John's column with his first task
5. The ❓ pointer banner, arrow to top right
6. ❓ Aide open on **Getting started**

The README's "Getting started" section shows 1 and 4 side by side; the guide shows all six in
order, as the "how help works" walkthrough.

## Consequences

- A new household is never facing a blank screen: either the welcome checklist or a column
  telling them what's wrong.
- The list-naming rule is explained at the moment it bites, with the actual list names.
- `get-started.md` becomes the one place to keep in step; the NAS and local how-tos shrink to
  their platform-specific parts.
- Costs: one endpoint, two kiosk components, three-language texts (translated-texts skill),
  a compose change that existing NAS installs must follow once (migration note).
- ADR-0050 gets built as part of this, or before it.

## Decisions taken

The household's answers to the questions this ADR asked when proposed (2026-12-19):

1. **The GitHub button shows now**, while the repository is still private. A non-collaborator
   gets a 404 until the repository is open-sourced; the button is right from that day on.
2. **Demo mode, yes.** `DEMO_MODE=true` in `.env` adds a demo child, *John*, served by a built-in
   sample task provider (ADR-0044's step 2) — no Google account needed. It shows only while no
   real child is configured, so a forgotten `DEMO_MODE=true` can't mix sample tasks into a real
   household.
3. **List titles show on the kiosk** (§3), child-reachable, because that's where a parent
   debugs. Only while the column would otherwise be empty.
4. **This first.** ❓ Aide comes with this ADR holding one tab, **Getting started**; ADR-0050's
   Modules, Documentation and "Ask an AI" tabs join it later.

## Demo mode is off unless asked for (2026-12-24)

`DEMO_MODE` is `false` without a line in `.env`: a new household meets the Welcome screen and its checklist, not a child it
doesn't know. `DEMO_MODE=true` brings John back.

## Four steps, child first (2026-12-24)

The checklist and the guide now read: start the containers, **add your first child**, **add the task lists**, tick the
first task. Google Tasks was a step of its own, marked optional, before there was anybody to make a list for. It is now
one of the two ways to do step 3, next to lists kept in Kids-TaDa's own database
([ADR-0063](0063-lists-managed-in-kids-tada-google-tasks-optional.md)). A Google connection that fails is explained
there, for the child it concerns. The table in §1 shows the first version.

## Implementation notes

What shipped, and where it differs from the sketch above:

- **Backend.** `DEMO_MODE` and `SECRETS_DIR` in `app/core/config.py`, with `resolve_secret_file`
  (a bare file name is also looked for in `secrets/`). `DemoTaskProvider` and
  `ProviderSetupError` in `app/services/task_provider.py`. `diagnose_child_setup` /
  `diagnose_lists` in `app/services/gtasks_sync.py`, reusing `_list_matches_child`.
  `GET /children/{id}/tasks` carries `setup` only when there is no task; `GET /setup/status`
  (`app/api/setup.py`) serves the checklist, cached 60 s. `/config` carries `demo`.
- **States.** `token_missing`, `token_invalid` (a refresh Google refuses), `api_disabled` (403),
  `unreachable`, `no_matching_list`, `no_list_today`, and `ok` with no task ("the list has
  none today"). A missing token or a refused refresh no longer fails the tasks request: the
  column explains it. A network or Google 5xx error still fails it, so the kiosk keeps its cache.
- **Kiosk.** `frontend/apps/screen/src/Onboarding.tsx`. The doc-as-code tiles open the pages
  in a full-screen viewer on the kiosk; GitHub refuses to be framed, so its tile is a QR code
  (to `CONTRIBUTING.md`). The pointer to ❓ is remembered in `localStorage`
  (`help_pointer_seen`, outside the `kiosk_cache_*` keys the error boundary clears). In demo
  mode the Welcome screen gives way to John's column with a banner whose **Next steps** opens
  ❓ Help.
- **Compose.** `./secrets:/app/secrets` replaces the per-file mounts; existing installs move
  their files once ([migrate-nas-deployment.md](../how-to/migrate-nas-deployment.md)).
- **❓ Help sits at the very top right** of the kiosk's top bar, apart from the centred buttons,
  not next to the ⚙️ as ADR-0050 sketched: that's where the household wanted it, and where the
  one-time pointer can point.
- **Screenshots** are taken against `scripts/onboarding_demo_backend.py` (scenarios `welcome`,
  `demo`, `no-list`, `first-task`: a made-up household and a fake Google, never the real `.env`),
  also in `.claude/launch.json` as `onboarding-*`. Six WebP files, 164 KB in all.
- **Not built yet:** the same diagnosis in Admin (Modules → Google Tasks). The kiosk and
  `GET /setup/status` cover it for now.
- **Docs.** [get-started.md](../how-to/get-started.md), [CONTRIBUTING.md](../../CONTRIBUTING.md),
  six screenshots in `docs/how-to/assets/get-started/`.

