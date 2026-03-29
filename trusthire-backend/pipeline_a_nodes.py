from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, TypedDict
from urllib.parse import urljoin, urlparse

import httpx
import requests
from langgraph.constants import Send
from langgraph.graph import END, START, StateGraph

from database import get_supabase_admin
from qdrant_setup import embed_text, store_chunk
from redis_queue import RedisQueue

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None


class TrustHireState(TypedDict, total=False):
    user_id: str
    github_url: str
    portfolio_url: str
    raw_repos: list[dict[str, Any]]
    raw_portfolio: str
    parsed_chunks: list[dict[str, Any]]
    embeddings_stored: bool
    open_to_work: bool
    redis_job_id: str
    sync_status: str
    error_message: str | None
    github_error: str | None
    portfolio_error: str | None


GITHUB_PARSE_SYSTEM_PROMPT = """You are a technical skill extractor for a hiring platform.
Given a GitHub project README, extract structured information.
Return ONLY valid JSON, no markdown, no explanation."""

GITHUB_PARSE_USER_TEMPLATE = """Extract skills from this GitHub project:

Project: {repo_name}
README: {readme_text}

Return this exact JSON structure:
{{
  "project_name": "string",
  "tech_stack": ["list", "of", "technologies"],
  "problem_solved": "one sentence description",
  "impact_metrics": "any numbers mentioned (users, performance, etc) or null",
  "skills_demonstrated": ["specific", "skills", "shown"],
  "experience_level": "junior|intermediate|senior",
  "project_type": "frontend|backend|fullstack|ml|devops|other"
}}"""

PORTFOLIO_PARSE_PROMPT = """Extract all projects and skills from this portfolio/website text.
Return a JSON array where each item has the same structure as above."""


def _github_headers() -> dict[str, str]:
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _request_with_retries(method: str, url: str, **kwargs: Any) -> requests.Response:
    for attempt in range(3):
        resp = requests.request(method, url, timeout=30, **kwargs)
        if resp.status_code == 429:
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code == 403 and "rate limit" in (resp.text or "").lower():
            time.sleep(2 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp
    raise RuntimeError(f"Request failed after retries: {url}")


def _extract_username(github_url: str) -> str:
    return github_url.rstrip("/").split("/")[-1]


def _fetch_pinned_repo_names(username: str) -> set[str]:
    # Best effort scrape from profile page to prioritize pinned repos.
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
    )
    payload = resp.json()
    if payload.get("encoding") == "base64" and payload.get("content"):
        return base64.b64decode(payload["content"]).decode("utf-8", errors="ignore")
    if payload.get("download_url"):
        dl_resp = _request_with_retries("GET", payload["download_url"])
        return dl_resp.text
    return ""


def github_fetch_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"sync_status": "fetching_github", "raw_repos": []}
    github_url = (state.get("github_url") or "").strip()
    if not github_url:
        return {**state, **out}

    try:
        username = _extract_username(github_url)
        pinned_names = _fetch_pinned_repo_names(username)

        repos: list[dict[str, Any]] = []
        page = 1
        while True:
            resp = _request_with_retries(
                "GET",
                f"https://api.github.com/users/{username}/repos",
                headers=_github_headers(),
                params={"per_page": 100, "page": page, "type": "owner", "sort": "pushed"},
            )
            batch = resp.json()
            if not isinstance(batch, list) or not batch:
                break
            repos.extend(batch)
            if len(batch) < 100:
                break
            page += 1

        cleaned: list[dict[str, Any]] = []
        for repo in repos:
            if repo.get("fork") or repo.get("archived"):
                continue

            repo_name = repo.get("name", "")
            default_branch = repo.get("default_branch", "main")

            try:
                readme = _fetch_readme(username, repo_name, default_branch)
            except Exception:
                readme = ""

            if not readme.strip():
                continue

            languages: list[str] = []
            try:
                lang_resp = _request_with_retries(
                    "GET",
                    repo["languages_url"],
                    headers=_github_headers(),
                )
                lang_payload = lang_resp.json()
                if isinstance(lang_payload, dict):
                    languages = list(lang_payload.keys())
            except Exception:
                languages = []

            cleaned.append(
                {
                    "name": repo_name,
                    "description": repo.get("description"),
                    "readme": readme,
                    "languages": languages,
                    "stargazers_count": repo.get("stargazers_count", 0),
                    "pushed_at": repo.get("pushed_at"),
                    "topics": repo.get("topics", []),
                    "html_url": repo.get("html_url"),
                    "is_pinned": repo_name in pinned_names,
                }
            )

        cleaned.sort(key=lambda r: (not r["is_pinned"], -int(r["stargazers_count"])))
        out["raw_repos"] = cleaned
    except Exception as exc:
        out["github_error"] = f"github_fetch_node failed: {exc}"

    return {**state, **out}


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


def trigger_node(state: TrustHireState) -> TrustHireState:
    return {**state, "sync_status": "pending", "error_message": None}


def _parallel_fetches(_: TrustHireState) -> list[Send]:
    return [Send("github_fetch", {}), Send("portfolio_scrape", {})]


def _normalize_json_text(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    return text


def _is_valid_chunk(chunk: dict[str, Any]) -> bool:
    tech_stack = chunk.get("tech_stack", [])
    return isinstance(tech_stack, list) and len([x for x in tech_stack if str(x).strip()]) > 0


def _chunk_quality(chunk: dict[str, Any]) -> int:
    return (
        len(set(str(x).lower() for x in chunk.get("tech_stack", [])))
        + len(set(str(x).lower() for x in chunk.get("skills_demonstrated", [])))
        + len(str(chunk.get("problem_solved", "")).strip()) // 20
    )


def _tech_overlap_ratio(a: dict[str, Any], b: dict[str, Any]) -> float:
    sa = set(str(x).lower() for x in a.get("tech_stack", []))
    sb = set(str(x).lower() for x in b.get("tech_stack", []))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(1, len(sa | sb))


async def _chat_completion(base_url: str, model: str, api_key: str | None, system: str, user: str) -> str:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=75) as client:
        res = await client.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json={
                "model": model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        res.raise_for_status()
        return res.json()["choices"][0]["message"]["content"]


async def _llm_with_fallback(system: str, user: str) -> str:
    try:
        return await _chat_completion(
            os.getenv("VLLM_8B_URL", "http://localhost:8000/v1"),
            os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
            None,
            system,
            user,
        )
    except Exception:
        return await _chat_completion(
            "https://api.groq.com/openai/v1",
            "llama-3.1-8b-instant",
            os.getenv("GROQ_API_KEY"),
            system,
            user,
        )


async def _parse_json_with_retry(system: str, user: str) -> dict[str, Any] | list[dict[str, Any]] | None:
    for attempt in range(2):
        raw = await _llm_with_fallback(system, user if attempt == 0 else user + "\nReturn ONLY valid JSON.")
        try:
            parsed = json.loads(_normalize_json_text(raw))
            if isinstance(parsed, dict) or isinstance(parsed, list):
                return parsed
        except Exception:
            continue
    return None


async def _parse_repo(repo: dict[str, Any]) -> dict[str, Any] | None:
    prompt = GITHUB_PARSE_USER_TEMPLATE.format(
        repo_name=repo.get("name", "Unknown"),
        readme_text=str(repo.get("readme", ""))[:12000],
    )
    parsed = await _parse_json_with_retry(GITHUB_PARSE_SYSTEM_PROMPT, prompt)
    if not isinstance(parsed, dict):
        return None
    parsed.setdefault("project_name", repo.get("name", "Unknown"))
    if _is_valid_chunk(parsed):
        return parsed
    return None


def _dedup_and_trim(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for chunk in sorted(chunks, key=_chunk_quality, reverse=True):
        duplicate = False
        for existing in kept:
            if _tech_overlap_ratio(chunk, existing) > 0.8:
                duplicate = True
                break
        if not duplicate:
            kept.append(chunk)
        if len(kept) >= 20:
            break
    return kept


async def llm_parse_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"sync_status": "parsing", "parsed_chunks": []}
    repos = state.get("raw_repos", []) or []
    portfolio_text = (state.get("raw_portfolio") or "").strip()

    parsed_chunks: list[dict[str, Any]] = []

    # 1) GitHub repos in batches of 5 (parallel within batch)
    for i in range(0, len(repos), 5):
        batch = repos[i : i + 5]
        results = await asyncio.gather(*[_parse_repo(repo) for repo in batch], return_exceptions=True)
        for item in results:
            if isinstance(item, dict) and _is_valid_chunk(item):
                parsed_chunks.append(item)

    # 2) Portfolio parse (single call that returns array)
    if portfolio_text:
        portfolio_user = f"{PORTFOLIO_PARSE_PROMPT}\n\n{portfolio_text[:15000]}"
        parsed = await _parse_json_with_retry(GITHUB_PARSE_SYSTEM_PROMPT, portfolio_user)
        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict) and _is_valid_chunk(item):
                    parsed_chunks.append(item)

    # 3) Filter empty tech_stack + deduplicate + keep max 20 best chunks
    filtered = [c for c in parsed_chunks if _is_valid_chunk(c)]
    out["parsed_chunks"] = _dedup_and_trim(filtered)

    return {**state, **out}


async def _set_redis_job_status(
    queue: RedisQueue, redis_job_id: str | None, status: str, stage: str, message: str
) -> None:
    if not redis_job_id:
        return
    job = await queue._get(f"job:{redis_job_id}")
    if not job:
        return
    progress_map = {
        "fetching_github": 20,
        "scraping_portfolio": 40,
        "parsing": 60,
        "embedding": 80,
        "complete": 100,
        "error": job.get("progress_percent", 0),
    }
    job.update(
        {
            "status": status,
            "stage": stage,
            "message": message,
            "progress_percent": progress_map.get(stage, job.get("progress_percent", 0)),
        }
    )
    await queue._set(f"job:{redis_job_id}", job)


async def embed_store_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"sync_status": "embedding", "embeddings_stored": False}
    user_id = (state.get("user_id") or "").strip()
    open_to_work = bool(state.get("open_to_work", False))
    parsed_chunks = state.get("parsed_chunks", []) or []
    redis_job_id = state.get("redis_job_id")
    queue = RedisQueue()
    supabase = get_supabase_admin()

    await _set_redis_job_status(
        queue, redis_job_id, "running", "embedding", "Embedding and storing profile chunks"
    )

    stored_count = 0
    chunk_errors: list[str] = []

    for chunk in parsed_chunks:
        text_for_embedding = " | ".join(
            [
                str(chunk.get("project_name", "")),
                ", ".join(chunk.get("tech_stack", []) or []),
                ", ".join(chunk.get("skills_demonstrated", []) or []),
                str(chunk.get("problem_solved", "")),
            ]
        ).strip()

        # Step 3a: embedding retries (3 attempts, fixed 5s delay)
        embedding_ok = False
        for attempt in range(3):
            try:
                _ = await asyncio.to_thread(embed_text, text_for_embedding)
                embedding_ok = True
                break
            except Exception as exc:
                if attempt < 2:
                    await asyncio.sleep(5)
                else:
                    chunk_errors.append(f"embedding failed for '{chunk.get('project_name', '')}': {exc}")
        if not embedding_ok:
            continue

        # Step 1c + 3b: Qdrant write fail should not stop pipeline
        try:
            qdrant_id = await asyncio.to_thread(store_chunk, chunk, user_id, open_to_work)
        except Exception as exc:
            chunk_errors.append(f"qdrant write failed for '{chunk.get('project_name', '')}': {exc}")
            continue

        if not qdrant_id:
            # dedup skip
            continue

        try:
            await asyncio.to_thread(
                lambda: supabase.table("profile_chunks")
                .insert(
                    {
                        "user_id": user_id,
                        "project_name": chunk.get("project_name"),
                        "description": chunk.get("problem_solved"),
                        "tech_stack": chunk.get("tech_stack", []),
                        "skills_demonstrated": chunk.get("skills_demonstrated", []),
                        "impact_metrics": chunk.get("impact_metrics"),
                        "problem_solved": chunk.get("problem_solved"),
                        "source": chunk.get("source", "github"),
                        "qdrant_id": qdrant_id,
                    }
                )
                .execute()
            )
            stored_count += 1
        except Exception as exc:
            chunk_errors.append(f"supabase insert failed for '{chunk.get('project_name', '')}': {exc}")
            continue

    # Step 3c: if all failed
    if parsed_chunks and stored_count == 0:
        out["sync_status"] = "error"
        out["embeddings_stored"] = False
        out["error_message"] = "All chunks failed to embed/store."
        if chunk_errors:
            out["error_message"] += " " + " | ".join(chunk_errors[:3])
        await _set_redis_job_status(queue, redis_job_id, "error", "error", out["error_message"])
        return {**state, **out}

    # Step 2a: update profile sync metadata
    await asyncio.to_thread(
        lambda: supabase.table("profiles")
        .update(
            {
                "last_synced_at": datetime.now(timezone.utc).isoformat(),
                "sync_status": "complete",
            }
        )
        .eq("user_id", user_id)
        .execute()
    )

    out["embeddings_stored"] = True
    out["sync_status"] = "complete"
    if chunk_errors:
        out["error_message"] = " | ".join(chunk_errors[:3])

    await _set_redis_job_status(queue, redis_job_id, "complete", "complete", "Sync complete")
    return {**state, **out}


def build_pipeline_a_graph():
    graph = StateGraph(TrustHireState)
    graph.add_node("trigger", trigger_node)
    graph.add_node("github_fetch", github_fetch_node)
    graph.add_node("portfolio_scrape", portfolio_scrape_node)
    graph.add_node("llm_parse", llm_parse_node)
    graph.add_node("embed_store", embed_store_node)

    graph.add_edge(START, "trigger")
    graph.add_conditional_edges(
        "trigger", _parallel_fetches, ["github_fetch", "portfolio_scrape"]
    )
    # Wait for BOTH nodes before progressing.
    graph.add_edge(["github_fetch", "portfolio_scrape"], "llm_parse")
    graph.add_edge("llm_parse", "embed_store")
    graph.add_edge("embed_store", END)
    return graph.compile()
