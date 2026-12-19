from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from agent.utils import USER_AGENT, is_safe_public_url


@dataclass
class ResearchCandidate:
    name: str
    url: str
    raw_description: str
    source_name: str
    source_url: str
    is_open_source: bool = False
    stars: int | None = None
    hn_points: int | None = None
    tags: list[str] = field(default_factory=list)


def _http_get_json(url: str, timeout: int = 10, extra_headers: dict[str, str] | None = None) -> Any:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_get_text(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(512_000).decode("utf-8", errors="replace")


def fetch_github_trending_ai(research_cfg: dict[str, Any]) -> list[ResearchCandidate]:
    """Discover genuinely popular open-source AI & productivity tools via GitHub's official public API."""
    timeout = int(research_cfg.get("http_timeout_seconds", 10))
    limit = int(research_cfg.get("max_candidates_per_source", 12))
    min_stars = int(research_cfg.get("min_github_stars", 150))

    since_date = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
    query = f"(topic:ai OR topic:llm OR topic:ai-agent OR topic:ai-tools) stars:>={min_stars} pushed:>={since_date} archived:false fork:false"
    params = urllib.parse.urlencode(
        {"q": query, "sort": "stars", "order": "desc", "per_page": min(limit, 25)}
    )
    api_url = f"https://api.github.com/search/repositories?{params}"

    extra_headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if gh_token:
        extra_headers["Authorization"] = f"Bearer {gh_token}"

    data = _http_get_json(api_url, timeout=timeout, extra_headers=extra_headers)
    candidates: list[ResearchCandidate] = []
    for item in data.get("items", []):
        repo_url = item.get("html_url", "")
        homepage = (item.get("homepage") or "").strip()
        target_url = homepage if is_safe_public_url(homepage) else repo_url
        if not is_safe_public_url(target_url):
            continue
        desc = (item.get("description") or "").strip()
        if len(desc) < 15:
            continue
        name = (item.get("name") or "").replace("-", " ").replace("_", " ").strip()
        if not name:
            continue
        candidates.append(
            ResearchCandidate(
                name=name.title() if name.islower() else name,
                url=target_url,
                raw_description=desc,
                source_name="GitHub Public API",
                source_url=repo_url,
                is_open_source=True,
                stars=int(item.get("stargazers_count", 0)),
                tags=[str(t) for t in (item.get("topics") or [])[:8]],
            )
        )
    return candidates


def fetch_hackernews_show_hn(research_cfg: dict[str, Any]) -> list[ResearchCandidate]:
    """Discover newly launched 'Show HN' AI/software tools via Hacker News' official Algolia API."""
    timeout = int(research_cfg.get("http_timeout_seconds", 10))
    limit = int(research_cfg.get("max_candidates_per_source", 12))
    min_points = int(research_cfg.get("min_hn_points", 15))

    params = urllib.parse.urlencode(
        {
            "tags": "show_hn",
            "query": "AI",
            "numericFilters": f"points>={min_points}",
            "hitsPerPage": min(limit, 25),
        }
    )
    api_url = f"https://hn.algolia.com/api/v1/search_by_date?{params}"
    data = _http_get_json(api_url, timeout=timeout)

    candidates: list[ResearchCandidate] = []
    for hit in data.get("hits", []):
        url = (hit.get("url") or "").strip()
        title = (hit.get("title") or "").strip()
        object_id = str(hit.get("objectID") or "")
        if not title or not is_safe_public_url(url):
            continue
        clean_title = re.sub(r"^Show HN:\s*", "", title, flags=re.IGNORECASE).strip()
        if " – " in clean_title:
            name, desc = clean_title.split(" – ", 1)
        elif " — " in clean_title:
            name, desc = clean_title.split(" — ", 1)
        elif " - " in clean_title:
            name, desc = clean_title.split(" - ", 1)
        elif ": " in clean_title:
            name, desc = clean_title.split(": ", 1)
        else:
            # Skip narrative story headlines without a clean "ToolName - Description" format
            continue

        clean_name = name.strip()
        if len(clean_name) > 40 or len(clean_name.split()) > 4:
            continue
        if re.match(r"^(i|i'm|we|my|how|why|fixing|building|turning|making)\b", clean_name, re.IGNORECASE):
            continue

        candidates.append(
            ResearchCandidate(
                name=clean_name,
                url=url,
                raw_description=desc.strip() or clean_title,
                source_name="Hacker News (Show HN)",
                source_url=f"https://news.ycombinator.com/item?id={object_id}" if object_id else url,
                is_open_source="github.com" in url.lower(),
                hn_points=int(hit.get("points") or 0),
                tags=["show-hn", "ai"],
            )
        )
    return candidates


def _strip_tags(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", clean).strip()


def fetch_rss_feeds(research_cfg: dict[str, Any]) -> list[ResearchCandidate]:
    """Read official RSS/Atom feeds ethically to spot newly announced open-source or free tools."""
    timeout = int(research_cfg.get("http_timeout_seconds", 10))
    limit = int(research_cfg.get("max_candidates_per_source", 12))
    feeds = research_cfg.get("rss_feeds", [])

    candidates: list[ResearchCandidate] = []
    tool_keywords = ("open source", "open-source", "release", "tool", "agent", "app", "workflow", "free", "model")

    for feed in feeds:
        feed_name = feed.get("name", "Official RSS")
        feed_url = feed.get("url", "")
        if not is_safe_public_url(feed_url):
            continue
        try:
            xml_text = _http_get_text(feed_url, timeout=timeout)
            root = ET.fromstring(xml_text)
        except Exception:
            continue

        # Handle RSS <item> and Atom <entry>
        entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        count = 0
        for entry in entries:
            if count >= limit:
                break
            title_el = entry.find("title")
            if title_el is None:
                title_el = entry.find("{http://www.w3.org/2005/Atom}title")
            title = (title_el.text or "").strip() if title_el is not None else ""

            link_el = entry.find("link")
            if link_el is None:
                link_el = entry.find("{http://www.w3.org/2005/Atom}link")
            link = ""
            if link_el is not None:
                link = (link_el.attrib.get("href") or link_el.text or "").strip()

            desc_el = (
                entry.find("description")
                or entry.find("{http://www.w3.org/2005/Atom}summary")
                or entry.find("{http://www.w3.org/2005/Atom}content")
            )
            desc = _strip_tags(desc_el.text if desc_el is not None else "")

            combined = f"{title} {desc}".lower()
            if not title or not is_safe_public_url(link):
                continue
            if not any(kw in combined for kw in tool_keywords):
                continue

            candidates.append(
                ResearchCandidate(
                    name=title[:70].strip(),
                    url=link,
                    raw_description=(desc or title)[:300],
                    source_name=f"RSS: {feed_name}",
                    source_url=link,
                    is_open_source="open source" in combined or "open-source" in combined,
                    tags=["rss", "news"],
                )
            )
            count += 1
    return candidates


def gather_all_candidates(agent_config: dict[str, Any]) -> tuple[list[ResearchCandidate], list[str]]:
    """Run all configured public sources, returning (candidates, non-fatal warnings)."""
    research_cfg = agent_config.get("research", {})
    enabled = set(research_cfg.get("enabled_sources", []))
    candidates: list[ResearchCandidate] = []
    warnings: list[str] = []

    source_map = {
        "github_trending_ai": fetch_github_trending_ai,
        "hackernews_show_hn": fetch_hackernews_show_hn,
        "rss_feeds": fetch_rss_feeds,
    }
    for key, fn in source_map.items():
        if key not in enabled:
            continue
        try:
            found = fn(research_cfg)
            candidates.extend(found)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, ET.ParseError) as exc:
            warnings.append(f"แหล่งข้อมูล {key} ไม่สามารถเชื่อมต่อได้ชั่วคราว: {exc}")

    return candidates, warnings
