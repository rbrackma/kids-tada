<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### documents

One scan: what it seems to be, and where it went.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Made from the file's name | text | identifies the row, → [document_filing_awards](#table-backend-document_filing_awards) |
| `filename` | The PDF's name | text |  |
| `state` | Waiting, filed, gone or in the bin | text |  |
| `status` | How sure the sorting is | text |  |
| `child_id` | Which child it seems to be for | text | can be empty |
| `child_manual` | True when a parent chose the child | yes / no |  |
| `subject` | The subject proposed | text | can be empty |
| `confidence` | How sure, from 0 to 1 | decimal |  |
| `doc_type` | Homework, test, letter… | text | can be empty |
| `alternatives` | Other subjects it could be | list |  |
| `reasons` | The words that led there | list |  |
| `text_chars` | How much text the scan holds | number |  |
| `scanned_at` | When it was scanned | date and time |  |
| `classified_at` | When it was sorted | date and time |  |
| `filed_subject` | Where the child filed it | text | can be empty |
| `filed_path` | The file's place | text | can be empty |
| `filed_at` | When it was filed | date and time | can be empty |

### document_hints

Words that help a child recognise a waiting document.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The document's id | text | identifies the row, → [documents](#table-classify-documents) |
| `topics` | The words | list |  |

### rule_overrides

A parent's changes to the sorting rules.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always 1 | number | identifies the row |
| `data` | The rules, as one text | list |  |
| `updated_at` | Last change | date and time |  |

### course_overrides

Which folder a subject goes to, when a parent changed it.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | Always 1 | number | identifies the row |
| `data` | The folders per child and subject, as one text | list |  |
| `updated_at` | Last change | date and time |  |
