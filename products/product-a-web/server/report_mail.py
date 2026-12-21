"""Email delivery for the report PDF (secure expiring link; SMTP config via environment).

Environment (all required to actually send):
  PRODUCT_A_SMTP_HOST, PRODUCT_A_SMTP_PORT (default 587), PRODUCT_A_SMTP_USER,
  PRODUCT_A_SMTP_PASSWORD, PRODUCT_A_SMTP_FROM, PRODUCT_A_SMTP_STARTTLS (default "1"),
  PRODUCT_A_PUBLIC_BASE_URL (used to build the download link in the email).

When SMTP is not configured the pipeline keeps the order READY with delivery_status
NOT_CONFIGURED and writes a preview .eml into DATA_DIR/outbox (never marked DELIVERED).
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from order_store import outbox_dir

SUBJECTS = {
    "en": "Your LIORIN Annual Chart Reference {year} is ready",
    "zh-Hans": "你的 LIORIN {year} 年度命盘参考报告已生成",
    "zh-Hant": "你的 LIORIN {year} 年度命盤參考報告已生成",
}

BODIES = {
    "en": (
        "Hello,\n\n"
        "Your LIORIN Annual Chart Reference for {year} has been generated and validated.\n"
        "Open it through the secure link below (valid until {expires}):\n\n{url}\n\n"
        "The PDF contains validated calculation facts from the shared engine: birth-time basis, "
        "BaZi four pillars, Zi Wei twelve palaces, and Heluo hexagram structures. Interpretation "
        "chapters that are not yet admitted are explicitly marked as not evaluated.\n\n"
        "For privacy, the report is not attached to this message and this email contains no birth details.\n\n"
        "LIORIN\n"
    ),
    "zh-Hans": (
        "你好：\n\n"
        "你的 LIORIN {year} 年度命盘参考报告已生成并通过校验。\n"
        "请通过以下安全链接打开（有效至 {expires}）：\n\n{url}\n\n"
        "PDF 包含共享引擎返回的已校验计算事实：出生时间口径、子平四柱、紫微十二宫与河洛卦象结构。"
        "尚未准入的解读章节会明确标注为未评估。\n\n"
        "为保护隐私，报告不随邮件附件发送，本邮件不包含出生资料。\n\n"
        "LIORIN\n"
    ),
    "zh-Hant": (
        "你好：\n\n"
        "你的 LIORIN {year} 年度命盤參考報告已生成並通過校驗。\n"
        "請透過以下安全連結開啟（有效至 {expires}）：\n\n{url}\n\n"
        "PDF 包含共享引擎回傳的已校驗計算事實：出生時間口徑、子平四柱、紫微十二宮與河洛卦象結構。"
        "尚未准入的解讀章節會明確標註為未評估。\n\n"
        "為保護隱私，報告不隨郵件附件傳送，本郵件不包含出生資料。\n\n"
        "LIORIN\n"
    ),
}


class DeliveryNotConfigured(RuntimeError):
    pass


class DeliveryError(RuntimeError):
    pass


def smtp_config() -> dict | None:
    host = (os.environ.get("PRODUCT_A_SMTP_HOST") or "").strip()
    sender = (os.environ.get("PRODUCT_A_SMTP_FROM") or "").strip()
    if not host or not sender:
        return None
    try:
        port = int(os.environ.get("PRODUCT_A_SMTP_PORT") or "587")
    except ValueError:
        port = 587
    return {
        "host": host, "port": port,
        "user": (os.environ.get("PRODUCT_A_SMTP_USER") or "").strip(),
        "password": os.environ.get("PRODUCT_A_SMTP_PASSWORD") or "",
        "sender": sender,
        "starttls": (os.environ.get("PRODUCT_A_SMTP_STARTTLS") or "1") != "0",
        "timeout": float(os.environ.get("PRODUCT_A_SMTP_TIMEOUT") or "20"),
    }


def build_message(*, to_email: str, report_year: int, locale: str, download_url: str, expires_text: str) -> EmailMessage:
    loc = locale if locale in SUBJECTS else "en"
    msg = EmailMessage()
    msg["From"] = (os.environ.get("PRODUCT_A_SMTP_FROM") or "no-reply@liorin.local").strip()
    msg["To"] = to_email
    msg["Subject"] = SUBJECTS[loc].format(year=report_year)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="liorin.local")
    msg["Auto-Submitted"] = "auto-generated"
    body = BODIES[loc].format(year=report_year, url=download_url, expires=expires_text)
    msg.set_content(body)
    return msg


def deliver(*, to_email: str, order_id: str, report_year: int, locale: str, download_url: str,
            expires_text: str, pdf_path: str | None = None) -> dict:
    """Send via SMTP if configured; otherwise write a preview .eml and raise DeliveryNotConfigured."""
    msg = build_message(to_email=to_email, report_year=report_year, locale=locale,
                        download_url=download_url, expires_text=expires_text)
    cfg = smtp_config()
    if not cfg:
        preview = outbox_dir() / f"{order_id}.eml"
        preview.write_text(msg.as_string(), encoding="utf-8")
        try:
            os.chmod(preview, 0o600)
        except OSError:
            pass
        raise DeliveryNotConfigured(
            "SMTP is not configured (PRODUCT_A_SMTP_HOST / PRODUCT_A_SMTP_FROM); preview written to outbox"
        )
    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as smtp:
            smtp.ehlo()
            if cfg["starttls"]:
                smtp.starttls()
                smtp.ehlo()
            if cfg["user"]:
                smtp.login(cfg["user"], cfg["password"])
            refused = smtp.send_message(msg)
        if refused:
            raise DeliveryError(f"SMTP refused recipients: {', '.join(refused.keys())}")
        return {"status": "DELIVERED", "provider": "smtp", "message_id": msg["Message-ID"]}
    except DeliveryNotConfigured:
        raise
    except (smtplib.SMTPException, OSError) as exc:
        raise DeliveryError(f"SMTP delivery failed: {type(exc).__name__}: {exc}") from exc