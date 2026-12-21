"""Product A backend (v0).

Owns the report website business boundary described in 04_后端_接口与数据契约.md:

  POST /v1/chart-sessions                 -> chart session (short lived, in-memory)
  GET  /v1/chart-sessions/{id}/bazi
  GET  /v1/chart-sessions/{id}/ziwei
  GET  /v1/chart-sessions/{id}/heluo?year=YYYY
  POST /v1/orders                         -> create order (payment reserved / placeholder)
  GET  /v1/orders/{id}/status             -> client-safe order status
  POST /v1/orders/{id}/delivery-retry     -> retry email delivery (READY / DELIVERY_FAILED)
  GET  /v1/reports/{id}/download?token=   -> expiring-link PDF download

The backend never calculates charts.  It validates input, mints sessions, proxies
the shared engine gateway, and (for a PAID order) orchestrates report facts -> PDF ->
email delivery.  Chart sessions are in-memory and never logged.  Orders (email +
birth input needed to regenerate the report) are stored locally in SQLite under
PRODUCT_A_DATA_DIR with 0700/0600 permissions; logs never include birth data.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import order_store
import report_mail
import report_pipeline

GATEWAY_URL = os.environ.get("ENGINE_GATEWAY_URL", "http://127.0.0.1:8710")
PORT = int(os.environ.get("PRODUCT_A_PORT", "8711"))
HOST = os.environ.get("PRODUCT_A_HOST", "127.0.0.1")
WEB_ROOT = Path(os.environ.get("PRODUCT_A_WEB_ROOT", Path(__file__).resolve().parent.parent))
SESSION_TTL = 30 * 60
MAX_SESSIONS = 2000
MAX_BODY = 256 * 1024

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
}
SYSTEMS = ("bazi", "ziwei", "heluo")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_SESSION_RE = re.compile(r"^/v1/chart-sessions/([A-Za-z0-9_-]{20,})/(bazi|ziwei|heluo)$")
_ORDER_STATUS_RE = re.compile(r"^/v1/orders/([A-Za-z0-9_-]{8,})/status$")
_ORDER_RETRY_RE = re.compile(r"^/v1/orders/([A-Za-z0-9_-]{8,})/delivery-retry$")
_REPORT_DOWNLOAD_RE = re.compile(r"^/v1/reports/([A-Za-z0-9_-]{8,})/download$")


class ClientError(Exception):
    def __init__(self, code: str, message: str, status: int = 422, field: str | None = None):
        super().__init__(message)
        self.code, self.message, self.status, self.field = code, message, status, field

    def body(self, correlation_id: str) -> dict:
        errors = [{"field": self.field, "message": self.message}] if self.field else []
        return {
            "code": self.code,
            "message": self.message,
            "correlation_id": correlation_id,
            "field_errors": errors,
            "retryable": False,
        }


def _gateway_call(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        GATEWAY_URL + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {"code": "gateway_error", "message": raw.decode("utf-8", "replace")[:200]}
        raise ClientError(body.get("code", "gateway_error"), body.get("message", "engine gateway rejected the input"), exc.code, body.get("field_errors", [{}])[0].get("field") if body.get("field_errors") else None) from exc
    except urllib.error.URLError as exc:
        raise ClientError("gateway_unavailable", "engine gateway is unreachable", 503) from exc


def _validate_session_payload(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ClientError("invalid_body", "body must be a JSON object", 400)
    birth = payload.get("birth_details")
    if not isinstance(birth, dict):
        raise ClientError("missing_field", "birth_details is required", field="birth_details")
    date_value = birth.get("date")
    if not isinstance(date_value, str) or not _DATE_RE.match(date_value):
        raise ClientError("invalid_date", "birth_details.date must be YYYY-MM-DD", field="birth_details.date")
    gender = payload.get("gender")
    if gender not in ("male", "female"):
        raise ClientError("invalid_gender", "gender must be male or female", field="gender")
    accuracy = birth.get("time_accuracy", "exact")
    if accuracy not in ("exact", "approx", "unknown"):
        raise ClientError("invalid_time_accuracy", "time_accuracy must be exact/approx/unknown", field="birth_details.time_accuracy")
    if accuracy != "unknown":
        time_value = birth.get("time")
        if not isinstance(time_value, str) or not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", time_value):
            raise ClientError("invalid_time", "birth_details.time must be HH:MM", field="birth_details.time")
    if not birth.get("location") and not (birth.get("latitude") is not None and birth.get("longitude") is not None):
        raise ClientError("missing_location", "birth_details.location or coordinates are required", field="birth_details.location")
    year = payload.get("year")
    if year is not None and (not isinstance(year, int) or isinstance(year, bool) or not 1900 <= year <= 2100):
        raise ClientError("invalid_year", "year must be 1900-2100", field="year")
    return payload


def _gateway_payload(payload: dict) -> dict:
    birth = payload["birth_details"]
    clean_birth = {
        "date": birth["date"],
        "time_accuracy": birth.get("time_accuracy", "exact"),
        "calendar": "solar",
        "timezone": birth.get("timezone"),
    }
    if birth.get("time"):
        clean_birth["time"] = birth["time"]
    if birth.get("latitude") is not None and birth.get("longitude") is not None:
        clean_birth["latitude"] = birth["latitude"]
        clean_birth["longitude"] = birth["longitude"]
    clean_birth["label"] = birth.get("location") or birth.get("label") or "GPS"
    return {
        "birth": clean_birth,
        "gender": payload["gender"],
        "systems": list(SYSTEMS),
        "year": payload.get("year") or time.localtime().tm_year,
    }


def _validate_order_payload(payload: Any, header_key: str | None) -> dict:
    if not isinstance(payload, dict):
        raise ClientError("invalid_body", "body must be a JSON object", 400)
    year = payload.get("report_year", payload.get("year"))
    check_birth = {"birth_details": payload.get("birth_details"), "gender": payload.get("gender"), "year": year}
    _validate_session_payload(check_birth)
    email = payload.get("email")
    if not isinstance(email, str) or len(email) > 254 or not _EMAIL_RE.match(email.strip()):
        raise ClientError("invalid_email", "a valid email address is required", field="email")
    email = email.strip()
    locale = payload.get("locale") if payload.get("locale") in ("en", "zh-Hans", "zh-Hant") else "en"
    consents = payload.get("consents")
    if not (isinstance(consents, dict) and consents.get("email") is True and consents.get("terms") is True):
        raise ClientError("consent_required", "both email and terms confirmations are required", field="consents")
    birth = payload["birth_details"]
    clean_birth = {
        "date": birth["date"], "time": birth.get("time") if birth.get("time_accuracy", "exact") != "unknown" else None,
        "time_accuracy": birth.get("time_accuracy", "exact"), "location": birth.get("location"),
        "timezone": birth.get("timezone"), "calendar": "solar",
    }
    if birth.get("latitude") is not None and birth.get("longitude") is not None:
        clean_birth["latitude"] = birth["latitude"]
        clean_birth["longitude"] = birth["longitude"]
    key = (header_key or payload.get("idempotency_key") or "").strip()[:120]
    if not key:
        basis = json.dumps({"email": email.lower(), "birth": clean_birth, "gender": payload["gender"],
                            "year": year or time.localtime().tm_year, "locale": locale}, sort_keys=True)
        key = "auto_" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:40]
    return {
        "email": email, "locale": locale, "report_year": int(year or time.localtime().tm_year),
        "birth_details": clean_birth, "gender": payload["gender"], "idempotency_key": key,
    }


class SessionStore:
    def __init__(self) -> None:
        self._items: dict[str, dict] = {}

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [k for k, v in self._items.items() if now - v["created"] > SESSION_TTL]
        for key in expired:
            self._items.pop(key, None)
        while len(self._items) > MAX_SESSIONS:
            oldest = min(self._items, key=lambda k: self._items[k]["created"])
            self._items.pop(oldest, None)

    def create(self, chart: dict, gateway_payload: dict) -> str:
        self._purge()
        sid = "cs_" + secrets.token_urlsafe(24)
        self._items[sid] = {"created": time.monotonic(), "chart": chart, "payload": gateway_payload}
        return sid

    def get(self, sid: str) -> dict | None:
        self._purge()
        item = self._items.get(sid)
        if item and time.monotonic() - item["created"] <= SESSION_TTL:
            return item
        self._items.pop(sid, None)
        return None


SESSIONS = SessionStore()


class Handler(BaseHTTPRequestHandler):
    server_version = "liorin-a-backend/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        raw_path = urlparse(self.path).path
        if raw_path.startswith("/v1/chart-sessions/"):
            logged_path = "/v1/chart-sessions"
        elif raw_path.startswith("/v1/orders/"):
            logged_path = re.sub(r"/v1/orders/[^/]+", "/v1/orders/{id}", raw_path)
        elif raw_path.startswith("/v1/reports/"):
            logged_path = re.sub(r"/v1/reports/[^/]+", "/v1/reports/{id}", raw_path)
        else:
            logged_path = raw_path
        print(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "method": self.command,
            "path": logged_path,
            "status": args[1] if len(args) > 1 else None,
        }), flush=True)

    def _json(self, status: int, payload: dict, correlation_id: str) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Correlation-Id", correlation_id)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ClientError("empty_body", "request body is required", 400)
        if length > MAX_BODY:
            raise ClientError("body_too_large", "request body too large", 413)
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ClientError("unsupported_media_type", "Content-Type must be application/json", 415)
        try:
            return json.loads(self.rfile.read(length))
        except json.JSONDecodeError as exc:
            raise ClientError("invalid_json", f"invalid JSON: {exc.msg}", 400) from exc

    def _serve_static(self, path: str) -> None:
        if path.startswith(("/server/", "/tests/")):
            self._json(404, {"code": "not_found", "message": "not found"}, uuid.uuid4().hex)
            return
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (WEB_ROOT / rel).resolve()
        if WEB_ROOT.resolve() not in target.parents and target != WEB_ROOT.resolve() / "index.html":
            self._json(404, {"code": "not_found", "message": "not found"}, uuid.uuid4().hex)
            return
        if not target.is_file():
            # client-side routes fall back to the app shell
            target = WEB_ROOT / "index.html"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        correlation_id = uuid.uuid4().hex
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/healthz":
            self._json(200, {"status": "ok", "gateway": GATEWAY_URL}, correlation_id)
            return
        if path == "/v1/capabilities":
            self._json(200, {
                "systems": {name: {"availability": "AVAILABLE", "release": "BASIC_VALIDATED"} for name in SYSTEMS},
                "calendar": ["solar"],
                "year_range": [1900, 2100],
                "payment": {"provider": order_store.provider_mode(), "status": "NOT_CONFIGURED" if order_store.provider_mode() == "unconfigured" else "DEV_BYPASS"},
                "email_delivery": {"configured": report_mail.smtp_config() is not None},
            }, correlation_id)
            return
        status_match = _ORDER_STATUS_RE.match(path)
        if status_match:
            order = order_store.get_order(status_match.group(1))
            if not order:
                self._json(404, ClientError("order_not_found", "order not found", 404).body(correlation_id), correlation_id)
                return
            self._json(200, order_store.public_status(order), correlation_id)
            return
        download_match = _REPORT_DOWNLOAD_RE.match(path)
        if download_match:
            order_id = download_match.group(1)
            token = parse_qs(parsed.query).get("token", [""])[0]
            pdf_path, reason = report_pipeline.report_file_for_download(order_id, token)
            if not pdf_path:
                http_status = {"order_not_found": 404, "report_file_missing": 404, "invalid_token": 403,
                               "link_expired": 410, "report_not_ready": 409}.get(reason, 400)
                messages = {
                    "order_not_found": "order not found", "report_file_missing": "report file is no longer available",
                    "invalid_token": "download token is invalid", "link_expired": "download link has expired",
                    "report_not_ready": "report is not ready for download yet",
                }
                self._json(http_status, ClientError(reason, messages.get(reason, reason), http_status).body(correlation_id), correlation_id)
                return
            order = order_store.get_order(order_id) or {}
            filename = f"LIORIN-annual-chart-{order.get('report_year', 'report')}.pdf"
            data = pdf_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
            return
        match = _SESSION_RE.match(path)
        if match:
            sid, system = match.group(1), match.group(2)
            item = SESSIONS.get(sid)
            if not item:
                self._json(404, ClientError("session_not_found", "chart session not found or expired", 404).body(correlation_id), correlation_id)
                return
            chart = item["chart"]["systems"].get(system)
            if chart is None:
                self._json(404, ClientError("system_not_in_session", f"{system} not present in this session", 404).body(correlation_id), correlation_id)
                return
            if system == "heluo":
                year = parse_qs(parsed.query).get("year", [None])[0]
                requested = int(year) if year and year.isdigit() else item["chart"]["systems"]["heluo"]["result"]["year"]
                if requested != item["chart"]["systems"]["heluo"]["result"]["year"]:
                    payload = dict(item["payload"])
                    payload["systems"] = ["heluo"]
                    payload["year"] = requested
                    fresh = _gateway_call("/v1/compute/heluo", payload)
                    chart = fresh["systems"]["heluo"]
                    item["chart"]["systems"]["heluo"] = chart
                    item["payload"]["year"] = requested
            self._json(200, {"availability": chart.get("availability"), "engine_result": chart, "session_id": sid}, correlation_id)
            return
        if path.startswith("/v1/"):
            self._json(404, ClientError("not_found", "unknown path", 404).body(correlation_id), correlation_id)
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        correlation_id = uuid.uuid4().hex
        try:
            path = urlparse(self.path).path
            if path == "/v1/chart-sessions":
                payload = _validate_session_payload(self._read_json())
                gateway_payload = _gateway_payload(payload)
                chart = _gateway_call("/v1/compute/chart", gateway_payload)
                sid = SESSIONS.create(chart, gateway_payload)
                capability_matrix = {
                    name: {
                        "availability": chart["systems"].get(name, {}).get("availability", "UNAVAILABLE"),
                        "release": "BASIC_VALIDATED",
                    }
                    for name in SYSTEMS
                }
                self._json(200, {
                    "session_id": sid,
                    "canonical_input": chart["canonical_input"],
                    "capability_matrix": capability_matrix,
                    "warnings": chart["canonical_input"].get("warnings", []),
                    "provenance": chart.get("provenance", {}),
                }, correlation_id)
                return
            if path == "/v1/orders":
                payload = _validate_order_payload(self._read_json(), self.headers.get("Idempotency-Key"))
                order, created = order_store.create_order(
                    email=payload["email"], locale=payload["locale"], report_year=payload["report_year"],
                    birth_details=payload["birth_details"], gender=payload["gender"],
                    idempotency_key=payload["idempotency_key"],
                )
                if order["state"] == "PAID":
                    threading.Thread(target=report_pipeline.process_paid_order,
                                     args=(order["order_id"],), daemon=True).start()
                self._json(201 if created else 200, order_store.public_status(order), correlation_id)
                return
            retry_match = _ORDER_RETRY_RE.match(path)
            if retry_match:
                order_id = retry_match.group(1)
                order = order_store.get_order(order_id)
                if not order:
                    raise ClientError("order_not_found", "order not found", 404)
                if order["state"] not in ("READY", "DELIVERY_FAILED"):
                    raise ClientError("delivery_not_retryable", f"order state {order['state']} cannot retry delivery", 409)
                report_pipeline.attempt_delivery(order_id)
                refreshed = order_store.get_order(order_id)
                self._json(200, order_store.public_status(refreshed), correlation_id)
                return
            raise ClientError("not_found", "unknown path", 404)
        except ClientError as exc:
            self._json(exc.status, exc.body(correlation_id), correlation_id)
        except Exception as exc:  # fail closed
            self._json(500, {
                "code": "internal_error",
                "message": f"{type(exc).__name__}: {exc}",
                "correlation_id": correlation_id,
                "field_errors": [],
                "retryable": True,
            }, correlation_id)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main() -> None:
    order_store.init()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(json.dumps({
        "event": "started", "host": HOST, "port": PORT, "gateway": GATEWAY_URL, "web_root": str(WEB_ROOT),
        "data_dir": str(order_store.data_dir()), "payment_provider": order_store.provider_mode(),
        "smtp_configured": report_mail.smtp_config() is not None,
    }), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
