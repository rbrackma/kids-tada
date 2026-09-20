"""Filing into a child's own course folders (ADR-0039).

The classifier decides which *subject* a document is about ("this is French"). A household
calls its folders whatever it likes (`francais`, `hist-geo`, `english`), and those folders —
the ones that really exist on disk for the child — are where a document goes. This module is
the seam between the two: it lists the folders, suggests which subject belongs to which, and
turns a subject proposal into a folder proposal.

Nothing here touches a file. It only reads directory listings, and it never invents a name:
every folder it returns is one that was found on disk.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path

from .textnorm import normalize

# What a household is likely to call the folder for a built-in subject, besides the subject's
# own name. Both sides are compared through `normalize`, so accents, capitals and hyphens
# never matter: "hist-geo" is "hist geo". A stem matches a folder that *is* it or *starts
# with* it plus a separator, so "deutsch" finds both "deutsch-plank" and "deutsch-wolf".
_STEMS: dict[str, tuple[str, ...]] = {
    "mathematiques": ("maths", "math"),
    "histoire geographie": ("hist geo", "histoire geo", "hist geographie", "histgeo", "hg"),
    "anglais": ("english",),
    "espagnol": ("spanish", "espanol"),
    "allemand": ("deutsch", "german"),
    "svt": ("sciences vie terre", "sciences de la vie et de la terre"),
    "physique chimie": ("physique", "pc"),
    "technologie": ("techno",),
    "eps": ("sport", "education physique"),
    "arts plastiques": ("art plastique", "art"),
    "musique": ("education musicale",),
}


def list_folders(parent: Path, ignore: Collection[str] = ()) -> list[str]:
    """The immediate subfolders of `parent` a document may be filed into, sorted.

    Hidden folders (a leading dot — the sync engine keeps bookkeeping there), symbolic
    links (a link inside a synced tree must not be able to send a move somewhere else) and
    anything in `ignore` (compared ignoring case and accents, e.g. `templates`) are left out.
    A folder that cannot be read is an empty list, not an error.
    """
    skipped = {normalize(name) for name in ignore}
    try:
        entries = list(parent.iterdir())
    except OSError:
        return []
    names = []
    for entry in entries:
        name = entry.name
        try:
            if name.startswith(".") or entry.is_symlink() or not entry.is_dir():
                continue
        except OSError:
            continue
        if normalize(name) in skipped:
            continue
        names.append(name)
    return sorted(names, key=lambda n: (n.casefold(), n))


def _matches(folder: str, stems: Iterable[str]) -> bool:
    name = normalize(folder)
    return any(name == stem or name.startswith(stem + " ") for stem in stems)


def suggest(subjects: Iterable[str], folders: Sequence[str]) -> dict[str, list[str]]:
    """For each subject, the folders whose names look like it — zero, one or several."""
    result: dict[str, list[str]] = {}
    for subject in subjects:
        own = normalize(subject)
        stems = (own, *_STEMS.get(own, ()))
        result[subject] = [f for f in folders if _matches(f, stems)]
    return result


def effective_map(
    subjects: Iterable[str],
    folders: Sequence[str],
    overrides: Mapping[str, Sequence[str]],
) -> dict[str, list[str]]:
    """The mapping actually in force: a parent's choice where there is one, else the suggestion.

    A choice naming a folder that is not on disk any more is dropped rather than followed, so
    a renamed or deleted folder can never be filed into. An explicit empty choice means "no
    folder for this subject" and is respected.
    """
    subjects = list(subjects)
    present = set(folders)
    suggested = suggest(subjects, folders)
    return {
        subject: (
            [f for f in overrides[subject] if f in present]
            if subject in overrides
            else suggested[subject]
        )
        for subject in subjects
    }


def to_folders(
    subject: str | None, alternatives: Iterable[str], effective: Mapping[str, Sequence[str]]
) -> tuple[str | None, list[str]]:
    """A subject proposal (and its runners-up) as a folder proposal.

    One folder for the subject: that is the proposal. Several (two German teachers): there is
    no proposal, and the candidates head the runners-up — the system does not guess between
    folders. None: no proposal either, and the child chooses. Runners-up are the other
    subjects' folders, best first, without repeats.
    """
    own = list(effective.get(subject, ())) if subject else []
    runners: list[str] = []
    for folder in [*own, *(f for alt in alternatives for f in effective.get(alt, ()))]:
        if folder not in runners:
            runners.append(folder)
    if len(own) == 1:
        return own[0], [r for r in runners if r != own[0]]
    return None, runners
