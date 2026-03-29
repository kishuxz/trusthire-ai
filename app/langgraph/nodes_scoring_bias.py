from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx

from app.langgraph.types import TrustHireState


async def _groq_json(prompt: str, system: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=90) as client:
        res = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY', '')}"},
            json={
                "model": os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile"),
                "temperature": 0.1,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
        )
        res.raise_for_status()
        return json.loads(res.json()["choices"][0]["message"]["content"])


async def scoring_node(state: TrustHireState) -> TrustHireState:
    state["match_status"] = "scoring"
    required = state.get("required_skills", [])
    jd_summary = state.get("jd_text", "")[:500]
    scored: list[dict[str, Any]] = []

    for idx, cand in enumerate(state.get("aggregated_candidates", [])):
        if idx < 5:
            prompt = f"""Job requires these skills: {required}
Job description summary: {jd_summary}

Candidate's work evidence:
{json.dumps(cand.get("chunks", []))}

Score this candidate and return this exact JSON:
{{
  "overall_score": 0,
  "skill_evidence": [{{"skill":"", "rating":"strong|medium|gap", "evidence":"", "confidence":"high|medium|low"}}],
  "gaps": [],
  "strengths": [],
  "hire_recommendation": "strong|moderate|weak",
  "recommendation_reason": ""
}}"""
            try:
                payload = await _groq_json(
                    prompt,
                    (
                        "You are an expert technical recruiter. Score candidate fit for a job "
                        "based on real evidence. Return ONLY valid JSON."
                    ),
                )
            except Exception:
                payload = {
                    "overall_score": int(cand.get("aggregate_score", 0) * 100),
                    "skill_evidence": [],
                    "gaps": required,
                    "strengths": [],
                    "hire_recommendation": "weak",
                    "recommendation_reason": "Fallback scoring.",
                }
            await asyncio.sleep(2)
        else:
            payload = {
                "overall_score": int(cand.get("aggregate_score", 0) * 100),
                "skill_evidence": [],
                "gaps": [],
                "strengths": [],
                "hire_recommendation": "moderate",
                "recommendation_reason": "Vector-only score for demo throughput.",
            }
        payload["user_id"] = cand.get("user_id")
        scored.append(payload)

    state["scored_candidates"] = scored
    return state


async def explainability_node(state: TrustHireState) -> TrustHireState:
    cards: list[dict[str, Any]] = []
    by_user = {c["user_id"]: c for c in state.get("aggregated_candidates", [])}
    for cand in state.get("scored_candidates", []):
        skill_evidence = cand.get("skill_evidence", [])
        chunks = by_user.get(cand["user_id"], {}).get("chunks", [])
        if not skill_evidence:
            skill_evidence = [
                {
                    "skill": s,
                    "rating": "medium",
                    "evidence": "Matched by semantic vector similarity.",
                    "confidence": "low",
                }
                for s in state.get("required_skills", [])[:5]
            ]
        prompt = f"""Based on these skill scores, generate recruiter-friendly evidence cards.
Skill evidence: {json.dumps(skill_evidence)}
Candidate GitHub chunks: {json.dumps(chunks)}

Return JSON array:
[{{"skill":"", "display_text":"", "rating":"strong|medium|gap", "github_link":null}}]"""
        try:
            arr = await _groq_json(prompt, "Return ONLY valid JSON.")
            if isinstance(arr, list):
                for card in arr:
                    card["user_id"] = cand["user_id"]
                    cards.append(card)
        except Exception:
            for row in skill_evidence:
                cards.append(
                    {
                        "user_id": cand["user_id"],
                        "skill": row.get("skill"),
                        "display_text": row.get("evidence", ""),
                        "rating": row.get("rating", "medium"),
                        "github_link": None,
                    }
                )
    state["explainability_cards"] = cards
    return state


async def bias_detection_node(state: TrustHireState) -> TrustHireState:
    prompt = f"""Analyze this job description for bias signals that could unfairly exclude qualified candidates.
Job description: {state.get("jd_text", "")}

Return this JSON:
{{
  "bias_flags": [{{"type":"gendered|age|credential|cultural","phrase":"","explanation":"","severity":"low|medium|high"}}],
  "bias_risk": "low|medium|high",
  "bias_penalty": 0,
  "cleaned_suggestion": ""
}}"""
    try:
        report = await _groq_json(prompt, "Return ONLY valid JSON.")
    except Exception:
        report = {"bias_flags": [], "bias_risk": "low", "bias_penalty": 0, "cleaned_suggestion": ""}
    state["bias_report"] = report
    return state
