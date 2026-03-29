from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

import httpx

from database import get_supabase_admin
from state import TrustHireState
from utils.groq_client import groq_chat_json
from utils.qdrant_helpers import embed_text, search_candidates

JD_PARSE_SYSTEM_PROMPT = "You are a job description parser. Extract structured data. Return ONLY valid JSON."
JD_PARSE_USER_TEMPLATE = """Parse this job description:

{jd_text}

Return this exact JSON:
{{
  "required_skills": ["must-have skills"],
  "preferred_skills": ["nice-to-have skills"],
  "ats_keywords": ["exact phrases ATS systems scan for"],
  "seniority_level": "junior|mid|senior|lead|principal",
  "role_type": "frontend|backend|fullstack|ml|devops|design|pm|other",
  "years_experience": null
}}"""


def passes_hard_filters(candidate_profile: dict, job: dict) -> tuple[bool, str]:
    """Returns (passes, reason_if_failed)"""
    job_auth = job.get("work_auth_required", ["any"])
    if not isinstance(job_auth, list):
        job_auth = ["any"]
    if not job_auth or len(job_auth) == 0:
        # skip work auth filter — job accepts all authorizations
        pass
    else:
        if "any" not in job_auth:
            candidate_auth = candidate_profile.get("work_authorization", "other")
            if candidate_auth not in job_auth:
                if job.get("visa_sponsorship") and candidate_auth == "need_sponsorship":
                    pass
                else:
                    return False, f"Work authorization mismatch: candidate={candidate_auth}"

    min_years = job.get("min_years_experience", 0)
    if isinstance(min_years, int) and min_years > 0:
        candidate_years = candidate_profile.get("years_of_experience", 0)
        if not isinstance(candidate_years, int):
            candidate_years = 0
        if candidate_years < (min_years - 2):
            return False, f"Insufficient experience: {candidate_years}yr < {min_years}yr required"

    if job.get("clearance_required") and not candidate_profile.get("has_clearance"):
        return False, "Security clearance required"

    return True, ""


def _normalize_json(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    return text


def safe_json_parse(text: str) -> dict:
    text = re.sub(r"```json|```", "", text).strip()
    # Find outermost { } block
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON found: {text[:200]}")
    return json.loads(text[start : end + 1])


def extract_first_json(text: str) -> dict[str, Any]:
    text = re.sub(r"```json|```", "", text).strip()
    match = re.search(r"\{.*?\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON object found in: {text[:200]}")
    print(f"[jd_parser] parsing response length={len(match.group())}")
    result = safe_json_parse(match.group())
    return result


async def _vllm_parse(jd_text: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=75) as client:
        res = await client.post(
            f"{os.getenv('VLLM_8B_URL', 'http://localhost:8000/v1')}/chat/completions",
            json={
                "model": os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": JD_PARSE_SYSTEM_PROMPT},
                    {"role": "user", "content": JD_PARSE_USER_TEMPLATE.format(jd_text=jd_text[:18000])},
                ],
            },
        )
        res.raise_for_status()
        response_text = _normalize_json(res.json()["choices"][0]["message"]["content"])
        print(f"[jd_parser] parsing response length={len(response_text)}")
        return safe_json_parse(response_text)


async def _parse_jd(jd_text: str) -> dict[str, Any]:
    try:
        return await _vllm_parse(jd_text)
    except Exception:
        parsed = await groq_chat_json(
            system=JD_PARSE_SYSTEM_PROMPT,
            user=JD_PARSE_USER_TEMPLATE.format(jd_text=jd_text[:18000]),
            model=os.getenv("GROQ_MODEL_8B", "llama-3.1-8b-instant"),
            temperature=0.1,
        )
        if isinstance(parsed, str):
            try:
                response_text = parsed
                print(f"[jd_parser] RAW RESPONSE: {response_text}")
                print(f"[jd_parser] raw groq response: {response_text[:300]}")
                print(f"[jd_parser] parsing response length={len(response_text)}")
                import re
                _raw = response_text  # or whatever variable holds the Groq response string
                _raw = re.sub(r"```json|```", "", _raw).strip()
                _start = _raw.find("{")
                _end = _raw.rfind("}")
                if _start == -1 or _end == -1:
                    raise ValueError(f"[jd_parser] no JSON found in: {_raw[:200]}")
                result = json.loads(_raw[_start:_end+1])
                return result
            except Exception:
                return {}
        return parsed if isinstance(parsed, dict) else {}


def _normalize_skills(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()]


async def jd_parser_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"match_status": "searching"}
    jd_text = (state.get("jd_text") or "").strip()
    if not jd_text:
        return {**state, **{"match_status": "error", "error_message": "jd_text is empty"}}

    parsed = await _parse_jd(jd_text)
    required_skills = _normalize_skills(parsed.get("required_skills"))
    preferred_skills = _normalize_skills(parsed.get("preferred_skills"))
    ats_keywords = _normalize_skills(parsed.get("ats_keywords"))
    seniority_level = str(parsed.get("seniority_level") or "mid").strip().lower()
    role_type = str(parsed.get("role_type") or "other").strip().lower()
    years_experience = parsed.get("years_experience")
    if not isinstance(years_experience, int):
        years_experience = None

    jd_embed_text = " | ".join(required_skills + preferred_skills + ats_keywords)
    jd_embedding = await asyncio.to_thread(embed_text, jd_embed_text)
    candidate_chunks = await asyncio.to_thread(search_candidates, jd_embedding, 50)

    grouped: list[dict[str, Any]] = []
    for row in candidate_chunks:
        scores = sorted([float(s) for s in row.get("scores", [])], reverse=True)[:3]
        grouped.append(
            {
                "user_id": row.get("user_id"),
                "chunks": row.get("chunks", []),
                "scores": row.get("scores", []),
                "aggregate_score": (sum(scores) / max(1, len(scores))),
            }
        )
    grouped.sort(key=lambda x: x["aggregate_score"], reverse=True)
    top20 = grouped[:20]

    supabase = get_supabase_admin()
    job_id = state.get("job_id")
    job_constraints: dict[str, Any] = {}
    if job_id:
        try:
            job_row = (
                supabase.table("jobs")
                .select("work_auth_required,visa_sponsorship,min_years_experience,clearance_required")
                .eq("id", job_id)
                .limit(1)
                .execute()
                .data
            )
            if job_row and isinstance(job_row, list):
                job_constraints = job_row[0] or {}
        except Exception:
            job_constraints = {}

    aggregated: list[dict[str, Any]] = []
    for row in top20:
        uid = row.get("user_id")
        if not uid:
            continue
        profile = (
            supabase.table("profiles")
            .select("headline, github_url, portfolio_url, work_authorization, years_of_experience")
            .eq("user_id", uid)
            .limit(1)
            .execute()
            .data
        )
        user = (
            supabase.table("users")
            .select("email")
            .eq("id", uid)
            .limit(1)
            .execute()
            .data
        )
        profile_row = profile[0] if profile else {}
        passes, reason = passes_hard_filters(profile_row, job_constraints)
        print(f"[jd_parser] hard filter: user_id={uid} passed={passes} reason={reason}")
        if not passes:
            continue
        aggregated.append(
            {
                **row,
                "filter_reason": reason,
                "profile": {
                    "name": (user[0]["email"].split("@")[0] if user else ""),
                    "title": (profile_row.get("headline") if profile_row else ""),
                    "github_url": (profile_row.get("github_url") if profile_row else None),
                    "portfolio_url": (profile_row.get("portfolio_url") if profile_row else None),
                    "work_authorization": profile_row.get("work_authorization"),
                    "years_of_experience": profile_row.get("years_of_experience"),
                },
            }
        )

    out.update(
        {
            "required_skills": required_skills,
            "preferred_skills": preferred_skills,
            "ats_keywords": ats_keywords,
            "seniority_level": seniority_level,
            "role_type": role_type,
            "years_experience": years_experience,
            "jd_embedding": jd_embedding,
            "candidate_chunks": candidate_chunks,
            "aggregated_candidates": aggregated,
        }
    )
    return {**state, **out}
