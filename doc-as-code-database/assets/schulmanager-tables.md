<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### school_logins

A child's Schulmanager login, entered in Admin.

🔒 **Encrypted:** `email`, `password`. Unreadable without the key, `secrets/schulmanager/database.key`.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text | identifies the row |
| `connected` | False after « Déconnecter » | yes / no |  |
| `email` | The email or username, scrambled | scrambled text | 🔒 encrypted, can be empty |
| `password` | The password, scrambled | scrambled text | 🔒 encrypted, can be empty |
| `student` | Which child of that login | text |  |
| `institution_id` | Which school of that login | number | can be empty |
| `grade_scale` | `noten` (1 to 6) or `punkte` (0 to 15) | text |  |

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
| `school_year_id` | Its school year | number | → [school_years](#table-schulmanager-school_years) |
| `name` | Its name in Schulmanager | text |  |
| `display_name` | The name a parent gave it | text |  |
| `color` | Its colour | text |  |

### homework

One homework item from Schulmanager. Ticks stay in Kids-TaDa.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Schulmanager's own id | text | identifies the row, → [homework_completions](#table-backend-homework_completions) |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `school_year_id` | Its school year | number | → [school_years](#table-schulmanager-school_years) |
| `subject_id` | Its subject | number | → [subjects](#table-schulmanager-subjects) |
| `description` | What to do | long text |  |
| `links` | Web links the teacher gave | list | can be empty |
| `due_date` | The day it is due | date |  |
| `done` | Ticked on the kiosk | yes / no |  |
| `completed_at` | When it was ticked | date and time | can be empty |
| `last_seen_at` | Last time Schulmanager still listed it | date and time |  |
| `updated_at` | Last change | date and time |  |

### lessons

One hour of the timetable.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Schulmanager's own id | text | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `subject_id` | Its subject | number | → [subjects](#table-schulmanager-subjects) |
| `day` | Which day | date |  |
| `start` | Start | date and time |  |
| `end` | End | date and time |  |
| `room` | Room | text |  |
| `teacher` | Teacher's name | text |  |
| `canceled` | True when cancelled | yes / no |  |

### grades

One grade from Schulmanager.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Schulmanager's own id | text | identifies the row, → [grade_acknowledgements](#table-backend-grade_acknowledgements) |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `subject_id` | Its subject | number | → [subjects](#table-schulmanager-subjects) |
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
