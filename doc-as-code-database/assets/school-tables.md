<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### homework_completions

One homework item a child ticked on the kiosk.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The homework's id, from the school module | text | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `subject` | School subject, copied so the history stays readable | text |  |
| `due_date` | The day it is due | date |  |
| `coins_awarded` | Coins paid by the last tick | number |  |
| `ahead_of_horizon` | True when done in advance, which pays more | yes / no |  |
| `completed_at` | When it was ticked | date and time |  |
| `undone_at` | Set when it was undone; the row stays | date and time | can be empty |
| `times_awarded` | How often it has paid, so that ticking again and again doesn't | number |  |

### grade_acknowledgements

One grade a child has seen and tapped.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The grade's id, from the school module | text | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `subject` | School subject, copied so the history stays readable | text |  |
| `grade_value` | The grade | decimal |  |
| `out_of` | On what scale | decimal |  |
| `coins_awarded` | Coins paid | number |  |
| `acknowledged_at` | When it was tapped | date and time |  |

### document_filing_awards

One scanned document a child was paid for filing.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The document's id, from the sorting module | text | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `folder` | Where it was filed | text |  |
| `coins_awarded` | Coins paid | number |  |
| `awarded_at` | When it paid | date and time |  |

### homework_settings

Extra coins for homework done in advance.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `ahead_bonus_coins` | How many | number |  |

### grade_settings

Which grades the kiosk shows and pays for.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `scale_max` | The best grade | decimal |  |
| `scale_worst` | The worst grade | decimal | can be empty |
| `coin_threshold_min` | Start of the range that pays | decimal |  |
| `coin_threshold_max` | End of it | decimal |  |
