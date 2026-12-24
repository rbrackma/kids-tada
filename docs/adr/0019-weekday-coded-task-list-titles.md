# ADR-0019: Weekday-Coded Task List Titles, No More Repeated Hour

**Date:** 2026-09-09
**Status:** Accepted

## Context

The "Childname - HH:MM - Freetext" list-title convention (introduced ad hoc,
referenced in `backend/app/utils.py::parse_list_title`'s docstring and in
`frontend/apps/screen/src/App.tsx`'s timeline comments, but never itself
documented in an ADR) let a parent group tasks into a Google Tasks list and
give that list one shared clock time, shown as the section header on both the
kiosk and Admin. Two problems surfaced with real use:

1. **No way to say "this routine only runs some days."** Every list ran every
   day of the week — there was no way to express "homework list only on
   school days" or "no chores on Wednesday" without either manually pausing
   tasks in Google Tasks or leaving irrelevant tasks visible on days they
   don't apply.
2. **The `HH:MM` segment repeated information Google Tasks can't actually
   store per task.** Google's own Task resource has no time-of-day field
   (ADR-0009 already established this for individual tasks); the list title
   was carrying that information instead, once per list. In practice this
   meant re-typing a time into every list's *title* to get one clock label —
   more ceremony than value, since a task's own title can still carry a
   precise time via `extract_time_hint` when one genuinely matters (e.g. "Se
   coucher à 19h25").

Separately, a list whose title didn't parse under the old convention (an
older list, or a typo) was silently treated as unlabelled/unscheduled with no
feedback to the parent — nothing in the kiosk or Admin ever explained *why* a
list wasn't behaving as expected or what to rename it to.

## Decision

Replace the list-title convention with **"DAYCODE - Childname - Label"**:

- `DAYCODE` is exactly 7 characters, one per weekday from **Monday through
  Sunday**, in order. Each position is either that day's initial — accepted
  in **French** (`L M M J V S D` — Lundi Mardi Mercredi Jeudi Vendredi Samedi
  Dimanche) or **English** (`M T W T F S S` — Monday Tuesday Wednesday
  Thursday Friday Saturday Sunday), case-insensitive — to mark the list
  active that day, or `-` to mark it inactive. Example: `LM-JV--` (or
  `MT-TF--` in English) is active Monday, Tuesday, Thursday, Friday.
- `Childname` and `Label` are unchanged from the old convention (child-name
  segment matched trimmed/case-insensitive; label is free text, can itself
  contain " - ").
- **The `HH:MM` segment is gone.** A list carries no time of day any more —
  only which child it belongs to, which days it's active, and its freetext
  label. A task's own title is still the only source of a displayed time
  (`extract_time_hint`, unchanged).

Implementation (`backend/app/utils.py`):
- `parse_day_code(code)` parses a 7-character code into the set of active
  weekday indices (`0`=Monday..`6`=Sunday, matching `date.weekday()`), or
  `None` if malformed.
- `parse_list_title(title)` now returns `(child_name, active_weekdays,
  label)` instead of `(child_name, "HH:MM", label)`.
- `diagnose_list_title(title, child_name)` explains *why* a list (already
  matched to that child some other way) doesn't comply, and returns a
  ready-to-paste compliant suggestion — reusing the old label/hour when it
  can tell what the parent meant (an old `HH:MM`-convention title, an old
  bare-prefix title, or an attempted-but-malformed day-code).

Runtime behavior (`backend/app/services/gtasks_sync.py`):
- `fetch_tasks_for_children` skips a DAYCODE-convention list's tasks entirely
  on a day its code doesn't mark active — Google Tasks has no per-list "which
  days" field of its own, so this filtering happens here, against the
  household's configured local date (`settings.timezone`).
- A list that **doesn't** parse under the new convention (pre-ADR-0019, or a
  malformed attempt) keeps matching via the older prefix/name fallback
  (`_list_matches_child`, unchanged) and keeps showing **every day**, exactly
  as before — there's no day information to filter by. Nothing stops working
  the moment this ships; it just stops gaining day-filtering until renamed.

Compliance surfacing (`GET /children/{id}/tasks`, `TasksResponse.list_issues`):
- Every matched-but-non-compliant list (i.e. `parse_list_title` returned
  `None` for a list matched via the fallback) is reported as one
  `{list_title, reason, suggestion}` entry, computed by
  `app/services/tasks.py::_list_issues` from `diagnose_list_title` over
  `gtasks_sync.fetch_task_lists_for_token` (a cheap, tasks-free `tasklists()`
  fetch — one extra lightweight API call per poll, traded for not having to
  thread issue-collection through the tasks fetch itself).
- **Kiosk** (`frontend/apps/screen/src/App.tsx`): a plain, deliberately vague
  nudge at the bottom of the affected child's panel — "⚠️ Demande à un parent
  de vérifier tes tâches" — no technical detail, since the child can't act on
  it anyway.
- **Admin** (`frontend/apps/admin/src/App.tsx`): an explicit banner at the
  top of the page, one entry per non-compliant list, showing the exact
  current title, why it doesn't comply, and the exact suggested replacement
  title to paste into Google Tasks.

Because list scheduling no longer carries a time, the kiosk's and Admin's
task-section grouping changed from "group by the list's declared clock time"
to **"group by the list itself"** (keyed by the Google Tasks list's own id,
now exposed as `section_id` on `TaskOut`, replacing the removed
`section_time`) — two different lists can otherwise share an identical
freetext label (e.g. two different day-codes both labelled "Devoirs") and
must not merge into one section. The kiosk's clock-driven
active/upcoming/overdue *section* highlighting and its timeline rail are
removed along with it (there's no section-level time left to drive them);
a task's own individually-timed title still marks it "upcoming" until its
time arrives, same as before at the task level. *Changed 2026-12-24: it no longer does. A task
with a time looks like every other task still to do, with its time on the card; dimmed, it
looked as if it couldn't be ticked, although it always could.*

## Consequences

- A parent can scope a routine to specific weekdays (school-day homework,
  no-chores Sunday, etc.) by editing one list title, no code changes.
- One fewer field to keep in sync by hand: a list's title no longer needs an
  hour re-typed into it; a task's own title remains the one place a precise
  time can still live.
- Pre-ADR-0019 lists (old `HH:MM` convention or bare prefix) keep working
  unchanged — matched every day, no day filtering — while a visible nudge
  (kiosk + Admin) tells the parent exactly what to rename them to. Nothing
  breaks on upgrade; day-filtering is opt-in by renaming.
- `TaskOut.section_time` is removed from the API (`TasksResponse`); any
  external consumer relying on it would need `section_id` instead — none
  exists outside this repo's own two frontend apps, both updated here.
- The kiosk no longer shows a "which part of the day is it" chronological
  rail or amber "overdue" section styling, since list scheduling is now
  day-granularity, not time-granularity. A parent who wants time-of-day
  cues can still rely on a task's own title-embedded time.
- `fetch_task_lists_for_token` costs one extra `tasklists().list()` call per
  `GET /children/{id}/tasks` request on top of the one already made inside
  `fetch_tasks_for_token` — accepted as cheap (list metadata only, a handful
  of rows) for the simplicity of not threading compliance-checking through
  the tasks fetch itself.
