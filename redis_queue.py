from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from uuid import uuid4

from upstash_redis import Redis

JOB_TTL_SECONDS = 60 * 60 * 24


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
        return raw if isinstance(raw, dict) else json.loads(raw)

    async def _lpush(self, queue_name: str, payload: dict) -> None:
        await asyncio.to_thread(self.redis.lpush, queue_name, json.dumps(payload))


async def enqueue_job(queue: RedisQueue, queue_name: str, job_type: str, payload: dict) -> str:
    job_id = str(uuid4())
    job = {
        "job_id": job_id,
        "type": job_type,
        "status": "queued",
        "stage": "pending",
        "message": "Queued",
        "progress_percent": 0,
        "payload": payload,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await queue._set(f"job:{job_id}", job)
    await queue._lpush(queue_name, job)
    return job_id


async def get_job_status(queue: RedisQueue, job_id: str) -> dict:
    return await queue._get(f"job:{job_id}")
