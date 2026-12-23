<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### countdowns

One countdown: a Super stop or a Super j'écoute.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child; empty when it is for everybody | text | can be empty |
| `pool` | True when it is for everybody, on the family pot | yes / no |  |
| `label` | What the child must do | text |  |
| `duration_seconds` | How long, in seconds | number |  |
| `penalty_coins` | Coins at stake | number |  |
| `started_at` | When it started | date and time |  |
| `acknowledged_at` | When the child answered in time | date and time | can be empty |
| `penalty_applied_at` | When coins were taken | date and time | can be empty |
| `penalty_source` | `timeout` (too late) or `enforced` (a parent decided) | text | can be empty |
| `cancelled_at` | When a parent stopped it | date and time | can be empty |
| `superseded_at` | No longer used | date and time | can be empty |
| `mode` | `stop` or `listen` | text | can be empty |
| `source` | Started from the `kiosk` or from `admin` | text | can be empty |
| `listen_tasks` | The tasks to tick before the end (Super j'écoute) | long text | can be empty |
| `extra_tasks` | Tasks a parent typed in for this time only | long text | can be empty |
| `applied_penalty_coins` | What it cost in the end | number | can be empty |

### super_stop_options

The things to stop that a parent prepared for a child: one tap on the kiosk.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `label` | Its name | text |  |
| `created_at` | When the row was made | date and time |  |

### super_hero_disabled_children

Children for whom the kiosk doesn't offer the superheroes. No line means offered.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |

### super_hero_image_choices

Which superhero picture a child sees. No line means the usual one.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `mode` | `stop` or `listen` | text | identifies the row |
| `image` | The picture's name, or `none` | text |  |

### gif_candidates

One GIF downloaded for one child. A refused one keeps its line, so it never comes back.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `giphy_id` | Giphy's own id | text |  |
| `child_id` | Which child, by their id (`child1`…), never the name | text |  |
| `keyword` | The search that found it | text |  |
| `title` | Its title | text |  |
| `status` | `pending`, `approved` or `discarded` | text |  |
| `downloaded_at` | When it was downloaded | date and time |  |
| `decided_at` | When a parent decided | date and time | can be empty |

### child_settings

What to search on Giphy for a child.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by their id (`child1`…), never the name | text | identifies the row |
| `giphy_keywords` | The search words | text |  |

### gif_settings

How many approved GIFs are kept at most.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `max_kept` | The limit | number |  |

### gif_download_settings

How many new GIFs one download brings.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `per_child` | GIFs per child | number |  |

### giphy_connection

The household's Giphy key, pasted in Admin.

🔒 **Encrypted:** `api_key`. Unreadable without the key, `secrets/database.key`.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `api_key` | The key, scrambled. No page or endpoint ever returns it | scrambled text | 🔒 encrypted |
| `refused` | True when Giphy no longer accepts it | yes / no |  |

### giphy_pause

A line here means a parent switched Giphy off for now. The key stays.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `paused_at` | Since when | date and time |  |
