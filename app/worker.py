from __future__ import annotations

import asyncio
from typing import Any

from app.database import get_supabase_admin
from app.langgraph.state import build_ingestion_graph, build_matching_graph
from app.redis_queue import RedisQueue


async def _run_sync_job(job: dict[str, Any], queue: RedisQueue) -> None:
    job_id = job["job_id"]
    payload = job["payload"]
    supa = get_supabase_admin()
    profile = (
        supa.table("profiles")
        .select("open_to_work")
        .eq("user_id", payload["user_id"])
        .limit(1)
        .execute()
        .data
    )
    open_to_work = bool(profile[0]["open_to_work"]) if profile else False
    await queue.update_job_status(job_id, "running", "fetching_github", "Fetching GitHub")
    graph = build_ingestion_graph()
    state = {
        "user_id": payload["user_id"],
        "github_url": payload["github_url"],
        "portfolio_url": payload["portfolio_url"],
        "open_to_work": open_to_work,
        "redis_job_id": job_id,
        "sync_status": "pending",
    }
    await graph.ainvoke(state)


async def _run_match_job(job: dict[str, Any], queue: RedisQueue) -> None:
    job_id = job["job_id"]
    payload = job["payload"]
    await queue.update_job_status(job_id, "running", "searching", "Parsing JD and searching candidates")
    graph = build_matching_graph()
    state = {
        "job_id": payload["job_id"],
        "jd_text": payload["jd_text"],
        "redis_job_id": job_id,
        "match_status": "pending",
    }
    await graph.ainvoke(state)


async def run_worker() -> None:
    queue = RedisQueue()
    running: set[asyncio.Task] = set()
    while True:
        sync_job = await queue.pop_sync_job()
        if sync_job:
            task = asyncio.create_task(_run_sync_job(sync_job, queue))
            running.add(task)
            task.add_done_callback(running.discard)

        match_job = await queue.pop_match_job()
        if match_job:
            task = asyncio.create_task(_run_match_job(match_job, queue))
            running.add(task)
            task.add_done_callback(running.discard)

        await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(run_worker())
