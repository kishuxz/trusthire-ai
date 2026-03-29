from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from app.langgraph.types import TrustHireState


def trigger_node(state: TrustHireState) -> TrustHireState:
    state["sync_status"] = "fetching"
    state["error_message"] = None
    state.setdefault("raw_repos", [])
    state.setdefault("raw_portfolio", "")
    return state


def _github_headers() -> dict[str, str]:
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _safe_get(url: str, params: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
    for attempt in range(3):
        res = requests.get(url, headers=_github_headers(), params=params, timeout=30)
        if res.status_code == 429:
            time.sleep(2 * (attempt + 1))
            continue
        res.raise_for_status()
        return res.json()
    return {}


def github_fetch_node(state: TrustHireState) -> TrustHireState:
    github_url = state.get("github_url", "")
    state["sync_status"] = "fetching"
    if not github_url:
        state["raw_repos"] = []
        return state
    try:
        user = github_url.rstrip("/").split("/")[-1]
        all_repos: list[dict[str, Any]] = []
        page = 1
        while True:
            repos = _safe_get(
                f"https://api.github.com/users/{user}/repos",
                params={"per_page": 100, "page": page, "sort": "pushed"},
            )
            if not repos:
                break
            if not isinstance(repos, list):
                break
            all_repos.extend(repos)
            if len(repos) < 100:
                break
            page += 1

        pinned_names: set[str] = set()
        pinned = _safe_get(f"https://api.github.com/users/{user}/repos", params={"per_page": 6})
        if isinstance(pinned, list):
            pinned_names = {r.get("name", "") for r in pinned}

        cleaned: list[dict[str, Any]] = []
        for repo in all_repos:
            if repo.get("fork") or repo.get("archived"):
                continue
            readme = ""
            try:
                readme_obj = _safe_get(
                    f"https://api.github.com/repos/{user}/{repo['name']}/readme",
                    params={"ref": repo.get("default_branch", "main")},
                )
                if isinstance(readme_obj, dict) and readme_obj.get("download_url"):
                    readme_raw = requests.get(readme_obj["download_url"], timeout=30)
                    if readme_raw.ok:
                        readme = readme_raw.text
            except Exception:
                readme = ""
            if not readme.strip():
                continue
            langs = _safe_get(repo["languages_url"])
            cleaned.append(
                {
                    "name": repo.get("name"),
                    "description": repo.get("description"),
                    "readme": readme,
                    "languages": list(langs.keys()) if isinstance(langs, dict) else [],
                    "stargazers_count": repo.get("stargazers_count", 0),
                    "pushed_at": repo.get("pushed_at"),
                    "topics": repo.get("topics", []),
                    "html_url": repo.get("html_url"),
                    "is_pinned": repo.get("name") in pinned_names,
                }
            )
        cleaned.sort(key=lambda x: (not x["is_pinned"], -x["stargazers_count"]))
        state["raw_repos"] = cleaned
    except Exception as exc:
        state["error_message"] = f"github_fetch failed: {exc}"
        state["raw_repos"] = []
    return state


def _simple_portfolio_scrape(url: str) -> str:
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")
    return soup.get_text("\n", strip=True)


def portfolio_scrape_node(state: TrustHireState) -> TrustHireState:
    state["sync_status"] = "fetching"
    portfolio_url = state.get("portfolio_url", "")
    if not portfolio_url:
        state["raw_portfolio"] = ""
        return state
    key = os.getenv("FIRECRAWL_API_KEY", "")
    try:
        if key:
            res = requests.post(
                "https://api.firecrawl.dev/v1/scrape",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "url": portfolio_url,
                    "formats": ["markdown"],
                    "maxDepth": 2,
                    "includePaths": ["project", "work", "about"],
                },
                timeout=40,
            )
            res.raise_for_status()
            payload = res.json()
            state["raw_portfolio"] = (
                payload.get("data", {}).get("markdown")
                or payload.get("markdown")
                or ""
            )
        else:
            state["raw_portfolio"] = _simple_portfolio_scrape(portfolio_url)
    except Exception:
        try:
            state["raw_portfolio"] = _simple_portfolio_scrape(portfolio_url)
        except Exception as exc:
            state["raw_portfolio"] = ""
            msg = state.get("error_message") or ""
            state["error_message"] = f"{msg} portfolio_scrape failed: {exc}".strip()
    return state
