<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### task_source_settings

Where each child's task lists come from: Google Tasks, or Kids-TaDa itself. One row per child.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The child. `global`: the choice once made for the whole household | text | identifies the row |
| `source` | `google` or `builtin` | text |  |
| `changed_at` | When a parent last switched | date and time | can be empty |

### task_lists

One list of tasks for one child: a section on the kiosk.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Google's own id for a copy, `kt-…` for a list made in Admin | text | identifies the row |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `label` | Its name | text |  |
| `days` | The days it shows, Monday to Sunday: `1111100` is school days | text |  |
| `position` | Order on the screen | number |  |
| `origin` | `builtin`, or a copy of a Google list | text |  |
| `google_title` | The list's title in Google Tasks | text | can be empty |
| `set_aside` | True while Google Tasks is the source and this list waits | yes / no |  |
| `deleted_at` | Set when deleted; the row stays so ticks keep their title | date and time | can be empty |
| `updated_at` | Last change | date and time |  |

### task_items

One task in a list.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Google's own id for a copy, `kt-…` for a task made in Admin | text | identifies the row |
| `list_id` | The list it is in | text | → [task_lists](#table-backend-task_lists) |
| `title` | Its title | text |  |
| `time` | An hour, if it has one: `07:30` | text | can be empty |
| `position` | Order on the screen | number |  |
| `deleted_at` | Set when deleted; the row stays so ticks keep their title | date and time | can be empty |
| `updated_at` | Last change | date and time |  |

### task_occurrences

One task ticked, by one child, on one day. Nothing is written for a task not done yet.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The task's id and the date, so the same task counts once a day | text | identifies the row |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `google_task_id` | The task that was ticked | text | → [task_items](#table-backend-task_items) |
| `occurrence_date` | The day it counts for | date |  |
| `title` | The title that day | text |  |
| `completed_at` | When it was ticked | date and time |  |
| `undone_at` | Set when it was undone; the row stays | date and time | can be empty |

### coin_transactions

Every coin won or spent, one line each, never changed afterwards. A child's balance is the sum.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `task_occurrence_id` | The ticked task that paid, if it was a task. Unique per child: a double tap pays once | text | → [task_occurrences](#table-backend-task_occurrences), can be empty |
| `amount` | Coins, negative when spent or taken back | number |  |
| `reason` | Why: a task, a bonus, a reward, a correction… | text |  |
| `created_at` | When the row was made | date and time |  |

### coin_bonuses

Coins a parent offers. The child taps the card to get them.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `amount` | How many coins | number |  |
| `time_band` | The hour it shows under on the kiosk: `17:00` | text |  |
| `message` | The parent's words for the child | text | can be empty |
| `created_at` | When the row was made | date and time |  |
| `claimed_at` | When the child tapped it | date and time | can be empty |
| `revoked_at` | When a parent took it back | date and time | can be empty |

### rewards

What coins can buy: one line per reward in a child's list.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `title` | Its title | text |  |
| `coin_cost` | Its price | number |  |
| `position` | Order on the screen | number |  |
| `created_at` | When the row was made | date and time |  |
| `redeemed_at` | When it was bought; empty while it is still to win | date and time | can be empty |

### reward_purchases

A reward as it was the day it was bought, so a new price doesn't change history.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `reward_id` | The reward in the list | number | → [rewards](#table-backend-rewards) |
| `owner_id` | Whose list it was in: a child, or the family pot | text |  |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `title` | Its title | text |  |
| `coin_cost` | The price paid | number |  |
| `purchased_at` | When it was bought | date and time |  |
| `undone_at` | Set when it was undone; the row stays | date and time | can be empty |

### task_day_counts

How many tasks a list had on a day, and how many were done, for the statistics.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `list_id` | Which list | text | identifies the row, → [task_lists](#table-backend-task_lists) |
| `day` | Which day | date | identifies the row |
| `label` | The list's name that day | text |  |
| `tasks_total` | Tasks that day | number |  |
| `tasks_done` | Of which done | number |  |
| `updated_at` | Last change | date and time |  |
