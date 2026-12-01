"""Product B backend skeleton (NOT a working product).

Establishes the independent runtime boundary for Product B:
- its own process, port, env prefix and future database path;
- it may only reach the shared engine gateway over HTTP;
- unimplemented product endpoints answer 501 instead of returning fake data.

Nothing here is connected to Product A: no shared sessions, orders, mail
lists or database.  Replace this skeleton only after the B PRD/ADRs exist.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

GATEWAY_URL = os.environ.get("ENGINE_GATEWAY_URL", "http://127.0.0.1:8710")
PORT = int(os.environ.get("PRODUCT_B_PORT", "8721"))
HOST = os.environ.get("PRODUCT_B_HOST", "127.0.0.1")
DATA_DIR = os.environ.get("PRODUCT_B_DATA_DIR", "~/.local/share/liorin-b")


class Handler(BaseHTTPRequestHandler):
    server_version = "liorin-b-backend/0.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        print(json.dumps({"ts": __import__("time").strftime("%Y-%m-%dT%H:%M:%S%z"), "method": self.command, "path": urlparse(self.path).path}), flush=True)

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Correlation-Id", uuid.uuid4().hex)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/healthz":
            self._json(200, {"status": "ok", "product": "B", "gateway": GATEWAY_URL, "data_dir": os.path.expanduser(DATA_DIR)})
            return
        if path == "/v1/capabilities":
            try:
                with urllib.request.urlopen(GATEWAY_URL + "/v1/capabilities", timeout=10) as resp:
                    self._json(200, json.loads(resp.read()))
            except urllib.error.URLError:
                self._json(503, {"code": "gateway_unavailable", "message": "engine gateway is unreachable"})
            return
        if path.startswith("/v1/"):
            self._json(501, {
                "code": "not_implemented",
                "message": "Product B is not started: scope, account model and device binding are pending owner decisions",
            })
            return
        self._json(404, {"code": "not_found", "message": "unknown path"})

    def do_POST(self) -> None:  # noqa: N802
        self._json(501, {
            "code": "not_implemented",
            "message": "Product B is not started: POST endpoints require an approved B PRD",
        })


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(json.dumps({"event": "started", "product": "B", "host": HOST, "port": PORT}), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
