"""What this build can and cannot do, reported without decoration.

The API and the desk read the same adapters, so a missing speech or OCR engine is
named here instead of being hidden behind a button.
"""

from __future__ import annotations

import config
from services.ocr_service import status as ocr_status
from services.speech_service import status as speech_status


def describe() -> dict:
    speech = speech_status()
    ocr = ocr_status()
    return {
        "sie_model": config.SIE_MODEL,
        "api_version": config.API_VERSION,
        # Writes exist since M3. This field used to say True while reads were the
        # only routes; it now reports the truth.
        "read_only": False,
        "speech": {
            "available": bool(speech.available),
            "engine": speech.engine,
            "reason": speech.reason,
        },
        "ocr": {
            "available": bool(ocr.available),
            "engine": ocr.engine,
            "reason": ocr.reason,
        },
    }
