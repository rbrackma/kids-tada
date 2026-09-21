"""Deleting a scan (ADR-0040): a trash with a retention, never a plain delete."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.db import Document, Store
from app.main import create_app
from app.service import (
    DocumentNotFound,
    DocumentService,
    FileMissing,
    NotPending,
    NotThisChildsDocument,
    NotTrashed,
)

from .conftest import CANTEEN_LETTER, MATHS_FOR_LINA, make_children, make_settings, scan

FUTURE_DAYS = 31


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def waiting(service, settings, name="a.pdf", text=MATHS_FOR_LINA):
    scan(settings, name, text)
    service.scan_once()
    (row,) = [d for d in service.pending("lina") if d.filename == name]
    return row


def trash_entries(settings):
    root = settings.scan_dir / ".trash"
    return sorted(p.name for p in root.iterdir()) if root.is_dir() else []


def state_of(service, doc_id):
    with service._store.session() as db:
        return db.get(Document, doc_id).state


@pytest.fixture
def child_dir(settings):
    folder = settings.scan_dir / "Lina Martin"
    folder.mkdir()
    return folder


class TestAChildDeletesAWaitingScan:
    def test_it_moves_to_the_trash_and_is_no_longer_waiting(self, service, settings):
        doc = waiting(service, settings)

        row = service.trash(doc.id, "lina")

        assert row.state == "trashed"
        assert not (settings.scan_dir / "a.pdf").exists()
        (entry,) = trash_entries(settings)
        assert entry.endswith(f"_{doc.id}")
        assert (settings.scan_dir / ".trash" / entry / "a.pdf").is_file()
        assert service.pending("lina") == []

    def test_the_file_is_kept_not_erased(self, service, settings):
        doc = waiting(service, settings)
        before = (settings.scan_dir / "a.pdf").read_bytes()

        service.trash(doc.id, "lina")

        (entry,) = trash_entries(settings)
        assert (settings.scan_dir / ".trash" / entry / "a.pdf").read_bytes() == before

    def test_someone_elses_document_is_refused_and_stays_put(self, service, settings):
        doc = waiting(service, settings)

        with pytest.raises(NotThisChildsDocument):
            service.trash(doc.id, "jade")

        assert (settings.scan_dir / "a.pdf").is_file()
        assert state_of(service, doc.id) == "pending"

    def test_an_unknown_document_is_refused(self, service):
        with pytest.raises(DocumentNotFound):
            service.trash("0000000000000000", "lina")

    def test_a_document_that_is_no_longer_in_the_folder_is_refused(self, service, settings):
        doc = waiting(service, settings)
        (settings.scan_dir / "a.pdf").unlink()

        with pytest.raises(FileMissing):
            service.trash(doc.id, "lina")

    def test_a_filed_document_cannot_be_deleted_from_the_kiosk(self, service, settings, child_dir):
        doc = waiting(service, settings)
        service.file(doc.id, "lina", "Mathématiques")

        with pytest.raises(NotPending):
            service.trash(doc.id, "lina")

        assert (child_dir / "Mathématiques" / "a.pdf").is_file()  # untouched

    def test_a_document_already_in_the_trash_cannot_be_deleted_again(self, service, settings):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        with pytest.raises(NotPending):
            service.trash(doc.id, "lina")


class TestTheScanPassLeavesTheTrashAlone:
    def test_a_trashed_scan_is_not_found_again_as_a_new_one(self, service, settings):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        report = service.scan_once()

        assert report.new == 0 and report.gone == 0
        assert state_of(service, doc.id) == "trashed"

    def test_a_pdf_inside_the_trash_is_never_picked_up(self, service, settings):
        hidden = settings.scan_dir / ".trash" / "20200101T000000Z_0123456789abcdef"
        hidden.mkdir(parents=True)
        (hidden / "old.pdf").write_bytes(b"%PDF")

        service.scan_once()

        assert service.recent() == []


class TestAParentDeletesAnyScan:
    def test_a_waiting_scan_goes_to_the_trash(self, service, settings):
        doc = waiting(service, settings)

        row = service.trash_any(doc.id)

        assert row.state == "trashed"
        assert not (settings.scan_dir / "a.pdf").exists()

    def test_a_filed_scan_leaves_the_childs_folder_and_keeps_where_it_was(
        self, service, settings, child_dir
    ):
        doc = waiting(service, settings)
        service.file(doc.id, "lina", "Mathématiques")

        row = service.trash_any(doc.id)

        assert row.state == "trashed"
        assert not (child_dir / "Mathématiques" / "a.pdf").exists()
        assert row.filed_path == "Lina Martin/Mathématiques/a.pdf"  # where it will be restored to
        (entry,) = trash_entries(settings)
        assert (settings.scan_dir / ".trash" / entry / "a.pdf").is_file()

    def test_a_document_already_in_the_trash_is_refused(self, service, settings):
        doc = waiting(service, settings)
        service.trash_any(doc.id)

        with pytest.raises(NotPending):
            service.trash_any(doc.id)

    def test_a_document_that_left_the_folder_by_itself_is_refused(self, service, settings):
        doc = waiting(service, settings)
        (settings.scan_dir / "a.pdf").unlink()
        service.scan_once()  # now "gone"

        with pytest.raises(NotPending):
            service.trash_any(doc.id)

    @pytest.mark.parametrize("bad", ["../outside.pdf", "/etc/passwd", "Lina Martin/../../x.pdf"])
    def test_a_filed_path_that_points_outside_the_share_is_never_followed(
        self, service, settings, child_dir, tmp_path, bad
    ):
        outside = tmp_path / "outside.pdf"
        outside.write_bytes(b"precious")
        doc = waiting(service, settings)
        service.file(doc.id, "lina", "Mathématiques")
        with service._store.session() as db:  # a tampered database
            db.get(Document, doc.id).filed_path = bad
            db.commit()

        with pytest.raises(FileMissing):
            service.trash_any(doc.id)

        assert outside.read_bytes() == b"precious"


class TestRestore:
    def test_a_waiting_scan_comes_back_to_the_top_of_the_share_and_waits_again(
        self, service, settings
    ):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        row = service.restore(doc.id)

        assert row.state == "pending"
        assert (settings.scan_dir / "a.pdf").is_file()
        assert trash_entries(settings) == []  # the empty trash folder is tidied away
        assert [d.id for d in service.pending("lina")] == [doc.id]
        assert service.scan_once().new == 0  # not mistaken for a brand-new scan

    def test_a_filed_scan_returns_to_the_folder_it_was_filed_into(
        self, service, settings, child_dir
    ):
        doc = waiting(service, settings)
        service.file(doc.id, "lina", "Mathématiques")
        service.trash_any(doc.id)

        row = service.restore(doc.id)

        assert row.state == "filed"
        assert row.filed_path == "Lina Martin/Mathématiques/a.pdf"
        assert (child_dir / "Mathématiques" / "a.pdf").is_file()

    def test_a_folder_that_has_since_gone_is_made_again(self, service, settings, child_dir):
        doc = waiting(service, settings)
        service.file(doc.id, "lina", "Mathématiques")
        service.trash_any(doc.id)
        (child_dir / "Mathématiques").rmdir()

        service.restore(doc.id)

        assert (child_dir / "Mathématiques" / "a.pdf").is_file()

    def test_a_name_that_is_taken_does_not_overwrite_what_is_there(
        self, service, settings, child_dir
    ):
        doc = waiting(service, settings)
        service.file(doc.id, "lina", "Mathématiques")
        service.trash_any(doc.id)
        (child_dir / "Mathématiques").mkdir(exist_ok=True)
        (child_dir / "Mathématiques" / "a.pdf").write_bytes(b"someone put this here")

        row = service.restore(doc.id)

        assert (child_dir / "Mathématiques" / "a.pdf").read_bytes() == b"someone put this here"
        assert row.filed_path == "Lina Martin/Mathématiques/a-2.pdf"

    def test_something_not_in_the_trash_is_refused(self, service, settings):
        doc = waiting(service, settings)

        with pytest.raises(NotTrashed):
            service.restore(doc.id)

    def test_an_unknown_document_is_refused(self, service):
        with pytest.raises(DocumentNotFound):
            service.restore("0000000000000000")

    def test_a_trash_entry_that_has_been_emptied_by_hand_is_refused_cleanly(
        self, service, settings
    ):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")
        (entry,) = trash_entries(settings)
        (settings.scan_dir / ".trash" / entry / "a.pdf").unlink()

        with pytest.raises(FileMissing):
            service.restore(doc.id)


class TestWhenItGoesAway:
    def test_the_time_it_was_trashed_and_the_time_it_will_be_erased(self, service, settings):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        trashed = service.trashed_at(doc.id)

        assert abs((now() - trashed).total_seconds()) < 30
        assert service.purge_at(trashed) == trashed + timedelta(days=30)

    def test_an_untrashed_document_has_no_trash_time(self, service, settings):
        doc = waiting(service, settings)
        assert service.trashed_at(doc.id) is None

    def test_with_zero_days_nothing_is_ever_scheduled_for_erasing(self, tmp_path):
        settings = make_settings(tmp_path, CLASSIFY_TRASH_DAYS="0")
        store = Store(settings.database_url)
        store.init()
        service = DocumentService(settings, store, make_children())

        assert service.purge_at(now()) is None
        store.dispose()


class TestErasingForGood:
    def test_only_what_is_older_than_the_retention_is_erased(self, service, settings):
        old = waiting(service, settings, "old.pdf")
        service.trash(old.id, "lina")
        # make it look 40 days old by renaming its trash folder's timestamp
        (entry,) = trash_entries(settings)
        stale = (now() - timedelta(days=40)).strftime("%Y%m%dT%H%M%SZ")
        (settings.scan_dir / ".trash" / entry).rename(
            settings.scan_dir / ".trash" / f"{stale}_{old.id}"
        )
        fresh = waiting(service, settings, "fresh.pdf")
        service.trash(fresh.id, "lina")

        service.scan_once()

        assert trash_entries(settings) == [
            e for e in trash_entries(settings) if e.endswith(fresh.id)
        ]
        assert state_of(service, old.id) == "gone"
        assert state_of(service, fresh.id) == "trashed"

    def test_it_happens_as_part_of_the_scan_pass_once_the_time_is_up(self, service, settings):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        service.scan_once(now=now() + timedelta(days=FUTURE_DAYS))

        assert trash_entries(settings) == []
        assert state_of(service, doc.id) == "gone"

    def test_before_the_time_is_up_nothing_is_erased(self, service, settings):
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        service.scan_once(now=now() + timedelta(days=29))

        assert len(trash_entries(settings)) == 1
        assert state_of(service, doc.id) == "trashed"

    def test_with_zero_days_the_trash_is_kept_forever(self, tmp_path):
        settings = make_settings(tmp_path, CLASSIFY_TRASH_DAYS="0")
        store = Store(settings.database_url)
        store.init()
        service = DocumentService(settings, store, make_children())
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        service.scan_once(now=now() + timedelta(days=3650))

        assert len(trash_entries(settings)) == 1
        store.dispose()

    def test_it_only_ever_erases_well_formed_trash_folders(self, service, settings):
        root = settings.scan_dir / ".trash"
        old = "20000101T000000Z"
        (root / "family-photos").mkdir(parents=True)  # somebody's own folder
        (root / "family-photos" / "keep.jpg").write_bytes(b"x")
        (root / "notes.txt").write_text("keep me")  # a stray file
        (root / f"{old}_not-a-real-id").mkdir()  # wrong id shape
        (root / f"1999-13-45_{'a' * 16}").mkdir()  # not a timestamp
        genuine = root / f"{old}_{'b' * 16}"
        genuine.mkdir()
        (genuine / "x.pdf").write_bytes(b"%PDF")

        service.scan_once(now=now() + timedelta(days=FUTURE_DAYS))

        assert sorted(p.name for p in root.iterdir()) == sorted(
            ["family-photos", "notes.txt", f"{old}_not-a-real-id", f"1999-13-45_{'a' * 16}"]
        )
        assert (root / "family-photos" / "keep.jpg").is_file()

    def test_it_never_erases_anything_outside_the_trash(self, service, settings, child_dir):
        (child_dir / "old-homework.pdf").write_bytes(b"%PDF")
        (settings.scan_dir / "20000101T000000Z_cccccccccccccccc").mkdir()  # same name, wrong place
        doc = waiting(service, settings)
        service.trash(doc.id, "lina")

        service.scan_once(now=now() + timedelta(days=FUTURE_DAYS))

        assert (child_dir / "old-homework.pdf").is_file()
        assert (settings.scan_dir / "20000101T000000Z_cccccccccccccccc").is_dir()

    def test_a_link_in_the_trash_is_not_followed(self, service, settings, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "precious.txt").write_text("keep")
        root = settings.scan_dir / ".trash"
        root.mkdir()
        try:
            (root / f"20000101T000000Z_{'d' * 16}").symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("cannot create symlinks here")

        service.scan_once(now=now() + timedelta(days=FUTURE_DAYS))

        assert (outside / "precious.txt").read_text() == "keep"


class TestOverHttp:
    @pytest.fixture
    def http(self, settings):
        with TestClient(create_app(settings, make_children())) as client:
            yield client

    def waiting_doc(self, http, settings, name="a.pdf", text=MATHS_FOR_LINA):
        scan(settings, name, text)
        http.post("/documents/rescan")
        (doc,) = [d for d in http.get("/documents", params={"child_id": "lina"}).json()]
        return doc["id"]

    def test_the_kiosk_endpoint_trashes_the_childs_own_document(self, http, settings):
        doc_id = self.waiting_doc(http, settings)

        response = http.post(f"/documents/{doc_id}/trash", json={"child_id": "lina"})

        assert response.status_code == 200
        assert response.json() == {"id": doc_id, "state": "trashed"}
        assert http.get("/documents", params={"child_id": "lina"}).json() == []

    @pytest.mark.parametrize(("who", "status"), [("jade", 403), ("nobody", 403)])
    def test_someone_elses_is_a_403(self, http, settings, who, status):
        doc_id = self.waiting_doc(http, settings)

        response = http.post(f"/documents/{doc_id}/trash", json={"child_id": who})

        assert response.status_code == status
        assert (settings.scan_dir / "a.pdf").is_file()

    def test_unknown_is_404_and_a_second_delete_is_409(self, http, settings):
        assert http.post("/documents/nope/trash", json={"child_id": "lina"}).status_code == 404
        doc_id = self.waiting_doc(http, settings)
        http.post(f"/documents/{doc_id}/trash", json={"child_id": "lina"})

        again = http.post(f"/documents/{doc_id}/trash", json={"child_id": "lina"})

        assert again.status_code == 409

    def test_a_file_that_has_gone_is_a_410(self, http, settings):
        doc_id = self.waiting_doc(http, settings)
        (settings.scan_dir / "a.pdf").unlink()

        response = http.post(f"/documents/{doc_id}/trash", json={"child_id": "lina"})

        assert response.status_code == 410

    def test_the_kiosk_endpoint_cannot_delete_a_filed_document(self, http, settings):
        (settings.scan_dir / "Lina Martin").mkdir()
        doc_id = self.waiting_doc(http, settings)
        http.post(
            f"/documents/{doc_id}/file", json={"child_id": "lina", "subject": "Mathématiques"}
        )

        response = http.post(f"/documents/{doc_id}/trash", json={"child_id": "lina"})

        assert response.status_code == 409
        assert (settings.scan_dir / "Lina Martin" / "Mathématiques" / "a.pdf").is_file()

    def test_a_parent_deletes_and_restores_a_filed_document_from_admin(self, http, settings):
        (settings.scan_dir / "Lina Martin").mkdir()
        doc_id = self.waiting_doc(http, settings)
        http.post(
            f"/documents/{doc_id}/file", json={"child_id": "lina", "subject": "Mathématiques"}
        )

        deleted = http.post(f"/admin/documents/{doc_id}/trash")

        assert deleted.status_code == 200
        body = deleted.json()
        assert body["state"] == "trashed"
        assert body["trashed_at"] is not None and body["purge_at"] is not None
        assert not (settings.scan_dir / "Lina Martin" / "Mathématiques" / "a.pdf").exists()

        listed = {d["id"]: d for d in http.get("/admin/documents").json()}
        assert listed[doc_id]["state"] == "trashed"
        assert listed[doc_id]["purge_at"] is not None

        restored = http.post(f"/admin/documents/{doc_id}/restore")

        assert restored.status_code == 200
        assert restored.json()["state"] == "filed"
        assert restored.json()["trashed_at"] is None
        assert (settings.scan_dir / "Lina Martin" / "Mathématiques" / "a.pdf").is_file()

    def test_admin_refusals(self, http, settings):
        assert http.post("/admin/documents/nope/trash").status_code == 404
        assert http.post("/admin/documents/nope/restore").status_code == 404
        doc_id = self.waiting_doc(http, settings)
        assert http.post(f"/admin/documents/{doc_id}/restore").status_code == 409  # not in trash
        http.post(f"/admin/documents/{doc_id}/trash")
        assert http.post(f"/admin/documents/{doc_id}/trash").status_code == 409  # already there

    def test_admin_can_delete_a_scan_that_has_no_child(self, http, settings):
        scan(settings, "letter.pdf", CANTEEN_LETTER)
        http.post("/documents/rescan")
        (doc,) = http.get("/admin/documents").json()

        response = http.post(f"/admin/documents/{doc['id']}/trash")

        assert response.status_code == 200 and response.json()["state"] == "trashed"


class TestSettings:
    def test_default_is_thirty_days(self):
        from app.settings import Settings

        assert Settings.from_env({}).trash_days == 30

    @pytest.mark.parametrize(("raw", "days"), [("0", 0), ("7", 7), ("90", 90)])
    def test_it_can_be_set(self, raw, days):
        from app.settings import Settings

        assert Settings.from_env({"CLASSIFY_TRASH_DAYS": raw}).trash_days == days

    @pytest.mark.parametrize("raw", ["-1", "soon"])
    def test_a_bad_value_is_an_error(self, raw):
        from app.settings import Settings, SettingsError

        with pytest.raises(SettingsError):
            Settings.from_env({"CLASSIFY_TRASH_DAYS": raw})
