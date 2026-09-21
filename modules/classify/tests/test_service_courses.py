"""Course folders (ADR-0039) through the service: what is proposed, offered and filed."""

import pytest

from app.db import Store
from app.service import (
    DocumentService,
    InvalidCourseMap,
    NotPending,
    UnknownSubject,
)

from .conftest import (
    CANTEEN_LETTER,
    MATHS_FOR_LINA,
    make_children,
    make_settings,
    scan,
)

GERMAN_FOR_LINA = (
    "Nom : MARTIN Lina\nDeutsch Arbeitsblatt\n"
    "Der Hund, die Katze, das Haus. Ich habe einen Bruder und eine Schwester. "
    "Wir wohnen in einer kleinen Stadt und gehen jeden Tag zur Schule."
)


@pytest.fixture
def lina_dir(settings):
    """Lina's folder on the share, with the family's course folders in it."""
    folder = settings.scan_dir / "Lina Martin"
    folder.mkdir()
    for name in ("maths", "francais", "english", "deutsch-plank", "deutsch-wolf", "templates"):
        (folder / name).mkdir()
    return folder


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path, CLASSIFY_COURSE_FOLDERS="true")


@pytest.fixture
def service(settings):
    store = Store(settings.database_url)
    store.init()
    yield DocumentService(settings, store, make_children())
    store.dispose()


def only_pending(service):
    (row,) = service.pending("lina")
    return row


class TestProposal:
    def test_a_maths_scan_proposes_the_childs_own_maths_folder(self, service, settings, lina_dir):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        row = only_pending(service)
        assert row.subject == "maths"
        assert row.status == "ready"

    def test_a_subject_with_no_folder_proposes_nothing_and_the_child_chooses(
        self, service, settings
    ):
        (settings.scan_dir / "Lina Martin").mkdir()
        (settings.scan_dir / "Lina Martin" / "francais").mkdir()
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        row = only_pending(service)
        assert row.subject is None
        assert row.status == "needs_subject"

    def test_two_matching_folders_are_never_guessed_between(self, service, settings, lina_dir):
        scan(settings, "a.pdf", GERMAN_FOR_LINA)
        service.scan_once()
        row = only_pending(service)
        assert row.subject is None
        assert row.alternatives[:2] == ["deutsch-plank", "deutsch-wolf"]

    def test_a_document_with_no_child_keeps_the_classifiers_subject(self, service, settings):
        scan(settings, "letter.pdf", "Contrôle de mathématiques\nExercice 1 : les équations.")
        service.scan_once()
        (row,) = service.recent()
        assert row.child_id is None
        assert row.subject == "Mathématiques"

    def test_assigning_a_child_by_hand_proposes_that_childs_folder(
        self, service, settings, lina_dir
    ):
        scan(settings, "letter.pdf", "Contrôle de mathématiques\nExercice 1 : les équations.")
        service.scan_once()
        (row,) = service.recent()
        service.set_child(row.id, "lina")
        row = only_pending(service)
        assert row.subject == "maths"

    def test_a_folder_appearing_later_changes_the_proposal_on_the_next_scan(
        self, service, settings
    ):
        child_dir = settings.scan_dir / "Lina Martin"
        child_dir.mkdir()
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        assert only_pending(service).subject is None

        (child_dir / "maths").mkdir()
        service.scan_once()
        assert only_pending(service).subject == "maths"

    def test_a_folder_vanishing_withdraws_the_proposal(self, service, settings, lina_dir):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        assert only_pending(service).subject == "maths"

        (lina_dir / "maths").rmdir()
        service.scan_once()
        assert only_pending(service).subject is None


class TestTargets:
    def test_a_child_is_offered_their_folders_and_autre_but_not_templates(
        self, service, lina_dir
    ):
        assert service.filing_targets("lina") == [
            "deutsch-plank",
            "deutsch-wolf",
            "english",
            "francais",
            "maths",
            "Autre",
        ]

    def test_a_child_with_no_folders_is_offered_only_autre(self, service):
        assert service.filing_targets("jade") == ["Autre"]

    def test_an_unknown_child_is_offered_only_autre(self, service, lina_dir):
        assert service.filing_targets("../..") == ["Autre"]

    def test_an_existing_autre_folder_is_not_offered_twice(self, service, lina_dir):
        (lina_dir / "autre").mkdir()
        targets = service.filing_targets("lina")
        assert "autre" in targets and "Autre" not in targets

    def test_without_a_child_it_is_still_the_fixed_list(self, service):
        assert "Mathématiques" in service.filing_targets(None)


class TestFiling:
    def file(self, service, settings, subject, text=MATHS_FOR_LINA):
        scan(settings, "a.pdf", text)
        service.scan_once()
        return service.file(only_pending(service).id, "lina", subject)

    def test_it_files_into_the_existing_folder(self, service, settings, lina_dir):
        row = self.file(service, settings, "maths")
        assert row.filed_path == "Lina Martin/maths/a.pdf"
        assert (lina_dir / "maths" / "a.pdf").is_file()
        assert not (settings.scan_dir / "a.pdf").exists()

    def test_it_never_creates_a_new_subject_folder(self, service, settings, lina_dir):
        with pytest.raises(UnknownSubject):
            self.file(service, settings, "Mathématiques")
        assert not (lina_dir / "Mathématiques").exists()
        assert (settings.scan_dir / "a.pdf").is_file()  # the file did not move

    def test_autre_is_the_one_folder_it_creates(self, service, settings, lina_dir):
        row = self.file(service, settings, "Autre")
        assert row.filed_path == "Lina Martin/Autre/a.pdf"
        assert (lina_dir / "Autre" / "a.pdf").is_file()

    @pytest.mark.parametrize(
        "subject",
        ["../maths", "..", ".", "maths/..", "maths/../../x", "/etc", "templates", "MATHS", ""],
    )
    def test_a_subject_that_is_not_exactly_a_listed_folder_is_refused(
        self, service, settings, lina_dir, subject
    ):
        with pytest.raises(UnknownSubject):
            self.file(service, settings, subject)
        assert (settings.scan_dir / "a.pdf").is_file()

    def test_a_folder_removed_after_it_was_offered_is_refused_not_recreated(
        self, service, settings, lina_dir, monkeypatch
    ):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        doc = only_pending(service)
        assert "maths" in service.filing_targets("lina")

        # The listing said "maths"; by the time the move happens it has been deleted.
        real = service.filing_targets

        def stale(child_id):
            result = real(child_id)
            (lina_dir / "maths").rmdir()
            return result

        monkeypatch.setattr(service, "filing_targets", stale)
        with pytest.raises(UnknownSubject):
            service.file(doc.id, "lina", "maths")
        assert not (lina_dir / "maths").exists()
        assert (settings.scan_dir / "a.pdf").is_file()

    def test_a_folder_swapped_for_a_link_is_refused(self, service, settings, lina_dir, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (lina_dir / "maths").rmdir()
        try:
            (lina_dir / "maths").symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("cannot create symlinks here")
        with pytest.raises(UnknownSubject):
            self.file(service, settings, "maths")
        assert list(outside.iterdir()) == []

    def test_a_name_already_taken_gets_a_suffix(self, service, settings, lina_dir):
        (lina_dir / "maths" / "a.pdf").write_bytes(b"already here")
        row = self.file(service, settings, "maths")
        assert row.filed_path == "Lina Martin/maths/a-2.pdf"
        assert (lina_dir / "maths" / "a.pdf").read_bytes() == b"already here"

    def test_a_filed_document_cannot_be_filed_twice(self, service, settings, lina_dir):
        row = self.file(service, settings, "maths")
        with pytest.raises(NotPending):
            service.file(row.id, "lina", "english")


class TestMappingEdits:
    def test_an_edit_steers_a_proposal_and_is_applied_to_waiting_documents(
        self, service, settings, lina_dir
    ):
        (lina_dir / "calcul").mkdir()
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        assert only_pending(service).subject == "maths"

        report = service.save_course_overrides({"lina": {"Mathématiques": ["calcul"]}})
        assert report.checked == 1 and report.changed == 1
        assert only_pending(service).subject == "calcul"

    def test_an_edit_can_settle_which_german_folder(self, service, settings, lina_dir):
        scan(settings, "a.pdf", GERMAN_FOR_LINA)
        service.scan_once()
        assert only_pending(service).subject is None

        service.save_course_overrides({"lina": {"Allemand": ["deutsch-wolf"]}})
        assert only_pending(service).subject == "deutsch-wolf"

    def test_clearing_returns_to_the_suggestions(self, service, settings, lina_dir):
        (lina_dir / "calcul").mkdir()
        service.save_course_overrides({"lina": {"Mathématiques": ["calcul"]}})
        service.clear_course_overrides()
        assert service.course_overrides() == {}
        assert service.course_view("lina").effective["Mathématiques"] == ["maths"]

    @pytest.mark.parametrize(
        "data",
        [
            {"nobody": {"Mathématiques": ["maths"]}},
            {"lina": {"Astrologie": ["maths"]}},
            {"lina": {"Mathématiques": ["../maths"]}},
            {"lina": {"Mathématiques": [".hidden"]}},
            {"lina": {"Mathématiques": [" maths"]}},
            {"lina": {"Mathématiques": [""]}},
        ],
    )
    def test_a_bad_edit_is_refused_and_stores_nothing(self, service, data):
        with pytest.raises(InvalidCourseMap):
            service.save_course_overrides(data)
        assert service.course_overrides() == {}

    def test_an_edit_survives_a_restart(self, service, settings, lina_dir):
        service.save_course_overrides({"lina": {"Mathématiques": ["maths"]}})
        again = DocumentService(settings, service._store, make_children())
        assert again.course_overrides() == {"lina": {"Mathématiques": ["maths"]}}


class TestFlagOff:
    """With the setting off, behaviour is exactly ADR-0032's, whatever is on disk."""

    @pytest.fixture
    def off(self, tmp_path):
        settings = make_settings(tmp_path)
        store = Store(settings.database_url)
        store.init()
        yield settings, DocumentService(settings, store, make_children())
        store.dispose()

    def test_subjects_are_the_builtin_names(self, off):
        settings, service = off
        (settings.scan_dir / "Lina Martin" / "maths").mkdir(parents=True)
        assert "Mathématiques" in service.filing_targets("lina")
        assert "maths" not in service.filing_targets("lina")

    def test_a_scan_is_proposed_by_subject_name_and_filed_under_it(self, off):
        settings, service = off
        (settings.scan_dir / "Lina Martin" / "maths").mkdir(parents=True)
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        row = only_pending(service)
        assert row.subject == "Mathématiques"
        filed = service.file(row.id, "lina", "Mathématiques")
        assert filed.filed_path == "Lina Martin/Mathématiques/a.pdf"

    def test_canteen_letter_is_still_unassigned(self, off):
        settings, service = off
        scan(settings, "c.pdf", CANTEEN_LETTER)
        service.scan_once()
        assert service.pending("lina") == []
