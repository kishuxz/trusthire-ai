from __future__ import annotations

import asyncio
import os
import traceback
from datetime import datetime, timezone

from context import current_sync_context
from database import get_supabase_admin
from redis_queue import RedisQueue
from state import TrustHireState
from utils.qdrant_helpers import embed_text, get_qdrant_client, load_qdrant_config, store_chunk


async def embed_store_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"sync_status": "embedding", "embeddings_stored": False}
    user_id = (current_sync_context.get("user_id") or "").strip()
    if not user_id:
        user_id = (state.get("user_id") or "").strip()
    open_to_work = bool(current_sync_context.get("open_to_work", True))
    if "open_to_work" in state:
        open_to_work = bool(state.get("open_to_work", open_to_work))
    parsed_chunks = state.get("parsed_chunks", []) or []
    redis_job_id = state.get("redis_job_id")
    queue = RedisQueue()
    supabase = get_supabase_admin()

    print("[embed_store] starting embed_store_node")
    print(
        f"[embed_store] state summary user_id={user_id!r} open_to_work={open_to_work} "
        f"parsed_chunks_count={len(parsed_chunks)}"
    )
    if parsed_chunks:
        preview = [str(c.get("project_name", "unknown")) for c in parsed_chunks[:5]]
        print(f"[embed_store] parsed chunk preview (first 5): {preview}")
    else:
        print("[embed_store] no parsed_chunks were received from llm_parse node")

    qdrant_url_env = os.getenv("QDRANT_URL")
    print(f"[embed_store] QDRANT_URL from env: {qdrant_url_env!r}")
    try:
        qdrant_cfg = load_qdrant_config()
        print(
            f"[embed_store] qdrant config resolved -> url={qdrant_cfg.url} "
            f"collection={qdrant_cfg.collection_name} api_key_set={bool(qdrant_cfg.api_key)}"
        )
        qdrant_client = get_qdrant_client(qdrant_cfg)
        collection_info = await asyncio.to_thread(
            qdrant_client.get_collection, qdrant_cfg.collection_name
        )
        print(f"[embed_store] qdrant collection reachable: {collection_info.config.params.vectors}")
    except Exception as exc:
        print(f"[embed_store] qdrant preflight failed: {exc}")
        print(traceback.format_exc())

    if redis_job_id:
        await queue.update_job_status(redis_job_id, "running", "embedding", "Embedding and storing profile chunks")

    stored_count = 0
    errors: list[str] = []

    for index, chunk in enumerate(parsed_chunks, start=1):
        text_for_embedding = " | ".join(
            [
                str(chunk.get("project_name", "")),
                ", ".join(chunk.get("tech_stack", []) or []),
                ", ".join(chunk.get("skills_demonstrated", []) or []),
                str(chunk.get("problem_solved", "")),
            ]
        ).strip()
        print(
            f"[embed_store] chunk {index}/{len(parsed_chunks)} "
            f"project={chunk.get('project_name', '')!r} text_len={len(text_for_embedding)}"
        )

        embedded = False
        for attempt in range(3):
            try:
                print(
                    f"[embed_store] calling embed_text() for project={chunk.get('project_name', '')!r} "
                    f"attempt={attempt + 1}/3"
                )
                _ = await asyncio.to_thread(embed_text, text_for_embedding)
                embedded = True
                print(
                    f"[embed_store] embed_text() succeeded for project={chunk.get('project_name', '')!r}"
                )
                break
            except Exception as exc:
                print(
                    f"[embed_store] embed_text() failed for project={chunk.get('project_name', '')!r} "
                    f"attempt={attempt + 1}/3 error={exc}"
                )
                print(traceback.format_exc())
                if attempt < 2:
                    await asyncio.sleep(5)
                else:
                    errors.append(f"embedding failed for {chunk.get('project_name', '')}: {exc}")
        if not embedded:
            print(
                f"[embed_store] skipping project={chunk.get('project_name', '')!r} because embedding failed"
            )
            continue

        try:
            print(
                f"[embed_store] calling store_chunk() for project={chunk.get('project_name', '')!r}"
            )
            qdrant_id = await asyncio.to_thread(store_chunk, chunk, user_id, open_to_work)
            print(
                f"[embed_store] store_chunk() returned qdrant_id={qdrant_id!r} "
                f"for project={chunk.get('project_name', '')!r}"
            )
        except Exception as exc:
            print(
                f"[embed_store] store_chunk() failed for project={chunk.get('project_name', '')!r}: {exc}"
            )
            print(traceback.format_exc())
            errors.append(f"qdrant write failed for {chunk.get('project_name', '')}: {exc}")
            continue

        if not qdrant_id:
            print(
                f"[embed_store] duplicate/skip detected for project={chunk.get('project_name', '')!r}; "
                "nothing inserted into qdrant"
            )
            continue

        try:
            await asyncio.to_thread(
                lambda: supabase.table("profile_chunks")
                .insert(
                    {
                        "user_id": user_id,
                        "project_name": chunk.get("project_name"),
                        "description": chunk.get("problem_solved"),
                        "tech_stack": chunk.get("tech_stack", []),
                        "skills_demonstrated": chunk.get("skills_demonstrated", []),
                        "impact_metrics": chunk.get("impact_metrics"),
                        "problem_solved": chunk.get("problem_solved"),
                        "source": chunk.get("source", "github"),
                        "achievement_bullets": chunk.get("achievement_bullets", []),
                        "qdrant_id": qdrant_id,
                    }
                )
                .execute()
            )
            stored_count += 1
            print(
                f"[embed_store] inserted profile_chunks row for project={chunk.get('project_name', '')!r} "
                f"qdrant_id={qdrant_id}"
            )
        except Exception as exc:
            print(
                f"[embed_store] supabase insert failed for project={chunk.get('project_name', '')!r}: {exc}"
            )
            print(traceback.format_exc())
            errors.append(f"supabase insert failed for {chunk.get('project_name', '')}: {exc}")

    if parsed_chunks and stored_count == 0:
        out["sync_status"] = "error"
        out["embeddings_stored"] = False
        out["error_message"] = "All chunks failed to embed/store."
        if errors:
            out["error_message"] += " " + " | ".join(errors[:3])
        print(f"[embed_store] terminal failure: {out['error_message']}")
        if redis_job_id:
            await queue.fail_job(redis_job_id, out["error_message"])
        return {**state, **out}

    await asyncio.to_thread(
        lambda: supabase.table("profiles")
        .update({"last_synced_at": datetime.now(timezone.utc).isoformat(), "sync_status": "complete"})
        .eq("user_id", user_id)
        .execute()
    )

    out["embeddings_stored"] = True
    out["sync_status"] = "complete"
    print(
        f"[embed_store] complete stored_count={stored_count} total_chunks={len(parsed_chunks)} "
        f"errors={len(errors)}"
    )
    if errors:
        out["error_message"] = " | ".join(errors[:3])
        print(f"[embed_store] non-fatal errors: {out['error_message']}")
    if redis_job_id:
        await queue.complete_job(redis_job_id, {"stored_chunks": stored_count})

    return {**state, **out}
