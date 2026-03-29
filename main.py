from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from qdrant_client.http import models as qmodels

from database import get_supabase_admin, get_supabase_anon
from dependencies import get_current_user
from models import (
    ApplicationStatusPatchRequest,
    AuthLoginRequest,
    AuthResponse,
    AuthSignupRequest,
    BiasCheckRequest,
    BiasCheckResponse,
    CompanyCreateRequest,
    CompanyCreateResponse,
    CreateJobRequest,
    JobCreateResponse,
    OpenToWorkRequest,
    OpenToWorkResponse,
    ProfileConnectRequest,
    ProfileStatusResponse,
    ProfileStatsResponse,
    ProfileUpdateRequest,
    SyncStatusResponse,
    SyncTriggerResponse,
)
from redis_queue import RedisQueue, enqueue_job, get_job_status
from app.qdrant_setup import get_qdrant_client, load_qdrant_config

app = FastAPI(title="TrustHire AI", version="1.0.0")
router = APIRouter(prefix="/api")
queue = RedisQueue()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:3000")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _require_role(user: dict[str, Any], role: str) -> None:
    if user.get("role") != role:
        raise HTTPException(status_code=403, detail=f"{role} role required")


@router.post("/auth/signup", response_model=AuthResponse)
async def signup(body: AuthSignupRequest) -> AuthResponse:
    supa_admin = get_supabase_admin()
    supa_anon = get_supabase_anon()

    created = supa_admin.auth.admin.create_user(
        {"email": body.email, "password": body.password, "email_confirm": True}
    )
    if not created.user:
        raise HTTPException(400, "Failed to create auth user")

    user_id = created.user.id
    supa_admin.table("users").insert(
        {"id": user_id, "email": body.email, "role": body.role}
    ).execute()

    if body.role == "seeker":
        supa_admin.table("profiles").insert(
            {"user_id": user_id, "headline": body.name}
        ).execute()

    sign_in = supa_anon.auth.sign_in_with_password(
        {"email": body.email, "password": body.password}
    )
    token = sign_in.session.access_token if sign_in.session else ""
    return AuthResponse(user_id=user_id, token=token, role=body.role)


@router.post("/auth/login", response_model=AuthResponse)
async def login(body: AuthLoginRequest) -> AuthResponse:
    supa_anon = get_supabase_anon()
    supa_admin = get_supabase_admin()
    auth = supa_anon.auth.sign_in_with_password(
        {"email": body.email, "password": body.password}
    )
    if not auth.user or not auth.session:
        raise HTTPException(401, "Invalid credentials")

    user = (
        supa_admin.table("users")
        .select("id, role")
        .eq("id", auth.user.id)
        .single()
        .execute()
        .data
    )
    return AuthResponse(
        user_id=auth.user.id,
        token=auth.session.access_token,
        role=user["role"],
    )


@router.post("/auth/logout")
async def logout(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    return {"status": "ok"}


@router.get("/profile")
async def get_profile(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()
    row = (
        supa.table("profiles")
        .select("*")
        .eq("user_id", current_user["id"])
        .single()
        .execute()
        .data
    )
    return row


@router.patch("/profile/update")
async def update_profile(
    body: ProfileUpdateRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()
    update_data = body.model_dump(exclude_none=True)
    row = (
        supa.table("profiles")
        .update(update_data)
        .eq("user_id", current_user["id"])
        .execute()
        .data
    )
    return row[0] if row else {}


@router.get("/profile/status", response_model=ProfileStatusResponse)
async def profile_status(current_user: dict[str, Any] = Depends(get_current_user)) -> ProfileStatusResponse:
    profile = await get_profile(current_user)
    required = ["headline", "bio", "skills", "github_url", "portfolio_url"]
    missing = [f for f in required if not profile.get(f)]
    return ProfileStatusResponse(
        is_complete=len(missing) == 0,
        missing_fields=missing,
        open_to_work=bool(profile.get("open_to_work", False)),
        last_synced_at=profile.get("last_synced_at"),
    )


@router.get("/profile/stats", response_model=ProfileStatsResponse)
async def profile_stats(current_user: dict[str, Any] = Depends(get_current_user)) -> ProfileStatsResponse:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()
    profile = await get_profile(current_user)
    repos_synced = (
        supa.table("profile_chunks").select("id").eq("user_id", current_user["id"]).execute().data
    )
    matches = (
        supa.table("matches").select("id").eq("user_id", current_user["id"]).execute().data
    )
    return ProfileStatsResponse(
        total_skills=len(profile.get("skills") or []),
        repos_synced=len(repos_synced),
        active_matches=len(matches),
        profile_views=0,
    )


@router.patch("/profile/open-to-work", response_model=OpenToWorkResponse)
async def toggle_open_to_work(
    body: OpenToWorkRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> OpenToWorkResponse:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()

    supa.table("profiles").update({"open_to_work": body.open_to_work}).eq(
        "user_id", current_user["id"]
    ).execute()

    cfg = load_qdrant_config()
    qclient = get_qdrant_client(cfg)
    qclient.set_payload(
        collection_name=cfg.collection_name,
        payload={"open_to_work": body.open_to_work},
        points=qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="user_id", match=qmodels.MatchValue(value=current_user["id"])
                )
            ]
        ),
    )
    return OpenToWorkResponse(
        open_to_work=body.open_to_work,
        updated_at=datetime.now(timezone.utc).isoformat(),
    )


@router.post("/profile/connect")
async def connect_profile(
    body: ProfileConnectRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()
    payload: dict[str, Any] = {}
    if body.github_url is not None:
        payload["github_url"] = body.github_url
        payload["github_connected"] = bool(body.github_url)
    if body.portfolio_url is not None:
        payload["portfolio_url"] = body.portfolio_url
        payload["portfolio_connected"] = bool(body.portfolio_url)

    row = (
        supa.table("profiles")
        .update(payload)
        .eq("user_id", current_user["id"])
        .execute()
        .data
    )
    return row[0] if row else {}


@router.post("/sync/trigger", response_model=SyncTriggerResponse)
async def trigger_sync(current_user: dict[str, Any] = Depends(get_current_user)) -> SyncTriggerResponse:
    _require_role(current_user, "seeker")
    profile = await get_profile(current_user)

    job_id = await enqueue_job(
        queue=queue,
        queue_name="sync_jobs",
        job_type="sync",
        payload={
            "user_id": current_user["id"],
            "github_url": profile.get("github_url"),
            "portfolio_url": profile.get("portfolio_url"),
        },
    )
    return SyncTriggerResponse(job_id=job_id, status="queued")


@router.get("/sync/status/{job_id}", response_model=SyncStatusResponse)
async def sync_status(job_id: str) -> SyncStatusResponse:
    job = await get_job_status(queue, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return SyncStatusResponse(
        status=job["status"],
        stage=job["stage"],
        message=job.get("message", ""),
        progress_percent=job.get("progress_percent", 0),
    )


@router.post("/jobs/create", response_model=JobCreateResponse)
async def create_job(
    body: CreateJobRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> JobCreateResponse:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()

    created = (
        supa.table("jobs")
        .insert({**body.model_dump(), "posted_by": current_user["id"]})
        .execute()
        .data
    )[0]

    await enqueue_job(
        queue=queue,
        queue_name="match_jobs",
        job_type="match",
        payload={"job_id": created["id"], "jd_text": body.description},
    )
    return JobCreateResponse(job_id=created["id"], status="matching")


@router.get("/jobs")
async def list_jobs(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()
    return (
        supa.table("jobs")
        .select("*")
        .eq("posted_by", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.get("/jobs/{job_id}/status")
async def job_status(job_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()
    job = supa.table("jobs").select("*").eq("id", job_id).single().execute().data
    if not job:
        raise HTTPException(404, "Job not found")
    count = supa.table("matches").select("id").eq("job_id", job_id).execute().data
    return {
        "match_status": job.get("match_status", "pending"),
        "candidates_found": len(count),
        "last_updated": job.get("updated_at"),
    }


@router.post("/jobs/bias-check", response_model=BiasCheckResponse)
async def bias_check(body: BiasCheckRequest) -> BiasCheckResponse:
    prompt = f"Analyze bias in JD and return JSON with bias_flags + risk_level:\n{body.jd_text}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY', '')}"},
                json={
                    "model": os.getenv("GROQ_MODEL_8B", "llama-3.1-8b-instant"),
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                },
            )
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
            return BiasCheckResponse.model_validate_json(content)
    except Exception:
        return BiasCheckResponse(bias_flags=[], risk_level="low")


@router.get("/jobs/{job_id}/matches")
async def job_matches(
    job_id: str,
    band: str | None = Query(default=None),
    sort: str = Query(default="score"),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()
    q = supa.table("matches").select("*").eq("job_id", job_id)
    if band:
        q = q.eq("band", band)
    q = q.order("final_score" if sort == "score" else "created_at", desc=True)
    return q.execute().data


@router.get("/matches/{match_id}/report")
async def match_report(match_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    supa = get_supabase_admin()
    match = supa.table("matches").select("*").eq("id", match_id).single().execute().data
    if not match:
        raise HTTPException(404, "Match not found")

    return {
        "match_id": match_id,
        "overall_score": match.get("overall_score"),
        "final_score": match.get("final_score"),
        "band": match.get("band"),
        "skill_evidence": match.get("skill_evidence", []),
        "gaps": match.get("gaps", []),
        "bias_report": {
            "bias_risk": match.get("bias_risk"),
            "bias_penalty": match.get("bias_penalty"),
        },
        "explainability_cards": match.get("explainability_cards", []),
        "skill_gap_roadmap": match.get("skill_gap_roadmap"),
        "suggested_interview_questions": [
            "Describe a project where you made a major architecture tradeoff.",
            "How did you validate outcomes and metrics?",
            "Walk through debugging of a production issue."
        ],
        "hire_recommendation": match.get("hire_recommendation"),
    }


@router.get("/matches")
async def seeker_matches(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()
    return (
        supa.table("matches")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.get("/matches/recent")
async def seeker_recent_matches(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    _require_role(current_user, "seeker")
    supa = get_supabase_admin()
    return (
        supa.table("matches")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .limit(5)
        .execute()
        .data
    )


@router.get("/applications")
async def applications(
    job_id: str = Query(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()
    return (
        supa.table("applications")
        .select("*")
        .eq("job_id", job_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.patch("/applications/{application_id}/status")
async def update_application_status(
    application_id: str,
    body: ApplicationStatusPatchRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()
    row = (
        supa.table("applications")
        .update({"status": body.status, "recruiter_notes": body.notes})
        .eq("id", application_id)
        .execute()
        .data
    )
    return row[0] if row else {}


@router.post("/company/create", response_model=CompanyCreateResponse)
async def create_company(
    body: CompanyCreateRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> CompanyCreateResponse:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()
    domain = urlparse(body.website).netloc.replace("www.", "") if body.website else ""
    email_domain = current_user["email"].split("@")[-1]
    verified = bool(domain and domain.endswith(email_domain))

    row = (
        supa.table("companies")
        .insert(
            {
                "name": body.name,
                "website": body.website,
                "industry": body.industry,
                "size": body.size,
                "domain": domain,
                "verified": verified,
            }
        )
        .execute()
        .data
    )[0]
    return CompanyCreateResponse(company_id=row["id"], verified=verified)


@router.get("/recruiter/stats")
async def recruiter_stats(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_role(current_user, "recruiter")
    supa = get_supabase_admin()

    jobs = supa.table("jobs").select("id").eq("posted_by", current_user["id"]).execute().data
    job_ids = [j["id"] for j in jobs]
    if not job_ids:
        return {"active_jobs": 0, "total_candidates": 0, "interviews_scheduled": 0, "avg_match_score": 0}

    matches = supa.table("matches").select("final_score").in_("job_id", job_ids).execute().data
    interviews = (
        supa.table("applications")
        .select("id")
        .in_("job_id", job_ids)
        .eq("status", "interview")
        .execute()
        .data
    )
    avg = sum((m.get("final_score") or 0) for m in matches) / max(1, len(matches))
    return {
        "active_jobs": len(job_ids),
        "total_candidates": len(matches),
        "interviews_scheduled": len(interviews),
        "avg_match_score": round(avg, 2),
    }


app.include_router(router)
