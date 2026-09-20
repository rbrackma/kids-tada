"""Load the household's `classify.toml` over the built-in categories.

The file is optional. It can name the children (until the backend supplies them),
add words to a built-in category, add a whole new category, or replace a built-in
category's words outright:

    [[children]]
    id = "child1"
    names = ["Lina Martin", "Lili"]     # full name and any nicknames

    [subjects."Mathématiques"]           # extends the built-in category
    keywords = ["théorème de Pythagore"]

    [subjects."Chorale"]                 # a category the built-ins do not have
    strong = ["chorale"]

    [subjects."EPS"]
    replace = true                       # discard the built-in words, use only these
    strong = ["eps", "sport"]
"""

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .taxonomy import DEFAULT_DOC_TYPES, DEFAULT_SUBJECTS, DETECTABLE_LANGUAGES, Category
from .textnorm import normalize


class RulesError(ValueError):
    """The rules file is unreadable or holds something this module would silently ignore."""


@dataclass(frozen=True)
class Child:
    id: str
    # Full names ("Lina Martin") and single-word aliases ("Lili").
    names: tuple[str, ...]


@dataclass(frozen=True)
class RuleSet:
    children: tuple[Child, ...]
    subjects: tuple[Category, ...]
    doc_types: tuple[Category, ...]


_CATEGORY_KEYS = {"keywords", "strong", "language", "replace"}
_CHILD_KEYS = {"id", "names"}
_TOP_KEYS = {"children", "subjects", "doc_types"}


def default_rules(children: Sequence[Child] = ()) -> RuleSet:
    return RuleSet(tuple(children), DEFAULT_SUBJECTS, DEFAULT_DOC_TYPES)


def load_rules(path: Path | None, children: Sequence[Child] = ()) -> RuleSet:
    """Built-in rules, plus `path` if given, plus `children` (e.g. from the command line)."""
    if path is None:
        return default_rules(children)
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        raise RulesError(f"{path} does not exist") from None
    except tomllib.TOMLDecodeError as exc:
        raise RulesError(f"{path} is not valid TOML: {exc}") from None

    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise RulesError(
            f"{path}: unknown section(s) {sorted(unknown)}; allowed: {sorted(_TOP_KEYS)}"
        )

    return RuleSet(
        children=_merge_children(_read_children(data.get("children", [])), children),
        subjects=_merge_categories(DEFAULT_SUBJECTS, data.get("subjects", {}), "subjects"),
        doc_types=_merge_categories(DEFAULT_DOC_TYPES, data.get("doc_types", {}), "doc_types"),
    )


def _read_children(raw: object) -> list[Child]:
    if not isinstance(raw, list):
        raise RulesError("`children` must be a list of [[children]] tables")
    children = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise RulesError("each [[children]] must be a table")
        unknown = set(entry) - _CHILD_KEYS
        if unknown:
            raise RulesError(f"[[children]]: unknown key(s) {sorted(unknown)}")
        if not entry.get("id") or not entry.get("names"):
            raise RulesError("each [[children]] needs an `id` and a non-empty `names` list")
        children.append(Child(str(entry["id"]), _strings(entry["names"], "children.names")))
    return children


def _merge_children(*groups: Sequence[Child]) -> tuple[Child, ...]:
    """Same id in two places (file and command line) means one child with all the names."""
    merged: dict[str, list[str]] = {}
    for group in groups:
        for child in group:
            names = merged.setdefault(child.id, [])
            names.extend(n for n in child.names if n not in names)
    return tuple(Child(child_id, tuple(names)) for child_id, names in merged.items())


def _strings(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise RulesError(f"`{where}` must be a list of non-empty strings")
    return tuple(value)


def _merge_categories(
    builtin: tuple[Category, ...], overrides: object, section: str
) -> tuple[Category, ...]:
    if not isinstance(overrides, dict):
        raise RulesError(f'`{section}` must be a table of [{section}."Name"] tables')

    by_name = {normalize(c.name): c for c in builtin}
    order = [normalize(c.name) for c in builtin]

    for name, entry in overrides.items():
        if not isinstance(entry, dict):
            raise RulesError(f'[{section}."{name}"] must be a table, not {type(entry).__name__}')
        unknown = set(entry) - _CATEGORY_KEYS
        if unknown:
            raise RulesError(
                f'[{section}."{name}"]: unknown key(s) {sorted(unknown)}; '
                f"allowed: {sorted(_CATEGORY_KEYS)}"
            )
        language = entry.get("language")
        if language is not None and language not in DETECTABLE_LANGUAGES:
            raise RulesError(
                f'[{section}."{name}"]: language {language!r} cannot be detected; '
                f"supported: {sorted(DETECTABLE_LANGUAGES)}"
            )
        keywords = _strings(entry.get("keywords", []), f"{section}.{name}.keywords")
        strong = _strings(entry.get("strong", []), f"{section}.{name}.strong")
        key = normalize(name)
        existing = by_name.get(key)

        if existing is None:
            by_name[key] = Category(name, keywords, strong, language)
            order.append(key)
        elif entry.get("replace", False):
            by_name[key] = Category(existing.name, keywords, strong, language)
        else:
            by_name[key] = replace(
                existing,
                keywords=_extend(existing.keywords, keywords),
                strong=_extend(existing.strong, strong),
                language=language or existing.language,
            )
    return tuple(by_name[key] for key in order)


def _extend(existing: tuple[str, ...], extra: tuple[str, ...]) -> tuple[str, ...]:
    return existing + tuple(word for word in extra if word not in existing)
