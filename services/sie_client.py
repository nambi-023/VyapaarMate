"""Superlinked SIE embedding client with cache, retry, latency and fallback.

Behaviour:
  1. in-memory cache, then on-disk cache (`data/embeddings.json`) keyed by model+text;
  2. two attempts at the real API, then a deterministic hashed vector so the desk
     still works, clearly flagged `degraded=True` with the error kept.

The degraded path is never silent: the UI shows it and the benchmark records it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

from config import EMBEDDING_CACHE_PATH, SIE_BASE_URL, SIE_MODEL

# The key lives in .env (gitignored); loading it here keeps every entry point —
# app, tests, benchmark — working without each one repeating the call.
load_dotenv()

DIM = 256
_TOKEN = re.compile(r"[0-9a-z\u0b80-\u0bff]+")


@dataclass
class Embedding:
    vector: np.ndarray
    latency_ms: float
    degraded: bool
    cached: bool
    error: str | None = None


def hashed_vector(text: str, dim: int = DIM) -> np.ndarray:
    """Deterministic offline stand-in used only when the API is unavailable."""
    vector = np.zeros(dim, dtype=np.float32)
    for token in _TOKEN.findall((text or "").lower()):
        digest = hashlib.md5(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dim
        vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm else vector


def _key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}|{text}".encode("utf-8")).hexdigest()


class Embedder:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = SIE_MODEL,
        base_url: str = SIE_BASE_URL,
        cache_path: Path | str | None = EMBEDDING_CACHE_PATH,
        use_cache: bool | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.cache_path = Path(cache_path) if cache_path else None
        self.use_cache = (
            use_cache
            if use_cache is not None
            else os.environ.get("VM_EMBED_CACHE", "1") != "0"
        )
        self._client = None
        self._memory: dict[str, np.ndarray] = {}
        self._disk: dict[str, list[float]] | None = None
        self._disk_dirty = False
        self.last_latency_ms = 0.0
        self.last_error: str | None = None
        self.degraded = False
        self.calls = 0

    # ------------------------------------------------------------------ client
    @property
    def client(self):
        if self._client is None:
            from sie_sdk import SIEClient

            key = self.api_key or os.environ.get("SIE_API_KEY")
            if not key:
                raise RuntimeError(
                    "SIE_API_KEY is not set. Copy .env.example to .env and add your key."
                )
            self._client = SIEClient(api_key=key, base_url=self.base_url)
        return self._client

    # ------------------------------------------------------------------- cache
    def _load_disk(self) -> dict[str, list[float]]:
        if self._disk is not None:
            return self._disk
        self._disk = {}
        if self.use_cache and self.cache_path and self.cache_path.exists():
            try:
                payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
                if payload.get("model") == self.model:
                    self._disk = payload.get("vectors", {})
            except (json.JSONDecodeError, OSError):
                self._disk = {}
        return self._disk

    def _save_disk(self) -> None:
        if not self.use_cache or not self.cache_path or not self._disk_dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"model": self.model, "vectors": self._load_disk()}), encoding="utf-8"
        )
        tmp.replace(self.cache_path)
        self._disk_dirty = False

    # ------------------------------------------------------------------ encode
    def encode(self, text: str) -> Embedding:
        text = text or ""
        key = _key(self.model, text)

        if key in self._memory:
            return Embedding(self._memory[key], 0.0, False, True)

        disk = self._load_disk()
        if key in disk:
            vector = np.asarray(disk[key], dtype=np.float32)
            self._memory[key] = vector
            return Embedding(vector, 0.0, False, True)

        started = time.perf_counter()
        last_error: str | None = None

        for attempt in range(2):
            try:
                self.calls += 1
                result = self.client.encode(self.model, {"text": text})
                vector = np.asarray(result["dense"], dtype=np.float32)
                latency = (time.perf_counter() - started) * 1000
                self._memory[key] = vector
                if self.use_cache:
                    disk[key] = vector.tolist()
                    self._disk_dirty = True
                    self._save_disk()
                self.last_latency_ms = latency
                self.degraded = False
                self.last_error = None
                return Embedding(vector, latency, False, False)
            except Exception as exc:  # noqa: BLE001 - retried, then surfaced
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt == 0:
                    time.sleep(0.2)

        latency = (time.perf_counter() - started) * 1000
        self.degraded = True
        self.last_error = last_error
        self.last_latency_ms = latency
        vector = hashed_vector(text)
        self._memory[key] = vector
        return Embedding(vector, latency, True, False, last_error)


_default: Embedder | None = None


def default_embedder() -> Embedder:
    global _default
    if _default is None:
        _default = Embedder()
    return _default
