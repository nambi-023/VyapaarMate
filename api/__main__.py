"""Run the read-only API: `python -m api`.

It binds to loopback by default. A remote bind is refused unless
`VM_API_ALLOW_REMOTE=1`, because M1 has no authentication yet.
"""

from __future__ import annotations

import os

import uvicorn

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def main() -> None:
    host = os.environ.get("VM_API_HOST", "127.0.0.1")
    if host not in LOOPBACK and os.environ.get("VM_API_ALLOW_REMOTE") != "1":
        raise SystemExit(
            f"Refusing to bind {host}: API v1 has no authentication. "
            "Use 127.0.0.1, or set VM_API_ALLOW_REMOTE=1 if you accept that risk."
        )
    uvicorn.run(
        "api.main:app",
        host=host,
        port=int(os.environ.get("VM_API_PORT", "8600")),
        log_level="info",
    )


if __name__ == "__main__":
    main()
