from __future__ import annotations

import argparse
import base64
import email
import email.header
import email.policy
import email.utils
import hashlib
import imaplib
import io
import json
import os
import re
import smtplib
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable

from agent.budget import BudgetGuard
from agent.ethics import verify_payment_lock
from agent.exporter import generate_exports
from agent.run import load_or_init_tools
from agent.toolkit_gen import (
    build_ecommerce_profit_xlsx,
    build_google_apps_script_text,
    build_n8n_sme_blueprint_json,
    build_thai_quotation_xlsx,
)
from agent.utils import (
    BKK_TZ,
    CONFIG_DIR,
    DATA_DIR,
    ROOT_DIR,
    USER_AGENT,
    format_thai_date,
    iso_now_bkk,
    load_json,
    now_bkk,
    save_json,
)

AUTOMATED_SENDERS = (
    "no-reply",
    "noreply",
    "mailer-daemon",
    "postmaster",
    "notifications@",
    "donotreply",
)

ALLOWED_IMAGE_MIMES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@dataclass
class IncomingOrderEmail:
    uid: str
    message_id: str
    sender_email: str
    subject: str
    body_text: str
    image_bytes: bytes | None
    image_mime: str
    image_filename: str


@dataclass
class SlipClaim:
    is_valid_slip: bool
    receiver_name: str
    receiver_bank: str
    amount_thb: float
    transaction_ref: str
    transfer_date_iso: str
    verified_by: str
    note_th: str = ""


@dataclass
class ValidationOutcome:
    approved: bool
    reason_th: str


def _sha256_text(text: str) -> str:
    salt = os.environ.get("LEDGER_SALT", "thaiaihub-pdpa-v1")
    return hashlib.sha256(f"{salt}:{text.strip().lower()}".encode("utf-8")).hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _decode_mime_header(raw: str | None) -> str:
    if not raw:
        return ""
    parts = email.header.decode_header(raw)
    decoded: list[str] = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(str(chunk))
    return "".join(decoded).strip()


def _parse_email_message(uid: str, raw_bytes: bytes, max_attachment_bytes: int) -> IncomingOrderEmail:
    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)
    subject = _decode_mime_header(msg.get("Subject"))
    message_id = (msg.get("Message-ID") or f"uid-{uid}").strip()

    reply_to = email.utils.parseaddr(msg.get("Reply-To") or "")[1].strip().lower()
    from_addr = email.utils.parseaddr(msg.get("From") or "")[1].strip().lower()
    sender_email = reply_to or from_addr

    body_chunks: list[str] = []
    image_bytes: bytes | None = None
    image_mime = ""
    image_filename = ""

    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get_content_disposition() or "").lower()
            filename = _decode_mime_header(part.get_filename())

            if ctype == "text/plain" and "attachment" not in disp:
                try:
                    body_chunks.append(part.get_content())
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    body_chunks.append(payload.decode("utf-8", errors="replace"))
                continue

            if image_bytes is None:
                ext_mime = ctype
                if ext_mime not in ALLOWED_IMAGE_MIMES and filename:
                    low = filename.lower()
                    if low.endswith((".jpg", ".jpeg")):
                        ext_mime = "image/jpeg"
                    elif low.endswith(".png"):
                        ext_mime = "image/png"
                    elif low.endswith(".webp"):
                        ext_mime = "image/webp"
                if ext_mime in ALLOWED_IMAGE_MIMES:
                    payload = part.get_payload(decode=True)
                    if payload and len(payload) <= max_attachment_bytes:
                        image_bytes = payload
                        image_mime = "image/jpeg" if ext_mime == "image/jpg" else ext_mime
                        image_filename = filename or f"slip{ALLOWED_IMAGE_MIMES[ext_mime]}"
    else:
        try:
            body_chunks.append(str(msg.get_content()))
        except Exception:
            payload = msg.get_payload(decode=True) or b""
            body_chunks.append(payload.decode("utf-8", errors="replace"))

    return IncomingOrderEmail(
        uid=uid,
        message_id=message_id,
        sender_email=sender_email,
        subject=subject,
        body_text="\n".join(body_chunks)[:4000],
        image_bytes=image_bytes,
        image_mime=image_mime,
        image_filename=image_filename,
    )


def is_order_email(order: IncomingOrderEmail, cfg: dict[str, Any]) -> bool:
    mailbox = str(cfg.get("mailbox_email") or "").strip().lower()
    sender = order.sender_email.lower()
    if not sender or "@" not in sender:
        return False
    if sender == mailbox:
        return False
    if any(token in sender for token in AUTOMATED_SENDERS):
        return False

    keywords = [str(k).lower() for k in (cfg.get("subject_keywords") or [])]
    haystack = f"{order.subject} {order.body_text}".lower()
    return any(kw in haystack for kw in keywords)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


def verify_slip_via_bank_api(image_bytes: bytes, image_mime: str, filename: str) -> SlipClaim:
    """Verify slip cryptographically against a configured Thai Bank Slip Verification API."""
    api_url = os.environ.get("SLIP_VERIFY_API_URL", "").strip()
    api_key = os.environ.get("SLIP_VERIFY_API_KEY", "").strip()
    if not api_url or not api_key:
        return SlipClaim(False, "", "", 0.0, "", "", "bank_api", "ยังไม่ได้ตั้งค่า SLIP_VERIFY_API_URL/KEY")

    boundary = f"----ThaiAIHubBoundary{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{filename or "slip.jpg"}"\r\n'
        f"Content-Type: {image_mime or 'image/jpeg'}\r\n\r\n"
    ).encode("utf-8") + image_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "x-authorization": api_key,
        "Authorization": f"Bearer {api_key}",
        "User-Agent": USER_AGENT,
    }
    req = urllib.request.Request(api_url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))

    payload = data.get("data") if isinstance(data.get("data"), dict) else data
    ok_flag = bool(data.get("success") or data.get("status") in (200, "200", "ok", True))

    raw_amount = payload.get("amount", 0.0)
    if isinstance(raw_amount, dict):
        raw_amount = raw_amount.get("amount", 0.0)
    try:
        amount = float(raw_amount)
    except (TypeError, ValueError):
        amount = 0.0

    receiver = payload.get("receiver") or {}
    if isinstance(receiver, dict):
        acct = receiver.get("account") or {}
        acct_name = acct.get("name") if isinstance(acct, dict) else {}
        receiver_name = str(
            receiver.get("displayName")
            or receiver.get("name")
            or (acct_name.get("th") if isinstance(acct_name, dict) else "")
            or (acct_name.get("en") if isinstance(acct_name, dict) else "")
            or ""
        )
        bank_obj = receiver.get("bank") or {}
        receiver_bank = str(
            (bank_obj.get("name") if isinstance(bank_obj, dict) else bank_obj)
            or payload.get("receivingBank")
            or ""
        )
    else:
        receiver_name = str(receiver)
        receiver_bank = str(payload.get("receivingBank") or "")

    trans_ref = str(payload.get("transRef") or payload.get("transactionRef") or "").strip()
    trans_date = str(payload.get("transDate") or payload.get("date") or "").strip()

    return SlipClaim(
        is_valid_slip=ok_flag and bool(trans_ref),
        receiver_name=receiver_name.strip(),
        receiver_bank=receiver_bank.strip(),
        amount_thb=amount,
        transaction_ref=trans_ref,
        transfer_date_iso=trans_date,
        verified_by="bank_api",
        note_th="ตรวจสอบผ่าน Thai Bank Slip API",
    )


def verify_slip_via_gemini_vision(
    image_bytes: bytes,
    image_mime: str,
    agent_config: dict[str, Any],
    budget_guard: BudgetGuard,
) -> SlipClaim:
    """Zero-cost Gemini Vision Free Tier slip inspection guarded by BudgetGuard (100 THB cap)."""
    api_key = re.sub(r"\s+", "", os.environ.get("GEMINI_API_KEY", ""))
    if not api_key:
        return SlipClaim(False, "", "", 0.0, "", "", "gemini_vision", "ยังไม่ได้ตั้งค่า GEMINI_API_KEY")

    model = str((agent_config.get("ai_provider") or {}).get("gemini_model", "gemini-2.5-flash"))
    is_free_tier = os.environ.get("AI_PAID_TIER", "").lower() != "true"
    decision = budget_guard.can_call_ai(estimated_input_tokens=1500, estimated_output_tokens=300, is_free_tier=is_free_tier)
    if not decision.allowed:
        return SlipClaim(False, "", "", 0.0, "", "", "gemini_vision", f"เกินเพดานงบประมาณ: {decision.reason}")

    prompt = (
        "ตรวจสอบภาพนี้ว่าเป็นสลิปโอนเงินของธนาคารไทย/PromptPay ที่สมบูรณ์หรือไม่ "
        "ห้ามเดาหรือแต่งข้อมูลที่มองไม่เห็น ตอบเป็น JSON เดียวเท่านั้น (ห้ามมี markdown):\n"
        "{\n"
        '  "is_thai_bank_slip": true,\n'
        '  "looks_authentic": true,\n'
        '  "receiver_name": "ชื่อผู้รับเงินที่ปรากฏบนสลิป",\n'
        '  "receiver_bank": "ธนาคารผู้รับหรือ PromptPay",\n'
        '  "amount_thb": 89.0,\n'
        '  "transaction_ref": "รหัสอ้างอิง/เลขที่รายการบนสลิป",\n'
        '  "transfer_date_iso": "YYYY-MM-DD (ค.ศ. เช่น ถ้าสลิปเป็น พ.ศ. 2569 ให้แปลงเป็น 2026)",\n'
        '  "note_th": "เหตุผลสั้น ๆ หากภาพไม่ใช่สลิปหรืออ่านไม่ได้"\n'
        "}"
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen_cfg: dict[str, Any] = {
        "temperature": 0.0,
        "responseMimeType": "application/json",
        "maxOutputTokens": 350,
        "thinkingConfig": {"thinkingBudget": 0},
    }
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": image_mime or "image/jpeg",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": gen_cfg,
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
        "User-Agent": USER_AGENT,
    }
    try:
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 400 and "thinkingConfig" in gen_cfg:
            gen_cfg.pop("thinkingConfig", None)
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        else:
            raise

    usage = data.get("usageMetadata") or {}
    in_tok = int(usage.get("promptTokenCount") or 1200)
    out_tok = int(usage.get("candidatesTokenCount") or 200)
    budget_guard.record_usage("gemini", model, in_tok, out_tok, is_free_tier=is_free_tier, note="slip-verify")

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    raw_text = parts[0].get("text", "") if parts else ""
    parsed = _extract_json_object(raw_text)
    if not parsed:
        return SlipClaim(False, "", "", 0.0, "", "", "gemini_vision", "ไม่สามารถอ่านข้อมูลจากภาพสลิปได้")

    try:
        amount = float(parsed.get("amount_thb") or 0.0)
    except (TypeError, ValueError):
        amount = 0.0

    is_ok = bool(parsed.get("is_thai_bank_slip")) and bool(parsed.get("looks_authentic"))
    return SlipClaim(
        is_valid_slip=is_ok,
        receiver_name=str(parsed.get("receiver_name") or "").strip(),
        receiver_bank=str(parsed.get("receiver_bank") or "").strip(),
        amount_thb=amount,
        transaction_ref=str(parsed.get("transaction_ref") or "").strip(),
        transfer_date_iso=str(parsed.get("transfer_date_iso") or "").strip(),
        verified_by=f"gemini_vision:{model}",
        note_th=str(parsed.get("note_th") or "").strip(),
    )


FREE_OPENROUTER_VISION_MODELS = (
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "openrouter/free",
)


def verify_slip_via_openrouter_vision(
    image_bytes: bytes,
    image_mime: str,
    agent_config: dict[str, Any],
    budget_guard: BudgetGuard,
) -> SlipClaim:
    """Zero-cost OpenRouter free vision cascade slip inspection guarded by BudgetGuard (0 THB)."""
    api_key = re.sub(r"\s+", "", os.environ.get("OPENROUTER_API_KEY", ""))
    if not api_key:
        gem_key = re.sub(r"\s+", "", os.environ.get("GEMINI_API_KEY", ""))
        if gem_key.startswith("sk-or-"):
            api_key = gem_key
    if not api_key:
        return SlipClaim(False, "", "", 0.0, "", "", "openrouter_vision", "ยังไม่ได้ตั้งค่า OPENROUTER_API_KEY")

    ai_cfg = agent_config.get("ai_provider") or {}
    preferred = str(ai_cfg.get("openrouter_vision_model") or "").strip()
    candidate_models: list[str] = []
    for m in (preferred, *FREE_OPENROUTER_VISION_MODELS):
        if m and m not in candidate_models and (":free" in m or m == "openrouter/free"):
            candidate_models.append(m)

    decision = budget_guard.can_call_ai(estimated_input_tokens=1500, estimated_output_tokens=300, is_free_tier=True)
    if not decision.allowed:
        return SlipClaim(False, "", "", 0.0, "", "", "openrouter_vision", f"เกินเพดานงบประมาณ: {decision.reason}")

    prompt = (
        "ตรวจสอบภาพนี้ว่าเป็นสลิปโอนเงินของธนาคารไทย/PromptPay ที่สมบูรณ์หรือไม่ "
        "ห้ามเดาหรือแต่งข้อมูลที่มองไม่เห็น ตอบเป็น JSON เดียวเท่านั้น (ห้ามมี markdown):\n"
        "{\n"
        '  "is_thai_bank_slip": true,\n'
        '  "looks_authentic": true,\n'
        '  "receiver_name": "ชื่อผู้รับเงินที่ปรากฏบนสลิป",\n'
        '  "receiver_bank": "ธนาคารผู้รับหรือ PromptPay",\n'
        '  "amount_thb": 89.0,\n'
        '  "transaction_ref": "รหัสอ้างอิง/เลขที่รายการบนสลิป",\n'
        '  "transfer_date_iso": "YYYY-MM-DD (ค.ศ. เช่น ถ้าสลิปเป็น พ.ศ. 2569 ให้แปลงเป็น 2026)",\n'
        '  "note_th": "เหตุผลสั้น ๆ หากภาพไม่ใช่สลิปหรืออ่านไม่ได้"\n'
        "}"
    )
    data_uri = f"data:{image_mime or 'image/jpeg'};base64,{base64.b64encode(image_bytes).decode('ascii')}"

    errors: list[str] = []
    for model in candidate_models:
        payload = {
            "model": model,
            "temperature": 0.0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }
            ],
        }
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            errors.append(f"{model}: HTTP {exc.code}")
            continue
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            errors.append(f"{model}: {exc}")
            continue

        choices = data.get("choices") or []
        raw_text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        parsed = _extract_json_object(raw_text)
        if not parsed:
            errors.append(f"{model}: invalid JSON")
            continue

        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens") or 1200)
        out_tok = int(usage.get("completion_tokens") or 200)
        budget_guard.record_usage("openrouter", model, in_tok, out_tok, is_free_tier=True, note="slip-verify")

        try:
            amount = float(parsed.get("amount_thb") or 0.0)
        except (TypeError, ValueError):
            amount = 0.0

        is_ok = bool(parsed.get("is_thai_bank_slip")) and bool(parsed.get("looks_authentic"))
        return SlipClaim(
            is_valid_slip=is_ok,
            receiver_name=str(parsed.get("receiver_name") or "").strip(),
            receiver_bank=str(parsed.get("receiver_bank") or "").strip(),
            amount_thb=amount,
            transaction_ref=str(parsed.get("transaction_ref") or "").strip(),
            transfer_date_iso=str(parsed.get("transfer_date_iso") or "").strip(),
            verified_by=f"openrouter_vision:{model}",
            note_th=str(parsed.get("note_th") or "").strip(),
        )

    return SlipClaim(
        False,
        "",
        "",
        0.0,
        "",
        "",
        "openrouter_vision",
        f"ไม่สามารถอ่านข้อมูลจากภาพสลิปได้ ({'; '.join(errors[:3]) or 'no response'})",
    )


def _parse_slip_date(raw_date: str) -> datetime | None:
    s = (raw_date or "").strip()
    if not s:
        return None
    # Handle YYYYMMDD from Thai bank APIs or YYYY-MM-DD
    if re.fullmatch(r"\d{8}", s):
        s = f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if year > 2400:  # Convert Buddhist Era (พ.ศ.) to CE if needed
        year -= 543
    try:
        return datetime(year, month, day, tzinfo=BKK_TZ)
    except ValueError:
        return None


def validate_slip_claims(
    claim: SlipClaim,
    image_sha256: str,
    sender_hash: str,
    fulfillment_cfg: dict[str, Any],
    ledger: dict[str, Any],
    today_dt: datetime | None = None,
) -> ValidationOutcome:
    """Deterministic business-rule gate: receiver match, amount >= 89, freshness, anti-reuse, rate limit."""
    now_dt = today_dt or now_bkk()
    today_str = now_dt.strftime("%Y-%m-%d")

    if not claim.is_valid_slip:
        detail = f" ({claim.note_th})" if claim.note_th else ""
        return ValidationOutcome(False, f"ภาพที่แนบมาไม่ใช่สลิปการโอนเงินธนาคารไทยที่ชัดเจน{detail}")

    if image_sha256 in set(ledger.get("fulfilled_image_hashes") or []):
        return ValidationOutcome(False, "ภาพสลิปนี้ถูกใช้รับไฟล์ชุด Pro Pack ไปเรียบร้อยแล้ว (ป้องกันการใช้สลิปซ้ำ)")

    min_amount = float(fulfillment_cfg.get("min_amount_thb", 89.0))
    if claim.amount_thb + 0.001 < min_amount:
        return ValidationOutcome(
            False,
            f"ยอดโอนบนสลิป ({claim.amount_thb:.2f} บาท) ต่ำกว่าราคาชุด Pro Pack ({min_amount:.2f} บาท)",
        )

    receiver_low = (claim.receiver_name or "").lower()
    expected_receivers = [str(k).lower() for k in (fulfillment_cfg.get("expected_receiver_keywords") or [])]
    if not receiver_low or not any(kw in receiver_low for kw in expected_receivers):
        return ValidationOutcome(
            False,
            "ชื่อบัญชีผู้รับบนสลิปไม่ตรงกับบัญชีที่กำหนด (นายทศพร อิศรางกูร ณ อยุธยา — ธนาคารกรุงไทย)",
        )

    trans_ref = (claim.transaction_ref or "").strip()
    if len(trans_ref) < 6:
        return ValidationOutcome(False, "ไม่สามารถอ่านเลขที่รายการ (Transaction Reference) บนสลิปได้ กรุณาส่งภาพสลิปที่คมชัดขึ้น")

    ref_hash = _sha256_text(trans_ref)
    if ref_hash in set(ledger.get("fulfilled_trans_ref_hashes") or []):
        return ValidationOutcome(False, "เลขที่รายการโอนเงินนี้ถูกใช้รับไฟล์ไปแล้ว (ป้องกันการใช้สลิปซ้ำ)")

    max_age = int(fulfillment_cfg.get("max_slip_age_days", 7))
    slip_dt = _parse_slip_date(claim.transfer_date_iso)
    if slip_dt is not None:
        if slip_dt < (now_dt - timedelta(days=max_age + 1)):
            return ValidationOutcome(False, f"สลิปมีอายุเกิน {max_age} วัน กรุณาใช้สลิปการโอนเงินปัจจุบัน")
        if slip_dt > (now_dt + timedelta(days=1)):
            return ValidationOutcome(False, "วันที่บนสลิปไม่ถูกต้อง (เป็นวันที่ในอนาคต)")

    daily_counts = (ledger.get("daily_sender_counts") or {}).get(today_str) or {}
    max_per_day = int(fulfillment_cfg.get("max_deliveries_per_sender_per_day", 1))
    if int(daily_counts.get(sender_hash, 0)) >= max_per_day:
        return ValidationOutcome(False, "อีเมลนี้ได้รับไฟล์ชุด Pro Pack ไปแล้วในวันนี้")

    return ValidationOutcome(True, "ตรวจสอบสลิปผ่านครบทุกเงื่อนไข")


def build_pro_pack_zip_bytes(
    config_dir: Path = CONFIG_DIR,
    data_dir: Path = DATA_DIR,
) -> bytes:
    """Compile a fresh, policy-verified ThaiAIHub-Pro-Pack.zip directly in memory/tempdir."""
    site_cfg = load_json(config_dir / "site.json", default={})
    mon_cfg = load_json(config_dir / "monetization.json", default={})
    tools = load_or_init_tools(data_dir)
    budget = {"spent_thb": 0.0, "monthly_cap_thb": 100.0, "remaining_thb": 100.0}

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp_exports = Path(tmp_str)
        paths = generate_exports(
            tools=tools,
            newly_added=[],
            site_config=site_cfg,
            monetization_config=mon_cfg,
            budget_summary=budget,
            exports_dir=tmp_exports,
        )
        readme_text = (
            f"ขอบคุณที่สนับสนุน {site_cfg.get('site_name', 'ThaiAIHub')} ครับ!\n"
            f"อัปเดตชุดไฟล์ล่าสุด: {format_thai_date()}\n\n"
            "รายการไฟล์ระบบพร้อมใช้งานจริงภายในชุด Pro Pack นี้:\n"
            "1. 01-Shopee-Lazada-TikTok-Profit-Calculator.xlsx — ไฟล์ Excel แท้ 3 ชีตพร้อมสูตรคำนวณกำไรสุทธิ, VAT 7% บนค่าธรรมเนียม และบัญชีรายรับ-รายจ่ายรายเดือน (เปิดได้ทั้ง Excel และ Google Sheets)\n"
            "2. 02-Thai-Quotation-Invoice-Template.xlsx — ไฟล์ Excel เทมเพลตใบเสนอราคา/ใบแจ้งหนี้ภาษาไทยพร้อมสูตร VAT 7% และหัก ณ ที่จ่าย 3% อัตโนมัติ\n"
            "3. 03-Google-Sheets-Auto-Alert-AppsScript.gs — โค้ด Google Apps Script วางใช้ได้ทันทีสำหรับแจ้งเตือนกำไรประจำวัน & สต็อกใกล้หมดเข้า Gmail/Telegram ฟรี 0 บาท\n"
            "4. 04-n8n-Daily-SME-Summary-Blueprint.json — ไฟล์ Workflow พร้อม Import เข้า n8n เพื่อสรุปยอดขายด้วย AI ฟรีทุกเย็น\n"
            "5. thai-ai-tools-database.csv และ thai-ai-tools-notion-import.csv — ฐานข้อมูลเครื่องมือ AI คัดกรองแล้วสำหรับ Excel/Notion\n"
            "6. monthly-thai-ai-guide.html — คู่มือเปรียบเทียบ + ชุด Prompt ธุรกิจไทย 25 แบบ (เปิดในเบราว์เซอร์แล้วกด Print -> Save as PDF ได้ทันที)\n\n"
            f"หากมีคำถามหรือต้องการความช่วยเหลือ ติดต่อกลับได้ที่ {site_cfg.get('contact_email', 'paulthosabhorn@gmail.com')}\n"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("01-Shopee-Lazada-TikTok-Profit-Calculator.xlsx", build_ecommerce_profit_xlsx())
            zf.writestr("02-Thai-Quotation-Invoice-Template.xlsx", build_thai_quotation_xlsx())
            zf.writestr("03-Google-Sheets-Auto-Alert-AppsScript.gs", build_google_apps_script_text().encode("utf-8"))
            zf.writestr("04-n8n-Daily-SME-Summary-Blueprint.json", build_n8n_sme_blueprint_json().encode("utf-8"))
            zf.write(paths["full_csv"], arcname="thai-ai-tools-database.csv")
            zf.write(paths["notion_csv"], arcname="thai-ai-tools-notion-import.csv")
            zf.write(paths["guide_html"], arcname="monthly-thai-ai-guide.html")
            zf.writestr("คู่มือเริ่มต้นใช้งาน.txt", readme_text.encode("utf-8"))
        return buf.getvalue()


def _send_email_smtp(
    cfg: dict[str, Any],
    app_password: str,
    to_email: str,
    subject: str,
    body_text: str,
    attachment_bytes: bytes | None = None,
    attachment_name: str = "",
) -> None:
    mailbox = str(cfg.get("mailbox_email") or "").strip()
    msg = EmailMessage()
    msg["From"] = f"ThaiAIHub Auto-Delivery <{mailbox}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text, subtype="plain", charset="utf-8")

    if attachment_bytes and attachment_name:
        msg.add_attachment(
            attachment_bytes,
            maintype="application",
            subtype="zip",
            filename=attachment_name,
        )

    smtp_host = str(cfg.get("smtp_host", "smtp.gmail.com"))
    smtp_port = int(cfg.get("smtp_port", 587))
    with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(mailbox, app_password)
        smtp.send_message(msg)


def _notify_owner_sale(amount_thb: float, verified_by: str) -> None:
    """Send PDPA-safe sale alert to owner's Discord/Telegram if configured (no customer PII)."""
    text = (
        f"💰 ปิดยอดขาย ThaiAIHub Pro Pack อัตโนมัติสำเร็จ!\n"
        f"• ยอดโอนที่ตรวจสอบแล้ว: {amount_thb:.2f} บาท (PromptPay กรุงไทย)\n"
        f"• ตรวจสลิปโดย: {verified_by}\n"
        f"• สถานะ: ส่งไฟล์ ThaiAIHub-Pro-Pack.zip ให้ลูกค้าทางอีเมลเรียบร้อยแล้ว"
    )
    discord_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if discord_url.startswith("https://"):
        try:
            req = urllib.request.Request(
                discord_url,
                data=json.dumps({"content": text}).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10):
                pass
        except Exception:
            pass

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        try:
            req = urllib.request.Request(
                f"https://api.telegram.org/bot{tg_token}/sendMessage",
                data=json.dumps({"chat_id": tg_chat, "text": text}).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10):
                pass
        except Exception:
            pass


def _load_ledger(path: Path) -> dict[str, Any]:
    data = load_json(path, default={})
    if not isinstance(data, dict):
        data = {}
    data.setdefault("processed_message_hashes", [])
    data.setdefault("fulfilled_image_hashes", [])
    data.setdefault("fulfilled_trans_ref_hashes", [])
    data.setdefault("daily_sender_counts", {})
    data.setdefault("total_fulfilled_orders", 0)
    data.setdefault("total_verified_thb", 0.0)
    data.setdefault("recent_events", [])
    return data


def _save_ledger(path: Path, ledger: dict[str, Any]) -> None:
    ledger["processed_message_hashes"] = ledger["processed_message_hashes"][-1000:]
    ledger["fulfilled_image_hashes"] = ledger["fulfilled_image_hashes"][-1000:]
    ledger["fulfilled_trans_ref_hashes"] = ledger["fulfilled_trans_ref_hashes"][-1000:]
    ledger["recent_events"] = ledger["recent_events"][-100:]
    # Keep only last 14 days of daily sender counts
    today = now_bkk().strftime("%Y-%m-%d")
    counts = ledger.get("daily_sender_counts") or {}
    ledger["daily_sender_counts"] = {k: v for k, v in counts.items() if k >= today or len(counts) <= 14}
    ledger["updated_at"] = iso_now_bkk()
    save_json(path, ledger)


def process_order_email(
    order: IncomingOrderEmail,
    fulfillment_cfg: dict[str, Any],
    agent_cfg: dict[str, Any],
    budget_guard: BudgetGuard,
    ledger: dict[str, Any],
    verify_fn: Callable[[bytes, str, str], SlipClaim],
    send_fn: Callable[[str, str, str, bytes | None, str], None],
    zip_builder: Callable[[], bytes],
) -> dict[str, Any]:
    """Process one parsed order email end-to-end (fully testable without live IMAP/SMTP)."""
    msg_hash = _sha256_text(order.message_id)
    if msg_hash in set(ledger.get("processed_message_hashes") or []):
        return {"status": "skipped_duplicate_message"}

    if not is_order_email(order, fulfillment_cfg):
        return {"status": "ignored_non_order"}

    sender_hash = _sha256_text(order.sender_email)
    mailbox = str(fulfillment_cfg.get("mailbox_email") or "paulthosabhorn@gmail.com")
    min_amount = float(fulfillment_cfg.get("min_amount_thb", 89.0))
    zip_name = str(fulfillment_cfg.get("zip_filename", "ThaiAIHub-Pro-Pack.zip"))

    if not order.image_bytes:
        reason = "ไม่พบไฟล์รูปสลิปการโอนเงินแนบมากับอีเมล"
        if fulfillment_cfg.get("send_rejection_reply", True):
            send_fn(
                order.sender_email,
                "แจ้งผลการตรวจสอบสลิป — ThaiAIHub Pro Pack",
                (
                    "สวัสดีครับ ระบบอัตโนมัติของ ThaiAIHub ได้รับอีเมลของคุณแล้ว แต่ยังไม่พบไฟล์รูปสลิปแนบมาด้วยครับ\n\n"
                    f"กรุณาส่งรูปสลิปโอนเงิน PromptPay จำนวน {min_amount:.0f} บาท (บัญชี นายทศพร อิศรางกูร ณ อยุธยา ธนาคารกรุงไทย) "
                    f"เป็นไฟล์ภาพ (.jpg หรือ .png) มาที่ {mailbox} อีกครั้ง ระบบจะตรวจสอบและส่งชุด Pro Pack กลับให้อัตโนมัติทันทีครับ"
                ),
                None,
                "",
            )
        ledger["processed_message_hashes"].append(msg_hash)
        return {"status": "rejected", "reason": reason}

    image_sha256 = _sha256_bytes(order.image_bytes)
    claim = verify_fn(order.image_bytes, order.image_mime, order.image_filename)
    outcome = validate_slip_claims(claim, image_sha256, sender_hash, fulfillment_cfg, ledger)

    if not outcome.approved:
        if fulfillment_cfg.get("send_rejection_reply", True):
            send_fn(
                order.sender_email,
                "แจ้งผลการตรวจสอบสลิป — ThaiAIHub Pro Pack",
                (
                    "สวัสดีครับ ระบบตรวจสอบสลิปอัตโนมัติของ ThaiAIHub ยังไม่สามารถอนุมัติส่งไฟล์ได้เนื่องจาก:\n"
                    f"• {outcome.reason_th}\n\n"
                    f"กรุณาตรวจสอบว่าเป็นการโอนเข้าบัญชี 'นายทศพร อิศรางกูร ณ อยุธยา' (ธนาคารกรุงไทย) จำนวนอย่างน้อย {min_amount:.0f} บาท "
                    f"แล้วส่งภาพสลิปที่ชัดเจนกลับมาที่ {mailbox} อีกครั้งครับ"
                ),
                None,
                "",
            )
        ledger["processed_message_hashes"].append(msg_hash)
        ledger["recent_events"].append(
            {"at": iso_now_bkk(), "status": "rejected", "verified_by": claim.verified_by, "reason": outcome.reason_th}
        )
        return {"status": "rejected", "reason": outcome.reason_th}

    # Approved! Package fresh Pro Pack ZIP & send automatically to customer
    zip_bytes = zip_builder()
    send_fn(
        order.sender_email,
        "จัดส่งชุดคู่มือ & ฐานข้อมูล ThaiAIHub Pro Pack เรียบร้อยแล้ว!",
        (
            "สวัสดีครับ ขอบคุณที่สนับสนุน ThaiAIHub ครับ!\n\n"
            f"ระบบตรวจสอบสลิปโอนเงิน PromptPay ({claim.amount_thb:.2f} บาท) ของคุณผ่านเรียบร้อยแล้ว "
            f"และได้แนบไฟล์ชุด {zip_name} ฉบับอัปเดตล่าสุดมาพร้อมกับอีเมลนี้แล้วครับ\n\n"
            "สิ่งที่อยู่ในไฟล์ ZIP:\n"
            "1. thai-ai-tools-database.csv (เปิดใน Excel / Google Sheets ภาษาไทยครบถ้วน)\n"
            "2. thai-ai-tools-notion-import.csv (นำเข้า Notion ได้ทันที)\n"
            "3. monthly-thai-ai-guide.html (คู่มือเปรียบเทียบ + ชุด Prompt ภาษาไทย พร้อมพิมพ์เป็น PDF)\n\n"
            "ขอให้ใช้งานอย่างคุ้มค่าครับ!\n"
            "— ระบบจัดส่งอัตโนมัติ ThaiAIHub"
        ),
        zip_bytes,
        zip_name,
    )

    today_str = now_bkk().strftime("%Y-%m-%d")
    ledger["processed_message_hashes"].append(msg_hash)
    ledger["fulfilled_image_hashes"].append(image_sha256)
    ledger["fulfilled_trans_ref_hashes"].append(_sha256_text(claim.transaction_ref))
    daily = ledger["daily_sender_counts"].setdefault(today_str, {})
    daily[sender_hash] = int(daily.get(sender_hash, 0)) + 1
    ledger["total_fulfilled_orders"] = int(ledger.get("total_fulfilled_orders", 0)) + 1
    ledger["total_verified_thb"] = round(float(ledger.get("total_verified_thb", 0.0)) + claim.amount_thb, 2)
    ledger["recent_events"].append(
        {
            "at": iso_now_bkk(),
            "status": "fulfilled",
            "amount_thb": claim.amount_thb,
            "verified_by": claim.verified_by,
        }
    )
    return {"status": "fulfilled", "amount_thb": claim.amount_thb, "verified_by": claim.verified_by}


def run_email_fulfillment(
    dry_run: bool = False,
    config_dir: Path = CONFIG_DIR,
    data_dir: Path = DATA_DIR,
    root_dir: Path = ROOT_DIR,
) -> dict[str, Any]:
    fulfillment_cfg = load_json(config_dir / "fulfillment.json", default={})
    agent_cfg = load_json(config_dir / "agent.json", default={})
    mon_cfg = load_json(config_dir / "monetization.json", default={})

    # Always verify PromptPay QR payment lock integrity first!
    verify_payment_lock(mon_cfg, root_dir=root_dir)

    if not fulfillment_cfg.get("enabled", True):
        return {"status": "disabled", "checked": 0, "fulfilled": 0, "rejected": 0}

    mailbox = str(fulfillment_cfg.get("mailbox_email") or "").strip()
    app_password = re.sub(r"\s+", "", os.environ.get("GMAIL_APP_PASSWORD", ""))
    if dry_run or not app_password:
        # Verify ZIP generation works even in dry-run without Gmail credentials
        zip_size = len(build_pro_pack_zip_bytes(config_dir=config_dir, data_dir=data_dir))
        return {
            "status": "dry_run_ready" if dry_run else "missing_gmail_app_password",
            "mailbox": mailbox,
            "pro_pack_zip_bytes": zip_size,
            "checked": 0,
            "fulfilled": 0,
            "rejected": 0,
        }

    budget_guard = BudgetGuard(agent_cfg, ledger_path=data_dir / "budget_ledger.json")
    ledger_path = data_dir / "fulfillment_ledger.json"
    ledger = _load_ledger(ledger_path)

    mode = str(fulfillment_cfg.get("verification_mode", "auto")).lower()
    has_bank_api = bool(os.environ.get("SLIP_VERIFY_API_URL", "").strip() and os.environ.get("SLIP_VERIFY_API_KEY", "").strip())

    def verifier(img_bytes: bytes, mime: str, fname: str) -> SlipClaim:
        if mode == "bank_api" or (mode == "auto" and has_bank_api):
            return verify_slip_via_bank_api(img_bytes, mime, fname)
        raw_gem = re.sub(r"\s+", "", os.environ.get("GEMINI_API_KEY", ""))
        raw_or = re.sub(r"\s+", "", os.environ.get("OPENROUTER_API_KEY", ""))
        has_openrouter = bool(raw_or or raw_gem.startswith("sk-or-"))
        has_gemini = bool(raw_gem and not raw_gem.startswith("sk-or-"))
        if has_gemini:
            try:
                claim = verify_slip_via_gemini_vision(img_bytes, mime, agent_cfg, budget_guard)
                if claim.is_valid_slip or not has_openrouter:
                    return claim
            except Exception:
                if not has_openrouter:
                    raise
        if has_openrouter:
            return verify_slip_via_openrouter_vision(img_bytes, mime, agent_cfg, budget_guard)
        return verify_slip_via_gemini_vision(img_bytes, mime, agent_cfg, budget_guard)

    def sender(to_addr: str, subj: str, body: str, att_bytes: bytes | None, att_name: str) -> None:
        _send_email_smtp(fulfillment_cfg, app_password, to_addr, subj, body, att_bytes, att_name)

    def make_zip() -> bytes:
        return build_pro_pack_zip_bytes(config_dir=config_dir, data_dir=data_dir)

    imap_host = str(fulfillment_cfg.get("imap_host", "imap.gmail.com"))
    imap_port = int(fulfillment_cfg.get("imap_port", 993))
    max_emails = int(fulfillment_cfg.get("max_emails_per_run", 10))
    max_att_bytes = int(fulfillment_cfg.get("max_attachment_mb", 10)) * 1024 * 1024

    checked = 0
    fulfilled = 0
    rejected = 0

    try:
        with imaplib.IMAP4_SSL(imap_host, imap_port) as imap:
            imap.login(mailbox, app_password)
            imap.select("INBOX")
            status, data = imap.uid("search", None, "UNSEEN")
            if status != "OK" or not data or not data[0]:
                return {"status": "ok", "checked": 0, "fulfilled": 0, "rejected": 0}

            uids = data[0].decode("ascii", errors="ignore").split()[:max_emails]
            for uid in uids:
                # Use BODY.PEEK[] so personal unread emails in the inbox stay unread!
                f_status, msg_data = imap.uid("fetch", uid, "(BODY.PEEK[])")
                if f_status != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                raw_email = msg_data[0][1]
                order = _parse_email_message(uid, raw_email, max_att_bytes)
                checked += 1

                result = process_order_email(
                    order=order,
                    fulfillment_cfg=fulfillment_cfg,
                    agent_cfg=agent_cfg,
                    budget_guard=budget_guard,
                    ledger=ledger,
                    verify_fn=verifier,
                    send_fn=sender,
                    zip_builder=make_zip,
                )
                if result["status"] == "fulfilled":
                    fulfilled += 1
                    imap.uid("store", uid, "+FLAGS", "(\\Seen)")
                    _notify_owner_sale(float(result.get("amount_thb", 89.0)), str(result.get("verified_by", "")))
                elif result["status"] == "rejected":
                    rejected += 1
                    imap.uid("store", uid, "+FLAGS", "(\\Seen)")
    except imaplib.IMAP4.error as exc:
        raise RuntimeError(
            "เข้าสู่ระบบ Gmail IMAP ไม่สำเร็จ (Invalid credentials): "
            "กรุณาตรวจว่า (1) GMAIL_APP_PASSWORD เป็นรหัส App Password 16 หลักจาก myaccount.google.com/apppasswords "
            "ไม่ใช่รหัสผ่าน Gmail ปกติ และ (2) เปิดใช้งาน IMAP ใน Gmail Settings แล้ว "
            f"(ความยาวรหัสหลังตัดช่องว่าง={len(app_password)} ตัวอักษร, detail={exc})"
        ) from exc

    _save_ledger(ledger_path, ledger)
    budget_guard.save()
    return {
        "status": "ok",
        "checked": checked,
        "fulfilled": fulfilled,
        "rejected": rejected,
        "total_fulfilled_orders": ledger["total_fulfilled_orders"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ThaiAIHub 100% Automatic Gmail Slip Verifier & Pro Pack Delivery")
    parser.add_argument("--dry-run", action="store_true", help="ทดสอบระบบแพ็กไฟล์และการตั้งค่าโดยไม่เชื่อมต่อ Gmail")
    args = parser.parse_args(argv)

    res = run_email_fulfillment(dry_run=args.dry_run)
    print("=== ThaiAIHub Auto-Fulfillment Report ===")
    for k, v in res.items():
        print(f"• {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
