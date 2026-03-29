from __future__ import annotations

import asyncio
import os
from typing import Any

from dotenv import load_dotenv

from database import get_supabase_admin
from pipelines.pipeline_a import run_pipeline_a
from pipelines.pipeline_b import build_pipeline_b_graph
from redis_queue import RedisQueue

load_dotenv()


async def _run_sync_job(job: dict[str, Any], queue: RedisQueue) -> None:
    job_id = job.get("job_id", "")
    payload = job.get("payload", {})
    print(
        f"[worker] sync job received: queue_job_id={job_id} user_id={payload.get('user_id')} "
        f"payload_keys={list(payload.keys())}"
    )
    try:
        supabase = get_supabase_admin()
        initial_state = payload.get("initial_state")
        if isinstance(initial_state, dict):
            print(
                f"[worker] sync job initial_state from payload -> "
                f"github_url={initial_state.get('github_url', '')!r} "
                f"portfolio_url={initial_state.get('portfolio_url', '')!r}"
            )
        else:
            profile = (
                supabase.table("profiles")
                .select("open_to_work")
                .eq("user_id", payload["user_id"])
                .limit(1)
                .execute()
                .data
            )
            open_to_work = bool(profile[0]["open_to_work"]) if profile else False
            initial_state = {
                "user_id": payload["user_id"],
                "github_url": (payload.get("github_url") or "").strip(),
                "portfolio_url": (payload.get("portfolio_url") or "").strip(),
                "open_to_work": open_to_work,
                "sync_status": "pending",
                "error_message": None,
            }
            print(
                f"[worker] sync job reconstructed state -> "
                f"github_url={initial_state['github_url']!r} "
                f"portfolio_url={initial_state['portfolio_url']!r}"
            )

        initial_state["redis_job_id"] = job_id

        await queue.update_job_status(job_id, "running", "fetching_github", "Fetching GitHub data")
        print(f"[worker] sync job running: {job_id} stage=fetching_github")
        final_state = await run_pipeline_a(
            user_id=str(initial_state.get("user_id", "")),
            github_url=str(initial_state.get("github_url", "")),
            portfolio_url=str(initial_state.get("portfolio_url", "")),
            open_to_work=bool(initial_state.get("open_to_work", False)),
            redis_job_id=job_id,
        )
        if final_state.get("sync_status") == "error":
            print(f"[worker] sync job failed in pipeline: {job_id} error={final_state.get('error_message')}")
            await queue.fail_job(job_id, final_state.get("error_message", "Sync pipeline failed"))
            return
        await queue.complete_job(
            job_id, {"sync_status": final_state.get("sync_status"), "chunks": len(final_state.get("parsed_chunks", []))}
        )
        print(f"[worker] sync job complete: {job_id}")
    except Exception as exc:
        print(f"[worker] sync job exception: {job_id} error={exc}")
        await queue.fail_job(job_id, f"sync worker error: {exc}")


async def _run_match_job(job: dict[str, Any], queue: RedisQueue) -> None:
    queue_job_id = job.get("job_id", "")
    payload = job.get("payload", {})
    match_target_job_id = payload.get("job_id")
    jd_text = payload.get("jd_text", "")
    print(
        "[worker] match job received: "
        f"queue_job_id={queue_job_id} job_id={match_target_job_id} jd_len={len(jd_text)}"
    )
    try:
        await queue.update_job_status(
            queue_job_id, "running", "searching", "Parsing JD and searching candidates"
        )
        print(f"[worker] match job running: {queue_job_id} stage=searching")
        graph = build_pipeline_b_graph()
        final_state = await graph.ainvoke(
            {
                "job_id": match_target_job_id,
                "jd_text": jd_text,
                "match_status": "pending",
                "redis_job_id": queue_job_id,
            }
        )
        if final_state.get("match_status") == "error":
            print(
                f"[worker] match job failed in pipeline: "
                f"{queue_job_id} error={final_state.get('error_message')}"
            )
            await queue.fail_job(
                queue_job_id, final_state.get("error_message", "Matching pipeline failed")
            )
            return
        await queue.complete_job(
            queue_job_id,
            {
                "match_status": final_state.get("match_status"),
                "final_candidates": len(final_state.get("final_ranking", [])),
            },
        )
        print(f"[worker] match job complete: {queue_job_id}")
    except Exception as exc:
        print(f"[worker] match job exception: {queue_job_id} error={exc}")
        await queue.fail_job(queue_job_id, f"match worker error: {exc}")


async def run_worker() -> None:
    print("[worker] starting...")
    print(f"[worker] UPSTASH_REDIS_REST_URL set={bool(os.getenv('UPSTASH_REDIS_REST_URL'))}")
    print(f"[worker] UPSTASH_REDIS_REST_TOKEN set={bool(os.getenv('UPSTASH_REDIS_REST_TOKEN'))}")
    queue = RedisQueue()
    running: set[asyncio.Task] = set()
    idle_ticks = 0
    while True:
        sync_job = await queue.pop_sync_job()
        if sync_job:
            print(f"[worker] dequeued sync job: {sync_job.get('job_id')}")
            task = asyncio.create_task(_run_sync_job(sync_job, queue))
            running.add(task)
            task.add_done_callback(lambda t: running.discard(t))

        match_job = await queue.pop_match_job()
        if match_job:
            print(f"[worker] dequeued match job: {match_job.get('job_id')}")
            task = asyncio.create_task(_run_match_job(match_job, queue))
            running.add(task)
            task.add_done_callback(lambda t: running.discard(t))

        if not sync_job and not match_job:
            idle_ticks += 1
            if idle_ticks % 30 == 0:
                print(f"[worker] idle... active_tasks={len(running)}")
        else:
            idle_ticks = 0

        await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(run_worker())
