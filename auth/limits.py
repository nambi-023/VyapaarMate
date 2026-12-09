"""Login throttling (M9 security pass).

Five wrong passwords for the same address within ten minutes block further
attempts for that address, from that client address, until the window passes.
State is held in this process only: a restart clears it, and two API processes
would not share it. That limit is stated in `docs/M9_READINESS.md`.
"""

from __future__ import annotations

import threading
import time
from collections import deque

MAX_FAILURES = 5
WINDOW_SECONDS = 600

_LOCK = threading.Lock()
_FAILURES: dict[str, deque[float]] = {}


def _key(ip: str | None, email: str | None) -> str:
    return f"{(ip or 'unknown').strip()}|{(email or '').strip().lower()}"


def _prune(queue: deque[float], now: float) -> None:
    while queue and now - queue[0] > WINDOW_SECONDS:
        queue.popleft()


def retry_after(ip: str | None, email: str | None) -> int:
    """Seconds until this address may try again. 0 means it may try now."""
    now = time.monotonic()
    with _LOCK:
        queue = _FAILURES.get(_key(ip, email))
        if not queue:
            return 0
        _prune(queue, now)
        if len(queue) < MAX_FAILURES:
            return 0
        return max(1, int(WINDOW_SECONDS - (now - queue[0])) + 1)


def record_failure(ip: str | None, email: str | None) -> None:
    now = time.monotonic()
    with _LOCK:
        queue = _FAILURES.setdefault(_key(ip, email), deque())
        _prune(queue, now)
        queue.append(now)


def clear(ip: str | None, email: str | None) -> None:
    with _LOCK:
        _FAILURES.pop(_key(ip, email), None)


def reset() -> None:
    """Test hook. Also what a process restart does."""
    with _LOCK:
        _FAILURES.clear()
