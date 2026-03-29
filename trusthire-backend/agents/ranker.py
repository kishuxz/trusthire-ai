from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from agents.scoring import generate_match_briefs
from database import get_supabase_admin
from redis_queue import RedisQueue
from state import TrustHireState
from utils.groq_client import groq_chat_json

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


def _band(score: int) -> str:
    if score >= 70:
        return "top"
    if score >= 55:
        return "strong"
    if score >= 35:
        return "moderate"
    return "low"


async def ranker_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"match_status": "complete"}
    scored_candidates = state.get("scored_candidates", []) or []
    print(f"[ranker] scored_candidates received: {len(scored_candidates)}")
    bias_report = state.get("bias_report", {}) or {}
    required_skills = state.get("required_skills", []) or []
    jd_text = str(state.get("jd_text", "") or "")
    role_type = str(state.get("role_type", "other"))
    seniority_level = str(state.get("seniority_level", "mid"))
    job_id = state.get("job_id")
    redis_job_id = state.get("redis_job_id")
    explainability_cards = state.get("explainability_cards", []) or []
    model = os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile")

    bias_penalty = int(bias_report.get("bias_penalty", 0) or 0)
    bias_penalty = max(0, min(15, bias_penalty))

    ranked: list[dict[str, Any]] = []
    for cand in scored_candidates:
        overall = int(cand.get("overall_score", 0) or 0)
        final_score = max(0, overall - bias_penalty)
        band = _band(final_score)
        print(
            f"[ranker] candidate computed score user_id={cand.get('user_id')} "
            f"overall={overall} final_score={final_score} band={band}"
        )
        ranked.append({**cand, "final_score": final_score, "band": band})
    ranked.sort(key=lambda x: int(x.get("final_score", 0)), reverse=True)
    print(f"[ranker] ranked candidates after band filter: {len(ranked)}")

    for cand in ranked:
        gaps = cand.get("gaps", [])
        if not isinstance(gaps, list) or not gaps:
            cand["skill_gap_roadmap"] = "No critical gaps identified."
            continue
        try:
            roadmap_any = await groq_chat_json(
                system="Return ONLY valid JSON.",
                user=ROADMAP_PROMPT_TEMPLATE.format(
                    seniority_level=seniority_level,
                    role_type=role_type,
                    gaps=gaps,
                    overall_score=int(cand.get("overall_score", 0) or 0),
                    required_skills=required_skills,
                ),
                model=model,
                temperature=0.1,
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

    if job_id:
        supabase = get_supabase_admin()
        saved_matches: list[dict[str, Any]] = []

        # Step 1: Save ALL matches first (no brief generation here).
        for cand in ranked:
            user_id = cand.get("user_id")
            if not user_id:
                continue
            cards = [c for c in explainability_cards if c.get("user_id") == user_id]
            print(
                f"[ranker] upserting match -> job_id={job_id} user_id={user_id} "
                f"final_score={cand.get('final_score')} band={cand.get('band')}"
            )
            try:
                match_payload = {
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
                }
                row = (
                    supabase.table("matches")
                    .upsert(match_payload, on_conflict="job_id,user_id")
                    .execute()
                    .data
                )
                print(f"[ranker] matches upsert success for user_id={user_id} row={row}")
                match_id = None
                if row and isinstance(row, list) and row[0].get("id"):
                    match_id = row[0]["id"]
                saved_matches.append(
                    {
                        "user_id": user_id,
                        "candidate": cand,
                        "match_id": match_id,
                        "band": str(cand.get("band", "low")),
                    }
                )
            except Exception as exc:
                print(f"[ranker] matches upsert error for user_id={user_id}: {exc}")
                continue

        # Step 2: Update job status immediately after match saving.
        try:
            print(f"[ranker] updating jobs table complete for job_id={job_id}")
            supabase.table("jobs").update(
                {"match_status": "complete", "bias_flags": bias_report}
            ).eq("id", job_id).execute()
            print(f"[ranker] jobs table updated for job_id={job_id}")
        except Exception as exc:
            print(f"[ranker] jobs table update failed for job_id={job_id}: {exc}")

        # Step 3: Create applications for top+strong candidates.
        shortlist_rows = [m for m in saved_matches if m["band"] in {"top", "strong"}]
        for row in shortlist_rows:
            user_id = row["user_id"]
            match_id = row["match_id"]
            try:
                if not match_id:
                    match_row = (
                        supabase.table("matches")
                        .select("id")
                        .eq("job_id", job_id)
                        .eq("user_id", user_id)
                        .limit(1)
                        .execute()
                        .data
                    )
                    if match_row and isinstance(match_row, list):
                        match_id = match_row[0].get("id")
                if match_id:
                    supabase.table("applications").upsert(
                        {
                            "match_id": match_id,
                            "job_id": job_id,
                            "user_id": user_id,
                            "status": "shortlisted",
                        }
                    ).execute()
                    print(f"[ranker] applications upsert success user_id={user_id} match_id={match_id}")
            except Exception as exc:
                print(f"[ranker] applications upsert error user_id={user_id}: {exc}")

        # Step 4: Generate briefs for top+strong only; failures must never block.
        job_title = state.get("job_title") or "Software Engineer"
        required_skills = state.get("required_skills") or []
        jd_text = state.get("jd_text") or ""
        for row in shortlist_rows:
            user_id = row["user_id"]
            candidate = row["candidate"]
            match_id = row["match_id"]
            try:
                await asyncio.sleep(10)
                try:
                    briefs = await generate_match_briefs(
                        candidate=candidate,
                        job_title=job_title,
                        required_skills=required_skills,
                        jd_text=jd_text,
                    )
                except Exception as first_err:
                    err_text = str(first_err).lower()
                    if "429" in err_text or "too many requests" in err_text:
                        print(f"[ranker] brief generation 429 for user_id={user_id}; retrying after 30s")
                        await asyncio.sleep(30)
                        briefs = await generate_match_briefs(
                            candidate=candidate,
                            job_title=job_title,
                            required_skills=required_skills,
                            jd_text=jd_text,
                        )
                    else:
                        raise
                if briefs and match_id:
                    supabase.table("matches").update(
                        {
                            "recruiter_brief": briefs.get("recruiter_brief"),
                            "candidate_brief": briefs.get("candidate_brief"),
                        }
                    ).eq("id", match_id).execute()
                    print(f"[ranker] briefs saved for user_id={user_id}")
            except Exception as e:
                print(f"[ranker] brief generation failed for user_id={user_id}: {e}")

    if redis_job_id:
        try:
            queue = RedisQueue()
            await queue.complete_job(redis_job_id, {"final_candidates": len(ranked)})
        except Exception:
            pass

    out["final_ranking"] = ranked
    return {**state, **out}
