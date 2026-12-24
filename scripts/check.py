#!/usr/bin/env python3
"""One command for every automated check -- the same one locally and in CI.

    python scripts/check.py                  # everything
    python scripts/check.py backend modules/steam frontend
    python scripts/check.py --install ...    # first create/upgrade the virtualenvs (to what CI gets) and node_modules
    python scripts/check.py --list           # the targets

Targets: `backend`, every `modules/<name>` with a pyproject.toml, and `frontend`.

- A Python target runs `ruff check .` then `pytest -q`, in its own directory, with
  that project's own `.venv` when it has one; otherwise the Python running this script
  (that's what CI does: it installs each project into a fresh runner, see
  .github/workflows/wf-1-tests.yml).
- `frontend` first checks that no text is written in a component instead of the French,
  English and German catalogs (frontend/scripts/check-texts.mjs, ADR-0051), then runs, for the
  kiosk and Admin apps: `build`, i.e. `tsc` (type-check) then
  `vite build` -- exactly what their Docker images run. Then that the kiosk's build for old
  tablets is still plain ES5 (frontend/scripts/check-old-tablets.mjs, ADR-0057). (Their `lint` script is not used:
  ESLint is neither installed nor configured in this repo yet.)

Every check is hermetic: no test talks to Google, Pronote, Family Link, Steam or Microsoft, and none
reads the household's .env (each conftest points KIDS_TADA_ENV_FILE at an empty file). The
live checks against real accounts -- the spikes in docs/spikes/ -- are deliberately not
here: they need a parent's credentials, which never go into CI.

Exits non-zero if any check failed, after running all of them, and prints a summary.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"


def python_targets() -> list[str]:
    targets = ["backend"] if (ROOT / "backend" / "pyproject.toml").exists() else []
    targets += sorted(f"modules/{p.parent.name}" for p in (ROOT / "modules").glob("*/pyproject.toml"))
    return targets


def all_targets() -> list[str]:
    return python_targets() + ["frontend"]


def venv_python(project: Path) -> Path | None:
    candidate = project / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    return candidate if candidate.exists() else None


def run(cmd: list[str], cwd: Path) -> bool:
    print(f"  $ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=cwd).returncode == 0


def install_python(project: Path) -> bool:
    python = venv_python(project)
    if python is None:
        if not run([sys.executable, "-m", "venv", ".venv"], project):
            return False
        python = venv_python(project)
    # --upgrade, eagerly: a fresh CI runner (and every image build) installs the latest
    # versions allowed, so a local run must too, or "passes here" won't mean "passes there".
    return run([str(python), "-m", "pip", "install", "-q", "--upgrade", "--upgrade-strategy", "eager",
                "-e", ".[dev]"], project)


def check_python(target: str, install: bool) -> list[tuple[str, bool]]:
    project = ROOT / target
    if install and not install_python(project):
        return [(f"{target}: install", False)]
    python = str(venv_python(project) or sys.executable)
    return [
        (f"{target}: ruff", run([python, "-m", "ruff", "check", "."], project)),
        (f"{target}: pytest", run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider"], project)),
    ]


def check_frontend(install: bool) -> list[tuple[str, bool]]:
    frontend = ROOT / "frontend"
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        return [("frontend: pnpm not found (npm install -g pnpm)", False)]
    if install and not run([pnpm, "install", "--frozen-lockfile"], frontend):
        return [("frontend: install", False)]
    node = shutil.which("node")
    results = [(
        "frontend: every text is translated",
        node is not None and run([node, "scripts/check-texts.mjs"], frontend),
    )]
    for app in ("screen", "admin"):
        results.append((f"frontend/{app}: tsc + vite build", run([pnpm, "--filter", app, "build"], frontend)))
    results.append((
        "frontend/screen: old tablets can read it",
        node is not None and run([node, "scripts/check-old-tablets.mjs"], frontend),
    ))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("targets", nargs="*", help="default: all")
    parser.add_argument("--install", action="store_true", help="create/update virtualenvs and node_modules first")
    parser.add_argument("--list", action="store_true", help="print the targets and exit")
    args = parser.parse_args()

    if args.list:
        print("\n".join(all_targets()))
        return 0
    targets = [t.rstrip("/").replace("\\", "/") for t in args.targets] or all_targets()
    unknown = [t for t in targets if t not in all_targets()]
    if unknown:
        parser.error(f"unknown target(s): {', '.join(unknown)} -- see --list")

    results: list[tuple[str, bool]] = []
    started = time.monotonic()
    for target in targets:
        print(f"\n=== {target}", flush=True)
        results += check_frontend(args.install) if target == "frontend" else check_python(target, args.install)

    print(f"\n=== Summary ({time.monotonic() - started:.0f}s)")
    for name, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    failed = [name for name, ok in results if not ok]
    print(f"\n{'All checks passed.' if not failed else f'{len(failed)} check(s) failed.'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
