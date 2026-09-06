---
applyTo: "**/*-diagram.mmd"
---

# Mermaid Flowchart → Companion Table Sync

Whenever a `*-diagram.mmd` file is edited, the companion `*-table.md` **must be updated
in the same commit**. This rule is mandatory — diagram and table must never drift apart.

## Checklist on every .mmd edit

1. **Node changes** — if any node number, label, or subgraph assignment changed, update
   the matching rows in the companion `-table.md` (same step number, same subgraph badge).

2. **Group (subgraph) badges** — every row in the companion table must have a correctly
   coloured `<span>` badge in the `Group (subgraph)` column matching the palette:
   - A → `background:#e8f4ea; border:1px solid #2a7d46; color:#1a4d2e`
   - B → `background:#f3e8fc; border:1px solid #7b2a8f; color:#4a1a6b`
   - C → `background:#fdf6e3; border:1px solid #c08a13; color:#7a5010`
   - D → `background:#e8f0fc; border:1px solid #2a5f8f; color:#1a3a6b`
   - E → `background:#fce8e8; border:1px solid #8f2a2a; color:#6b1a1a`

3. **Click anchors** — every `click NODE href "#prefix-stepN"` directive in the `.mmd`
   must have a matching `id="prefix-stepN"` row in the companion table. Renumbering
   nodes means renumbering both the `click` directives and the table rows.

4. **Subgraph style lines** — the `.mmd` must end with `style <ID> fill:…,stroke:…`
   lines for every subgraph, using the palette above (no `color:` on subgraph lines).

## Badge HTML pattern

```html
<span style="display:inline-block;padding:0.1rem 0.45rem;border-radius:4px;font-size:0.78em;font-weight:600;background:FILL;border:1px solid STROKE;color:TEXT">A: Label</span>
```

See `.github/instructions/mermaid-architecture-diagrams.instructions.md` for the full
authoring checklist.
