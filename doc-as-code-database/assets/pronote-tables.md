<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### school_logins

A child's Pronote login, entered in Admin.

🔒 **Encrypted:** `username`, `password`. Unreadable without the key, `secrets/pronote/database.key`.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text | identifies the row |
| `connected` | False after « Déconnecter » | yes / no |  |
| `username` | The identifiant, scrambled | scrambled text | 🔒 encrypted, can be empty |
| `password` | The password, scrambled | scrambled text | 🔒 encrypted, can be empty |
| `url` | The school's Pronote address | text |  |
| `type_user` | Child's or parent's account | text |  |

### school_years

One school year. Past years are kept.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `label` | `2026-2027`, or what a parent called it | text | unique |
| `starts_on` | First day | date |  |
| `ends_on` | Last day | date |  |
| `is_active` | True for the current one | yes / no |  |

### subjects

One subject of a school year, with its colour on the kiosk.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `school_year_id` | Its school year | number | → [school_years](#table-pronote-school_years) |
| `name` | Its name in Pronote | text |  |
| `display_name` | The name a parent gave it | text |  |
| `color` | Its colour | text |  |

### homework

One homework item from Pronote.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Pronote's own id | text | identifies the row, → [homework_completions](#table-backend-homework_completions) |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `school_year_id` | Its school year | number | → [school_years](#table-pronote-school_years) |
| `subject_id` | Its subject | number | → [subjects](#table-pronote-subjects) |
| `description` | What to do | long text |  |
| `links` | Web links the teacher gave | list | can be empty |
| `due_date` | The day it is due | date |  |
| `done` | Ticked on the kiosk | yes / no |  |
| `remote_done` | Ticked in Pronote | yes / no |  |
| `push_pending` | True while the tick waits to be sent to Pronote | yes / no |  |
| `completed_at` | When it was ticked | date and time | can be empty |
| `last_seen_at` | Last time Pronote still listed it | date and time |  |
| `updated_at` | Last change | date and time |  |

### lessons

One hour of the timetable.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Pronote's own id | text | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `subject_id` | Its subject | number | → [subjects](#table-pronote-subjects) |
| `day` | Which day | date |  |
| `start` | Start | date and time |  |
| `end` | End | date and time |  |
| `room` | Room | text |  |
| `teacher` | Teacher's name | text |  |
| `canceled` | True when cancelled | yes / no |  |

### grades

One grade from Pronote.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Pronote's own id | text | identifies the row, → [grade_acknowledgements](#table-backend-grade_acknowledgements) |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `subject_id` | Its subject | number | → [subjects](#table-pronote-subjects) |
| `grade_value` | The grade | decimal |  |
| `out_of` | On what scale | decimal |  |
| `date` | Its date | date |  |
| `comment` | The teacher's comment | long text |  |

### sync_state

How the last look at the school went, per child.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text | identifies the row |
| `school_class` | The class | text |  |
| `last_run_at` | Last try | date and time | can be empty |
| `last_success_at` | Last time it worked | date and time | can be empty |
| `status` | How it went | text |  |
| `detail` | The error, if any | long text |  |
