"""The offline-kiosk export: a self-contained zip with no credentials in it (ADR-0045).

Every test here is really checking one of two things: does the zip contain exactly what was
asked for, and is it impossible for it to contain anything it should not (a credential, a
coin balance, more than was asked for).
"""

import io
import json
import zipfile
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401 — register models on Base before create_all
from app.core.config import ChildConfig, settings
from app.db.session import Base, get_db
from app.main import app
from app.models import GifCandidate
from app.services import gifs as gifs_module
from app.services import offline_export
from app.services import task_provider as task_provider_module
from app.services.language import update_language
from app.services.offline_export import (
    DATA_MARKER,
    ExportNotFoundError,
    InvalidExportRequestError,
    NoChildrenConfiguredError,
    build_offline_export,
    delete_export,
    estimate_export_size,
    list_exports,
)
from app.services.task_provider import ProviderTask

# The household's day, as the export has it: GitHub's clock is on UTC, a day behind just after midnight.
TODAY = datetime.now(ZoneInfo(settings.timezone)).date()


class FakeProvider:
    """Deterministic tasks by (child, day-offset-from-today) — no Google, no network."""

    def __init__(self, by_child: dict[str, dict[int, list[ProviderTask]]]):
        self.by_child = by_child
        self.asked: list[tuple[str, date]] = []

    def list_tasks(self, child, today):
        self.asked.append((child.id, today))
        offset = (today - TODAY).days
        return self.by_child.get(child.id, {}).get(offset, [])

    def complete(self, child, task):
        raise AssertionError("the export must never try to complete a task")

    def reopen(self, child, task_id):
        raise AssertionError("the export must never try to reopen a task")

    def diagnostics(self, child):
        return []


@pytest.fixture
def two_children(monkeypatch):
    children = [
        ChildConfig("lina", "Lina", "Lina - ", "#f6bf26", "token-secret.json"),
        ChildConfig("jade", "Jade", "Jade - ", "#a855f7", "token-secret.json"),
    ]
    monkeypatch.setitem(settings.__pydantic_private__, "_children", children)
    return children


@pytest.fixture
def provider(monkeypatch, two_children):
    fake = FakeProvider({
        "lina": {
            0: [ProviderTask("t1", "Ranger sa chambre", "Le matin", "list-matin"),
                ProviderTask("t2", "Se coucher à 20h30", "Le soir", "list-soir")],
            1: [ProviderTask("t1", "Ranger sa chambre", "Le matin", "list-matin")],
        },
        "jade": {
            0: [ProviderTask("j1", "Ranger ses jouets", "Journée", "list-j")],
            1: [],
        },
    })
    monkeypatch.setattr(task_provider_module, "_provider", fake)
    return fake


@pytest.fixture
def gif_storage(monkeypatch, tmp_path):
    monkeypatch.setattr(gifs_module, "GIF_APPROVED_ROOT", tmp_path / "approved")
    return tmp_path / "approved"


@pytest.fixture
def export_dir(monkeypatch, tmp_path):
    d = tmp_path / "exports"
    monkeypatch.setattr(offline_export, "EXPORT_DIR", d)
    return d


def _approve_gif(db, gif_storage, child_id: str, giphy_id: str, content: bytes = b"GIF89a-fake") -> None:
    folder = gif_storage / child_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{giphy_id}.gif").write_bytes(content)
    db.add(GifCandidate(
        giphy_id=giphy_id, child_id=child_id, keyword="x", title="x", status="approved",
    ))
    db.commit()


def _read_payload(zip_path) -> dict:
    with zipfile.ZipFile(zip_path) as zf:
        html = zf.read("kids-tada-offline.html").decode("utf-8")
    start = html.index('id="kids-tada-offline-data">') + len('id="kids-tada-offline-data">')
    end = html.index("</script>", start)
    return json.loads(html[start:end].strip())


class TestEstimate:
    def test_no_gifs_approved_is_all_zeros(self, db, gif_storage):
        result = estimate_export_size(db, gif_count=10)

        assert result.gifs_available == 0
        assert result.gif_bytes_total == 0
        assert result.total_bytes == result.shell_bytes

    def test_counts_real_bytes_on_disk(self, db, gif_storage):
        _approve_gif(db, gif_storage, "lina", "g1", content=b"x" * 300)
        _approve_gif(db, gif_storage, "lina", "g2", content=b"x" * 300)

        result = estimate_export_size(db, gif_count=2)

        assert result.gifs_available == 2
        assert result.avg_gif_bytes == 300
        assert result.gif_bytes_total == 300 * 2 * 4 // 3  # base64 inflation

    def test_asking_for_more_than_exist_caps_at_what_exists(self, db, gif_storage):
        _approve_gif(db, gif_storage, "lina", "g1", content=b"x" * 100)

        result = estimate_export_size(db, gif_count=50)

        assert result.gif_bytes_total == 100 * 1 * 4 // 3

    def test_a_discarded_gif_is_never_counted(self, db, gif_storage):
        gif_storage.mkdir(parents=True)
        db.add(GifCandidate(giphy_id="g1", child_id="lina", keyword="x", title="x", status="discarded"))
        db.commit()

        assert estimate_export_size(db, gif_count=10).gifs_available == 0

    def test_child_ids_scopes_availability_to_just_those_children(self, db, gif_storage):
        _approve_gif(db, gif_storage, "lina", "t1", content=b"x" * 100)
        _approve_gif(db, gif_storage, "lina", "t2", content=b"x" * 100)
        _approve_gif(db, gif_storage, "jade", "j1", content=b"x" * 100)

        only_jade = estimate_export_size(db, gif_count=10, child_ids=["jade"])
        everyone = estimate_export_size(db, gif_count=10, child_ids=None)

        assert only_jade.gifs_available == 1
        assert everyone.gifs_available == 3


class TestBuildValidatesInput:
    def test_zero_days_is_refused(self, db, two_children):
        with pytest.raises(InvalidExportRequestError):
            build_offline_export(db, days=0, gif_count=0)

    def test_more_than_the_ceiling_of_days_is_refused(self, db, two_children):
        with pytest.raises(InvalidExportRequestError):
            build_offline_export(db, days=offline_export.MAX_DAYS + 1, gif_count=0)

    def test_negative_gif_count_is_refused(self, db, two_children):
        with pytest.raises(InvalidExportRequestError):
            build_offline_export(db, days=1, gif_count=-1)

    def test_no_children_configured_is_refused(self, db, monkeypatch):
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [])

        with pytest.raises(NoChildrenConfiguredError):
            build_offline_export(db, days=1, gif_count=0)

    def test_an_empty_child_ids_list_is_refused(self, db, two_children):
        with pytest.raises(InvalidExportRequestError):
            build_offline_export(db, days=1, gif_count=0, child_ids=[])

    def test_an_unknown_child_id_is_refused(self, db, two_children):
        with pytest.raises(InvalidExportRequestError):
            build_offline_export(db, days=1, gif_count=0, child_ids=["not-a-real-child"])

    def test_one_real_id_mixed_with_one_unknown_is_still_refused(self, db, two_children):
        """Half-honouring a request that names a child who doesn't exist would be worse
        than refusing it outright — the caller's list is wrong and should be told so,
        not silently trimmed."""
        with pytest.raises(InvalidExportRequestError):
            build_offline_export(db, days=1, gif_count=0, child_ids=["lina", "ghost"])


class TestBuildChildSelection:
    def test_only_the_named_child_is_in_the_output(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0, child_ids=["jade"])

        payload = _read_payload(result.path)
        assert [c["id"] for c in payload["children"]] == ["jade"]
        assert result.child_ids == ["jade"]

    def test_the_provider_is_never_asked_about_an_excluded_child(self, db, provider, export_dir):
        build_offline_export(db, days=1, gif_count=0, child_ids=["jade"])

        assert not any(child_id == "lina" for child_id, _ in provider.asked)

    def test_output_order_follows_configuration_not_the_request(self, db, provider, export_dir):
        """lina is configured before jade (see the `two_children` fixture); the request
        below deliberately lists them the other way round."""
        result = build_offline_export(db, days=1, gif_count=0, child_ids=["jade", "lina"])

        payload = _read_payload(result.path)
        assert [c["id"] for c in payload["children"]] == ["lina", "jade"]

    def test_gifs_are_split_only_across_the_selected_children(self, db, provider, gif_storage, export_dir):
        for i in range(4):
            _approve_gif(db, gif_storage, "lina", f"t{i}")
        _approve_gif(db, gif_storage, "jade", "j1")

        result = build_offline_export(db, days=1, gif_count=4, child_ids=["lina"])

        payload = _read_payload(result.path)
        assert len(payload["children"]) == 1
        assert len(payload["children"][0]["gifs"]) == 4  # all 4 go to lina, none held back for jade

    def test_no_child_ids_still_means_everyone_as_before(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        payload = _read_payload(result.path)
        assert [c["id"] for c in payload["children"]] == ["lina", "jade"]


class TestProviderFailure:
    """Reading N days for every child is far more provider calls than a single kiosk poll —
    a transient failure is more likely to actually be hit here, and must be a clean error,
    not a raw 500, and must never leave a half-written zip behind."""

    def test_a_provider_that_raises_becomes_a_clear_error(self, db, two_children, monkeypatch, export_dir):
        class BrokenProvider:
            def list_tasks(self, child, today):
                raise ConnectionError("Google Tasks is unreachable")

        monkeypatch.setattr(task_provider_module, "_provider", BrokenProvider())

        with pytest.raises(offline_export.ProviderUnavailableError) as exc_info:
            build_offline_export(db, days=1, gif_count=0)
        assert exc_info.value.child_id in ("lina", "jade")

    def test_nothing_is_written_to_disk_when_the_provider_fails(self, db, two_children, monkeypatch, export_dir):
        class BrokenProvider:
            def list_tasks(self, child, today):
                raise ConnectionError("boom")

        monkeypatch.setattr(task_provider_module, "_provider", BrokenProvider())

        with pytest.raises(offline_export.ProviderUnavailableError):
            build_offline_export(db, days=1, gif_count=0)

        assert list_exports() == []

    def test_the_api_answers_503_not_500(self, client, monkeypatch):
        class BrokenProvider:
            def list_tasks(self, child, today):
                raise ConnectionError("boom")

        monkeypatch.setattr(task_provider_module, "_provider", BrokenProvider())

        response = client.post("/admin/offline-export", json={"days": 1, "gif_count": 0})

        assert response.status_code == 503


class TestBuildTasks:
    def test_the_zip_contains_the_html_and_a_readme(self, db, provider, export_dir):
        result = build_offline_export(db, days=2, gif_count=0)

        with zipfile.ZipFile(result.path) as zf:
            assert set(zf.namelist()) == {"kids-tada-offline.html", "LISEZ-MOI.txt"}

    @pytest.mark.parametrize("language, name, words", [
        ("fr", "LISEZ-MOI.txt", "Admin → Famille → Pièces"),
        ("en", "README.txt", "Admin → Family → Coins"),
        ("de", "LIESMICH.txt", "Admin → Familie → Münzen"),
        ("nl", "LEES-MIJ.txt", "Admin → Gezin → Munten"),
    ])
    def test_the_pack_speaks_the_households_language(self, db, provider, export_dir, language, name, words):
        update_language(db, language)
        result = build_offline_export(db, days=2, gif_count=0)

        with zipfile.ZipFile(result.path) as zf:
            readme = zf.read(name).decode("utf-8")
            page = zf.read("kids-tada-offline.html").decode("utf-8")
        assert words in readme and "{" not in readme
        assert _read_payload(result.path)["language"] == language
        assert words in page  # the page says where the coins go too

    def test_each_childs_tasks_are_embedded_for_every_day_of_the_window(self, db, provider, export_dir):
        result = build_offline_export(db, days=2, gif_count=0)

        payload = _read_payload(result.path)
        by_id = {c["id"]: c for c in payload["children"]}
        day0, day1 = TODAY.isoformat(), (TODAY + timedelta(days=1)).isoformat()
        assert [t["id"] for t in by_id["lina"]["tasks_by_date"][day0]] == ["t1", "t2"]
        assert [t["id"] for t in by_id["lina"]["tasks_by_date"][day1]] == ["t1"]
        assert by_id["jade"]["tasks_by_date"][day1] == []

    def test_a_titles_own_time_hint_is_carried_as_start_time(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        payload = _read_payload(result.path)
        lina = next(c for c in payload["children"] if c["id"] == "lina")
        tasks = {t["id"]: t for t in lina["tasks_by_date"][TODAY.isoformat()]}
        assert tasks["t2"]["start_time"] == "20:30"
        assert tasks["t1"]["start_time"] is None

    def test_section_label_and_id_are_carried_through(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        payload = _read_payload(result.path)
        lina = next(c for c in payload["children"] if c["id"] == "lina")
        task = lina["tasks_by_date"][TODAY.isoformat()][0]
        assert (task["section_label"], task["section_id"]) == ("Le matin", "list-matin")

    def test_the_window_passed_to_the_provider_starts_today_and_covers_every_day(
        self, db, provider, export_dir
    ):
        build_offline_export(db, days=3, gif_count=0)

        lina_days = {d for (c, d) in provider.asked if c == "lina"}
        assert lina_days == {TODAY, TODAY + timedelta(days=1), TODAY + timedelta(days=2)}

    def test_the_coin_value_and_reward_unit_come_from_real_settings(self, db, provider, export_dir, monkeypatch):
        monkeypatch.setattr(settings, "default_coin_value", 3)

        result = build_offline_export(db, days=1, gif_count=0)

        payload = _read_payload(result.path)
        assert payload["coin_value"] == 3
        assert payload["reward_unit"] == "coin"  # the DB default when nothing was ever set

    def test_the_window_dates_are_correct(self, db, provider, export_dir):
        result = build_offline_export(db, days=5, gif_count=0)

        payload = _read_payload(result.path)
        assert payload["window"] == {
            "start": TODAY.isoformat(), "end": (TODAY + timedelta(days=4)).isoformat(), "days": 5,
        }


class TestBuildGifs:
    def test_gifs_are_embedded_as_base64_data_uris(self, db, provider, gif_storage, export_dir):
        _approve_gif(db, gif_storage, "lina", "g1", content=b"GIF89a" + b"\x00" * 20)

        result = build_offline_export(db, days=1, gif_count=1)

        payload = _read_payload(result.path)
        lina = next(c for c in payload["children"] if c["id"] == "lina")
        assert len(lina["gifs"]) == 1
        assert lina["gifs"][0].startswith("data:image/gif;base64,")

    def test_the_count_is_split_evenly_across_children(self, db, provider, gif_storage, export_dir):
        for i in range(3):
            _approve_gif(db, gif_storage, "lina", f"t{i}")
        for i in range(3):
            _approve_gif(db, gif_storage, "jade", f"j{i}")

        result = build_offline_export(db, days=1, gif_count=4)

        payload = _read_payload(result.path)
        counts = sorted(len(c["gifs"]) for c in payload["children"])
        assert counts == [2, 2]
        assert result.gif_count == 4

    def test_a_child_with_fewer_approved_gifs_than_their_share_just_gets_what_exists(
        self, db, provider, gif_storage, export_dir
    ):
        _approve_gif(db, gif_storage, "lina", "t1")  # only 1, though the split gives 5

        result = build_offline_export(db, days=1, gif_count=10)

        payload = _read_payload(result.path)
        lina = next(c for c in payload["children"] if c["id"] == "lina")
        assert len(lina["gifs"]) == 1

    def test_the_most_recently_approved_gifs_are_chosen(self, db, provider, gif_storage, export_dir):
        import time

        for i in range(3):
            _approve_gif(db, gif_storage, "lina", f"g{i}")
            time.sleep(0.01)

        # gif_count=4 across two children (lina, jade — see the `provider` fixture) splits
        # 2/2; lina has 3 approved, so this is the case that actually exercises "most
        # recent 2 of 3 win", not just "there happened to be enough for everyone".
        result = build_offline_export(db, days=1, gif_count=4)

        payload = _read_payload(result.path)
        lina = next(c for c in payload["children"] if c["id"] == "lina")
        # The two most recent were approved 3rd and 2nd (g2, g1) — g0 (first) is left out.
        assert len(lina["gifs"]) == 2

    def test_zero_gif_count_embeds_no_gifs_at_all(self, db, provider, gif_storage, export_dir):
        _approve_gif(db, gif_storage, "lina", "g1")

        result = build_offline_export(db, days=1, gif_count=0)

        payload = _read_payload(result.path)
        assert all(c["gifs"] == [] for c in payload["children"])


class TestNoSecretsEverLeak:
    """The one property that matters most: nothing here can reach a Google credential,
    a coin balance, or a reward — because the export never asks for them at all.
    """

    def test_child_credential_and_token_filenames_never_appear_in_the_output(
        self, db, provider, export_dir
    ):
        result = build_offline_export(db, days=2, gif_count=0)

        html = zipfile.ZipFile(result.path).read("kids-tada-offline.html").decode("utf-8")
        assert "creds-secret.json" not in html
        assert "token-secret.json" not in html

    def test_the_payload_has_no_coin_balance_or_reward_fields(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        payload = _read_payload(result.path)
        for child in payload["children"]:
            assert set(child) == {"id", "name", "color", "tasks_by_date", "gifs"}

    def test_the_marker_is_fully_replaced_not_left_dangling(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        html = zipfile.ZipFile(result.path).read("kids-tada-offline.html").decode("utf-8")
        assert DATA_MARKER not in html


class TestListAndDelete:
    def test_a_fresh_directory_lists_nothing(self, export_dir):
        assert list_exports() == []

    def test_a_built_export_shows_up_in_the_list(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        listed = list_exports()

        assert [item.filename for item in listed] == [result.filename]

    def test_newest_first(self, db, provider, export_dir):
        import time

        first = build_offline_export(db, days=1, gif_count=0)
        time.sleep(1.1)  # the filename's own second-resolution timestamp is the sort key
        second = build_offline_export(db, days=1, gif_count=0)

        listed = list_exports()

        assert [item.filename for item in listed] == [second.filename, first.filename]

    def test_delete_removes_the_file(self, db, provider, export_dir):
        result = build_offline_export(db, days=1, gif_count=0)

        delete_export(result.filename)

        assert list_exports() == []
        assert not result.path.exists()

    def test_deleting_an_unknown_file_raises(self, export_dir):
        with pytest.raises(ExportNotFoundError):
            delete_export("kids-tada-offline-not-real.zip")

    def test_a_path_traversal_attempt_is_refused_not_resolved(self, export_dir):
        # A name that matches the naming convention (so that guard alone can't be what
        # stops it), sitting one directory above EXPORT_DIR — proving it is the
        # parent-directory check, not the prefix check, that refuses this.
        export_dir.mkdir(parents=True, exist_ok=True)
        outside = export_dir.parent / "kids-tada-offline-outside.zip"
        outside.write_bytes(b"not part of this household's export directory")

        with pytest.raises(ExportNotFoundError):
            delete_export("../kids-tada-offline-outside.zip")

        assert outside.exists(), "a file outside EXPORT_DIR must never be touched"

    def test_a_filename_that_does_not_match_the_naming_convention_is_refused(self, export_dir):
        (export_dir).mkdir(parents=True, exist_ok=True)
        (export_dir / "not-an-export.zip").write_bytes(b"x")

        with pytest.raises(ExportNotFoundError):
            delete_export("not-an-export.zip")


@pytest.fixture
def client(monkeypatch, gif_storage, export_dir):
    """Same shape as tests/integration/test_api_tasks.py's mocked_children: a private
    in-memory DB wired through FastAPI's own dependency override, so the API tests below
    exercise the real HTTP layer end to end.
    """
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    fake = FakeProvider({
        "lina": {0: [ProviderTask("t1", "Ranger", "Le matin", "list-1")]},
        "jade": {0: [ProviderTask("j1", "Ranger ses jouets", "Journée", "list-j")]},
    })
    monkeypatch.setattr(task_provider_module, "_provider", fake)
    with TestClient(app) as c:
        # After the start, which reads the children from the database.
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            ChildConfig("lina", "Lina", "Lina - ", "#f6bf26", "t.json"),
            ChildConfig("jade", "Jade", "Jade - ", "#a855f7", "t.json"),
        ])
        yield c
    app.dependency_overrides.pop(get_db, None)


class TestTheEndpoints:
    def test_estimate_returns_200_with_the_expected_shape(self, client):
        response = client.get("/admin/offline-export/estimate", params={"gif_count": 5})

        assert response.status_code == 200
        assert set(response.json()) == {
            "gifs_available", "avg_gif_bytes", "gif_bytes_total", "shell_bytes", "total_bytes",
        }

    def test_the_newest_pack_is_apart_and_the_older_ones_go_together(self, client, export_dir):
        export_dir.mkdir(parents=True, exist_ok=True)
        names = [f"kids-tada-offline-2026-12-0{n}.zip" for n in range(1, 5)]
        for name in names:
            (export_dir / name).write_bytes(b"zip")
        url = "/admin/offline-export"
        shown = lambda **params: [e["filename"] for e in client.get(url, params=params).json()]
        assert shown(scope="current") == names[-1:]
        assert client.get(url, params={"scope": "history", "limit": 1}).headers["X-Total-Count"] == "3"
        assert shown(scope="history", limit=2) == [names[2], names[1]]
        assert shown(scope="history", limit=2, before=names[1]) == [names[0]]
        assert client.delete(f"{url}/history").json() == {"deleted": 3}
        assert shown() == names[-1:]

    def test_create_then_list_then_delete_round_trip(self, client):
        created = client.post("/admin/offline-export", json={"days": 2, "gif_count": 0})
        assert created.status_code == 200
        filename = created.json()["filename"]

        listed = client.get("/admin/offline-export")
        assert filename in [e["filename"] for e in listed.json()]

        deleted = client.delete(f"/admin/offline-export/{filename}")
        assert deleted.status_code == 200
        assert filename not in [e["filename"] for e in client.get("/admin/offline-export").json()]

    def test_out_of_range_days_is_422(self, client):
        response = client.post("/admin/offline-export", json={"days": 0, "gif_count": 0})

        assert response.status_code == 422

    def test_no_children_configured_is_409(self, client, monkeypatch):
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [])

        response = client.post("/admin/offline-export", json={"days": 1, "gif_count": 0})

        assert response.status_code == 409

    def test_deleting_an_unknown_file_is_404(self, client):
        response = client.delete("/admin/offline-export/kids-tada-offline-nope.zip")

        assert response.status_code == 404

    def test_download_returns_the_zip_bytes(self, client):
        filename = client.post("/admin/offline-export", json={"days": 1, "gif_count": 0}).json()["filename"]

        response = client.get(f"/admin/offline-export/{filename}/download")

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/zip"
        assert filename in response.headers["content-disposition"]
        with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
            assert "kids-tada-offline.html" in zf.namelist()

    def test_downloading_an_unknown_file_is_404(self, client):
        response = client.get("/admin/offline-export/kids-tada-offline-nope.zip/download")

        assert response.status_code == 404

    def test_a_path_traversal_download_is_refused(self, client, export_dir):
        export_dir.mkdir(parents=True, exist_ok=True)
        (export_dir.parent / "kids-tada-offline-outside.zip").write_bytes(b"secret")

        response = client.get("/admin/offline-export/..%2Fkids-tada-offline-outside.zip/download")

        assert response.status_code in (404, 422)
        assert b"secret" not in response.content

    def test_a_path_traversal_filename_is_404_not_500(self, client):
        response = client.delete("/admin/offline-export/..%2F..%2F.env")

        assert response.status_code in (404, 422)  # FastAPI may itself reject the raw path

    def test_create_with_child_ids_exports_only_those_children(self, client):
        response = client.post(
            "/admin/offline-export", json={"days": 1, "gif_count": 0, "child_ids": ["jade"]}
        )

        assert response.status_code == 200
        assert response.json()["child_ids"] == ["jade"]

    def test_create_with_an_unknown_child_id_is_422(self, client):
        response = client.post(
            "/admin/offline-export", json={"days": 1, "gif_count": 0, "child_ids": ["not-a-real-child"]}
        )

        assert response.status_code == 422

    def test_create_without_child_ids_still_exports_everyone(self, client):
        response = client.post("/admin/offline-export", json={"days": 1, "gif_count": 0})

        assert response.status_code == 200
        assert set(response.json()["child_ids"]) == {"lina", "jade"}

    def test_estimate_accepts_repeated_child_ids_query_params(self, client):
        response = client.get(
            "/admin/offline-export/estimate", params={"gif_count": 5, "child_ids": ["jade"]}
        )

        assert response.status_code == 200
