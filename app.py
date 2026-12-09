"""VyapaarMate — order desk dashboard.

UI layer only. Extraction, SIE retrieval, the decision rules, the business rules,
the state machine and approval stay authoritative: every number, status and score
shown here comes from those modules and from the local database. Nothing on
screen is simulated, and anything blocked (speech, OCR, WhatsApp) is labelled.
"""

from __future__ import annotations

import csv
import html as html_lib
import io
import json
from datetime import datetime
from pathlib import Path

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
CATALOGUE = json.loads((BASE_DIR / "products.json").read_text(encoding="utf-8"))

# Thresholds and paths live in config.py; the UI never hardcodes a second copy.

PAGES = [
    "Dashboard",
    "New order",
    "Product catalogue",
    "Customers",
    "Order history",
    "Reports",
    "Trust & activity",
]

EXAMPLES = [
    "aashirvaad atta 5 kilo",
    "tata salt 1 kilo",
    "rendu kilo aashirvaad maavu, oru litre sunflower oil, moonu packet parle-g",
    "2 packet parle-g, 1 kg sugar",
]

try:
    import config
    from auth import service as auth_service
    from core import approval as approval_service
    from core.state_machine import to_legacy
    from data.seed import ensure_seeded
    from database import repositories
    from database.connection import get_connection
    from matcher import MODEL as SIE_MODEL
    from order_engine import prepare_order
    from services import inventory_service
    from services.customer_service import find_customer, list_customers
    from services.invoice_service import invoice_html
    from services.language import language_label
    from services.ocr_service import status as ocr_status
    from services.speech_service import status as speech_status

    ENGINE_ERROR = None
except Exception as exc:  # noqa: BLE001 - surface the real reason in the UI
    SIE_MODEL = None
    prepare_order = None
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
    "CANCELLED": ("Cancelled", "grey"),
    "CLARIFICATION_REQUIRED": ("Needs clarification", "grey"),
    "CUSTOMER_CONFIRMATION_REQUIRED": ("Customer confirmation", "blue"),
    "ON_HOLD": ("On hold", "red"),
    "AWAITING_HUMAN_APPROVAL": ("Awaiting approval", "amber"),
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


def db():
    return get_connection()


def current_business() -> dict:
    session = st.session_state.get("session")
    if session is not None:
        ctx = session.ctx
        return {
            "id": ctx.business_id,
            "name": ctx.business_name,
            "type": ctx.business_type,
        }
    return ensure_seeded(db())


def actor_name() -> str:
    """The audit name for the person who is signed in."""
    session = st.session_state.get("session")
    return session.ctx.actor if session is not None else "owner"


def init_state() -> None:
    st.session_state.setdefault("prepared", None)
    st.session_state.setdefault("approval", None)
    st.session_state.setdefault("verification", None)
    st.session_state.setdefault("idempotency_key", None)
    st.session_state.setdefault("engine_error", None)
    st.session_state.setdefault("form_error", None)
    st.session_state.setdefault("form_gen", 0)
    st.session_state.setdefault("draft_message", "")
    st.session_state.setdefault("customer_key", "walk-in")
    st.session_state.setdefault("flash", None)
    st.session_state.setdefault("session_token", None)
    st.session_state.setdefault("session", None)


def flash(kind: str, message: str) -> None:
    """Store a one-shot message that survives the st.rerun() after a write."""
    st.session_state["flash"] = (kind, message)


def render_flash() -> None:
    item = st.session_state.pop("flash", None)
    if not item:
        return
    kind, message = item
    st.markdown(
        f'<div class="vm-note {kind}">{esc(message)}</div>', unsafe_allow_html=True
    )


def _run(text: str, **kwargs) -> None:
    """Shared entry point: prepare an order and store the result for the UI."""
    st.session_state["engine_error"] = None
    st.session_state["verification"] = None
    st.session_state["approval"] = None

    customer = None
    key = st.session_state.get("customer_key")
    if key and key != "walk-in":
        customer = find_customer(db(), key)

    try:
        prepared = prepare_order(
            text,
            customer=customer,
            business=current_business(),
            conn=db(),
            **kwargs,
        )
    except Exception as exc:  # noqa: BLE001
        st.session_state["engine_error"] = f"{type(exc).__name__}: {exc}"
        st.session_state["prepared"] = None
        return

    st.session_state["prepared"] = prepared
    st.session_state["idempotency_key"] = approval_service.new_idempotency_key()


def evaluate(text: str, assumed_quantity: int = 1) -> None:
    _run(text, assumed_quantity=assumed_quantity)


def evaluate_items(items: list[dict]) -> None:
    """Re-run with line items the operator has already settled (no extraction)."""
    text = ", ".join(item.get("product_phrase") or item.get("raw") or "" for item in items)
    _run(text, items=items)


def cb_reset() -> None:
    for key in (
        "prepared",
        "approval",
        "engine_error",
        "form_error",
        "draft_message",
        "verification",
        "idempotency_key",
    ):
        st.session_state.pop(key, None)
    st.session_state["form_gen"] = int(st.session_state.get("form_gen", 0)) + 1


def cb_example(text: str) -> None:
    st.session_state["draft_message"] = text
    st.session_state["form_gen"] = int(st.session_state.get("form_gen", 0)) + 1


def cb_approve() -> None:
    prepared = st.session_state.get("prepared") or {}
    order_id = prepared.get("db_order_id")
    if not order_id:
        st.session_state["engine_error"] = "This draft was not saved, so it cannot be approved."
        return
    try:
        verification = approval_service.commit(
            db(),
            order_id,
            idempotency_key=st.session_state.get("idempotency_key"),
            actor=actor_name(),
        )
    except Exception as exc:  # noqa: BLE001
        st.session_state["engine_error"] = f"{type(exc).__name__}: {exc}"
        return
    st.session_state["verification"] = verification
    st.session_state["approval"] = "approved" if verification.ok else None


def cb_reject() -> None:
    prepared = st.session_state.get("prepared") or {}
    order_id = prepared.get("db_order_id")
    if not order_id:
        return
    try:
        approval_service.reject(
            db(), order_id, note="rejected in the order desk", actor=actor_name()
        )
    except Exception as exc:  # noqa: BLE001
        st.session_state["engine_error"] = f"{type(exc).__name__}: {exc}"
        return
    st.session_state["approval"] = "rejected"


def _first_line(label: str) -> dict | None:
    prepared = st.session_state.get("prepared") or {}
    for line in prepared.get("items") or []:
        if line.get("label") == label:
            return line
    return None


def cb_confirm_match() -> None:
    """Customer accepted the proposals: re-run every settled line by exact name."""
    prepared = st.session_state.get("prepared") or {}
    items = [
        {
            "raw": line["product"],
            "product_phrase": line["product"],
            "quantity": int(line.get("quantity") or 1),
        }
        for line in prepared.get("items") or []
        if line.get("product") and line.get("label") in {"match", "needs_confirmation"}
    ]
    if items:
        evaluate_items(items)


def cb_use_stock() -> None:
    """Customer accepts the available quantity."""
    prepared = st.session_state.get("prepared") or {}
    for line in prepared.get("items") or []:
        if line.get("status") == "ON_HOLD" and line.get("product"):
            evaluate(line["product"], max(1, int(line.get("stock") or 1)))
            return


# --------------------------------------------------------------------------- derived data


def catalogue_rows() -> list[dict]:
    """Live stock from the database, so approvals are reflected immediately."""
    return repositories.list_products(db(), current_business()["id"])


def total_stock() -> int:
    return sum(int(p.get("stock", 0)) for p in catalogue_rows())


def sku_count() -> int:
    try:
        return len(catalogue_rows())
    except Exception:  # noqa: BLE001 - database not ready yet
        return len(CATALOGUE)


def customer_names() -> dict[int, str]:
    return {int(row["id"]): row["name"] for row in list_customers(db())}


def kpi_counts() -> dict:
    return repositories.kpis(db(), current_business()["id"])


def recent_orders(limit: int = 8) -> list[dict]:
    return repositories.list_orders(db(), current_business()["id"], limit=limit)


def order_views(orders: list[dict]) -> list[dict]:
    """Flatten stored orders into the shape the activity and history tables use."""
    names_by_row_id = {p["row_id"]: p["name"] for p in catalogue_rows()}
    views = []
    for order in orders:
        items = order.get("items") or []
        names = (
            ", ".join(
                names_by_row_id.get(item.get("product_id"))
                or f"{item['raw_name']} (unmatched)"
                for item in items
            )
            or "No lines"
        )
        scores = [item["match_score"] for item in items if item.get("match_score") is not None]
        status = order.get("status")
        views.append(
            {
                "time": (order.get("created_at") or "")[11:16],
                "request": order.get("raw_message"),
                "product": names,
                "quantity": sum(int(item.get("requested_qty") or 0) for item in items),
                "total": order["total_minor"] / 100
                if order.get("total_minor") is not None
                else None,
                "status": to_legacy(status),
                "operator": "approved"
                if status == "COMPLETED"
                else ("rejected" if status == "REJECTED" else None),
                "confidence": max(scores) if scores else None,
            }
        )
    return views


def filtered_catalogue(query: str) -> list[dict]:
    rows = catalogue_rows()
    needle = (query or "").strip().lower()
    if not needle:
        return rows
    return [
        p
        for p in rows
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
[class*="st-key-card_"]{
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

[data-testid="stTabs"] [data-baseweb="tab-list"]{gap:2px;border-bottom:1px solid var(--vm-line);}
[data-testid="stTabs"] [data-baseweb="tab"]{font-size:12.5px;font-weight:600;color:#6E6C64;
  padding:6px 12px;}
[data-testid="stTabs"] [aria-selected="true"]{color:var(--vm-green-d);}
[data-testid="stTabs"] [data-baseweb="tab-highlight"]{background:var(--vm-green);}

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
    try:
        stats = kpi_counts()
    except Exception:  # noqa: BLE001 - the sidebar already reports engine trouble
        stats = {"orders_today": 0, "pending": 0, "on_hold": 0, "open_value_minor": 0}

    cards = "".join(
        [
            kpi_card(
                ICON_BOX,
                "em",
                "Orders today",
                str(stats["orders_today"]),
                "stored in the local database",
            ),
            kpi_card(
                ICON_STACK,
                "teal",
                "Units in stock",
                str(total_stock()),
                "live catalogue stock",
            ),
            kpi_card(
                ICON_ORDER,
                "amber",
                "Pending approvals",
                str(stats["pending"]),
                "waiting for your decision",
            ),
            kpi_card(
                ICON_CLOCK,
                "rose",
                "On hold",
                str(stats["on_hold"]),
                f"₹{stats['open_value_minor'] / 100:,.0f} open value",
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

        session = st.session_state.get("session")
        if session is not None:
            st.markdown(
                f'<div class="vm-word-sub" style="margin:-4px 0 12px 44px;">'
                f'{esc(session.ctx.actor)} · {esc(session.ctx.role)}</div>',
                unsafe_allow_html=True,
            )

        page = st.radio("Navigation", PAGES, label_visibility="collapsed", key="nav")

        with st.container(key="side_status"):
            if ENGINE_ERROR:
                dot_state = "off"
                title = "SIE unavailable"
                meta = "Matcher failed to start — orders are blocked."
            elif (st.session_state.get("prepared") or {}).get("sie", {}).get("degraded"):
                dot_state = "off"
                title = "SIE degraded"
                meta = "Last call failed; the local fallback vector was used and is labelled."
            else:
                dot_state = ""
                title = "SIE connected"
                meta = f"{SIE_MODEL} · {sku_count()} SKUs embedded"
            st.markdown(
                f"""
<div class="vm-ss">
  <div class="vm-ss-top {dot_state}"><span class="vm-dot"></span>{esc(title)}</div>
  <div class="vm-ss-meta">{esc(meta)}</div>
</div>
<div class="vm-side-foot">Demo business · SQLite.<br>Bills are local HTML; no ERP or
messaging system is connected.</div>
""",
                unsafe_allow_html=True,
            )
            if st.button(
                "Sign out", key="signout", type="tertiary", width="stretch"
            ):
                auth_service.logout(db(), st.session_state.get("session_token"))
                for key in (
                    "session",
                    "session_token",
                    "prepared",
                    "verification",
                    "approval",
                    "idempotency_key",
                ):
                    st.session_state.pop(key, None)
                st.rerun()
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
            '<div class="vm-empty"><div class="t">No orders stored yet</div>'
            '<div class="d">Every order you prepare is written to the local SQLite database, '
            "so it survives a reload and an app restart.</div></div>",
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
            '<div class="vm-pnote">Tamil, Tanglish, Hindi or English. One message can hold '
            "several products; quantities are read from the words, not the spelling.</div>",
            unsafe_allow_html=True,
        )

        customers = list_customers(db())
        options = {"walk-in": "Walk-in customer · no credit rules"}
        options.update(
            {
                row["key"]: f"{row['name']} · limit ₹{row['credit_limit_paise'] / 100:,.0f}"
                for row in customers
            }
        )
        st.selectbox(
            "Customer",
            list(options),
            format_func=lambda key: options[key],
            key="customer_key",
            help="Demo customer records. Credit and pricing rules apply to saved customers.",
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
                "Quantity if the message has none",
                min_value=1,
                max_value=config.MAX_QUANTITY,
                step=1,
                key=qty_key,
                help="Used only for lines that contain no quantity, and shown in amber when used.",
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

        if speech_status and ocr_status:
            speech = speech_status()
            ocr = ocr_status()
            st.markdown(
                '<div class="vm-hint" style="margin-top:14px">Voice and photo input</div>'
                f'<div class="vm-note small"><b>Voice:</b> {"available" if speech.available else "not configured"} '
                f'— {esc(speech.reason)}<br><b>Photo/OCR:</b> '
                f'{"available" if ocr.available else "not configured"} — {esc(ocr.reason)}</div>',
                unsafe_allow_html=True,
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


def line_pill(line: dict) -> tuple[str, str]:
    label = line.get("label")
    if line.get("status") == "ON_HOLD" or label == "match" and line.get("status") == "ON_HOLD":
        return ("stock hold", "red")
    if label == "needs_confirmation":
        return ("needs confirm", "amber")
    if label == "abstain":
        return ("abstain", "grey")
    return ("match", "green")


def render_review() -> None:
    prepared = st.session_state.get("prepared")
    approval = st.session_state.get("approval")

    with st.container(key="card_review"):
        label, tone = named_status_badge(prepared.get("status") if prepared else None, approval)
        st.markdown(
            f'<div class="vm-chead"><div class="vm-eyebrow">Order review</div>'
            f'<div class="vm-pill {tone}">{esc(label)}</div></div>',
            unsafe_allow_html=True,
        )

        if st.session_state.get("engine_error"):
            st.markdown(
                f'<div class="vm-note bad"><b>Action failed.</b> '
                f'{esc(st.session_state["engine_error"])}</div>',
                unsafe_allow_html=True,
            )

        if not prepared:
            st.markdown(
                """
<div class="vm-empty">
  <div class="t">No order in review</div>
  <div class="d">Process a customer message and the desk extracts every product,
  matches it with SIE, checks stock and credit, then hands the order to you.</div>
</div>
""",
                unsafe_allow_html=True,
            )
            return

        lines = prepared.get("items") or []
        status = prepared.get("status")

        customer_name = prepared.get("customer") or "Walk-in"
        st.markdown(
            f"""
<div class="vm-conf-m" style="margin:2px 0 10px">
  <span class="vm-pill blue">{esc(prepared.get("language_label"))}</span>
  <span style="margin-left:8px">Customer: <b>{esc(customer_name)}</b></span>
  <span style="margin-left:8px">{len(lines)} line(s)</span>
</div>
""",
            unsafe_allow_html=True,
        )

        rows = ""
        for line in lines:
            pill_label, pill_tone = line_pill(line)
            qty = line.get("quantity")
            assumed = (
                ' <span style="color:#A2621A;font-size:10px;font-weight:600">assumed</span>'
                if line.get("qty_assumed")
                else ""
            )
            amount = (
                inr(round((line.get("line_total_paise") or 0) / 100))
                if line.get("line_total_paise") is not None
                else "—"
            )
            product = line.get("product") or "Not identified"
            rows += (
                f"<tr><td>{esc(product)}"
                f"<div class='vm-act-m'>{esc(line.get('product_phrase'))}</div></td>"
                f"<td class='r'>{esc(qty)}{assumed}</td>"
                f"<td><span class='vm-pill {pill_tone}'>{esc(pill_label)}</span> "
                f"<span class='vm-act-m'>{line.get('score', 0):.3f}</span></td>"
                f"<td class='r mono'>{esc(amount)}</td></tr>"
            )

        total_value = inr(prepared["total"]) if prepared.get("total") is not None else "—"
        total_dim = "" if prepared.get("total") is not None else " dim"
        table = (
            f'<table class="vm-table"><thead><tr><th>Product</th><th class="r">Qty</th>'
            f'<th>Match</th><th class="r">Line</th></tr></thead><tbody>{rows}</tbody></table>'
            if lines
            else '<div class="vm-note bad small"><b>No lines were created.</b> The guard '
            "layer refused this message before any matching ran.</div>"
        )
        st.markdown(
            f"""
{table}
<div class="vm-stats">
  <div class="vm-stat"><div class="l">Lines</div>
    <div class="v">{len(lines)}</div></div>
  <div class="vm-stat"><div class="l">Language</div>
    <div class="v name">{esc(prepared.get("language_label"))}</div></div>
  <div class="vm-stat"><div class="l">Order total</div>
    <div class="v{total_dim}">{esc(total_value)}</div></div>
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
                f'<div class="vm-note {note_tone}">{esc(prepared.get("message"))}</div>',
                unsafe_allow_html=True,
            )

        for rule in prepared.get("rules") or []:
            if rule["severity"] == "hold" and rule["message"] != prepared.get("message"):
                st.markdown(
                    f'<div class="vm-note bad small">{esc(rule["message"])}</div>',
                    unsafe_allow_html=True,
                )

        render_actions(status, prepared, approval)

        with st.expander("Why these matches"):
            body = ""
            for index, line in enumerate(lines, start=1):
                reasons = " · ".join(line.get("reasons") or []) or "No reasons recorded."
                alternatives = ", ".join(
                    f'{alt["name"]} ({alt["score"]:.3f})' for alt in line.get("alternatives") or []
                )
                body += (
                    f'<div class="vm-tr"><div class="n">{index}</div>'
                    f'<div><div class="l">{esc(line.get("product_phrase"))}</div>'
                    f'<div class="d">{esc(reasons)}</div>'
                    f'<div class="d">Alternatives: {esc(alternatives or "none above the floor")}</div>'
                    f'</div><div class="v">{line.get("score", 0):.3f}</div></div>'
                )
            st.markdown(f'<div class="vm-trace">{body}</div>', unsafe_allow_html=True)

        with st.expander(f"Customer reply · {prepared.get('language_label')}"):
            st.code(prepared.get("reply") or "", language=None)
            st.markdown(
                '<div class="vm-pnote" style="margin:0">Draft only — paste it into your own '
                "WhatsApp or billing app. VyapaarMate does not send messages.</div>",
                unsafe_allow_html=True,
            )


def render_actions(status: str, prepared: dict, approval: str | None) -> None:
    verification = st.session_state.get("verification")
    order_id = prepared.get("db_order_id")

    if approval == "approved":
        ok = bool(getattr(verification, "ok", False))
        verified = bool(getattr(verification, "verified", False))
        detail = getattr(verification, "message", "")
        stock = getattr(verification, "stock_after", {}) or {}
        tone = "ok" if ok and verified else "bad"
        stock_text = ", ".join(f"{sku}: {qty}" for sku, qty in stock.items()) or "unchanged"
        st.markdown(
            f'<div class="vm-note {tone} small"><b>Approved.</b> {esc(detail)}<br>'
            f"Stock now — {esc(stock_text)}. Order #{esc(order_id)}.</div>",
            unsafe_allow_html=True,
        )
        st.button("Start a new order", width="stretch", on_click=cb_reset, key="new_after_approve")
        return

    if approval == "rejected":
        st.markdown(
            '<div class="vm-note bad small">Rejected by the operator and recorded in the audit '
            f'trail. Order #{esc(order_id)}. No stock was reserved.</div>',
            unsafe_allow_html=True,
        )
        st.button("Start a new order", width="stretch", on_click=cb_reset, key="new_after_reject")
        return

    if status == "AWAITING_HUMAN_APPROVAL":
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Operator decision</div>'
            f'<div class="vm-pnote" style="margin:0 0 8px">Draft saved as order '
            f"#{esc(order_id)}. Approval commits stock in one transaction and re-reads it.</div>",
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
        line = _first_line("needs_confirmation") or {}
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Customer confirmation</div>',
            unsafe_allow_html=True,
        )
        if line.get("product"):
            st.button(
                f"Customer confirmed \u201c{line['product']}\u201d",
                type="primary",
                width="stretch",
                on_click=cb_confirm_match,
                key="confirm_match",
                help="Re-runs the desk with the exact catalogue name.",
            )
        st.button(
            "Not this product — start over",
            width="stretch",
            on_click=cb_reset,
            key="confirm_decline",
        )
        return

    if status == "ON_HOLD":
        line = next(
            (item for item in prepared.get("items") or [] if item.get("status") == "ON_HOLD"),
            {},
        )
        stock = int(line.get("stock") or 0)
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">This order is on hold</div>',
            unsafe_allow_html=True,
        )
        if line.get("product") and stock > 0:
            st.button(
                f"Order {stock} units of {line['product']} instead",
                type="primary",
                width="stretch",
                on_click=cb_use_stock,
                key="use_stock",
                help="Re-runs the desk at the available quantity.",
            )
        st.button("Start over", width="stretch", on_click=cb_reset, key="hold_reset")
        return

    if status == "CLARIFICATION_REQUIRED":
        st.markdown(
            '<div class="vm-hint" style="margin-top:13px">Draft reply for the customer</div>',
            unsafe_allow_html=True,
        )
        st.code(prepared.get("reply") or "", language=None)
        st.button("Start over", width="stretch", on_click=cb_reset, key="clarify_reset")
        return

    st.button("Start a new order", width="stretch", on_click=cb_reset, key="generic_reset")


# --------------------------------------------------------------------------- trace


def _trace_rows(prepared: dict, approval: str | None) -> list[tuple[str, str, str, str]]:
    lines = prepared.get("items") or []
    sie = prepared.get("sie") or {}
    verification = st.session_state.get("verification")
    status = prepared.get("status")

    assumed = sum(1 for line in lines if line.get("qty_assumed"))
    extract_detail = f"{len(lines)} line(s) parsed from the message"
    if assumed:
        extract_detail += f" · {assumed} quantity assumed"

    decisions = (
        "; ".join(
            f'{line.get("product_phrase")} -> {line.get("product") or "no match"} '
            f'({(line.get("score") or 0):.3f})'
            for line in lines
        )
        or "No lines"
    )

    labels = {line.get("label") for line in lines}
    if "abstain" in labels:
        decision_value, decision_tone = "abstain", "off"
    elif "needs_confirmation" in labels:
        decision_value, decision_tone = "confirm", "warn"
    else:
        decision_value, decision_tone = "match", ""

    rules = prepared.get("rules") or []
    holds = [rule for rule in rules if rule["severity"] == "hold"]
    rules_detail = " · ".join(rule["message"] for rule in rules) or "No customer rules applied"
    rules_value = "hold" if holds else ("pass" if rules else "walk-in")
    rules_tone = "warn" if holds else ""

    latency = sie.get("latency_ms") or 0
    if sie.get("degraded"):
        embedding_value, embedding_tone = "fallback", "warn"
    elif latency:
        embedding_value, embedding_tone = f"{latency:.0f} ms", ""
    else:
        embedding_value, embedding_tone = "cached", ""

    if approval == "approved":
        verified = bool(getattr(verification, "verified", False))
        gate_value = "approved + verified" if verified else "approved (unverified)"
        gate_tone = "" if verified else "warn"
    elif approval == "rejected":
        gate_value, gate_tone = "rejected", "warn"
    elif status == "AWAITING_HUMAN_APPROVAL":
        gate_value, gate_tone = "waiting for operator", "warn"
    else:
        gate_value, gate_tone = "not reached", "off"

    rows = [
        ("Request captured", f'"{prepared.get("request", "")}"', "received", ""),
        (
            "Language + extraction",
            f'{prepared.get("language_label")} · {extract_detail}',
            f"{len(lines)} lines",
            "",
        ),
        (
            f"Embedding · {sie.get('model') or SIE_MODEL}",
            f"Cosine similarity over {sku_count()} catalogue SKUs",
            embedding_value,
            embedding_tone,
        ),
        ("Line decisions", decisions, decision_value, decision_tone),
        ("Business rules", rules_detail, rules_value, rules_tone),
        (
            "Operator gate",
            "core.approval.commit refuses anything that is not AWAITING_APPROVAL",
            gate_value,
            gate_tone,
        ),
    ]

    if approval == "approved":
        stock = getattr(verification, "stock_after", {}) or {}
        stock_text = ", ".join(f"{sku}: {qty}" for sku, qty in stock.items()) or "no stock moved"
        rows.append(
            (
                "Execution verified",
                f"Stock re-read from SQLite after commit · {stock_text}",
                "verified" if getattr(verification, "verified", False) else "failed",
                "" if getattr(verification, "verified", False) else "warn",
            )
        )

    return rows


def render_insight() -> None:
    prepared = st.session_state.get("prepared")
    approval = st.session_state.get("approval")
    verification = st.session_state.get("verification")

    with st.container(key="card_insight"):
        st.markdown(
            '<div class="vm-eyebrow">Decision insight</div>'
            '<div class="vm-ptitle">How this order was decided</div>'
            '<div class="vm-pnote">Trace of the real pipeline: extraction, SIE retrieval, '
            "decision rules, business rules, the operator gate and the verified commit.</div>",
            unsafe_allow_html=True,
        )

        if not prepared:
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
                        _trace_rows(prepared, approval), start=1
                    )
                )
                st.markdown(f'<div class="vm-trace">{body}</div>', unsafe_allow_html=True)

        with json_col:
            with st.expander("Order JSON", expanded=True):
                payload = {
                    "order": {
                        "id": prepared.get("db_order_id"),
                        "request": prepared.get("request"),
                        "language": prepared.get("language"),
                        "status": prepared.get("status"),
                        "db_status": prepared.get("db_status"),
                        "total_paise": prepared.get("total_paise"),
                        "customer": prepared.get("customer"),
                        "items": [
                            {
                                "product_id": line.get("product_id"),
                                "product": line.get("product"),
                                "quantity": line.get("quantity"),
                                "unit_price": line.get("unit_price"),
                                "line_total_paise": line.get("line_total_paise"),
                                "match_label": line.get("label"),
                                "match_score": line.get("score"),
                                "qty_assumed": line.get("qty_assumed"),
                            }
                            for line in prepared.get("items") or []
                        ],
                    },
                    "sie": prepared.get("sie"),
                    "rules": prepared.get("rules"),
                    "guard": prepared.get("guard"),
                    "operator_action": approval,
                    "verification": (
                        {
                            "ok": getattr(verification, "ok", None),
                            "verified": getattr(verification, "verified", None),
                            "status": getattr(verification, "status", None),
                            "stock_after": getattr(verification, "stock_after", None),
                            "message": getattr(verification, "message", None),
                        }
                        if verification is not None
                        else None
                    ),
                    "customer_reply": prepared.get("reply"),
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
        '<span class="vm-section-s">Live stock from SQLite · orders stored, not session-only</span></div>',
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
                '<div class="vm-pnote">Price per unit, and stock as it stands after every '
                "approved order.</div>",
                unsafe_allow_html=True,
            )
            render_catalogue_table(rows)
    with act_col:
        with st.container(key="card_activity"):
            stats = kpi_counts()
            st.markdown(
                '<div class="vm-chead"><div><div class="vm-eyebrow">Recent activity</div>'
                f'<div class="vm-ptitle">{stats["orders_total"]} orders stored</div></div></div>'
                '<div class="vm-pnote">Every prepared order is saved — holds and retries too.</div>',
                unsafe_allow_html=True,
            )
            render_activity(order_views(recent_orders(limit=5)))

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
        f"{sku_count()} SKUs with the price and live stock the matcher checks against. "
        "Every stock change is written to an append-only ledger.",
        search=True,
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)
    query = st.session_state.get("catalogue_query", "")
    all_rows = catalogue_rows()
    rows = filtered_catalogue(query)
    with st.container(key="card_catalogue"):
        st.markdown(
            f'<div class="vm-chead"><div><div class="vm-eyebrow">Catalogue</div>'
            f'<div class="vm-ptitle">{len(rows)} of {sku_count()} SKUs</div></div>'
            f'<span class="vm-pill grey">{total_stock()} units</span></div>'
            '<div class="vm-pnote">Search by product word, brand or SKU code.</div>',
            unsafe_allow_html=True,
        )
        render_catalogue_table(rows)

    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Stock and pricing</span>'
        '<span class="vm-section-s">Writes are audited and hit the same database the matcher reads</span></div>',
        unsafe_allow_html=True,
    )
    options = {p["id"]: f"{p['id']} · {p['name']} · {p['stock']} in stock" for p in all_rows}
    business = current_business()
    stock_tab, price_tab, alias_tab = st.tabs(["Stock in / out", "Price and new SKU", "Local names"])

    with stock_tab:
        if not options:
            st.markdown('<div class="vm-note small">Add a SKU first.</div>', unsafe_allow_html=True)
        else:
            with st.form("stock_movement_form", border=False, clear_on_submit=True):
                sku = st.selectbox("Product", list(options), format_func=lambda k: options[k])
                direction = st.radio(
                    "Movement", ["Goods received", "Stock out"], horizontal=True
                )
                quantity = st.number_input(
                    "Units", min_value=1, max_value=config.MAX_QUANTITY, step=1, value=1
                )
                out_reason = st.selectbox(
                    "Reason for stock out",
                    [key for key in inventory_service.REASONS if key != "restock"],
                    format_func=lambda key: inventory_service.REASONS[key],
                )
                note = st.text_input("Note (optional)", placeholder="Supplier bill, damage note…")
                recorded = st.form_submit_button("Record movement", type="primary")
            if recorded:
                try:
                    if direction == "Goods received":
                        result = inventory_service.restock(
                            db(),
                            business,
                            sku,
                            int(quantity),
                            note=note or None,
                            actor=actor_name(),
                        )
                        flash("ok small", f"Received {quantity} × {result['name']}. Stock is now {result['stock']}.")
                    else:
                        result = inventory_service.adjust(
                            db(),
                            business,
                            sku,
                            -int(quantity),
                            reason=out_reason,
                            note=note or None,
                            actor=actor_name(),
                        )
                        flash("ok small", f"Removed {quantity} × {result['name']}. Stock is now {result['stock']}.")
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.markdown(
                        f'<div class="vm-note bad small">{esc(exc)}</div>', unsafe_allow_html=True
                    )

    with price_tab:
        price_col, new_col = st.columns([1, 1.25], gap="large")
        with price_col:
            if options:
                with st.form("price_form", border=False):
                    price_sku = st.selectbox(
                        "Product", list(options), format_func=lambda k: options[k], key="price_sku"
                    )
                    current = next(p["price"] for p in all_rows if p["id"] == price_sku)
                    price = st.number_input(
                        "Price in ₹", min_value=1.0, step=1.0, value=float(current), format="%.2f"
                    )
                    saved = st.form_submit_button("Update price")
                if saved:
                    try:
                        repositories.set_product_price(
                            db(),
                            business["id"],
                            price_sku,
                            int(round(price * 100)),
                            actor=actor_name(),
                        )
                        flash("ok small", f"Price for {price_sku} set to ₹{price:,.2f}.")
                        st.rerun()
                    except Exception as exc:  # noqa: BLE001
                        st.markdown(
                            f'<div class="vm-note bad small">{esc(exc)}</div>', unsafe_allow_html=True
                        )
        with new_col:
            with st.form("new_sku_form", border=False, clear_on_submit=True):
                new_sku = st.text_input("New SKU code", placeholder="P011")
                new_name = st.text_input("Product name", placeholder="Amul Butter 500g")
                new_price = st.number_input("Price in ₹", min_value=1.0, step=1.0, value=100.0, format="%.2f")
                new_stock = st.number_input("Opening stock", min_value=0, step=1, value=0)
                new_pack = st.text_input("Pack size (optional)", placeholder="500g")
                created = st.form_submit_button("Add SKU")
            if created:
                try:
                    repositories.create_product(
                        db(),
                        business["id"],
                        sku=new_sku.strip().upper(),
                        name=new_name.strip(),
                        price_minor=int(round(new_price * 100)),
                        stock_qty=int(new_stock),
                        pack_size=new_pack.strip() or None,
                        unit=(new_pack.strip()[-2:].lower() if new_pack.strip() else None),
                        actor=actor_name(),
                    )
                    flash("ok small", f"Added {new_sku.strip().upper()} to the live catalogue.")
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.markdown(
                        f'<div class="vm-note bad small">{esc(exc)}</div>', unsafe_allow_html=True
                    )

    with alias_tab:
        if options:
            with st.form("alias_form", border=False, clear_on_submit=True):
                alias_sku = st.selectbox(
                    "Product", list(options), format_func=lambda k: options[k], key="alias_sku"
                )
                alias_text = st.text_input("Local name", placeholder="vennai, makhan, நெய்…")
                alias_lang = st.selectbox("Language", ["ta", "ta-en", "hi", "en"])
                alias_saved = st.form_submit_button("Teach the desk")
            if alias_saved:
                try:
                    repositories.save_alias(
                        db(),
                        business["id"],
                        alias_sku,
                        alias_text,
                        language=alias_lang,
                        actor=actor_name(),
                    )
                    flash(
                        "ok small",
                        f"'{alias_text.strip().lower()}' now points at {alias_sku}. "
                        "It becomes decisive only when the message also carries a quantity, unit or another word.",
                    )
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.markdown(
                        f'<div class="vm-note bad small">{esc(exc)}</div>', unsafe_allow_html=True
                    )
        st.markdown(
            '<div class="vm-pnote">Taught names are stored in SQLite and merged with the '
            "hand-authored alias table on every match.</div>",
            unsafe_allow_html=True,
        )

    movements = repositories.list_stock_movements(db(), business["id"], limit=15)
    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Stock ledger</span>'
        '<span class="vm-section-s">Every change to stock, newest first</span></div>',
        unsafe_allow_html=True,
    )
    with st.container(key="card_ledger"):
        if movements:
            body = "".join(
                f"<tr><td class='muted'>{esc(row['created_at'][5:16].replace('T', ' '))}</td>"
                f"<td class='sku'>{esc(row['sku'])}</td>"
                f"<td>{esc(row['name'])}</td>"
                f"<td class='r'>{row['delta']:+d}</td>"
                f"<td class='r mono'>{row['balance_after']}</td>"
                f"<td class='muted'>{esc(row['reason'])}</td>"
                f"<td class='muted'>{esc(row['note'] or '—')}</td></tr>"
                for row in movements
            )
            st.markdown(
                f"<table class='vm-table'><thead><tr><th>Time</th><th>SKU</th><th>Product</th>"
                f"<th class='r'>Change</th><th class='r'>Balance</th><th>Reason</th>"
                f"<th>Note</th></tr></thead><tbody>{body}</tbody></table>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="vm-empty sm"><div class="t">No stock movements yet</div>'
                '<div class="d">Receive stock or approve an order and the ledger starts here.</div></div>',
                unsafe_allow_html=True,
            )


def orders_csv(orders: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["order_id", "created_at", "status", "customer", "total_rupees", "message", "lines"]
    )
    names = customer_names()
    for order in orders:
        writer.writerow(
            [
                order["id"],
                order["created_at"],
                order["status"],
                names.get(int(order["customer_id"]), "Walk-in") if order.get("customer_id") else "Walk-in",
                round((order["total_minor"] or 0) / 100, 2),
                order["raw_message"],
                len(order.get("items") or []),
            ]
        )
    return buffer.getvalue()


def render_order_ops(orders: list[dict], business: dict) -> None:
    if not orders:
        st.markdown(
            '<div class="vm-empty sm"><div class="t">No orders match that filter</div>'
            '<div class="d">Clear the search or choose another status.</div></div>',
            unsafe_allow_html=True,
        )
        return

    names = customer_names()
    product_names = {p["row_id"]: p["name"] for p in catalogue_rows()}
    for order in orders[:25]:
        label, tone = status_badge(to_legacy(order["status"]))
        customer = names.get(int(order["customer_id"]), "Walk-in") if order.get("customer_id") else "Walk-in"
        total = inr(order["total_minor"] / 100) if order.get("total_minor") is not None else "—"
        title = (
            f"#{order['id']} · {order['created_at'][:16].replace('T', ' ')} · "
            f"{label} · {total}"
        )
        with st.expander(title):
            lines = order.get("items") or []
            body = "".join(
                f"<tr><td>{esc(product_names.get(int(item['product_id']), item['raw_name']) if item.get('product_id') else item['raw_name'])}"
                f"<div class='vm-act-m'>{esc(item['raw_name'])}</div></td>"
                f"<td class='r'>{int(item['requested_qty'] or 0)}</td>"
                f"<td class='r'>{item['approved_qty'] if item['approved_qty'] is not None else '—'}</td>"
                f"<td class='r mono'>{inr((item['unit_price_minor'] or 0) / 100) if item['unit_price_minor'] is not None else '—'}</td>"
                f"<td class='r mono'>{inr((item['line_total_minor'] or 0) / 100) if item['line_total_minor'] is not None else '—'}</td></tr>"
                for item in lines
            )
            st.markdown(
                f"<table class='vm-table'><thead><tr><th>Product</th><th class='r'>Asked</th>"
                f"<th class='r'>Approved</th><th class='r'>Rate</th><th class='r'>Line</th></tr></thead>"
                f"<tbody>{body}</tbody></table>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="vm-pnote">Customer: <b>{esc(customer)}</b> · Message: '
                f'"{esc(order["raw_message"])}" · {esc(order.get("hold_reason") or "no hold reason")}</div>',
                unsafe_allow_html=True,
            )

            action_col, cancel_col = st.columns([1, 1.2], gap="large")
            with action_col:
                if order["status"] == "COMPLETED":
                    st.download_button(
                        "Download bill",
                        data=invoice_html(db(), order, business, customer),
                        file_name=f"bill-order-{order['id']}.html",
                        mime="text/html",
                        key=f"bill_{order['id']}",
                        width="stretch",
                    )
                else:
                    st.markdown(
                        '<div class="vm-pnote">A bill is available once the order is completed.</div>',
                        unsafe_allow_html=True,
                    )
            with cancel_col:
                if order["status"] == "COMPLETED":
                    with st.form(f"cancel_form_{order['id']}", border=False):
                        note = st.text_input(
                            "Cancellation reason", key=f"cancel_note_{order['id']}"
                        )
                        confirmed = st.checkbox(
                            "Return this stock and mark the order cancelled",
                            key=f"cancel_ok_{order['id']}",
                        )
                        cancelled = st.form_submit_button("Cancel order")
                    if cancelled:
                        if not confirmed:
                            st.markdown(
                                '<div class="vm-note warn small">Tick the confirmation box first.</div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            try:
                                verification = approval_service.cancel(
                                    db(), order["id"], note=note or None, actor=actor_name()
                                )
                                flash(
                                    "ok small" if verification.verified else "bad small",
                                    f"{verification.message} Stock now — "
                                    + (
                                        ", ".join(
                                            f"{sku}: {qty}"
                                            for sku, qty in verification.stock_after.items()
                                        )
                                        or "unchanged"
                                    ),
                                )
                                st.rerun()
                            except Exception as exc:  # noqa: BLE001
                                st.markdown(
                                    f'<div class="vm-note bad small">{esc(exc)}</div>',
                                    unsafe_allow_html=True,
                                )


def view_history() -> None:
    stats = kpi_counts()
    business = current_business()
    render_header(
        "Order history",
        "Order history",
        "Every order stored in the local database, newest first, including holds, rejects and "
        "cancellations. A completed order can be cancelled and its stock returned.",
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    orders = repositories.list_orders(db(), business["id"], limit=100)
    with st.container(key="card_catalogue"):
        st.markdown(
            '<div class="vm-chead"><div><div class="vm-eyebrow">Stored orders</div>'
            f'<div class="vm-ptitle">{stats["orders_total"]} orders</div></div>'
            f'<span class="vm-pill amber">{stats["pending"]} pending</span></div>'
            '<div class="vm-pnote">Status is the stored state, not a session copy. Filter and '
            "export the same rows you see.</div>",
            unsafe_allow_html=True,
        )
        filter_col, search_col = st.columns([1, 1.6], gap="large")
        with filter_col:
            status_filter = st.selectbox(
                "Status",
                [
                    "All",
                    "AWAITING_HUMAN_APPROVAL",
                    "ON_HOLD",
                    "NEEDS_CLARIFICATION",
                    "COMPLETED",
                    "REJECTED",
                    "CANCELLED",
                ],
                key="history_status",
                format_func=lambda s: s.replace("_", " ").title(),
            )
        with search_col:
            search = st.text_input(
                "Search message", key="history_search", placeholder="Product, customer words…"
            )

        filtered = [
            order
            for order in orders
            if (status_filter == "All" or to_legacy(order["status"]) == status_filter)
            and (not search.strip() or search.strip().lower() in (order["raw_message"] or "").lower())
        ]
        st.download_button(
            "Download these orders as CSV",
            data=orders_csv(filtered),
            file_name="vyapaarmate-orders.csv",
            mime="text/csv",
            key="orders_csv",
            width="stretch",
        )
        render_history(order_views(filtered))

    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Order actions</span>'
        '<span class="vm-section-s">Bills and stock-returning cancellations</span></div>',
        unsafe_allow_html=True,
    )
    render_order_ops(filtered, business)


def view_customers() -> None:
    render_header(
        "Customers",
        "Customers and credit",
        "Demo customer records with credit limits and customer-specific prices, plus the "
        "payments ledger that moves the outstanding balance.",
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    customers = list_customers(db())
    if not customers:
        st.markdown(
            '<div class="vm-empty"><div class="t">No customers seeded</div>'
            '<div class="d">Run the app once to seed the demo business.</div></div>',
            unsafe_allow_html=True,
        )
        return

    body = ""
    for customer in customers:
        prices = customer["prices_paise"]
        price_text = ", ".join(f"{sku}: ₹{value / 100:,.0f}" for sku, value in prices.items()) or "catalogue"
        limit = customer["credit_limit_paise"]
        available = max(0, limit - customer["unpaid_paise"])
        body += (
            f"<tr><td class='sku'>{esc(customer['key'])}</td>"
            f"<td>{esc(customer['name'])}</td>"
            f"<td class='muted'>{esc(customer['language'])}</td>"
            f"<td class='r'>{'cash only' if limit <= 0 else inr(limit / 100)}</td>"
            f"<td class='r'>{inr(customer['unpaid_paise'] / 100)}</td>"
            f"<td class='r muted'>{'—' if limit <= 0 else inr(available / 100)}</td>"
            f"<td class='r muted'>{esc(price_text)}</td></tr>"
        )
    st.markdown(
        f"""
<table class="vm-table">
  <thead><tr><th>Key</th><th>Customer</th><th>Language</th><th class="r">Credit limit</th>
  <th class="r">Unpaid</th><th class="r">Available</th><th class="r">Special price</th></tr></thead>
  <tbody>{body}</tbody>
</table>
<div class="vm-pnote">Demo fixtures · credit rules are enforced by deterministic code, not by the model.</div>
""",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Credit operations</span>'
        '<span class="vm-section-s">A payment is a ledger row; outstanding never goes below zero</span></div>',
        unsafe_allow_html=True,
    )
    payment_col, customer_col = st.columns([1, 1.2], gap="large")
    with payment_col:
        with st.container(key="card_payment"):
            st.markdown(
                '<div class="vm-eyebrow">Record payment</div>'
                '<div class="vm-pnote">Applied to the outstanding balance immediately.</div>',
                unsafe_allow_html=True,
            )
            keys = {c["key"]: f"{c['name']} · ₹{c['unpaid_paise'] / 100:,.0f} due" for c in customers}
            with st.form("payment_form", border=False, clear_on_submit=True):
                pay_key = st.selectbox("Customer", list(keys), format_func=lambda k: keys[k])
                amount = st.number_input(
                    "Amount in ₹", min_value=1.0, step=1.0, value=100.0, format="%.2f"
                )
                method = st.selectbox("Method", ["cash", "upi", "bank", "cheque"])
                reference = st.text_input("Reference (optional)", placeholder="UPI ref, cheque no…")
                paid = st.form_submit_button("Record payment", type="primary")
            if paid:
                try:
                    result = repositories.record_payment(
                        db(),
                        current_business()["id"],
                        pay_key,
                        int(round(amount * 100)),
                        method=method,
                        reference=reference or None,
                        actor=actor_name(),
                    )
                    flash(
                        "ok small",
                        f"₹{result['amount_minor'] / 100:,.2f} received from {result['customer']}. "
                        f"Outstanding is now ₹{result['balance_after_minor'] / 100:,.2f}.",
                    )
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.markdown(
                        f'<div class="vm-note bad small">{esc(exc)}</div>', unsafe_allow_html=True
                    )

        payments = repositories.list_payments(db(), current_business()["id"], limit=10)
        if payments:
            rows = "".join(
                f"<tr><td class='muted'>{esc(row['created_at'][:10])}</td>"
                f"<td>{esc(row['customer_name'])}</td>"
                f"<td class='r mono'>{inr(row['amount_minor'] / 100)}</td>"
                f"<td class='muted'>{esc(row['method'])}</td>"
                f"<td class='r muted'>{inr(row['balance_after_minor'] / 100)}</td></tr>"
                for row in payments
            )
            st.markdown(
                f"<table class='vm-table'><thead><tr><th>Date</th><th>Customer</th>"
                f"<th class='r'>Amount</th><th>Method</th><th class='r'>Balance after</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>",
                unsafe_allow_html=True,
            )

    with customer_col:
        with st.container(key="card_customer"):
            st.markdown(
                '<div class="vm-eyebrow">Add or update customer</div>'
                '<div class="vm-pnote">Updating an existing key changes the name and credit limit; '
                "the outstanding balance is untouched. A limit of 0 means cash only.</div>",
                unsafe_allow_html=True,
            )
            with st.form("customer_form", border=False, clear_on_submit=True):
                cust_key = st.text_input("Customer key", placeholder="C004")
                cust_name = st.text_input("Name", placeholder="Meena Stores")
                cust_lang = st.selectbox("Language", ["ta", "ta-en", "hi", "en"])
                limit = st.number_input(
                    "Credit limit in ₹", min_value=0.0, step=100.0, value=0.0, format="%.2f"
                )
                saved_customer = st.form_submit_button("Save customer")
            if saved_customer:
                try:
                    repositories.save_customer(
                        db(),
                        current_business()["id"],
                        key=cust_key,
                        name=cust_name,
                        language=cust_lang,
                        credit_limit_minor=int(round(limit * 100)),
                        actor=actor_name(),
                    )
                    flash("ok small", f"Saved customer {cust_key.strip().upper()}.")
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.markdown(
                        f'<div class="vm-note bad small">{esc(exc)}</div>', unsafe_allow_html=True
                    )


def view_reports() -> None:
    business = current_business()
    totals = repositories.completed_totals(db(), business["id"])
    render_header(
        "Reports",
        "Sales and exposure",
        "Completed-order revenue, units sold, stock value and customer credit, all read from "
        "the same SQLite database the desk writes.",
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    stats = repositories.kpis(db(), business["id"])
    exposed = sum(int(row["unpaid_minor"]) for row in repositories.credit_exposure(db(), business["id"]))
    cards = "".join(
        [
            kpi_card(ICON_BOX, "em", "Completed revenue", inr(totals["revenue_minor"] / 100), f"{totals['orders']} completed orders"),
            kpi_card(ICON_STACK, "teal", "Units sold", str(totals["units"]), "approved quantities only"),
            kpi_card(ICON_ORDER, "amber", "Stock value", inr(repositories.stock_value_minor(db(), business["id"]) / 100), "price × live stock"),
            kpi_card(ICON_CLOCK, "rose", "Credit outstanding", inr(exposed / 100), f"{stats['on_hold']} orders on hold"),
        ]
    )
    st.markdown(f'<div class="vm-kpis">{cards}</div>', unsafe_allow_html=True)
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    sales = repositories.sales_by_product(db(), business["id"])
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        with st.container(key="card_sales"):
            st.markdown(
                '<div class="vm-chead"><div><div class="vm-eyebrow">Sales by product</div>'
                f'<div class="vm-ptitle">{len(sales)} SKUs sold</div></div></div>'
                '<div class="vm-pnote">Completed orders only; a cancelled order is excluded.</div>',
                unsafe_allow_html=True,
            )
            if sales:
                rows = "".join(
                    f"<tr><td class='sku'>{esc(row['sku'])}</td><td>{esc(row['name'])}</td>"
                    f"<td class='r'>{int(row['units'] or 0)}</td>"
                    f"<td class='r mono'>{inr((row['revenue_minor'] or 0) / 100)}</td></tr>"
                    for row in sales
                )
                st.markdown(
                    f"<table class='vm-table'><thead><tr><th>SKU</th><th>Product</th>"
                    f"<th class='r'>Units</th><th class='r'>Revenue</th></tr></thead>"
                    f"<tbody>{rows}</tbody></table>",
                    unsafe_allow_html=True,
                )
                buffer = io.StringIO()
                writer = csv.writer(buffer)
                writer.writerow(["sku", "product", "units", "revenue_rupees"])
                for row in sales:
                    writer.writerow([row["sku"], row["name"], row["units"], round((row["revenue_minor"] or 0) / 100, 2)])
                st.download_button(
                    "Download sales CSV",
                    data=buffer.getvalue(),
                    file_name="vyapaarmate-sales.csv",
                    mime="text/csv",
                    key="sales_csv",
                    width="stretch",
                )
            else:
                st.markdown(
                    '<div class="vm-empty sm"><div class="t">Nothing sold yet</div>'
                    '<div class="d">Approve an order and its revenue appears here.</div></div>',
                    unsafe_allow_html=True,
                )
    with right:
        with st.container(key="card_activity"):
            exposure = repositories.credit_exposure(db(), business["id"])
            st.markdown(
                '<div class="vm-eyebrow">Credit exposure</div>'
                '<div class="vm-ptitle">Outstanding by customer</div>'
                '<div class="vm-pnote">Unpaid balances the credit rule checks before every order.</div>',
                unsafe_allow_html=True,
            )
            rows = "".join(
                f"<div class='vm-act-row'><div><div class='vm-act-q'>{esc(row['name'])}</div>"
                f"<div class='vm-act-m'>{esc(row['key'])} · limit {inr((row['credit_limit_minor'] or 0) / 100)}</div></div>"
                f"<div class='vm-act-r'><span class='vm-act-amt'>{inr((row['unpaid_minor'] or 0) / 100)}</span></div></div>"
                for row in exposure
            )
            st.markdown(f'<div class="vm-act">{rows}</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="vm-section"><span class="vm-section-t">Recent stock movements</span>'
        '<span class="vm-section-s">Every ledger row, newest first</span></div>',
        unsafe_allow_html=True,
    )
    movements = repositories.list_stock_movements(db(), business["id"], limit=20)
    with st.container(key="card_ledger"):
        if movements:
            rows = "".join(
                f"<tr><td class='muted'>{esc(row['created_at'][5:16].replace('T', ' '))}</td>"
                f"<td class='sku'>{esc(row['sku'])}</td><td>{esc(row['name'])}</td>"
                f"<td class='r'>{row['delta']:+d}</td><td class='r mono'>{row['balance_after']}</td>"
                f"<td class='muted'>{esc(row['reason'])}</td></tr>"
                for row in movements
            )
            st.markdown(
                f"<table class='vm-table'><thead><tr><th>Time</th><th>SKU</th><th>Product</th>"
                f"<th class='r'>Change</th><th class='r'>Balance</th><th>Reason</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="vm-empty sm"><div class="t">No stock movements yet</div>'
                '<div class="d">Receive stock or approve an order to start the ledger.</div></div>',
                unsafe_allow_html=True,
            )


def view_trust() -> None:
    render_header(
        "Trust & activity",
        "Trust and activity",
        "Guardrail outcomes, the append-only audit trail and every approval, read straight from "
        "the local database.",
    )
    render_kpis()
    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    audit_col, approval_col = st.columns([1.4, 1], gap="large")
    with audit_col:
        with st.container(key="card_catalogue"):
            events = repositories.list_audit(db(), limit=25)
            rows = "".join(
                f"<tr><td class='muted'>{esc(event['created_at'][11:19])}</td>"
                f"<td>{esc(event['action'])}</td>"
                f"<td class='muted'>{esc(event['entity'] or '—')}</td>"
                f"<td>{esc(event['actor'])}</td></tr>"
                for event in events
            )
            st.markdown(
                '<div class="vm-chead"><div><div class="vm-eyebrow">Audit trail</div>'
                f'<div class="vm-ptitle">{len(events)} events</div></div></div>'
                '<div class="vm-pnote">Append-only record of every prepare, approval and '
                "rejection.</div>",
                unsafe_allow_html=True,
            )
            if events:
                st.markdown(
                    f"<table class='vm-table'><thead><tr><th>Time</th><th>Action</th>"
                    f"<th>Entity</th><th>Actor</th></tr></thead><tbody>{rows}</tbody></table>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="vm-empty sm"><div class="t">No audit events yet</div>'
                    '<div class="d">Prepare an order and the trail starts here.</div></div>',
                    unsafe_allow_html=True,
                )

    with approval_col:
        with st.container(key="card_activity"):
            approvals = repositories.list_approvals(db(), limit=10)
            rows = "".join(
                f"<div class='vm-act-row'><div><div class='vm-act-q'>Order #{row['order_id']} · "
                f"{esc(row['decision'])}</div><div class='vm-act-m'>"
                f"{esc(row['created_at'][11:19])} · {esc(row['actor'] or 'owner')}</div></div>"
                f"<div class='vm-act-r'><span class='vm-pill {'green' if row['decision'] == 'approved' else 'red'}'>"
                f"{esc(row['decision'])}</span></div></div>"
                for row in approvals
            )
            st.markdown(
                '<div class="vm-chead"><div><div class="vm-eyebrow">Approvals</div>'
                f'<div class="vm-ptitle">{len(approvals)} decisions</div></div></div>'
                '<div class="vm-pnote">Only these decisions can move stock.</div>',
                unsafe_allow_html=True,
            )
            if approvals:
                st.markdown(f'<div class="vm-act">{rows}</div>', unsafe_allow_html=True)
            else:
                st.markdown(
                    '<div class="vm-empty sm"><div class="t">No approvals yet</div>'
                    '<div class="d">Approve an order to commit stock.</div></div>',
                    unsafe_allow_html=True,
                )

        st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
        with st.container(key="card_insight"):
            speech = speech_status() if speech_status else None
            ocr = ocr_status() if ocr_status else None
            st.markdown(
                '<div class="vm-eyebrow">Integrations</div>'
                '<div class="vm-ptitle">What is real today</div>'
                f'<div class="vm-note small"><b>SIE:</b> {esc(SIE_MODEL or "unavailable")} — real '
                "retrieval, latency recorded per call.<br>"
                f'<b>Speech:</b> {"available" if speech and speech.available else "blocked"} — '
                f'{esc(speech.reason if speech else "unavailable")}<br>'
                f'<b>OCR:</b> {"available" if ocr and ocr.available else "blocked"} — '
                f'{esc(ocr.reason if ocr else "unavailable")}<br>'
                "<b>WhatsApp:</b> not connected — replies are drafts to copy.</div>",
                unsafe_allow_html=True,
            )


# --------------------------------------------------------------------------- page


def _login_error(message: str) -> None:
    st.markdown(
        f'<div class="vm-note bad small">{esc(message)}</div>', unsafe_allow_html=True
    )


def render_setup_form() -> None:
    st.markdown(
        '<div class="vm-hint">First run: create the owner account.</div>',
        unsafe_allow_html=True,
    )
    with st.form("owner_setup"):
        name = st.text_input("Your name", value="Owner")
        email = st.text_input("Email", value="owner@local")
        password = st.text_input(
            "Password", type="password", help="At least 8 characters."
        )
        confirm = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button(
            "Create owner account", type="primary", width="stretch"
        )
    if not submitted:
        return
    if password != confirm:
        _login_error("The two passwords do not match.")
        return
    try:
        result = auth_service.create_owner(
            db(), email=email, password=password, name=name
        )
    except Exception as exc:  # noqa: BLE001
        _login_error(str(exc))
        return
    st.session_state["session_token"] = result["token"]
    st.rerun()


def render_signin_form() -> None:
    with st.form("sign_in"):
        email = st.text_input("Email", value="owner@local")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
    if not submitted:
        return
    try:
        result = auth_service.login(db(), email=email, password=password)
    except Exception as exc:  # noqa: BLE001
        _login_error(str(exc))
        return
    st.session_state["session_token"] = result["token"]
    st.rerun()


def render_login() -> None:
    _, middle, _ = st.columns([1, 1.2, 1], gap="large")
    with middle:
        st.markdown(
            '<div class="vm-side-brand" style="margin-bottom:18px">'
            '<div class="vm-mark">व</div><div>'
            '<div class="vm-word">VyapaarMate</div>'
            '<div class="vm-word-sub">Order desk · kirana &amp; FMCG</div>'
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="vm-eyebrow">Sign in</div>'
            '<div class="vm-ptitle">Open the order desk</div>'
            '<div class="vm-pnote">This desk reads and writes the SQLite database on '
            "this machine. Only signed-in staff can use it.</div>",
            unsafe_allow_html=True,
        )
        if auth_service.setup_required(db()):
            render_setup_form()
        else:
            render_signin_form()


def require_login() -> bool:
    token = st.session_state.get("session_token")
    session = auth_service.resolve(db(), token) if token else None
    if session is None:
        st.session_state.pop("session", None)
        render_login()
        return False
    st.session_state["session"] = session
    return True


def main() -> None:
    init_state()
    st.markdown(CSS, unsafe_allow_html=True)
    ensure_seeded(db())

    if not require_login():
        return

    page = render_sidebar()
    render_flash()

    if page == "Dashboard":
        view_dashboard()
    elif page == "New order":
        view_new_order()
    elif page == "Product catalogue":
        view_catalogue()
    elif page == "Customers":
        view_customers()
    elif page == "Order history":
        view_history()
    elif page == "Reports":
        view_reports()
    else:
        view_trust()

    st.markdown(
        f'<div class="vm-foot"><span>VyapaarMate · Infer-a-Thon 2026 · Superlinked SIE</span>'
        f'<span>Matcher: {esc(SIE_MODEL or "unavailable")} · '
        "Engine: order_engine.prepare_order · Approve: core.approval.commit</span></div>",
        unsafe_allow_html=True,
    )


main()
