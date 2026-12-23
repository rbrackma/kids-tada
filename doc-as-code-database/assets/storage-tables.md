<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### watched_files

One file in a child's folder, as last seen.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text | identifies the row |
| `rel_path` | Its place and name | text | identifies the row |
| `size` | Its size, in bytes | number |  |
| `mtime_ns` | When it was last changed on disk | number |  |
| `first_seen_at` | First seen | date and time |  |
| `last_changed_at` | Last change seen | date and time |  |

### events

A file that appeared, changed or went away: what Admin lists as recent.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `rel_path` | Its place and name | text | → [watched_files](#table-storage-watched_files) |
| `kind` | Appeared, changed or removed | text |  |
| `size` | Its size afterwards | number | can be empty |
| `at` | When | date and time |  |

### baselines

Children whose folder has been read once, so old files aren't announced as new.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text | identifies the row |
| `baselined_at` | When it was first read | date and time |  |
