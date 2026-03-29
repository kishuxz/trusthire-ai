from __future__ import annotations

import json
import os
from typing import Any

import httpx

from app.database import get_supabase_admin
from app.langgraph.types import TrustHireState
from app.redis_queue import RedisQueue


def _band(score: int) -> str:
    if score >= 85:
        return "top"
    if score >= 70:
        return "strong"
    if score >= 50:
        return "moderate"
    return "low"


async def _roadmap(required: list[str], gaps: list[str], overall: int, seniority: str) -> dict[str, Any]:
    if not gaps:
        return {"roadmap_text": "No critical gaps found.", "top_action": "Apply now", "estimated_score_boost": 0, "timeline": "1 week"}
    prompt = f"""A job seeker has these skill gaps for a {seniority} role:
Gaps: {gaps}
Their current score: {overall}/100
Required skills: {required}

Generate a specific, actionable skill gap roadmap.
Return JSON:
{{
  "roadmap_text": "",
  "top_action": "",
  "estimated_score_boost": 5,
  "timeline": "1 week | 2 weeks | 1 month"
}}"""
    async with httpx.AsyncClient(timeout=90) as client:
        try:
            res = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY', '')}"},
                json={
                    "model": os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile"),
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            res.raise_for_status()
            return json.loads(res.json()["choices"][0]["message"]["content"])
        except Exception:
            return {
                "roadmap_text": f"Focus on {', '.join(gaps[:2])} with one project and measurable outcomes.",
                "top_action": f"Build a portfolio project using {gaps[0]}",
                "estimated_score_boost": 10,
                "timeline": "2 weeks",
            }


async def ranker_node(state: TrustHireState) -> TrustHireState:
    supabase = get_supabase_admin()
    redis = RedisQueue()
    penalty = int(state.get("bias_report", {}).get("bias_penalty", 0))
    ranked: list[dict[str, Any]] = []
    for cand in state.get("scored_candidates", []):
        overall = int(cand.get("overall_score", 0))
        final_score = max(0, overall - penalty)
        band = _band(final_score)
        if band == "low":
            continue
        roadmap = await _roadmap(
            state.get("required_skills", []),
            cand.get("gaps", []),
            overall,
            state.get("seniority_level", "mid"),
        )
        ranked.append(
            {
                "user_id": cand.get("user_id"),
                "overall_score": overall,
                "final_score": final_score,
                "band": band,
                "skill_gap_roadmap": roadmap.get("roadmap_text", ""),
                "hire_recommendation": cand.get("hire_recommendation", "moderate"),
                "skill_evidence": cand.get("skill_evidence", []),
                "gaps": cand.get("gaps", []),
            }
        )
    ranked.sort(key=lambda x: x["final_score"], reverse=True)
    state["final_ranking"] = ranked
    state["match_status"] = "complete"

    job_id = state.get("job_id")
    if job_id:
        for idx, row in enumerate(ranked):
            inserted = (
                supabase.table("matches")
                .insert(
                    {
                        "job_id": job_id,
                        "user_id": row["user_id"],
                        "overall_score": row["overall_score"],
                        "final_score": row["final_score"],
                        "band": row["band"],
                        "skill_evidence": row["skill_evidence"],
                        "gaps": row["gaps"],
                        "bias_risk": state.get("bias_report", {}).get("bias_risk", "low"),
                        "bias_penalty": penalty,
                        "explainability_cards": [
                            c
                            for c in state.get("explainability_cards", [])
                            if c.get("user_id") == row["user_id"]
                        ],
                        "skill_gap_roadmap": row["skill_gap_roadmap"],
                        "hire_recommendation": row["hire_recommendation"],
                    }
                )
                .execute()
                .data
            )
            if idx < 10 and inserted:
                supabase.table("applications").insert(
                    {
                        "match_id": inserted[0]["id"],
                        "job_id": job_id,
                        "user_id": row["user_id"],
                        "status": "shortlisted",
                    }
                ).execute()
        supabase.table("jobs").update({"match_status": "complete"}).eq("id", job_id).execute()

    redis_job_id = state.get("redis_job_id")
    if redis_job_id:
        await redis.complete_job(redis_job_id, {"ranked": len(ranked)})
    return state
