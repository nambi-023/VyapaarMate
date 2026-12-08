"""Offline test harness for VyapaarMate.

`matcher.py` embeds catalogue names through the SIE client, so a fake client must
be installed before `matcher` is imported. This conftest does that at module
level, disables the embedding disk cache (so a cached real vector can never leak
into a fake-embedded test), and blocks sockets for the whole session.

What this proves: the wiring between extraction, matching, the engine, the state
machine and the database. What it does NOT prove: semantic quality. Accuracy
comes only from benchmarks/run_benchmark.py, which uses the real model.
"""

from __future__ import annotations

import hashlib
import os
import re
import socket
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.chdir(ROOT)

# matcher.py reads this at import time; a placeholder keeps it from raising.
PLACEHOLDER_KEY = "test-key-not-real-no-network"
os.environ["SIE_API_KEY"] = PLACEHOLDER_KEY
# Never read or write the real embedding cache during tests.
os.environ["VM_EMBED_CACHE"] = "0"

import sie_sdk  # noqa: E402

DIM = 256
_TOKEN = re.compile(r"[0-9a-z\u0b80-\u0bff]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall((text or "").lower())


def fake_encode(self, model, payload):  # noqa: ANN001
    fake_encode.calls += 1
    fake_encode.texts.append(str(payload.get("text", "")))
    vector = np.zeros(DIM, dtype=np.float32)
    for token in _tokens(str(payload.get("text", ""))):
        digest = hashlib.md5(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % DIM
        vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
    norm = float(np.linalg.norm(vector))
    if norm > 0:
        vector = vector / norm
    return {"dense": vector.tolist()}


fake_encode.calls = 0
fake_encode.texts = []

sie_sdk.SIEClient.encode = fake_encode
assert sie_sdk.SIEClient.encode is fake_encode, "fake SIE client failed to install"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def blocked(*args, **kwargs):  # noqa: ANN001, ARG001
        raise RuntimeError("network access is blocked during tests")

    monkeypatch.setattr(socket.socket, "connect", blocked, raising=True)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked, raising=True)
    yield


@pytest.fixture
def db(tmp_path):
    """A fresh seeded database for each test."""
    from data.seed import ensure_seeded
    from database.connection import connect, init_db

    conn = connect(tmp_path / "test.db")
    init_db(conn)
    business = ensure_seeded(conn)
    yield conn, business
    conn.close()
