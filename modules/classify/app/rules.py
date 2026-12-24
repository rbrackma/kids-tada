"""The household's rules: built-in categories plus their own additions and removals.

The same shape comes from two places — a `classify.toml` file (the command-line tuning
tool) and the database (what a parent edits in Admin) — so both go through
`rules_from_data`. It can name extra words for a child, add words to a built-in
category, remove built-in words, add a whole new category, or replace a built-in
category's words outright:

    [[children]]
    id = "child1"
    names = ["Lina Martin", "Lili"]     # full name and any nicknames

    [[children]]
    id = "child2"
    forced = true                        # every document goes to this child, no matching

    [subjects."Mathématiques"]           # extends the built-in category
    keywords = ["théorème de Pythagore"]

    [subjects."Mathématiques"]
    remove = ["volume"]                  # drop a built-in word that misleads here

    [subjects."Chorale"]                 # a category the built-ins do not have
    strong = ["chorale"]

    [subjects."EPS"]
    replace = true                       # discard the built-in words, use only these
    strong = ["eps", "sport"]
"""

import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .taxonomy import DEFAULT_DOC_TYPES, DEFAULT_SUBJECTS, DETECTABLE_LANGUAGES, Category
from .textnorm import normalize

# "Autre" is what a child picks when nothing fits (see service.py), so a subject of that
# name would make the choice ambiguous. The rest keep a subject name usable as a folder.
RESERVED_SUBJECT = "autre"
_BAD_SUBJECT_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class RulesError(ValueError):
    """The rules file is unreadable or holds something this module would silently ignore. `code`: why a name
    typed in Admin is refused, for Admin to write in the language of the household (ADR-0051)."""

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Child:
    id: str
    # Full names ("Lina Martin") and single-word aliases ("Lili").
    names: tuple[str, ...]
    # A hard rule: every document goes to this child, name-matching skipped entirely.
    # For a household where only one child ever scans, or as an escape hatch when the
    # vocabulary keeps guessing wrong.
    forced: bool = False


@dataclass(frozen=True)
class RuleSet:
    children: tuple[Child, ...]
    subjects: tuple[Category, ...]
    doc_types: tuple[Category, ...]


_CATEGORY_KEYS = {"keywords", "strong", "language", "replace", "remove"}
_CHILD_KEYS = {"id", "names", "forced"}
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
    return rules_from_data(data, children, source=str(path))


def rules_from_data(data: dict, children: Sequence[Child] = (), source: str = "rules") -> RuleSet:
    """Built-in rules with `data` applied over them and `children` merged in."""
    if not isinstance(data, dict):
        raise RulesError(f"{source}: expected a table, not {type(data).__name__}")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise RulesError(
            f"{source}: unknown section(s) {sorted(unknown)}; allowed: {sorted(_TOP_KEYS)}"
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
        forced = bool(entry.get("forced", False))
        if not entry.get("id") or not (entry.get("names") or forced):
            raise RulesError(
                "each [[children]] needs an `id` and a non-empty `names` list, or `forced = true`"
            )
        names = _strings(entry["names"], "children.names") if entry.get("names") else ()
        children.append(Child(str(entry["id"]), names, forced))
    return children


def _merge_children(*groups: Sequence[Child]) -> tuple[Child, ...]:
    """Same id in two places (file and command line) means one child with all the names."""
    merged: dict[str, list[str]] = {}
    forced: dict[str, bool] = {}
    order: list[str] = []
    for group in groups:
        for child in group:
            if child.id not in merged:
                order.append(child.id)
            names = merged.setdefault(child.id, [])
            names.extend(n for n in child.names if n not in names)
            forced[child.id] = forced.get(child.id, False) or child.forced
    result = tuple(Child(child_id, tuple(merged[child_id]), forced[child_id]) for child_id in order)
    forced_ids = [c.id for c in result if c.forced]
    if len(forced_ids) > 1:
        raise RulesError(
            f"only one child can have `forced = true` at a time; found: {', '.join(forced_ids)}"
        )
    return result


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
        removed = {
            normalize(word)
            for word in _strings(entry.get("remove", []), f"{section}.{name}.remove")
        }
        key = normalize(name)
        existing = by_name.get(key)

        if existing is None:
            if section == "subjects":
                _check_subject_name(name)
            by_name[key] = Category(name, keywords, strong, language)
            order.append(key)
        elif entry.get("replace", False):
            by_name[key] = replace(existing, keywords=keywords, strong=strong, language=language)
        else:
            by_name[key] = replace(
                existing,
                keywords=_extend(existing.keywords, keywords),
                strong=_extend(existing.strong, strong),
                language=language or existing.language,
            )
        if removed:
            # After extending, so a word can be removed whether it was built in or added.
            category = by_name[key]
            by_name[key] = replace(
                category,
                keywords=tuple(w for w in category.keywords if normalize(w) not in removed),
                strong=tuple(w for w in category.strong if normalize(w) not in removed),
            )
    return tuple(by_name[key] for key in order)


def _check_subject_name(name: str) -> None:
    """A new subject's name becomes a folder on the NAS, so it must be a safe one."""
    stripped = name.strip()
    if not stripped or stripped.strip(".") == "":
        raise RulesError(f"subject name {name!r} is not usable as a folder name", "name_unusable")
    if _BAD_SUBJECT_NAME.search(name):
        raise RulesError(f"subject name {name!r} contains a character not allowed in a folder name", "name_character")
    if normalize(name) == RESERVED_SUBJECT:
        raise RulesError(f"subject name {name!r} is reserved for documents that fit nothing", "name_reserved")
    if len(stripped) > 60:
        raise RulesError(f"subject name {name!r} is longer than 60 characters", "name_long")


def _extend(existing: tuple[str, ...], extra: tuple[str, ...]) -> tuple[str, ...]:
    return existing + tuple(word for word in extra if word not in existing)


def describe_subjects(data: dict) -> list[dict]:
    """Every subject with each of its words, and where each word came from.

    For the Admin screen, which has to show built-in words a parent can remove and their
    own words they can delete, and tell the two apart. `data` must already be valid (it
    has been through `rules_from_data`); this only reports what that would produce.
    """
    overrides = data.get("subjects", {}) if isinstance(data, dict) else {}
    by_key = {normalize(name): entry for name, entry in overrides.items()}
    builtin_keys = {normalize(c.name) for c in DEFAULT_SUBJECTS}

    def words(builtin: tuple[str, ...], extra: Sequence[str], removed: set[str], replaced: bool):
        out = [
            {"word": w, "source": "builtin", "removed": replaced or normalize(w) in removed}
            for w in builtin
        ]
        known = {w for w in builtin}
        out += [
            {"word": w, "source": "custom", "removed": normalize(w) in removed}
            for w in extra
            if w not in known
        ]
        return out

    described = []
    for category in DEFAULT_SUBJECTS:
        entry = by_key.get(normalize(category.name), {})
        removed = {normalize(w) for w in entry.get("remove", [])}
        replaced = bool(entry.get("replace", False))
        described.append(
            {
                "name": category.name,
                "builtin": True,
                "language": entry.get("language") or category.language,
                "customised": bool(entry),
                "strong": words(category.strong, entry.get("strong", []), removed, replaced),
                "keywords": words(category.keywords, entry.get("keywords", []), removed, replaced),
            }
        )
    for name, entry in overrides.items():
        if normalize(name) in builtin_keys:
            continue
        removed = {normalize(w) for w in entry.get("remove", [])}
        described.append(
            {
                "name": name,
                "builtin": False,
                "language": entry.get("language"),
                "customised": True,
                "strong": words((), entry.get("strong", []), removed, False),
                "keywords": words((), entry.get("keywords", []), removed, False),
            }
        )
    return described
