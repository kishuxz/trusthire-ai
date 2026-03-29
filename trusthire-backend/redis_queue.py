from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from uuid import uuid4

from upstash_redis import Redis

JOB_TTL_SECONDS = 60 * 60 * 24

SYNC_PROGRESS = {
    "fetching_github": 20,
    "scraping_portfolio": 40,
    "parsing": 60,
    "embedding": 80,
    "complete": 100,
}

MATCH_PROGRESS = {
    "searching": 25,
    "scoring": 50,
    "bias_check": 75,
    "complete": 100,
}


class RedisQueue:
    def __init__(self) -> None:
        self.redis = Redis(
            url=os.environ["UPSTASH_REDIS_REST_URL"],
            token=os.environ["UPSTASH_REDIS_REST_TOKEN"],
        )

    async def _set(self, key: str, value: dict) -> None:
        await asyncio.to_thread(self.redis.set, key, json.dumps(value), ex=JOB_TTL_SECONDS)

    async def _get(self, key: str) -> dict:
        raw = await asyncio.to_thread(self.redis.get, key)
        if not raw:
            return {}
        if isinstance(raw, dict):
            return raw
        return json.loads(raw)

    async def _lpush(self, queue_name: str, value: dict) -> None:
        await asyncio.to_thread(self.redis.lpush, queue_name, json.dumps(value))

    async def _rpop(self, queue_name: str) -> dict | None:
        raw = await asyncio.to_thread(self.redis.rpop, queue_name)
        if not raw:
            return None
        if isinstance(raw, dict):
            return raw
        return json.loads(raw)

    async def enqueue_sync_job(
        self,
        user_id: str,
        github_url: str | None,
        portfolio_url: str | None,
        open_to_work: bool | None = None,
        initial_state: dict | None = None,
    ) -> str:
        job_id = str(uuid4())
        safe_github_url = (github_url or "").strip()
        safe_portfolio_url = (portfolio_url or "").strip()
        normalized_initial_state = initial_state or {
            "user_id": user_id,
            "github_url": safe_github_url,
            "portfolio_url": safe_portfolio_url,
            "open_to_work": bool(open_to_work),
            "sync_status": "pending",
            "error_message": None,
        }
        job = {
            "job_id": job_id,
            "type": "sync",
            "payload": {
                "user_id": user_id,
                "github_url": safe_github_url,
                "portfolio_url": safe_portfolio_url,
                "open_to_work": bool(open_to_work),
                "initial_state": normalized_initial_state,
            },
            "status": "queued",
            "stage": "pending",
            "message": "Queued",
            "progress_percent": 0,
            "result": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await self._set(f"job:{job_id}", job)
        await self._lpush("sync_jobs", job)
        return job_id

    async def enqueue_match_job(self, job_id: str, jd_text: str) -> str:
        queue_job_id = str(uuid4())
        job = {
            "job_id": queue_job_id,
            "type": "match",
            "payload": {"job_id": job_id, "jd_text": jd_text},
            "status": "queued",
            "stage": "pending",
            "message": "Queued",
            "progress_percent": 0,
            "result": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await self._set(f"job:{queue_job_id}", job)
        await self._lpush("match_jobs", job)
        return queue_job_id

    async def get_job_status(self, job_id: str) -> dict:
        job = await self._get(f"job:{job_id}")
        if not job:
            return {}
        return {
            "status": job.get("status", "unknown"),
            "stage": job.get("stage", "pending"),
            "message": job.get("message", ""),
            "progress_percent": int(job.get("progress_percent", 0)),
        }

    async def update_job_status(self, job_id: str, status: str, stage: str, message: str) -> None:
        job = await self._get(f"job:{job_id}")
        if not job:
            return
        mapping = SYNC_PROGRESS if job.get("type") == "sync" else MATCH_PROGRESS
        job.update(
            {
                "status": status,
                "stage": stage,
                "message": message,
                "progress_percent": mapping.get(stage, job.get("progress_percent", 0)),
            }
        )
        await self._set(f"job:{job_id}", job)

    async def complete_job(self, job_id: str, result: dict) -> None:
        await self.update_job_status(job_id, "complete", "complete", "Completed")
        job = await self._get(f"job:{job_id}")
        if not job:
            return
        job["result"] = result
        await self._set(f"job:{job_id}", job)

    async def fail_job(self, job_id: str, error: str) -> None:
        await self.update_job_status(job_id, "error", "error", error)

    async def pop_sync_job(self) -> dict | None:
        return await self._rpop("sync_jobs")

    async def pop_match_job(self) -> dict | None:
        return await self._rpop("match_jobs")


async def enqueue_job(queue: RedisQueue, queue_name: str, job_type: str, payload: dict) -> str:
    # Backward-compatible wrapper used by main.py
    if queue_name == "sync_jobs":
        return await queue.enqueue_sync_job(
            user_id=str(payload.get("user_id", "")),
            github_url=payload.get("github_url"),
            portfolio_url=payload.get("portfolio_url"),
            open_to_work=bool(payload.get("open_to_work", False)),
            initial_state=payload.get("initial_state"),
        )
    if queue_name == "match_jobs":
        return await queue.enqueue_match_job(
            job_id=str(payload.get("job_id", "")),
            jd_text=str(payload.get("jd_text", "")),
        )
    raise ValueError(f"Unknown queue_name: {queue_name}")


async def get_job_status(queue: RedisQueue, job_id: str) -> dict:
    # Backward-compatible wrapper used by main.py
    return await queue.get_job_status(job_id)
