from __future__ import annotations

import asyncio
import csv
import io
import os
import re
from collections import Counter
from typing import Any

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response

from database import get_supabase_admin
from dependencies import get_current_user
from models import BiasCheckRequest, BiasCheckResponse, CreateJobRequest, JobCreateResponse
from redis_queue import RedisQueue

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
recruiter_router = APIRouter(prefix="/api/recruiter", tags=["recruiter"])
queue = RedisQueue()

NAME_OVERRIDES: dict[str, str] = {
    "183dcae1-b991-475f-bdef-1ea768182fbe": "Kishore Kumar",
    "4ca32c78-3275-48f1-8b94-16cc7fd13769": "Andrej Karpathy",
    "8d61b339-0c82-4134-b20e-a3ceffe9486c": "Jordan Lee",
    "54f3c5a2-25ed-4bc1-9bd0-4a50aa35cb69": "Mohammed Fahad",
    "f5d4abde-20c3-40df-8f6c-e25bc7539cd7": "Ramcharan Suresh",
}


def _require_recruiter(user: dict[str, Any]) -> None:
    if user.get("role") != "recruiter":
        raise HTTPException(status_code=403, detail="recruiter role required")


def _normalize_name_candidate(value: Any) -> str | None:
    if value is None:
        return None
    name = str(value).strip()
    return name or None


def _derive_candidate_name_from_email(email: str, user_id: str) -> str:
    local = (email or "").split("@")[0].strip().lower()
    if local.startswith("demo."):
        local = local[len("demo.") :]

    if not local or local == "user":
        suffix = (user_id or "")[-6:] or "candidate"
        return f"User #{suffix}"

    cleaned = re.sub(r"[._-]+", " ", local).strip()
    cleaned = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        suffix = (user_id or "")[-6:] or "candidate"
        return f"User #{suffix}"
    return " ".join(part.capitalize() for part in cleaned.split(" "))


def _extract_auth_metadata_name(auth_user: Any) -> str | None:
    if not auth_user:
        return None
    metadata = getattr(auth_user, "user_metadata", None) or {}
    return _normalize_name_candidate(metadata.get("name") or metadata.get("full_name"))


async def _fetch_auth_metadata_names(supa, user_ids: list[str]) -> dict[str, str]:
    def _fetch_one(uid: str) -> tuple[str, str | None]:
        try:
            auth_user = supa.auth.admin.get_user_by_id(uid)
            user_obj = getattr(auth_user, "user", None) if auth_user else None
            return uid, _extract_auth_metadata_name(user_obj)
        except Exception:
            return uid, None

    pairs = await asyncio.gather(*[asyncio.to_thread(_fetch_one, uid) for uid in user_ids])
    return {uid: name for uid, name in pairs if name}


@router.post("/create", response_model=JobCreateResponse)
async def create_job(
    body: CreateJobRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> JobCreateResponse:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    payload = body.model_dump()
    created = (
        supa.table("jobs")
        .insert({**payload, "posted_by": current_user["id"]})
        .execute()
        .data
    )[0]
    await queue.enqueue_match_job(created["id"], body.description)
    return JobCreateResponse(job_id=created["id"], status="matching")


@router.get("")
async def list_jobs(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    return (
        supa.table("jobs")
        .select("*")
        .eq("posted_by", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.get("/{job_id}/status")
async def job_status(job_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    job = supa.table("jobs").select("*").eq("id", job_id).single().execute().data
    if not job:
        raise HTTPException(404, "Job not found")
    matches = supa.table("matches").select("id").eq("job_id", job_id).execute().data
    return {
        "match_status": job.get("match_status", "pending"),
        "candidates_found": len(matches),
        "last_updated": job.get("updated_at"),
    }


@router.get("/{job_id}/match-insights")
async def get_match_insights(job_id: str, current_user=Depends(get_current_user)):
    _require_recruiter(current_user)
    supabase = get_supabase_admin()

    # 1. Fetch job
    job_res = supabase.table("jobs").select("*").eq("id", job_id).limit(1).execute()
    if not job_res.data:
        raise HTTPException(status_code=404, detail="Job not found")
    job = job_res.data[0]

    # 2. Fetch all matches
    matches_res = supabase.table("matches").select("*").eq("job_id", job_id).execute()
    matches = matches_res.data or []

    # 3. Count bands
    band_counts = Counter(m.get("band", "low") for m in matches)
    top = band_counts.get("top", 0)
    strong = band_counts.get("strong", 0)
    moderate = band_counts.get("moderate", 0)
    low = band_counts.get("low", 0)
    total = len(matches)

    # 4. Alert level
    if top + strong == 0:
        alert_level = "no_strong_matches"
    elif top + strong < 3:
        alert_level = "few_strong_matches"
    else:
        alert_level = "healthy"

    # 5. Find most common gap skill
    gap_counter = Counter()
    for m in matches:
        for ev in (m.get("skill_evidence") or []):
            if ev.get("rating") == "gap":
                gap_counter[ev.get("skill", "").strip().lower()] += 1
    top_missing_skill = gap_counter.most_common(1)[0][0].title() if gap_counter else None

    # 6. Build suggestions
    suggestions = []

    if top_missing_skill and total > 0:
        gap_count = gap_counter.most_common(1)[0][1]
        suggestions.append(
            {
                "type": "skill_relaxation",
                "message": f"Consider moving '{top_missing_skill}' from required to preferred — it's missing in {gap_count}/{total} candidates",
                "action": f"Move {top_missing_skill} to preferred skills and rematch",
            }
        )

    # Work auth expansion
    work_auth_required = job.get("work_auth_required") or []
    if work_auth_required:
        excluded_res = supabase.table("profiles").select("user_id,work_authorization").eq("open_to_work", True).execute()
        all_open = excluded_res.data or []
        filtered_out = sum(
            1
            for p in all_open
            if p.get("work_authorization") and p.get("work_authorization") not in work_auth_required
        )
        if filtered_out > 2:
            suggestions.append(
                {
                    "type": "work_auth",
                    "message": f"Expanding work authorization could add {filtered_out} more candidates",
                    "action": "Add eu_citizen or need_sponsorship to work_auth_required",
                }
            )
    else:
        filtered_out = 0

    if job.get("seniority") == "senior" and low > 5:
        suggestions.append(
            {
                "type": "seniority",
                "message": "Changing seniority to 'mid' may unlock candidates with strong skill matches but fewer years of experience",
                "action": "Change seniority to mid and rematch",
            }
        )

    bias_flags = job.get("bias_flags") or []
    if bias_flags:
        suggestions.append(
            {
                "type": "bias",
                "message": f"Your JD contains {len(bias_flags)} bias signals that may reduce your talent pool. Review and clean your JD language.",
                "action": "Review and clean JD language, then rematch",
            }
        )

    return {
        "job_id": job_id,
        "job_title": job.get("title"),
        "alert_level": alert_level,
        "summary": {
            "total_candidates": total,
            "top": top,
            "strong": strong,
            "moderate": moderate,
            "low": low,
        },
        "suggestions": suggestions,
        "top_missing_skill": top_missing_skill,
        "filtered_out_count": filtered_out,
    }


@router.post("/{job_id}/rematch")
async def rematch_job(job_id: str, body: dict, current_user=Depends(get_current_user)):
    _require_recruiter(current_user)
    from redis_queue import RedisQueue

    supabase = get_supabase_admin()
    job_res = supabase.table("jobs").select("*").eq("id", job_id).limit(1).execute()
    if not job_res.data:
        raise HTTPException(status_code=404, detail="Job not found")
    job = job_res.data[0]

    relax_skills = body.get("relax_skills", [])
    new_seniority = body.get("new_seniority")
    expand_work_auth = body.get("expand_work_auth", [])

    required_skills = job.get("required_skills") or []
    preferred_skills = job.get("preferred_skills") or []
    work_auth = job.get("work_auth_required") or []

    # Move relaxed skills from required to preferred
    relax_lower = [s.lower() for s in relax_skills]
    new_required = [s for s in required_skills if s.lower() not in relax_lower]
    new_preferred = preferred_skills + [s for s in required_skills if s.lower() in relax_lower]

    update_data = {
        "required_skills": new_required,
        "preferred_skills": new_preferred,
        "match_status": "pending",
    }
    if new_seniority:
        update_data["seniority"] = new_seniority
    if expand_work_auth:
        update_data["work_auth_required"] = list(set(work_auth + expand_work_auth))

    supabase.table("jobs").update(update_data).eq("id", job_id).execute()

    # Queue rematch
    rq = RedisQueue()
    updated_jd = job.get("description", "")
    await rq.enqueue_match_job(job_id, updated_jd)

    return {
        "job_id": job_id,
        "status": "rematching",
        "changes_made": {
            "skills_relaxed": relax_skills,
            "new_seniority": new_seniority,
            "work_auth_added": expand_work_auth,
        },
    }


@router.post("/bias-check", response_model=BiasCheckResponse)
async def bias_check(body: BiasCheckRequest) -> BiasCheckResponse:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY', '')}"},
                json={
                    "model": os.getenv("GROQ_MODEL_8B", "llama-3.1-8b-instant"),
                    "messages": [
                        {
                            "role": "user",
                            "content": f"Analyze bias in JD and return JSON with bias_flags + risk_level:\n{body.jd_text}",
                        }
                    ],
                    "temperature": 0,
                },
            )
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
            return BiasCheckResponse.model_validate_json(content)
    except Exception:
        return BiasCheckResponse(bias_flags=[], risk_level="low")


@router.get("/{job_id}/matches")
async def job_matches(
    job_id: str,
    band: str | None = Query(default=None),
    sort: str = Query(default="score"),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    q = supa.table("matches").select("*").eq("job_id", job_id)
    if band:
        q = q.eq("band", band)
    q = q.order("final_score" if sort == "score" else "created_at", desc=True)
    matches = q.execute().data or []
    if not matches:
        return []

    user_ids = list({m.get("user_id") for m in matches if m.get("user_id")})
    users_task = asyncio.to_thread(
        lambda: (
            supa.table("users")
            .select("*")
            .in_("id", user_ids)
            .execute()
            .data
        )
    )
    profiles_task = asyncio.to_thread(
        lambda: (
            supa.table("profiles")
            .select("*")
            .in_("user_id", user_ids)
            .execute()
            .data
        )
    )
    users_rows, profiles_rows = await asyncio.gather(users_task, profiles_task)
    users_map = {u.get("id"): u for u in (users_rows or [])}
    profiles_map = {p.get("user_id"): p for p in (profiles_rows or [])}
    auth_metadata_names = await _fetch_auth_metadata_names(supa, user_ids)

    enriched: list[dict[str, Any]] = []
    for match in matches:
        uid = match.get("user_id")
        user_row = users_map.get(uid, {})
        profile_row = profiles_map.get(uid, {})
        candidate_email = str(user_row.get("email") or "")
        candidate_name = (
            NAME_OVERRIDES.get(uid)
            or _normalize_name_candidate(profile_row.get("name"))
            or _normalize_name_candidate(profile_row.get("full_name"))
            or _normalize_name_candidate(user_row.get("name"))
            or auth_metadata_names.get(str(uid or ""))
            or _derive_candidate_name_from_email(candidate_email, str(uid or ""))
        )
        enriched.append(
            {
                **match,
                "candidate_name": candidate_name,
                "candidate_email": candidate_email,
                "candidate_headline": profile_row.get("headline"),
                "candidate_location": profile_row.get("location"),
                "github_url": profile_row.get("github_url"),
                "portfolio_url": profile_row.get("portfolio_url"),
                "recruiter_brief_url": f"/api/matches/{match.get('id')}/recruiter-brief/pdf",
            }
        )

    return enriched


@router.get("/{job_id}/matches/export")
async def export_job_matches_csv(
    job_id: str, current_user: dict[str, Any] = Depends(get_current_user)
) -> Response:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    matches = (
        supa.table("matches")
        .select("*")
        .eq("job_id", job_id)
        .order("final_score", desc=True)
        .execute()
        .data
    )
    user_ids = [m.get("user_id") for m in matches if m.get("user_id")]
    users_map: dict[str, dict[str, Any]] = {}
    if user_ids:
        users = (
            supa.table("users")
            .select("id,email")
            .in_("id", user_ids)
            .execute()
            .data
        )
        users_map = {u["id"]: u for u in users}
    profiles_map: dict[str, dict[str, Any]] = {}
    if user_ids:
        profiles = (
            supa.table("profiles")
            .select("user_id,work_authorization")
            .in_("user_id", user_ids)
            .execute()
            .data
        )
        profiles_map = {p["user_id"]: p for p in profiles}

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "name",
            "email",
            "score",
            "band",
            "strong_skills",
            "gaps",
            "hire_recommendation",
            "work_auth",
        ]
    )
    for m in matches:
        uid = m.get("user_id")
        email = (users_map.get(uid) or {}).get("email", "")
        name = email.split("@")[0] if email else ""
        evidence = m.get("skill_evidence", []) or []
        strong_skills = [
            str(row.get("skill", ""))
            for row in evidence
            if isinstance(row, dict) and str(row.get("rating", "")).lower() == "strong"
        ]
        gaps = m.get("gaps", []) or []
        work_auth = (profiles_map.get(uid) or {}).get("work_authorization", "")
        writer.writerow(
            [
                name,
                email,
                m.get("final_score", m.get("overall_score", 0)),
                m.get("band", ""),
                ", ".join([s for s in strong_skills if s]),
                ", ".join([str(g) for g in gaps]),
                m.get("hire_recommendation", ""),
                work_auth,
            ]
        )

    filename = f"trusthire-matches-{job_id}.csv"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(content=out.getvalue(), media_type="text/csv", headers=headers)


@router.post("/{job_id}/matches/bulk-action")
async def bulk_action_matches(
    job_id: str,
    body: dict[str, Any] = Body(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, int]:
    _require_recruiter(current_user)
    action = str(body.get("action", "")).strip()
    body_job_id = str(body.get("job_id", job_id))
    if body_job_id and body_job_id != job_id:
        raise HTTPException(status_code=400, detail="job_id mismatch between path and body")
    if action not in {"shortlist_all_strong", "reject_all_low"}:
        raise HTTPException(status_code=400, detail="Invalid action")

    supa = get_supabase_admin()
    target_bands = ["strong", "top"] if action == "shortlist_all_strong" else ["low"]
    target_status = "shortlisted" if action == "shortlist_all_strong" else "rejected"
    matches = (
        supa.table("matches")
        .select("id,job_id,user_id")
        .eq("job_id", job_id)
        .in_("band", target_bands)
        .execute()
        .data
    )
    if not matches:
        return {"updated_count": 0}

    match_ids = [m["id"] for m in matches]
    existing_apps = (
        supa.table("applications")
        .select("id,match_id")
        .in_("match_id", match_ids)
        .execute()
        .data
    )
    existing_map = {row["match_id"]: row["id"] for row in existing_apps}

    updated_count = 0
    for m in matches:
        match_id = m["id"]
        if match_id in existing_map:
            supa.table("applications").update({"status": target_status}).eq("id", existing_map[match_id]).execute()
            updated_count += 1
        else:
            supa.table("applications").insert(
                {
                    "match_id": match_id,
                    "job_id": m["job_id"],
                    "user_id": m["user_id"],
                    "status": target_status,
                }
            ).execute()
            updated_count += 1
    return {"updated_count": updated_count}


@recruiter_router.get("/dashboard")
async def recruiter_dashboard(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    jobs = (
        supa.table("jobs")
        .select("*")
        .eq("posted_by", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )
    job_ids = [j["id"] for j in jobs if j.get("id")]
    matches: list[dict[str, Any]] = []
    if job_ids:
        matches = (
            supa.table("matches")
            .select("*")
            .in_("job_id", job_ids)
            .order("created_at", desc=True)
            .execute()
            .data
        )
    shortlisted_ids = [m["id"] for m in matches if m.get("band") in {"top", "strong"}]
    interviews = 0
    if shortlisted_ids:
        app_rows = (
            supa.table("applications")
            .select("id,status")
            .in_("match_id", shortlisted_ids)
            .eq("status", "interview")
            .execute()
            .data
        )
        interviews = len(app_rows)

    avg_match_score = 0
    if matches:
        total = sum(int(m.get("final_score", 0) or 0) for m in matches)
        avg_match_score = round(total / len(matches), 2)

    return {
        "stats": {
            "active_jobs": len([j for j in jobs if j.get("status") in {"active", "draft"}]),
            "total_candidates": len(matches),
            "interviews_scheduled": interviews,
            "avg_match_score": avg_match_score,
        },
        "active_jobs": jobs,
        "recent_matches": matches[:10],
    }


@recruiter_router.get("/stats")
async def recruiter_stats(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_recruiter(current_user)
    dashboard = await recruiter_dashboard(current_user)
    stats = dashboard.get("stats", {})
    return {
        "active_jobs": stats.get("active_jobs", 0),
        "total_candidates": stats.get("total_candidates", 0),
        "interviews_scheduled": stats.get("interviews_scheduled", 0),
        "avg_match_score": stats.get("avg_match_score", 0),
        # Backward-compatible key expected by current frontend card
        "interviews": stats.get("interviews_scheduled", 0),
    }
