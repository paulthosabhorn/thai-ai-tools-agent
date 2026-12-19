from __future__ import annotations

import ipaddress
import json
import re
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
SITE_DIR = ROOT_DIR / "site"
EXPORTS_DIR = ROOT_DIR / "exports"

BKK_TZ = timezone(timedelta(hours=7))

USER_AGENT = "ThaiAIHub-ResearchAgent/1.0 (Honest Automated Directory; +https://github.com)"


def now_bkk() -> datetime:
    return datetime.now(BKK_TZ)


def iso_now_bkk() -> str:
    return now_bkk().replace(microsecond=0).isoformat()


def format_thai_date(iso_str: str | None = None) -> str:
    dt = now_bkk()
    if iso_str:
        try:
            dt = datetime.fromisoformat(iso_str).astimezone(BKK_TZ)
        except ValueError:
            pass
    thai_months = [
        "",
        "ม.ค.",
        "ก.พ.",
        "มี.ค.",
        "เม.ย.",
        "พ.ค.",
        "มิ.ย.",
        "ก.ค.",
        "ส.ค.",
        "ก.ย.",
        "ต.ค.",
        "พ.ย.",
        "ธ.ค.",
    ]
    buddhist_year = dt.year + 543
    return f"{dt.day} {thai_months[dt.month]} {buddhist_year} เวลา {dt.strftime('%H:%M')} น."


def current_month_key() -> str:
    return now_bkk().strftime("%Y-%m")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    tmp_path.replace(path)


def make_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    if not cleaned:
        return "tool"
    return cleaned[:64].strip("-")


def normalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/") or ""
    return urlunparse((parsed.scheme.lower(), host, path, "", "", ""))


def extract_domain(url: str) -> str:
    parsed = urlparse(url or "")
    host = (parsed.netloc or "").lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def is_safe_public_url(url: str, resolve_dns: bool = False) -> bool:
    """Reject non-HTTP(S) schemes and local/private network targets (SSRF guard)."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https"):
        return False
    host = parsed.hostname
    if not host:
        return False
    lowered = host.lower()
    if lowered in ("localhost", "localhost.localdomain") or lowered.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(lowered)
        if not ip.is_global:
            return False
    except ValueError:
        pass
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
            for info in infos:
                ip_str = info[4][0]
                ip = ipaddress.ip_address(ip_str)
                if not ip.is_global:
                    return False
        except OSError:
            return False
    return True
