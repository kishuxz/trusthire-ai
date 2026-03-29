from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any

import httpx

from state import TrustHireState
from utils.groq_client import groq_chat_json

GITHUB_PARSE_SYSTEM_PROMPT = """You are a technical skill extractor for a hiring platform.
Given a GitHub project README, extract structured information.
Return ONLY valid JSON, no markdown, no explanation.

Rules for achievement_bullets:
1. ALWAYS start with a strong action verb from this list:
   Built, Developed, Implemented, Designed, Architected, Engineered,
   Deployed, Optimized, Reduced, Improved, Increased, Led, Created,
   Automated, Integrated, Trained, Fine-tuned, Processed, Generated
2. Include the specific technology used in each bullet
3. Include a metric if mentioned in README (%, ms, GB, users, requests/day)
   If no metric: end with the concrete outcome instead
4. Keep each bullet under 25 words
5. If README has fewer than 3 achievements: generate reasonable bullets
   from what IS there — never leave the array empty
6. Do NOT copy README text verbatim — rewrite in resume bullet style
7. XYZ format: "Accomplished [X] as measured by [Y] by doing [Z]"."""

GITHUB_PARSE_USER_TEMPLATE = """Extract skills from this GitHub project:

Project: {repo_name}
README: {readme_text}

Return this exact JSON structure:
{{
  "project_name": "string",
  "tech_stack": ["list", "of", "technologies"],
  "problem_solved": "one sentence description",
  "impact_metrics": "any numbers mentioned or null",
  "skills_demonstrated": ["specific", "skills", "shown"],
  "experience_level": "junior|intermediate|senior",
  "project_type": "frontend|backend|fullstack|ml|devops|other",
  "achievement_bullets": [
    "Action verb + what was built + technology used + metric/outcome",
    "Action verb + what was built + technology used + metric/outcome",
    "Action verb + what was built + technology used + metric/outcome"
  ]
}}"""

PORTFOLIO_PARSE_PROMPT = """Extract all projects and skills from this portfolio/website text.
Return a JSON array where each item has the same structure as above."""

ACTION_VERBS = {
    "built",
    "developed",
    "implemented",
    "designed",
    "architected",
    "engineered",
    "deployed",
    "optimized",
    "reduced",
    "improved",
    "increased",
    "led",
    "created",
    "automated",
    "integrated",
    "trained",
    "fine-tuned",
    "processed",
    "generated",
}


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


def _trim_words(text: str, max_words: int = 25) -> str:
    words = str(text or "").split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words])


def _ensure_achievement_bullets(chunk: dict[str, Any]) -> dict[str, Any]:
    bullets = chunk.get("achievement_bullets", [])
    if not isinstance(bullets, list):
        bullets = []
    normalized: list[str] = []
    project_name = str(chunk.get("project_name", "project")).strip() or "project"
    tech = [str(t).strip() for t in (chunk.get("tech_stack", []) or []) if str(t).strip()]
    tech_label = ", ".join(tech[:2]) if tech else "modern stack"
    impact = str(chunk.get("impact_metrics", "") or "").strip()
    outcome = impact if impact else "a concrete production outcome"

    for raw in bullets:
        line = _trim_words(str(raw).strip())
        if not line:
            continue
        first_word = line.split()[0].strip(".,:;!?").lower()
        if first_word not in ACTION_VERBS:
            line = f"Built {line[0].lower() + line[1:]}" if len(line) > 1 else f"Built {line}"
        if tech and not any(t.lower() in line.lower() for t in tech):
            line = _trim_words(f"{line} using {tech_label}")
        normalized.append(line)
        if len(normalized) == 3:
            break

    while len(normalized) < 3:
        verb = ["Built", "Implemented", "Optimized"][len(normalized)]
        bullet = f"{verb} {project_name} with {tech_label}, delivering {outcome}"
        normalized.append(_trim_words(bullet))

    chunk["achievement_bullets"] = normalized[:3]
    return chunk


async def _vllm_json(system: str, user: str) -> dict[str, Any] | list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=75) as client:
        res = await client.post(
            f"{os.getenv('VLLM_8B_URL', 'http://localhost:8000/v1')}/chat/completions",
            json={
                "model": os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        res.raise_for_status()
        content = res.json()["choices"][0]["message"]["content"]
        print(f"[llm_parse] vLLM raw response preview: {content[:400]!r}")
        parsed = json.loads(_normalize_json_text(content))
        if isinstance(parsed, dict) or isinstance(parsed, list):
            return parsed
        raise ValueError("Unexpected JSON shape from vLLM")


async def _json_with_fallback(system: str, user: str) -> dict[str, Any] | list[dict[str, Any]]:
    try:
        return await _vllm_json(system, user)
    except Exception as vllm_exc:
        print(f"[llm_parse] vLLM call failed, switching to Groq fallback: {vllm_exc}")
        print(f"[llm_parse] GROQ_API_KEY loaded: {bool(os.getenv('GROQ_API_KEY'))}")
        for groq_attempt in range(2):
            try:
                # Rate-limit Groq calls to avoid 429 on free-tier limits.
                time.sleep(4)
                groq_resp = await groq_chat_json(
                    system=system,
                    user=user,
                    model=os.getenv("GROQ_MODEL_8B", "llama-3.1-8b-instant"),
                    temperature=0.1,
                )
                print(f"[llm_parse] Groq response preview: {str(groq_resp)[:400]!r}")
                return groq_resp
            except Exception as groq_exc:
                err = str(groq_exc).lower()
                is_rate_limited = "429" in err or "too many requests" in err
                print(f"[llm_parse] Groq fallback failed attempt={groq_attempt + 1}/2: {groq_exc}")
                if is_rate_limited and groq_attempt == 0:
                    print("[llm_parse] Groq 429 received; sleeping 15s before one retry")
                    time.sleep(15)
                    continue
                raise RuntimeError(
                    f"Both vLLM and Groq failed: vLLM={vllm_exc}; Groq={groq_exc}"
                ) from groq_exc
        raise RuntimeError(f"Both vLLM and Groq failed: vLLM={vllm_exc}; Groq retries exhausted")


async def _parse_json_with_retry(system: str, user: str) -> dict[str, Any] | list[dict[str, Any]] | None:
    for attempt in range(2):
        try:
            raw = await _json_with_fallback(
                system,
                user if attempt == 0 else user + "\nReturn ONLY valid JSON with correct schema.",
            )
            if isinstance(raw, dict) or isinstance(raw, list):
                return raw
        except Exception as exc:
            err = str(exc).lower()
            if "429" in err or "too many requests" in err:
                return None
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
    parsed = _ensure_achievement_bullets(parsed)
    return parsed if _is_valid_chunk(parsed) else None


def _fallback_chunk_from_repo(repo: dict[str, Any]) -> dict[str, Any] | None:
    languages = repo.get("languages", []) or []
    if not isinstance(languages, list):
        languages = []
    if not languages:
        return None
    return {
        "project_name": repo.get("name", "Unknown"),
        "tech_stack": languages,
        "skills_demonstrated": languages,
        "problem_solved": repo.get("description") or "",
        "impact_metrics": None,
        "source": "github",
        "achievement_bullets": [
            _trim_words(
                f"Built {repo.get('name', 'project')} using {', '.join(languages[:2])} to solve {repo.get('description') or 'a practical engineering problem'}"
            ),
            _trim_words(
                f"Implemented {repo.get('name', 'project')} with {', '.join(languages[:2])}, improving delivery of core features"
            ),
            _trim_words(
                f"Optimized {repo.get('name', 'project')} architecture with {', '.join(languages[:2])}, enabling maintainable production workflows"
            ),
        ],
    }


def _dedup_and_trim(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for chunk in sorted(chunks, key=_chunk_quality, reverse=True):
        if any(_tech_overlap_ratio(chunk, x) > 0.8 for x in kept):
            continue
        kept.append(chunk)
        if len(kept) >= 20:
            break
    return kept


async def llm_parse_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"sync_status": "parsing", "parsed_chunks": []}
    raw_repos = state.get("raw_repos", []) or []
    raw_repos = raw_repos[:8]
    print(f"[llm_parse] processing {len(raw_repos)} repos (capped at 8)")
    portfolio_text = (state.get("raw_portfolio") or "").strip()
    print(f"[llm_parse] raw_repos received: {len(raw_repos)}")
    print(f"[llm_parse] raw_portfolio chars received: {len(portfolio_text)}")
    print(f"[llm_parse] GROQ_API_KEY loaded: {bool(os.getenv('GROQ_API_KEY'))}")

    parsed_chunks: list[dict[str, Any]] = []
    fallback_chunks: list[dict[str, Any]] = []
    for repo in raw_repos:
        item = await _parse_repo(repo)
        if isinstance(item, dict) and _is_valid_chunk(item):
            parsed_chunks.append(item)
        else:
            fallback = _fallback_chunk_from_repo(repo)
            if fallback:
                fallback_chunks.append(fallback)

    if portfolio_text:
        try:
            parsed = await _parse_json_with_retry(
                GITHUB_PARSE_SYSTEM_PROMPT,
                f"{PORTFOLIO_PARSE_PROMPT}\n\n{portfolio_text[:15000]}",
            )
            print(f"[llm_parse] portfolio LLM parsed preview: {str(parsed)[:400]!r}")
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and _is_valid_chunk(item):
                        parsed_chunks.append(_ensure_achievement_bullets(item))
        except Exception as exc:
            print(f"[llm_parse] portfolio parse failed: {exc}")

    if not parsed_chunks and fallback_chunks:
        print(f"[llm_parse] LLM parsing produced no valid chunks; using {len(fallback_chunks)} repo fallback chunks")
        parsed_chunks = fallback_chunks
    elif fallback_chunks:
        print(
            f"[llm_parse] using mixed output: valid_llm_chunks={len(parsed_chunks)} "
            f"fallback_chunks_available={len(fallback_chunks)}"
        )

    final_chunks = _dedup_and_trim(parsed_chunks)
    print(f"[llm_parse] returning parsed_chunks count: {len(final_chunks)}")
    out["parsed_chunks"] = final_chunks
    return {**state, **out}
