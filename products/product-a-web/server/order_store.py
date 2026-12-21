"""Order, payment-placeholder and delivery state store for the report website.

Storage is a local SQLite file under PRODUCT_A_DATA_DIR (default ~/.local/share/liorin-a),
created with 0700 directory / 0600 file permissions.  It is a single-tenant prototype
store on the loopback-only product backend; no logs contain birth data.

Payment is intentionally reserved: PAYMENT_PROVIDER unset -> orders stop in
PENDING_PAYMENT with payment.status = NOT_CONFIGURED.  Setting PAYMENT_PROVIDER=dev is an
explicit local-prototype bypass used only for verification; it never charges anything and
marks the order with provider "dev-prototype".
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

STATES = (
    "DRAFT", "PENDING_PAYMENT", "PAID", "GENERATING", "VALIDATING", "READY", "SENDING",
    "DELIVERED", "PAYMENT_FAILED", "GENERATION_FAILED", "REVIEW_REQUIRED",
    "DELIVERY_FAILED", "REFUNDED", "CANCELLED",
)

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def data_dir() -> Path:
    d = Path(os.environ.get("PRODUCT_A_DATA_DIR", "~/.local/share/liorin-a")).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def reports_dir() -> Path:
    d = data_dir() / "reports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def outbox_dir() -> Path:
    d = data_dir() / "outbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _db_path() -> Path:
    p = data_dir() / "orders.sqlite3"
    return p


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        os.chmod(_db_path(), 0o600)
    except OSError:
        pass
    return conn


_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
  order_id TEXT PRIMARY KEY,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  state TEXT NOT NULL,
  email TEXT NOT NULL,
  locale TEXT NOT NULL DEFAULT 'en',
  report_year INTEGER NOT NULL,
  birth_json TEXT NOT NULL,
  gender TEXT NOT NULL,
  idempotency_key TEXT UNIQUE,
  payment_provider TEXT,
  payment_status TEXT,
  payment_note TEXT,
  report_path TEXT,
  report_version TEXT,
  download_token TEXT,
  download_expires_at REAL,
  delivery_status TEXT,
  delivery_attempts INTEGER NOT NULL DEFAULT 0,
  delivery_last_error TEXT,
  history_json TEXT NOT NULL DEFAULT '[]',
  last_error TEXT
)
"""


def init() -> None:
    with _connect() as conn:
        conn.execute(_SCHEMA)


def _now() -> float:
    return time.time()


def iso(ts: float | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return "—"
    local, domain = email.split("@", 1)
    head = local[:1] if local else ""
    return f"{head}***@{domain}"


def provider_mode() -> str:
    raw = os.environ.get("PAYMENT_PROVIDER", "unconfigured").strip().lower()
    return "dev" if raw == "dev" else "unconfigured"


def _append_history(history: list, state: str, note: str = "") -> list:
    history = list(history or [])
    history.append({"state": state, "at": iso(_now()), "note": note})
    return history


def create_order(*, email: str, locale: str, report_year: int, birth_details: dict, gender: str,
                 idempotency_key: str | None) -> tuple[dict, bool]:
    """Create (or return existing idempotent) order. Returns (row_dict, created)."""
    if not _EMAIL_RE.match(email or ""):
        raise ValueError("invalid email")
    init()
    now = _now()
    mode = provider_mode()
    if mode == "dev":
        provider, pay_status, pay_note = "dev-prototype", "BYPASSED", "Local prototype bypass only; no charge was made."
        state = "PAID"
    else:
        provider, pay_status, pay_note = None, "NOT_CONFIGURED", "Payment integration is reserved and not configured yet; no charge was made."
        state = "PENDING_PAYMENT"
    with _connect() as conn:
        if idempotency_key:
            row = conn.execute("SELECT * FROM orders WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
            if row:
                return dict(row), False
        order_id = "ord_" + secrets.token_urlsafe(18)
        history = _append_history([], state, "order created")
        try:
            conn.execute(
                """INSERT INTO orders (order_id, created_at, updated_at, state, email, locale, report_year,
                   birth_json, gender, idempotency_key, payment_provider, payment_status, payment_note,
                   delivery_status, history_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (order_id, now, now, state, email, locale, report_year,
                 json.dumps(birth_details, ensure_ascii=False), gender, idempotency_key,
                 provider, pay_status, pay_note, "NOT_STARTED", json.dumps(history, ensure_ascii=False)),
            )
        except sqlite3.IntegrityError:
            row = conn.execute("SELECT * FROM orders WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
            if row:
                return dict(row), False
            raise
    return get_order(order_id), True


def get_order(order_id: str) -> dict | None:
    init()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return dict(row) if row else None


def update_order(order_id: str, *, history_note: str | None = None, **fields) -> dict | None:
    allowed = {
        "state", "payment_provider", "payment_status", "payment_note", "report_path", "report_version",
        "download_token", "download_expires_at", "delivery_status", "delivery_attempts",
        "delivery_last_error", "last_error",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return get_order(order_id)
    init()
    with _connect() as conn:
        row = conn.execute("SELECT history_json FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if not row:
            return None
        history = json.loads(row["history_json"] or "[]")
        if "state" in updates or history_note:
            history = _append_history(history, updates.get("state", "NOTE"), history_note or "")
        updates["history_json"] = json.dumps(history, ensure_ascii=False)
        updates["updated_at"] = _now()
        sets = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE orders SET {sets} WHERE order_id = ?", (*updates.values(), order_id))
    return get_order(order_id)


def link_ttl_seconds() -> int:
    try:
        hours = float(os.environ.get("PRODUCT_A_REPORT_LINK_TTL_HOURS", "168"))
    except ValueError:
        hours = 168.0
    return int(max(1.0, hours) * 3600)


def public_status(order: dict) -> dict:
    """Client-safe view: no birth details, masked email only."""
    state = order["state"]
    token = order.get("download_token")
    expires = order.get("download_expires_at")
    ready = state in ("READY", "SENDING", "DELIVERED", "DELIVERY_FAILED") and bool(order.get("report_path"))
    download_path = None
    if ready and token and expires and expires > _now():
        download_path = f"/v1/reports/{order['order_id']}/download?token={token}"
    payment = {
        "provider": order.get("payment_provider"),
        "status": order.get("payment_status") or "NOT_CONFIGURED",
        "note": order.get("payment_note") or "",
        "checkout_url": None,
        "amount_cents": None,
        "currency": None,
        "price_status": "TBC",
    }
    delivery = {
        "status": order.get("delivery_status") or "NOT_STARTED",
        "attempts": order.get("delivery_attempts") or 0,
        "last_error": order.get("delivery_last_error"),
    }
    next_action = _next_action(state, order, download_path is not None)
    return {
        "order_id": order["order_id"],
        "state": state,
        "created_at": iso(order.get("created_at")),
        "updated_at": iso(order.get("updated_at")),
        "report_year": order["report_year"],
        "locale": order["locale"],
        "email": mask_email(order["email"]),
        "payment": payment,
        "quotation": {"status": "TBC", "amount_cents": None, "currency": None,
                      "note": "Pricing awaits ADR-003; nothing was charged."},
        "delivery": delivery,
        "report": {
            "available": ready,
            "version": order.get("report_version"),
            "link_expires_at": iso(expires),
            "download_path": download_path,
        },
        "last_error": order.get("last_error"),
        "safe_next_action": next_action,
        "history": json.loads(order.get("history_json") or "[]"),
    }


def _next_action(state: str, order: dict, has_download: bool) -> str:
    if state == "PENDING_PAYMENT":
        return "payment_not_configured"
    if state == "PAID":
        return "wait_for_generation"
    if state in ("GENERATING", "VALIDATING", "SENDING"):
        return "wait"
    if state == "READY":
        if order.get("delivery_status") == "NOT_CONFIGURED":
            return "configure_smtp_then_retry_delivery"
        return "download_report"
    if state == "DELIVERED":
        return "download_report" if has_download else "delivered"
    if state == "DELIVERY_FAILED":
        return "retry_delivery"
    if state == "GENERATION_FAILED":
        return "generation_failed_contact_support"
    if state in ("PAYMENT_FAILED", "CANCELLED", "REFUNDED"):
        return "contact_support"
    return "wait"


def delete_order(order_id: str) -> bool:
    """Remove an order and its generated report files (privacy delete)."""
    init()
    row = get_order(order_id)
    if not row:
        return False
    for path in (row.get("report_path"),):
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
    for name in (f"{order_id}.eml",):
        try:
            (outbox_dir() / name).unlink(missing_ok=True)
        except OSError:
            pass
    with _connect() as conn:
        conn.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))
    return True