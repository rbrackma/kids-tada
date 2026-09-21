"""scripts/migrate-container-names.sh (ADR-0035, ADR-0042), run for real against a fake `docker`.

The script moves a household's database between Docker volumes, so it is tested by
behaviour, not by reading it: a stand-in `docker` keeps each volume as a directory, and the
real script is run against it. What must hold above all is that the original data is never
lost, whatever goes wrong.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "migrate-container-names.sh"

# A stand-in for the parts of `docker` the script uses. Volumes are directories under
# $FAKE_DOCKER_STATE/volumes and containers are marker files, so `docker run -v a:/from
# -v b:/to alpine sh -c '...'` can be emulated by rewriting the mount points to those
# directories and running the command with the host's own shell and coreutils.
FAKE_DOCKER = r"""#!/usr/bin/env bash
S="$FAKE_DOCKER_STATE"
echo "$*" >> "$S/calls.log"
cmd="$1"; shift
case "$cmd" in
  info) [ -e "$S/unreachable" ] && exit 1; exit 0 ;;
  inspect) [ -e "$S/containers/$1" ] ;;
  stop) shift 2; [ -e "$S/containers/$1" ] && touch "$S/stopped_$1" ;;
  rm) rm -f "$S/containers/$1" ;;
  volume)
    sub="$1"; shift
    case "$sub" in
      ls) ls "$S/volumes" ;;
      create) mkdir -p "$S/volumes/$1" ;;
    esac ;;
  run)
    declare -A MOUNT
    while [ $# -gt 0 ]; do
      case "$1" in
        --rm) shift ;;
        -v) spec="$2"; shift 2
            name="${spec%%:*}"; rest="${spec#*:}"; point="${rest%%:*}"
            MOUNT["$point"]="$S/volumes/$name" ;;
        alpine) shift; break ;;
        *) shift ;;
      esac
    done
    # $1=sh $2=-c $3=command
    command="$3"
    for point in "${!MOUNT[@]}"; do command="${command//$point/${MOUNT[$point]}}"; done
    bash -c "$command"
    status=$?
    if [ -e "$S/corrupt_copy" ] && [[ "$3" == *"cp -a"* ]]; then
      echo corruption > "${MOUNT[/to]}/injected-by-test"
    fi
    exit $status ;;
esac
"""

# What a household's volumes look like before the rename.
OLD = {
    "kids-tada_kids-data": {
        "kids-tasks.db": b"SQLite format 3\x00" + bytes(range(256)) * 40,
        "gifs/approved/child1/1.gif": b"GIF89a-one",
        "gifs/pending/child2/2.gif": b"GIF89a-two",
    },
    "kids-tada_pronote-data": {"pronote.db": b"pronote-rows"},
    "kids-tada_classify-data": {"classify.db": b"classify-rows"},
}
OLD_CONTAINERS = [
    "backend", "screen", "admin", "pronote", "scan", "classify", "kids-tada-classify",
    "kids-tada-watchtower-1",
]
NEW = {
    "kids-data": "kids-tada-backend-data",
    "pronote-data": "kids-tada-school-pronote-data",
    "classify-data": "kids-tada-scanner-classifier-data",
}


def find_bash() -> str | None:
    """A bash that actually works — not Windows' WSL launcher, which is often first on PATH."""
    candidates = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        shutil.which("bash"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            probe = subprocess.run([candidate, "-c", "echo ok"], capture_output=True, text=True, check=False)
            if probe.returncode == 0 and probe.stdout.strip() == "ok":
                return candidate
    return None


BASH = find_bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="needs a working bash")


class Nas:
    """A fake Docker host on disk, and a way to run the real script against it."""

    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "volumes").mkdir(parents=True)
        (root / "containers").mkdir()
        (root / "calls.log").write_text("")
        self.fake = root / "fake-docker.sh"
        self.fake.write_text(FAKE_DOCKER, newline="\n")

    def volume(self, name: str) -> Path:
        return self.root / "volumes" / name

    def add_volume(self, name: str, files: dict[str, bytes]) -> None:
        for relative, content in files.items():
            target = self.volume(name) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        self.volume(name).mkdir(parents=True, exist_ok=True)

    def add_containers(self, names: list[str]) -> None:
        for name in names:
            (self.root / "containers" / name).write_text("running")

    def containers(self) -> set[str]:
        return {p.name for p in (self.root / "containers").iterdir()}

    def volumes(self) -> set[str]:
        return {p.name for p in (self.root / "volumes").iterdir()}

    def tree(self, name: str) -> dict[str, bytes]:
        base = self.volume(name)
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}

    def run(self, *args: str, stdin: str = "", corrupt: bool = False, unreachable: bool = False):
        if corrupt:
            (self.root / "corrupt_copy").write_text("")
        if unreachable:
            (self.root / "unreachable").write_text("")
        env = {
            **os.environ,
            "DOCKER": f"bash {self.fake.as_posix()}",
            "FAKE_DOCKER_STATE": self.root.as_posix(),
        }
        return subprocess.run(
            [BASH, SCRIPT.as_posix(), *args],
            input=stdin, capture_output=True, text=True, env=env, timeout=120, check=False,
        )


@pytest.fixture
def nas(tmp_path) -> Nas:
    host = Nas(tmp_path / "docker")
    for name, files in OLD.items():
        host.add_volume(name, files)
    host.add_containers(OLD_CONTAINERS)
    return host


def test_a_dry_run_changes_nothing(nas):
    result = nas.run("--dry-run")

    assert result.returncode == 0, result.stderr
    assert "dry run" in result.stdout.lower()
    assert nas.containers() == set(OLD_CONTAINERS), "no container may be stopped or removed"
    assert nas.volumes() == set(OLD), "no volume may be created"


def test_the_data_is_copied_verified_and_the_originals_are_left_untouched(nas):
    result = nas.run("--yes")

    assert result.returncode == 0, result.stdout + result.stderr
    assert nas.tree("kids-tada-backend-data") == nas.tree("kids-tada_kids-data") == OLD["kids-tada_kids-data"]
    assert nas.tree("kids-tada-school-pronote-data") == OLD["kids-tada_pronote-data"]
    assert nas.tree("kids-tada-scanner-classifier-data") == OLD["kids-tada_classify-data"]
    assert set(OLD) <= nas.volumes(), "an old volume must never be deleted by the script"
    assert nas.tree("kids-tada_kids-data") == OLD["kids-tada_kids-data"], "and never modified"
    assert "verified: identical" in result.stdout


def test_the_old_containers_are_stopped_gracefully_and_removed(nas):
    nas.run("--yes")

    assert nas.containers() == set()
    calls = (nas.root / "calls.log").read_text().splitlines()
    stops = [c for c in calls if c.startswith("stop ")]
    assert len(stops) == len(OLD_CONTAINERS)
    assert all("-t 30" in c for c in stops), "SQLite needs time to close cleanly"
    first_copy = next(i for i, c in enumerate(calls) if "cp -a" in c)
    last_stop = max(i for i, c in enumerate(calls) if c.startswith("stop "))
    assert last_stop < first_copy, "nothing may be copied while a container could still be writing"


def test_it_never_deletes_anything_it_did_not_create(nas):
    nas.run("--yes")

    calls = (nas.root / "calls.log").read_text()
    assert "volume rm" not in calls and "volume prune" not in calls and "system prune" not in calls


def test_the_next_steps_tell_the_user_how_to_remove_the_old_volumes_but_do_not_do_it(nas):
    result = nas.run("--yes")

    for old in OLD:
        assert f"sudo docker volume rm {old}" in result.stdout
    assert "AFTER you have checked" in result.stdout


def test_running_it_again_is_safe_and_never_overwrites_the_new_volume(nas):
    nas.run("--yes")
    # After the migration the new stack runs and the household earns coins.
    (nas.volume("kids-tada-backend-data") / "kids-tasks.db").write_bytes(b"NEWER DATA")

    again = nas.run("--yes")

    assert again.returncode == 0, again.stdout + again.stderr
    assert "already has data" in again.stdout
    assert (nas.volume("kids-tada-backend-data") / "kids-tasks.db").read_bytes() == b"NEWER DATA"


def test_a_new_volume_that_already_has_data_is_left_alone_even_if_the_old_one_differs(nas):
    nas.add_volume("kids-tada-backend-data", {"kids-tasks.db": b"LIVE DATA"})

    result = nas.run("--yes")

    assert result.returncode == 0
    assert nas.tree("kids-tada-backend-data") == {"kids-tasks.db": b"LIVE DATA"}


def test_a_feature_that_was_never_used_is_skipped_not_an_error(nas):
    shutil.rmtree(nas.volume("kids-tada_classify-data"))

    result = nas.run("--yes")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "kids-tada-scanner-classifier-data" not in nas.volumes()
    assert "never used" in result.stdout
    assert nas.tree("kids-tada-backend-data") == OLD["kids-tada_kids-data"]


class TestClassifierRename:
    """The classifier moved twice: `classify-data`, then `kids-tada-classify-data` (ADR-0035),
    then `kids-tada-scanner-classifier-data` (ADR-0042). A household can be at either."""

    NEW_VOLUME = "kids-tada-scanner-classifier-data"

    def test_a_household_already_on_the_adr_0035_names_moves_only_the_classifier(self, tmp_path):
        host = Nas(tmp_path / "docker")
        host.add_volume("kids-tada-backend-data", {"kids-tasks.db": b"LIVE coins"})
        host.add_volume("kids-tada-school-pronote-data", {"pronote.db": b"LIVE pronote"})
        host.add_volume("kids-tada-classify-data", {"classify.db": b"LIVE rules and hints"})
        host.add_containers(["kids-tada-backend", "kids-tada-classify"])

        result = host.run("--yes")

        assert result.returncode == 0, result.stdout + result.stderr
        assert host.tree(self.NEW_VOLUME) == {"classify.db": b"LIVE rules and hints"}
        assert host.tree("kids-tada-classify-data") == {"classify.db": b"LIVE rules and hints"}, "the original stays"
        assert host.tree("kids-tada-backend-data") == {"kids-tasks.db": b"LIVE coins"}, "nothing else is touched"
        assert host.containers() == {"kids-tada-backend"}, "only the old classifier is stopped; the backend keeps running"

    def test_the_newer_volume_wins_over_the_rollback_copy_the_first_migration_left(self, tmp_path):
        """Both exist: the old one is stale by weeks. Copying it would silently roll back the
        household's rules, folder mapping and every scan's state."""
        host = Nas(tmp_path / "docker")
        host.add_volume("kids-tada_classify-data", {"classify.db": b"STALE, from before the first migration"})
        host.add_volume("kids-tada-classify-data", {"classify.db": b"LIVE, weeks newer"})

        result = host.run("--yes")

        assert result.returncode == 0, result.stdout + result.stderr
        assert host.tree(self.NEW_VOLUME) == {"classify.db": b"LIVE, weeks newer"}
        assert "just filled from a newer volume" in result.stdout

    def test_a_household_still_on_the_very_old_names_goes_straight_to_the_new_one(self, tmp_path):
        host = Nas(tmp_path / "docker")
        host.add_volume("kids-tada_classify-data", {"classify.db": b"only copy"})

        result = host.run("--yes")

        assert result.returncode == 0, result.stdout + result.stderr
        assert host.tree(self.NEW_VOLUME) == {"classify.db": b"only copy"}
        assert "kids-tada-classify-data" not in host.volumes(), "the intermediate name is never created"

    def test_running_it_again_after_the_classifier_has_new_data_never_rolls_it_back(self, tmp_path):
        host = Nas(tmp_path / "docker")
        host.add_volume("kids-tada-classify-data", {"classify.db": b"before"})
        host.run("--yes")
        (host.volume(self.NEW_VOLUME) / "classify.db").write_bytes(b"AFTER, written by the renamed container")

        again = host.run("--yes")

        assert again.returncode == 0, again.stdout + again.stderr
        assert (host.volume(self.NEW_VOLUME) / "classify.db").read_bytes() == b"AFTER, written by the renamed container"

    def test_the_old_classifier_container_is_stopped_before_its_volume_is_copied(self, tmp_path):
        host = Nas(tmp_path / "docker")
        host.add_volume("kids-tada-classify-data", {"classify.db": b"x"})
        host.add_containers(["kids-tada-classify"])

        host.run("--yes")

        calls = (host.root / "calls.log").read_text().splitlines()
        stop = next(i for i, c in enumerate(calls) if c.startswith("stop ") and c.endswith("kids-tada-classify"))
        copy = next(i for i, c in enumerate(calls) if "cp -a" in c)
        assert stop < copy


def test_an_ambiguous_old_volume_stops_everything_rather_than_guessing(nas):
    nas.add_volume("other-project_kids-data", {"kids-tasks.db": b"someone else's"})

    result = nas.run("--yes")

    assert result.returncode == 2
    assert "refusing to guess" in result.stderr
    assert "kids-tada-backend-data" not in nas.volumes(), "nothing may be copied"


def test_a_copy_that_does_not_match_is_caught_and_the_original_is_intact(nas):
    result = nas.run("--yes", corrupt=True)

    assert result.returncode == 3
    assert "VERIFICATION FAILED" in result.stderr
    assert "Nothing has been deleted" in result.stderr
    assert nas.tree("kids-tada_kids-data") == OLD["kids-tada_kids-data"]


def test_without_confirmation_it_stops_before_changing_anything(nas):
    result = nas.run(stdin="n\n")

    assert result.returncode == 1
    assert "nothing was changed" in result.stdout.lower()
    assert nas.containers() == set(OLD_CONTAINERS)
    assert nas.volumes() == set(OLD)


def test_confirming_interactively_proceeds(nas):
    result = nas.run(stdin="y\n")

    assert result.returncode == 0, result.stdout + result.stderr
    assert nas.containers() == set()


def test_an_unreachable_docker_is_explained_and_nothing_happens(nas):
    result = nas.run("--yes", unreachable=True)

    assert result.returncode == 1
    assert "sudo" in result.stderr
    assert nas.containers() == set(OLD_CONTAINERS)


def test_an_unknown_option_is_refused(nas):
    assert nas.run("--frobnicate").returncode == 64


def test_the_script_and_the_compose_file_agree_on_the_new_volume_names():
    import yaml

    compose = yaml.safe_load((SCRIPT.parents[1] / "compose.yml").read_text(encoding="utf-8"))
    declared = {v["name"] for v in compose["volumes"].values()}

    # Every volume the script fills must be one compose uses. The reverse is deliberately not
    # required: a volume added *after* the rename (storage, ADR-0038) never had an old name, so
    # there is nothing to migrate into it.
    assert set(NEW.values()) <= declared, "a volume the script fills must be one compose uses"


@pytest.mark.skipif(sys.platform == "win32", reason="exec bit is not meaningful on Windows")
def test_the_script_is_executable():
    assert os.access(SCRIPT, os.X_OK)
