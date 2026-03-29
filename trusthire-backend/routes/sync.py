from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from database import get_supabase_admin
from dependencies import get_current_user
from models import SyncStatusResponse, SyncTriggerResponse
from redis_queue import RedisQueue

router = APIRouter(prefix="/api/sync", tags=["sync"])
queue = RedisQueue()


def _require_seeker(user: dict[str, Any]) -> None:
    if user.get("role") != "seeker":
        raise HTTPException(status_code=403, detail="seeker role required")


@router.post("/trigger", response_model=SyncTriggerResponse)
async def trigger_sync(current_user: dict[str, Any] = Depends(get_current_user)) -> SyncTriggerResponse:
    _require_seeker(current_user)
    user_id = current_user["id"]
    supa = get_supabase_admin()

    try:
        profile_resp = await asyncio.wait_for(
            asyncio.to_thread(
                lambda: supa.table("profiles").select("*").eq("user_id", user_id).single().execute()
            ),
            timeout=5,
        )
        profile = profile_resp.data or {}
    except asyncio.TimeoutError as exc:
        print(f"[sync.trigger] profile fetch timed out for user_id={user_id}")
        raise HTTPException(status_code=504, detail="Profile fetch timed out") from exc
    except Exception as exc:
        print(f"[sync.trigger] failed to load profile for user_id={user_id}: {exc}")
        raise HTTPException(status_code=400, detail="Profile not found; create profile before syncing") from exc

    github_url = (profile.get("github_url") or "").strip()
    portfolio_url = (profile.get("portfolio_url") or "").strip()
    open_to_work = bool(profile.get("open_to_work", False))
    print(
        f"[sync.trigger] user_id={user_id} github_url={github_url!r} "
        f"portfolio_url={portfolio_url!r} open_to_work={open_to_work}"
    )

    if not github_url and not portfolio_url:
        raise HTTPException(
            status_code=400,
            detail="Connect at least one source (github_url or portfolio_url) before sync",
        )

    initial_state = {
        "user_id": user_id,
        "github_url": github_url,
        "portfolio_url": portfolio_url,
        "open_to_work": open_to_work,
        "sync_status": "pending",
        "error_message": None,
    }
    print(f"[sync.trigger] initial_state github_url={initial_state['github_url']!r}")

    try:
        job_id = await asyncio.wait_for(
            queue.enqueue_sync_job(
                user_id=user_id,
                github_url=github_url,
                portfolio_url=portfolio_url,
                open_to_work=open_to_work,
                initial_state=initial_state,
            ),
            timeout=5,
        )
    except asyncio.TimeoutError as exc:
        print(f"[sync.trigger] redis enqueue timed out for user_id={user_id}")
        raise HTTPException(status_code=504, detail="Queue enqueue timed out") from exc

    print(f"[sync.trigger] queued sync job_id={job_id}")
    return SyncTriggerResponse(job_id=job_id, status="queued")


@router.get("/status/{job_id}", response_model=SyncStatusResponse)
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
