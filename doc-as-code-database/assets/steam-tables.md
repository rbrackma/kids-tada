<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### child_links

Which Steam account is which child's, chosen in Admin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `external_id` | The account's number at Steam; empty once a parent unlinked it | text | can be empty |

### grants

One reward given in Steam.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `reward_id` | The reward this answers: a second try finds it and gives nothing twice | text | identifies the row, → [screen_time_rewards](#table-backend-screen_time_rewards) |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `steamid` | The child's Steam account number | text |  |
| `minutes` | How many minutes | number |  |
| `base_minutes` | The limit just before; empty when there was none | number | can be empty |
| `new_minutes` | The limit afterwards | number | can be empty |
| `expires_at` | When Steam forgets it | date and time | can be empty |
| `method` | `temporary` (today only) or `weekly` | text | can be empty |
| `day_index` | Which weekday was changed | number | can be empty |
| `original_minutes` | That weekday's limit before | number | can be empty |
| `restore_at` | When to put it back | date and time | can be empty |
| `restored_at` | When that was done | date and time | can be empty |
| `granted_at` | When the time was given | date and time |  |

### daily_baselines

The play time shown by Steam at the start of a day: today's is the difference.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `day` | Which day | text | identifies the row |
| `total_seconds` | Total play time, in seconds | number |  |

### game_baselines

The same per game, for Admin's Écran stats. Kept two weeks.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `day` | Which day | text | identifies the row |
| `appid` | The game's number at Steam | number | identifies the row |
| `total_seconds` | Total play time of this game, in seconds | number |  |

### game_names

The games' names, from Steam's public shop.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `appid` | The game's number at Steam | number | identifies the row |
| `name` | Its name | text |  |
