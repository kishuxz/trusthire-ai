from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from qdrant_client.http import models as qmodels

from database import get_supabase_admin
from dependencies import get_current_user
from models import (
    OpenToWorkRequest,
    OpenToWorkResponse,
    ProfileConnectRequest,
    ProfileStatsResponse,
    ProfileStatusResponse,
)
from utils.qdrant_helpers import get_qdrant_client, load_qdrant_config

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _require_seeker(user: dict[str, Any]) -> None:
    if user.get("role") != "seeker":
        raise HTTPException(status_code=403, detail="seeker role required")


@router.get("")
async def get_profile(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    profile = (
        supa.table("profiles").select("*").eq("user_id", current_user["id"]).single().execute().data
    )
    chunks = (
        supa.table("profile_chunks")
        .select("project_name,tech_stack,skills_demonstrated,problem_solved,source,created_at")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .limit(10)
        .execute()
        .data
    )
    return {
        **(profile or {}),
        "work_experience": (profile or {}).get("work_experience", []),
        "profile_chunks": chunks or [],
    }


@router.patch("/update")
async def update_profile(
    body: dict[str, Any] = Body(...), current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    allowed_fields = {
        "headline",
        "bio",
        "location",
        "skills",
        "job_type",
        "remote_preference",
        "salary_min",
        "salary_max",
        "years_of_experience",
        "education_level",
        "education_field",
        "work_authorization",
        "certifications",
        "languages_spoken",
        "linkedin_url",
        "work_experience",
    }
    payload = {k: v for k, v in (body or {}).items() if k in allowed_fields and v is not None}
    if not payload:
        raise HTTPException(status_code=400, detail="No valid profile fields provided")
    try:
        row = (
            supa.table("profiles")
            .update(payload)
            .eq("user_id", current_user["id"])
            .execute()
            .data
        )
    except Exception as exc:
        # Allow deployments where work_experience migration has not run yet.
        if "work_experience" in payload:
            fallback = dict(payload)
            fallback.pop("work_experience", None)
            if not fallback:
                raise HTTPException(status_code=400, detail="work_experience column not available") from exc
            row = (
                supa.table("profiles")
                .update(fallback)
                .eq("user_id", current_user["id"])
                .execute()
                .data
            )
        else:
            raise
    return row[0] if row else {}


@router.get("/status", response_model=ProfileStatusResponse)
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


@router.get("/stats", response_model=ProfileStatsResponse)
async def profile_stats(current_user: dict[str, Any] = Depends(get_current_user)) -> ProfileStatsResponse:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    profile = await get_profile(current_user)
    repos_synced = supa.table("profile_chunks").select("id").eq("user_id", current_user["id"]).execute().data
    matches = supa.table("matches").select("id").eq("user_id", current_user["id"]).execute().data
    return ProfileStatsResponse(
        total_skills=len(profile.get("skills") or []),
        repos_synced=len(repos_synced),
        active_matches=len(matches),
        profile_views=0,
    )


@router.patch("/open-to-work", response_model=OpenToWorkResponse)
async def open_to_work(
    body: OpenToWorkRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> OpenToWorkResponse:
    _require_seeker(current_user)
    supa = get_supabase_admin()
    supa.table("profiles").update({"open_to_work": body.open_to_work}).eq("user_id", current_user["id"]).execute()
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
        open_to_work=body.open_to_work, updated_at=datetime.now(timezone.utc).isoformat()
    )


@router.post("/connect")
async def connect_profile(
    body: ProfileConnectRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    _require_seeker(current_user)
    payload: dict[str, Any] = {}
    if body.github_url is not None:
        payload["github_url"] = body.github_url
        payload["github_connected"] = bool(body.github_url)
    if body.portfolio_url is not None:
        payload["portfolio_url"] = body.portfolio_url
        payload["portfolio_connected"] = bool(body.portfolio_url)
    supa = get_supabase_admin()
    row = (
        supa.table("profiles").update(payload).eq("user_id", current_user["id"]).execute().data
    )
    return row[0] if row else {}
