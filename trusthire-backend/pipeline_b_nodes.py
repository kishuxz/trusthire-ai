from __future__ import annotations

import asyncio
import json
import os
from typing import Any, TypedDict

import httpx

from database import get_supabase_admin
from qdrant_setup import embed_text, search_candidates


class TrustHireMatchState(TypedDict, total=False):
    job_id: str
    jd_text: str
    required_skills: list[str]
    preferred_skills: list[str]
    ats_keywords: list[str]
    seniority_level: str
    role_type: str
    years_experience: int | None
    jd_embedding: list[float]
    candidate_chunks: list[dict[str, Any]]
    aggregated_candidates: list[dict[str, Any]]
    scored_candidates: list[dict[str, Any]]
    explainability_cards: list[dict[str, Any]]
    bias_report: dict[str, Any]
    final_ranking: list[dict[str, Any]]
    redis_job_id: str
    match_status: str
    error_message: str | None


JD_PARSE_SYSTEM_PROMPT = (
    "You are a job description parser. Extract structured data. Return ONLY valid JSON."
)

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

SCORING_SYSTEM_PROMPT = """You are an expert technical recruiter. Score candidate fit for a job based on their real work evidence.
Be specific and evidence-based. Never make up evidence. If you don't see it, mark it as a gap.
Return ONLY valid JSON."""

SCORING_USER_TEMPLATE = """Job requires these skills: {required_skills}
Job description summary: {jd_summary}

Candidate's work evidence:
{candidate_chunks_formatted}

Score this candidate and return this exact JSON:
{{
  "overall_score": 0,
  "skill_evidence": [
    {{
      "skill": "skill name",
      "rating": "strong|medium|gap",
      "evidence": "specific evidence from their work or 'Not found in profile'",
      "confidence": "high|medium|low"
    }}
  ],
  "gaps": ["list of required skills not found"],
  "strengths": ["top 3 strongest points"],
  "hire_recommendation": "strong|moderate|weak",
  "recommendation_reason": "one sentence"
}}"""

EXPLAINABILITY_PROMPT = """Based on these skill scores, generate recruiter-friendly evidence cards.
Format each skill like a human recruiter would describe it.

Skill evidence: {skill_evidence_json}
Candidate GitHub chunks: {chunks}

Return JSON array:
[
  {{
    "skill": "React",
    "display_text": "Strong — 3 repos including 'e-commerce-dashboard' (200+ stars)",
    "rating": "strong|medium|gap",
    "github_link": null
  }}
]"""

BIAS_PROMPT_TEMPLATE = """Analyze this job description for bias signals that could unfairly exclude qualified candidates.

Job description: {jd_text}

Check for:
1. Gendered language (rockstar, ninja, aggressive, dominant, nurturing)
2. Age bias (recent graduate, young, digital native, years of experience > 5 without justification)
3. Elite institution preference (top university, Ivy League, FAANG only)
4. Cultural exclusion signals
5. Unnecessary credential inflation

Return this JSON:
{{
  "bias_flags": [
    {{
      "type": "gendered|age|credential|cultural",
      "phrase": "exact phrase from JD",
      "explanation": "why this is a bias signal",
      "severity": "low|medium|high"
    }}
  ],
  "bias_risk": "low|medium|high",
  "bias_penalty": 0,
  "cleaned_suggestion": "optional rewrite suggestion for the worst flag"
}}"""

ROADMAP_PROMPT_TEMPLATE = """A job seeker has these skill gaps for a {seniority_level} {role_type} role:
Gaps: {gaps}
Their current score: {overall_score}/100
Required skills: {required_skills}

Generate a specific, actionable skill gap roadmap.
Return JSON:
{{
  "roadmap_text": "2-3 sentence specific advice",
  "top_action": "single most impactful thing to do",
  "estimated_score_boost": 5,
  "timeline": "1 week"
}}"""


def _normalize_json(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    return text


async def _chat_json(
    base_url: str, model: str, system: str, user: str, api_key: str | None = None
) -> dict[str, Any]:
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
        content = res.json()["choices"][0]["message"]["content"]
        return json.loads(_normalize_json(content))


async def _chat_any(
    base_url: str, model: str, system: str, user: str, api_key: str | None = None
) -> dict[str, Any] | list[dict[str, Any]]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=90) as client:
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
        content = res.json()["choices"][0]["message"]["content"]
        parsed = json.loads(_normalize_json(content))
        if isinstance(parsed, dict) or isinstance(parsed, list):
            return parsed
        raise ValueError("Unexpected JSON type from model")


async def _parse_jd(jd_text: str) -> dict[str, Any]:
    prompt = JD_PARSE_USER_TEMPLATE.format(jd_text=jd_text[:18000])
    try:
        return await _chat_json(
            base_url=os.getenv("VLLM_8B_URL", "http://localhost:8000/v1"),
            model=os.getenv("VLLM_8B_MODEL", "trusthire-8b"),
            system=JD_PARSE_SYSTEM_PROMPT,
            user=prompt,
        )
    except Exception:
        return await _chat_json(
            base_url="https://api.groq.com/openai/v1",
            model="llama-3.1-8b-instant",
            api_key=os.getenv("GROQ_API_KEY"),
            system=JD_PARSE_SYSTEM_PROMPT,
            user=prompt,
        )


def _normalize_skills(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()]


def _as_grouped_chunk_rows(candidate_chunks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """
    Handles either:
    1) grouped rows from search_candidates() -> {user_id, chunks, scores}
    2) raw rows with {user_id, score, payload/chunk}
    """
    grouped: dict[str, dict[str, Any]] = {}
    for row in candidate_chunks:
        uid = row.get("user_id")
        if not uid:
            continue

        grouped.setdefault(uid, {"user_id": uid, "scores": [], "chunks": []})

        # grouped format path
        if isinstance(row.get("scores"), list) and isinstance(row.get("chunks"), list):
            grouped[uid]["scores"].extend(
                [float(s) for s in row.get("scores", []) if isinstance(s, (int, float))]
            )
            grouped[uid]["chunks"].extend(row.get("chunks", []))
            continue

        # raw format path
        score = row.get("score", row.get("similarity"))
        if isinstance(score, (int, float)):
            grouped[uid]["scores"].append(float(score))
        chunk = row.get("chunk")
        if isinstance(chunk, dict):
            grouped[uid]["chunks"].append(chunk)
        elif isinstance(row.get("payload"), dict) and isinstance(row["payload"].get("chunk"), dict):
            grouped[uid]["chunks"].append(row["payload"]["chunk"])
    return grouped


async def jd_parser_vector_search_node(state: TrustHireMatchState) -> TrustHireMatchState:
    """
    Agent 5: JD Parser + Vector Search + Candidate Aggregation.
    Input: job_id, jd_text
    Output: required_skills, preferred_skills, ats_keywords, seniority_level,
            jd_embedding, candidate_chunks, aggregated_candidates
    """
    out: TrustHireMatchState = {"match_status": "searching"}
    jd_text = (state.get("jd_text") or "").strip()
    if not jd_text:
        out["match_status"] = "error"
        out["error_message"] = "jd_text is empty"
        return {**state, **out}

    # Part 1: JD parsing
    parsed = await _parse_jd(jd_text)
    required_skills = _normalize_skills(parsed.get("required_skills"))
    preferred_skills = _normalize_skills(parsed.get("preferred_skills"))
    ats_keywords = _normalize_skills(parsed.get("ats_keywords"))
    seniority_level = str(parsed.get("seniority_level") or "mid").strip().lower()
    role_type = str(parsed.get("role_type") or "other").strip().lower()
    years_experience = parsed.get("years_experience")
    if not isinstance(years_experience, int):
        years_experience = None

    # Part 2: JD embedding
    jd_embed_text = " | ".join(required_skills + preferred_skills + ats_keywords)
    jd_embedding = await __import__("asyncio").to_thread(embed_text, jd_embed_text)

    # Part 3: Qdrant search (open_to_work filter applied in helper)
    candidate_chunks = await __import__("asyncio").to_thread(search_candidates, jd_embedding, 50)

    # Part 4: Aggregate and enrich top 20 users
    grouped = _as_grouped_chunk_rows(candidate_chunks)
    aggregated: list[dict[str, Any]] = []
    for uid, row in grouped.items():
        scores = sorted([float(s) for s in row.get("scores", [])], reverse=True)[:3]
        aggregate_score = sum(scores) / max(1, len(scores))
        aggregated.append(
            {
                "user_id": uid,
                "aggregate_score": aggregate_score,
                "scores": row.get("scores", []),
                "chunks": row.get("chunks", []),
            }
        )
    aggregated.sort(key=lambda x: x["aggregate_score"], reverse=True)
    top20 = aggregated[:20]

    supabase = get_supabase_admin()
    enriched: list[dict[str, Any]] = []
    for row in top20:
        uid = row["user_id"]
        profile = (
            supabase.table("profiles")
            .select("headline, github_url, portfolio_url")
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
        enriched.append(
            {
                **row,
                "profile": {
                    "name": (user[0]["email"].split("@")[0] if user else ""),
                    "title": (profile[0].get("headline") if profile else ""),
                    "github_url": (profile[0].get("github_url") if profile else None),
                    "portfolio_url": (profile[0].get("portfolio_url") if profile else None),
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
            "aggregated_candidates": enriched,
        }
    )
    return {**state, **out}


def _band(score: int) -> str:
    if score >= 85:
        return "top"
    if score >= 70:
        return "strong"
    if score >= 50:
        return "moderate"
    return "low"


async def _set_match_job_complete(redis_job_id: str | None) -> None:
    if not redis_job_id:
        return
    try:
        from redis_queue import RedisQueue

        queue = RedisQueue()
        job = await queue._get(f"job:{redis_job_id}")
        if not job:
            return
        job.update(
            {
                "status": "complete",
                "stage": "complete",
                "message": "Matching complete",
                "progress_percent": 100,
            }
        )
        await queue._set(f"job:{redis_job_id}", job)
    except Exception:
        pass


async def scoring_explainability_bias_node(state: TrustHireMatchState) -> TrustHireMatchState:
    """
    Agent 6: Scoring + Explainability + Bias detection.
    - Top 5 candidates: deep scoring using Groq 70B
    - Remaining 15: vector-only score fallback
    - Bias detection run once for JD
    - Adds final_score and band per candidate
    """
    out: TrustHireMatchState = {"match_status": "scoring"}
    required_skills = state.get("required_skills", []) or []
    jd_text = (state.get("jd_text") or "").strip()
    aggregated_candidates = state.get("aggregated_candidates", []) or []

    model = os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile")
    groq_base = "https://api.groq.com/openai/v1"
    groq_key = os.getenv("GROQ_API_KEY")

    # Part 3: Bias detection (one call)
    try:
        bias_any = await _chat_any(
            base_url=groq_base,
            model=model,
            api_key=groq_key,
            system="Return ONLY valid JSON.",
            user=BIAS_PROMPT_TEMPLATE.format(jd_text=jd_text[:6000]),
        )
        bias_report = bias_any if isinstance(bias_any, dict) else {}
    except Exception:
        bias_report = {
            "bias_flags": [],
            "bias_risk": "low",
            "bias_penalty": 0,
            "cleaned_suggestion": "",
        }
    bias_penalty = int(bias_report.get("bias_penalty", 0) or 0)
    bias_penalty = max(0, min(15, bias_penalty))

    scored_candidates: list[dict[str, Any]] = []
    explainability_cards: list[dict[str, Any]] = []
    jd_summary = jd_text[:500]

    # Part 1 + 2 with rate limiting (2s/candidate)
    for idx, candidate in enumerate(aggregated_candidates[:20]):
        user_id = candidate.get("user_id")
        chunks = candidate.get("chunks", [])

        if idx < 5:
            # Deep LLM scoring
            scoring_prompt = SCORING_USER_TEMPLATE.format(
                required_skills=required_skills,
                jd_summary=jd_summary,
                candidate_chunks_formatted=json.dumps(chunks)[:12000],
            )
            try:
                score_any = await _chat_any(
                    base_url=groq_base,
                    model=model,
                    api_key=groq_key,
                    system=SCORING_SYSTEM_PROMPT,
                    user=scoring_prompt,
                )
                score_payload = score_any if isinstance(score_any, dict) else {}
            except Exception:
                score_payload = {}

            overall_score = int(score_payload.get("overall_score", 0) or 0)
            skill_evidence = score_payload.get("skill_evidence", [])
            if not isinstance(skill_evidence, list):
                skill_evidence = []
            gaps = score_payload.get("gaps", [])
            strengths = score_payload.get("strengths", [])
            hire_recommendation = str(score_payload.get("hire_recommendation", "moderate"))
            recommendation_reason = str(score_payload.get("recommendation_reason", "Fallback scoring."))
        else:
            # Vector-only for remaining 15
            aggregate_score = float(candidate.get("aggregate_score", 0.0))
            overall_score = int(max(0, min(100, round(aggregate_score * 100))))
            found_skills = set()
            for ch in chunks:
                for s in ch.get("skills_demonstrated", []) or []:
                    found_skills.add(str(s).lower())
            gaps = [s for s in required_skills if str(s).lower() not in found_skills]
            strengths = list(found_skills)[:3]
            skill_evidence = [
                {
                    "skill": s,
                    "rating": ("gap" if s in gaps else "medium"),
                    "evidence": (
                        "Not found in profile"
                        if s in gaps
                        else "Matched through vector similarity and project signals."
                    ),
                    "confidence": ("low" if s in gaps else "medium"),
                }
                for s in required_skills[:8]
            ]
            hire_recommendation = "moderate" if overall_score >= 60 else "weak"
            recommendation_reason = "Vector-based fallback scoring for demo throughput."

        final_score = max(0, overall_score - bias_penalty)
        band = _band(final_score)
        scored = {
            "user_id": user_id,
            "overall_score": overall_score,
            "final_score": final_score,
            "band": band,
            "skill_evidence": skill_evidence,
            "gaps": gaps if isinstance(gaps, list) else [],
            "strengths": strengths if isinstance(strengths, list) else [],
            "hire_recommendation": hire_recommendation,
            "recommendation_reason": recommendation_reason,
        }
        scored_candidates.append(scored)

        # Part 2: explainability cards per candidate
        try:
            explain_any = await _chat_any(
                base_url=groq_base,
                model=model,
                api_key=groq_key,
                system="Return ONLY valid JSON.",
                user=EXPLAINABILITY_PROMPT.format(
                    skill_evidence_json=json.dumps(skill_evidence)[:8000],
                    chunks=json.dumps(chunks)[:8000],
                ),
            )
            cards = explain_any if isinstance(explain_any, list) else []
        except Exception:
            cards = []

        if not cards:
            cards = [
                {
                    "skill": row.get("skill", ""),
                    "display_text": row.get("evidence", "No evidence found"),
                    "rating": row.get("rating", "gap"),
                    "github_link": None,
                }
                for row in skill_evidence[:8]
            ]

        for card in cards:
            if isinstance(card, dict):
                explainability_cards.append({"user_id": user_id, **card})

        await asyncio.sleep(2)

    out["scored_candidates"] = scored_candidates
    out["explainability_cards"] = explainability_cards
    out["bias_report"] = bias_report
    return {**state, **out}


async def ranker_roadmap_node(state: TrustHireMatchState) -> TrustHireMatchState:
    """
    Agent 7: Final ranking + roadmap + persistence.
    Input: scored_candidates, bias_report, required_skills, jd_text
    Output: final_ranking, match_status='complete'
    """
    out: TrustHireMatchState = {"match_status": "complete"}
    scored_candidates = state.get("scored_candidates", []) or []
    bias_report = state.get("bias_report", {}) or {}
    required_skills = state.get("required_skills", []) or []
    role_type = str(state.get("role_type", "other"))
    seniority_level = str(state.get("seniority_level", "mid"))
    job_id = state.get("job_id")
    redis_job_id = state.get("redis_job_id")
    explainability_cards = state.get("explainability_cards", []) or []

    model = os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile")
    groq_base = "https://api.groq.com/openai/v1"
    groq_key = os.getenv("GROQ_API_KEY")
    bias_penalty = int(bias_report.get("bias_penalty", 0) or 0)
    bias_penalty = max(0, min(15, bias_penalty))

    # PART 1: Final scoring + band + remove low
    ranked: list[dict[str, Any]] = []
    for cand in scored_candidates:
        overall = int(cand.get("overall_score", 0) or 0)
        final_score = max(0, overall - bias_penalty)
        band = _band(final_score)
        if band == "low":
            continue
        ranked.append(
            {
                **cand,
                "final_score": final_score,
                "band": band,
            }
        )
    ranked.sort(key=lambda x: int(x.get("final_score", 0)), reverse=True)

    # PART 2: Roadmap for candidates with gaps
    for cand in ranked:
        gaps = cand.get("gaps", [])
        if not isinstance(gaps, list) or not gaps:
            cand["skill_gap_roadmap"] = "No critical gaps identified."
            continue
        try:
            roadmap_any = await _chat_any(
                base_url=groq_base,
                model=model,
                api_key=groq_key,
                system="Return ONLY valid JSON.",
                user=ROADMAP_PROMPT_TEMPLATE.format(
                    seniority_level=seniority_level,
                    role_type=role_type,
                    gaps=gaps,
                    overall_score=int(cand.get("overall_score", 0) or 0),
                    required_skills=required_skills,
                ),
            )
            roadmap = roadmap_any if isinstance(roadmap_any, dict) else {}
        except Exception:
            roadmap = {
                "roadmap_text": f"Focus on {', '.join(map(str, gaps[:2]))} with one measurable project.",
                "top_action": f"Build and ship a project demonstrating {gaps[0]}",
                "estimated_score_boost": 10,
                "timeline": "2 weeks",
            }
        cand["skill_gap_roadmap"] = roadmap.get("roadmap_text", "")
        cand["roadmap_top_action"] = roadmap.get("top_action", "")
        cand["estimated_score_boost"] = int(roadmap.get("estimated_score_boost", 10) or 10)
        cand["roadmap_timeline"] = roadmap.get("timeline", "2 weeks")

    # PART 3 + 4: Save to DB and notify seekers via matches table rows
    if job_id:
        supabase = get_supabase_admin()
        inserted_match_ids: list[str] = []
        for idx, cand in enumerate(ranked):
            user_id = cand.get("user_id")
            if not user_id:
                continue
            cards = [c for c in explainability_cards if c.get("user_id") == user_id]
            row = (
                supabase.table("matches")
                .upsert(
                    {
                        "job_id": job_id,
                        "user_id": user_id,
                        "overall_score": int(cand.get("overall_score", 0) or 0),
                        "final_score": int(cand.get("final_score", 0) or 0),
                        "band": cand.get("band"),
                        "skill_evidence": cand.get("skill_evidence", []),
                        "gaps": cand.get("gaps", []),
                        "bias_risk": bias_report.get("bias_risk", "low"),
                        "bias_penalty": bias_penalty,
                        "explainability_cards": cards,
                        "skill_gap_roadmap": cand.get("skill_gap_roadmap", ""),
                        "hire_recommendation": cand.get("hire_recommendation", "moderate"),
                    },
                    on_conflict="job_id,user_id",
                )
                .execute()
                .data
            )
            if row and isinstance(row, list) and row[0].get("id"):
                inserted_match_ids.append(row[0]["id"])
            # top 10 shortlisted applications
            if idx < 10:
                if row and isinstance(row, list) and row[0].get("id"):
                    supabase.table("applications").upsert(
                        {
                            "match_id": row[0]["id"],
                            "job_id": job_id,
                            "user_id": user_id,
                            "status": "shortlisted",
                        }
                    ).execute()

        # Update job status complete
        supabase.table("jobs").update({"match_status": "complete"}).eq("id", job_id).execute()

    await _set_match_job_complete(redis_job_id)

    out["final_ranking"] = ranked
    return {**state, **out}
