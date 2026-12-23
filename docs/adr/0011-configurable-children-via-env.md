# ADR-0011: Configurable Children via Environment Variables

**Date:** 2026-08-31
**Status:** Superseded by [ADR-0078](0078-settings-in-admin-not-in-env.md): children are added in Admin
**Supersedes context from:** ADR-0004 (children configured via `CHILD_N_*` vars, not hardcoded)

## Context

The original codebase hardcoded two children in:
- `backend/app/core/config.py` (per-child calendar identifiers)
- `backend/app/services/gtasks_sync.py` (`sync_all` called for configured accounts)
- Frontend components (static children list and a fixed child-ID union)

This made adding, removing, or renaming a child a code change. The system should support any number of children configured without touching source files.

## Decision

Children are defined entirely via numbered environment variable blocks:

```dotenv
CHILD_1_ID=child1
CHILD_1_NAME=Alice
CHILD_1_TASK_LIST_PREFIX=Alice - 
CHILD_1_COLOR=#f6bf26

CHILD_2_ID=child2
CHILD_2_NAME=Bob
CHILD_2_TASK_LIST_PREFIX=Bob - 
CHILD_2_COLOR=#4285f4
```

`CHILD_N_ID` is the URL-safe slug used in API paths and the database. `CHILD_N_NAME` is the display name shown in the UI — it lives only in `.env` and is never tracked in source control.

**Backend:** `pydantic-settings` loads the blocks via `extra="allow"` and `model_post_init` iterates `CHILD_1_*`, `CHILD_2_*`, … until the sequence breaks. Children are exposed as `settings.children: list[ChildConfig]`.

**API:** `GET /config` returns `[{"id", "name", "color"}]` — task-list prefixes are never exposed to the frontend.

**Frontend:** Both Screen and Admin apps fetch `GET /config` on mount and render one column / card per child dynamically.

## Consequences

- Adding a child requires only a new `CHILD_N_*` block in `.env` and restarting the backend.
- Removing a child requires deleting its block and restarting.
- No child names appear in tracked source files; all PII stays in `.env`.
- The screen layout scales to any number of columns (each gets equal width).
- Task-list prefixes remain server-side only — never sent to the browser.
