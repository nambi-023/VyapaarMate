"""VyapaarMate — order desk dashboard.

UI layer only. The Superlinked SIE matcher (matcher.match_product) and the order
state machine (order_engine.process_order) stay authoritative: every number,
status and confidence shown here comes from those two functions or from
products.json. Nothing is seeded, simulated or invented.
"""

from __future__ import annotations

import html as html_lib
import json
from datetime import datetime
from pathlib import Path

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
CATALOGUE = json.loads((BASE_DIR / "products.json").read_text(encoding="utf-8"))

# Thresholds live in matcher.match_product(); mirrored here for the trace text only.
MATCH_THRESHOLD = 0.70
CONFIRM_THRESHOLD = 0.50

PAGES = ["Dashboard", "New order", "Product catalogue", "Order history"]

EXAMPLES = [
    "aashirvaad atta 5 kilo",
    "tata salt 1 kilo",
    "surf excel 1 kilo",
]

try:
    from matcher import MODEL as SIE_MODEL
    from matcher import match_product
    from order_engine import process_order

    ENGINE_ERROR = None
except Exception as exc:  # noqa: BLE001 - surface the real reason in the UI
    SIE_MODEL = None
    match_product = None
    process_order = None
    ENGINE_ERROR = f"{type(exc).__name__}: {exc}"


st.set_page_config(
    page_title="VyapaarMate — Order desk",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="auto",
)


# --------------------------------------------------------------------------- text helpers


def inr(value) -> str:
    """Indian digit grouping with a rupee sign, or an em dash when absent."""
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return "—"
    digits = str(abs(number))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups) + "," + tail
    return ("-₹" if number < 0 else "₹") + digits


def esc(value) -> str:
    return html_lib.escape("" if value is None else str(value))


STATUS = {
    "PENDING": ("Pending", "grey"),
    "REJECTED": ("Rejected", "red"),
    "CLARIFICATION_REQUIRED": ("Needs clarification", "grey"),
    "CUSTOMER_CONFIRMATION_REQUIRED": ("Customer confirmation", "blue"),
    "ON_HOLD": ("Insufficient stock", "red"),
    "AWAITING_HUMAN_APPROVAL": ("Awaiting approval", "amber"),
}

DECISION_TRACE_VALUE = {
    "MATCH": ("match", ""),
    "CONFIRM": ("confirm", "warn"),
    "CLARIFY": ("clarify", "off"),
}

BADGE_TONE = {"green": "green", "amber": "amber", "red": "red", "grey": "grey", "blue": "blue"}


def status_badge(status: str | None, operator: str | None = None) -> tuple[str, str]:
    if operator == "approved":
        return ("Approved", "green")
    if operator == "rejected":
        return ("Rejected", "red")
    return STATUS.get(status or "", (str(status or "").replace("_", " ").title() or "—", "grey"))


def named_status_badge(status: str | None, operator: str | None = None) -> tuple[str, str]:
    if not status:
        return ("No order", "grey")
    if operator == "approved":
        return ("Approved by operator", "green")
    if operator == "rejected":
        return ("Rejected by operator", "red")
    return STATUS.get(status or "", (str(status or "").title(), "grey"))


# --------------------------------------------------------------------------- state


def init_state() -> None:
    st.session_state.setdefault("result", None)
    st.session_state.setdefault("approval", None)
    st.session_state.setdefault("engine_error", None)
    st.session_state.setdefault("form_error", None)
    st.session_state.setdefault("log", [])
    # The order form is rebuilt from a new key whenever a chip prefills it or the
    # desk is reset, so the widgets inside the form pick up the new value.
    st.session_state.setdefault("form_gen", 0)
    st.session_state.setdefault("draft_message", "")


def record_engine_run(text: str, quantity: int, order: dict, decision: str, confidence) -> None:
    """One row of real session history per process_order() call."""
    st.session_state["log"].insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M"),
            "request": text,
            "quantity": quantity,
            "product": order.get("product"),
            "total": order.get("total"),
            "status": order.get("status"),
            "decision": decision,
            "confidence": confidence,
            "operator": None,
        },
    )


def evaluate(text: str, quantity: int) -> None:
    """Run the real matcher and the real order engine; store what they return."""
    st.session_state["engine_error"] = None
    try:
        decision, ranked = match_product(text)
        order = process_order(text, quantity)
    except Exception as exc:  # noqa: BLE001
        st.session_state["engine_error"] = f"{type(exc).__name__}: {exc}"
        return

    confidence = ranked[0]["confidence"] if ranked else None
    st.session_state["result"] = {
        "order": order,
        "decision": decision,
        "confidence": confidence,
        "top": ranked[:3],
    }
    st.session_state["approval"] = None
    record_engine_run(text, quantity, order, decision, confidence)


def _mark_operator(action: str) -> None:
    log = st.session_state.get("log") or []
    if log and log[0].get("operator") is None:
        log[0]["operator"] = action
    st.session_state["approval"] = action


def cb_reset() -> None:
    for key in ("result", "approval", "engine_error", "form_error", "draft_message"):
        st.session_state.pop(key, None)
    st.session_state["form_gen"] = int(st.session_state.get("form_gen", 0)) + 1


def cb_example(text: str) -> None:
    st.session_state["draft_message"] = text
    st.session_state["form_gen"] = int(st.session_state.get("form_gen", 0)) + 1


def cb_approve() -> None:
    _mark_operator("approved")


def cb_reject() -> None:
    _mark_operator("rejected")


def cb_confirm_match() -> None:
    """The customer said yes: re-run the engine with the exact product name."""
    result = st.session_state.get("result") or {}
    top = result.get("top") or []
    order = result.get("order") or {}
    if top:
        evaluate(top[0]["name"], int(order.get("quantity", 1)))


def cb_use_stock() -> None:
    """Customer accepts the available quantity: re-run the engine at stock level."""
    result = st.session_state.get("result") or {}
    top = result.get("top") or []
    order = result.get("order") or {}
    if not top:
        return
    stock = int(top[0].get("stock", 1))
    evaluate(top[0]["name"], max(1, min(int(order.get("quantity", 1)), stock)))


# --------------------------------------------------------------------------- derived data


def total_stock() -> int:
    return sum(int(p.get("stock", 0)) for p in CATALOGUE)


def orders_processed() -> int:
    return len(st.session_state.get("log") or [])


def pending_approvals() -> int:
    return sum(
        1
        for record in (st.session_state.get("log") or [])
        if record.get("status") == "AWAITING_HUMAN_APPROVAL" and not record.get("operator")
    )


def filtered_catalogue(query: str) -> list[dict]:
    needle = (query or "").strip().lower()
    if not needle:
        return CATALOGUE
    return [
        p
        for p in CATALOGUE
        if needle in p["name"].lower() or needle in p["id"].lower()
    ]


# --------------------------------------------------------------------------- chrome


CSS = """
<style>
:root{
  --vm-green:#0B6B4F; --vm-green-d:#084F3A; --vm-green-t:#EAF3EE;
  --vm-paper:#FAF8F4; --vm-card:#FFFFFF;
  --vm-ink:#14181A; --vm-body:#3B3B36; --vm-muted:#6E6C64;
  --vm-line:#E8E3D9; --vm-line-soft:#F1EDE4;
  --vm-marigold:#C8791E; --vm-danger:#B3261E; --vm-blue:#1D5F8A;
  --vm-shadow:0 1px 2px rgba(16,24,40,.04), 0 18px 40px -32px rgba(16,24,40,.35);
}
.stApp, [data-testid="stAppViewContainer"]{color:var(--vm-ink);}
.stApp{background:var(--vm-paper);}
[data-testid="stHeader"]{background:transparent;}
[data-testid="stToolbar"]{display:none;}
#MainMenu, footer{visibility:hidden;}
.block-container{padding-top:1.6rem;padding-bottom:2.4rem;max-width:1400px;}

/* ---------------------------------------------------------------- sidebar */
[data-testid="stSidebar"]{background:var(--vm-card);border-right:1px solid var(--vm-line);}
[data-testid="stSidebarContent"]{scrollbar-width:none;}
[data-testid="stSidebarContent"]::-webkit-scrollbar{width:0;height:0;}
[data-testid="stSidebar"] > div{padding-top:0;}
[data-testid="stSidebarUserContent"]{padding:18px 14px 14px;}
[data-testid="stSidebarUserContent"] > div{display:flex;flex-direction:column;
  min-height:calc(100vh - 92px);}

.vm-side-brand{display:flex;align-items:center;gap:11px;padding:2px 4px 16px;}
.vm-mark{width:38px;height:38px;border-radius:11px;background:var(--vm-green);color:#fff;
  display:flex;align-items:center;justify-content:center;font-size:18px;font-weight:600;line-height:1;
  box-shadow:0 4px 10px -4px rgba(11,107,79,.55);}
.vm-word{font-size:16.5px;font-weight:650;letter-spacing:-.015em;line-height:1.2;}
.vm-word-sub{font-size:11.5px;color:var(--vm-muted);margin-top:2px;letter-spacing:.01em;}
.vm-nav-label{font-size:10px;font-weight:650;letter-spacing:.11em;text-transform:uppercase;
  color:#9A978E;padding:0 6px 6px;}

[data-testid="stSidebar"] [role="radiogroup"]{gap:2px;}
[data-testid="stSidebar"] [role="radiogroup"] label{width:100%;padding:9px 11px;margin:0;
  border-radius:10px;transition:background .15s ease,color .15s ease;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:#F5F7F5;}
[data-testid="stSidebar"] [role="radiogroup"] label > div > div:first-child{display:none;}
[data-testid="stSidebar"] [role="radiogroup"] label > div{width:100%;}
[data-testid="stSidebar"] [role="radiogroup"] label p{font-size:13px;font-weight:500;color:#5C5A53;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:var(--vm-green-t);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p{color:#0A5138;font-weight:600;}

[data-testid="stSidebarUserContent"] > div > div[data-testid="stVerticalBlock"]{
  display:flex;flex-direction:column;min-height:calc(100vh - 156px);}
div[data-testid="stLayoutWrapper"]:has(> .st-key-side_status){margin-top:auto;}
.st-key-side_status{padding-top:16px;}
.vm-ss{border:1px solid var(--vm-line);border-radius:12px;padding:11px 12px;background:#FCFBF8;}
.vm-ss-top{display:flex;align-items:center;gap:7px;font-size:12px;font-weight:600;color:#0A5138;}
.vm-ss-top.off{color:#7A4E0F;}
.vm-ss-meta{font-size:10.8px;color:var(--vm-muted);margin-top:4px;line-height:1.45;}
.vm-dot{width:7px;height:7px;border-radius:50%;background:var(--vm-green);
  box-shadow:0 0 0 3px rgba(11,107,79,.14);flex:none;}
.vm-ss-top.off .vm-dot{background:var(--vm-marigold);box-shadow:0 0 0 3px rgba(200,121,30,.16);}
.vm-side-foot{font-size:10.5px;color:#9A978E;padding:10px 6px 0;line-height:1.5;}

/* ---------------------------------------------------------------- header */
.vm-hello{padding:2px 0 18px;}
.vm-crumb{font-size:11px;font-weight:650;letter-spacing:.1em;text-transform:uppercase;color:#9A978E;}
[data-testid="stMarkdownContainer"] h1.vm-h1{font-size:30px;font-weight:650;letter-spacing:-.03em;
  margin:8px 0 0;line-height:1.15;color:var(--vm-ink);padding:0;}
.vm-lede{font-size:13.5px;color:var(--vm-muted);margin:7px 0 0;max-width:640px;line-height:1.55;}

/* ---------------------------------------------------------------- cards */
.st-key-card_order, .st-key-card_review, .st-key-card_catalogue,
.st-key-card_activity, .st-key-card_insight{
  background:var(--vm-card);border:1px solid var(--vm-line);border-radius:16px;
  padding:17px 18px 15px;box-shadow:var(--vm-shadow);
}

.vm-chead{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:6px;}
.vm-eyebrow{font-size:10.5px;font-weight:650;letter-spacing:.1em;text-transform:uppercase;color:#9A978E;}
.vm-ptitle{font-size:15.5px;font-weight:650;letter-spacing:-.01em;margin:5px 0 0;color:var(--vm-ink);}
.vm-pnote{font-size:12px;color:var(--vm-muted);margin:4px 0 12px;line-height:1.5;}
.vm-hint{font-size:10px;font-weight:650;letter-spacing:.09em;text-transform:uppercase;color:#9A978E;margin:2px 0 6px;}
.vm-section{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin:26px 0 12px;}
.vm-section-t{font-size:14px;font-weight:650;letter-spacing:-.01em;}
.vm-section-s{font-size:12px;color:var(--vm-muted);}

/* ---------------------------------------------------------------- badges */
.vm-pill{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:600;
  padding:4px 9px;border-radius:999px;border:1px solid transparent;white-space:nowrap;}
.vm-pill.green{background:#EAF3EE;color:#0A5138;border-color:#CFE4D8;}
.vm-pill.amber{background:#FBF1E0;color:#7A4E0F;border-color:#EFDCBB;}
.vm-pill.red{background:#FBEDEA;color:#8A2A1C;border-color:#EED6D1;}
.vm-pill.grey{background:#F2F0EA;color:#5C5A53;border-color:#E4DED4;}
.vm-pill.blue{background:#EAF1F7;color:#17527A;border-color:#D2E1EC;}

/* ---------------------------------------------------------------- KPI */
.vm-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;}
.vm-kpi{background:var(--vm-card);border:1px solid var(--vm-line);border-radius:16px;
  padding:15px 16px 14px;box-shadow:var(--vm-shadow);}
.vm-kpi-head{display:flex;align-items:center;gap:9px;}
.vm-kpi-ico{width:28px;height:28px;border-radius:9px;display:flex;align-items:center;
  justify-content:center;flex:none;}
.vm-kpi-ico.em{background:#EAF3EE;color:#0B6B4F;}
.vm-kpi-ico.teal{background:#E6F1F1;color:#116B6B;}
.vm-kpi-ico.amber{background:#FBF1E0;color:#A2621A;}
.vm-kpi-ico.rose{background:#FBEDEA;color:#A83A2C;}
.vm-kpi-l{font-size:11.5px;font-weight:600;color:#6E6C64;letter-spacing:.005em;}
.vm-kpi-v{font-size:26px;font-weight:650;letter-spacing:-.03em;margin-top:8px;
  font-variant-numeric:tabular-nums;line-height:1;}
.vm-kpi-n{font-size:11px;color:#9A978E;margin-top:6px;}

/* ---------------------------------------------------------------- stats + confidence */
.vm-stats{display:grid;grid-template-columns:1.6fr .65fr .95fr;border:1px solid var(--vm-line);
  border-radius:12px;overflow:hidden;margin:10px 0 0;background:var(--vm-line);gap:1px;}
.vm-stat{background:#fff;padding:11px 12px;}
.vm-stat .l{font-size:9.8px;font-weight:650;letter-spacing:.08em;text-transform:uppercase;color:#9A978E;}
.vm-stat .v{font-size:16px;font-weight:650;margin-top:4px;font-variant-numeric:tabular-nums;
  letter-spacing:-.015em;color:var(--vm-ink);}
.vm-stat .v.name{font-size:13.5px;line-height:1.35;}
.vm-stat .v.dim{color:#A8A59C;font-weight:500;}

.vm-conf{display:flex;align-items:center;gap:14px;margin:14px 0 2px;
  border:1px solid var(--vm-line);border-radius:12px;padding:11px 13px;background:#FCFBF8;}
.vm-conf-ring{flex:none;line-height:0;}
.vm-conf-body{min-width:0;}
.vm-conf-t{font-size:11.5px;font-weight:600;color:#4A4841;}
.vm-conf-d{display:flex;align-items:center;gap:8px;margin-top:5px;}
.vm-conf-m{font-size:11px;color:var(--vm-muted);margin-top:6px;line-height:1.45;}

/* ---------------------------------------------------------------- notes */
.vm-note{font-size:12.5px;line-height:1.55;padding:10px 12px;border-radius:11px;
  border:1px solid var(--vm-line);background:#FBFAF6;color:#3A3A35;margin:10px 0 2px;}
.vm-note b{font-weight:600;color:var(--vm-ink);}
.vm-note.ok{background:#F1F7F3;border-color:#D5E6DB;color:#0A5138;}
.vm-note.warn{background:#FCF6EC;border-color:#EFE0C6;color:#7A4E0F;}
.vm-note.bad{background:#FCF1EF;border-color:#EED6D1;color:#8A2A1C;}
.vm-note.small{font-size:11.8px;}

/* ---------------------------------------------------------------- empty state */
.vm-empty{border:1px dashed #DCD6C9;border-radius:13px;padding:52px 20px;text-align:center;
  background:#FDFCF9;min-height:218px;display:flex;flex-direction:column;justify-content:center;}
.vm-empty .t{font-size:13.5px;font-weight:600;color:#3A3A35;margin-bottom:5px;}
.vm-empty .d{font-size:12px;color:#8A8880;line-height:1.6;max-width:320px;margin:0 auto;}
.vm-empty.sm{min-height:130px;padding:26px 18px;}

/* ---------------------------------------------------------------- tables */
.vm-table{width:100%;border-collapse:collapse;margin-top:4px;}
.vm-table th{font-size:9.6px;font-weight:650;letter-spacing:.09em;text-transform:uppercase;
  color:#9A978E;text-align:left;padding:0 6px 8px;border-bottom:1px solid var(--vm-line);}
.vm-table td{font-size:12px;padding:8px 6px;border-bottom:1px solid var(--vm-line-soft);color:#2E2E2A;
  vertical-align:middle;}
.vm-table tr:last-child td{border-bottom:0;}
.vm-table tbody tr:hover td{background:#FBF9F5;}
.vm-table .sku{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:10px;color:#8A8880;}
.vm-table .r{text-align:right;font-variant-numeric:tabular-nums;}
.vm-table .price{font-weight:600;}
.vm-table .muted{color:#8A8880;}
.vm-table .mono{font-variant-numeric:tabular-nums;font-weight:600;}

/* ---------------------------------------------------------------- activity list */
.vm-act{display:flex;flex-direction:column;}
.vm-act-row{display:grid;grid-template-columns:1fr auto;gap:10px;align-items:center;
  padding:9px 0;border-top:1px solid var(--vm-line-soft);}
.vm-act-row:first-child{border-top:0;}
.vm-act-q{font-size:12.5px;font-weight:600;color:var(--vm-ink);line-height:1.35;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.vm-act-m{font-size:11px;color:var(--vm-muted);margin-top:2px;}
.vm-act-r{display:flex;align-items:center;gap:8px;justify-content:flex-end;}
.vm-act-amt{font-size:12px;font-weight:600;font-variant-numeric:tabular-nums;color:var(--vm-ink);}

/* ---------------------------------------------------------------- trace */
.vm-trace{border:1px solid var(--vm-line);border-radius:12px;overflow:hidden;margin-top:2px;}
.vm-tr{display:grid;grid-template-columns:20px 1fr auto;gap:10px;align-items:start;
  padding:9px 12px;border-top:1px solid var(--vm-line-soft);background:#fff;}
.vm-tr:first-child{border-top:0;}
.vm-tr .n{width:18px;height:18px;border-radius:50%;background:var(--vm-green-t);color:var(--vm-green);
  font-size:9.5px;font-weight:700;display:flex;align-items:center;justify-content:center;margin-top:1px;}
.vm-tr .l{font-size:12px;font-weight:600;color:var(--vm-ink);}
.vm-tr .d{font-size:11.3px;color:var(--vm-muted);margin-top:2px;line-height:1.5;}
.vm-tr .v{font-size:10px;font-weight:650;color:#0A5138;background:#EAF3EE;border-radius:6px;
  padding:3px 7px;white-space:nowrap;}
.vm-tr .v.warn{color:#7A4E0F;background:#FBF1E0;}
.vm-tr .v.off{color:#5C5A53;background:#F2F0EA;}

/* ---------------------------------------------------------------- widgets */
button[data-testid="stBaseButton-primary"]{border-radius:10px;font-weight:600;
  box-shadow:0 6px 16px -10px rgba(11,107,79,.9);}
button[data-testid="stBaseButton-primary"] p{font-weight:600;}
button[data-testid="stBaseButton-secondary"]{border-radius:10px;font-weight:500;}
button[data-testid="stBaseButton-tertiary"]{background:#F4F8F5;border:1px solid #DDE8E0;
  border-radius:9px;justify-content:flex-start;padding:0 10px;}
button[data-testid="stBaseButton-tertiary"] p{font-size:11.5px;font-weight:500;color:var(--vm-green-d);}
button[data-testid="stBaseButton-tertiary"]:hover{background:#EAF3EE;border-color:#CFE4D8;}

[data-testid="stWidgetLabel"] p{font-size:12px;font-weight:500;color:#4A4841;}
textarea{font-size:13px !important;}
[data-testid="stTextInput"] input{border-radius:10px;font-size:13px;}
[data-testid="stTextInput"] > div{border-radius:12px;}
[data-baseweb="input"], [data-baseweb="textarea"]{border-radius:10px !important;}
[data-testid="stExpander"] details{border-radius:11px;border-color:var(--vm-line) !important;background:#fff;}
[data-testid="stCode"] pre, [data-testid="stCode"] code{white-space:pre-wrap !important;word-break:break-word;}
[data-testid="stCode"] pre{font-size:11.5px;line-height:1.55;max-height:360px;overflow:auto;}
[data-testid="stExpander"] summary{font-size:12px;font-weight:600;color:#3A3A35;}
[data-testid="stExpander"] summary:hover{color:var(--vm-green-d);}

/* ---------------------------------------------------------------- footer */
.vm-foot{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;font-size:11px;
  color:#9A978E;border-top:1px solid var(--vm-line);padding-top:14px;margin-top:28px;}

/* ---------------------------------------------------------------- responsive */
@media (max-width:1180px){
  .vm-kpis{grid-template-columns:repeat(2,1fr);}
}
@media (max-width:760px){
  .vm-kpis{grid-template-columns:1fr;}
  .vm-h1{font-size:23px;}
  .vm-stats{grid-template-columns:1fr 1fr;}
  .vm-stats > div:first-child{grid-column:1 / -1;}
  .vm-conf{flex-wrap:wrap;}
  .vm-table td, .vm-table th{padding-left:4px;padding-right:4px;}
  .vm-table .hide-sm{display:none;}
}
</style>
"""


ICON_BOX = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M21 8.5 12 3.5 3 8.5v7L12 20.5l9-5z"/><path d="M3 8.5 12 13.5l9-5"/>'
    '<path d="M12 13.5v7"/></svg>'
)
ICON_STACK = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h10"/></svg>'
)
ICON_ORDER = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M6 3h12v18H6z"/><path d="M9 8h6"/><path d="M9 12h6"/><path d="M9 16h3"/></svg>'
)
ICON_CLOCK = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 1.8"/></svg>'
)


def kpi_card(icon: str, tint: str, label: str, value: str, note: str) -> str:
    return (
        f'<div class="vm-kpi"><div class="vm-kpi-head">'
        f'<span class="vm-kpi-ico {tint}">{icon}</span>'
        f'<span class="vm-kpi-l">{esc(label)}</span></div>'
        f'<div class="vm-kpi-v">{esc(value)}</div>'
        f'<div class="vm-kpi-n">{esc(note)}</div></div>'
    )


def kpi_html() -> str:
    cards = "".join(
        [
            kpi_card(
                ICON_BOX,
                "em",
                "Catalogue products",
                str(len(CATALOGUE)),
                "SKUs loaded from products.json",
            ),
            kpi_card(ICON_STACK, "teal", "Units in stock", str(total_stock()), "sum of SKU stock"),
            kpi_card(
                ICON_ORDER,
                "amber",
                "Orders processed",
                str(orders_processed()),
                "engine runs this session",
            ),
            kpi_card(
                ICON_CLOCK,
                "rose",
                "Pending approvals",
                str(pending_approvals()),
                "waiting for your decision",
            ),
        ]
    )
    return f'<div class="vm-kpis">{cards}</div>'


def render_kpis() -> None:
    st.markdown(kpi_html(), unsafe_allow_html=True)


def donut(value: float, tone: str) -> str:
    radius = 24.0
    circumference = 2 * 3.141592653589793 * radius
    pct = max(0.0, min(1.0, float(value)))
    colour = {"green": "#0B6B4F", "amber": "#C8791E", "grey": "#B9B5AA"}.get(tone, "#B9B5AA")
    dash = circumference * pct
    return (
        '<svg width="60" height="60" viewBox="0 0 60 60">'
        f'<circle cx="30" cy="30" r="{radius}" fill="none" stroke="#EFEBE3" stroke-width="6"/>'
        f'<circle cx="30" cy="30" r="{radius}" fill="none" stroke="{colour}" stroke-width="6" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.2f} {circumference - dash:.2f}" '
        'transform="rotate(-90 30 30)"/>'
        f'<text x="30" y="34.5" text-anchor="middle" font-size="13" font-weight="650" '
        f'fill="#14181A">{pct * 100:.0f}%</text></svg>'
    )


# --------------------------------------------------------------------------- sidebar


def render_sidebar() -> str:
    with st.sidebar:
        st.markdown(
            """
<div class="vm-side-brand">
  <div class="vm-mark">व</div>
  <div>
    <div class="vm-word">VyapaarMate</div>
    <div class="vm-word-sub">Order desk · kirana &amp; FMCG</div>
  </div>
</div>
<div class="vm-nav-label">Workspace</div>
""",
            unsafe_allow_html=True,
        )

        page = st.radio("Navigation", PAGES, label_visibility="collapsed", key="nav")

        with st.container(key="side_status"):
            if ENGINE_ERROR:
                dot_state = "off"
                title = "SIE unavailable"
                meta = "Matcher failed to start — orders are blocked."
            else:
                dot_state = ""
                title = "SIE connected"
                meta = f"{SIE_MODEL} · {len(CATALOGUE)} SKUs embedded"
            st.markdown(
                f"""
<div class="vm-ss">
  <div class="vm-ss-top {dot_state}"><span class="vm-dot"></span>{esc(title)}</div>
  <div class="vm-ss-meta">{esc(meta)}</div>
</div>
<div class="vm-side-foot">Session data only.<br>No invoice, ERP or messaging
system is connected.</div>
""",
                unsafe_allow_html=True,
            )
    return page


def render_header(crumb: str, title: str, lede: str, search: bool = False) -> None:
    left, right = st.columns([2.5, 1], gap="large", vertical_alignment="top")
    with left:
        st.markdown(
            f"""
<div class="vm-hello">
  <div class="vm-crumb">{esc(crumb)}</div>
  <h1 class="vm-h1">{esc(title)}</h1>
  <p class="vm-lede">{esc(lede)}</p>
</div>
""",
            unsafe_allow_html=True,
        )
    with right:
        if search:
            st.text_input(
                "Search catalogue",
                key="catalogue_query",
                placeholder="Search SKU or product…",
                label_visibility="collapsed",
                help="Filters the catalogue table on this page.",
            )


# --------------------------------------------------------------------------- panels


def render_catalogue_table(rows: list[dict]) -> None:
    if not rows:
        st.markdown(
            '<div class="vm-empty sm"><div class="t">No SKU matches that search</div>'
            '<div class="d">Try a brand name, a product word or a SKU code.</div></div>',
            unsafe_allow_html=True,
        )
        return

    body = "".join(
        f"<tr><td class='sku'>{esc(p['id'])}</td>"
        f"<td>{esc(p['name'])}</td>"
        f"<td class='r price'>{inr(p['price'])}</td>"
        f"<td class='r muted'>{p['stock']}</td></tr>"
        for p in rows
    )
    st.markdown(
        f"""
<table class="vm-table">
  <thead><tr><th>SKU</th><th>Product</th><th class="r">Price</th><th class="r">Stock</th></tr></thead>
  <tbody>{body}</tbody>
</table>
""",
        unsafe_allow_html=True,
    )


def render_activity(records: list[dict], limit: int = 5) -> None:
    if not records:
        st.markdown(
            '<div class="vm-empty sm"><div class="t">No orders yet</div>'
            '<div class="d">Process a customer message and it appears here with the real '
            "engine result.</div></div>",
            unsafe_allow_html=True,
        )
        return

    rows = []
    for record in records[:limit]:
        label, tone = status_badge(record.get("status"), record.get("operator"))
        product = record.get("product") or "Not identified"
        amount = inr(record["total"]) if record.get("total") is not None else "—"
        quantity = record.get("quantity")
        unit_word = "unit" if str(quantity) == "1" else "units"
        rows.append(
            f'<div class="vm-act-row"><div>'
            f'<div class="vm-act-q">{esc(product)}</div>'
            f'<div class="vm-act-m">{esc(record.get("time"))} · {esc(quantity)} {unit_word} · '
            f'{esc(record.get("request"))}</div></div>'
            f'<div class="vm-act-r"><span class="vm-act-amt">{esc(amount)}</span>'
            f'<span class="vm-pill {tone}">{esc(label)}</span></div></div>'
        )
    st.markdown(f'<div class="vm-act">{"".join(rows)}</div>', unsafe_allow_html=True)


def render_history(records: list[dict]) -> None:
    if not records:
        st.markdown(
            '<div class="vm-empty"><div class="t">Nothing in this session yet</div>'
            '<div class="d">Order history is built from the orders you process here. Reloading '
            "the page or restarting the app clears it.</div></div>",
            unsafe_allow_html=True,
        )
        return

    body = ""
    for record in records:
        label, tone = status_badge(record.get("status"), record.get("operator"))
        product = record.get("product") or "Not identified"
        amount = inr(record["total"]) if record.get("total") is not None else "—"
        confidence = record.get("confidence")
        body += (
            f"<tr><td class='muted'>{esc(record.get('time'))}</td>"
            f"<td>{esc(record.get('request'))}</td>"
            f"<td>{esc(product)}</td>"
            f"<td class='r'>{esc(record.get('quantity'))}</td>"
            f"<td class='r mono'>{esc(amount)}</td>"
            f"<td class='r mono'>{f'{confidence:.3f}' if confidence is not None else '—'}</td>"
            f"<td><span class='vm-pill {tone}'>{esc(label)}</span></td></tr>"
        )
    st.markdown(
        f"""
<table class="vm-table">
  <thead><tr><th>Time</th><th>Customer message</th><th>Product</th><th class="r">Qty</th>
  <th class="r">Total</th><th class="r">Conf.</th><th>Status</th></tr></thead>
  <tbody>{body}</tbody>
</table>
""",
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- workspace


def render_new_order() -> None:
    with st.container(key="card_order"):
        st.markdown(
            '<div class="vm-eyebrow">New order</div>'
            '<div class="vm-ptitle">Customer message</div>'
            '<div class="vm-pnote">Type what the customer asked, in Hindi, English or mixed. '
            "The matcher reads the words, not the spelling.</div>",
            unsafe_allow_html=True,
        )

        st.markdown('<div class="vm-hint">Try an example</div>', unsafe_allow_html=True)
        example_cols = st.columns(len(EXAMPLES), gap="small")
        for column, example in zip(example_cols, EXAMPLES):
            with column:
                st.button(
                    example,
                    key=f"example_{example}",
                    type="tertiary",
                    width="stretch",
                    on_click=cb_example,
                    args=(example,),
                    disabled=bool(ENGINE_ERROR),
                )

        # A form sends the message and the quantity together, so a click on
        # Process order never submits half-filled widget state.
        gen = int(st.session_state.get("form_gen", 0))
        msg_key = f"message_{gen}"
        qty_key = f"quantity_{gen}"
        msg_kwargs = (
            {}
            if msg_key in st.session_state
            else {"value": st.session_state.get("draft_message", "")}
        )
        qty_kwargs = {} if qty_key in st.session_state else {"value": 1}

        with st.form(f"order_form_{gen}", border=False, clear_on_submit=False):
            st.text_area(
                "Message",
                key=msg_key,
                height=96,
                placeholder="aashirvaad atta 5 kilo",
                label_visibility="collapsed",
                **msg_kwargs,
            )

            st.number_input(
                "Quantity",
                min_value=1,
                max_value=1000,
                step=1,
                key=qty_key,
                **qty_kwargs,
            )

            process_clicked = st.form_submit_button(
                "Process order",
                type="primary",
                width="stretch",
                disabled=bool(ENGINE_ERROR),
            )

        st.button(
            "Reset",
            width="stretch",
            on_click=cb_reset,
            key="reset_form",
            help="Clear the order in review and the form.",
        )

        if process_clicked:
            text = (st.session_state.get(msg_key) or "").strip()
            if not text:
                st.session_state["form_error"] = "Enter what the customer asked for."
            else:
                st.session_state["form_error"] = None
                with st.spinner("Matching against the catalogue with SIE…"):
                    evaluate(text, int(st.session_state.get(qty_key, 1)))

        if st.session_state.get("form_error"):
            st.markdown(
                f'<div class="vm-note warn small">{esc(st.session_state["form_error"])}</div>',
                unsafe_allow_html=True,
            )
        if ENGINE_ERROR:
            st.markdown(
                f'<div class="vm-note bad small"><b>SIE client not available.</b> The matcher '
                f"could not start, so no order can be processed.<br>{esc(ENGINE_ERROR)}</div>",
                unsafe_allow_html=True,
            )


def render_review() -> None:
    result = st.session_state.get("result")
    approval = st.session_state.get("approval")
    order = result["order"] if result else None

    with st.container(key="card_review"):
        label, tone = named_status_badge(order.get("status") if order else None, approval)
        st.markdown(
            f'<div class="vm-chead"><div class="vm-eyebrow">Order review</div>'
            f'<div class="vm-pill {tone}">{esc(label)}</div></div>',
            unsafe_allow_html=True,
        )

        if st.session_state.get("engine_error"):
            st.markdown(
                f'<div class="vm-note bad"><b>The engine call failed.</b> '
                f'{esc(st.session_state["engine_error"])}</div>',
                unsafe_allow_html=True,
            )

        if not result:
            st.markdown(
                """
<div class="vm-empty">
  <div class="t">No order in review</div>
  <div class="d">Process a customer message and the matcher identifies the SKU, checks
  stock and hands the order to you for a decision.</div>
</div>
""",
                unsafe_allow_html=True,
            )
            return

        status = order.get("status")
        top = result["top"]
        best = top[0] if top else None
        proposed = status == "CUSTOMER_CONFIRMATION_REQUIRED"

        if proposed and best:
            product_value, product_label, product_dim = best["name"], "Proposed product", ""
        elif order.get("product"):
            product_value, product_label, product_dim = order["product"], "Matched product", ""
        elif status == "CLARIFICATION_REQUIRED":
            product_value, product_label, product_dim = "Not identified", "Matched product", " dim"
        else:
            product_value, product_label, product_dim = "—", "Matched product", " dim"

        if order.get("total") is not None:
            total_value, total_dim = inr(order["total"]), ""
        else:
            total_value, total_dim = "—", " dim"

        st.markdown(
            f"""
<div class="vm-stats">
  <div class="vm-stat"><div class="l">{esc(product_label)}</div>
    <div class="v name{product_dim}">{esc(product_value)}</div></div>
  <div class="vm-stat"><div class="l">Quantity</div>
    <div class="v">{esc(order.get("quantity"))}</div></div>
  <div class="vm-stat"><div class="l">Order total</div>
    <div class="v{total_dim}">{esc(total_value)}</div></div>
</div>
""",
            unsafe_allow_html=True,
        )

        if result["confidence"] is not None:
            ring_tone = {"MATCH": "green", "CONFIRM": "amber", "CLARIFY": "grey"}.get(
                result["decision"], "grey"
            )
            st.markdown(
                f"""
<div class="vm-conf">
  <div class="vm-conf-ring">{donut(result["confidence"], ring_tone)}</div>
  <div class="vm-conf-body">
    <div class="vm-conf-t">Match confidence</div>
    <div class="vm-conf-d">
      <span class="vm-pill {ring_tone}">{esc(result["decision"])}</span>
      <span class="vm-conf-t" style="font-weight:600">{result["confidence"]:.3f}</span>
    </div>
    <div class="vm-conf-m">MATCH ≥ {MATCH_THRESHOLD:.2f} · CONFIRM ≥ {CONFIRM_THRESHOLD:.2f} ·
    cosine similarity over {len(CATALOGUE)} SKUs</div>
  </div>
</div>
""",
                unsafe_allow_html=True,
            )

        if approval is None:
            note_tone = {
                "AWAITING_HUMAN_APPROVAL": "",
                "ON_HOLD": "warn",
                "CUSTOMER_CONFIRMATION_REQUIRED": "warn",
                "CLARIFICATION_REQUIRED": "warn",
                "REJECTED": "bad",
            }.get(status, "")
            st.markdown(
                f'<div class="vm-note {note_tone}">{esc(order.get("message"))}</div>',
                unsafe_allow_html=True,
            )

        render_actions(status, result, approval)

        if top:
            with st.expander(f"Top matches · {len(top)} of {len(CATALOGUE)} SKUs"):
                rows = "".join(
                    f'<div class="vm-tr"><div class="n">{index}</div>'
                    f'<div><div class="l">{esc(item["name"])}</div>'
                    f'<div class="d">{esc(item["id"])} · {inr(item["price"])} · '
                    f'{item["stock"]} in stock</div></div>'
                    f'<div class="v">{item["confidence"]:.3f}</div></div>'
                    for index, item in enumerate(top, start=1)
                )
                st.markdown(f'<div class="vm-trace">{rows}</div>', unsafe_allow_html=True)


def render_actions(status: str, result: dict, approval: str | None) -> None:
    top = result["top"]
    best = top[0] if top else None

    if approval == "approved":
        st.markdown(
            '<div class="vm-note ok small">Approved by the operator in this session. No invoice or '
            "ERP system is connected, so nothing is sent downstream.</div>",
            unsafe_allow_html=True,
        )
        st.button("Start a new order", width="stretch", on_click=cb_reset, key="new_after_approve")
        return

    if approval == "rejected":
        st.markdown(
            '<div class="vm-note bad small">Rejected by the operator in this session. The customer '
            "still needs a reply.</div>",
            unsafe_allow_html=True,
        )
        st.button("Start a new order", width="stretch", on_click=cb_reset, key="new_after_reject")
        return

    if status == "AWAITING_HUMAN_APPROVAL":
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Operator decision</div>',
            unsafe_allow_html=True,
        )
        approve_col, reject_col = st.columns([1, 1], gap="small")
        with approve_col:
            st.button(
                "Approve order",
                type="primary",
                width="stretch",
                on_click=cb_approve,
                key="approve",
            )
        with reject_col:
            st.button("Reject", width="stretch", on_click=cb_reject, key="reject")
        return

    if status == "CUSTOMER_CONFIRMATION_REQUIRED":
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Customer reply</div>',
            unsafe_allow_html=True,
        )
        if best:
            st.button(
                f"Customer confirmed \u201c{best['name']}\u201d",
                type="primary",
                width="stretch",
                on_click=cb_confirm_match,
                key="confirm_match",
                help="Re-runs the matcher and the order engine with the exact product name.",
            )
        st.button(
            "Not this product — start over",
            width="stretch",
            on_click=cb_reset,
            key="confirm_decline",
        )
        return

    if status == "ON_HOLD":
        stock = int(best["stock"]) if best else 0
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Adjust and retry</div>',
            unsafe_allow_html=True,
        )
        if best and stock > 0:
            st.button(
                f"Order {stock} units instead",
                type="primary",
                width="stretch",
                on_click=cb_use_stock,
                key="use_stock",
                help="Re-runs the order engine at the available quantity.",
            )
        st.button("Start over", width="stretch", on_click=cb_reset, key="hold_reset")
        return

    if status == "CLARIFICATION_REQUIRED":
        draft = (
            f'Namaste! We could not confidently identify "{result["order"].get("request", "")}". '
            "Could you share the brand name and pack size, for example 1 kg or 5 kg?"
        )
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Draft reply for the customer</div>',
            unsafe_allow_html=True,
        )
        st.code(draft, language=None)
        st.markdown(
            '<div class="vm-pnote" style="margin:0 0 8px">Copy this into your own WhatsApp or '
            "billing app — VyapaarMate does not send messages.</div>",
            unsafe_allow_html=True,
        )
        st.button("Start over", width="stretch", on_click=cb_reset, key="clarify_reset")
        return

    st.button("Start a new order", width="stretch", on_click=cb_reset, key="generic_reset")


# --------------------------------------------------------------------------- trace


def _trace_rows(result: dict, approval: str | None) -> list[tuple[str, str, str, str]]:
    order = result["order"]
    decision = result["decision"]
    confidence = result["confidence"]
    top = result["top"]
    status = order.get("status")
    best = top[0] if top else None

    reached_stock = status in {"ON_HOLD", "AWAITING_HUMAN_APPROVAL"} or approval is not None

    if approval == "rejected":
        approval_value, approval_tone = "rejected by operator", "warn"
    elif approval == "approved":
        approval_value, approval_tone = "approved by operator", ""
    elif status == "AWAITING_HUMAN_APPROVAL":
        approval_value, approval_tone = "waiting for operator", "warn"
    else:
        approval_value, approval_tone = "not reached", "off"

    decision_value, decision_tone = DECISION_TRACE_VALUE.get(decision, (decision.lower(), "off"))

    if reached_stock and best:
        stock_detail = f"{order.get('quantity')} requested · {best['stock']} in stock"
        stock_value = "hold" if status == "ON_HOLD" else "pass"
        stock_tone = "warn" if status == "ON_HOLD" else ""
    else:
        stock_detail = "Not reached — the engine stopped before the stock check"
        stock_value, stock_tone = "skipped", "off"

    return [
        (
            "Request captured",
            f'"{order.get("request", "")}" · quantity {order.get("quantity")}',
            "received",
            "",
        ),
        (
            f"Embedding · {SIE_MODEL}",
            f"Dense embedding, cosine similarity over {len(CATALOGUE)} catalogue SKUs "
            "(matcher.match_product)",
            "scored",
            "",
        ),
        (
            "Best candidate",
            f"{best['name']} · similarity {best['confidence']:.3f}"
            if best
            else "No candidate returned",
            decision_value,
            decision_tone,
        ),
        (
            "Matcher decision",
            f"{decision} — MATCH ≥ {MATCH_THRESHOLD:.2f} · CONFIRM ≥ {CONFIRM_THRESHOLD:.2f}",
            f"{confidence:.3f}" if confidence is not None else "—",
            decision_tone,
        ),
        ("Stock check", stock_detail, stock_value, stock_tone),
        (
            "Operator gate",
            "process_order() stops at AWAITING_HUMAN_APPROVAL until a person decides",
            approval_value,
            approval_tone,
        ),
    ]


def render_insight() -> None:
    result = st.session_state.get("result")
    approval = st.session_state.get("approval")

    with st.container(key="card_insight"):
        st.markdown(
            '<div class="vm-eyebrow">Decision insight</div>'
            '<div class="vm-ptitle">How this order was decided</div>'
            '<div class="vm-pnote">The engine trace, and the order returned by '
            "order_engine.process_order() with the matcher's decision and top candidates.</div>",
            unsafe_allow_html=True,
        )

        if not result:
            st.markdown(
                '<div class="vm-empty sm"><div class="t">No decision to inspect yet</div>'
                '<div class="d">Process an order and its trace and JSON appear here.</div></div>',
                unsafe_allow_html=True,
            )
            return

        trace_col, json_col = st.columns([1, 1.12], gap="large")
        with trace_col:
            with st.expander("Decision trace", expanded=True):
                body = "".join(
                    f'<div class="vm-tr"><div class="n">{index}</div>'
                    f'<div><div class="l">{esc(label)}</div><div class="d">{esc(detail)}</div></div>'
                    f'<div class="v {tone}">{esc(value)}</div></div>'
                    for index, (label, detail, value, tone) in enumerate(
                        _trace_rows(result, approval), start=1
                    )
                )
                st.markdown(f'<div class="vm-trace">{body}</div>', unsafe_allow_html=True)

        with json_col:
            with st.expander("Order JSON", expanded=True):
                order = result["order"]
                if approval == "approved":
                    effective_status = "APPROVED_BY_OPERATOR"
                elif approval == "rejected":
                    effective_status = "REJECTED_BY_OPERATOR"
                else:
                    effective_status = order.get("status")
                payload = {
                    "order": {**order, "status": effective_status},
                    "matcher": {
                        "model": SIE_MODEL,
                        "decision": result["decision"],
                        "confidence": result["confidence"],
                        "top_matches": [
                            {"id": m["id"], "name": m["name"], "confidence": m["confidence"]}
                            for m in result["top"]
                        ],
                    },
                    "operator_action": approval,
                }
                st.code(json.dumps(payload, indent=2, ensure_ascii=False), language="json")


# --------------------------------------------------------------------------- views


def view_dashboard() -> None:
    render_header(
        "Dashboard",
        "Welcome to VyapaarMate",
        "Reads a customer's words, matches the SKU with Superlinked SIE, checks stock and holds "
        "every order for your approval.",
        search=True,
    )
    # KPIs are filled into a slot so they can be refreshed after the form runs in
    # this same script execution; otherwise they would lag one order behind.
    kpi_slot = st.empty()
    kpi_slot.markdown(kpi_html(), unsafe_allow_html=True)

    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Order workspace</span>'
        '<span class="vm-section-s">Message in, decision out — you stay in control</span></div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        render_new_order()
    with right:
        render_review()

    kpi_slot.markdown(kpi_html(), unsafe_allow_html=True)

    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Catalogue and activity</span>'
        '<span class="vm-section-s">Real data from products.json and this session</span></div>',
        unsafe_allow_html=True,
    )
    cat_col, act_col = st.columns([1.5, 1], gap="large")
    query = st.session_state.get("catalogue_query", "")
    rows = filtered_catalogue(query)
    with cat_col:
        with st.container(key="card_catalogue"):
            st.markdown(
                f'<div class="vm-chead"><div><div class="vm-eyebrow">Product catalogue</div>'
                f'<div class="vm-ptitle">{len(rows)} of {len(CATALOGUE)} SKUs</div></div>'
                f'<span class="vm-pill grey">{total_stock()} units</span></div>'
                '<div class="vm-pnote">Price per unit and stock as loaded from products.json.</div>',
                unsafe_allow_html=True,
            )
            render_catalogue_table(rows)
    with act_col:
        with st.container(key="card_activity"):
            st.markdown(
                '<div class="vm-chead"><div><div class="vm-eyebrow">Recent activity</div>'
                f'<div class="vm-ptitle">{orders_processed()} this session</div></div></div>'
                '<div class="vm-pnote">Every row is one engine run, including retries.</div>',
                unsafe_allow_html=True,
            )
            render_activity(st.session_state.get("log") or [])

    render_insight()


def view_new_order() -> None:
    render_header(
        "New order",
        "Process an order",
        "Type the message, set the quantity, and the matcher does the rest. Nothing is accepted "
        "without your approval.",
    )
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        render_new_order()
    with right:
        render_review()
    render_insight()


def view_catalogue() -> None:
    render_header(
        "Product catalogue",
        "Product catalogue",
        f"{len(CATALOGUE)} SKUs loaded from products.json, with the price and stock the matcher "
        "checks against.",
        search=True,
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)
    query = st.session_state.get("catalogue_query", "")
    rows = filtered_catalogue(query)
    with st.container(key="card_catalogue"):
        st.markdown(
            f'<div class="vm-chead"><div><div class="vm-eyebrow">Catalogue</div>'
            f'<div class="vm-ptitle">{len(rows)} of {len(CATALOGUE)} SKUs</div></div>'
            f'<span class="vm-pill grey">{total_stock()} units</span></div>'
            '<div class="vm-pnote">Search by product word, brand or SKU code.</div>',
            unsafe_allow_html=True,
        )
        render_catalogue_table(rows)


def view_history() -> None:
    render_header(
        "Order history",
        "Order history",
        "Everything processed in this browser session, newest first. Nothing is stored beyond it.",
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)
    with st.container(key="card_catalogue"):
        st.markdown(
            '<div class="vm-chead"><div><div class="vm-eyebrow">Session log</div>'
            f'<div class="vm-ptitle">{orders_processed()} engine runs</div></div>'
            f'<span class="vm-pill amber">{pending_approvals()} pending</span></div>'
            '<div class="vm-pnote">Status reflects the operator decision where one was made.</div>',
            unsafe_allow_html=True,
        )
        render_history(st.session_state.get("log") or [])


# --------------------------------------------------------------------------- page


def main() -> None:
    init_state()
    st.markdown(CSS, unsafe_allow_html=True)

    page = render_sidebar()

    if page == "Dashboard":
        view_dashboard()
    elif page == "New order":
        view_new_order()
    elif page == "Product catalogue":
        view_catalogue()
    else:
        view_history()

    st.markdown(
        f'<div class="vm-foot"><span>VyapaarMate · Infer-a-Thon 2026 · Superlinked SIE</span>'
        f'<span>Matcher: {esc(SIE_MODEL or "unavailable")} · '
        "Engine: order_engine.process_order</span></div>",
        unsafe_allow_html=True,
    )


main()
