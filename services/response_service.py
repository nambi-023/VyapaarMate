"""Customer-facing replies in the customer's language.

Templates are hand-written for this project in English, Tamil and Hindi. They
state only what the engine actually decided — no promises about delivery, and no
claim that a message was sent, because VyapaarMate does not send messages.
"""

from __future__ import annotations

from services.language import ENGLISH, HINDI, TAMIL, reply_language

TEMPLATES = {
    TAMIL: {
        "AWAITING_HUMAN_APPROVAL": (
            "வணக்கம்! உங்கள் ஆர்டர் தயாராக உள்ளது: {items}. மொத்தம் ₹{total}. "
            "கடை உரிமையாளர் உறுதிப்படுத்திய பிறகு ஆர்டர் பதிவு செய்யப்படும்."
        ),
        "ON_HOLD": (
            "வணக்கம்! {reason} ஆர்டர் தற்போது நிலைநிறுத்தப்பட்டுள்ளது. "
            "உரிமையாளர் சரிபார்த்த பிறகு தகவல் தருகிறோம்."
        ),
        "CLARIFICATION_REQUIRED": (
            "வணக்கம்! {reason} தயவுசெய்து பொருளின் பெயர் மற்றும் பாக்கெட் அளவை "
            "(உதாரணம்: 1 கிலோ அல்லது 5 கிலோ) கூறுங்கள்."
        ),
        "CUSTOMER_CONFIRMATION_REQUIRED": (
            "வணக்கம்! நீங்கள் {product} கேட்டீர்களா? பாக்கெட் அளவை உறுதிப்படுத்துங்கள்."
        ),
        "COMPLETED": "நன்றி! உங்கள் ஆர்டர் உறுதிசெய்யப்பட்டது. மொத்தம் ₹{total}.",
        "REJECTED": "மன்னிக்கவும், இந்த ஆர்டரை எங்களால் ஏற்க முடியவில்லை. {reason}",
    },
    HINDI: {
        "AWAITING_HUMAN_APPROVAL": (
            "नमस्ते! आपका ऑर्डर तैयार है: {items}. कुल ₹{total}. "
            "दुकान मालिक की मंज़ूरी के बाद ऑर्डर दर्ज होगा।"
        ),
        "ON_HOLD": (
            "नमस्ते! {reason} ऑर्डर अभी रोका गया है। मालिक जाँच के बाद जानकारी देंगे।"
        ),
        "CLARIFICATION_REQUIRED": (
            "नमस्ते! {reason} कृपया उत्पाद का नाम और पैक साइज़ बताइए (जैसे 1 किलो या 5 किलो)।"
        ),
        "CUSTOMER_CONFIRMATION_REQUIRED": (
            "नमस्ते! क्या आप {product} चाहते थे? पैक साइज़ की पुष्टि करें।"
        ),
        "COMPLETED": "धन्यवाद! आपका ऑर्डर पक्का हुआ। कुल ₹{total}.",
        "REJECTED": "क्षमा करें, यह ऑर्डर स्वीकार नहीं किया जा सका। {reason}",
    },
    ENGLISH: {
        "AWAITING_HUMAN_APPROVAL": (
            "Hello! Your order is ready: {items}. Total ₹{total}. "
            "It will be saved once the shop owner approves it."
        ),
        "ON_HOLD": (
            "Hello! {reason} The order is on hold until the owner checks it."
        ),
        "CLARIFICATION_REQUIRED": (
            "Hello! {reason} Please share the product name and pack size "
            "(for example 1 kg or 5 kg)."
        ),
        "CUSTOMER_CONFIRMATION_REQUIRED": (
            "Hello! Did you mean {product}? Please confirm the pack size."
        ),
        "COMPLETED": "Thank you! Your order is confirmed. Total ₹{total}.",
        "REJECTED": "Sorry, this order could not be accepted. {reason}",
    },
}


def _items_text(lines: list[dict]) -> str:
    parts = []
    for line in lines:
        if not line.get("product"):
            continue
        parts.append(f"{line['product']} × {line.get('quantity', 1)}")
    return ", ".join(parts) if parts else "—"


def customer_reply(language: str, status: str, prepared: dict) -> str:
    lang = reply_language(language)
    template = TEMPLATES[lang].get(status) or TEMPLATES[lang]["CLARIFICATION_REQUIRED"]

    defaults = {
        TAMIL: "சரிபார்க்க வேண்டியுள்ளது",
        HINDI: "नीचे दी गई बात जाँचनी है",
        ENGLISH: "One detail needs checking.",
    }
    reason = prepared.get("hold_reason") or defaults[lang]

    return template.format(
        items=_items_text(prepared.get("items", [])),
        total=prepared.get("total_rupees", "—"),
        product=prepared.get("proposed_product") or "—",
        reason=reason,
    )
