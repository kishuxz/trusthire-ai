from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx

from app.langgraph.types import TrustHireState

GITHUB_SYSTEM_PROMPT = (
    "You are a technical skill extractor for a hiring platform. "
    "Given a GitHub project README, extract structured information. "
    "Return ONLY valid JSON, no markdown, no explanation."
)

GITHUB_USER_TEMPLATE = """
Extract skills from this GitHub project:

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
}}
"""

PORTFOLIO_PROMPT = """
Extract all projects and skills from this portfolio/website text.
Return a JSON array where each item has the same structure as above.
"""


async def _chat_completion(
    base_url: str, model: str, system: str, user: str, api_key: str | None = None
) -> str:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.1,
            },
        )
        res.raise_for_status()
        return res.json()["choices"][0]["message"]["content"]


def _validate_chunk(chunk: dict[str, Any]) -> bool:
    return bool(chunk.get("tech_stack"))


def _tech_overlap(a: dict[str, Any], b: dict[str, Any]) -> float:
    sa = set(x.lower() for x in a.get("tech_stack", []))
    sb = set(x.lower() for x in b.get("tech_stack", []))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(1, len(sa | sb))


def _quality(chunk: dict[str, Any]) -> int:
    return len(chunk.get("tech_stack", [])) + len(chunk.get("skills_demonstrated", []))


async def _extract_repo(repo: dict[str, Any]) -> dict[str, Any] | None:
    user = GITHUB_USER_TEMPLATE.format(
        repo_name=repo.get("name", ""),
        readme_text=repo.get("readme", "")[:12_000],
    )
    try:
        raw = await _chat_completion(
            os.getenv("VLLM_8B_URL", "http://localhost:8000/v1"),
            os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
            GITHUB_SYSTEM_PROMPT,
            user,
        )
    except Exception:
        raw = await _chat_completion(
            "https://api.groq.com/openai/v1",
            os.getenv("GROQ_MODEL_8B", "llama-3.1-8b-instant"),
            GITHUB_SYSTEM_PROMPT,
            user,
            api_key=os.getenv("GROQ_API_KEY"),
        )
    for _ in range(2):
        try:
            chunk = json.loads(raw)
            if isinstance(chunk, dict):
                chunk["source"] = "github"
                return chunk
            return None
        except Exception:
            raw = await _chat_completion(
                os.getenv("VLLM_8B_URL", "http://localhost:8000/v1"),
                os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
                GITHUB_SYSTEM_PROMPT,
                user + "\nReturn strict JSON only.",
            )
    return None


async def llm_parse_node(state: TrustHireState) -> TrustHireState:
    state["sync_status"] = "parsing"
    repos = state.get("raw_repos", [])
    parsed: list[dict[str, Any]] = []

    for i in range(0, len(repos), 5):
        batch = repos[i : i + 5]
        out = await asyncio.gather(*[_extract_repo(r) for r in batch], return_exceptions=True)
        for item in out:
            if isinstance(item, dict) and _validate_chunk(item):
                parsed.append(item)

    raw_portfolio = state.get("raw_portfolio", "").strip()
    if raw_portfolio:
        try:
            raw = await _chat_completion(
                os.getenv("VLLM_8B_URL", "http://localhost:8000/v1"),
                os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
                GITHUB_SYSTEM_PROMPT,
                f"{PORTFOLIO_PROMPT}\n\n{raw_portfolio[:12000]}",
            )
        except Exception:
            raw = "[]"
        try:
            arr = json.loads(raw)
            if isinstance(arr, list):
                for item in arr:
                    if isinstance(item, dict):
                        item["source"] = "portfolio"
                        if _validate_chunk(item):
                            parsed.append(item)
        except Exception:
            pass

    deduped: list[dict[str, Any]] = []
    for chunk in sorted(parsed, key=_quality, reverse=True):
        if any(_tech_overlap(chunk, existing) > 0.8 for existing in deduped):
            continue
        deduped.append(chunk)
        if len(deduped) >= 20:
            break

    state["parsed_chunks"] = deduped
    return state
