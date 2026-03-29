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
        await asyncio.to_thread(
            self.redis.set,
            key,
            json.dumps(value),
            ex=JOB_TTL_SECONDS,
        )

    async def _get(self, key: str) -> dict:
        raw = await asyncio.to_thread(self.redis.get, key)
        if not raw:
            return {}
        if isinstance(raw, dict):
            return raw
        return json.loads(raw)

    async def _lpush(self, queue: str, value: dict) -> None:
        await asyncio.to_thread(self.redis.lpush, queue, json.dumps(value))

    async def _rpop(self, queue: str) -> dict | None:
        raw = await asyncio.to_thread(self.redis.rpop, queue)
        if not raw:
            return None
        return json.loads(raw)

    async def enqueue_sync_job(
        self, user_id: str, github_url: str | None, portfolio_url: str | None
    ) -> str:
        job_id = str(uuid4())
        job = {
            "job_id": job_id,
            "type": "sync",
            "payload": {
                "user_id": user_id,
                "github_url": github_url or "",
                "portfolio_url": portfolio_url or "",
            },
            "status": "queued",
            "stage": "pending",
            "message": "Queued",
            "result": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "progress_percent": 0,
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
            "result": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "progress_percent": 0,
        }
        await self._set(f"job:{queue_job_id}", job)
        await self._lpush("match_jobs", job)
        return queue_job_id

    async def get_job_status(self, job_id: str) -> dict:
        return await self._get(f"job:{job_id}")

    async def update_job_status(
        self, job_id: str, status: str, stage: str, message: str
    ) -> None:
        job = await self._get(f"job:{job_id}")
        if not job:
            return
        job["status"] = status
        job["stage"] = stage
        job["message"] = message
        mapping = SYNC_PROGRESS if job.get("type") == "sync" else MATCH_PROGRESS
        job["progress_percent"] = mapping.get(stage, job.get("progress_percent", 0))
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
