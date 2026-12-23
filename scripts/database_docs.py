#!/usr/bin/env python3
"""Write the database page's diagrams and tables from the code (ADR-0073).

    python scripts/database_docs.py          # rewrite doc-as-code-database/assets/
    python scripts/database_docs.py --check  # exit 1 when they no longer match the code

The schema is read from each project's SQLAlchemy models, as text: nothing is imported, so it
needs no virtualenv and no database. What a table or column is *for* comes from
doc-as-code-database/descriptions.toml; one without a description is an error. The backend's
tests run the check, so a new column can't be added without explaining it here.
"""
from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "doc-as-code-database"
ASSETS = PAGE / "assets"
# A name that sounds like a secret must be encrypted, or be listed here with the reason.
SOUNDS_SECRET = re.compile(r"password|secret|api_key|token|cookie", re.IGNORECASE)
NOT_SECRET = {
    "cookie_names",  # names of cookies, never their values
}


@dataclass
class Column:
    name: str
    type: str
    pk: bool = False
    unique: bool = False
    nullable: bool = False
    fk: str | None = None

    @property
    def encrypted(self) -> bool:
        return self.type == "EncryptedString"


@dataclass
class Table:
    app: str
    name: str
    columns: list[Column] = field(default_factory=list)


def _column(name: str, annotation: ast.expr, call: ast.Call) -> Column:
    column = Column(name, "String", nullable="None" in ast.unparse(annotation))
    for arg in call.args:
        target = arg.func if isinstance(arg, ast.Call) else arg
        if getattr(target, "id", "") == "ForeignKey":
            column.fk = arg.args[0].value
        elif isinstance(target, ast.Name):
            column.type = target.id
    for keyword in call.keywords:
        if keyword.arg in ("primary_key", "unique", "nullable") and isinstance(keyword.value, ast.Constant):
            setattr(column, {"primary_key": "pk"}.get(keyword.arg, keyword.arg), keyword.value.value)
    return column


def read_tables(root: Path = ROOT) -> dict[tuple[str, str], Table]:
    """Every table of every project, keyed by (project, table)."""
    tables: dict[tuple[str, str], Table] = {}
    for app in ["backend", *sorted(f"modules/{p.parent.name}" for p in (root / "modules").glob("*/pyproject.toml"))]:
        for source in sorted((root / app / "app").rglob("*.py")):
            for cls in ast.parse(source.read_text(encoding="utf-8")).body:
                if not isinstance(cls, ast.ClassDef) or "Base" not in [getattr(b, "id", "") for b in cls.bases]:
                    continue
                name = next(
                    n.value.value for n in cls.body
                    if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "__tablename__"
                )
                tables[app, name] = Table(app, name, [
                    _column(n.target.id, n.annotation, n.value)
                    for n in cls.body if isinstance(n, ast.AnnAssign) and isinstance(n.value, ast.Call)
                ])
    return tables


def _links(described: dict, app: str) -> list[tuple[str, str, str, str]]:
    """(column, project, table, words) for each `_links` line."""
    links = []
    for line in described.get("_links", []):
        column, target, words = re.fullmatch(r"(\w+) > (\S+)\.\w+ : (.+)", line).groups()
        other, _, table = target.rpartition(".")
        links.append((column, other.lstrip("@") or app, table, words))
    return links


def _anchor(app: str, table: str) -> str:
    return f"table-{app.removeprefix('modules/')}-{table}"


def problems(tables: dict, text: dict) -> list[str]:
    """What descriptions.toml misses, or still has although the code dropped it."""
    found = []
    listed = {(group["app"], name) for group in text["group"] for name in group["tables"]}
    for key in sorted(set(tables) - listed):
        found.append(f"{key[0]}: table {key[1]} is in no [[group]]")
    for key in sorted(listed - set(tables)):
        found.append(f"{key[0]}: table {key[1]} no longer exists")
    for (app, name), table in tables.items():
        described = text["table"].get(app, {}).get(name, {})
        if "_about" not in described:
            found.append(f"{app}: table {name} has no _about")
        names = {c.name for c in table.columns}
        found += [f"{app}: {name}.{c} has no description" for c in sorted(names - set(described) - set(text["common"]))]
        found += [f"{app}: {name}.{c} no longer exists" for c in sorted(set(described) - names - {"_about", "_links"})]
        for column, other, target, _ in _links(described, app):
            if column not in names or (other, target) not in tables:
                found.append(f"{app}: {name} has a link to nowhere ({column} > {other} {target})")
        for column in table.columns:
            if SOUNDS_SECRET.search(column.name) and not column.encrypted and column.name not in NOT_SECRET:
                found.append(f"{app}: {name}.{column.name} sounds like a secret and isn't encrypted")
    return found


def _diagram(group: dict, tables: dict, text: dict) -> str:
    app = group["app"]
    entities, relations, outside = [], [], {}
    for name in group["tables"]:
        table = tables[app, name]
        links = _links(text["table"][app][name], app)
        linked = {link[0] for link in links}
        rows = []
        for c in table.columns:
            if not (c.pk or c.fk or c.unique or c.encrypted or c.name in linked or c.name == "child_id"):
                continue
            keys = ", ".join(k for k, on in (("PK", c.pk), ("FK", c.fk or c.name in linked), ("UK", c.unique)) if on)
            kind = "encrypted" if c.encrypted else c.type
            rows.append(f"    {kind} {c.name}" + (f" {keys}" if keys else ""))
        entities.append("\n".join([f"  {name} {{", *rows, "  }"]))
        for c in table.columns:
            if c.fk:
                ends = "|o--o{" if c.nullable else "||--o{"
                relations.append(f'  {c.fk.split(".")[0]} {ends} {name} : "{c.name}"')
        for column, other, target, words in links:
            keys = [c.name for c in table.columns if c.pk]
            ends = "o|..o|" if keys == [column] else "||..o{"
            relations.append(f'  {target if other == app else "other_" + target} {ends} {name} : "{words}"')
            if other != app or target not in group["tables"]:
                alias = target if other == app else f"other_{target}"
                where = "" if other == app else f" ({other.removeprefix('modules/')} database)"
                outside[alias] = f'  {alias}["{target}{where}"] {{\n    String id PK\n  }}'
    return "\n".join([
        "erDiagram",
        "%% Written by scripts/database_docs.py from the models: change those, not this file.",
        f"%% Tables of: {group['title']}. Only the columns that link, identify or are encrypted;",
        f"%% all of them are in {group['id']}-tables.md.",
        *entities, *outside.values(), *relations, "",
    ])


def _tables_md(group: dict, tables: dict, text: dict) -> str:
    app = group["app"]
    out = ["<!-- Written by scripts/database_docs.py from the models: change those or descriptions.toml. -->"]
    for name in group["tables"]:
        table, described = tables[app, name], text["table"][app][name]
        encrypted = [f"`{c.name}`" for c in table.columns if c.encrypted]
        out += ["", f"### {name}", "", described["_about"], ""]
        if encrypted:
            out += [(f"🔒 **Encrypted:** {', '.join(encrypted)}. Unreadable without the key, "
                    f"`{text['database'][app]['key']}`."), ""]
        links = {c: (other, target) for c, other, target, _ in _links(described, app)}
        out += ["| Column | What it holds | Kind | Notes |", "|---|---|---|---|"]
        for c in table.columns:
            notes = ["🔒 encrypted"] if c.encrypted else []
            notes += ["identifies the row"] if c.pk else []
            target = (app, c.fk.split(".")[0]) if c.fk else links.get(c.name)
            if target:
                notes.append(f"→ [{target[1]}](#{_anchor(*target)})")
            notes += ["unique"] if c.unique else []
            notes += ["can be empty"] if c.nullable else []
            meaning = described.get(c.name) or text["common"][c.name]
            kind = {"EncryptedString": "scrambled text", "String": "text", "Text": "long text", "JSON": "list",
                    "Integer": "number", "BigInteger": "number", "Float": "decimal", "Boolean": "yes / no",
                    "Date": "date", "DateTime": "date and time"}[c.type]
            out.append(f"| `{c.name}` | {meaning} | {kind} | {', '.join(notes)} |")
    return "\n".join(out) + "\n"


def _overview(text: dict, tables: dict) -> str:
    groups = text["group"]
    home = {(g["app"], t): g["id"] for g in groups for t in g["tables"]}
    lines = ["flowchart LR",
             "%% Written by scripts/database_docs.py: every database, and what links them.",
             '  ENV[/".env<br/>the children and their ids"/]']
    for app, database in text["database"].items():
        lines.append(f'  subgraph DB_{app.removeprefix("modules/")}["{database["file"]}"]')
        for g in (g for g in groups if g["app"] == app):
            locked = any(c.encrypted for t in g["tables"] for c in tables[app, t].columns)
            lines.append(f'    G_{g["id"].replace("-", "_")}["{g["title"]}<br/>{len(g["tables"])} tables{" 🔒" if locked else ""}"]')
        lines.append("  end")
    edges: dict[tuple[str, str], str] = {}
    for g in groups:
        for t in g["tables"]:
            for _, other, target, words in _links(text["table"][g["app"]][t], g["app"]):
                if home[other, target] != g["id"]:
                    edges.setdefault((g["id"], home[other, target]), words)
    lines.append("  ENV -.->|child_id, in every database| G_tasks")
    lines += [f'  G_{a.replace("-", "_")} -.->|{words}| G_{b.replace("-", "_")}' for (a, b), words in edges.items()]
    lines += [f'  click G_{g["id"].replace("-", "_")} href "#group-{g["id"]}"' for g in groups]
    return "\n".join(lines) + "\n"


def render(tables: dict, text: dict) -> dict[str, str]:
    files = {"overview-diagram.mmd": _overview(text, tables)}
    index = []
    for group in text["group"]:
        database = text["database"][group["app"]]
        files[f"{group['id']}-diagram.mmd"] = _diagram(group, tables, text)
        files[f"{group['id']}-tables.md"] = _tables_md(group, tables, text)
        index.append({
            "id": group["id"], "title": group["title"], "intro": group["intro"],
            "app": group["app"].removeprefix("modules/"), "file": database["file"], "volume": database["volume"],
            "tables": group["tables"],
        })
    encrypted = [
        {"table": name, "anchor": _anchor(app, name), "columns": [c.name for c in t.columns if c.encrypted],
         "file": text["database"][app]["file"], "volume": text["database"][app]["volume"], "key": text["database"][app]["key"]}
        for (app, name), t in tables.items() if any(c.encrypted for c in t.columns)
    ]
    files["index.json"] = json.dumps({"groups": index, "encrypted": encrypted}, indent=1, ensure_ascii=False) + "\n"
    return files


def main() -> int:
    tables = read_tables()
    text = tomllib.loads((PAGE / "descriptions.toml").read_text(encoding="utf-8"))
    if found := problems(tables, text):
        print("doc-as-code-database/descriptions.toml doesn't match the code:", *found, sep="\n  ")
        return 1
    files = render(tables, text)
    if "--check" in sys.argv:
        stale = [n for n, content in files.items()
                 if not (ASSETS / n).exists() or (ASSETS / n).read_text(encoding="utf-8") != content]
        stale += [p.name for p in ASSETS.iterdir() if p.name not in files]
        if stale:
            print("Out of date, run `python scripts/database_docs.py`:", *sorted(stale), sep="\n  ")
        return 1 if stale else 0
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (ASSETS / name).write_text(content, encoding="utf-8", newline="\n")
    print(f"{len(tables)} tables, {sum(len(t.columns) for t in tables.values())} columns, {len(files)} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
