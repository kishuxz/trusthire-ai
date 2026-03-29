from __future__ import annotations

import base64
import os
import re
import time
from typing import Any

import requests

from context import current_sync_context
from state import TrustHireState

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None


def _github_headers() -> dict[str, str]:
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _request_with_retries(method: str, url: str, **kwargs: Any) -> requests.Response:
    for attempt in range(3):
        timeout = kwargs.pop("timeout", 10)
        resp = requests.request(method, url, timeout=timeout, **kwargs)
        if resp.status_code == 429:
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code == 403 and "rate limit" in (resp.text or "").lower():
            time.sleep(2 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp
    raise RuntimeError(f"Request failed after retries: {url}")


def _fetch_pinned_repo_names(username: str) -> set[str]:
    try:
        html = _request_with_retries("GET", f"https://github.com/{username}").text
        pinned: set[str] = set()
        if BeautifulSoup is not None:
            soup = BeautifulSoup(html, "html.parser")
            for a in soup.select(f"a[href^='/{username}/']"):
                href = a.get("href", "")
                parts = href.strip("/").split("/")
                if len(parts) == 2 and parts[0].lower() == username.lower():
                    pinned.add(parts[1])
        else:
            for repo in re.findall(rf'href="/{re.escape(username)}/([^"/]+)"', html):
                pinned.add(repo)
        return pinned
    except Exception:
        return set()


def _fetch_readme(username: str, repo_name: str, default_branch: str) -> str:
    resp = _request_with_retries(
        "GET",
        f"https://api.github.com/repos/{username}/{repo_name}/readme",
        headers=_github_headers(),
        params={"ref": default_branch},
        timeout=5,
    )
    payload = resp.json()
    if payload.get("encoding") == "base64" and payload.get("content"):
        return base64.b64decode(payload["content"]).decode("utf-8", errors="ignore")
    if payload.get("download_url"):
        dl_resp = _request_with_retries("GET", payload["download_url"], timeout=5)
        return dl_resp.text
    return ""


def github_fetch_node(state: dict) -> dict:
    print("[github_fetch] START fetch")
    print(f"[github_fetch] full state: {state}")
    github_url = current_sync_context.get("github_url", "")
    if not github_url:
        github_url = (
            state.get("github_url")
            or state.get("github_url", "")
            or ""
        )
    print(f"[github_fetch] full state keys: {list(state.keys())}")
    print(f"[github_fetch] github_url value: {repr(github_url)}")
    print(f"[github_fetch] github_url type: {type(github_url)}")
    out: dict = {"sync_status": "fetching_github", "raw_repos": []}
    github_url = str(github_url).strip()
    print(f"[github_fetch] github_url from state: {github_url!r}")
    print(f"[github_fetch] GITHUB_TOKEN loaded: {bool(os.getenv('GITHUB_TOKEN'))}")
    if not github_url:
        print("[github_fetch] github_url is empty; returning raw_repos=[]")
        return {**state, **out}
    try:
        username = github_url.rstrip("/").split("/")[-1]
        print(f"[github_fetch] resolved username={username!r}")
        pinned_names = _fetch_pinned_repo_names(username)
        print(f"[github_fetch] pinned repos discovered: {len(pinned_names)}")
        repos: list[dict[str, Any]] = []
        page = 1
        while True:
            resp = _request_with_retries(
                "GET",
                f"https://api.github.com/users/{username}/repos",
                headers=_github_headers(),
                params={"per_page": 100, "page": page, "type": "owner", "sort": "pushed"},
            )
            print(
                f"[github_fetch] /users/{username}/repos page={page} "
                f"status={resp.status_code} remaining={resp.headers.get('X-RateLimit-Remaining')}"
            )
            batch = resp.json()
            print(
                f"[github_fetch] page={page} response_type={type(batch).__name__} "
                f"batch_count={(len(batch) if isinstance(batch, list) else 'n/a')}"
            )
            if not isinstance(batch, list):
                print(f"[github_fetch] unexpected repos payload preview: {str(batch)[:500]!r}")
            if not isinstance(batch, list) or not batch:
                break
            repos.extend(batch)
            if len(repos) >= 20:
                repos = repos[:20]
                print("[github_fetch] reached hard repo limit (20), stopping pagination")
                break
            if len(batch) < 100:
                break
            page += 1

        print(f"[github_fetch] total raw repos from API: {len(repos)}")
        cleaned: list[dict[str, Any]] = []
        for repo in repos:
            if repo.get("fork") or repo.get("archived"):
                continue
            repo_name = repo.get("name", "")
            try:
                readme = _fetch_readme(username, repo_name, repo.get("default_branch", "main"))
            except Exception as exc:
                print(f"[github_fetch] README fetch failed for repo={repo_name!r}: {exc}")
                continue
            if not readme.strip():
                continue
            try:
                langs = _request_with_retries(
                    "GET", repo["languages_url"], headers=_github_headers()
                ).json()
            except Exception as exc:
                print(f"[github_fetch] language fetch failed for repo={repo_name!r}: {exc}")
                langs = {}
            cleaned.append(
                {
                    "name": repo_name,
                    "description": repo.get("description"),
                    "readme": readme,
                    "languages": list(langs.keys()) if isinstance(langs, dict) else [],
                    "stargazers_count": repo.get("stargazers_count", 0),
                    "pushed_at": repo.get("pushed_at"),
                    "topics": repo.get("topics", []),
                    "html_url": repo.get("html_url"),
                    "is_pinned": repo_name in pinned_names,
                }
            )
        cleaned.sort(key=lambda r: (not r["is_pinned"], -int(r["stargazers_count"])))
        raw_repos = sorted(cleaned, key=lambda r: r.get("pushed_at", ""), reverse=True)[:10]
        print(f"[github_fetch] capped to {len(raw_repos)} repos after sorting by pushed_at")
        out["raw_repos"] = raw_repos
        print(f"[github_fetch] cleaned repos written to state raw_repos={len(raw_repos)}")
    except Exception as exc:
        print(f"[github_fetch] fatal error: {exc}")
        out["github_error"] = f"github_fetch_node failed: {exc}"
    print(f"[github_fetch] END fetch raw_repos={len(out.get('raw_repos', []))}")
    return {**state, **out}
