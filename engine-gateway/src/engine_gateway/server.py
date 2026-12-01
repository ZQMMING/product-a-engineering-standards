"""Zero-dependency HTTP surface for the engine gateway.

Runs on the frozen engines' Python environment.  Deliberately stdlib-only so
the service cannot drift because of a web-framework upgrade; it is intended to
sit behind the product backends (same host, loopback only in production).
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from . import GATEWAY_VERSION
from .birth import parse_birth
from .errors import ApiError
from .service import compute

MAX_BODY = 512 * 1024
RATE_LIMIT = 120          # requests
RATE_WINDOW = 60.0        # seconds
CAPABILITIES = {
    "systems": {
        "bazi": {"availability": "AVAILABLE", "release": "BASIC_VALIDATED"},
        "ziwei": {"availability": "AVAILABLE", "release": "BASIC_VALIDATED"},
        "heluo": {"availability": "AVAILABLE", "release": "BASIC_VALIDATED"},
    },
    "calendar": ["solar"],
    "genders": ["male", "female"],
    "year_range": [1900, 2100],
    "admission_note": "BASIC_VALIDATED allows free chart display. Paid report claims require PRODUCTION_ADMITTED per ADR-008.",
}


class _RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > RATE_WINDOW:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT:
            return False
        bucket.append(now)
        return True


class GatewayHandler(BaseHTTPRequestHandler):
    server_version = f"engine-gateway/{GATEWAY_VERSION}"
    protocol_version = "HTTP/1.1"
    limiter = _RateLimiter()

    # ---- plumbing -------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: D401
        # Structured, privacy-safe: never log bodies or query strings.
        print(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "client": self.client_address[0],
            "method": self.command,
            "path": urlparse(self.path).path,
            "status": args[1] if len(args) > 1 else None,
        }), flush=True)

    def _send(self, status: int, payload: dict, correlation_id: str) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Correlation-Id", correlation_id)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, exc: ApiError, correlation_id: str) -> None:
        self._send(exc.status, exc.to_dict(correlation_id), correlation_id)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ApiError("empty_body", "request body is required", status=400)
        if length > MAX_BODY:
            raise ApiError("body_too_large", "request body exceeds 512 KiB", status=413)
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ApiError("unsupported_media_type", "Content-Type must be application/json", status=415)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ApiError("invalid_json", f"body is not valid JSON: {exc.msg}", status=400) from exc
        if not isinstance(payload, dict):
            raise ApiError("invalid_body", "body must be a JSON object", status=400)
        return payload

    def _guard(self) -> str:
        correlation_id = self.headers.get("X-Correlation-Id") or uuid.uuid4().hex
        if not self.limiter.allow(self.client_address[0]):
            raise ApiError("rate_limited", "too many requests", status=429, retryable=True)
        return correlation_id

    # ---- routes ---------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        correlation_id = uuid.uuid4().hex
        path = urlparse(self.path).path
        if path == "/healthz":
            self._send(200, {"status": "ok", "version": GATEWAY_VERSION}, correlation_id)
        elif path == "/v1/capabilities":
            self._send(200, {"gateway_version": GATEWAY_VERSION, **CAPABILITIES}, correlation_id)
        else:
            self._error(ApiError("not_found", "unknown path", status=404), correlation_id)

    def do_POST(self) -> None:  # noqa: N802
        correlation_id = uuid.uuid4().hex
        try:
            correlation_id = self._guard()
            path = urlparse(self.path).path
            if path == "/v1/compute/chart":
                payload = self._read_json()
                result = compute(payload)
            elif path.startswith("/v1/compute/"):
                system = path.rsplit("/", 1)[-1]
                payload = self._read_json()
                payload["systems"] = [system]
                result = compute(payload)
            else:
                raise ApiError("not_found", "unknown path", status=404)
            result["request_id"] = correlation_id
            self._send(200, result, correlation_id)
        except ApiError as exc:
            self._error(exc, correlation_id)
        except Exception as exc:  # fail closed, never leak stack traces
            self._error(
                ApiError("internal_error", f"{type(exc).__name__}: {exc}", status=500, retryable=True),
                correlation_id,
            )

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


def make_server(host: str = "127.0.0.1", port: int = 8710) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), GatewayHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Shuntian shared engine gateway")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8710)
    args = parser.parse_args()
    server = make_server(args.host, args.port)
    print(json.dumps({"event": "started", "host": args.host, "port": args.port, "version": GATEWAY_VERSION}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
