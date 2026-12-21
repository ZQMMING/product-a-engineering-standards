"""Render a report HTML document to PDF using local headless Chrome (no extra Python deps)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def _chrome_binary() -> str | None:
    explicit = os.environ.get("PRODUCT_A_CHROME")
    if explicit:
        return explicit
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        path = shutil.which(name)
        if path:
            return path
    return None


def render_pdf(html_text: str, out_path: Path) -> None:
    chrome = _chrome_binary()
    if not chrome:
        raise RuntimeError("PDF rendering requires Chrome/Chromium (set PRODUCT_A_CHROME)")
    out_path = Path(out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="liorin-pdf-") as td:
        tdp = Path(td)
        html_file = tdp / "report.html"
        html_file.write_text(html_text, encoding="utf-8")
        args = [
            chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
            f"--user-data-dir={tdp / 'chrome-profile'}", "--no-first-run",
            "--no-pdf-header-footer", f"--print-to-pdf={out_path}",
            "--virtual-time-budget=8000", html_file.as_uri(),
        ]
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("chrome print-to-pdf timed out") from exc
        if proc.returncode != 0:
            raise RuntimeError(f"chrome print-to-pdf failed rc={proc.returncode}: {(proc.stderr or '')[-300:]}")
        data = out_path.read_bytes() if out_path.exists() else b""
        if not data.startswith(b"%PDF") or len(data) < 2000:
            raise RuntimeError("pdf output invalid or empty")
        try:
            os.chmod(out_path, 0o600)
        except OSError:
            pass