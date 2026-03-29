from __future__ import annotations

import json
import os
from typing import Any

import httpx

from app.database import get_supabase_admin
from app.langgraph.types import TrustHireState
from app.qdrant_setup import embed_text, search_candidates


async def _llm_parse_jd(jd_text: str) -> dict[str, Any]:
    prompt = f"""Parse this job description:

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
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            res = await client.post(
                f"{os.getenv('VLLM_8B_URL', 'http://localhost:8000/v1')}/chat/completions",
                json={
                    "model": os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are a job description parser. Extract structured data. Return ONLY valid JSON.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                },
            )
            res.raise_for_status()
            return json.loads(res.json()["choices"][0]["message"]["content"])
        except Exception:
            res = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY', '')}"},
                json={
                    "model": os.getenv("GROQ_MODEL_8B", "llama-3.1-8b-instant"),
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are a job description parser. Extract structured data. Return ONLY valid JSON.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                },
            )
            res.raise_for_status()
            return json.loads(res.json()["choices"][0]["message"]["content"])


async def jd_parser_node(state: TrustHireState) -> TrustHireState:
    state["match_status"] = "searching"
    parsed = await _llm_parse_jd(state.get("jd_text", ""))
    state["required_skills"] = parsed.get("required_skills", [])
    state["preferred_skills"] = parsed.get("preferred_skills", [])
    state["ats_keywords"] = parsed.get("ats_keywords", [])
    state["seniority_level"] = parsed.get("seniority_level", "mid")
    return state


async def embed_search_node(state: TrustHireState) -> TrustHireState:
    text = " ".join(
        state.get("required_skills", [])
        + state.get("preferred_skills", [])
        + state.get("ats_keywords", [])
    )
    jd_embedding = embed_text(text)
    chunks = search_candidates(jd_embedding, limit=50)
    state["jd_embedding"] = jd_embedding
    state["candidate_chunks"] = chunks
    return state


async def aggregation_node(state: TrustHireState) -> TrustHireState:
    supabase = get_supabase_admin()
    grouped = []
    for row in state.get("candidate_chunks", []):
        scores = sorted(row.get("scores", []), reverse=True)[:3]
        row["aggregate_score"] = sum(scores) / max(1, len(scores))
        grouped.append(row)
    grouped.sort(key=lambda x: x["aggregate_score"], reverse=True)
    top20 = grouped[:20]

    out: list[dict[str, Any]] = []
    for row in top20:
        uid = row.get("user_id")
        profile = (
            supabase.table("profiles")
            .select("headline, github_url, portfolio_url")
            .eq("user_id", uid)
            .limit(1)
            .execute()
            .data
        )
        out.append(
            {
                "user_id": uid,
                "aggregate_score": row["aggregate_score"],
                "chunks": row.get("chunks", []),
                "profile": profile[0] if profile else {},
            }
        )
    state["aggregated_candidates"] = out
    return state
