# ADR-0044: A Task Provider Seam — Google Tasks Behind an Interface First, a Container Only When It Earns One

**Date:** 2026-09-22
**Status:** Proposed — nothing here is built. It records a question that was asked, what the code
actually looks like today, and the order in which the answer should be carried out.

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the provider pattern this would
follow) · [ADR-0003](0003-task-completion-state-separation.md) (completion and coins are ours, never
Google's) · [ADR-0008](0008-server-side-permission-enforcement.md) (ownership is checked server-side) ·
[ADR-0012](0012-google-tasks-list-prefix-mapping.md) and
[ADR-0019](0019-weekday-coded-task-list-titles.md) (how lists map to children and to weekdays) ·
[ADR-0018](0018-one-way-google-tasks-completion-mirror.md) (the write-back) ·
[ADR-0043](0043-admin-modules-panel-and-tabs.md) (where a new container would show up)

## Context

The question: every other integration in this project is a module with a contract and one
implementation — the school's homework system is a container behind a small HTTP contract, with Pronote as
its first implementation ([ADR-0022](0022-pluggable-homework-provider-module.md)), and scanning,
classification and storage follow the same pattern. **Should tasks be too, with Google Tasks as the first
implementation?** Tasks are the heart of the kiosk, and they are the one integration that is *not* behind a
seam.

What the code does today (`backend/app/services/gtasks_sync.py`, `tasks.py`, `utils.py`, `core/config.py`):

- **Google's shape runs through the core.** A task is a Google dict (`id`, `title`, `status`) that the
  adapter decorates with `_list_label` and `_list_id`. `services/tasks.py` calls Google functions directly
  (`_all_google_tasks`, `_mirror_to_google(…, patch_fn)`) and derives its own key from Google's id
  (`make_occurrence_id(task["id"], date)`). Nothing in the core can be tested without the Google client
  being mocked (`tests` patch `gtasks_sync.build`).
- **Domain rules are encoded as Google conventions.** *Which days a list is active* is a weekday code in
  the **list title** (`LM-JV-- - Lina - En se levant le matin`, ADR-0019), and that filtering happens inside the Google
  fetch, which skips the list on the wrong day. *The time of day* is parsed out of the **task title**
  (`extract_time_hint`, ADR-0009). Both are real concepts of this system that only exist because Google
  Tasks has no field for them.
- **Secrets live in the backend.** Each child has `CHILD_N_TASK_LIST_PREFIX`, `CHILD_N_CREDENTIALS_FILE`
  and `CHILD_N_TOKEN_FILE`; several children can share one Google account (`group_children_by_token`);
  the credentials and token files are mounted into the backend container. Everywhere else the rule is that a
  module holds only the secrets it needs (the scanner and the classifier hold none, the Pronote module holds
  Pronote's). The backend holds Google's, plus the household's coins.
- **Tasks are read live, every time, with no cache.** Each poll by the kiosk *or* the Admin builds a
  client, lists the task lists, lists the tasks of each matching list, and then lists the task lists a
  *second* time for the list-title warnings. Every completion re-fetches everything to check the task
  belongs to that child (ADR-0008). The setting `gtasks_sync_interval_seconds` and `sync_all()` suggest a
  background sync was once planned; `sync_all` fetches and discards, nothing schedules it, and the
  setting is read by nothing — dead code.
- **What is ours is already separate.** Completion state, the coin ledger, idempotency and undo are in our
  database (ADR-0003, ADR-0005, ADR-0014). Google supplies titles and ownership, and receives a one-way,
  best-effort mirror of completions (ADR-0018). That separation is what makes a seam possible at all.

## Options

| | What | Verdict |
|---|---|---|
| **A** | Leave it as it is | Works, but every future change to tasks stays Google-shaped, and the dead sync code and double list call stay |
| **B** | A `TaskProvider` interface **inside the backend**, Google behind it, no new container | Cheap, no deployment change, and it forces the contract to exist |
| **C** | Extract Google Tasks into its own container now | Moves the secrets out, but adds a network hop and a failure domain to the kiosk's main screen, and only one implementation exists to design the contract from |
| **D** | B, then a **second implementation**, then extract if it earns it | Recommended |

## Decision (proposed)

**Do B now, and treat C as a later step with explicit conditions — not as the goal.**

### The seam

What the backend needs from a task source, and nothing Google-specific:

```
list_tasks(child_id, day)  -> [ProviderTask]     # already the tasks for THAT day
ProviderTask               = { id, title, section_label, start_hint: "HH:MM" | None }
complete(child_id, task_id)                      # best-effort mirror; may be a no-op
reopen(child_id, task_id)                        # best-effort mirror; may be a no-op
diagnostics(child_id)      -> [Issue]            # e.g. list-title warnings; empty for others
health()
```

- **`day` is the provider's business.** Today's weekday filtering moves into the Google implementation
  (it keeps parsing `DAYCODE`); another implementation would have a real field for it.
- **`id` must be stable across days**, because the backend builds the occurrence id from it. Google's
  recurring-by-list model already gives that; any other provider has to as well.
- **What stays in the backend, unchanged:** occurrences, the coin ledger, idempotency, undo, the
  ownership check (a task belongs to the child if `list_tasks` says so), and the Google-mirror *policy*
  (best-effort, never blocks a completion).
- **What moves behind it:** `gtasks_sync.py`, the `CHILD_N_*` Google fields, the credentials and token
  handling, and `parse_list_title` / `extract_time_hint` as the Google implementation's private
  conventions.

### Step 1 — the seam, in process (no behaviour change)

Introduce the interface, move `gtasks_sync` behind a `GoogleTasksProvider`, make `services/tasks.py` talk
only to the interface, replace the `googleapiclient` mocks in the tests with a small fake provider, and
delete `sync_all`, the unused setting and the `TODO`. The existing task tests are the safety net: they pin
the visible behaviour, so the step is done when they pass unchanged. A short-lived cache in front of
`list_tasks` (tens of seconds) and dropping the duplicate `tasklists` call become possible here and are
**separate, measurable** follow-ups.

### Step 2 — a second implementation, before any extraction

A **built-in provider**, where tasks are defined in the Admin (a *Tâches* sub-tab of the main module) with
real fields for weekdays, time and section, and stored in our database. It is worth building for its own
sake — a household without Google could use Kids Tada — and it is the only honest way to find out whether
the interface is right: a contract designed from one implementation is that implementation's shape with a
new name. It also becomes the default and the test double. It needs its own ADR.

### Step 3 — extract only if a condition is met

Turn the Google implementation into a container (`kids-tada-tasks-google`, following
`kids-tada-<role>-<technology>`, [ADR-0035](0035-container-and-volume-naming.md)) **only if**:

1. **the secrets rule matters enough** — the household wants the Google credentials out of the backend,
   as the Pronote credentials are; or
2. **isolation is wanted** — Google's latency, quota or outages should not be able to slow the backend; or
3. **a third provider** makes the in-process interface a burden.

If it happens, the contract is the interface above as HTTP (`GET /tasks?child=&day=`,
`POST /tasks/{id}/complete|reopen`, `GET /health`), the child list comes from the backend's `/config`
([ADR-0032](0032-classify-service-and-filing.md)), and — because Step 2 exists — the module would be
**optional**: a household on the built-in provider would not run it. That is a much better place to be than
today's, where the backend cannot start usefully without Google.

## Consequences

**Good**

- The core stops knowing what Google Tasks looks like; the schedule and time-of-day rules are named as what
  they are.
- Tasks become testable without a Google client, and a Google outage becomes something the backend can
  choose how to handle (cache, degrade) in one place.
- The dead sync code and the duplicate API call are removed rather than carried.
- A household without Google becomes possible, and the Admin's status panel would list the container like
  any other module.

**Costs and risks**

- **Tasks are the critical path.** Unlike homework, a module here cannot be "off by default": the kiosk's
  main screen depends on it. Extracting too early adds a hop and a failure domain to the one thing that must
  never be blank. That is the reason Step 3 is conditional, and why Step 1 keeps everything in process.
- **A cache changes a guarantee.** Today a task deleted in Google stops being completable at once, because
  every completion re-reads Google. With a cache, that becomes "within the cache lifetime". Acceptable for a
  chores list, but it is a behaviour change and must be chosen, not slipped in.
- **The interface may be wrong.** Designed from Google alone it will be Google-shaped; that is the argument
  for Step 2 before Step 3, and for treating the interface as provisional until then.
- **Per-child, per-account configuration is real.** Two children on one Google account and a third on
  another is a working setup today. Whatever the seam is, it must keep supporting it, and moving the
  `CHILD_N_*` fields out of the backend's settings needs a migration story for existing `.env` files
  (settled in the extraction ADR, not here).
- **The built-in provider is a product decision**, not just plumbing: an Admin editor for tasks is new UI
  and new data, and Google would no longer be the only source of truth about what a child's day contains.
- **Nothing here has been measured.** The claims about calls per poll come from reading the code, not from
  a trace against Google.
