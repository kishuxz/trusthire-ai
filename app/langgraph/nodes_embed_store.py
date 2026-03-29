from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from app.database import get_supabase_admin
from app.langgraph.types import TrustHireState
from app.qdrant_setup import store_chunk
from app.redis_queue import RedisQueue


async def embed_store_node(state: TrustHireState) -> TrustHireState:
    supabase = get_supabase_admin()
    redis = RedisQueue()
    redis_job_id = state.get("redis_job_id")
    if redis_job_id:
        await redis.update_job_status(redis_job_id, "running", "embedding", "Embedding chunks")

    chunks = state.get("parsed_chunks", [])
    user_id = state.get("user_id", "")
    open_to_work = state.get("open_to_work", False)
    successes = 0
    for chunk in chunks:
        for attempt in range(3):
            try:
                qdrant_id = await asyncio.to_thread(store_chunk, chunk, user_id, open_to_work)
                if not qdrant_id:
                    break
                supabase.table("profile_chunks").insert(
                    {
                        "user_id": user_id,
                        "project_name": chunk.get("project_name"),
                        "description": chunk.get("problem_solved"),
                        "tech_stack": chunk.get("tech_stack", []),
                        "skills_demonstrated": chunk.get("skills_demonstrated", []),
                        "impact_metrics": chunk.get("impact_metrics"),
                        "problem_solved": chunk.get("problem_solved"),
                        "source": chunk.get("source", "github"),
                        "qdrant_id": qdrant_id,
                    }
                ).execute()
                successes += 1
                break
            except Exception:
                await asyncio.sleep(5 * (attempt + 1))

    if successes == 0 and chunks:
        state["sync_status"] = "error"
        state["embeddings_stored"] = False
        state["error_message"] = "All embedding/store operations failed."
        if redis_job_id:
            await redis.fail_job(redis_job_id, state["error_message"])
        return state

    supabase.table("profiles").update(
        {
            "last_synced_at": datetime.now(timezone.utc).isoformat(),
            "sync_status": "complete",
        }
    ).eq("user_id", user_id).execute()

    state["embeddings_stored"] = True
    state["sync_status"] = "complete"
    state["error_message"] = None
    if redis_job_id:
        await redis.complete_job(redis_job_id, {"stored_chunks": successes})
    return state
