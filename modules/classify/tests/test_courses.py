"""Course folders (ADR-0039): the pure logic — listing, suggesting and translating."""

from typing import ClassVar

import pytest

from app import courses

# The folders the family really has in one child's OneDrive.
FAMILY = [
    "Art plastiques",
    "deutsch-plank",
    "deutsch-wolf-von-der-sahl",
    "english",
    "erdkunde",
    "francais",
    "hist-geo",
    "maths",
    "musique",
    "physique-chimie",
    "svt",
    "technologie",
]


def make_folders(root, names):
    for name in names:
        (root / name).mkdir()


class TestListFolders:
    def test_lists_real_subfolders_sorted_ignoring_case(self, tmp_path):
        make_folders(tmp_path, ["maths", "Francais", "english"])
        assert courses.list_folders(tmp_path) == ["english", "Francais", "maths"]

    def test_skips_files_hidden_folders_and_the_ignore_list(self, tmp_path):
        make_folders(tmp_path, ["maths", ".sync", "templates", "Modèles"])
        (tmp_path / "loose.pdf").write_bytes(b"%PDF")
        assert courses.list_folders(tmp_path, ignore=["templates", "modeles"]) == ["maths"]

    def test_the_ignore_list_ignores_case_and_accents(self, tmp_path):
        make_folders(tmp_path, ["Templates", "Édition"])
        assert courses.list_folders(tmp_path, ignore=["templates", "edition"]) == []

    def test_a_symlink_to_a_folder_is_not_offered(self, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        root = tmp_path / "child"
        root.mkdir()
        try:
            (root / "sneaky").symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("cannot create symlinks here")
        make_folders(root, ["maths"])
        assert courses.list_folders(root) == ["maths"]

    def test_a_missing_folder_is_empty_not_an_error(self, tmp_path):
        assert courses.list_folders(tmp_path / "nope") == []


class TestSuggest:
    SUBJECTS: ClassVar[list[str]] = [
        "Mathématiques",
        "Français",
        "Histoire-Géographie",
        "Anglais",
        "Allemand",
        "Physique-Chimie",
        "SVT",
        "Technologie",
        "Arts plastiques",
        "Musique",
        "Latin",
    ]

    def test_the_families_folders_are_recognised(self):
        got = courses.suggest(self.SUBJECTS, FAMILY)
        assert got["Mathématiques"] == ["maths"]
        assert got["Français"] == ["francais"]
        assert got["Histoire-Géographie"] == ["hist-geo"]
        assert got["Anglais"] == ["english"]
        assert got["Physique-Chimie"] == ["physique-chimie"]
        assert got["SVT"] == ["svt"]
        assert got["Technologie"] == ["technologie"]
        assert got["Arts plastiques"] == ["Art plastiques"]
        assert got["Musique"] == ["musique"]

    def test_two_german_folders_are_both_suggested(self):
        assert courses.suggest(["Allemand"], FAMILY)["Allemand"] == [
            "deutsch-plank",
            "deutsch-wolf-von-der-sahl",
        ]

    def test_a_subject_with_no_folder_gets_nothing_not_a_guess(self):
        assert courses.suggest(["Latin"], FAMILY)["Latin"] == []

    def test_a_stem_only_matches_a_whole_word(self):
        # "art" must not claim "artisanat", and "pc" must not claim "pcb".
        got = courses.suggest(["Arts plastiques", "Physique-Chimie"], ["artisanat", "pcb"])
        assert got == {"Arts plastiques": [], "Physique-Chimie": []}

    def test_accents_case_and_hyphens_do_not_matter(self):
        assert courses.suggest(["Français"], ["FRANÇAIS"])["Français"] == ["FRANÇAIS"]
        assert courses.suggest(["Histoire-Géographie"], ["Hist_Geo"])["Histoire-Géographie"] == [
            "Hist_Geo"
        ]


class TestEffectiveMap:
    def test_the_suggestion_stands_without_an_edit(self):
        got = courses.effective_map(["Anglais"], FAMILY, {})
        assert got == {"Anglais": ["english"]}

    def test_an_edit_replaces_the_suggestion(self):
        got = courses.effective_map(["Allemand"], FAMILY, {"Allemand": ["deutsch-plank"]})
        assert got == {"Allemand": ["deutsch-plank"]}

    def test_an_edit_naming_a_vanished_folder_is_dropped(self):
        got = courses.effective_map(["Anglais"], FAMILY, {"Anglais": ["ancien-dossier"]})
        assert got == {"Anglais": []}

    def test_an_explicit_empty_edit_means_no_folder(self):
        got = courses.effective_map(["Anglais"], FAMILY, {"Anglais": []})
        assert got == {"Anglais": []}


class TestToFolders:
    EFFECTIVE: ClassVar[dict[str, list[str]]] = {
        "Mathématiques": ["maths"],
        "Allemand": ["deutsch-plank", "deutsch-wolf-von-der-sahl"],
        "Physique-Chimie": ["physique-chimie"],
        "Latin": [],
    }

    def test_one_folder_is_the_proposal(self):
        subject, runners = courses.to_folders("Mathématiques", [], self.EFFECTIVE)
        assert (subject, runners) == ("maths", [])

    def test_runners_up_are_translated_and_the_proposal_is_not_repeated(self):
        subject, runners = courses.to_folders(
            "Mathématiques", ["Physique-Chimie", "Mathématiques", "Latin"], self.EFFECTIVE
        )
        assert subject == "maths"
        assert runners == ["physique-chimie"]

    def test_several_folders_means_no_proposal_and_they_head_the_runners_up(self):
        subject, runners = courses.to_folders("Allemand", ["Mathématiques"], self.EFFECTIVE)
        assert subject is None
        assert runners == ["deutsch-plank", "deutsch-wolf-von-der-sahl", "maths"]

    def test_no_folder_means_no_proposal(self):
        subject, runners = courses.to_folders("Latin", ["Mathématiques"], self.EFFECTIVE)
        assert (subject, runners) == (None, ["maths"])

    def test_no_subject_at_all(self):
        assert courses.to_folders(None, [], self.EFFECTIVE) == (None, [])
