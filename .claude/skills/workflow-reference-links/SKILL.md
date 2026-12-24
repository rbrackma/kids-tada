---
name: workflow-reference-links
description: Use whenever you link to a GitHub Actions workflow (.github/workflows/*.yml) from documentation — README, docs/**, a Source column in a mermaid-*-table.md, or an HTML page — or rename a workflow that is linked. Every link to the file is followed by a link to its runs.
---

# Links to a workflow come in pairs

A reader wants two things: what the workflow does, and whether it ran. So a link to the file is
always followed by one to its runs, separated by ` · `:

```markdown
[wf-1-tests.yml](https://github.com/rbrackma/kids-tada/blob/main/.github/workflows/wf-1-tests.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-1-tests.yml)
```

| Link | Address |
|---|---|
| The file | `https://github.com/rbrackma/kids-tada/blob/main/.github/workflows/<filename>` |
| Its runs | `https://github.com/rbrackma/kids-tada/actions/workflows/<filename>` |

In `README.md` and `docs/`, the file's link may be relative (`../../.github/workflows/wf-1-tests.yml`),
as the other links there are. The runs have no relative address.

## Where

- **Tables**, such as the Source column of a `mermaid-*-table.md`: every row that links a workflow.
- **Text in `.md` files**: wherever the filename is a link. Several times in one section: the pair
  the first time is enough.
- **HTML pages**: a second `<a>` right after the first.

## Where not

- **`click` in a `.mmd` diagram** takes one address: the file. Its row in the table has both.
- **A filename that isn't a link** can stay plain.
- **Links already there**: complete the ones in the part you are changing, not the whole
  repository in passing.

## Check

- [ ] Both addresses end in the same filename, and that file exists in `.github/workflows/`.
- [ ] No link to the runs without the file's link before it.
- [ ] After renaming a workflow: `grep -rn "<old filename>" README.md docs doc-as-code-*` finds nothing out of date.
