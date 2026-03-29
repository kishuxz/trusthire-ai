from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from database import get_supabase_admin
from dependencies import get_current_user
from models import ApplicationStatusPatchRequest

router = APIRouter(prefix="/api/applications", tags=["applications"])


def _require_recruiter(user: dict[str, Any]) -> None:
    if user.get("role") != "recruiter":
        raise HTTPException(status_code=403, detail="recruiter role required")


@router.get("")
async def list_applications(
    job_id: str = Query(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    return (
        supa.table("applications")
        .select("*")
        .eq("job_id", job_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.patch("/{application_id}/status")
async def update_application_status(
    application_id: str,
    body: ApplicationStatusPatchRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    row = (
        supa.table("applications")
        .update({"status": body.status, "recruiter_notes": body.notes})
        .eq("id", application_id)
        .execute()
        .data
    )
    return row[0] if row else {}

