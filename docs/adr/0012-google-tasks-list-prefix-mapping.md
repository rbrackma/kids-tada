# ADR-0012: Google Tasks List-Prefix Mapping

**Date:** 2026-09-05
**Status:** Accepted

## Context

Google Tasks is independent of Google Calendar. The server needs a human-readable way to assign task lists from a Google account to configured children without storing opaque Google task-list IDs.

## Decision

Google Tasks is the source of task definitions and completion status. Each child configures `CHILD_N_TASK_LIST_PREFIX`; a task list is assigned only when its title starts with that non-empty prefix. For example, `CHILD_1_TASK_LIST_PREFIX=Child 1 - ` maps `Child 1 - Chores` to child 1.

The server queries each unique OAuth token once per sync cycle, then maps that account's lists to all configured children sharing the token. When a child completes a mapped task, the server marks that remote Google Task completed.

## Consequences

- Parents organize tasks in Google Tasks lists whose titles retain the configured prefix.
- A child display name can change without renaming task lists.
- Empty prefixes match no lists, preventing accidental cross-child assignment.
- Existing OAuth tokens must be re-authorized with `https://www.googleapis.com/auth/tasks`.

**Amended by [ADR-0019](0019-weekday-coded-task-list-titles.md):** a list title
following the "DAYCODE - Childname - Label" convention is matched by the
child-name segment (case-insensitive), same as before; the plain-prefix
`startswith` rule described here remains the fallback for lists not yet
renamed to that convention.