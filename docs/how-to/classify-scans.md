# Classify scans (keyword rules)

This runs the document classifier over your scanned PDFs and shows what it would propose
for each — the **child**, the **subject**, the kind of document — and, more importantly,
**why**. It only reads; nothing is moved, renamed or written.

This is the command-line way to **tune the rules against your own documents**. For everyday
use, edit them in **Admin → onglet Scans → 🗂️ Classement des scans** instead
([how](enable-scanning.md#tuning-the-rules-in-admin)): it stores your edits in the running
classifier and shows their effect on recent scans immediately. This tool is still useful to try
a batch of copied scans on a PC without touching the NAS, and a `classify.toml` accepts exactly
the same settings.

Related reading:

- [ADR-0031](../adr/0031-rule-based-document-classification.md) — how it decides, and what is and is not built
- [Enable scanning](enable-scanning.md) — where the PDFs come from

---

## Before you start

- **Python 3.11 or newer** on the machine you run this on (your PC is fine — the PDFs never
  need to leave your home network).
- **A handful of real scans, ideally 15–20**, in a mix: a few subjects, more than one child,
  and at least one letter from school. Copy them from the NAS share (`\\nas\scans`) to a
  folder on your PC, for example `C:\scans-test`.

## 1. Install

From the repository root:

```powershell
cd modules\classify
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

On macOS or Linux, use `python3 -m venv .venv` and `.venv/bin/python` instead.

## 2. Run it on your scans

```powershell
.\.venv\Scripts\python.exe -m app C:\scans-test --child "lina=Lina Martin" --child "jade=Jade Martin"
```

`--child` takes `id=Full Name`. Use the same `id` you use for that child elsewhere in
kids-tada (`CHILD_N_ID`), so it will line up later. You can pass a whole folder or
individual files, and `--json` gives machine-readable output.

Each document gets a block like this:

```
2026-09-20_12-09-11.pdf
  status:  ready
  child:   lina
  subject: Mathématiques  [high 0.75]
  type:    Contrôle
  why:     child lina: 'Lina Martin' (reversed), 'lina', 'martin'
  why:     Mathématiques: 'mathématiques' (en-tête), 'équation' (en-tête), 'triangle' (en-tête)
```

| Line | Meaning |
|---|---|
| `status` | What still needs a person — see the table below |
| `child` | Chosen only on a clear name match. `-` means none, `? (ambiguous)` means several matched and none clearly won |
| `subject` | The best-scoring category, with a rough confidence |
| `also` | Runners-up. A close second is a warning that the document is mixed |
| `type` | *Contrôle*, *Corrigé*, *Leçon*, *Exercices*… — informational for now |
| `why` | **The words that produced the decision.** `(en-tête)` means it appeared in the first lines and counted double; `x3` means it appeared three times |

| Status | Meaning |
|---|---|
| `ready` | A child and a subject were both found |
| `needs_child` | Subject found, but no child could be told — a parent will have to say whose it is |
| `needs_subject` | Child found, no subject with enough evidence |
| `needs_review` | Neither |
| `no_text` | Nothing readable: OCR was off or failed, or the file is not a valid PDF |

> **The confidence labels are a first guess.** `high`, `medium` and `low` have not been
> calibrated on real documents; treat them as a way to sort, not as probabilities. Judge
> the tool by whether the *subject* is right, not by the label.

## 3. Tune it

The loop is: **for each document, decide what you would have chosen, compare, and fix the
words when they disagree.**

1. Write down what you would choose for each scan (child and subject) before looking at the output.
2. Run the tool and compare.
3. For every miss, read the `why` and `also` lines. Usually it is one of:
   - **No subject found** — the document uses vocabulary the built-ins do not have. Add a few words.
   - **The wrong subject won** — a generic word is pulling it. Add a stronger word to the right subject, or use `replace` to drop the built-in list.
   - **No child found** — the name is not on the page, or OCR misread it. Add a nickname or the way it is actually printed.
4. Put your changes in a `classify.toml` and pass it with `--config`.

```powershell
.\.venv\Scripts\python.exe -m app C:\scans-test --config classify.toml
```

### The `classify.toml` file

Every part is optional. Words are written in normal French; accents, capitals, hyphens
and a plural `-s` are ignored when matching.

```toml
# Who the children are. Any nickname counts as a first name. Names given here and on the
# command line are merged by id.
[[children]]
id = "lina"
names = ["Lina Martin", "Lili"]

[[children]]
id = "jade"
names = ["Jade Martin", "Jaja"]

# A hard rule instead of name-matching: every document goes to this child. At most one
# child can have this set.
# [[children]]
# id = "jade"
# forced = true

# Add words to a built-in subject: it keeps its existing words and gains these.
#   "strong"   = the subject's own name and abbreviations; worth 3 each
#   "keywords" = vocabulary that suggests it; worth 1 each
[subjects."Mathématiques"]
keywords = ["théorème de Pythagore", "sinus", "cosinus"]
remove = ["volume"]     # drop a built-in word that misleads (accents and capitals are ignored)

# A subject the built-ins do not have.
[subjects."Chorale"]
strong = ["chorale"]
keywords = ["répétition", "concert"]

# Throw away a built-in subject's words and use only these.
[subjects."EPS"]
replace = true
strong = ["eps", "sport"]
keywords = ["natation", "course"]

# A language class is also recognised from the language of the page itself. That works
# for English, Spanish and German ("en", "es", "de") — anything else is rejected, since
# it could never take effect.
[subjects."Anglais"]
language = "en"
```

A **misspelled key or section is an error**, not silently ignored — if you typo
`keywrods`, the tool stops and says so, rather than letting you tune rules that never
take effect.

### Things worth knowing when tuning

- **Prefer distinctive words.** Matching is whole-word only, so `ion` will not fire inside "question" — but a short word that is common in everyday French still adds noise.
- **The title matters most.** A word in the first 400 characters counts double, so a subject named in the header is decisive.
- **Do not add a word to every subject.** A word that appears in several subjects' documents (`énergie` is physics *and* SVT) makes both closer and lowers confidence. That is the tool being honest.
- **Watch the ambiguous ones.** A document that is two subjects at once (a maths problem about physics) is legitimately a person's call. The `also:` line is what you would show the child to choose from.

## Limits

- It needs the **OCR text layer** the scan module adds. A PDF without one is `no_text`.
- It reads **printed text**. Handwriting, including a handwritten name, usually is not recognised, so the document ends up unassigned.
- It only looks at the **first three pages**.
- The built-in words are for a **French collège** and are untuned. Expect to edit them.
