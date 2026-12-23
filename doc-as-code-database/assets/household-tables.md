<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### language_settings

The language of the kiosk and Admin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `language` | `fr`, `en` or `de` | text |  |

### reward_unit_settings

The little picture for a coin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `unit` | `coin`, `star` or `heart` | text |  |

### hidden_history

Entries a parent deleted from a history. They no longer show, but the statistics still count them.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `kind` | Which history | text | identifies the row |
| `item_id` | Which entry | text | identifies the row |
| `hidden_at` | When it was deleted | date and time |  |

### memory_samples

The memory each container uses, noted every few minutes, for the chart in Admin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `taken_at` | When | date and time |  |
| `container` | Which container | text |  |
| `mib` | Memory, in MiB | number |  |
