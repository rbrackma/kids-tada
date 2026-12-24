"""A pause on calls to outside services (ADR-0081): however many ask, one call of each kind
per child and about per minute. Whoever asks in between gets the last answer, an error
included, so that a flood never uses up a quota or makes a service lock the account."""

import threading
import time
from collections.abc import Callable, Hashable
from typing import Any, TypeVar

# Just under a minute: the kiosk asks every 60 s, and must not get the same answer twice.
PAUSE_SECONDS = 55

T = TypeVar("T")


class Pause:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[Hashable, threading.Lock] = {}
        self._kept: dict[Hashable, tuple[float, Any, Exception | None]] = {}
        self._changes = 0

    def once(self, key: Hashable, call: Callable[[], T]) -> T:
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:  # those who ask during the call wait for its answer
            with self._guard:
                kept, changes = self._kept.get(key), self._changes
            if kept is None or time.monotonic() - kept[0] >= PAUSE_SECONDS:
                try:
                    answer, error = call(), None
                except Exception as exc:  # noqa: BLE001 - kept like an answer, raised below
                    answer, error = None, exc
                kept = (time.monotonic(), answer, error)
                with self._guard:
                    if changes == self._changes:  # else it may show what was before the change
                        self._kept[key] = kept
        if kept[2] is not None:
            raise kept[2].with_traceback(None)
        return kept[1]

    def forget(self) -> None:
        """After a change: the next one who asks gets a fresh answer."""
        with self._guard:
            self._changes += 1
            self._kept.clear()


pause = Pause()


class PausedReader:
    """The client, for requests that only read: each of its calls is made once per pause, by its
    name and its first argument (whose limits). Never for a grant or a change, which must see
    the present."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def __getattr__(self, name: str) -> Callable[..., Any]:
        call = getattr(self._client, name)
        return lambda *args: pause.once((name, *args[:1]), lambda: call(*args))
