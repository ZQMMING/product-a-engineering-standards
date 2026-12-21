#!/usr/bin/env python3
"""E2E test for order -> payment placeholder/dev -> PDF -> SMTP delivery -> download/retry."""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
import tempfile

WEB = str(Path(__file__).resolve().parent.parent)
DATA = tempfile.mkdtemp(prefix="liorin-a-e2e-")
PORT = 8797
MAIL_SINK_PORT = 8025
MAIL_LOG = os.path.join(DATA, "mail_captured.txt")

PAYLOAD = {
    "birth_details": {"date": "1988-06-15", "time": "08:30", "time_accuracy": "exact",
                       "location": "London, United Kingdom", "timezone": "Europe/London", "calendar": "solar"},
    "gender": "female", "report_year": 2027, "email": "golden@example.com", "locale": "en",
    "consents": {"email": True, "terms": True},
}


class SmtpSink(threading.Thread):
    def __init__(self, port):
        super().__init__(daemon=True)
        self.port = port
        self.stop_flag = False
        self.srv = None

    def run(self):
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", self.port))
        self.srv.listen(5)
        self.srv.settimeout(0.5)
        while not self.stop_flag:
            try:
                conn, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()
        try:
            self.srv.close()
        except OSError:
            pass

    def handle(self, conn):
        conn.makefile
        f = conn.makefile("rwb")
        f.write(b"220 sink ESMTP\r\n"); f.flush()
        data_mode = False
        buf = []
        while True:
            line = f.readline()
            if not line:
                break
            if data_mode:
                if line in (b".\r\n", b".\n"):
                    data_mode = False
                    with open(MAIL_LOG, "ab") as out:
                        out.write(b"=====MESSAGE=====\r\n" + b"".join(buf))
                    buf = []
                    f.write(b"250 OK queued\r\n"); f.flush()
                else:
                    buf.append(line)
                continue
            cmd = line.decode("utf-8", "replace").strip().upper()
            if cmd.startswith("EHLO") or cmd.startswith("HELO"):
                f.write(b"250-sink\r\n250 OK\r\n")
            elif cmd.startswith("MAIL") or cmd.startswith("RCPT"):
                f.write(b"250 OK\r\n")
            elif cmd.startswith("DATA"):
                data_mode = True
                f.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
            elif cmd.startswith("QUIT"):
                f.write(b"221 Bye\r\n"); f.flush()
                break
            else:
                f.write(b"250 OK\r\n")
            f.flush()
        try:
            f.close(); conn.close()
        except OSError:
            pass

    def shutdown(self):
        self.stop_flag = True
        try:
            if self.srv:
                self.srv.close()
        except OSError:
            pass


def req(method, path, data=None, headers=None):
    hdrs = {"Accept": "application/json"}
    if data is not None:
        data = json.dumps(data).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read()
            ct = resp.headers.get("Content-Type", "")
            return resp.status, (json.loads(raw) if "json" in ct else raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, raw


def start_instance(extra_env, log_path):
    env = os.environ.copy()
    env.update({
        "PRODUCT_A_PORT": str(PORT), "PRODUCT_A_HOST": "127.0.0.1", "PRODUCT_A_DATA_DIR": DATA,
        "PRODUCT_A_WEB_ROOT": WEB, "ENGINE_GATEWAY_URL": "http://127.0.0.1:8710",
        "PRODUCT_A_CHROME": "/usr/bin/google-chrome",
    })
    env.update(extra_env)
    log = open(log_path, "wb")
    proc = subprocess.Popen(["python3", os.path.join(WEB, "server", "a_backend.py")], cwd=WEB, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            st, body = req("GET", "/healthz")
            if st == 200:
                return proc
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("instance did not start")


def stop_instance(proc):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def poll_status(order_id, want_states, timeout=90):
    last = None
    deadline = time.time() + timeout
    while time.time() < deadline:
        st, body = req("GET", f"/v1/orders/{order_id}/status")
        last = body
        if isinstance(body, dict) and body.get("state") in want_states:
            return body
        time.sleep(0.5)
    raise AssertionError(f"timeout waiting for {want_states}; last={last}")


def main():
    os.makedirs(DATA, exist_ok=True)
    results = []

    # ---------- Phase 1: payment placeholder (default: no payment provider) ----------
    proc = start_instance({"PAYMENT_PROVIDER": ""}, os.path.join(DATA, "phase1.log"))
    try:
        st, caps = req("GET", "/v1/capabilities")
        assert st == 200 and caps["payment"]["status"] == "NOT_CONFIGURED", caps
        st, order = req("POST", "/v1/orders", PAYLOAD)
        assert st == 201, (st, order)
        assert order["state"] == "PENDING_PAYMENT", order
        assert order["payment"]["status"] == "NOT_CONFIGURED", order["payment"]
        oid = order["order_id"]
        st, again = req("POST", "/v1/orders", PAYLOAD)
        assert st == 200 and again["order_id"] == oid, (st, again)
        assert again["state"] == "PENDING_PAYMENT"
        st, dl = req("GET", f"/v1/reports/{oid}/download?token=whatever")
        assert st == 409 and dl["code"] == "report_not_ready", (st, dl)
        st, bad = req("POST", "/v1/orders", {**PAYLOAD, "consents": {"email": True, "terms": False}})
        assert st == 422 and bad["code"] == "consent_required", (st, bad)
        st, bad2 = req("POST", "/v1/orders", {**PAYLOAD, "email": "not-an-email"})
        assert st == 422 and bad2["code"] == "invalid_email", (st, bad2)
        st, nf = req("GET", "/v1/orders/doesnotexist123/status")
        assert st == 404 and nf["code"] == "order_not_found", (st, nf)
        results.append("phase1 placeholder: PASS")
    finally:
        stop_instance(proc)

    # ---------- Phase 2: dev payment + SMTP sink -> DELIVERED ----------
    sink = SmtpSink(MAIL_SINK_PORT); sink.start()
    mail_env = {
        "PAYMENT_PROVIDER": "dev",
        "PRODUCT_A_SMTP_HOST": "127.0.0.1", "PRODUCT_A_SMTP_PORT": str(MAIL_SINK_PORT),
        "PRODUCT_A_SMTP_FROM": "no-reply@liorin.test", "PRODUCT_A_SMTP_STARTTLS": "0",
        "PRODUCT_A_PUBLIC_BASE_URL": f"http://127.0.0.1:{PORT}",
    }
    proc = start_instance(mail_env, os.path.join(DATA, "phase2.log"))
    try:
        st, caps = req("GET", "/v1/capabilities")
        assert caps["payment"]["status"] == "DEV_BYPASS" and caps["email_delivery"]["configured"] is True, caps
        p2 = {**PAYLOAD, "email": "devbuyer@example.com", "idempotency_key": "dev-order-1"}
        st, order = req("POST", "/v1/orders", p2)
        assert st == 201 and order["state"] in ("PAID", "GENERATING", "VALIDATING", "READY", "SENDING"), (st, order)
        oid = order["order_id"]
        final = poll_status(oid, {"DELIVERED", "GENERATION_FAILED", "DELIVERY_FAILED"}, timeout=120)
        assert final["state"] == "DELIVERED", json.dumps(final, ensure_ascii=False)[:800]
        assert final["report"]["available"] is True and final["report"]["download_path"], final
        # download via link returned to client
        dl_path = final["report"]["download_path"]
        st, pdf = req("GET", dl_path)
        assert st == 200 and pdf.startswith(b"%PDF") and len(pdf) > 20000, (st, len(pdf) if isinstance(pdf, bytes) else pdf)
        with open(os.path.join(DATA, "report_en.pdf"), "wb") as f:
            f.write(pdf)
        st, forbid = req("GET", f"/v1/reports/{oid}/download?token=badtoken")
        assert st == 403 and forbid["code"] == "invalid_token", (st, forbid)
        st, noTok = req("GET", f"/v1/reports/{oid}/download")
        assert st == 403, (st, noTok)
        st, retry = req("POST", f"/v1/orders/{oid}/delivery-retry")
        assert st == 409 and retry["code"] == "delivery_not_retryable", (st, retry)
        st, again = req("POST", "/v1/orders", p2)
        assert st == 200 and again["order_id"] == oid and again["state"] == "DELIVERED", (st, again["state"])
        results.append("phase2 dev+SMTP delivered: PASS order=" + oid)

        # ---------- Phase 3: SMTP down -> DELIVERY_FAILED -> retry after sink back ----------
        sink.shutdown(); time.sleep(0.8)
        p3 = {**PAYLOAD, "email": "retrybuyer@example.com", "idempotency_key": "dev-order-2", "locale": "zh-Hans"}
        st, order = req("POST", "/v1/orders", p3)
        assert st == 201, (st, order)
        oid3 = order["order_id"]
        failed = poll_status(oid3, {"DELIVERY_FAILED", "GENERATION_FAILED", "DELIVERED"}, timeout=120)
        assert failed["state"] == "DELIVERY_FAILED", failed["state"]
        assert failed["report"]["available"] is True, failed
        sink2 = SmtpSink(MAIL_SINK_PORT); sink2.start(); time.sleep(0.5)
        st, retried = req("POST", f"/v1/orders/{oid3}/delivery-retry")
        assert st == 200 and retried["state"] == "DELIVERED", (st, retried.get("state"), retried.get("delivery"))
        st, pdf2 = req("GET", retried["report"]["download_path"])
        assert st == 200 and pdf2.startswith(b"%PDF")
        with open(os.path.join(DATA, "report_zh.pdf"), "wb") as f:
            f.write(pdf2)
        sink2.shutdown()
        results.append("phase3 failed->retry->delivered: PASS order=" + oid3)
    finally:
        stop_instance(proc)
        try: sink.shutdown()
        except Exception: pass

    print("\n".join(results))


if __name__ == "__main__":
    main()
