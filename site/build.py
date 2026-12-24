#!/usr/bin/env python3
"""Build the project's site into site/dist: the product page, the wall screen demo and the Admin demo.

    python site/build.py                       # for a domain of its own: /
    python site/build.py --base /kids-tada/    # for rbrackma.github.io/kids-tada/
    python site/build.py --serve               # then open http://localhost:4180
"""
import argparse
import functools
import http.server
import os
import shutil
import subprocess
from pathlib import Path

SITE = Path(__file__).resolve().parent
APPS = SITE.parent / "frontend/apps"
DIST = SITE / "dist"


def build(base: str) -> None:
    for app, folder in (("screen", "demo"), ("admin", "admin")):
        env = os.environ | {"DEMO_BASE": f"{base}{folder}/"}
        subprocess.run(["node", "node_modules/vite/bin/vite.js", "build", "--mode", "demo", "--logLevel", "error"], cwd=APPS / app, env=env, check=True)
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    for name in ("index.html", "style.css", "page.js"):
        shutil.copy(SITE / name, DIST)
    shutil.copytree(SITE / "pictures", DIST / "pictures")
    shutil.copytree(APPS / "screen/dist-demo", DIST / "demo")
    shutil.copytree(APPS / "admin/dist-demo", DIST / "admin")
    for icon in ("icon.svg", "icon-180.png", "icon-192.png"):  # Admin asks for its icon at the root
        shutil.copy(APPS / "admin/public" / icon, DIST)
    print(f"{DIST}: {sum(f.stat().st_size for f in DIST.rglob('*') if f.is_file()) / 1e6:.1f} MB")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="/")
    parser.add_argument("--serve", action="store_true", help="show it on http://localhost:4180 afterwards")
    parser.add_argument("--no-build", action="store_true")
    args = parser.parse_args()
    if not args.no_build:
        build(args.base)
    if args.serve:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
        http.server.ThreadingHTTPServer(("127.0.0.1", 4180), handler).serve_forever()


if __name__ == "__main__":
    main()
