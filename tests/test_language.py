"""Language detection and customer replies. Deterministic, offline."""

from __future__ import annotations

from services.language import detect_language, language_label, reply_language
from services.response_service import customer_reply

PREPARED = {
    "items": [
        {"product": "Parle-G Biscuits 250g", "quantity": 3},
        {"product": "Sunflower Cooking Oil 1L", "quantity": 1},
    ],
    "total_rupees": 220,
    "proposed_product": "Aashirvaad Wheat Flour 5kg",
    "hold_reason": None,
}


def test_tamil_script_is_detected():
    assert detect_language("ரெண்டு கிலோ ஆஷிர்வாத் மாவு") == "ta"


def test_tanglish_is_detected():
    assert detect_language("rendu kilo aashirvaad maavu anuppunga") == "ta-en"


def test_hindi_roman_is_detected():
    assert detect_language("do kilo cheeni chahiye") == "hi-en"


def test_plain_english_is_detected():
    assert detect_language("two packets of parle-g please") == "en"


def test_labels_are_human_readable():
    assert language_label("ta-en") == "Tanglish"
    assert reply_language("ta-en") == "ta"
    assert reply_language("hi-en") == "hi"


def test_tamil_reply_uses_tamil_script_and_real_total():
    reply = customer_reply("ta", "AWAITING_HUMAN_APPROVAL", PREPARED)

    assert "₹220" in reply
    assert any("\u0b80" <= char <= "\u0bff" for char in reply)


def test_hindi_reply_uses_devanagari():
    reply = customer_reply("hi", "AWAITING_HUMAN_APPROVAL", PREPARED)

    assert "₹220" in reply
    assert any("\u0900" <= char <= "\u097f" for char in reply)


def test_english_reply_is_english():
    reply = customer_reply("en", "AWAITING_HUMAN_APPROVAL", PREPARED)

    assert "₹220" in reply
    assert "Parle-G Biscuits 250g" in reply


def test_clarification_reply_asks_for_pack_size():
    reply = customer_reply("en", "CLARIFICATION_REQUIRED", PREPARED)

    assert "pack size" in reply.lower()


def test_hold_reason_is_passed_through():
    prepared = dict(PREPARED, hold_reason="Only 8 units of Surf Excel are in stock.")
    reply = customer_reply("en", "ON_HOLD", prepared)

    assert "Only 8 units" in reply
