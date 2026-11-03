# Explore the API: task payloads

The backend is a thin layer over Google Tasks. It reads the live Google Tasks API for the
task list, then transforms that raw data into a child-facing response for the kiosk and
admin UI. This walks through both shapes side by side, for anyone extending the backend
or a module that talks to it.

See [Swagger / OpenAPI](../../README.md#swagger--openapi) in the README for the
interactive docs (Swagger UI, ReDoc, the raw OpenAPI JSON) — this page is about the
*shape* of one specific response, not the full endpoint list.

## Raw Google Tasks response

Example of the upstream payload returned by Google Tasks:

```json
{
  "kind": "tasks#task",
  "id": "abc123",
  "etag": "\"abc123\"",
  "title": "Brush teeth",
  "updated": "2026-09-08T07:10:00.000Z",
  "selfLink": "https://www.googleapis.com/tasks/v1/lists/123/tasks/abc123",
  "status": "needsAction",
  "due": "2026-09-08T00:00:00.000Z"
}
```

This payload is provided by Google and contains the task metadata, but it does not include
our app's child-local completion state, coin balance, or the UI grouping logic used on the
screen.

## App response returned to the screen

The app flattens and enriches the Google data before returning it to the frontend:

```bash
curl http://localhost:8000/children/child1/tasks
```

Example response:

```json
{
  "tasks": [
    {
      "id": "evt_a_2026-09-08",
      "summary": "Brush teeth",
      "completed": false,
      "start_iso": "2026-09-08T07:30:00",
      "section_label": "Morning",
      "section_id": "MTlisttaskslistid123"
    },
    {
      "id": "evt_b_2026-09-08",
      "summary": "Get dressed",
      "completed": true,
      "start_iso": null,
      "section_label": "Morning",
      "section_id": "MTlisttaskslistid123"
    }
  ],
  "coins": 27,
  "coins_gained_today": 4,
  "coins_lost_today": 0,
  "list_issues": []
}
```

The app adds the fields the UI actually needs:

- `completed`: whether this task occurrence has already been completed in our local database
- `start_iso`: a synthetic start time, parsed from the task's own title (e.g. "à 7h30") — `null` when its title carries no time hint; Google Tasks has no time-of-day field of its own
- `section_label`: grouping label, taken from the containing Google Tasks list's title, for example `Morning`
- `section_id`: the containing Google Tasks list's own id — which section a task groups into
- `list_issues`: any Google Tasks lists matched to this child whose title doesn't follow the `DAYCODE - Childname - Label` convention (see [ADR-0019](../adr/0019-weekday-coded-task-list-titles.md)), each as `{list_title, reason, suggestion}`
- `coins`, `coins_gained_today` and `coins_lost_today`: local account totals derived from our own ledger, not from Google — gained/lost are reported separately rather than netted, so a same-day loss (a reward redemption, a countdown penalty) doesn't cancel out what was earned

In short: Google provides the raw task list, while the app layer adds the family-specific
completion and reward logic that the screen renders.
