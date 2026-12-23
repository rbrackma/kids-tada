<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### child_links

Which Family Safety account is which child's, chosen in Admin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `external_id` | The account's number at Family Safety; empty once a parent unlinked it | text | can be empty |

### grants

One reward given in Family Safety.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `reward_id` | The reward this answers: a second try finds it and gives nothing twice | text | identifies the row, → [screen_time_rewards](#table-backend-screen_time_rewards) |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `minutes` | How many minutes | number |  |
| `method` | `daily`, `window`, or `none` when there was no limit | text |  |
| `base_minutes` | The limit just before | number | can be empty |
| `new_minutes` | The limit afterwards | number | can be empty |
| `expires_at` | When it ends | date and time | can be empty |
| `granted_at` | When the time was given | date and time |  |

### raised_days

A day whose limit was raised and has to be put back after midnight.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `day` | Which day | text | identifies the row |
| `original_minutes` | The limit before | number |  |
| `written` | The limits Kids-TaDa wrote; any other is a parent's own change and stays | text |  |
| `closed_at` | When it was settled | date and time | can be empty |
