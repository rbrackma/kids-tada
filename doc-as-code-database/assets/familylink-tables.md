<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### child_links

Which Family Link account is which child's, chosen in Admin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `external_id` | The account's number at Family Link; empty once a parent unlinked it | text | can be empty |
| `devices` | Names given to devices in an older `.env` | text |  |
| `apps` | Names given to apps in an older `.env` | text |  |

### grants

One reward given in Family Link, and what to put back.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `reward_id` | The reward this answers: a second try finds it and gives nothing twice | text | identifies the row, → [screen_time_rewards](#table-backend-screen_time_rewards) |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `app_package` | The app, when it was for one app | text | can be empty |
| `device_id` | The device, when it was for a whole device | text | can be empty |
| `minutes` | How many minutes | number |  |
| `original_limit_minutes` | The app's limit before; empty when it had none | number | can be empty |
| `restore_at` | When to put it back: midnight | date and time | can be empty |
| `restored_at` | When that was done | date and time | can be empty |
| `granted_at` | When the time was given | date and time |  |

### schedule_snapshots

The last weekly schedule read, shown when Google doesn't answer.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `data` | The schedule, as one text | text |  |
| `synced_at` | When it was read | date and time |  |

### cookie_sessions

How long each Google session lasted. Names of cookies only, never their values.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `started_at` | When it was pasted | date and time |  |
| `source` | Where it came from | text |  |
| `cookie_names` | The cookies' names | text |  |
| `last_ok_at` | Last time Google accepted it | date and time | can be empty |
| `ended_at` | When it stopped | date and time | can be empty |
| `end_reason` | Why | text | can be empty |
| `rotated` | Refreshes Google accepted | number |  |
| `psidts_renewed` | Of which renewed the cookie that matters | number |  |
| `unchanged` | Refreshes that changed nothing | number |  |
| `refused` | Refreshes Google refused | number |  |
| `failed` | Refreshes without an answer | number |  |

### cookie_events

What happened to a session, in order. Kept 90 days.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `session_id` | Which session | number | → [cookie_sessions](#table-familylink-cookie_sessions) |
| `at` | When | date and time |  |
| `kind` | What happened | text |  |
| `detail` | Names of the cookies renewed, never their values | text |  |
