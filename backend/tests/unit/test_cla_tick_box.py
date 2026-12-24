"""An outside pull request passes wf-4-cla only with the agreement's box ticked.

The sentence stands in three files: the pull request template, the workflow and CLA.md. If one of
them changes alone, a contributor who ticks the box still fails, or nobody knows what was agreed.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO = Path(__file__).resolve().parents[3]
TEMPLATE = (REPO / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
WORKFLOW = yaml.safe_load((REPO / ".github" / "workflows" / "wf-4-cla.yml").read_text(encoding="utf-8"))
(STEP,) = WORKFLOW["jobs"]["wf-4-job-1-cla"]["steps"]
SENTENCE = STEP["env"]["SENTENCE"]
BOX = f"- [ ] {SENTENCE}"


def git_bash() -> str | None:
    """On Windows, `bash` alone may be WSL's: take the one that comes with Git."""
    if sys.platform != "win32":
        return shutil.which("bash")
    git = shutil.which("git")
    found = [p / "bin" / "bash.exe" for p in Path(git).parents] if git else []
    return next((str(p) for p in found if p.exists()), None)


def test_same_sentence_everywhere():
    assert TEMPLATE.splitlines().count(BOX) == 1
    assert SENTENCE in (REPO / "CLA.md").read_text(encoding="utf-8")


@pytest.mark.skipif(git_bash() is None, reason="needs bash")
@pytest.mark.parametrize(
    ("description", "accepted"),
    [
        (TEMPLATE, False),
        (TEMPLATE.replace("[ ]", "[x]"), True),
        (TEMPLATE.replace("[ ]", "[X]").replace("\n", "\r\n"), True),  # as GitHub's page sends it
        ("x" * 60_000 + "\n" + BOX.replace("[ ]", "[x]"), True),
        ("", False),
        (SENTENCE, False),
        (BOX.replace("[ ]", "[x]").replace("I agree", "I do not agree"), False),
        ("$(exit 0) `exit 0` '; exit 0; \"", False),  # read as text, never run
    ],
    ids=["unticked", "ticked", "ticked-crlf", "long", "empty", "no-box", "reworded", "code"],
)
def test_the_check_reads_the_box(tmp_path, description, accepted):
    script = tmp_path / "step.sh"
    script.write_text(STEP["run"], encoding="utf-8", newline="\n")
    env = {**os.environ, "GITHUB_WORKFLOW": "wf-4-cla", "SENTENCE": SENTENCE, "DESCRIPTION": description}
    if sys.platform == "win32" and len(description) > 30_000:
        pytest.skip("Windows allows no variable this long; GitHub's Linux does")
    done = subprocess.run([git_bash(), str(script)], check=False, env=env, capture_output=True, text=True, timeout=30)
    assert (done.returncode == 0) is accepted, done.stderr
    assert accepted or "::error" in done.stdout
