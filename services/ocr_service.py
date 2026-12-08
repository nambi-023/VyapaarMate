"""Image/OCR interface.

Same rule as speech: no bundled OCR, no paid API. If `tesseract` is installed
locally the status says so; extraction itself is not implemented in this build,
and the UI never fabricates a scanned order.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass


class NotConfigured(RuntimeError):
    """Raised when no OCR engine is available. Never silently ignored."""


@dataclass
class ProviderStatus:
    available: bool
    engine: str | None
    reason: str


def status() -> ProviderStatus:
    engine = shutil.which("tesseract")
    if engine:
        return ProviderStatus(
            True,
            engine,
            "Local tesseract binary detected; the image adapter is not implemented "
            "in this build, so paste the written list instead.",
        )
    return ProviderStatus(
        False,
        None,
        "No OCR engine installed and no paid OCR configured. Paste the written list instead.",
    )


def extract_text(image_bytes: bytes, language: str | None = None) -> str:  # noqa: ARG001
    state = status()
    if not state.available:
        raise NotConfigured(state.reason)
    raise NotConfigured(
        "A local tesseract binary is present, but the image-to-order adapter is not "
        "implemented in this build."
    )
