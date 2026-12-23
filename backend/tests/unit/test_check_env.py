"""scripts/check-env.sh, run for real against a fake `docker`: it takes lines out of a household's
.env, so what must hold is that nothing needed goes, and that no value is ever printed."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check-env.sh"
# `docker exec <container> …` succeeds when a file of that name says the container copied its lines.
FAKE_DOCKER = """#!/bin/sh
[ "$1" = info ] && exit 0
[ "$1" = exec ] && [ -e "$FAKE_COPIED/$2" ]
"""
ENV = """# My notes stay
TIMEZONE=Europe/Paris
DATABASE_URL=sqlite:///./data/kids-tasks.db
COMPOSE_PROFILES=steam
CHILD_1_ID=child1
CHILD_1_NAME=Lina
CHILD_DELETION_ONLY_ON_NAS=true
DEFAULT_COIN_VALUE=1
STEAM_CHILD_1_STEAMID=hidden-value
STEAM_GRANT_METHOD=temporary
STEAM_PROVIDER_URL=on
PRONOTE_CHILD_1_EDUCONNECT_PASSWORD=hidden=value
GIPHY_API_KEY=hidden-value
MY_OWN=hidden-value
"""


@pytest.fixture
def run(tmp_path):
    bash = shutil.which("bash")
    if bash is None or "system32" in bash.lower():
        git = shutil.which("git")
        bash = str(Path(git).resolve().parents[1] / "bin" / "bash.exe") if git else None
    if bash is None or not Path(bash).exists():
        pytest.skip("no shell here")
    tools, copied = tmp_path / "tools", tmp_path / "copied"
    tools.mkdir()
    copied.mkdir()
    (tools / "docker").write_text(FAKE_DOCKER, newline="\n")
    (tools / "docker").chmod(0o755)
    (tmp_path / ".env").write_text(ENV, newline="\n")

    def _run(*args, containers=(), answer=""):
        for name in containers:
            (copied / name).touch()
        done = subprocess.run(
            [bash, "-c", 'PATH="$(cd tools && pwd):$PATH" exec sh "$0" "$@"', SCRIPT.as_posix(), *args],
            cwd=tmp_path, input=answer.encode(), capture_output=True, timeout=60, check=False,
            env={**os.environ, "FAKE_COPIED": copied.as_posix()},
        )
        done.stdout, done.stderr = done.stdout.decode(), done.stderr.decode()
        assert "hidden" not in done.stdout + done.stderr  # a value is never printed
        return done

    _run.file = tmp_path / ".env"
    _run.copy = tmp_path / ".env.before-cleanup"
    return _run


def part(output, title):
    block = output.split(title, 1)[1].split("\n\n", 1)[0] if title in output else ""
    return {line.strip() for line in block.splitlines()[1:]}


ALL = ("kids-tada-backend", "kids-tada-steam", "kids-tada-school-pronote")


def test_it_only_looks(run):
    out = run(containers=ALL).stdout
    assert part(out, "CAN GO") == {
        "CHILD_1_ID", "CHILD_1_NAME", "DEFAULT_COIN_VALUE", "STEAM_CHILD_1_STEAMID", "STEAM_PROVIDER_URL",
        "PRONOTE_CHILD_1_EDUCONNECT_PASSWORD", "GIPHY_API_KEY",
    }
    assert part(out, "NOT KNOWN") == {"MY_OWN"}
    assert "NOT YET" not in out
    assert run.file.read_text() == ENV


def test_what_a_container_has_not_copied_stays(run):
    out = run(containers=["kids-tada-backend"]).stdout
    assert part(out, "NOT YET") == {"STEAM_CHILD_1_STEAMID", "PRONOTE_CHILD_1_EDUCONNECT_PASSWORD"}


def test_clean_keeps_what_is_needed_and_a_copy(run):
    run("--clean", containers=ALL, answer="y\n")
    assert run.file.read_text() == (
        "# My notes stay\nTIMEZONE=Europe/Paris\nDATABASE_URL=sqlite:///./data/kids-tasks.db\n"
        "COMPOSE_PROFILES=steam\nCHILD_DELETION_ONLY_ON_NAS=true\nSTEAM_GRANT_METHOD=temporary\nMY_OWN=hidden-value\n"
    )
    assert run.copy.read_text() == ENV
    assert run("--clean", answer="y\n").returncode == 0  # nothing left to take out


def test_without_a_yes_nothing_changes(run):
    run("--clean", containers=ALL, answer="\n")
    assert run.file.read_text() == ENV
    assert not run.copy.exists()


def test_the_name_onedrive_needs_stays(run):
    run.file.write_text(ENV + "STORAGE_CHILD1_REMOTE=school\n", newline="\n")
    assert "CHILD_1_NAME" in part(run(containers=ALL).stdout, "KEEP")


def test_every_childs_name_stays_while_onedrive_is_on(run):
    run.file.write_text(ENV + "CHILD_2_NAME=Hugo\nCOMPOSE_FILE=compose.yml:compose.storage.yml\n", newline="\n")
    out = run(containers=ALL).stdout
    assert {"CHILD_1_NAME", "CHILD_2_NAME"} <= part(out, "KEEP")
    assert "MISSING" not in out


def test_a_missing_name_onedrive_needs_is_said(run):
    run.file.write_text(ENV.replace("CHILD_1_NAME=Lina\n", "") + "STORAGE_CHILD1_REMOTE=school\n", newline="\n")
    assert part(run(containers=ALL).stdout, "MISSING") == {"CHILD_1_NAME"}


def test_every_line_of_the_example_is_known(run):
    example = SCRIPT.parents[1] / ".env.example"
    lines = [line.lstrip("#") for line in example.read_text(encoding="utf-8").splitlines() if "=" in line and line.lstrip("#")[:1].isupper()]
    run.file.write_text("\n".join(line for line in lines if line.split("=")[0].replace("_", "").isalnum()) + "\n", newline="\n")
    out = run(containers=ALL).stdout
    assert part(out, "NOT KNOWN") == set()
    assert "CAN GO" not in out
