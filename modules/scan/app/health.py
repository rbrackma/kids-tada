"""What the scan module is doing, for Admin's Modules panel: GET /health on port 8007.

Read-only and tiny on purpose: this container is privileged (USB), so it serves one JSON
document from the standard library, takes no input, and is never published outside the
compose network (no `ports:` in compose.yml). Only the backend asks it.
"""

import json
import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .disk import disk

log = logging.getLogger(__name__)

HEALTH_PORT = 8007
STARTED_AT = datetime.now(UTC).isoformat(timespec="seconds")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _memory_mib() -> int | None:
    """This container's own memory in MiB (ADR-0054), read from /proc. None off Linux."""
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


@dataclass
class ScanStatus:
    """Updated by the watcher, read by the health server. Every change holds the lock."""

    device: str | None = None  # the scanner SANE sees, None while it is off or unplugged
    device_since: str | None = None  # when it appeared or went away
    last_poll: str | None = None  # when the watcher last looked: a stuck loop shows here
    scanning_since: str | None = None
    last_scan: dict | None = None  # {at, result, file, pages, blank_skipped, message}
    scans_since_start: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def polled(self, device: str | None) -> None:
        with self._lock:
            self.last_poll = _now()
            if device != self.device:
                self.device, self.device_since = device, self.last_poll

    def scan_started(self) -> None:
        with self._lock:
            self.scanning_since = _now()

    def scan_finished(self, result: str, *, file: str | None = None, pages: int = 0,
                      blank_skipped: int = 0, message: str = "") -> None:
        """result: saved / incomplete (saved, but the feeder stopped early) / empty / failed."""
        with self._lock:
            self.scanning_since = None
            self.scans_since_start += 1
            self.last_scan = {"at": _now(), "result": result, "file": file, "pages": pages,
                              "blank_skipped": blank_skipped, "message": message[:200]}

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "status": "ok",
                "provider": "scan",
                "version": os.environ.get("APP_VERSION", "dev"),
                "git_sha": os.environ.get("GIT_SHA", "unknown"),
                "started_at": STARTED_AT,
                "memory_mib": _memory_mib(),
                "scanner_connected": self.device is not None,
                "device": self.device,
                "device_since": self.device_since,
                "last_poll": self.last_poll,
                "scanning_since": self.scanning_since,
                "last_scan": dict(self.last_scan) if self.last_scan else None,
                "scans_since_start": self.scans_since_start,
            }


def serve(status: ScanStatus, port: int = HEALTH_PORT) -> ThreadingHTTPServer:
    """Starts the health server on a daemon thread and returns it (tests call shutdown())."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # the name http.server calls
            path = self.path.split("?", 1)[0]
            if path not in ("/health", "/version.json", "/disk"):
                self.send_error(404)
                return
            body = json.dumps(disk() if path == "/disk" else status.snapshot()).encode()  # /disk: ADR-0086
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args) -> None:  # the backend asks every minute: keep logs quiet
            pass

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)  # compose network only: no `ports:`
    threading.Thread(target=server.serve_forever, daemon=True, name="health").start()
    log.info("Health endpoint on port %d (/health)", port)
    return server
