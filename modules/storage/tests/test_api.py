"""The endpoints Admin calls."""

import pytest

from .conftest import LINA, put


def scan(client, times: int = 2):
    for _ in range(times):
        response = client.post("/admin/scan")
        assert response.status_code == 200
    return response.json()


def prepare(client, lina):
    """A baseline of one file, then a new and an updated one — three settled scans in all."""
    put(lina, "maths/a.docx", "one")
    scan(client)
    put(lina, "maths/new.docx", "hello")
    put(lina, "maths/a.docx", "one and more")
    scan(client)


class TestHealth:
    def test_health(self, client, share):
        body = client.get("/health").json()
        body.pop("memory_mib")  # an int on Linux, None elsewhere (ADR-0054)
        assert body == {"status": "ok", "root_exists": True, "children": 2}

    def test_memory(self, client):
        body = client.get("/memory").json()
        assert set(body) == {"memory_mib"}
        assert set(client.get("/disk").json()) == {"databases", "files_bytes", "program_bytes"}  # ADR-0086
        assert body["memory_mib"] is None or body["memory_mib"] > 0


class TestFiles:
    def test_recent_changes_newest_first_with_name_and_course(self, client, lina):
        prepare(client, lina)

        files = client.get("/admin/files").json()

        assert {(f["kind"], f["path"]) for f in files} == {
            ("new", "maths/new.docx"),
            ("updated", "maths/a.docx"),
        }
        first = files[0]
        assert first["child_id"] == "lina"
        assert first["name"] in ("new.docx", "a.docx")
        assert first["folder"] == "maths"
        assert first["at"].endswith(("+01:00", "+02:00"))  # local time, Europe/Paris
        assert [f["id"] for f in files] == sorted((f["id"] for f in files), reverse=True)

    def test_a_file_at_the_top_of_the_childs_folder_has_no_course(self, client, lina):
        put(lina, "a.docx")
        scan(client)
        put(lina, "top.docx")
        scan(client)

        (file,) = client.get("/admin/files").json()

        assert (file["path"], file["name"], file["folder"]) == ("top.docx", "top.docx", "")

    def test_it_can_be_filtered_by_child_and_kind(self, client, share, lina):
        (share / "Jade Martin").mkdir()
        put(share, "Jade Martin/j.docx")
        prepare(client, lina)
        put(share, "Jade Martin/j2.docx")
        scan(client)

        lina_only = client.get("/admin/files", params={"child_id": "lina"}).json()
        jade_only = client.get("/admin/files", params={"child_id": "jade"}).json()
        updated = client.get("/admin/files", params={"kind": "updated"}).json()

        assert {f["child_id"] for f in lina_only} == {"lina"}
        assert [f["path"] for f in jade_only] == ["j2.docx"]
        assert [f["path"] for f in updated] == ["maths/a.docx"]

    def test_the_limit_caps_the_answer(self, client, lina):
        put(lina, "a.docx")
        scan(client)
        for n in range(4):
            put(lina, f"n{n}.docx")
        scan(client)

        assert len(client.get("/admin/files", params={"limit": 2}).json()) == 2

    def test_since_keeps_only_changes_at_or_after_it(self, client, lina):
        prepare(client, lina)

        future = client.get("/admin/files", params={"since": "2999-01-01T00:00:00Z"}).json()
        past = client.get("/admin/files", params={"since": "2000-01-01T00:00:00+02:00"}).json()

        assert future == []
        assert len(past) == 2

    def test_before_pages_through_the_history_without_gaps_or_repeats(self, client, lina):
        put(lina, "a.docx")
        scan(client)
        for n in range(5):  # one scan: the same time, so the id breaks the tie
            put(lina, f"n{n}.docx")
        scan(client)
        everything = client.get("/admin/files").json()

        assert client.get("/admin/files", params={"before": "2000-01-01T00:00:00Z"}).json() == []
        first = client.get("/admin/files", params={"before": "2999-01-01T00:00:00Z", "limit": 1})
        assert (len(first.json()), first.headers["X-Total-Count"]) == (1, "5")
        assert len(client.get("/admin/files", params={"before": "2999-01-01T00:00:00Z"}).json()) == 5
        seen, last = [], None
        while True:
            params = {"limit": 2, "before": "2999-01-01T00:00:00Z"}
            if last:
                params = {"limit": 2, "before": last["at"], "before_id": last["id"]}
            page = client.get("/admin/files", params=params).json()
            if not page:
                break
            seen += page
            last = page[-1]
        assert [f["id"] for f in seen] == [f["id"] for f in everything]

    @pytest.mark.parametrize(
        "params",
        [{"limit": 0}, {"limit": 501}, {"kind": "exploded"}, {"since": "not a date"}],
    )
    def test_bad_input_is_a_422(self, client, params):
        assert client.get("/admin/files", params=params).status_code == 422

    def test_removals_are_listed_without_a_size(self, client, lina):
        gone = put(lina, "a.docx")
        put(lina, "keep.docx")
        scan(client)
        gone.unlink()
        scan(client)

        (file,) = client.get("/admin/files", params={"kind": "removed"}).json()

        assert (file["path"], file["size"]) == ("a.docx", None)


class TestProvider:
    def test_it_says_what_is_watched_and_how(self, client, lina):
        put(lina, "a.docx")
        scan(client)

        body = client.get("/admin/provider").json()

        assert body["provider"] == "folder"
        assert body["scan_seconds"] == 0
        assert "@eaDir" in body["ignore"]
        by_id = {c["id"]: c for c in body["children"]}
        assert by_id["lina"]["folder"] == LINA
        assert by_id["lina"]["exists"] is True
        assert by_id["lina"]["baselined"] is True
        assert by_id["lina"]["files"] == 1
        assert by_id["jade"]["exists"] is False  # no folder for her yet: simply not watched

    def test_a_childs_folder_that_does_not_exist_yet_is_not_an_error(self, client):
        body = client.get("/admin/provider").json()

        assert all(c["exists"] is False for c in body["children"])


class TestScan:
    def test_it_looks_now_and_reports_what_it_found(self, client, lina):
        put(lina, "a.docx")
        scan(client)
        put(lina, "b.docx")

        client.post("/admin/scan")
        report = client.post("/admin/scan").json()

        assert report == {"new": 1, "updated": 0, "removed": 0, "children": 2}

    def test_without_the_share_mounted_it_says_so(self, tmp_path):
        from fastapi.testclient import TestClient

        from app.main import create_app

        from .conftest import make_children, make_settings

        settings = make_settings(tmp_path, STORAGE_ROOT=str(tmp_path / "not-mounted"))
        with TestClient(create_app(settings, make_children())) as client:
            assert client.post("/admin/scan").status_code == 503
            assert client.get("/health").json()["root_exists"] is False


class TestThereIsNoWritingApi:
    """The module cannot change a file, and nothing in its API even tries to."""

    def test_the_only_other_routes_are_the_scan_and_emptying_the_list_of_changes(self, client):
        # Read from the published schema: it lists every route, however routers are nested.
        paths = client.get("/openapi.json").json()["paths"]
        changing = {
            (path, method) for path, ops in paths.items() for method in ops if method != "get"
        }

        # The two deletes remove notes that a file changed, never a file (ADR-0067).
        assert changing == {
            ("/admin/scan", "post"),
            ("/admin/files/history", "delete"),
            ("/admin/files/{event_id}", "delete"),
        }


class TestDeleteHistory:
    def test_one_change_then_all_of_them_and_no_file_is_touched(self, client, lina):
        prepare(client, lina)
        first, second = client.get("/admin/files").json()

        assert client.delete(f"/admin/files/{first['id']}").json() == {"deleted": 1}
        assert client.delete(f"/admin/files/{first['id']}").status_code == 404
        assert [f["id"] for f in client.get("/admin/files").json()] == [second["id"]]
        kept = client.delete("/admin/files/history", params={"before": "2020-01-01T00:00:00Z"})
        assert kept.json() == {"deleted": 0}
        other = {"before": "2100-01-01T00:00:00Z", "child": "someone-else"}
        assert client.delete("/admin/files/history", params=other).json() == {"deleted": 0}
        everything = client.delete("/admin/files/history", params={"before": "2100-01-01T00:00:00Z"})
        assert everything.json() == {"deleted": 1}
        assert client.get("/admin/files").json() == []
        assert (lina / "maths" / "new.docx").exists()
        assert scan(client) == {"new": 0, "updated": 0, "removed": 0, "children": 2}
