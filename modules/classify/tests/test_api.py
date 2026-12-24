from app import service as svc

from .conftest import CANTEEN_LETTER, MATHS_FOR_LINA, scan


def rescan(client):
    return client.post("/documents/rescan")


def file_doc(client, doc_id, child, subject):
    return client.post(f"/documents/{doc_id}/file", json={"child_id": child, "subject": subject})


def test_health_reports_what_the_module_can_see(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    rescan(client)

    body = client.get("/health").json()
    body.pop("memory_mib")  # an int on Linux, None elsewhere (ADR-0054)

    assert body == {"status": "ok", "scan_dir_exists": True, "children": 2, "pending": 1}


def test_subjects_are_the_fixed_list_with_autre_last(client):
    subjects = client.get("/subjects").json()["subjects"]

    assert "Mathématiques" in subjects and "Administratif" in subjects
    assert subjects[-1] == "Autre"


def test_a_childs_documents_carry_the_proposal_and_its_runners_up(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    assert rescan(client).json() == {"new": 1, "reclassified": 0, "gone": 0}

    (doc,) = client.get("/documents", params={"child_id": "lina"}).json()

    assert doc["id"] == svc.document_id("a.pdf") and doc["filename"] == "a.pdf"
    assert doc["child_id"] == "lina" and doc["status"] == "ready"
    assert doc["proposal"]["subject"] == "Mathématiques"
    assert 0 < doc["proposal"]["confidence"] <= 1
    assert isinstance(doc["proposal"]["alternatives"], list)
    assert doc["doc_type"] == "Contrôle"
    assert doc["scanned_at"].endswith(("+02:00", "+01:00")), "shown in the household's timezone"


def test_the_words_behind_a_proposal_are_only_sent_when_asked_for(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    rescan(client)

    plain = client.get("/documents").json()[0]
    detailed = client.get("/documents", params={"detail": "true"}).json()[0]

    assert plain["reasons"] is None, "a child's screen has no use for the rule internals"
    assert any("équation" in line for line in detailed["reasons"])


def test_one_child_never_sees_anothers_or_unassigned_documents(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    scan(settings, "letter.pdf", CANTEEN_LETTER)
    rescan(client)

    lina = client.get("/documents", params={"child_id": "lina"}).json()
    assert [d["filename"] for d in lina] == ["a.pdf"]
    assert client.get("/documents", params={"child_id": "jade"}).json() == []
    assert len(client.get("/documents").json()) == 2


def test_accepting_files_the_document_and_reports_it_matched_the_proposal(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    rescan(client)
    doc_id = svc.document_id("a.pdf")

    response = file_doc(client, doc_id, "lina", "Mathématiques")

    assert response.status_code == 200
    assert response.json() == {
        "id": doc_id,
        "state": "filed",
        "filed_subject": "Mathématiques",
        "filed_path": "Lina Martin/Mathématiques/a.pdf",
        "accepted_proposal": True,
        "course": True,
    }
    assert (settings.scan_dir / "Lina Martin" / "Mathématiques" / "a.pdf").is_file()
    assert client.get("/documents", params={"child_id": "lina"}).json() == []


def test_a_correction_is_reported_as_not_matching_the_proposal(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    rescan(client)

    response = file_doc(client, svc.document_id("a.pdf"), "lina", "SVT")

    assert response.json()["accepted_proposal"] is False


def test_each_way_filing_can_fail_has_its_own_status(client, settings):
    scan(settings, "a.pdf", MATHS_FOR_LINA)
    rescan(client)
    doc_id = svc.document_id("a.pdf")

    assert file_doc(client, "0123456789abcdef", "lina", "Autre").status_code == 404
    assert file_doc(client, doc_id, "jade", "Autre").status_code == 403  # someone else's
    assert file_doc(client, doc_id, "lina", "../../etc").status_code == 422  # not in the list
    assert (settings.scan_dir / "a.pdf").is_file(), "refused requests must not move anything"
    assert file_doc(client, doc_id, "lina", "Mathématiques").status_code == 200
    assert file_doc(client, doc_id, "lina", "Mathématiques").status_code == 409  # twice

    scan(settings, "b.pdf", MATHS_FOR_LINA)
    rescan(client)
    (settings.scan_dir / "b.pdf").unlink()
    assert file_doc(client, svc.document_id("b.pdf"), "lina", "Autre").status_code == 410


def test_a_malformed_filing_request_is_rejected_by_validation(client):
    assert client.post("/documents/abc/file", json={"subject": "Autre"}).status_code == 422


def test_memory_is_cheap_and_reports_its_own_figure(client):
    # An int in the container (Linux /proc), None elsewhere — ADR-0054.
    body = client.get("/memory").json()
    assert set(body) == {"memory_mib"}
    assert set(client.get("/disk").json()) == {"databases", "files_bytes", "program_bytes"}  # ADR-0086
    assert body["memory_mib"] is None or body["memory_mib"] > 0
