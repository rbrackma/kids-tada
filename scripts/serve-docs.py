#!/usr/bin/env python3
"""
Serve only doc-as-code-architecture/, doc-as-code-specifications/,
doc-as-code-database/ and docs/ over HTTP — never the rest of the repo.

`python3 -m http.server` from the repo root (the command these two pages used to
be documented with) serves EVERY file under the working directory, with a raw
directory listing at "/". That includes .env, google-api-credentials-*.json and
google-api-token-*.json — all gitignored precisely because they're secrets, but
http.server doesn't know or care about .gitignore.

This wrapper allowlists just the documentation folders. `docs/` (ADRs and
how-to guides — plain Markdown, no secrets) is included so the "Key detail"
links in the doc-as-code-architecture/doc-as-code-specifications tables resolve instead of 404ing.
Everything else (including "/" itself) returns 404 instead of a listing.

Usage (from repo root):
    python3 scripts/serve-docs.py [port]   # default port 9998
"""
from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ALLOWED_PREFIXES = ("/doc-as-code-architecture/", "/doc-as-code-specifications/", "/doc-as-code-database/", "/docs/")
DEFAULT_PORT = 9998


class DocsOnlyHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path in ("/", ""):
            self.send_response(302)
            self.send_header("Location", "/doc-as-code-architecture/")
            self.end_headers()
            return None
        if not path.startswith(ALLOWED_PREFIXES):
            self.send_error(404, "Not found")
            return None
        return super().send_head()

    def log_message(self, format: str, *args) -> None:
        # Default logging is fine, just routed through print() consistently.
        print(f"{self.address_string()} - {format % args}")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    handler = partial(DocsOnlyHandler, directory=str(REPO_ROOT))
    with ThreadingHTTPServer(("", port), handler) as httpd:
        print(f"Serving the doc-as-code-* pages and docs/ ONLY (nothing else in the repo) — no other path or listing is reachable.")
        print(f"  http://localhost:{port}/doc-as-code-architecture/")
        print(f"  http://localhost:{port}/doc-as-code-specifications/")
        print(f"  http://localhost:{port}/doc-as-code-database/")
        print(f"  http://localhost:{port}/docs/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
