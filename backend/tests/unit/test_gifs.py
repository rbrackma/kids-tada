"""
Unit tests for the daily GIF download service (app/services/gifs.py).

Giphy is fully mocked — no real network calls. GIF_PENDING_ROOT/GIF_APPROVED_ROOT
are monkeypatched to a tmp_path so nothing touches backend/data/gifs/.

`split_evenly` (app/utils.py) is covered by its own doctest (pytest --doctest-modules)
— no separate test class for it here.

To run just this file:
    pytest tests/unit/test_gifs.py -v
"""
import pytest


def _children(db, monkeypatch, *, keywords: dict):
    """keywords: dict[child_id, list[str]] — only children with a non-empty list take part."""
    from app.core.config import ChildConfig, settings
    from app.services.child_settings import set_giphy_keywords_override
    children = [
        ChildConfig(cid, cid, "", "#000000", "t.json") for cid in keywords
    ]
    for cid, kws in keywords.items():
        set_giphy_keywords_override(db, cid, kws)
    monkeypatch.setitem(settings.__pydantic_private__, "_children", children)


def _connect(db, api_key="key"):
    from app.models import GiphyConnection
    db.merge(GiphyConnection(id="global", api_key=api_key, refused=False))
    db.commit()


def _fake_gif(giphy_id: str) -> dict:
    return {
        "id": giphy_id,
        "title": f"gif {giphy_id}",
        "images": {"downsized": {"url": f"https://example.invalid/{giphy_id}.gif?cb=1"}},
    }


def _patch_storage(monkeypatch, gifs_module, tmp_path):
    monkeypatch.setattr(gifs_module, "GIF_PENDING_ROOT", tmp_path / "pending")
    monkeypatch.setattr(gifs_module, "GIF_APPROVED_ROOT", tmp_path / "approved")


class TestRunDailyGifDownload:
    def test_skips_without_api_key(self, db, monkeypatch):
        from app.services.gifs import run_daily_gif_download

        _children(db, monkeypatch, keywords={"child1": ["ferrari"]})

        assert run_daily_gif_download(db) == {}

    def test_skips_when_no_child_has_keywords(self, db, monkeypatch):
        from app.services.gifs import run_daily_gif_download

        _children(db, monkeypatch, keywords={"child1": []})
        _connect(db)

        assert run_daily_gif_download(db) == {}

    def test_downloads_up_to_quota(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        gifs_module.set_per_download(db, 3)
        _children(db, monkeypatch, keywords={"child1": ["ferrari"]})

        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25: [_fake_gif(f"g{offset + i}") for i in range(5)],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        results = gifs_module.run_daily_gif_download(db)

        assert results == {"child1": 3}
        rows = db.query(GifCandidate).filter_by(child_id="child1").all()
        assert len(rows) == 3
        assert all(r.status == "pending" for r in rows)

    def test_each_child_gets_the_chosen_number(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        gifs_module.set_per_download(db, 2)
        _children(db, monkeypatch, keywords={"child1": ["ferrari"], "child2": ["minions"]})

        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25:
                [_fake_gif(f"{term}-{offset + i}") for i in range(5)],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        results = gifs_module.run_daily_gif_download(db)

        assert results == {"child1": 2, "child2": 2}
        assert db.query(GifCandidate).filter_by(child_id="child1").count() == 2
        assert db.query(GifCandidate).filter_by(child_id="child2").count() == 2

    def test_never_redownloads_a_discarded_id(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        gifs_module.set_per_download(db, 1)
        _children(db, monkeypatch, keywords={"child1": ["ferrari"]})

        db.add(GifCandidate(
            giphy_id="g0", child_id="child1", keyword="ferrari", title="x", status="discarded",
        ))
        db.commit()

        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25: [_fake_gif("g0"), _fake_gif("g1")],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        results = gifs_module.run_daily_gif_download(db)

        assert results == {"child1": 1}
        ids = {r.giphy_id for r in db.query(GifCandidate).filter_by(child_id="child1").all()}
        assert ids == {"g0", "g1"}

    def test_skips_once_disk_cap_reached(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        gifs_module.set_per_download(db, 10)
        gifs_module.set_max_kept(db, 1)
        _children(db, monkeypatch, keywords={"child1": ["ferrari"]})

        db.add(GifCandidate(
            giphy_id="kept1", child_id="child1", keyword="ferrari", title="x", status="approved",
        ))
        db.commit()

        called = []
        monkeypatch.setattr(gifs_module, "search_giphy", lambda *a, **k: called.append(1) or [])

        results = gifs_module.run_daily_gif_download(db)

        assert results == {}
        assert called == []


class TestRunManualGifDownloadForChild:
    def _child(self, db, keywords):
        from app.core.config import ChildConfig
        from app.services.child_settings import set_giphy_keywords_override
        set_giphy_keywords_override(db, "child1", keywords)
        return ChildConfig("child1", "child1", "", "#000000", "t.json")

    def test_downloads_as_many_as_a_night_does(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25: [_fake_gif(f"g{offset + i}") for i in range(limit)],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        downloaded = gifs_module.run_manual_gif_download_for_child(db, self._child(db, ["ferrari"]))

        assert downloaded == gifs_module.DEFAULT_PER_DOWNLOAD
        assert db.query(GifCandidate).filter_by(child_id="child1").count() == gifs_module.DEFAULT_PER_DOWNLOAD

    def test_looks_for_cute_cats_until_a_parent_chooses(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.services.child_settings import clear_giphy_keywords_override

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)

        seen_terms = []
        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25:
                seen_terms.append(term) or [_fake_gif(f"g{offset}")],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        child = self._child(db, ["dinosaurs"])
        gifs_module.run_manual_gif_download_for_child(db, child)
        assert set(seen_terms) == {"dinosaurs"}

        seen_terms.clear()
        clear_giphy_keywords_override(db, "child1")
        with pytest.raises(gifs_module.TooSoonError):  # each search counts at Giphy (ADR-0081)
            gifs_module.run_manual_gif_download_for_child(db, child)
        assert seen_terms == []
        gifs_module.pause.__init__()  # a minute later
        gifs_module.run_manual_gif_download_for_child(db, child)
        assert set(seen_terms) == {"cute cats"}

    def test_missing_api_key_raises(self, db, monkeypatch):
        import app.services.gifs as gifs_module


        with pytest.raises(gifs_module.GiphyNotConnectedError):
            gifs_module.run_manual_gif_download_for_child(db, self._child(db, ["ferrari"]))

    def test_no_keywords_raises(self, db, monkeypatch):
        import app.services.gifs as gifs_module
        from app.services.gifs import NoGiphyKeywordsError

        _connect(db)

        with pytest.raises(NoGiphyKeywordsError):
            gifs_module.run_manual_gif_download_for_child(db, self._child(db, []))

    def test_disk_cap_reached_returns_zero_without_searching(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        gifs_module.set_max_kept(db, 1)
        db.add(GifCandidate(
            giphy_id="kept1", child_id="child1", keyword="ferrari", title="x", status="approved",
        ))
        db.commit()

        called = []
        monkeypatch.setattr(gifs_module, "search_giphy", lambda *a, **k: called.append(1) or [])

        downloaded = gifs_module.run_manual_gif_download_for_child(db, self._child(db, ["ferrari"]))

        assert downloaded == 0
        assert called == []


class TestDecideGif:
    def test_keep_moves_pending_to_approved(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        row = GifCandidate(giphy_id="g1", child_id="child1", keyword="ferrari", title="x")
        db.add(row)
        db.commit()

        src = gifs_module.pending_path("child1", "g1")
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(b"gif-bytes")

        updated = gifs_module.decide_gif(db, row.id, "keep")

        assert updated.status == "approved"
        assert not src.exists()
        assert gifs_module.approved_path("child1", "g1").read_bytes() == b"gif-bytes"

    def test_discard_from_pending_deletes_file_keeps_row(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        row = GifCandidate(giphy_id="g1", child_id="child1", keyword="ferrari", title="x")
        db.add(row)
        db.commit()

        src = gifs_module.pending_path("child1", "g1")
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(b"gif-bytes")

        updated = gifs_module.decide_gif(db, row.id, "discard")

        assert updated.status == "discarded"
        assert not src.exists()
        assert db.query(GifCandidate).filter_by(giphy_id="g1", child_id="child1").count() == 1

    def test_discard_from_approved_frees_disk_slot(self, db, monkeypatch, tmp_path):
        """Re-review path — retiring an already-kept GIF (back under the limit of kept GIFs)."""
        import app.services.gifs as gifs_module
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        row = GifCandidate(
            giphy_id="g1", child_id="child1", keyword="ferrari", title="x", status="approved",
        )
        db.add(row)
        db.commit()

        approved = gifs_module.approved_path("child1", "g1")
        approved.parent.mkdir(parents=True, exist_ok=True)
        approved.write_bytes(b"gif-bytes")

        updated = gifs_module.decide_gif(db, row.id, "discard")

        assert updated.status == "discarded"
        assert not approved.exists()

    def test_unknown_id_raises(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.services.gifs import GifNotFoundError

        _patch_storage(monkeypatch, gifs_module, tmp_path)

        with pytest.raises(GifNotFoundError):
            gifs_module.decide_gif(db, 999, "keep")

    def test_already_discarded_raises(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.models import GifCandidate
        from app.services.gifs import GifNotFoundError

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        row = GifCandidate(
            giphy_id="g1", child_id="child1", keyword="ferrari", title="x", status="discarded",
        )
        db.add(row)
        db.commit()

        with pytest.raises(GifNotFoundError):
            gifs_module.decide_gif(db, row.id, "keep")


class TestGiphyLimit:
    """A free key allows 100 searches an hour, for the whole household."""

    @pytest.mark.parametrize("children, most", [(0, 100), (1, 100), (2, 50), (3, 33)])
    def test_the_children_share_it(self, db, monkeypatch, children, most):
        import app.services.gifs as gifs_module

        _children(db, monkeypatch, keywords={f"child{i}": ["cats"] for i in range(children)})

        assert gifs_module.max_per_download(db) == most

    def test_a_choice_shrinks_when_a_child_joins(self, db, monkeypatch):
        import app.services.gifs as gifs_module

        _children(db, monkeypatch, keywords={"child1": ["cats"]})
        gifs_module.set_per_download(db, 80)
        assert gifs_module.get_per_download(db) == 80

        _children(db, monkeypatch, keywords={"child1": ["cats"], "child2": ["dogs"]})
        assert gifs_module.get_per_download(db) == 50

    def test_a_night_with_nothing_new_stays_within_it(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        _children(db, monkeypatch, keywords={f"child{i}": ["a", "b", "c", "d", "e"] for i in range(3)})
        searches = []
        monkeypatch.setattr(gifs_module, "search_giphy", lambda *a, **k: searches.append(1) or [])

        gifs_module.run_daily_gif_download(db)

        assert len(searches) == 99

    def test_the_101st_search_of_an_hour_is_not_sent(self, monkeypatch):
        import io

        import app.services.gifs as gifs_module

        clock = [0.0]
        sent = []
        monkeypatch.setattr(gifs_module, "_searches", type(gifs_module._searches)())
        monkeypatch.setattr(gifs_module.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(
            gifs_module.urllib.request, "urlopen", lambda url, timeout: sent.append(url) or io.BytesIO(b'{"data": []}')
        )
        for _ in range(100):
            gifs_module.search_giphy("key", "cats")
        with pytest.raises(gifs_module.GiphyLimitError):
            gifs_module.search_giphy("key", "cats")
        assert len(sent) == 100

        clock[0] = 3600.0
        gifs_module.search_giphy("key", "cats")
        assert len(sent) == 101

    def test_giphy_refusing_stops_the_search_at_once(self, db, monkeypatch, tmp_path):
        import urllib.error

        import app.services.gifs as gifs_module
        from app.core.config import ChildConfig

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        monkeypatch.setattr(gifs_module, "_searches", type(gifs_module._searches)())
        sent = []

        def refuse(url, timeout):
            sent.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

        monkeypatch.setattr(gifs_module.urllib.request, "urlopen", refuse)
        child = ChildConfig("child1", "child1", "", "#000000", "t.json")

        with pytest.raises(gifs_module.GiphyLimitError):
            gifs_module.run_manual_gif_download_for_child(db, child)
        assert len(sent) == 1

    def test_a_refused_key_stops_the_night_and_works_again_by_itself(self, db, monkeypatch, tmp_path):
        import urllib.error

        import app.services.gifs as gifs_module

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(gifs_module, "_searches", type(gifs_module._searches)())
        _connect(db)
        _children(db, monkeypatch, keywords={"child1": ["a"], "child2": ["b"]})
        sent = []

        def refuse(url, timeout):
            sent.append(url)
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

        monkeypatch.setattr(gifs_module.urllib.request, "urlopen", refuse)
        gifs_module.run_daily_gif_download(db)
        assert len(sent) == 1
        assert gifs_module.giphy_state(db) == "refused"

        monkeypatch.setattr(gifs_module, "search_giphy", lambda *a, **k: [])
        gifs_module.run_daily_gif_download(db)
        assert gifs_module.giphy_state(db) == "ok"


class TestWhenGiphyIsNoHelp:
    """« Télécharger maintenant » said only « Internal server error » (December 2026)."""

    def _run(self, db, monkeypatch, tmp_path, results, download=lambda url, dest: True):
        import app.services.gifs as gifs_module
        from app.core.config import ChildConfig
        from app.services.child_settings import set_giphy_keywords_override

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        _connect(db)
        set_giphy_keywords_override(db, "child1", ["cats"])
        monkeypatch.setattr(gifs_module, "search_giphy", lambda *_, offset=0, **__: results if offset == 0 else [])
        if download:
            monkeypatch.setattr(gifs_module, "download_gif", download)
        child = ChildConfig("child1", "child1", "", "#000000", "t.json")
        return gifs_module.run_manual_gif_download_for_child(db, child)

    @pytest.mark.parametrize("images", [{}, None, {"downsized": {}}, {"downsized": None}, {"downsized": {"url": ""}}])
    def test_a_gif_without_an_address_is_skipped_and_the_others_come(self, db, monkeypatch, tmp_path, images):
        broken = {"id": "broken", "title": None, "images": images}

        assert self._run(db, monkeypatch, tmp_path, [broken, _fake_gif("good")]) == 1

    def test_another_size_does_when_the_usual_one_is_missing(self, db, monkeypatch, tmp_path):
        asked = []
        gif = {"id": "g1", "title": "x", "images": {"downsized": {}, "original": {"url": "https://example.invalid/o.gif?x=1"}}}

        self._run(db, monkeypatch, tmp_path, [gif], lambda url, dest: asked.append(url) or True)

        assert asked == ["https://example.invalid/o.gif"]

    def test_not_a_single_usable_gif_is_said(self, db, monkeypatch, tmp_path):
        from app.services.gifs import GiphySilentError

        with pytest.raises(GiphySilentError):
            self._run(db, monkeypatch, tmp_path, [{"id": "broken", "images": {}}])

    def test_nothing_new_is_no_error(self, db, monkeypatch, tmp_path):
        assert self._run(db, monkeypatch, tmp_path, []) == 0

    def test_a_malformed_address_is_a_failed_gif_not_a_crash(self, tmp_path):
        from app.services.gifs import download_gif

        assert download_gif("no address at all", tmp_path / "x.gif") is False

    def test_a_disk_that_refuses_is_said(self, monkeypatch, tmp_path):
        import io

        import app.services.gifs as gifs_module

        (tmp_path / "file").write_text("in the way", encoding="utf-8")
        monkeypatch.setattr(gifs_module.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(b"GIF"))

        with pytest.raises(gifs_module.GifStorageError):
            gifs_module.download_gif("https://example.invalid/x.gif", tmp_path / "file" / "x.gif")
