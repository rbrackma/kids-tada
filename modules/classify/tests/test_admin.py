from datetime import UTC, datetime

import pytest

from app import service as svc
from app.db import FILED, PENDING, Document, RuleOverrides, Store
from app.rules import RulesError
from app.service import DocumentService

from .conftest import CANTEEN_LETTER, MATHS_FOR_LINA, make_children, scan

# Says "Lili", which is not Lina's name until a parent teaches the classifier the nickname.
LETTER_FOR_LILI = (
    "Bulletin trimestriel de Lili\nConseil de classe, moyenne générale, appréciation.\n"
    "Contrôle de mathématiques : équation, fraction."
)


def row(service, name):
    with service._store.session() as db:
        return db.get(Document, svc.document_id(name))


# --- the service ------------------------------------------------------------------------


class TestStoredRules:
    def test_there_are_no_edits_at_first(self, service):
        assert service.overrides() == {}

    def test_edits_survive_a_restart(self, service, settings):
        service.save_overrides({"subjects": {"Chorale": {"strong": ["chorale"]}}})

        reopened_store = Store(settings.database_url)
        reopened_store.init()
        reopened = DocumentService(settings, reopened_store, make_children())

        assert reopened.overrides() == {"subjects": {"Chorale": {"strong": ["chorale"]}}}
        assert "Chorale" in svc.filing_subjects(reopened.rules())

    def test_saving_a_nickname_reclassifies_what_is_waiting(self, service, settings):
        scan(settings, "lili.pdf", LETTER_FOR_LILI)
        service.scan_once()
        assert row(service, "lili.pdf").child_id is None, "Lili is not Lina Martin, yet"

        report = service.save_overrides({"children": [{"id": "lina", "names": ["Lili"]}]})

        assert row(service, "lili.pdf").child_id == "lina"
        assert (report.checked, report.changed) == (1, 1)

    def test_a_removed_word_changes_the_proposal(self, service, settings):
        scan(
            settings,
            "vol.pdf",
            "Le volume d'un cône et le volume d'un cylindre. Calculer le volume.",
        )
        service.scan_once()
        assert row(service, "vol.pdf").subject == "Mathématiques"

        service.save_overrides({"subjects": {"Mathématiques": {"remove": ["volume"]}}})

        assert row(service, "vol.pdf").subject is None

    def test_a_document_that_did_not_change_is_not_counted_as_changed(self, service, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()

        report = service.save_overrides({"subjects": {"Chorale": {"strong": ["chorale"]}}})

        assert (report.checked, report.changed) == (1, 0)

    def test_filed_documents_are_history_and_left_alone(self, service, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        service.file(svc.document_id("a.pdf"), "lina", "Mathématiques")

        report = service.save_overrides({"subjects": {"Mathématiques": {"remove": ["équation"]}}})

        assert report.checked == 0
        assert (
            row(service, "a.pdf").state == FILED
            and row(service, "a.pdf").subject == "Mathématiques"
        )

    def test_a_custom_subject_can_be_filed_under_only_once_it_exists(self, service, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        doc_id = svc.document_id("a.pdf")

        with pytest.raises(svc.UnknownSubject):
            service.file(doc_id, "lina", "Chorale")

        service.save_overrides({"subjects": {"Chorale": {"strong": ["chorale"]}}})
        filed = service.file(doc_id, "lina", "Chorale")

        assert (settings.scan_dir / "Lina Martin" / "Chorale" / "a.pdf").is_file()
        assert filed.filed_subject == "Chorale"

    def test_rules_that_would_not_validate_are_refused_and_nothing_is_stored(self, service):
        with pytest.raises(RulesError):
            service.save_overrides({"subjects": {"Autre": {"strong": ["x"]}}})

        assert service.overrides() == {}

    def test_clearing_returns_to_the_built_in_rules(self, service, settings):
        scan(settings, "lili.pdf", LETTER_FOR_LILI)
        service.scan_once()
        service.save_overrides({"children": [{"id": "lina", "names": ["Lili"]}]})
        assert row(service, "lili.pdf").child_id == "lina"

        service.clear_overrides()

        assert service.overrides() == {}
        assert row(service, "lili.pdf").child_id is None

    def test_stored_rules_that_have_gone_bad_do_not_stop_documents_being_found(
        self, service, settings, caplog
    ):
        # e.g. written by a different version, or edited by hand in the database.
        with service._store.session() as db:
            db.add(
                RuleOverrides(
                    id=1, data={"nonsense": True}, updated_at=datetime.now(UTC).replace(tzinfo=None)
                )
            )
            db.commit()
        scan(settings, "a.pdf", MATHS_FOR_LINA)

        report = service.scan_once()

        assert report.new == 1 and row(service, "a.pdf").subject == "Mathématiques"
        assert "Ignoring the stored rules" in caplog.text

    def test_recent_lists_every_state_newest_first(self, service, settings):
        scan(settings, "old.pdf", MATHS_FOR_LINA, age_seconds=7200)
        scan(settings, "new.pdf", CANTEEN_LETTER, age_seconds=60)
        service.scan_once()
        service.file(svc.document_id("old.pdf"), "lina", "Mathématiques")

        recent = service.recent()

        assert [d.filename for d in recent] == ["new.pdf", "old.pdf"]
        assert [d.state for d in recent] == [PENDING, FILED]


# --- the API ----------------------------------------------------------------------------


class TestRulesApi:
    def test_the_default_rules_show_every_built_in_word_untouched(self, client):
        body = client.get("/admin/rules").json()

        assert body["customised"] is False
        assert body["languages"] == ["de", "en", "es"]
        assert [(c["id"], c["name"], c["aliases"]) for c in body["children"]] == [
            ("lina", "Lina Martin", []),
            ("jade", "Jade Martin", []),
        ]
        maths = next(s for s in body["subjects"] if s["name"] == "Mathématiques")
        assert maths["builtin"] and not maths["customised"]
        assert {"word": "maths", "source": "builtin", "removed": False} in maths["strong"]

    def test_saving_returns_the_new_rules_and_what_it_changed(self, client, settings):
        scan(settings, "lili.pdf", LETTER_FOR_LILI)
        client.post("/documents/rescan")

        response = client.put(
            "/admin/rules",
            json={
                "children": [{"id": "lina", "names": ["Lili"]}],
                "subjects": {
                    "Mathématiques": {"keywords": ["sinus"], "remove": ["volume"]},
                    "Chorale": {"strong": ["chorale"]},
                },
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["reclassified"] == {"checked": 1, "changed": 1}
        rules = body["rules"]
        assert rules["customised"] is True
        assert next(c for c in rules["children"] if c["id"] == "lina")["aliases"] == ["Lili"]
        maths = next(s for s in rules["subjects"] if s["name"] == "Mathématiques")
        assert {"word": "sinus", "source": "custom", "removed": False} in maths["keywords"]
        assert {"word": "volume", "source": "builtin", "removed": True} in maths["keywords"]
        assert rules["subjects"][-1]["name"] == "Chorale"
        assert client.get("/admin/rules").json()["customised"] is True, "and it is kept"

    def test_the_kiosk_side_sees_a_new_subject_at_once(self, client, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        assert "Chorale" not in client.get("/subjects").json()["subjects"]

        client.put("/admin/rules", json={"subjects": {"Chorale": {"strong": ["chorale"]}}})

        subjects = client.get("/subjects").json()["subjects"]
        assert "Chorale" in subjects and subjects[-1] == "Autre"
        doc_id = svc.document_id("a.pdf")
        response = client.post(
            f"/documents/{doc_id}/file", json={"child_id": "lina", "subject": "Chorale"}
        )
        assert response.status_code == 200

    def test_an_untouched_subject_and_a_child_without_nicknames_are_not_stored(self, client):
        client.put(
            "/admin/rules",
            json={
                "children": [{"id": "lina", "names": []}],
                "subjects": {"Mathématiques": {"strong": [], "keywords": [], "remove": []}},
            },
        )

        assert client.get("/admin/rules").json()["customised"] is False

    def test_the_childs_own_name_is_not_listed_as_an_alias(self, client):
        client.put(
            "/admin/rules", json={"children": [{"id": "lina", "names": ["Lina Martin", "Lili"]}]}
        )

        lina = client.get("/admin/rules").json()["children"][0]

        assert lina["aliases"] == ["Lili"]

    @pytest.mark.parametrize(
        "body,fragment",
        [
            ({"subjects": {"Autre": {"strong": ["x"]}}}, "reserved"),
            ({"subjects": {"../etc": {"strong": ["x"]}}}, "not allowed in a folder name"),
            ({"subjects": {"Italien": {"strong": ["x"], "language": "it"}}}, "cannot be detected"),
        ],
    )
    def test_rules_that_do_not_validate_are_refused_with_the_reason(self, client, body, fragment):
        response = client.put("/admin/rules", json=body)

        assert response.status_code == 422
        assert fragment in response.json()["detail"]
        assert client.get("/admin/rules").json()["customised"] is False, "nothing was stored"

    @pytest.mark.parametrize(
        "body",
        [
            {"subjects": {"X": {"keywrods": ["a"]}}},  # a typo must not pass silently
            {"subjects": {"X": {"strong": [""]}}},
            {"subjects": {"X": {"strong": ["w" * 81]}}},
            {"unknown": 1},
            {"subjects": {"X": "not an object"}},
        ],
    )
    def test_malformed_requests_are_rejected_by_validation(self, client, body):
        assert client.put("/admin/rules", json=body).status_code == 422

    def test_an_unreasonable_number_of_words_is_refused(self, client):
        words = [f"mot{n}" for n in range(501)]

        assert (
            client.put("/admin/rules", json={"subjects": {"X": {"keywords": words}}}).status_code
            == 422
        )

    def test_reset_discards_every_edit(self, client):
        client.put("/admin/rules", json={"subjects": {"Chorale": {"strong": ["chorale"]}}})

        body = client.delete("/admin/rules").json()

        assert body["rules"]["customised"] is False
        assert all(s["builtin"] for s in body["rules"]["subjects"])

    def test_the_admin_app_on_its_own_port_may_call_this_from_a_browser(self, client):
        response = client.options(
            "/admin/rules",
            headers={
                "Origin": "http://192.168.1.50:9999",
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://192.168.1.50:9999"


class TestDocumentsApi:
    def test_recent_scans_carry_the_words_behind_each_decision(self, client, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        scan(settings, "letter.pdf", CANTEEN_LETTER)
        client.post("/documents/rescan")

        docs = {d["filename"]: d for d in client.get("/admin/documents").json()}

        maths = docs["a.pdf"]
        assert (maths["state"], maths["status"], maths["child_id"]) == (PENDING, "ready", "lina")
        assert maths["subject"] == "Mathématiques" and maths["doc_type"] == "Contrôle"
        assert any("équation" in line for line in maths["reasons"])
        assert maths["scanned_at"].endswith(("+02:00", "+01:00"))
        letter = docs["letter.pdf"]
        assert letter["child_id"] is None and letter["status"] == "needs_child"

    def test_a_filed_document_shows_what_was_chosen_next_to_what_was_proposed(
        self, client, settings
    ):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        client.post(
            f"/documents/{svc.document_id('a.pdf')}/file",
            json={"child_id": "lina", "subject": "Physique-Chimie"},
        )

        (doc,) = client.get("/admin/documents").json()

        assert doc["state"] == FILED
        assert (doc["subject"], doc["filed_subject"]) == ("Mathématiques", "Physique-Chimie")
        assert doc["filed_path"] == "Lina Martin/Physique-Chimie/a.pdf"

    @pytest.mark.parametrize("limit", [0, 201, -1])
    def test_the_page_size_is_bounded(self, client, limit):
        assert client.get("/admin/documents", params={"limit": limit}).status_code == 422

    def test_reclassify_reports_how_many_it_looked_at_and_how_many_changed(self, client, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")

        assert client.post("/admin/documents/reclassify").json() == {"checked": 1, "changed": 0}

    def test_a_parent_can_assign_a_document_to_a_child_by_hand(self, client, settings):
        scan(settings, "letter.pdf", CANTEEN_LETTER)
        client.post("/documents/rescan")
        doc_id = svc.document_id("letter.pdf")

        response = client.post(f"/admin/documents/{doc_id}/child", json={"child_id": "lina"})

        assert response.status_code == 200
        assert response.json()["child_id"] == "lina"
        assert client.get("/admin/documents").json()[0]["child_id"] == "lina"

    def test_a_parent_can_clear_an_assignment(self, client, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        doc_id = svc.document_id("a.pdf")

        response = client.post(f"/admin/documents/{doc_id}/child", json={"child_id": None})

        assert response.json()["child_id"] is None

    def test_assigning_to_an_unknown_child_is_rejected(self, client, settings):
        scan(settings, "letter.pdf", CANTEEN_LETTER)
        client.post("/documents/rescan")
        doc_id = svc.document_id("letter.pdf")

        response = client.post(f"/admin/documents/{doc_id}/child", json={"child_id": "nobody"})

        assert response.status_code == 422

    def test_assigning_an_unknown_document_is_a_404(self, client):
        response = client.post(
            "/admin/documents/0123456789abcdef/child", json={"child_id": "lina"}
        )

        assert response.status_code == 404

    def test_a_filed_document_cannot_be_reassigned_from_admin(self, client, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        doc_id = svc.document_id("a.pdf")
        client.post(
            f"/documents/{doc_id}/file", json={"child_id": "lina", "subject": "Mathématiques"}
        )

        response = client.post(f"/admin/documents/{doc_id}/child", json={"child_id": "jade"})

        assert response.status_code == 409


class TestForcedChildRule:
    def test_a_forced_child_is_proposed_without_any_name_in_the_text(self, client, settings):
        scan(settings, "letter.pdf", CANTEEN_LETTER)
        client.post("/documents/rescan")

        response = client.put(
            "/admin/rules", json={"children": [{"id": "lina", "names": [], "forced": True}]}
        )

        assert response.status_code == 200
        rules = response.json()["rules"]
        assert next(c for c in rules["children"] if c["id"] == "lina")["forced"] is True
        assert next(c for c in rules["children"] if c["id"] == "jade")["forced"] is False
        docs = client.get("/admin/documents").json()
        assert docs[0]["child_id"] == "lina"

    def test_two_children_cannot_both_be_forced(self, client):
        response = client.put(
            "/admin/rules",
            json={
                "children": [
                    {"id": "lina", "names": [], "forced": True},
                    {"id": "jade", "names": [], "forced": True},
                ]
            },
        )

        assert response.status_code == 422
        assert "only one child" in response.json()["detail"]


class TestSchemaApi:
    def test_a_freshly_created_database_is_up_to_date(self, client):
        response = client.get("/admin/schema")

        assert response.json() == {"up_to_date": True, "pending": [], "blocked": []}

    def test_a_missing_column_is_reported_and_can_be_added(self, client, settings):
        from sqlalchemy import text as sql

        engine = client.app.state.store.engine
        with engine.begin() as connection:
            connection.execute(sql("ALTER TABLE documents DROP COLUMN child_manual"))

        status = client.get("/admin/schema").json()
        assert status["up_to_date"] is False
        assert status["pending"] == [
            {
                "table": "documents",
                "column": "child_manual",
                "definition": '"child_manual" BOOLEAN NOT NULL DEFAULT 0',
            }
        ]

        upgraded = client.post("/admin/schema/upgrade").json()
        assert upgraded["up_to_date"] is True
        assert client.get("/admin/schema").json()["up_to_date"] is True


def test_a_refused_name_carries_a_code_for_admin(client):
    response = client.put("/admin/rules", json={"subjects": {"Autre": {"strong": ["x"]}}}, headers={"Origin": "http://nas:9999"})
    assert response.headers["X-Error-Code"] == "name_reserved"
    assert "X-Error-Code" in response.headers["access-control-expose-headers"]  # or the browser hides it
