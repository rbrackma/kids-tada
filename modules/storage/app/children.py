"""Who the children are, asked of the backend rather than configured twice.

The backend already knows every child's id and name (`GET /config`). Asking it means the ids
here can never drift from the ones the kiosk uses, and no `STORAGE_CHILD_N_*` block is needed
in `.env` (ADR-0038) — the same approach as the classify module, for the same reasons.

If the backend cannot be reached the last answer is kept, and with no answer at all there are
simply no children: nothing is watched. That is the safe direction to fail in.
"""

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)

Fetcher = Callable[[str], list[dict]]

_TIMEOUT_SECONDS = 5.0

# The same characters classify strips from a child's name to make their folder, so the two
# modules land on the same folder for the same child (`<root>/<child name>`).
_UNSAFE_IN_FOLDER_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(frozen=True)
class Child:
    id: str
    name: str

    @property
    def folder_name(self) -> str:
        """The child's display name as one harmless path component."""

        def clean(value: str) -> str:
            return _UNSAFE_IN_FOLDER_NAME.sub("", value).strip(" .")

        return clean(self.name) or clean(self.id) or "inconnu"


def fetch_children(backend_url: str) -> list[dict]:
    response = httpx.get(f"{backend_url}/config", timeout=_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()["children"]


class ChildrenSource:
    def __init__(
        self,
        backend_url: str,
        cache_seconds: float = 300,
        fetch: Fetcher = fetch_children,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._url = backend_url
        self._ttl = cache_seconds
        self._fetch = fetch
        self._clock = clock
        self._children: tuple[Child, ...] = ()
        self._fetched_at: float | None = None

    def get(self) -> tuple[Child, ...]:
        if not self._url:
            return ()
        now = self._clock()
        if self._fetched_at is not None and now - self._fetched_at < self._ttl:
            return self._children
        try:
            rows = self._fetch(self._url)
            self._children = tuple(
                Child(str(row["id"]), str(row["name"])) for row in rows if row.get("name")
            )
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            # Keep whatever we had; retry on the next call rather than after a full TTL.
            log.warning("Could not read the children from %s: %s", self._url, exc)
            return self._children
        self._fetched_at = now
        return self._children
