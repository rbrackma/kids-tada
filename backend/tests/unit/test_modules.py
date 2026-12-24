"""The Admin's status panel: which containers are running and answering (ADR-0043).

Every state is a claim to a parent about their own house ("the scanner is fine", "the classifier is
off"), so each one is pinned, and so is the thing a status panel most easily gets wrong: a green
light that nobody checked.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import modules
from app.services.modules import DOWN, OFF, REGISTRY, UNKNOWN, UP, Probe, module_statuses

yaml = pytest.importorskip("yaml")

COMPOSE = Path(__file__).resolve().parents[3] / "compose.yml"

VERSION_JSON = {"version": "1.58.0", "git_sha": "c92a458aaaa", "started_at": "2026-09-21T21:00:00+00:00"}
HEALTH = {
    "kids-tada-school-pronote": {"status": "ok"},
    "kids-tada-school-schulmanager": {"status": "ok", "provider": "schulmanager", "children": 1},
    "kids-tada-scanner-classifier": {"status": "ok", "scan_dir_exists": True, "children": 2, "pending": 0},
    "kids-tada-storage": {"status": "ok", "root_exists": True, "children": 2},
    "kids-tada-familylink": {"status": "ok", "provider": "familylink", "children": 1, "cookie_valid": True},
    "kids-tada-steam": {"status": "ok", "provider": "steam", "children": 1, "sign_in_valid": True, "sign_in_days_left": 150},
    "kids-tada-familysafety": {"status": "ok", "provider": "family_safety", "children": 1, "signed_in": True, "sign_in_valid": True},
    "kids-tada-scanner-scansnap": {
        "status": "ok", "provider": "scan", **VERSION_JSON, "scanner_connected": False,
        "last_poll": None, "scanning_since": None, "last_scan": None,
    },
    "kids-tada-kiosk-ui": VERSION_JSON,
    "kids-tada-admin-ui": VERSION_JSON,
}


@pytest.fixture
def world(monkeypatch):
    """Everything switched on and answering; tests then break one thing at a time."""
    monkeypatch.setenv("COMPOSE_PROFILES", "scan,classify,storage,familylink,steam,familysafety")
    monkeypatch.setattr(settings, "homework_provider_url", "http://kids-tada-school-pronote:8001")
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(settings, "familysafety_provider_url", "http://kids-tada-familysafety:8008")
    monkeypatch.setattr(settings, "documents_provider_url", "http://kids-tada-scanner-classifier:8002")

    world = SimpleNamespace(answers=dict(HEALTH), asked=[])

    def fake_get(url: str) -> Probe:
        world.asked.append(url)
        for container, payload in world.answers.items():
            if f"//{container}" in url:
                return Probe(ok=True, payload=payload) if payload is not None else Probe(ok=False, error="ConnectError")
        return Probe(ok=False, error="ConnectError")

    monkeypatch.setattr(modules, "_get", fake_get)
    return world


def status(name: str):
    return next(s for s in module_statuses() if s.container == name)


class TestWhatIsKnown:
    def test_a_ui_that_answers_is_up_and_reports_its_version(self, world):
        kiosk = status("kids-tada-kiosk-ui")

        assert kiosk.state == UP
        assert (kiosk.version, kiosk.git_sha) == ("1.58.0", "c92a458aaaa")
        assert kiosk.started_at == VERSION_JSON["started_at"]

    def test_the_backend_answers_for_itself_without_being_asked(self, world):
        backend = status("kids-tada-backend")

        assert backend.state == UP
        assert backend.version  # its own build metadata
        assert not any("kids-tada-backend" in url for url in world.asked)

    def test_every_module_that_can_be_asked_and_is_on_reports_up(self, world):
        for name in (
            "kids-tada-school-pronote", "kids-tada-scanner-classifier", "kids-tada-storage",
            "kids-tada-familylink", "kids-tada-steam", "kids-tada-familysafety", "kids-tada-scanner-scansnap",
        ):
            assert status(name).state == UP, name


class TestWhatCannotBeKnownIsNeverGreen:
    @pytest.mark.parametrize("name", [
        "kids-tada-watchtower", "kids-tada-storage-onedrive-<id>",
    ])
    def test_a_container_with_no_network_interface_is_unknown_with_the_reason(self, world, name):
        result = status(name)

        assert result.state == UNKNOWN
        assert "docker" in result.detail.lower()

    def test_nothing_is_asked_of_them(self, world):
        module_statuses()

        assert not any("watchtower" in u or "onedrive" in u for u in world.asked)


class TestSwitchedOffIsNotBroken:
    def test_an_optional_module_that_is_not_switched_on_is_off_and_never_probed(self, world, monkeypatch):
        monkeypatch.setenv("COMPOSE_PROFILES", "")

        for name in ("kids-tada-scanner-classifier", "kids-tada-storage", "kids-tada-scanner-scansnap",
                     "kids-tada-storage-onedrive-<id>"):
            assert status(name).state == OFF, name
        assert not any("classifier" in u or "kids-tada-storage:" in u for u in world.asked)

    def test_only_the_named_profiles_are_on(self, world, monkeypatch):
        monkeypatch.setenv("COMPOSE_PROFILES", "scan")

        assert status("kids-tada-scanner-classifier").state == OFF
        assert status("kids-tada-scanner-scansnap").state == UP

    def test_homework_is_off_when_the_backend_has_no_provider(self, world, monkeypatch):
        monkeypatch.setattr(settings, "homework_provider_url", "")

        assert status("kids-tada-school-pronote").state == OFF


class TestSwitchedOnAndSilentIsDown:
    def test_an_enabled_module_that_does_not_answer_is_down(self, world):
        world.answers["kids-tada-scanner-classifier"] = None

        result = status("kids-tada-scanner-classifier")

        assert result.state == DOWN
        assert "ConnectError" in result.detail

    def test_a_core_ui_that_does_not_answer_is_down_not_off(self, world):
        world.answers["kids-tada-kiosk-ui"] = None

        assert status("kids-tada-kiosk-ui").state == DOWN

    def test_without_compose_profiles_an_unreachable_optional_module_is_off_not_down(self, world, monkeypatch):
        """Local development: nothing says it was ever meant to run."""
        monkeypatch.delenv("COMPOSE_PROFILES", raising=False)
        world.answers["kids-tada-storage"] = None

        result = status("kids-tada-storage")

        assert result.state == OFF
        assert "non activé, ou arrêté" in result.detail

    def test_without_compose_profiles_a_reachable_optional_module_is_still_up(self, world, monkeypatch):
        monkeypatch.delenv("COMPOSE_PROFILES", raising=False)

        assert status("kids-tada-storage").state == UP

    def test_one_dead_module_does_not_hide_the_others(self, world):
        world.answers["kids-tada-school-pronote"] = None

        by_name = {s.container: s.state for s in module_statuses()}

        assert by_name["kids-tada-school-pronote"] == DOWN
        assert by_name["kids-tada-kiosk-ui"] == UP
        assert by_name["kids-tada-storage"] == UP


class TestRunningButNotDoingItsJob:
    def test_a_classifier_that_cannot_see_the_scans_folder_says_so(self, world):
        world.answers["kids-tada-scanner-classifier"] = {"status": "ok", "scan_dir_exists": False}

        assert "dossier des scans" in status("kids-tada-scanner-classifier").warning

    def test_a_storage_observer_that_cannot_see_the_synced_folder_says_so(self, world):
        world.answers["kids-tada-storage"] = {"status": "ok", "root_exists": False}

        assert "dossier synchronisé" in status("kids-tada-storage").warning

    def test_a_running_schulmanager_module_the_backend_does_not_read_says_so(
        self, world, monkeypatch
    ):
        # The world is a Pronote household; this one also starts Schulmanager's container.
        monkeypatch.setenv("COMPOSE_PROFILES", "scan,classify,storage,familylink,steam,familysafety,schulmanager")
        assert status("kids-tada-school-schulmanager").state == UP
        assert status("kids-tada-school-schulmanager").warning_note["code"] == "kiosk_reads_pronote"

    def test_schulmanager_in_use_means_pronote_is_off_and_no_warning(self, world, monkeypatch):
        monkeypatch.setenv("COMPOSE_PROFILES", "scan,classify,storage,familylink,steam,familysafety,schulmanager")
        monkeypatch.setattr(
            settings, "homework_provider_url", "http://kids-tada-school-schulmanager:8006"
        )
        assert status("kids-tada-school-schulmanager").warning == ""
        assert status("kids-tada-school-pronote").state == OFF

    def test_a_steam_token_about_to_expire_is_flagged_ahead_of_time(self, world):
        world.answers["kids-tada-steam"] = {"status": "ok", "sign_in_valid": True, "sign_in_days_left": 3}

        assert "expire dans 3 jour" in status("kids-tada-steam").warning
        # The code Admin translates (ADR-0051) travels with the sentence.
        assert status("kids-tada-steam").warning_note == {"code": "steam_expiring", "params": {"days": 3}}

    @pytest.mark.parametrize("health,words", [
        ({"signed_in": False, "sign_in_valid": None}, "Pas connecté à Microsoft"),
        ({"signed_in": True, "sign_in_valid": False}, "Pas connecté à Microsoft"),
        ({"signed_in": True, "sign_in_valid": None}, "Microsoft ne répond pas"),
    ])
    def test_family_safety_says_why_it_cannot_grant(self, world, health, words):
        world.answers["kids-tada-familysafety"] = {"status": "ok", **health}

        assert words in status("kids-tada-familysafety").warning

    @pytest.mark.parametrize(("container", "health", "code"), [
        ("kids-tada-familylink", {"cookie_valid": False}, "familylink_expired"),
        ("kids-tada-familylink", {"cookie_valid": None}, "familylink_not_connected"),
        ("kids-tada-familylink", {"cookie_valid": True, "children": 0}, "no_child_linked"),
        ("kids-tada-steam", {"sign_in_valid": False}, "steam_expired"),
        ("kids-tada-steam", {"sign_in_valid": None}, "steam_not_connected"),
        ("kids-tada-steam", {"sign_in_valid": True, "sign_in_days_left": 90, "children": 0}, "no_child_linked"),
        ("kids-tada-familysafety", {"signed_in": True, "sign_in_valid": True, "children": 0}, "no_child_linked"),
        ("kids-tada-school-pronote", {"children": 1, "broken_logins": 1}, "school_login_broken"),
    ])
    def test_says_what_a_parent_has_to_do(self, world, container, health, code):
        world.answers[container] = {"status": "ok", **health}

        assert status(container).state == UP  # reachable, just not doing its job: not a fake DOWN
        assert status(container).warning_note["code"] == code

    def test_the_kiosk_hears_only_codes_and_guides(self, world):
        world.answers["kids-tada-steam"] = {"status": "ok", "sign_in_valid": True, "children": 0}

        assert modules.kiosk_problems() == [
            {"container": "kids-tada-steam", "docs": "docs/how-to/enable-steam.md", "code": "no_child_linked"},
        ]

    def test_help_shows_every_module_with_its_state(self, world, monkeypatch):
        monkeypatch.setenv("COMPOSE_PROFILES", "storage,familylink,steam,familysafety")
        world.answers["kids-tada-steam"] = {"status": "ok", "sign_in_valid": False}
        world.answers["kids-tada-familylink"] = None
        world.answers["kids-tada-school-pronote"] = {"status": "ok", "children": 0}  # runs, no school

        overview = modules.kiosk_overview()

        assert {m["container"].removeprefix("kids-tada-"): m["state"] for m in overview} == {
            "school-pronote": "off", "school-schulmanager": "off", "scanner-scansnap": "off",
            "scanner-classifier": "off", "storage": "active", "familylink": "attention",
            "steam": "attention", "familysafety": "active",
        }
        assert all(set(m) == {"container", "docs", "state"} for m in overview)  # nothing else on a child's screen

    def test_every_module_has_its_texts_in_help(self, world):
        """The kiosk's own table names them; TypeScript then wants each text in the three languages."""
        table = (COMPOSE.parent / "frontend/apps/screen/src/ModuleProblem.tsx").read_text(encoding="utf-8")

        assert [m["container"] for m in modules.kiosk_overview() if f"'{m['container']}': {{" not in table] == []

    def test_a_healthy_module_has_no_warning(self, world):
        assert all(s.warning == "" for s in module_statuses())


class TestProbing:
    def test_an_answer_that_is_not_json_still_counts_as_up(self, monkeypatch):
        class Reply:
            def raise_for_status(self):
                return None

            def json(self):
                raise ValueError("not json")

        monkeypatch.setattr(httpx, "get", lambda url, timeout: Reply())

        assert modules._get("http://x/health") == Probe(ok=True, payload={})

    @pytest.mark.parametrize("error", [httpx.ConnectError("no route"), httpx.ReadTimeout("slow")])
    def test_a_network_failure_is_a_down_probe_not_an_exception(self, monkeypatch, error):
        def boom(url, timeout):
            raise error

        monkeypatch.setattr(httpx, "get", boom)

        result = modules._get("http://x/health")

        assert result.ok is False and result.error == type(error).__name__

    def test_an_error_status_is_a_down_probe(self, monkeypatch):
        def refuse(url, timeout):
            return httpx.Response(503, request=httpx.Request("GET", url))

        monkeypatch.setattr(httpx, "get", refuse)

        assert modules._get("http://x/health").ok is False

    def test_the_timeout_is_short_enough_not_to_hang_the_admin_page(self):
        assert modules._TIMEOUT_SECONDS <= 3


class TestTheRegistryMatchesCompose:
    def test_every_container_in_compose_is_in_the_status_panel(self):
        services = set(yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"])
        registry = {spec.container for spec in REGISTRY} - {"kids-tada-storage-onedrive-<id>"}

        assert registry == services

    def test_the_sync_engines_are_listed_once_as_the_one_per_child_row(self):
        assert [s.container for s in REGISTRY].count("kids-tada-storage-onedrive-<id>") == 1

    def test_the_profile_of_each_optional_module_is_the_one_compose_gives_it(self):
        services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]

        for spec in REGISTRY:
            if spec.container in services and spec.profile:
                assert services[spec.container]["profiles"] == [spec.profile], spec.container

    def test_the_addresses_probed_are_containers_that_listen_on_that_port(self):
        services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]

        for spec in REGISTRY:
            if not spec.probe:
                continue
            host_port = spec.probe.split("//")[1].split("/")[0]
            host, _, port = host_port.partition(":")
            assert host in services, spec.probe
            service = services[host]
            published = [str(p).split(":")[-1] for p in service.get("ports", [])]
            healthcheck = " ".join(service.get("healthcheck", {}).get("test", []))
            # A web UI listens on 80 inside the network without publishing it there.
            assert (port or "80") in published or f"localhost:{port}" in healthcheck or port == "", spec.probe

    def test_every_optional_module_says_how_to_read_more(self):
        for spec in REGISTRY:
            if spec.optional:
                assert spec.docs, spec.container


class TestTheEndpoint:
    def test_it_lists_every_container_and_answers_200_even_when_everything_is_down(self, monkeypatch):
        monkeypatch.setenv("COMPOSE_PROFILES", "scan,classify,storage")
        monkeypatch.setattr(modules, "_get", lambda url: Probe(ok=False, error="ConnectError"))

        response = TestClient(app).get("/modules")

        assert response.status_code == 200
        body = response.json()
        assert [m["container"] for m in body["modules"]] == [spec.container for spec in REGISTRY]
        assert body["checked_at"]
        states = {m["container"]: m["state"] for m in body["modules"]}
        assert states["kids-tada-backend"] == UP  # it is answering, by definition
        assert states["kids-tada-kiosk-ui"] == DOWN

    def test_it_can_only_look_never_change_anything(self):
        operations = app.openapi()["paths"]["/modules"]

        assert set(operations) == {"get"}


class TestTheScanner:
    """The scan module's own /health (port 8007): a parent sees the ScanSnap without SSH."""

    def scanner(self, world, **payload):
        world.answers["kids-tada-scanner-scansnap"] = {**HEALTH["kids-tada-scanner-scansnap"], **payload}
        return status("kids-tada-scanner-scansnap")

    def test_it_is_asked_on_its_own_port_and_reports_its_version(self, world):
        result = self.scanner(world)

        assert "http://kids-tada-scanner-scansnap:8007/health" in world.asked
        assert result.state == UP and result.version == VERSION_JSON["version"]

    def test_a_closed_scanner_is_normal_not_a_warning(self, world):
        result = self.scanner(world, scanner_connected=False)

        assert "capot est fermé" in result.detail and "Aucun scan" in result.detail
        assert result.warning == ""

    def test_a_ready_scanner_and_its_last_scan(self, world):
        result = self.scanner(world, scanner_connected=True, last_poll=datetime.now(UTC).isoformat(),
                              last_scan={"at": "2026-12-19T13:05:00+00:00", "result": "saved", "pages": 3})

        assert "prêt" in result.detail and "3 pages" in result.detail and "19/12 14:05" in result.detail
        assert [n["code"] for n in result.detail_notes] == ["scanner_ready", "scanner_last_scan"]
        assert result.detail_notes[1]["params"] == {"time": "19/12 14:05", "result": "saved", "pages": 3}
        assert result.warning == ""

    def test_a_failed_scan_is_a_warning(self, world):
        result = self.scanner(world, last_scan={"at": "2026-12-19T13:05:00+00:00", "result": "failed",
                                                "message": "RuntimeError: usb hiccup"})

        assert "usb hiccup" in result.warning

    def test_a_stuck_loop_is_a_warning_but_a_long_scan_is_not(self, world):
        long_ago = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()

        assert "ne surveille plus" in self.scanner(world, last_poll=long_ago).warning
        assert self.scanner(world, last_poll=long_ago, scanning_since=long_ago).warning == ""

    def test_switched_on_but_silent_is_down(self, world):
        world.answers["kids-tada-scanner-scansnap"] = None

        assert status("kids-tada-scanner-scansnap").state == DOWN
