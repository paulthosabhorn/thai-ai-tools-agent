from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from agent.utils import CONFIG_DIR, USER_AGENT, load_json


def fetch_sitemap_urls(sitemap_url: str, timeout: int = 12) -> list[str]:
    req = urllib.request.Request(sitemap_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_text = resp.read(512_000).decode("utf-8", errors="replace")
    root = ET.fromstring(xml_text)
    urls: list[str] = []
    for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
        text = (loc.text or "").strip()
        if text.startswith(("http://", "https://")):
            urls.append(text)
    return urls


def submit_indexnow(
    config_dir: Path = CONFIG_DIR,
    urls: list[str] | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    """Notify Bing, ChatGPT Search, DuckDuckGo, and Yandex automatically via IndexNow (0 THB, no login)."""
    site_cfg = load_json(config_dir / "site.json", default={})
    site_url = str(site_cfg.get("site_url") or "").rstrip("/")
    key = str(site_cfg.get("indexnow_key") or "").strip()
    if not site_url or not key:
        return {"ok": False, "reason": "missing site_url or indexnow_key"}

    host = urlparse(site_url).hostname or ""
    if not host:
        return {"ok": False, "reason": "invalid site_url host"}

    url_list = urls if urls is not None else fetch_sitemap_urls(f"{site_url}/sitemap.xml", timeout=timeout)
    url_list = url_list[:100]
    if not url_list:
        return {"ok": False, "reason": "no URLs found in sitemap"}

    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{site_url}/{key}.txt",
        "urlList": url_list,
    }
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"ok": 200 <= resp.status < 300, "status_code": resp.status, "submitted_urls": len(url_list)}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status_code": exc.code, "reason": str(exc), "submitted_urls": len(url_list)}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"ok": False, "reason": str(exc), "submitted_urls": len(url_list)}


def main() -> int:
    res = submit_indexnow()
    print("=== IndexNow Search Engine Submission ===")
    for k, v in res.items():
        print(f"• {k}: {v}")
    # Non-fatal exit so temporary IndexNow hiccups never break site deployment
    return 0


if __name__ == "__main__":
    sys.exit(main())
