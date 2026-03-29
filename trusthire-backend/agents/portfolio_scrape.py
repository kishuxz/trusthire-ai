from __future__ import annotations

import os
import re
from urllib.parse import urljoin, urlparse

import requests

from context import current_sync_context
from state import TrustHireState

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None


def _keyword_match(text: str) -> bool:
    t = (text or "").lower()
    return any(x in t for x in ["project", "work", "about"])


def _firecrawl_crawl(url: str) -> str:
    api_key = os.getenv("FIRECRAWL_API_KEY", "")
    if not api_key:
        raise RuntimeError("FIRECRAWL_API_KEY is missing")
    resp = requests.post(
        "https://api.firecrawl.dev/v1/crawl",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "url": url,
            "maxDepth": 2,
            "scrapeOptions": {"formats": ["markdown"]},
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json().get("data", []) or []
    selected: list[str] = []
    for page in data:
        page_url = page.get("url", "")
        markdown = page.get("markdown", "") or ""
        if _keyword_match(page_url) or _keyword_match(markdown):
            selected.append(markdown)
    return "\n\n".join(selected).strip()


def _fallback_static_scrape(root_url: str) -> str:
    visited: set[str] = set()
    collected: list[str] = []

    def crawl(url: str, depth: int) -> None:
        if depth > 2 or url in visited:
            return
        visited.add(url)
        try:
            res = requests.get(url, timeout=20)
            res.raise_for_status()
        except Exception:
            return
        html = res.text
        if BeautifulSoup is not None:
            soup = BeautifulSoup(html, "html.parser")
            text = soup.get_text(" ", strip=True)
            links = [a.get("href") for a in soup.find_all("a", href=True)]
        else:
            text = re.sub(r"<[^>]+>", " ", html)
            links = re.findall(r'href=["\']([^"\']+)["\']', html)
        if _keyword_match(url) or _keyword_match(text):
            collected.append(text)
        for href in links:
            if not href:
                continue
            nxt = urljoin(url, href)
            if urlparse(nxt).netloc == urlparse(root_url).netloc:
                crawl(nxt, depth + 1)

    crawl(root_url, 0)
    return "\n\n".join(collected).strip()


def portfolio_scrape_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"sync_status": "scraping_portfolio", "raw_portfolio": ""}
    portfolio_url = (current_sync_context.get("portfolio_url", "") or "").strip()
    if not portfolio_url:
        portfolio_url = (state.get("portfolio_url") or "").strip()
    if not portfolio_url:
        return {**state, **out}
    try:
        out["raw_portfolio"] = _firecrawl_crawl(portfolio_url)
    except Exception:
        try:
            out["raw_portfolio"] = _fallback_static_scrape(portfolio_url)
        except Exception as exc:
            out["portfolio_error"] = f"portfolio_scrape_node failed: {exc}"
            out["raw_portfolio"] = ""
    return {**state, **out}
