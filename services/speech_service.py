"""Speech-to-text interface.

VyapaarMate does not bundle a speech model and does not call a paid STT API.
This module reports honestly whether a local engine is present and refuses to
invent a transcript otherwise.

To enable it later, install a local engine (for example `whisper` on PATH or a
local model server) and implement `transcribe`. Until then the UI shows the
reason and offers paste-transcript, which is a real, working path.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass


class NotConfigured(RuntimeError):
    """Raised when no speech engine is available. Never silently ignored."""


@dataclass
class ProviderStatus:
    available: bool
    engine: str | None
    reason: str


def status() -> ProviderStatus:
    engine = shutil.which("whisper") or shutil.which("faster-whisper")
    if engine:
        return ProviderStatus(True, engine, "Local speech engine detected.")
    return ProviderStatus(
        False,
        None,
        "No local speech engine on PATH and no paid STT configured. "
        "Paste the transcript instead.",
    )


def transcribe(audio_bytes: bytes, language: str | None = None) -> str:  # noqa: ARG001
    state = status()
    if not state.available:
        raise NotConfigured(state.reason)
    raise NotConfigured(
        f"Local engine found at {state.engine}, but the transcription adapter is not "
        "implemented in this build."
    )
