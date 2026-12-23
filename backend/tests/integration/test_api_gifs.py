"""
Integration tests for the GIF review API endpoints (app/api/gifs.py).

Uses the FastAPI TestClient (see conftest.py for the `client` fixture) with an
overridden get_db (same pattern as test_api_tasks.py::mocked_children) and the
GIF storage roots monkeypatched to a tmp_path — no real network, no writes
under backend/data/gifs/.

To run just this file:
    pytest tests/integration/test_api_gifs.py -v
"""
import pytest


@pytest.fixture
def gif_db(monkeypatch, tmp_path):
    """Overrides get_db with an isolated in-memory SQLite DB and redirects the
    GIF storage roots to tmp_path. Yields a session factory for direct setup."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    import app.services.gifs as gifs_module
    from app import models  # noqa: F401 — register models on Base before create_all
    from app.db.session import Base, get_db
    from app.main import app

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(gifs_module, "GIF_PENDING_ROOT", tmp_path / "pending")
    monkeypatch.setattr(gifs_module, "GIF_APPROVED_ROOT", tmp_path / "approved")

    yield TestSession

    app.dependency_overrides.clear()


def _add_candidate(session_factory, **kwargs):
    from app.models import GifCandidate

    defaults = {"giphy_id": "g1", "child_id": "child1", "keyword": "ferrari", "title": "A GIF"}
    defaults.update(kwargs)
    session = session_factory()
    try:
        row = GifCandidate(**defaults)
        session.add(row)
        session.commit()
        session.refresh(row)
        return row.id
    finally:
        session.close()


def _write_pending_file(child_id: str, giphy_id: str) -> None:
    import app.services.gifs as gifs_module

    path = gifs_module.pending_path(child_id, giphy_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"gif-bytes")


class TestListPending:
    def test_returns_only_pending(self, client, gif_db):
        _add_candidate(gif_db, giphy_id="g1", status="pending")
        _add_candidate(gif_db, giphy_id="g2", status="approved")

        response = client.get("/gifs/pending")

        assert response.status_code == 200
        ids = {row["id"] for row in response.json()}
        assert len(ids) == 1


class TestGetPendingFile:
    def test_returns_file_bytes(self, client, gif_db):
        candidate_id = _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="pending")
        _write_pending_file("child1", "g1")

        response = client.get(f"/gifs/pending/{candidate_id}/file")

        assert response.status_code == 200
        assert response.content == b"gif-bytes"

    def test_missing_file_returns_404(self, client, gif_db):
        candidate_id = _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="pending")

        response = client.get(f"/gifs/pending/{candidate_id}/file")

        assert response.status_code == 404

    def test_unknown_id_returns_404(self, client, gif_db):
        response = client.get("/gifs/pending/999/file")
        assert response.status_code == 404


class TestDecideAll:
    def _two(self, gif_db):
        ids = []
        for giphy_id in ("g1", "g2"):
            ids.append(_add_candidate(gif_db, giphy_id=giphy_id, child_id="child1", status="pending"))
            _write_pending_file("child1", giphy_id)
        return ids

    def test_keep_all(self, client, gif_db):
        ids = self._two(gif_db)

        response = client.post("/gifs/pending/decide", json={"decision": "keep", "ids": ids})

        assert response.status_code == 200
        assert (response.json()["pending_count"], response.json()["approved_count"]) == (0, 2)

    def test_discard_all_deletes_the_files(self, client, gif_db):
        import app.services.gifs as gifs_module

        ids = self._two(gif_db)

        response = client.post("/gifs/pending/decide", json={"decision": "discard", "ids": ids})

        assert (response.json()["pending_count"], response.json()["approved_count"]) == (0, 0)
        assert not gifs_module.pending_path("child1", "g1").exists()

    def test_a_gif_that_was_not_named_still_waits(self, client, gif_db):
        first, second = self._two(gif_db)

        client.post("/gifs/pending/decide", json={"decision": "keep", "ids": [first]})

        assert [row["id"] for row in client.get("/gifs/pending").json()] == [second]

    def test_kept_gifs_are_never_touched(self, client, gif_db):
        kept = _add_candidate(gif_db, giphy_id="g9", child_id="child1", status="approved")

        response = client.post("/gifs/pending/decide", json={"decision": "discard", "ids": [kept, 999]})

        assert response.json()["approved_count"] == 1

    def test_a_missing_file_does_not_stop_the_others(self, client, gif_db):
        ids = [_add_candidate(gif_db, giphy_id="gone", child_id="child1", status="pending"), *self._two(gif_db)]

        response = client.post("/gifs/pending/decide", json={"decision": "keep", "ids": ids})

        assert (response.json()["pending_count"], response.json()["approved_count"]) == (0, 2)


class TestDecide:
    def test_keep_moves_to_approved(self, client, gif_db):
        candidate_id = _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="pending")
        _write_pending_file("child1", "g1")

        response = client.post(f"/gifs/{candidate_id}/decide", json={"decision": "keep"})

        assert response.status_code == 200
        assert client.get("/gifs/pending").json() == []
        approved_ids = {row["id"] for row in client.get("/gifs/approved").json()}
        assert candidate_id in approved_ids

    def test_discard_removes_from_pending_and_blocks_redownload(self, client, gif_db):
        candidate_id = _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="pending")
        _write_pending_file("child1", "g1")

        response = client.post(f"/gifs/{candidate_id}/decide", json={"decision": "discard"})

        assert response.status_code == 200
        assert client.get("/gifs/pending").json() == []
        assert client.get("/gifs/approved").json() == []
        # The row must still exist (blocks re-download) — verify via stats, not a
        # public listing endpoint, since discarded GIFs are never listed anywhere.
        session = gif_db()
        try:
            from app.models import GifCandidate

            row = session.get(GifCandidate, candidate_id)
            assert row is not None
            assert row.status == "discarded"
        finally:
            session.close()

    def test_re_review_discard_from_approved(self, client, gif_db):
        """Back under the limit of kept GIFs — retiring an already-kept GIF."""
        candidate_id = _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="approved")
        import app.services.gifs as gifs_module

        approved_path = gifs_module.approved_path("child1", "g1")
        approved_path.parent.mkdir(parents=True, exist_ok=True)
        approved_path.write_bytes(b"gif-bytes")

        response = client.post(f"/gifs/{candidate_id}/decide", json={"decision": "discard"})

        assert response.status_code == 200
        assert client.get("/gifs/approved").json() == []
        assert not approved_path.exists()

    def test_unknown_id_returns_404(self, client, gif_db):
        response = client.post("/gifs/999/decide", json={"decision": "keep"})
        assert response.status_code == 404

    def test_invalid_decision_returns_422(self, client, gif_db):
        candidate_id = _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="pending")
        response = client.post(f"/gifs/{candidate_id}/decide", json={"decision": "maybe"})
        assert response.status_code == 422


class TestStats:
    def test_counts_match(self, client, gif_db):
        _add_candidate(gif_db, giphy_id="g1", status="pending")
        _add_candidate(gif_db, giphy_id="g2", status="pending")
        _add_candidate(gif_db, giphy_id="g3", status="approved")
        _add_candidate(gif_db, giphy_id="g4", status="discarded")

        body = client.get("/gifs/stats").json()

        assert body["pending_count"] == 2
        assert body["approved_count"] == 1

    def test_includes_daily_download_schedule(self, client, gif_db):
        from app.core.config import settings
        from app.services.gifs import DAILY_DOWNLOAD_HOUR

        body = client.get("/gifs/stats").json()

        assert body["daily_download_hour"] == DAILY_DOWNLOAD_HOUR
        assert body["timezone"] == settings.timezone


def _connect(gif_db):
    from app.models import GiphyConnection
    with gif_db() as db:
        db.merge(GiphyConnection(id="global", api_key="key", refused=False))
        db.commit()


def _one_child(gif_db, monkeypatch, giphy_keywords):
    from app.core.config import ChildConfig, settings
    from app.services.child_settings import set_giphy_keywords_override

    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "child1", "", "#000000", "t.json"),
    ])
    if giphy_keywords is not None:
        with gif_db() as db:
            set_giphy_keywords_override(db, "child1", giphy_keywords)


class TestTriggerGifDownload:
    def test_downloads_and_returns_count(self, client, gif_db, monkeypatch):
        import app.services.gifs as gifs_module

        _one_child(gif_db, monkeypatch, ["ferrari"])
        _connect(gif_db)
        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25: [
                {
                    "id": f"g{offset + i}", "title": "x",
                    "images": {"downsized": {"url": f"https://example.invalid/g{offset + i}.gif"}},
                }
                for i in range(limit)
            ],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        response = client.post("/children/child1/gifs/download")

        assert response.status_code == 200
        assert response.json() == {"child_id": "child1", "downloaded": gifs_module.DEFAULT_PER_DOWNLOAD}
        assert len(client.get("/gifs/pending").json()) == gifs_module.DEFAULT_PER_DOWNLOAD

    def test_not_connected_returns_409(self, client, gif_db, monkeypatch):

        _one_child(gif_db, monkeypatch, ["ferrari"])

        response = client.post("/children/child1/gifs/download")

        assert response.status_code == 409

    def test_no_keywords_returns_400(self, client, gif_db, monkeypatch):

        _one_child(gif_db, monkeypatch, [])
        _connect(gif_db)

        response = client.post("/children/child1/gifs/download")

        assert response.status_code == 400

    def test_unknown_child_returns_404(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, [])

        response = client.post("/children/unknown/gifs/download")

        assert response.status_code == 404

    @pytest.mark.parametrize(("problem", "status"), [("GiphySilentError", 502), ("GifStorageError", 507)])
    def test_what_went_wrong_has_its_own_status(self, client, gif_db, monkeypatch, problem, status):
        import app.services.gifs as gifs_module

        def fail(*_args, **_kwargs):
            raise getattr(gifs_module, problem)

        _one_child(gif_db, monkeypatch, ["ferrari"])
        _connect(gif_db)
        monkeypatch.setattr(gifs_module, "_download_for_child", fail)

        assert client.post("/children/child1/gifs/download").status_code == status

    def test_respects_disk_cap(self, client, gif_db, monkeypatch):

        _one_child(gif_db, monkeypatch, ["ferrari"])
        _connect(gif_db)
        client.put("/gifs/settings", json={"max_kept": 1})
        _add_candidate(gif_db, giphy_id="kept1", child_id="child1", status="approved")

        response = client.post("/children/child1/gifs/download")

        assert response.status_code == 200
        assert response.json() == {"child_id": "child1", "downloaded": 0}


class TestKeptLimit:
    def test_300_until_a_parent_changes_it_and_no_gif_is_deleted(self, client, gif_db):
        for i in range(3):
            _add_candidate(gif_db, giphy_id=f"kept{i}", child_id="child1", status="approved")
        assert client.get("/gifs/stats").json()["giphy_max_kept_on_disk"] == 300

        assert client.put("/gifs/settings", json={"max_kept": 2}).json()["giphy_max_kept_on_disk"] == 2
        assert client.put("/gifs/settings", json={"max_kept": 1}).status_code == 200

        stats = client.get("/gifs/stats").json()
        assert (stats["giphy_max_kept_on_disk"], stats["approved_count"]) == (1, 3)

    def test_a_number_that_makes_no_sense_is_refused(self, client, gif_db):
        for wrong in (0, -5, 10_001, "many"):
            assert client.put("/gifs/settings", json={"max_kept": wrong}).status_code == 422
        assert client.get("/gifs/stats").json()["giphy_max_kept_on_disk"] == 300


class TestPerDownload:
    def test_a_parent_chooses_within_what_giphy_allows(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, ["ferrari"])
        stats = client.get("/gifs/stats").json()
        assert (stats["per_download"], stats["per_download_max"], stats["children_with_keywords"]) == (15, 100, 1)

        client.put("/gifs/settings", json={"max_kept": 200})
        assert client.put("/gifs/settings", json={"per_download": 40}).json()["per_download"] == 40
        assert client.get("/gifs/stats").json()["giphy_max_kept_on_disk"] == 200  # left alone

        for wrong in (0, 101, "many"):
            assert client.put("/gifs/settings", json={"per_download": wrong}).status_code == 422
        assert client.get("/gifs/stats").json()["per_download"] == 40

    def test_giphy_s_hourly_limit_has_its_own_answer(self, client, gif_db, monkeypatch):
        import app.services.gifs as gifs_module

        def refuse(*args, **kwargs):
            raise gifs_module.GiphyLimitError

        _one_child(gif_db, monkeypatch, ["ferrari"])
        _connect(gif_db)
        monkeypatch.setattr(gifs_module, "search_giphy", refuse)

        assert client.post("/children/child1/gifs/download").status_code == 429


class TestGiphyConnection:
    """The key is pasted in Admin, tried with Giphy, and never given back (ADR-0068)."""

    def _giphy(self, monkeypatch, answer=None):
        import app.services.gifs as gifs_module

        tried = []

        def search(api_key, *args, **kwargs):
            tried.append(api_key)
            if answer is not None:
                raise answer
            return []

        monkeypatch.setattr(gifs_module, "search_giphy", search)
        return tried

    def test_a_key_that_works_is_kept_and_never_shown(self, client, gif_db, monkeypatch):
        tried = self._giphy(monkeypatch)
        assert client.get("/kiosk/giphy/status").json() == {"state": "not_set"}

        answers = [
            client.put("/gifs/giphy-key", json={"api_key": "  a-secret-key\n"}),
            client.get("/gifs/stats"),
            client.get("/kiosk/giphy/status"),
        ]

        assert tried == ["a-secret-key"]
        assert [r.status_code for r in answers] == [200, 200, 200]
        assert answers[1].json()["giphy"] == "ok"
        assert answers[2].json() == {"state": "ok"}
        assert not any("a-secret-key" in r.text for r in answers)

        assert client.delete("/gifs/giphy-key").json()["giphy"] == "not_set"

    def test_a_key_that_fails_leaves_the_one_in_place(self, client, gif_db, monkeypatch):
        import urllib.error

        import app.services.gifs as gifs_module
        from app.models import GiphyConnection

        _connect(gif_db)
        for answer, status in (
            (gifs_module.GiphyKeyRefusedError(), 422),
            (gifs_module.GiphyLimitError(), 429),
            (urllib.error.URLError("no network"), 502),
        ):
            self._giphy(monkeypatch, answer)
            response = client.put("/gifs/giphy-key", json={"api_key": "another-one"})
            assert response.status_code == status
            assert "another-one" not in response.text

        with gif_db() as db:
            assert db.get(GiphyConnection, "global").api_key == "key"
        assert client.put("/gifs/giphy-key", json={"api_key": ""}).status_code == 422


    def test_off_and_on_again_without_the_key(self, client, gif_db, monkeypatch):
        import app.services.gifs as gifs_module

        assert client.put("/gifs/giphy-paused", json={"paused": True}).json()["giphy"] == "not_set"
        _connect(gif_db)
        client.put("/gifs/giphy-paused", json={"paused": True})
        assert client.get("/kiosk/giphy/status").json() == {"state": "paused"}
        with gif_db() as db:
            assert gifs_module.run_daily_gif_download(db) == {}
            with pytest.raises(gifs_module.GiphyNotConnectedError):
                gifs_module._giphy_key(db)
        assert client.put("/gifs/giphy-paused", json={"paused": False}).json()["giphy"] == "ok"
        with gif_db() as db:
            assert gifs_module._giphy_key(db) == "key"

        # A new key means on, and erasing the key forgets the pause as well.
        client.put("/gifs/giphy-paused", json={"paused": True})
        self._giphy(monkeypatch)
        assert client.put("/gifs/giphy-key", json={"api_key": "new"}).json()["giphy"] == "ok"
        client.put("/gifs/giphy-paused", json={"paused": True})
        client.delete("/gifs/giphy-key")
        _connect(gif_db)
        assert client.get("/gifs/stats").json()["giphy"] == "ok"


class TestGiphyKeywords:
    def test_cute_cats_until_a_parent_chooses(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, None)

        response = client.get("/children/child1/giphy-keywords")

        assert response.status_code == 200
        body = response.json()
        assert body == {"child_id": "child1", "keywords": ["cute cats"], "is_override": False}

    def test_get_unknown_child_returns_404(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, [])

        response = client.get("/children/unknown/giphy-keywords")

        assert response.status_code == 404

    def test_put_sets_an_override_that_survives_further_gets(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, ["ferrari"])

        response = client.put("/children/child1/giphy-keywords", json={"keywords": ["dinosaurs", "space"]})

        assert response.status_code == 200
        assert response.json() == {"child_id": "child1", "keywords": ["dinosaurs", "space"], "is_override": True}
        assert client.get("/children/child1/giphy-keywords").json()["keywords"] == ["dinosaurs", "space"]

    def test_put_unknown_child_returns_404(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, [])

        response = client.put("/children/unknown/giphy-keywords", json={"keywords": ["dinosaurs"]})

        assert response.status_code == 404

    def test_delete_goes_back_to_cute_cats(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, ["ferrari"])
        client.put("/children/child1/giphy-keywords", json={"keywords": ["dinosaurs"]})

        response = client.delete("/children/child1/giphy-keywords")

        assert response.status_code == 200
        assert response.json() == {"child_id": "child1", "keywords": ["cute cats"], "is_override": False}

    def test_delete_unknown_child_returns_404(self, client, gif_db, monkeypatch):
        _one_child(gif_db, monkeypatch, [])

        response = client.delete("/children/unknown/giphy-keywords")

        assert response.status_code == 404


class TestChildGifs:
    def test_only_returns_this_childs_approved_gifs(self, client, gif_db):
        _add_candidate(gif_db, giphy_id="g1", child_id="child1", status="approved")
        _add_candidate(gif_db, giphy_id="g2", child_id="child2", status="approved")
        _add_candidate(gif_db, giphy_id="g3", child_id="child1", status="pending")

        response = client.get("/children/child1/gifs")

        assert response.status_code == 200
        assert [row["child_id"] for row in response.json()] == ["child1"]
