"""Run the classifier over real PDFs and show what it would propose, and why.

    python -m app scans/ --config classify.toml --child "lina=Lina Martin"

This is how the rules get tuned: point it at a folder of scans, read the "why" lines,
and add or remove words in classify.toml until the proposals match what a person would
choose. Nothing is moved or written.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from .classifier import Classification, classify
from .extract import extract_text
from .rules import Child, RulesError, load_rules


def _confidence_label(value: float) -> str:
    return "high" if value >= 0.5 else "medium" if value >= 0.3 else "low"


def _pdfs(paths: Sequence[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found.extend(sorted(path.glob("*.pdf")))
        elif path.is_file():
            found.append(path)
        else:
            raise SystemExit(f"{path}: no such file or folder")
    return found


def _parse_child(value: str) -> Child:
    child_id, sep, name = value.partition("=")
    if not sep or not child_id.strip() or not name.strip():
        raise argparse.ArgumentTypeError(
            f"{value!r}: expected ID=Full Name, e.g. lina=Lina Martin"
        )
    return Child(child_id.strip(), (name.strip(),))


def as_dict(path: Path, result: Classification) -> dict:
    return {
        "file": path.name,
        "status": result.status,
        "child": result.child.child_id if result.child else None,
        "subject": result.subject.name if result.subject else None,
        "confidence": round(result.confidence, 2),
        "doc_type": result.doc_type.name if result.doc_type else None,
        "alternatives": [
            {"subject": a.name, "score": round(a.score, 1)} for a in result.alternatives
        ],
        "reasons": result.reasons,
        "text_chars": result.text_chars,
    }


def render(path: Path, result: Classification) -> str:
    child = result.child.child_id if result.child else "-"
    if not result.child and result.child_candidates:
        child = "? (ambiguous)"
    subject = "-"
    if result.subject:
        subject = f"{result.subject.name}  [{_confidence_label(result.confidence)} {result.confidence:.2f}]"
    lines = [
        path.name,
        f"  status:  {result.status}",
        f"  child:   {child}",
        f"  subject: {subject}",
    ]
    if result.doc_type:
        lines.append(f"  type:    {result.doc_type.name}")
    if result.alternatives:
        lines.append(
            "  also:    " + ", ".join(f"{a.name} {a.score:.1f}" for a in result.alternatives)
        )
    for reason in result.reasons:
        lines.append(f"  why:     {reason}")
    if result.status == "no_text":
        lines.append(
            f"  note:    only {result.text_chars} characters of text — not OCR'd, or OCR failed"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="+", type=Path, help="PDF files and/or folders of PDFs")
    parser.add_argument("--config", type=Path, help="classify.toml with children and extra words")
    parser.add_argument(
        "--child",
        action="append",
        default=[],
        type=_parse_child,
        metavar="ID=NAME",
        help="a child, e.g. lina='Lina Martin' (repeatable; adds to the config file's)",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    # Windows consoles default to a legacy code page that cannot print French.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        rules = load_rules(args.config, args.child)
    except RulesError as exc:
        print(f"Rules error: {exc}", file=sys.stderr)
        return 2

    files = _pdfs(args.paths)
    if not files:
        print("No PDF files found.", file=sys.stderr)
        return 1

    results = [(path, classify(extract_text(path), rules)) for path in files]

    if args.json:
        print(json.dumps([as_dict(p, r) for p, r in results], ensure_ascii=False, indent=2))
        return 0

    print("\n\n".join(render(p, r) for p, r in results))
    counts = Counter(r.status for _, r in results)
    print("\n" + ", ".join(f"{n} {status}" for status, n in sorted(counts.items())))
    if not rules.children:
        print(
            "No children configured, so none can be identified. Pass --child ID='Full Name' "
            "or add [[children]] to your config file.",
            file=sys.stderr,
        )
    return 0
