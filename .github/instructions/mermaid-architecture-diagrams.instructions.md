---
applyTo: "**/*.md,**/*.html"
---

# Mermaid Architecture Diagrams

> Full rules also in `.kiro/steering/mermaid-architecture-diagrams.md` (Kiro always-on).
> This file makes the same rules available to GitHub Copilot.

How we build the clickable pipeline/architecture diagrams in this repo. Follow these
rules exactly so diagrams stay consistent and the runtime shell keeps working.

**Single source of truth:** the diagram lives in a `.mmd` file (raw Mermaid code with
a `%%` comment header — no fenced block). The HTML page is only a shell. Never hardcode
diagram or table markup in the HTML. To change a diagram, edit the `.mmd` file only.

## File naming convention

All Mermaid diagram and table files in this repository **must** follow this naming pattern:

| File type | Pattern | Example |
|---|---|---|
| Mermaid diagram | `mermaid-<name>-diagram.mmd` | `mermaid-system-architecture-diagram.mmd` |
| Companion table | `mermaid-<name>-table.md` | `mermaid-system-architecture-table.md` |

Rules:
- Use kebab-case for `<name>`
- Diagram files always end in `-diagram.mmd`
- Table files always end in `-table.md`
- Never use generic names like `diagram.mmd` or `table.md`
- Keep diagram and table names in sync (same `<name>` stem)

> ⚠️ When adding a new diagram file, both the `.mmd` and its companion `-table.md`
> must follow this convention. Flag non-conforming names before merging.

---

## Required comment header (mandatory on every .mmd file)

Every `.mmd` file **must** follow this exact structure:

1. **First line:** the diagram type declaration (e.g. `flowchart TD`, `classDiagram`, `sequenceDiagram`)
2. **Immediately after:** the structured `%%` comment header
3. **Then:** the rest of the diagram code

> ⚠️ GitHub renders `.mmd` files natively using Mermaid. Mermaid requires the diagram type
> to be the very first line — any `%%` comment appearing before it will corrupt the render.
> The HTML page loader strips the `%%` header before passing to Mermaid, but GitHub's
> native preview does not. Always put the diagram type first.

Required structure:

```
<diagramType>
%% ============================================================
%% Diagram : <human-readable diagram name>
%% Page    : <relative path to HTML page>  (<#sectionAnchor>)
%% Rendered : <full GitHub Pages URL with #anchor>
%% Table   : <companion table filename>
%% ============================================================
%%
%% What this diagram shows:
%%   <2-4 lines describing the purpose and logic of the diagram>
%%
%% Subgraphs:
%%   A: <name>  — <one-line description>
%%   B: <name>  — <one-line description>
%%   (one line per subgraph)
%%
%% Source:
%%   <source file or repo the diagram was derived from>
%%
%% ⚠ Keep in sync: node numbers, click anchors (#<prefix>-stepN)
%%   and rows in <table-filename> must match 1:1.
%%   Update all files in the same commit when nodes change.
%% ============================================================

<diagram body>
```

Rules:
- `%%` is the only comment syntax in Mermaid — no `//`, `#`, or `<!-- -->`
- The **diagram type declaration must be line 1** — never put `%%` comments before it
- The `%%` comment header must come **immediately after** the diagram type, before any diagram body
- `Rendered` URL uses the `REPO_BASE_URL` from `.env`: `https://curly-adventure-y7emj4w.pages.github.io`
- The `⚠ Keep in sync` warning is mandatory — it prevents the diagram/table from drifting apart
- Do NOT add `%%` comments inline with diagram syntax — only use them in the header block

> ⚠️ If a `.mmd` file is missing the comment header or any required field, add it
> before merging.

---

## Golden rules

1. Edit the `.mmd` file, never the HTML shell.
2. Always renumber — every node label, `click "#stepN"` anchor, and table row — when nodes change.
3. Keep diagram and detail table in sync. Update all three files in one commit.
4. Tooltips live in the `click` directive, never in the HTML.
5. **When reviewing or editing an HTML page that sources a diagram from a `.mmd` file, always check and apply these rules to that `.mmd` file too** — not just to the HTML shell.

## Node shapes

| Thing                      | Shape      | Syntax                                |
|----------------------------|------------|---------------------------------------|
| Git repo / data store      | Database   | `REPO[(2. Blueprint)]`                |
| Actor / UI / external      | Stadium    | `UI([1. Backstage UI])`               |
| Composition / engine       | Hexagon    | `ENG{{6. Compositor}}`                |
| Pipeline / runner          | Subroutine | `PIPE[[8. Promise Pipeline Runner]]`  |
| Doc reference (📄)          | Stadium    | `DOC([📄])`                            |

## Subgraph naming

Assign each subgraph a capital letter prefix top-to-bottom: **A, B, C, D, …**

```
subgraph INPUTS["A: Inputs — Source of Truth"]
subgraph COMPOSITION["B: Composition Engine"]
subgraph PROMISES["C: Harbor Kratix Promise Pipeline"]
subgraph DEPLOYMENT["D: Deployment"]
```

Intra-subgraph edges go inside the subgraph block. Cross-stage edges go in the top-level body.

## Diagram file naming convention and %% comment header (mandatory)

### Naming convention

All diagram and companion table files **must** follow this naming pattern:

| File type | Pattern | Example |
|---|---|---|
| Mermaid diagram | `mermaid-<descriptor>-diagram.mmd` | `mermaid-system-architecture-diagram.mmd` |
| Companion table | `mermaid-<descriptor>-table.md` | `mermaid-system-architecture-table.md` |

- The `<descriptor>` must be **kebab-case** and describe the diagram's content.
- Diagram files always end in `-diagram.mmd`; table files always end in `-table.md`.
- Keep the `<descriptor>` stem in sync between the `.mmd` and its companion `-table.md`.
- Never use generic names like `diagram.mmd` or `table.md`.

### Mandatory %% header

Every `.mmd` file **must** follow this exact structure — diagram type first, then the comment block:

```
<diagramType>
%% ============================================================
%% Diagram : <human readable diagram name>
%% Page    : <relative path to HTML page>  (#<section anchor id>)
%% Rendered : <full GitHub Pages URL with anchor>
%% Table   : <companion table filename, or "none">
%% ============================================================
%%
%% What this diagram shows:
%%   <2-4 lines of plain text describing what this diagram visualises>
%%
%% Subgraphs:
%%   <A>: <name>  — <what it contains>
%%   (one line per subgraph)
%%
%% Source:
%%   <key source files the diagram was derived from>
%%
%% ⚠ Keep in sync: node numbers, click anchors (#<prefix>-stepN)
%%   and rows in <table>.md must match 1:1.
%%   Update all files in the same commit when nodes change.
%% ============================================================

<diagram body>
```

Rules:
- `%%` is the only comment syntax available in `.mmd` files — no markdown formatting (`//`, `#`, `<!-- -->`)
- **Line 1 must be the diagram type declaration** (e.g. `flowchart TD`, `classDiagram`, `sequenceDiagram`) — GitHub renders `.mmd` files natively and requires this
- The `%%` comment header must come **immediately after** the diagram type declaration, before any diagram body
- The `Rendered` URL uses `https://curly-adventure-y7emj4w.pages.github.io` as the base
- If a diagram has no companion table, write `Table   : none`
- If a diagram is not rendered on any HTML page, write `Page    : none` and `Rendered : none`

Checklist additions:
- [ ] Every `.mmd` file has the diagram type declaration as line 1, followed immediately by the standard `%%` comment header



Every subgraph **must** carry a `style` directive that sets its background fill and border.
This makes each group visually distinct so readers can orient themselves at a glance.

Use the **same colour palette as the node colours** — the subgraph background is a lighter
wash of the same hue, and the border matches the darker node stroke colour. The rule is:
pick the dominant node colour in the subgraph and use it for the subgraph background too.

Recommended palette (matches existing node colours):

| Subgraph letter | Background `fill` | Border `stroke` | Typical use |
|---|---|---|---|
| A | `#e8f4ea` | `#2a7d46` | Inputs / Trigger / Entry / Orchestration |
| B | `#f3e8fc` | `#7b2a8f` | Processing / Step Modules / Components |
| C | `#fdf6e3` | `#c08a13` | Engine / Rendering / Multi-Repo |
| D | `#e8f0fc` | `#2a5f8f` | Output / Data Sources / External Systems |

Apply at the bottom of every `.mmd` file, after all node `style` directives:

```
style A fill:#e8f4ea,stroke:#2a7d46
style B fill:#f3e8fc,stroke:#7b2a8f
style C fill:#fdf6e3,stroke:#c08a13
style D fill:#e8f0fc,stroke:#2a5f8f
```

**Rules:**
- Do NOT add `color:` to subgraph style lines — it has no effect on subgraph labels.
- Every subgraph that appears in the diagram must have a matching `style` line.
- The background colour must visually match (same hue family as) the nodes inside it.
- When a diagram has subgraphs with non-standard names (not A/B/C/D), still apply colours
  using the same palette in letter order.

> ⚠️ If a `.mmd` file has subgraphs but is missing the `style <letter>` lines at the
> bottom, flag it and add the lines before merging.

---

## Group (subgraph) column — coloured badges in detail tables

Every detail table that has a **Group** column **must**:

1. Name the column **`Group (subgraph)`** — not plain `Group`.
2. Replace each plain text group value with a **coloured HTML badge span** that uses the
   same fill/border/text colours as the corresponding subgraph style.

Badge HTML pattern (inline, no wrapping div needed):

```html
<span style="display:inline-block;padding:0.1rem 0.45rem;border-radius:4px;font-size:0.78em;font-weight:600;background:FILL;border:1px solid STROKE;color:TEXT">LABEL</span>
```

Colour mapping (matches subgraph style colours):

| Subgraph | `background` (FILL) | `border` (STROKE) | `color` (TEXT) |
|---|---|---|---|
| A | `#e8f4ea` | `#2a7d46` | `#1a4d2e` |
| B | `#f3e8fc` | `#7b2a8f` | `#4a1a6b` |
| C | `#fdf6e3` | `#c08a13` | `#7a5010` |
| D | `#e8f0fc` | `#2a5f8f` | `#1a3a6b` |

Example for a row in subgraph A:

```markdown
| 1 | TRIGGER | <span style="display:inline-block;padding:0.1rem 0.45rem;border-radius:4px;font-size:0.78em;font-weight:600;background:#e8f4ea;border:1px solid #2a7d46;color:#1a4d2e">A: Trigger</span> | Actor | … |
```

**Rules:**
- The badge label must match the subgraph name exactly (e.g. `A: Orchestration`,
  `B: Step Modules`) — same text as in the `.mmd` subgraph heading.
- Every row in the table must carry a badge — no plain text group values.
- The `marked.js` runtime renderer used on these pages supports inline HTML in markdown
  table cells, so no escaping is needed.
- When adding new rows, copy the badge span from an adjacent same-group row — do not
  rewrite the style attributes by hand.

> ⚠️ If a table has a plain `Group` column or any row with a plain text group value
> (no badge span), rename the column and add badges before merging.



```
subgraph INPUTS["A: Inputs — Source of Truth"]
subgraph COMPOSITION["B: Composition Engine"]
subgraph PROMISES["C: Harbor Kratix Promise Pipeline"]
subgraph DEPLOYMENT["D: Deployment"]
```

Intra-subgraph edges go inside the subgraph block. Cross-stage edges go in the top-level body.

## Colours

| Category            | `fill`    | `stroke`  |
|---------------------|-----------|-----------|
| User Interface      | `#e8f4ea` | `#2a7d46` |
| Source Repositories | `#e8f0fc` | `#2a5f8f` |
| Composition Engine  | `#fdf6e3` | `#c08a13` |
| Harbor Promises     | `#f3e8fc` | `#7b2a8f` |
| Deployment Layer    | `#fce8e8` | `#8f2a2a` |
| Doc reference (📄)  | `#fffbe6` | `#c08a13` |

Always add `color:#213021`.

## Subgraph background colours

Every subgraph **must** have a background fill that makes it visually distinct from
adjacent subgraphs. This helps readers group rows in the companion detail table and
quickly locate a node in the diagram.

Add one `style <SUBGRAPH_ID> fill:#COLOR,stroke:#STROKE` line per subgraph at the
end of the diagram, after all node `style` lines:

| Subgraph order | `fill`    | `stroke`  | Usage |
|----------------|-----------|-----------|-------|
| 1st (A)        | `#e8f4ea` | `#2a7d46` | green tint |
| 2nd (B)        | `#f3e8fc` | `#7b2a8f` | purple tint |
| 3rd (C)        | `#fdf6e3` | `#c08a13` | amber tint |
| 4th (D)        | `#e8f0fc` | `#2a5f8f` | blue tint |
| 5th (E)        | `#fce8e8` | `#8f2a2a` | red tint |

Rules:
- Use the **subgraph ID** (the word before `["label"]`), not the label text.
- Do **not** add `color:` to subgraph style lines — colour applies to nodes only.
- The fill must be **lighter** than the node fill colours so nodes remain prominent.
- When a diagram has fewer than 5 subgraphs, use only the rows you need (A–D for 4, A–C for 3, etc.).

Example (system-architecture.mmd — subgraph IDs are A, B, C, D):
```mermaid
    style A fill:#e8f4ea,stroke:#2a7d46
    style B fill:#f3e8fc,stroke:#7b2a8f
    style C fill:#fdf6e3,stroke:#c08a13
    style D fill:#e8f0fc,stroke:#2a5f8f
```

## Detail table — Group (subgraph) column with coloured badges

Every detail table that has a "Group" column **must**:

1. Name the column **`Group (subgraph)`** (not just `Group`).
2. Wrap every data cell value in a coloured badge `<span>` so readers can visually
   group rows that belong to the same subgraph.

Badge pattern — inline HTML in the Markdown table cell:

```html
<span style="display:inline-block;padding:0.1rem 0.45rem;border-radius:4px;font-size:0.78em;font-weight:600;background:#e8f4ea;border:1px solid #2a7d46;color:#1a4d2e">A: Orchestration</span>
```

Colour mapping (must match the subgraph background colours above):

| Group prefix | `background` | `border`  | `color`   |
|--------------|-------------|-----------|-----------|
| `A:`         | `#e8f4ea`   | `#2a7d46` | `#1a4d2e` |
| `B:`         | `#f3e8fc`   | `#7b2a8f` | `#4a1a6b` |
| `C:`         | `#fdf6e3`   | `#c08a13` | `#7a5010` |
| `D:`         | `#e8f0fc`   | `#2a5f8f` | `#1a3a6b` |
| `E:`         | `#fce8e8`   | `#8f2a2a` | `#6b1a1a` |

Rules:
- Apply to **all data rows** — not the header cell.
- The full group value (e.g. `A: Orchestration`, `B: Step Modules`) goes inside the span.
- Do **not** badge the header cell `Group (subgraph)`.
- If a Group value does not start with A–E, leave it as plain text.

## Arrow numbering

Prefix every edge label: `<SubgraphLetter>.<n>` where n counts arrows leaving that source node.

```
BACKSTAGE -->|A.1 triggers changes| BLUEPRINT
BACKSTAGE -->|A.2 triggers changes| TOPOLOGY
BACKSTAGE -. "A.3 not impl. 1. harbor - backstage ui" .-> ST1
BLUEPRINT -->|A.4 structure input| WINDMILL   ← cross-stage: source is in A
```

## Implementation-status nodes (NOT / PARTIALLY / DONE)

Insert a `Nbis` status node as a waypoint between the actor and its downstream target.

```
ACTOR -. "not impl. N. <actor name lowercase>" .-> STN_BIS
STN_BIS -->|<original outgoing label>| DOWNSTREAM
```

Declare actor first, then `bis` node immediately after. One dotted edge per actor — never duplicate.
Fan out from `bis` when there are multiple targets.

Node labels: `📄 Nbis. NOT impl. — view details` (red `#fdecea`/`#c0392b`) or `📄 Nbis. PARTIAL — view details` (orange `#fdf0e1`/`#e67e22`).

## Layout & width

- ≤ 5 nodes per row. Use `direction TB` or split subgraph if exceeded.
- Subgraphs stack vertically via cross-subgraph edges (`flowchart TB`). No master wrapper subgraph.
- **⚠ CRITICAL:** the last node in each subgraph MUST have an outgoing edge to the first node of the next subgraph. If it doesn't, dagre places subgraphs side by side → unreadable. The `bis` node carries this cross-stage exit edge when present.
- HTML shells that render Mermaid must not stretch the SVG to fill the full panel width. Use a viewport-relative wrapper so node text stays visually aligned with nearby page headings instead of scaling up with the panel.
- Preferred HTML-shell CSS:

```css
.diagram-container .mermaid {
  width: clamp(640px, 72vw, 980px);
  max-width: 100%;
  margin: 0 auto;
}

.diagram-container .mermaid svg {
  width: 100% !important;
  max-width: 100% !important;
  height: auto !important;
  display: block;
  margin: 0 auto;
}
```

- Preferred Mermaid runtime setting in HTML shells:

```js
themeVariables: {
  fontSize: '12px'
}
```
- Do not use `.diagram-container .mermaid { width: 100%; }` unless the page intentionally wants oversized diagram text.

## "How to read this diagram" caption

Every HTML page that renders one of these diagrams must include a reader-facing
caption directly below the diagram (and its legend). The caption mirrors the
authoring conventions above so viewers can decode the diagram without reading
this file. Keep it concise and in sync with the diagram — if shapes, subgraph
letters, or the `Nbis` status colours change, update the caption too.

Canonical wording (adapt the stage names to the actual subgraphs):

> 📐 **How to read this diagram:** The pipeline flows top to bottom through four
> stages, each in its own lettered group — **A: Inputs**, **B: Composition**,
> **C: Promises**, **D: Deployment**.
>
> **Shapes** tell you what each node is:
> - Stadium (rounded) — a UI or external system
> - Hexagon — an engine
> - Subroutine box — a pipeline step
> - Cylinder — a data store or git repo
>
> Each node has a step number, and every **arrow** is labelled by its group
> letter plus order (e.g. A.1, A.2 are the first two arrows in group A).
>
> A 📄 **Nbis chip** marks steps that aren't fully built yet — **red** = not
> implemented, **orange** = partially implemented. Click it to see the current state.

Style: break the text into a short intro, a scannable shape list, and separate
lines for arrow numbering and the status chip — avoid one dense paragraph.

## "Back to diagram" button (diagram-originated jumps)

When a user clicks a diagram node, mermaid jumps them to the matching table row
via the `#<prefix>stepN` anchor. On arrival, drop a small **↑ Back to diagram**
button into that row's **step-number cell, directly under the badge**, so the user
can return to where they came from. Show it **only** on diagram-originated jumps —
not when navigating via the TOC or a deeplink.

After the hash jump lands, run a **second-phase scroll correction**. The first
preference is to place the destination row in the **vertical middle of the viewport**.
If centering that row would scroll the local table heading block out of view, clamp the
correction so the nearest relevant heading above the mounted table in the same panel or
section (normally the local `h2` or `h3`) stays visible. Do not rely on the browser's
default anchor jump alone for final positioning.

This is **mandatory for every detail table that is linked from a diagram node**.
If any Mermaid `click` directive targets rows in a table, that table must be wired so
the landing row can show the **↑ Back to diagram** button. The working reference
pattern is the current-state table on `github-pages-npe-starter/github-page-index.html`
(for example `#cstep6`).

**Every detail table that is targeted by those `click` directives MUST also expose the
Back-to-diagram runtime wiring**: the table mount point must declare `data-md-steprows`,
the rendered rows must receive matching DOM ids, and the page must include the
`initDiagramBackButton` CSS/JS so the destination row can render the **↑ Back to diagram**
button under its step badge.

Detection: on these pages the row hash (`#arch-stepN`, `#step N`, …) is produced
**only** by a diagram-node click, since TOC links target panel ids. With
`securityLevel: 'loose'` mermaid may bind the link via `window.open` rather than a
real `<a>`, so detect the click on the node group (`g.node`) itself — which always
receives the event — and trigger the button on the resulting `hashchange`.

CSS:

```css
.diagram-back-btn {
  display: flex; align-items: center; justify-content: center; gap: 0.25rem;
  width: fit-content; margin: 0.45rem auto 0; padding: 0.2rem 0.55rem;
  font-family: inherit; font-size: 0.68rem; font-weight: 600; line-height: 1.2;
  white-space: nowrap; color: var(--accent-2); background: #f0f7fc;
  border: 1px solid #b8dff0; border-radius: 999px; cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}
.diagram-back-btn:hover, .diagram-back-btn:focus-visible {
  background: var(--accent-2); border-color: var(--accent-2); color: #fff; outline: none;
}
.detail-table td:has(.diagram-back-btn) { text-align: center; }
```

JS (add once per page; replace `arch-step` with the page's `data-md-steprows` prefix):

```js
(function initDiagramBackButton() {
  var BACK_ID = 'diagram-back-btn', sourceNodeEl = null;
  function clearBackButton() { var b = document.getElementById(BACK_ID); if (b) b.remove(); }
  function scrollToSource() {
    var t = sourceNodeEl || document.getElementById('diagramPanel');
    if (t && t.scrollIntoView) t.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  function showBackButtonFor(stepId) {
    clearBackButton();
    var row = document.getElementById(stepId);
    if (!row || !row.cells || !row.cells[0]) return;
    var btn = document.createElement('button');
    btn.id = BACK_ID; btn.type = 'button'; btn.className = 'diagram-back-btn';
    btn.innerHTML = '&#8593; Back to diagram';
    btn.title = 'Return to the node you clicked in the diagram';
    btn.addEventListener('click', function () { scrollToSource(); clearBackButton(); });
    row.cells[0].appendChild(btn);
    alignJumpTarget(row);
  }
  document.addEventListener('click', function (e) {
    if (!e.target || !e.target.closest) return;
    var node = e.target.closest('.diagram-container g.node');
    if (!node) return;
    sourceNodeEl = node;
    setTimeout(function () {
      var m = (window.location.hash || '').match(/^#(arch-step\d+)$/);
      if (m) showBackButtonFor(m[1]);
    }, 80);
  }, true);
  window.addEventListener('hashchange', function () {
    var m = (window.location.hash || '').match(/^#(arch-step\d+)$/);
    if (m) showBackButtonFor(m[1]);
  });
})();
```

`alignJumpTarget(row)` should:
- compute the preferred centered row position
- find the nearest heading above the mounted table in the same panel or section
- clamp the centered position so that heading remains visible when that still keeps the row on screen; otherwise keep the browser's anchor-jump position
- apply the correction with `window.scrollTo()` after the hash jump completes

## Diagram display — sizing cap

On large screens an unconstrained SVG will stretch to the full panel width, making
nodes uncomfortably large and the diagram hard to scan. Cap the rendered diagram at
**860 px wide** so it stays readable at any viewport width while still scaling down
on small screens.

Apply these CSS rules to every HTML page that renders a Mermaid diagram via a
`.diagram-container` mount point:

```css
/* ── Mermaid diagram sizing cap ────────────────────────────────────── */
.diagram-container .mermaid {
  width: 100%;
  max-width: 860px;   /* ← cap: never wider than this on large screens */
  margin: 0 auto;     /* centre the capped diagram in the panel */
}

.diagram-container .mermaid svg {
  width: 100% !important;
  max-width: 860px !important;  /* belt-and-suspenders: SVG itself is also capped */
  height: auto !important;
  display: block;
  margin: 0 auto;
}
```

Keep `flowchart: { useMaxWidth: true }` in the `mermaid.initialize` call — this makes
Mermaid defer to the CSS width, so it scales down on mobile without the cap breaking
anything.

Font size is set once in `mermaid.initialize({ themeVariables: { fontSize: '14px' } })`.
Do **not** set a smaller font just to fit more nodes — instead split the diagram into
additional subgraphs.

> ⚠️ If the panel's `.container` already caps page width (e.g. `max-width: 1080px`),
> the diagram cap is still needed — a 1080 px panel with no diagram cap renders nodes
> nearly as large as the full panel, which is distracting on a wide monitor.

## Authoring checklist

- [ ] Nodes numbered `1..N`; subgraphs prefixed `A:`, `B:`, `C:`, `D:`
- [ ] Arrow labels `A.1`, `B.3` etc.; cross-stage uses source node's letter
- [ ] Every step node has `click ... "#stepN" "…" _self`
- [ ] Status nodes: `Nbis` pattern; `bis` carries the outgoing exit edge; one dotted edge only
- [ ] Every table linked from a diagram node has `data-md-steprows` and can show the `↑ Back to diagram` button on landing
- [ ] All three files edited in the same commit; no markup added to the HTML shell
- [ ] ≤ 5 nodes per row; subgraphs stack top-to-bottom; last-node exit check passes
- [ ] "How to read this diagram" caption present below the diagram and in sync with shapes/colours/subgraph letters
- [ ] "Back to diagram" button wired (`g.node` click + `hashchange`), injected under the step number, shown only on diagram-originated jumps
- [ ] Diagram-originated table jumps run a second-phase scroll correction: center the target row when possible, otherwise keep the nearest local table heading visible
- [ ] `.diagram-container .mermaid` and `.diagram-container .mermaid svg` both have `max-width: 860px` in the page CSS
- [ ] Every subgraph has a `style <letter> fill:…,stroke:…` line at the bottom of the `.mmd` file (no `color:` on subgraph lines)
- [ ] Detail table column is named `Group (subgraph)` — not plain `Group`
- [ ] Every row in the detail table has a coloured badge span in the `Group (subgraph)` cell matching the subgraph's fill/stroke/text colours
- [ ] Every subgraph has a `style <ID> fill:…` line using the subgraph colour palette
- [ ] Detail table column is named `Group (subgraph)`, not `Group`
- [ ] Every Group data cell value is wrapped in the coloured badge `<span>` pattern
- [ ] File named `mermaid-<name>-diagram.mmd` (not a generic name)
- [ ] Companion table named `mermaid-<name>-table.md`
- [ ] Required `%%` comment header present with all 6 fields (Diagram, Page, Rendered, Table, What, Subgraphs, Source, ⚠ sync warning)

---

## Confluence export — clickable diagram nodes must link to table rows

When a page is exported to Confluence by the `pipeline/` package, each Mermaid diagram node
that has a `click` directive is rendered as a clickable draw.io shape whose link targets a
**Confluence anchor macro** in the detail table below it.

### How the anchor chain works

1. **Mermaid source** — every node that has a matching table row carries a `click` directive:
   ```
   click BACKSTAGE href "#step1" "Jump to step 1" _self
   ```
   The `href` value (`#step1`) becomes the Confluence anchor name after stripping the `#`.

2. **Draw.io conversion** — the `diagram_renderer.py` converts each `click` directive to:
   ```xml
   <UserObject label="1. Backstage UI" link="data:confluence/anchor,step1" …>
   ```
   The `data:confluence/anchor,<name>` format is how the draw.io Confluence app resolves
   in-page navigation.

3. **Table anchor injection** — the `page_converter.py` reads the HTML mount point's
   `data-md-steprows` attribute to determine the row ID prefix, then assigns matching
   `id` attributes to each body row before passing the table to `table_converter.py`.
   `table_converter.py` converts those row IDs into Confluence anchor macros:
   ```xml
   <ac:structured-macro ac:name="anchor">
     <ac:parameter ac:name="">step1</ac:parameter>
   </ac:structured-macro>
   ```
   placed at the start of each row's first cell.

### Row ID prefix mapping (from `data-md-steprows`)

| `data-md-steprows` value | Row id format | Mermaid `click` href | Use |
|---|---|---|---|
| `"true"` | `step1`, `step2`, … | `#step1` | Vision / primary table |
| `"current"` | `cstep1`, `cstep2`, … | `#cstep1` | Current-state table |
| `"arch-step"` (or any prefix) | `arch-step1`, … | `#arch-step1` | Architecture page |

### Authoring rule

**Every numbered node in a diagram that has a corresponding row in a detail table MUST
have a `click` directive whose `href` matches the `data-md-steprows` prefix of that table.**

- The click anchor (`#stepN`) and the row number (`N`) must stay in sync.
- When a node is added, removed, or renumbered, update both `diagram.md` and the table in
  the same commit.
- When a new HTML page is added, add `data-md-steprows="<prefix>"` to its table mount point
  and use that same prefix in the Mermaid `click` directives.
- Nodes that have no corresponding table row (e.g. subgraph containers, intermediate nodes)
  must NOT have a `click` directive — they will be rendered non-clickable without error.

### What breaks if the anchors don't match

If a `click` href does not match a `data-md-steprows` prefix, clicking a node in the
Confluence draw.io diagram will fail silently (no navigation) because there is no
matching anchor macro in the page. The GitHub Pages version uses JavaScript `#hash`
navigation which is more forgiving, but the Confluence export depends on exact anchor names.
