"""compose.storage.yml: the OneDrive sync engines (ADR-0038), and the mistakes it must rule out.

An engine is somebody else's image that can read and write a child's whole OneDrive. What matters
here is not what it does but what a careless edit could make it do: sync everything, run as root,
update itself unattended, or lose its sign-in. Each of those is checked.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[3]
STORAGE = ROOT / "compose.storage.yml"
MAIN = ROOT / "compose.yml"


@pytest.fixture(scope="module")
def storage() -> dict:
    return yaml.safe_load(STORAGE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def engines(storage) -> dict:
    return storage["services"]


@pytest.fixture(scope="module")
def main() -> dict:
    return yaml.safe_load(MAIN.read_text(encoding="utf-8"))


def test_there_is_at_least_one_engine(engines):
    assert engines


def test_every_engine_follows_the_naming_convention(engines):
    # ADR-0035: kids-tada-<role>-<technology>, service and container the same word.
    for name, service in engines.items():
        assert re.fullmatch(r"kids-tada-storage-onedrive-[a-z0-9-]+", name), name
        assert service["container_name"] == name


def test_the_image_is_pinned_by_digest_so_nothing_changes_under_us(engines):
    for name, service in engines.items():
        assert re.fullmatch(r"driveone/onedrive@sha256:[0-9a-f]{64}", service["image"]), name


def test_it_is_never_updated_unattended(engines, main):
    command = main["services"]["kids-tada-watchtower"]["command"]
    for name in engines:
        assert name not in command, f"{name} must not be in Watchtower's list"


def test_it_is_opt_in_behind_the_storage_profile(engines):
    for name, service in engines.items():
        assert service["profiles"] == ["storage"], name


def test_it_can_never_start_without_a_folder_to_sync(engines):
    # With no single directory the client syncs the child's ENTIRE OneDrive, both ways. So the
    # value must be *required*, not defaulted: a missing one has to stop compose.
    for name, service in engines.items():
        value = service["environment"]["ONEDRIVE_SINGLE_DIRECTORY"]
        assert re.fullmatch(r"\$\{STORAGE_[A-Z0-9_]+:\?[^}]+\}", value), (name, value)


def test_it_cannot_run_as_root_by_defaulting_to_it(engines):
    for name, service in engines.items():
        for key in ("ONEDRIVE_UID", "ONEDRIVE_GID"):
            value = service["environment"][key]
            assert ":?" in value, (name, key)  # a required value somewhere in the chain
            assert ":-0}" not in value and "-0}" not in value, (name, key)


def test_its_folder_settings_are_required_too(engines):
    for name, service in engines.items():
        mounts = " ".join(service["volumes"])
        assert "${STORAGE_ENGINE_DIR:?" in mounts, name
        assert re.search(r"CHILD_[0-9]+_NAME:\?", mounts), name  # the child's own name, required
        assert re.search(r"STORAGE_[A-Z0-9]+_REMOTE:\?", mounts), name


def test_the_signin_is_kept_in_a_pinned_volume_named_after_the_container(storage, engines):
    declared = storage["volumes"]
    for name, service in engines.items():
        conf = [m for m in service["volumes"] if m.endswith(":/onedrive/conf")]
        assert len(conf) == 1, name
        volume = conf[0].split(":")[0]
        assert volume == f"{name}-data"
        assert declared[volume] == {"name": volume}  # so moving the stack cannot orphan the token
    assert set(declared) == {f"{n}-data" for n in engines}


def test_the_child_folder_is_mounted_where_the_remote_folder_goes(engines):
    # The tested layout: the client mirrors the remote path under /onedrive/data, so the child's
    # folder is mounted at /onedrive/data/<remote> and the course folders land directly in it.
    for name, service in engines.items():
        nested = [m for m in service["volumes"] if ":/onedrive/data/" in m]
        assert len(nested) == 1, name
        assert nested[0].endswith(
            ":/onedrive/data/${STORAGE_CHILD1_REMOTE:?set STORAGE_CHILD1_REMOTE in .env}"
        )


def test_it_holds_no_household_secrets_and_no_docker_socket(engines):
    # It keeps a Microsoft token and needs nothing else: no .env, no Google credentials.
    for name, service in engines.items():
        assert "env_file" not in service, name
        # An actual `.env` mount (not the words "in .env" inside a `:?` error message).
        assert not any(re.search(r"(^|[:/])\.env(:|$)", m) for m in service["volumes"]), name
        assert not any("google" in m.lower() for m in service["volumes"]), name
        assert not any("docker.sock" in m for m in service["volumes"]), name


def test_it_restarts_on_its_own(engines):
    for name, service in engines.items():
        assert service["restart"] == "unless-stopped", name


def test_the_observer_reads_the_same_share_read_only(main):
    volumes = main["services"]["kids-tada-storage"]["volumes"]
    share = [v for v in volumes if v.endswith(":/storage:ro")]

    assert len(share) == 1, "the observer's share must be mounted read-only"
    assert "STORAGE_SHARE_PATH" in share[0] and "SCAN_SHARE_PATH" in share[0]


def test_the_observer_holds_no_secrets(main):
    service = main["services"]["kids-tada-storage"]
    assert "env_file" not in service
    assert not any(v.startswith("./.env") for v in service["volumes"])


def test_the_observer_reaches_the_backend_by_its_container_name(main):
    env = main["services"]["kids-tada-storage"]["environment"]
    assert env["STORAGE_BACKEND_URL"] == "http://kids-tada-backend:8000"


def test_the_childs_folder_name_has_one_source_not_a_second_setting(engines):
    # The NAS folder is the child's name from .env (CHILD_N_NAME), read directly. A separate
    # STORAGE_..._FOLDER setting would be a second copy to forget when a child is renamed.
    text = STORAGE.read_text(encoding="utf-8")
    assert not re.search(r"STORAGE_[A-Z0-9]*_?FOLDER", text)
    for name, service in engines.items():
        share_mount = next(m for m in service["volumes"] if ":/onedrive/data/" in m)
        assert re.search(r"/\$\{CHILD_[0-9]+_NAME:\?[^}]+\}:/onedrive/data/", share_mount), name
