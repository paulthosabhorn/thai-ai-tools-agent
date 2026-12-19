from __future__ import annotations

import html
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from agent.ethics import check_text_policy, check_url_policy
from agent.utils import USER_AGENT, is_safe_public_url


@dataclass
class VerificationResult:
    ok: bool
    status_code: int | None
    final_url: str
    page_title: str
    meta_description: str
    error: str = ""
    policy_blocked: bool = False


_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_META_DESC_RE = re.compile(
    r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\'](.*?)["\']',
    re.IGNORECASE | re.DOTALL,
)
_META_DESC_ALT_RE = re.compile(
    r'<meta[^>]+content=["\'](.*?)["\'][^>]+(?:name|property)=["\'](?:description|og:description)["\']',
    re.IGNORECASE | re.DOTALL,
)
_SCRIPT_STYLE_RE = re.compile(r"<(?:script|style|noscript)[^>]*>.*?</(?:script|style|noscript)>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_html_text(raw: str, max_len: int = 240) -> str:
    unescaped = html.unescape(raw or "")
    collapsed = re.sub(r"\s+", " ", unescaped).strip()
    return collapsed[:max_len]


def _extract_visible_text(raw_html: str, max_len: int = 4000) -> str:
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", raw_html or "")
    no_tags = _TAG_RE.sub(" ", no_scripts)
    return _clean_html_text(no_tags, max_len=max_len)


def verify_url(url: str, timeout: int = 10) -> VerificationResult:
    """Politely verify URL reachability AND scan destination page for gambling/illegal policy violations."""
    pre_policy = check_url_policy(url)
    if not pre_policy.accepted:
        return VerificationResult(
            ok=False,
            status_code=None,
            final_url=url,
            page_title="",
            meta_description="",
            error=pre_policy.reason,
            policy_blocked=pre_policy.policy_violation,
        )

    if not is_safe_public_url(url, resolve_dns=True):
        return VerificationResult(
            ok=False,
            status_code=None,
            final_url=url,
            page_title="",
            meta_description="",
            error="Blocked unsafe or non-public URL",
            policy_blocked=True,
        )

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "th,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            final_url = resp.geturl()

            # Re-check final URL after any redirects (prevents redirect-to-gambling attacks)
            final_policy = check_url_policy(final_url)
            if not final_policy.accepted:
                return VerificationResult(
                    ok=False,
                    status_code=status,
                    final_url=final_url,
                    page_title="",
                    meta_description="",
                    error=f"Redirect blocked: {final_policy.reason}",
                    policy_blocked=True,
                )

            content_type = (resp.headers.get("Content-Type") or "").lower()
            raw_bytes = resp.read(32_768) if "html" in content_type or not content_type else b""
            body = raw_bytes.decode("utf-8", errors="replace")

            title_match = _TITLE_RE.search(body)
            desc_match = _META_DESC_RE.search(body) or _META_DESC_ALT_RE.search(body)
            page_title = _clean_html_text(title_match.group(1), 140) if title_match else ""
            meta_desc = _clean_html_text(desc_match.group(1), 260) if desc_match else ""
            visible_sample = _extract_visible_text(body, max_len=4000)

            # Zero-tolerance inspection of actual webpage text
            content_policy = check_text_policy(f"{page_title} {meta_desc} {visible_sample}")
            if not content_policy.accepted:
                return VerificationResult(
                    ok=False,
                    status_code=status,
                    final_url=final_url,
                    page_title=page_title,
                    meta_description=meta_desc,
                    error=f"Destination page blocked: {content_policy.reason}",
                    policy_blocked=True,
                )

            return VerificationResult(
                ok=200 <= status < 400,
                status_code=status,
                final_url=final_url,
                page_title=page_title,
                meta_description=meta_desc,
            )
    except urllib.error.HTTPError as exc:
        soft_ok = exc.code in (403, 429)
        return VerificationResult(
            ok=soft_ok,
            status_code=exc.code,
            final_url=url,
            page_title="",
            meta_description="",
            error=f"HTTP {exc.code}" + (" (bot-protected)" if soft_ok else ""),
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return VerificationResult(
            ok=False,
            status_code=None,
            final_url=url,
            page_title="",
            meta_description="",
            error=str(exc),
        )
