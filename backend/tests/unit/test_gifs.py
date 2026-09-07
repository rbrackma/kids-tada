"""
Unit tests for the daily GIF download service (app/services/gifs.py).

Giphy is fully mocked — no real network calls. GIF_PENDING_ROOT/GIF_APPROVED_ROOT
are monkeypatched to a tmp_path so nothing touches backend/data/gifs/.

`_split_quota` itself is covered by its own doctest (pytest --doctest-modules),
same convention as app/utils.py — no separate test class for it here.

To run just this file:
    pytest tests/unit/test_gifs.py -v
"""
import pytest


def _children(monkeypatch, *, keywords: dict):
    """keywords: dict[child_id, list[str]] — only children with a non-empty
    list take part in the download (matches ChildConfig.giphy_keywords)."""
    from app.core.config import ChildConfig, settings
    children = [
        ChildConfig(cid, cid, "", "#000000", "c.json", "t.json", giphy_keywords=kws)
        for cid, kws in keywords.items()
    ]
    monkeypatch.setattr(settings, "_children", children)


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
        from app.core.config import settings
        from app.services.gifs import run_daily_gif_download

        _children(monkeypatch, keywords={"child1": ["ferrari"]})
        monkeypatch.setattr(settings, "giphy_api_key", "")

        assert run_daily_gif_download(db) == {}

    def test_skips_when_no_child_has_keywords(self, db, monkeypatch):
        from app.core.config import settings
        from app.services.gifs import run_daily_gif_download

        _children(monkeypatch, keywords={"child1": []})
        monkeypatch.setattr(settings, "giphy_api_key", "key")

        assert run_daily_gif_download(db) == {}

    def test_downloads_up_to_quota(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.core.config import settings
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_downloads_a_day", 3)
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 300)
        _children(monkeypatch, keywords={"child1": ["ferrari"]})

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

    def test_splits_quota_evenly_across_children(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.core.config import settings
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_downloads_a_day", 4)
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 300)
        _children(monkeypatch, keywords={"child1": ["ferrari"], "child2": ["minions"]})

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
        from app.core.config import settings
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_downloads_a_day", 1)
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 300)
        _children(monkeypatch, keywords={"child1": ["ferrari"]})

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
        from app.core.config import settings
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_downloads_a_day", 10)
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 1)
        _children(monkeypatch, keywords={"child1": ["ferrari"]})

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
    def _child(self, keywords):
        from app.core.config import ChildConfig
        return ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", giphy_keywords=keywords)

    def test_downloads_up_to_the_manual_quota(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.core.config import settings
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 300)
        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25: [_fake_gif(f"g{offset + i}") for i in range(10)],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        downloaded = gifs_module.run_manual_gif_download_for_child(db, self._child(["ferrari"]))

        assert downloaded == gifs_module.MANUAL_DOWNLOAD_QUOTA
        assert db.query(GifCandidate).filter_by(child_id="child1").count() == gifs_module.MANUAL_DOWNLOAD_QUOTA

    def test_uses_db_override_keywords_over_env_default(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.core.config import settings
        from app.services.child_settings import set_giphy_keywords_override

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 300)
        set_giphy_keywords_override(db, "child1", ["dinosaurs"])

        seen_terms = []
        monkeypatch.setattr(
            gifs_module, "search_giphy",
            lambda api_key, term, offset=0, limit=25:
                seen_terms.append(term) or [_fake_gif(f"g{offset}")],
        )
        monkeypatch.setattr(gifs_module, "download_gif", lambda url, dest: True)

        gifs_module.run_manual_gif_download_for_child(db, self._child(["ferrari"]))

        assert "dinosaurs" in seen_terms
        assert "ferrari" not in seen_terms

    def test_missing_api_key_raises(self, db, monkeypatch):
        import app.services.gifs as gifs_module
        from app.core.config import settings

        monkeypatch.setattr(settings, "giphy_api_key", "")

        with pytest.raises(ValueError, match="GIPHY_API_KEY"):
            gifs_module.run_manual_gif_download_for_child(db, self._child(["ferrari"]))

    def test_no_keywords_raises(self, db, monkeypatch):
        import app.services.gifs as gifs_module
        from app.core.config import settings
        from app.services.gifs import NoGiphyKeywordsError

        monkeypatch.setattr(settings, "giphy_api_key", "key")

        with pytest.raises(NoGiphyKeywordsError):
            gifs_module.run_manual_gif_download_for_child(db, self._child([]))

    def test_disk_cap_reached_returns_zero_without_searching(self, db, monkeypatch, tmp_path):
        import app.services.gifs as gifs_module
        from app.core.config import settings
        from app.models import GifCandidate

        _patch_storage(monkeypatch, gifs_module, tmp_path)
        monkeypatch.setattr(settings, "giphy_api_key", "key")
        monkeypatch.setattr(settings, "giphy_max_kept_on_disk", 1)
        db.add(GifCandidate(
            giphy_id="kept1", child_id="child1", keyword="ferrari", title="x", status="approved",
        ))
        db.commit()

        called = []
        monkeypatch.setattr(gifs_module, "search_giphy", lambda *a, **k: called.append(1) or [])

        downloaded = gifs_module.run_manual_gif_download_for_child(db, self._child(["ferrari"]))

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
        """Re-review path — retiring an already-kept GIF (GIPHY_MAX_KEPT_ON_DISK recovery)."""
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
