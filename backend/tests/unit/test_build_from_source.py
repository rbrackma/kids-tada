"""scripts/build-from-source.sh, run with a stand-in for `docker` that writes down what it is asked."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "build-from-source.sh"
# Windows' own `bash` opens WSL, so only Git Bash's `sh` is asked for.
SH = shutil.which("sh")

pytestmark = pytest.mark.skipif(SH is None or not SCRIPT.is_file(), reason="needs sh and the whole checkout")

DOCKER = """#!/bin/sh
echo "$*" >> "$DOCKER_LOG"
case "$*" in
  *"config --services") printf '%s\\n' kids-tada-backend kids-tada-steam kids-tada-watchtower kids-tada-storage-onedrive-child1 ;;
  "container inspect kids-tada-steam") exit 1 ;;
  "compose build") exit "${BUILD_EXIT:-0}" ;;
esac
"""


def run(tmp_path, **env) -> tuple[int, list[str]]:
    root = tmp_path / "kids-tada"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "scripts")
    for command, text in {"docker": DOCKER, "git": "#!/bin/sh\necho main\n"}.items():
        file = tmp_path / "bin" / command
        file.parent.mkdir(exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")
        file.chmod(0o755)
    log = tmp_path / "log"
    done = subprocess.run(
        [SH, str(root / "scripts" / SCRIPT.name)],
        env={**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}", "DOCKER_LOG": str(log), **env},
        capture_output=True, text=True, encoding="utf-8", timeout=30, check=False,
    )
    return done.returncode, log.read_text(encoding="utf-8").splitlines()


def test_old_containers_go_after_the_build_and_before_the_start(tmp_path):
    code, asked = run(tmp_path)
    assert code == 0
    steps = ["compose build", "stop kids-tada-backend", "rm kids-tada-backend", "compose up -d"]
    assert [a for a in asked if a in steps] == steps


def test_only_containers_that_exist_and_are_built_here_are_removed_and_no_volume(tmp_path):
    _, asked = run(tmp_path)
    assert [a for a in asked if a.startswith(("rm", "volume"))] == ["rm kids-tada-backend"]


def test_a_failed_build_leaves_everything_running(tmp_path):
    code, asked = run(tmp_path, BUILD_EXIT="1")
    assert code != 0
    assert not [a for a in asked if a.startswith(("stop", "rm")) or a == "compose up -d"]
