from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from qdrant_client.http import models

from app.database import get_supabase_admin, get_supabase_anon
from app.dependencies import get_current_user
from app.models import (
    ApplicationStatusPatch,
    AuthResponse,
    BiasCheckRequest,
    BiasCheckResponse,
    CompanyCreateRequest,
    ConnectProfileRequest,
    CreateJobRequest,
    JobCreateResponse,
    LoginRequest,
    OpenToWorkRequest,
    ProfileUpdateRequest,
    SignupRequest,
    SyncStatusResponse,
    SyncTriggerResponse,
)
from app.qdrant_setup import get_qdrant_client, load_qdrant_config
from app.redis_queue import RedisQueue

app = FastAPI(title="TrustHire AI API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:3000")],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

queue = RedisQueue()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/signup", response_model=AuthResponse)
async def signup(body: SignupRequest) -> AuthResponse:
    supa_admin = get_supabase_admin()
    try:
        auth_res = supa_admin.auth.admin.create_user(
            {"email": body.email, "password": body.password, "email_confirm": True}
        )
        if not auth_res.user:
            raise HTTPException(status_code=400, detail="Unable to create user")
        user_id = auth_res.user.id
        supa_admin.table("users").insert(
            {"id": user_id, "email": body.email, "role": body.role}
        ).execute()
        if body.role == "seeker":
            supa_admin.table("profiles").insert({"user_id": user_id, "headline": body.name}).execute()

        sign_in = get_supabase_anon().auth.sign_in_with_password(
            {"email": body.email, "password": body.password}
        )
        token = sign_in.session.access_token if sign_in.session else ""
        expires = (
            datetime.fromtimestamp(sign_in.session.expires_at, tz=timezone.utc)
            if sign_in.session and sign_in.session.expires_at
            else None
        )
        return AuthResponse(user_id=user_id, token=token, role=body.role, expires_at=expires)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Signup failed: {exc}") from exc


@app.post("/api/auth/login", response_model=AuthResponse)
async def login(body: LoginRequest) -> AuthResponse:
    supa_anon = get_supabase_anon()
    try:
        session = supa_anon.auth.sign_in_with_password(
            {"email": body.email, "password": body.password}
        )
        if not session.user:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        user_row = (
            get_supabase_admin().table("users").select("*").eq("id", session.user.id).limit(1).execute().data
        )
        role = user_row[0]["role"] if user_row else "seeker"
        expires = (
            datetime.fromtimestamp(session.session.expires_at, tz=timezone.utc)
            if session.session and session.session.expires_at
            else None
        )
        return AuthResponse(
            user_id=session.user.id,
            token=session.session.access_token if session.session else "",
            role=role,
            expires_at=expires,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Login failed: {exc}") from exc


@app.post("/api/auth/logout")
async def logout() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/profile")
async def get_profile(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    supa = get_supabase_admin()
    rows = (
        supa.table("profiles")
        .select("*")
        .eq("user_id", current_user["id"])
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Profile not found")
    return rows[0]


@app.patch("/api/profile/update")
async def update_profile(
    body: ProfileUpdateRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    data = body.model_dump(exclude_none=True)
    if not data:
        return await get_profile(current_user)
    out = (
        get_supabase_admin()
        .table("profiles")
        .update(data)
        .eq("user_id", current_user["id"])
        .execute()
        .data
    )
    return out[0] if out else {}


@app.get("/api/profile/status")
async def profile_status(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    profile = await get_profile(current_user)
    required = ["headline", "bio", "skills", "github_url", "portfolio_url"]
    missing = [f for f in required if not profile.get(f)]
    return {
        "is_complete": len(missing) == 0,
        "missing_fields": missing,
        "open_to_work": bool(profile.get("open_to_work", False)),
        "last_synced_at": profile.get("last_synced_at"),
    }


@app.get("/api/profile/stats")
async def profile_stats(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    supa = get_supabase_admin()
    chunks = (
        supa.table("profile_chunks").select("id").eq("user_id", current_user["id"]).execute().data
    )
    matches = supa.table("matches").select("id").eq("user_id", current_user["id"]).execute().data
    profile = await get_profile(current_user)
    return {
        "total_skills": len(profile.get("skills", []) or []),
        "repos_synced": len(chunks),
        "active_matches": len(matches),
        "profile_views": 0,
    }


@app.patch("/api/profile/open-to-work")
async def toggle_open_to_work(
    body: OpenToWorkRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    supa = get_supabase_admin()
    out = (
        supa.table("profiles")
        .update({"open_to_work": body.open_to_work})
        .eq("user_id", current_user["id"])
        .execute()
        .data
    )

    cfg = load_qdrant_config()
    client = get_qdrant_client()
    client.set_payload(
        collection_name=cfg.collection_name,
        payload={"open_to_work": body.open_to_work},
        points=models.Filter(
            must=[
                models.FieldCondition(
                    key="user_id", match=models.MatchValue(value=current_user["id"])
                )
            ]
        ),
    )
    return {"open_to_work": body.open_to_work, "updated_at": datetime.now(timezone.utc).isoformat(), "profile": out[0] if out else {}}


@app.post("/api/profile/connect")
async def connect_profile(
    body: ConnectProfileRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    update = {}
    if body.github_url is not None:
        update["github_url"] = body.github_url
        update["github_connected"] = bool(body.github_url)
    if body.portfolio_url is not None:
        update["portfolio_url"] = body.portfolio_url
        update["portfolio_connected"] = bool(body.portfolio_url)
    result = (
        get_supabase_admin()
        .table("profiles")
        .update(update)
        .eq("user_id", current_user["id"])
        .execute()
        .data
    )
    return result[0] if result else {}


@app.post("/api/sync/trigger", response_model=SyncTriggerResponse)
async def trigger_sync(current_user: dict[str, Any] = Depends(get_current_user)) -> SyncTriggerResponse:
    profile = await get_profile(current_user)
    job_id = await queue.enqueue_sync_job(
        user_id=current_user["id"],
        github_url=profile.get("github_url"),
        portfolio_url=profile.get("portfolio_url"),
    )
    return SyncTriggerResponse(job_id=job_id, status="queued")


@app.get("/api/sync/status/{job_id}", response_model=SyncStatusResponse)
async def sync_status(job_id: str) -> SyncStatusResponse:
    status = await queue.get_job_status(job_id)
    if not status:
        raise HTTPException(status_code=404, detail="Job not found")
    return SyncStatusResponse(
        status=status.get("status", "unknown"),
        stage=status.get("stage", "pending"),
        message=status.get("message", ""),
        progress_percent=int(status.get("progress_percent", 0)),
    )


@app.post("/api/jobs/create", response_model=JobCreateResponse)
async def create_job(
    body: CreateJobRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> JobCreateResponse:
    if current_user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="Recruiter only")
    supa = get_supabase_admin()
    company = (
        supa.table("companies").select("id").eq("domain", current_user["email"].split("@")[-1]).limit(1).execute().data
    )
    company_id = company[0]["id"] if company else None
    row = (
        supa.table("jobs")
        .insert(
            {
                "company_id": company_id,
                "posted_by": current_user["id"],
                **body.model_dump(),
            }
        )
        .execute()
        .data
    )[0]
    await queue.enqueue_match_job(row["id"], body.description)
    return JobCreateResponse(job_id=row["id"], status="matching")


@app.get("/api/jobs")
async def get_jobs(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    if current_user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="Recruiter only")
    return (
        get_supabase_admin()
        .table("jobs")
        .select("*")
        .eq("posted_by", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


@app.get("/api/jobs/{job_id}/status")
async def job_status(job_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    supa = get_supabase_admin()
    job = supa.table("jobs").select("*").eq("id", job_id).limit(1).execute().data
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    count = supa.table("matches").select("id").eq("job_id", job_id).execute().data
    return {
        "match_status": job[0].get("match_status", "pending"),
        "candidates_found": len(count),
        "last_updated": job[0].get("updated_at"),
    }


@app.post("/api/jobs/bias-check", response_model=BiasCheckResponse)
async def bias_check(body: BiasCheckRequest) -> BiasCheckResponse:
    prompt = (
        "Find bias flags in this JD and return JSON with bias_flags + risk_level.\n\n"
        f"{body.jd_text}"
    )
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


@app.get("/api/jobs/{job_id}/matches")
async def job_matches(
    job_id: str,
    band: str | None = Query(default=None),
    sort: str = Query(default="score"),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    if current_user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="Recruiter only")
    query = get_supabase_admin().table("matches").select("*").eq("job_id", job_id)
    if band:
        query = query.eq("band", band)
    query = query.order("final_score" if sort == "score" else "created_at", desc=True)
    return query.execute().data


@app.get("/api/matches/{match_id}/report")
async def match_report(match_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    row = (
        get_supabase_admin().table("matches").select("*").eq("id", match_id).limit(1).execute().data
    )
    if not row:
        raise HTTPException(status_code=404, detail="Match not found")
    match = row[0]
    return {
        "match_id": match_id,
        "overall_score": match.get("overall_score"),
        "final_score": match.get("final_score"),
        "band": match.get("band"),
        "skill_evidence": match.get("skill_evidence", []),
        "gaps": match.get("gaps", []),
        "bias_report": {"bias_risk": match.get("bias_risk"), "bias_penalty": match.get("bias_penalty")},
        "explainability_cards": match.get("explainability_cards", []),
        "skill_gap_roadmap": match.get("skill_gap_roadmap"),
        "suggested_interview_questions": [
            "Describe a project where you solved a scaling bottleneck.",
            "How did you validate quality in production?",
            "Walk through a tradeoff you made between speed and maintainability.",
        ],
        "hire_recommendation": match.get("hire_recommendation"),
    }


@app.get("/api/matches")
async def seeker_matches(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return (
        get_supabase_admin()
        .table("matches")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


@app.get("/api/matches/recent")
async def seeker_recent_matches(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return (
        get_supabase_admin()
        .table("matches")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .limit(5)
        .execute()
        .data
    )


@app.get("/api/applications")
async def get_applications(
    job_id: str, current_user: dict[str, Any] = Depends(get_current_user)
) -> list[dict[str, Any]]:
    if current_user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="Recruiter only")
    return (
        get_supabase_admin()
        .table("applications")
        .select("*")
        .eq("job_id", job_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


@app.patch("/api/applications/{app_id}/status")
async def update_application_status(
    app_id: str,
    body: ApplicationStatusPatch,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    if current_user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="Recruiter only")
    out = (
        get_supabase_admin()
        .table("applications")
        .update({"status": body.status, "recruiter_notes": body.notes})
        .eq("id", app_id)
        .execute()
        .data
    )
    return out[0] if out else {}


@app.post("/api/company/create")
async def create_company(
    body: CompanyCreateRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    domain = urlparse(body.website).netloc.replace("www.", "") if body.website else ""
    email_domain = current_user["email"].split("@")[-1]
    verified = bool(domain and domain.endswith(email_domain))
    row = (
        get_supabase_admin()
        .table("companies")
        .insert(
            {
                "name": body.name,
                "website": body.website,
                "domain": domain,
                "industry": body.industry,
                "size": body.size,
                "verified": verified,
            }
        )
        .execute()
        .data
    )
    return {"company_id": row[0]["id"], "verified": verified}


@app.get("/api/recruiter/stats")
async def recruiter_stats(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if current_user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="Recruiter only")
    supa = get_supabase_admin()
    jobs = supa.table("jobs").select("id").eq("posted_by", current_user["id"]).execute().data
    job_ids = [j["id"] for j in jobs]
    if not job_ids:
        return {"active_jobs": 0, "total_candidates": 0, "interviews_scheduled": 0, "avg_match_score": 0}
    matches = supa.table("matches").select("final_score").in_("job_id", job_ids).execute().data
    apps = (
        supa.table("applications")
        .select("id")
        .in_("job_id", job_ids)
        .eq("status", "interview")
        .execute()
        .data
    )
    avg = sum(m["final_score"] for m in matches if m.get("final_score") is not None) / max(1, len(matches))
    return {
        "active_jobs": len(job_ids),
        "total_candidates": len(matches),
        "interviews_scheduled": len(apps),
        "avg_match_score": round(avg, 2),
    }
