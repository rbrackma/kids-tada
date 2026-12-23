<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->

### screen_time_rules

A parent's rule: finish this list, earn this time.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `provider` | `family_link`, `steam` or `family_safety` | text |  |
| `task_list_id` | The list to finish | text | → [task_lists](#table-backend-task_lists) |
| `task_list_label` | Its name, copied | text |  |
| `extra_task_lists` | Other lists that must be finished too | text | can be empty |
| `device` | The device, as a parent reads it | text |  |
| `app` | The app; empty means the whole device | text | can be empty |
| `family_link_device_id` | The device's id at Google | text | can be empty |
| `family_link_app_package` | The app's id at Google | text | can be empty |
| `family_link_app_choices` | The apps the child may choose from | text | can be empty |
| `family_link_offer_whole_device` | True when the whole device is one of the choices | yes / no |  |
| `minutes` | How many minutes | number |  |
| `active` | False when switched off | yes / no |  |
| `bundle_id` | Shared by rules that give one reward in several places | text | can be empty |
| `created_at` | When the row was made | date and time |  |

### screen_time_rewards

Time earned by one rule on one day, from earned to given.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `id` | The row's own number | number | identifies the row |
| `rule_id` | The rule. One reward per rule per day at most | number | → [screen_time_rules](#table-backend-screen_time_rules) |
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text |  |
| `reward_date` | The day it was earned | date |  |
| `provider` | `family_link`, `steam` or `family_safety` | text |  |
| `task_list_id` | The list, copied from the rule | text |  |
| `task_list_label` | Its name, copied | text |  |
| `extra_task_lists` | Other lists, copied | text | can be empty |
| `device` | The device, copied | text |  |
| `app` | The app, copied | text | can be empty |
| `family_link_device_id` | The device's id at Google, copied | text | can be empty |
| `family_link_app_package` | The app the child chose | text | can be empty |
| `family_link_app_choices` | The choices the child had | text | can be empty |
| `family_link_offer_whole_device` | True when the whole device was a choice | yes / no |  |
| `minutes` | How many minutes | number |  |
| `created_at` | When the row was made | date and time |  |
| `claimed_at` | When the child asked for it | date and time | can be empty |
| `granted_at` | When the time was given | date and time | can be empty |
| `revoked_at` | When it was withdrawn: a task was undone | date and time | can be empty |
| `held_reason` | Why a parent has to decide | text | can be empty |
| `bundle_id` | Shared by rewards claimed together | text | can be empty |
| `declined_at` | When a parent said no | date and time | can be empty |

### handed_back_providers

Systems a parent manages in their own app again: Kids-TaDa reads them and changes nothing.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `provider` | `family_link`, `steam` or `family_safety` | text | identifies the row |

### play_time_days

Minutes really played on a day, copied from the module, for the statistics.

| Column | What it holds | Kind | Notes |
|---|---|---|---|
| `child_id` | Which child, by the id in `.env` (`child1`…), never the name | text | identifies the row |
| `provider` | `family_link`, `steam` or `family_safety` | text | identifies the row |
| `day` | Which day | date | identifies the row |
| `minutes` | How many minutes | number |  |
| `updated_at` | Last change | date and time |  |
