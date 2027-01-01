<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### household_children

The children, added and edited in Admin (Système → Enfants). Every other table knows them by `id` only.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | `child1`, `child2`…, never used twice | text | identifies the row |
| `name` | The name on the kiosk | text |  |
| `color` | The child's colour | text |  |
| `coin_pool` | Whether their coins go to the family pot | yes / no |  |
| `task_list_prefix` | How the names of their Google lists start | text |  |
| `google_file` | Which file in `secrets/` opens their Google Tasks; the name only | text |  |
| `position` | Order on the screen | number |  |
| `removed_at` | Set when a parent removed the child; everything about them stays | date and time | can be empty |

### hidden_from_main_screen

The children a parent took off the main kiosk (Système → Enfants). Only the display: their tasks, coins and history go on.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child; no row means shown | text | identifies the row |

### household_settings

The coins, the homework window and the school module, changed in Admin. One row.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | text | identifies the row |
| `default_coin_value` | Coins for a task | number |  |
| `homework_coin_value` | Coins for a piece of homework | number |  |
| `grade_coin_value` | Coins for a good grade | number |  |
| `document_filing_coins` | Coins for filing a scan under a school subject | number |  |
| `homework_base_horizon_days` | How many days of homework always show | number |  |
| `homework_max_extra_days` | How many more days a child may look ahead | number |  |
| `school_module` | `pronote` or `schulmanager` | text |  |

### child_confirm_delays

Strict mode, for each child: the wait before a task they tapped can be confirmed on the kiosk (Système → Enfants).

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child | text | identifies the row |
| `enabled` | Whether the kiosk asks | yes / no |  |
| `seconds` | The wait; kept while it is off | number |  |

### confirm_delay_settings

Strict mode as it was for the whole household. Not written any more: what a child without a line in `child_confirm_delays` still has.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `enabled` | Whether the kiosk asks | yes / no |  |
| `seconds` | The wait; kept while it is off | number |  |

### year_review_card_settings

The kiosk's year in review, from 25 December to 6 January.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `enabled` | Whether the kiosk shows it | yes / no |  |

### language_settings

The language of the kiosk and Admin.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `language` | `fr`, `en`, `de` or `nl` | text |  |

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

The memory each container uses, noted every few minutes, for the charts in Admin. After 90 days they become `memory_hours`.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `taken_at` | When | date and time |  |
| `container` | Which container | text |  |
| `mib` | Memory, in MiB | number |  |

### memory_hours

Memory figures older than 90 days: one line per hour instead of six.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `container` | Which container | text | identifies the row |
| `hour` | Start of the hour (UTC) | date and time | identifies the row |
| `lowest_mib` | Lowest of the hour, in MiB | number |  |
| `average_mib` | Average of the hour, in MiB | number |  |
| `highest_mib` | Highest of the hour, in MiB | number |  |

### memory_settings

How long measurements are kept: memory and disk space.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | `global` for the memory, `disk` for the disk space; no line means 90 days | text | identifies the row |
| `keep_days` | Days; older figures are deleted | number |  |

### disk_days

How much space each part takes on the NAS's disk, one figure a day (ADR-0086).

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `day` | Which day | date | identifies the row |
| `container` | Which container, or `nas` for the disk itself | text | identifies the row |
| `item` | A database file's name, `files` (the rest of its data folder), `gifs`, `exports` (offline copies), `program` (the container itself), or the disk's `free` and `total` | text | identifies the row |
| `bytes` | How many bytes, at the last measurement of that day | number |  |

### admin_code

The optional 6-digit code of Admin. No line: no code.

🔒 **Encrypted:** `code_hash`. Unreadable without the key, `secrets/database.key`.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always `global`: one line for the household | text | identifies the row |
| `code_hash` | A fingerprint of the code, scrambled as well. The code can't be read back | scrambled text | 🔒 encrypted |
| `failures` | Wrong codes in a row | number |  |
| `wait_until` | After five of them: no code is tried before this time | date and time | can be empty |

### admin_devices

The devices that gave the code, so that it is asked only once.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `fingerprint` | A fingerprint of the random value in the device's cookie | text | identifies the row |
| `last_seen` | When this device last opened Admin; forgotten after 400 days | date and time |  |

### kept_sign_ins

The switched-off modules whose saved sign-in a parent chose to keep (ADR-0089). Never the sign-in.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `container` | The module's container | text | identifies the row |
| `kept_at` | When | date and time |  |
