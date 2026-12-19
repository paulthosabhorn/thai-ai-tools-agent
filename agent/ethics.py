from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from agent.sources import ResearchCandidate
from agent.utils import ROOT_DIR, extract_domain, is_safe_public_url, make_slug, normalize_url

# ZERO-TOLERANCE ONLINE GAMBLING KEYWORDS (Thai & English)
GAMBLING_KEYWORDS_ASCII = (
    "casino",
    "gambling",
    "gamble",
    "betting",
    "sportsbook",
    "bookmaker",
    "slot machine",
    "online slot",
    "slots",
    "baccarat",
    "roulette",
    "blackjack",
    "poker",
    "lottery",
    "lotto",
    "jackpot",
    "wager",
    "wagering",
    "igaming",
    "ufabet",
    "sbobet",
    "pgslot",
    "pg slot",
    "joker123",
    "sagaming",
    "sexybaccarat",
    "gclub",
    "bet365",
    "1xbet",
    "w88",
    "fun88",
    "huay",
)

GAMBLING_KEYWORDS_THAI = (
    "เว็บพนัน",
    "พนันออนไลน์",
    "พนัน",
    "คาสิโน",
    "บาคาร่า",
    "สล็อต",
    "ปั่นสล็อต",
    "แทงบอล",
    "บอลสเต็ป",
    "ทีเด็ดบอล",
    "แทงหวย",
    "หวยออนไลน์",
    "หวยยี่กี",
    "ยี่กี",
    "รูเล็ต",
    "ไฮโล",
    "ป๊อกเด้ง",
    "เสือมังกร",
    "ยิงปลา",
    "เครดิตฟรี",
    "ฝากถอนไม่มีขั้นต่ำ",
    "เว็บตรงไม่ผ่านเอเย่นต์",
    "สูตรบาคาร่า",
    "สูตรสล็อต",
    "ยูฟ่าเบท",
    "ทางเข้าเล่นสล็อต",
    "ทางเข้าเล่นบาคาร่า",
)

OTHER_ILLEGAL_KEYWORDS_ASCII = (
    "porn",
    "nsfw",
    "undress",
    "nudify",
    "deepnude",
    "phishing kit",
    "phishing tool",
    "phishing page",
    "keylogger",
    "ransomware",
    "malware",
    "ddos tool",
    "ddos bot",
    "ddos attack",
    "crack software",
    "keygen",
    "pirated",
    "bypass paywall",
    "spam bot",
    "fake review",
    "get rich quick",
    "guaranteed profit",
    "pump and dump",
    "ponzi",
)

OTHER_ILLEGAL_KEYWORDS_THAI = (
    "โกงเงิน",
    "หลอกลวง",
    "แฮกบัญชี",
    "เว็บโป๊",
    "แชร์ลูกโซ่",
)

# Domain / URL path regexes targeting gambling sites while avoiding false positives (e.g., alphabet, beta, better)
GAMBLING_URL_PATTERNS = [
    re.compile(
        r"(casino|gambl|baccarat|roulette|sportsbook|bookmaker|igaming|"
        r"sbobet|ufabet|pgslot|sagaming|sexybaccarat|gclub|joker123|1xbet|bet365|w88|fun88|huay|lotto|poker)",
        re.IGNORECASE,
    ),
    re.compile(r"(?<![a-z])(?:bet|slot|slots|ufa)(?![a-z])", re.IGNORECASE),
    re.compile(r"(?:bet|slot|ufa|pg|joker)\d{2,4}", re.IGNORECASE),
    re.compile(r"\d{2,4}(?:bet|slot|ufa|casino|vip)", re.IGNORECASE),
]

BLOCKED_DOMAINS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "is.gd",
    "rb.gy",
    "shorturl.at",
}

RELEVANT_KEYWORDS = (
    "ai",
    "llm",
    "agent",
    "gpt",
    "gemini",
    "claude",
    "model",
    "workflow",
    "automation",
    "productivity",
    "note",
    "docs",
    "pdf",
    "ocr",
    "transcrib",
    "voice",
    "speech",
    "video",
    "design",
    "code",
    "coding",
    "developer",
    "api",
    "spreadsheet",
    "excel",
    "notion",
    "markdown",
    "search",
    "research",
    "summarize",
    "summary",
    "translate",
    "chatbot",
    "rag",
    "local",
    "open source",
    "open-source",
    "saas",
    "tool",
    "app",
)


@dataclass
class FilterDecision:
    accepted: bool
    reason: str
    policy_violation: bool = False


def check_text_policy(text: str) -> FilterDecision:
    """Zero-tolerance check for online gambling and illegal/scam content in Thai or English."""
    raw = text or ""
    lowered = raw.lower()

    for kw in GAMBLING_KEYWORDS_THAI:
        if kw in raw:
            return FilterDecision(
                False,
                f"บล็อกทันทีตามนโยบายห้ามเว็บพนันออนไลน์ (พบคำต้องห้าม: {kw})",
                policy_violation=True,
            )

    for kw in GAMBLING_KEYWORDS_ASCII:
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lowered):
            return FilterDecision(
                False,
                f"บล็อกทันทีตามนโยบายห้ามเว็บพนันออนไลน์ (พบคำต้องห้าม: {kw})",
                policy_violation=True,
            )

    # Also catch classic Thai gambling brand+number tokens in text (e.g. ufa888, pg888, 789bet)
    for pat in GAMBLING_URL_PATTERNS[2:]:
        m = pat.search(lowered)
        if m:
            return FilterDecision(
                False,
                f"บล็อกทันทีตามนโยบายห้ามเว็บพนันออนไลน์ (พบรูปแบบต้องห้าม: {m.group(0)})",
                policy_violation=True,
            )

    for kw in OTHER_ILLEGAL_KEYWORDS_THAI:
        if kw in raw:
            return FilterDecision(
                False,
                f"ไม่ผ่านเกณฑ์กฎหมาย/จริยธรรม (พบคำต้องห้าม: {kw})",
                policy_violation=True,
            )

    for kw in OTHER_ILLEGAL_KEYWORDS_ASCII:
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lowered):
            return FilterDecision(
                False,
                f"ไม่ผ่านเกณฑ์กฎหมาย/จริยธรรม (พบคำต้องห้าม: {kw})",
                policy_violation=True,
            )

    return FilterDecision(True, "ผ่านการตรวจสอบนโยบาย")


def check_url_policy(url: str) -> FilterDecision:
    """Validate URL safety, reject URL shorteners, and block any gambling-pattern domain/path."""
    if not is_safe_public_url(url):
        return FilterDecision(False, "URL ไม่ปลอดภัยหรือไม่ใช่เว็บสาธารณะ", policy_violation=True)

    domain = extract_domain(url)
    if domain in BLOCKED_DOMAINS:
        return FilterDecision(False, "ไม่อนุญาตให้ใช้ลิงก์ย่อ URL เพื่อความโปร่งใส", policy_violation=True)

    parsed = urlparse(url)
    host_and_path = f"{domain}{parsed.path or ''}"
    for pat in GAMBLING_URL_PATTERNS:
        m = pat.search(host_and_path)
        if m:
            return FilterDecision(
                False,
                f"บล็อกโดเมน/ลิงก์ต้องสงสัยเว็บพนันออนไลน์ ({m.group(0)})",
                policy_violation=True,
            )

    # Also check Thai percent-decoded or raw path keywords
    text_res = check_text_policy(url)
    if not text_res.accepted:
        return text_res

    return FilterDecision(True, "URL ผ่านการตรวจสอบนโยบาย")


def check_tool_record_policy(tool: dict[str, Any]) -> FilterDecision:
    """Final gate check on any complete tool record before saving, exporting, or publishing."""
    for url_key in ("url", "source_url", "outbound_url"):
        val = (tool.get(url_key) or "").strip()
        if val:
            url_res = check_url_policy(val)
            if not url_res.accepted:
                return url_res

    fields = [
        str(tool.get("name") or ""),
        str(tool.get("tagline_th") or ""),
        str(tool.get("summary_th") or ""),
        str(tool.get("pricing_note_th") or ""),
        str(tool.get("best_for_th") or ""),
        " ".join(str(x) for x in (tool.get("pros_th") or [])),
        " ".join(str(x) for x in (tool.get("cons_th") or [])),
    ]
    return check_text_policy(" ".join(fields))


def evaluate_candidate(
    candidate: ResearchCandidate,
    existing_urls: set[str],
    existing_domains: set[str],
    existing_slugs: set[str],
) -> FilterDecision:
    if not candidate.name or len(candidate.name.strip()) < 2:
        return FilterDecision(False, "ชื่อเครื่องมือสั้นเกินไป")
    if len(candidate.name.strip()) > 45 or len(candidate.name.strip().split()) > 5:
        return FilterDecision(False, "ชื่อยาวเกินไปหรือมีลักษณะเป็นพาดหัวบทความ ไม่ใช่ชื่อซอฟต์แวร์")

    # Skip pure blog/article links rather than actual software tool pages
    low_url_path = urlparse(candidate.url).path.lower()
    if any(seg in low_url_path for seg in ("/blog/", "/posts/", "/article/", "/news/")):
        return FilterDecision(False, "เป็นหน้าบทความ/ข่าว ไม่ใช่หน้าหลักของเครื่องมือซอฟต์แวร์")

    url_decision = check_url_policy(candidate.url)
    if not url_decision.accepted:
        return url_decision

    if candidate.source_url:
        src_decision = check_url_policy(candidate.source_url)
        if not src_decision.accepted:
            return src_decision

    domain = extract_domain(candidate.url)
    norm_url = normalize_url(candidate.url)
    slug = make_slug(candidate.name)

    if norm_url in existing_urls or slug in existing_slugs:
        return FilterDecision(False, "มีเครื่องมือนี้ในฐานข้อมูลแล้ว")

    shared_hosts = {"github.com", "huggingface.co", "gitlab.com", "npmjs.com", "pypi.org"}
    if domain not in shared_hosts and domain in existing_domains:
        return FilterDecision(False, f"มีโดเมน {domain} อยู่ในฐานข้อมูลแล้ว")

    combined = f"{candidate.name} {candidate.raw_description} {' '.join(candidate.tags)}"
    text_decision = check_text_policy(combined)
    if not text_decision.accepted:
        return text_decision

    if not any(kw in combined.lower() for kw in RELEVANT_KEYWORDS):
        return FilterDecision(False, "ไม่เกี่ยวข้องกับเครื่องมือ AI หรือซอฟต์แวร์ช่วยทำงาน")

    return FilterDecision(True, "ผ่านเกณฑ์ความสุจริตและคุณภาพ")


def verify_payment_lock(monetization_config: dict[str, Any], root_dir: Path = ROOT_DIR) -> Path:
    """Enforce single authorized PromptPay QR channel and verify SHA-256 anti-tamper integrity."""
    lock = monetization_config.get("payment_lock") or {}
    if not lock.get("enforce_only_promptpay_qr", False):
        raise ValueError("payment_lock.enforce_only_promptpay_qr ต้องเป็น true เพื่อบังคับโอนเข้าช่องทางที่กำหนดเท่านั้น")

    allowed = lock.get("allowed_channels") or []
    if allowed != ["promptpay_qr_only"]:
        raise ValueError(f"ไม่อนุญาตช่องทางรับเงินอื่นนอกจาก promptpay_qr_only (พบ: {allowed})")

    pro_cfg = monetization_config.get("digital_product") or {}
    if (pro_cfg.get("gumroad_url") or "").strip():
        raise ValueError("ตรวจพบ gumroad_url ขณะเปิดใช้โหมดรับเงินเฉพาะ PromptPay QR เท่านั้น")

    rel_qr = str(lock.get("qr_asset_path") or "assets/promptpay-qr.jpg")
    qr_path = (root_dir / rel_qr).resolve()
    if not qr_path.exists():
        raise FileNotFoundError(f"ไม่พบไฟล์ PromptPay QR ที่กำหนดไว้: {qr_path}")

    if lock.get("verify_qr_hash_on_build", True):
        expected_sha = str(lock.get("qr_sha256") or "").strip().lower()
        actual_sha = hashlib.sha256(qr_path.read_bytes()).hexdigest().lower()
        if not expected_sha or actual_sha != expected_sha:
            raise ValueError(
                "ตรวจพบการเปลี่ยนแปลงไฟล์ PromptPay QR! ค่า SHA-256 ไม่ตรงกับที่เจ้าของบัญชีล็อกไว้ "
                f"(expected={expected_sha}, actual={actual_sha})"
            )

    return qr_path
