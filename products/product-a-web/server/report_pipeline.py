"""Report generation → validation → PDF → email delivery pipeline (order state machine)."""

from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import order_store
import report_content
import report_mail
import report_pdf
import report_render

REPORT_VERSION = "facts-v1"


def public_base_url() -> str:
    return (os.environ.get("PRODUCT_A_PUBLIC_BASE_URL") or "http://127.0.0.1:8711").rstrip("/")


def process_paid_order(order_id: str) -> None:
    """Generate the PDF for a PAID order, then attempt delivery. Called in a background thread or test."""
    order = order_store.get_order(order_id)
    if not order:
        return
    if order["state"] not in ("PAID", "GENERATION_FAILED"):
        return
    try:
        order_store.update_order(order_id, state="GENERATING", last_error=None,
                                 history_note="report generation started")
        birth_details = json.loads(order["birth_json"])
        chart = report_content.compute_chart(
            gateway_url=os.environ.get("ENGINE_GATEWAY_URL", "http://127.0.0.1:8710"),
            birth_details=birth_details,
            gender=order["gender"],
            year=int(order["report_year"]),
        )
        model = report_content.build_model(
            chart=chart, order_id=order_id, report_year=int(order["report_year"]),
            locale=order["locale"], email_masked=order_store.mask_email(order["email"]),
        )
        report_content.validate_model(model)
        order_store.update_order(order_id, state="VALIDATING", history_note="model validated")
        html_text = report_render.render_report_html(model)
        out_path = order_store.reports_dir() / f"{order_id}.pdf"
        report_pdf.render_pdf(html_text, out_path)
        token = secrets.token_urlsafe(24)
        expires = time.time() + order_store.link_ttl_seconds()
        order_store.update_order(
            order_id, state="READY", report_path=str(out_path), report_version=REPORT_VERSION,
            download_token=token, download_expires_at=expires, delivery_status="PENDING",
            history_note="pdf rendered and validated (BASIC_VALIDATED facts)",
        )
    except Exception as exc:  # fail closed: never mark READY on partial data
        order_store.update_order(
            order_id, state="GENERATION_FAILED",
            last_error=f"{type(exc).__name__}: {exc}"[:600],
            delivery_status="NOT_STARTED",
            history_note="report generation failed",
        )
        return
    attempt_delivery(order_id)


def attempt_delivery(order_id: str) -> dict | None:
    """Send (or retry sending) the delivery email. State: READY/DELIVERY_FAILED -> SENDING -> DELIVERED/..."""
    order = order_store.get_order(order_id)
    if not order:
        return None
    if order["state"] == "DELIVERED":
        return order
    if order["state"] not in ("READY", "DELIVERY_FAILED"):
        raise ValueError(f"order state {order['state']} cannot be delivered")
    token = order.get("download_token")
    if not order.get("report_path") or not token:
        raise ValueError("report is not generated yet")
    url = f"{public_base_url()}/v1/reports/{order_id}/download?token={token}"
    exp = order.get("download_expires_at")
    expires_text = datetime.fromtimestamp(exp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if exp else "—"
    attempts = int(order.get("delivery_attempts") or 0) + 1
    order_store.update_order(
        order_id, state="SENDING", delivery_status="SENDING", delivery_attempts=attempts,
        history_note="delivery attempt sent to mail client",
    )
    try:
        report_mail.deliver(
            to_email=order["email"], order_id=order_id, report_year=int(order["report_year"]),
            locale=order["locale"], download_url=url, expires_text=expires_text,
            pdf_path=order.get("report_path"),
        )
    except report_mail.DeliveryNotConfigured as exc:
        order_store.update_order(
            order_id, state="READY", delivery_status="NOT_CONFIGURED",
            delivery_last_error=str(exc)[:400],
            history_note="email delivery not configured; report remains READY and retryable",
        )
    except report_mail.DeliveryError as exc:
        order_store.update_order(
            order_id, state="DELIVERY_FAILED", delivery_status="FAILED",
            delivery_last_error=str(exc)[:400],
            history_note="email delivery failed; retry available",
        )
    else:
        order_store.update_order(
            order_id, state="DELIVERED", delivery_status="DELIVERED",
            delivery_last_error=None, history_note="email accepted by SMTP provider",
        )
    return order_store.get_order(order_id)


def report_file_for_download(order_id: str, token: str) -> tuple[Path | None, str]:
    """Return (path, reason). reason is '' on success."""
    order = order_store.get_order(order_id)
    if not order:
        return None, "order_not_found"
    if order["state"] not in ("READY", "SENDING", "DELIVERED", "DELIVERY_FAILED"):
        return None, "report_not_ready"
    if not token or not order.get("download_token") or not secrets.compare_digest(token, order["download_token"]):
        return None, "invalid_token"
    exp = order.get("download_expires_at")
    if not exp or exp <= time.time():
        return None, "link_expired"
    path = Path(order.get("report_path") or "")
    if not path.is_file():
        return None, "report_file_missing"
    return path, ""