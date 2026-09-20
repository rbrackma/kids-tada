import threading
import time

import pytest

from app import service as svc
from app.children import ChildrenSource
from app.db import FILED, GONE, PENDING, Document, Store
from app.service import DocumentService

from .conftest import CANTEEN_LETTER, MATHS_FOR_LINA, make_children, scan


def row(service, name):
    with service._store.session() as db:
        return db.get(Document, svc.document_id(name))


# --- discovering ----------------------------------------------------------------------


def test_a_new_scan_is_classified_and_kept_as_a_pending_proposal(service, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)

    report = service.scan_once()

    d = row(service, "a.pdf")
    assert report.new == 1
    assert (d.state, d.child_id, d.subject, d.status) == (
        PENDING,
        "lina",
        "Mathématiques",
        "ready",
    )
    assert d.reasons and d.confidence > 0


def test_a_letter_naming_no_child_is_kept_unassigned(service, settings):
    scan(settings, "letter.pdf", CANTEEN_LETTER)

    service.scan_once()

    d = row(service, "letter.pdf")
    assert d.child_id is None and d.subject == "Administratif" and d.status == "needs_child"


def test_a_file_still_being_copied_in_is_left_alone(tmp_path):
    from .conftest import make_settings

    settings = make_settings(tmp_path, CLASSIFY_MIN_FILE_AGE_SECONDS="30")
    store = Store(settings.database_url)
    store.init()
    service = DocumentService(settings, store, make_children())
    scan(settings, "fresh.pdf", MATHS_FOR_LINA, age_seconds=1)
    scan(settings, "settled.pdf", MATHS_FOR_LINA, age_seconds=120)

    service.scan_once()

    assert row(service, "fresh.pdf") is None
    assert row(service, "settled.pdf") is not None


def test_half_written_dot_files_and_non_pdfs_are_ignored(service, settings):
    scan(settings, ".2026-09-20_12-09-11.pdf.part", MATHS_FOR_LINA)
    (settings.scan_dir / "notes.txt").write_text("hello")
    (settings.scan_dir / "Lina").mkdir()

    assert service.scan_once().new == 0


def test_a_second_pass_over_the_same_folder_changes_nothing(service, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    service.scan_once()
    first = row(service, "a.pdf").classified_at

    report = service.scan_once()

    assert (report.new, report.reclassified, report.gone) == (0, 0, 0)
    assert row(service, "a.pdf").classified_at == first, "a proposal must not shift between looks"


def test_a_document_deleted_from_the_folder_is_marked_gone(service, settings):
    path = scan(settings, "a.pdf", MATHS_FOR_LINA)
    service.scan_once()

    path.unlink()

    assert service.scan_once().gone == 1
    assert row(service, "a.pdf").state == GONE
    assert service.pending() == []


def test_documents_are_reclassified_once_the_children_become_known(settings):
    # The backend is down at first: no children, so the letter to Lina is unassigned.
    rows: list[dict] = []
    store = Store(settings.database_url)
    store.init()
    children = ChildrenSource("http://backend.test", cache_seconds=0, fetch=lambda url: list(rows))
    service = DocumentService(settings, store, children)
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    service.scan_once()
    assert row(service, "a.pdf").child_id is None

    rows.append({"id": "lina", "name": "Lina Martin"})
    report = service.scan_once()

    assert report.reclassified == 1
    assert row(service, "a.pdf").child_id == "lina"


def test_a_filed_document_put_back_in_the_folder_is_pending_again(service, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    service.scan_once()
    filed = service.file(svc.document_id("a.pdf"), "lina", "Mathématiques")
    (settings.scan_dir / filed.filed_path).rename(settings.scan_dir / "a.pdf")

    service.scan_once()

    d = row(service, "a.pdf")
    assert d.state == PENDING and d.filed_path is None and d.filed_subject is None


# --- a parent's correction -------------------------------------------------------------


def test_a_parent_can_assign_an_unassigned_document_to_a_child(service, settings):
    scan(settings, "letter.pdf", CANTEEN_LETTER)
    service.scan_once()
    doc_id = svc.document_id("letter.pdf")

    filed = service.set_child(doc_id, "lina")

    assert (filed.child_id, filed.child_manual, filed.status) == ("lina", True, "ready")
    assert [d.filename for d in service.pending("lina")] == ["letter.pdf"]


def test_a_parent_can_clear_a_wrong_guess(service, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    service.scan_once()
    doc_id = svc.document_id("a.pdf")

    cleared = service.set_child(doc_id, None)

    assert (cleared.child_id, cleared.child_manual, cleared.status) == (None, True, "needs_child")


def test_a_manual_assignment_survives_a_rule_change(service, settings):
    scan(settings, "letter.pdf", CANTEEN_LETTER)
    service.scan_once()
    doc_id = svc.document_id("letter.pdf")
    service.set_child(doc_id, "jade")

    service.save_overrides({"subjects": {"Chorale": {"strong": ["chorale"]}}})

    assert row(service, "letter.pdf").child_id == "jade"


def test_a_document_put_back_in_the_folder_forgets_the_manual_assignment(service, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    service.scan_once()
    doc_id = svc.document_id("a.pdf")
    service.set_child(doc_id, "jade")
    filed = service.file(doc_id, "jade", "Mathématiques")
    (settings.scan_dir / filed.filed_path).rename(settings.scan_dir / "a.pdf")

    service.scan_once()

    d = row(service, "a.pdf")
    assert d.child_id == "lina" and d.child_manual is False


def test_assigning_an_unknown_child_is_rejected(service, settings):
    scan(settings, "letter.pdf", CANTEEN_LETTER)
    service.scan_once()

    with pytest.raises(svc.UnknownChild):
        service.set_child(svc.document_id("letter.pdf"), "nobody")


def test_a_filed_document_cannot_be_reassigned(service, settings):
    doc_id = _pending_maths(service, settings)
    service.file(doc_id, "lina", "Mathématiques")

    with pytest.raises(svc.NotPending):
        service.set_child(doc_id, "jade")


def test_reassigning_an_unknown_document_is_not_found(service):
    with pytest.raises(svc.DocumentNotFound):
        service.set_child("0123456789abcdef", "lina")


def test_pending_can_be_narrowed_to_one_child_newest_first(service, settings):
    scan(settings, "old.pdf", MATHS_FOR_LINA, age_seconds=3600)
    scan(settings, "new.pdf", MATHS_FOR_LINA, age_seconds=60)
    scan(settings, "letter.pdf", CANTEEN_LETTER)
    service.scan_once()

    assert [d.filename for d in service.pending("lina")] == ["new.pdf", "old.pdf"]
    assert service.pending("jade") == []
    assert len(service.pending()) == 3


# --- filing ---------------------------------------------------------------------------


def _pending_maths(service, settings, name="a.pdf"):
    scan(settings, name, MATHS_FOR_LINA)
    service.scan_once()
    return svc.document_id(name)


def test_accepting_moves_the_file_into_child_and_subject_folders(service, settings):
    doc_id = _pending_maths(service, settings)

    filed = service.file(doc_id, "lina", "Mathématiques")

    target = settings.scan_dir / "Lina Martin" / "Mathématiques" / "a.pdf"
    assert target.is_file() and not (settings.scan_dir / "a.pdf").exists()
    assert filed.state == FILED and filed.filed_path == "Lina Martin/Mathématiques/a.pdf"
    assert service.pending() == []


def test_a_correction_files_under_the_childs_choice_and_records_both(service, settings):
    doc_id = _pending_maths(service, settings)

    filed = service.file(doc_id, "lina", "Physique-Chimie")

    assert (settings.scan_dir / "Lina Martin" / "Physique-Chimie" / "a.pdf").is_file()
    assert (filed.subject, filed.filed_subject) == ("Mathématiques", "Physique-Chimie")


def test_autre_is_always_available(service, settings):
    doc_id = _pending_maths(service, settings)

    service.file(doc_id, "lina", "Autre")

    assert (settings.scan_dir / "Lina Martin" / "Autre" / "a.pdf").is_file()


def test_a_child_cannot_file_someone_elses_document(service, settings):
    doc_id = _pending_maths(service, settings)

    with pytest.raises(svc.NotThisChildsDocument):
        service.file(doc_id, "jade", "Mathématiques")

    assert (settings.scan_dir / "a.pdf").is_file(), "nothing may move on a refused request"


def test_an_unassigned_document_cannot_be_filed_by_any_child(service, settings):
    scan(settings, "letter.pdf", CANTEEN_LETTER)
    service.scan_once()

    for child in ("lina", "jade"):
        with pytest.raises(svc.NotThisChildsDocument):
            service.file(svc.document_id("letter.pdf"), child, "Administratif")


@pytest.mark.parametrize(
    "subject", ["../../etc", "..", "Mathématiques/../..", "", "maths", "mathématiques"]
)
def test_only_a_subject_from_the_fixed_list_is_accepted(service, settings, subject):
    doc_id = _pending_maths(service, settings)

    with pytest.raises(svc.UnknownSubject):
        service.file(doc_id, "lina", subject)

    assert (settings.scan_dir / "a.pdf").is_file()
    assert not (settings.scan_dir / "Lina Martin").exists()


def test_the_same_document_cannot_be_filed_twice(service, settings):
    doc_id = _pending_maths(service, settings)
    service.file(doc_id, "lina", "Mathématiques")

    with pytest.raises(svc.NotPending):
        service.file(doc_id, "lina", "Autre")


def test_an_unknown_document_is_not_found(service):
    with pytest.raises(svc.DocumentNotFound):
        service.file("0123456789abcdef", "lina", "Autre")


def test_a_document_that_left_the_folder_since_the_last_look_is_reported_missing(service, settings):
    doc_id = _pending_maths(service, settings)
    (settings.scan_dir / "a.pdf").unlink()

    with pytest.raises(svc.FileMissing):
        service.file(doc_id, "lina", "Mathématiques")


def test_a_name_that_would_escape_its_folder_is_made_harmless(service, settings):
    # The document is assigned to Lina under his real name; the backend then reports a
    # hostile display name, which must never become part of a path as written.
    doc_id = _pending_maths(service, settings)
    service._children = make_children([{"id": "lina", "name": "../../Lina/x"}])

    filed = service.file(doc_id, "lina", "Mathématiques")

    target = (settings.scan_dir / filed.filed_path).resolve()
    assert target.is_file()
    assert settings.scan_dir.resolve() in target.parents
    assert ".." not in filed.filed_path


def test_a_name_already_taken_at_the_destination_gets_a_suffix_not_overwritten(service, settings):
    folder = settings.scan_dir / "Lina Martin" / "Mathématiques"
    folder.mkdir(parents=True)
    (folder / "a.pdf").write_bytes(b"precious")
    doc_id = _pending_maths(service, settings)

    filed = service.file(doc_id, "lina", "Mathématiques")

    assert filed.filed_path.endswith("a-2.pdf")
    assert (folder / "a.pdf").read_bytes() == b"precious"


def test_safe_folder_name_never_returns_something_that_climbs_or_is_empty():
    assert svc.safe_folder_name("Lina Martin", "x") == "Lina Martin"
    assert svc.safe_folder_name('a/b\\c:d*e?"f<g>h|i', "x") == "abcdefghi"
    assert svc.safe_folder_name("..", "x") == "x"
    assert svc.safe_folder_name("..", "..") == "inconnu"
    assert svc.safe_folder_name("  ", "") == "inconnu"


# --- a scan and an accept must not interleave -----------------------------------------


def test_an_accept_waits_for_a_scan_in_progress_and_is_not_overwritten_by_it(service, settings):
    doc_id = _pending_maths(service, settings, "a.pdf")
    scan(settings, "b.pdf", MATHS_FOR_LINA)  # a second, new document for the scan to chew on

    entered, release = threading.Event(), threading.Event()
    original = DocumentService._classify

    def slow_classify(self, path, rules):
        entered.set()
        release.wait(5)
        return original(self, path, rules)

    DocumentService._classify = slow_classify
    try:
        scanner = threading.Thread(target=service.scan_once)
        scanner.start()
        assert entered.wait(5), "the scan should be busy classifying b.pdf"

        finished = threading.Event()

        def accept():
            service.file(doc_id, "lina", "Mathématiques")
            finished.set()

        acceptor = threading.Thread(target=accept)
        acceptor.start()
        time.sleep(0.3)
        assert not finished.is_set(), "the accept must wait for the scan to finish"

        release.set()
        scanner.join(5)
        acceptor.join(5)
    finally:
        DocumentService._classify = original

    assert finished.is_set()
    assert row(service, "a.pdf").state == FILED, "the scan must not have overwritten 'filed'"
    assert row(service, "b.pdf").state == PENDING


def test_new_folders_are_handed_to_the_configured_owner_and_existing_ones_left_alone(
    tmp_path, monkeypatch
):
    import os

    from .conftest import make_settings

    settings = make_settings(tmp_path, CLASSIFY_OUTPUT_UID="1026", CLASSIFY_OUTPUT_GID="100")
    store = Store(settings.database_url)
    store.init()
    service = DocumentService(settings, store, make_children())
    (settings.scan_dir / "Lina Martin").mkdir()  # already there: not ours to change
    chowned = []
    monkeypatch.setattr(
        os, "chown", lambda path, uid, gid: chowned.append((path.name, uid, gid)), raising=False
    )
    doc_id = _pending_maths(service, settings)

    service.file(doc_id, "lina", "Mathématiques")

    assert chowned == [("Mathématiques", 1026, 100)]


def test_no_owner_configured_means_no_chown_is_attempted(service, settings, monkeypatch):
    import os

    def boom(*args):
        raise AssertionError("must not chown when no owner is configured")

    monkeypatch.setattr(os, "chown", boom, raising=False)
    doc_id = _pending_maths(service, settings)

    service.file(doc_id, "lina", "Mathématiques")
