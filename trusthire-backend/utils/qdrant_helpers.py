from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import FieldCondition, Filter, MatchValue
from sentence_transformers import SentenceTransformer

VECTOR_SIZE = 384
DEFAULT_COLLECTION = "trusthire_profiles"

_model: SentenceTransformer | None = None


def _get_embedding_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


@dataclass(frozen=True)
class QdrantConfig:
    url: str
    api_key: str | None
    collection_name: str = DEFAULT_COLLECTION


def load_qdrant_config() -> QdrantConfig:
    return QdrantConfig(
        url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        api_key=os.getenv("QDRANT_API_KEY"),
        collection_name=os.getenv("QDRANT_COLLECTION", DEFAULT_COLLECTION),
    )


def get_qdrant_client(config: QdrantConfig | None = None) -> QdrantClient:
    cfg = config or load_qdrant_config()
    return QdrantClient(url=cfg.url, api_key=cfg.api_key)


def embed_text(text: str) -> list[float]:
    embedding = _get_embedding_model().encode(text)
    return embedding.tolist()


def store_chunk(chunk: dict[str, Any], user_id: str, open_to_work: bool) -> str:
    cfg = load_qdrant_config()
    client = get_qdrant_client(cfg)

    text_for_embedding = " | ".join(
        [
            str(chunk.get("project_name", "")),
            ", ".join(chunk.get("tech_stack", []) or []),
            ", ".join(chunk.get("skills_demonstrated", []) or []),
            str(chunk.get("problem_solved", "")),
        ]
    ).strip()

    vector = embed_text(text_for_embedding)
    hits = client.query_points(
        collection_name=cfg.collection_name,
        query=vector,
        query_filter=models.Filter(
            must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id))]
        ),
        limit=1,
        with_payload=False,
    ).points
    if hits and hits[0].score is not None and hits[0].score > 0.92:
        return ""

    point_id = str(uuid.uuid4())
    print(
        f"[qdrant_helpers] upsert -> url={cfg.url} collection={cfg.collection_name} "
        f"user_id={user_id} project={chunk.get('project_name', '')!r}"
    )
    client.upsert(
        collection_name=cfg.collection_name,
        points=[
            models.PointStruct(
                id=point_id,
                vector=vector,
                payload={
                    "user_id": user_id,
                    "open_to_work": open_to_work,
                    "skills": chunk.get("skills_demonstrated", []) or [],
                    "source": chunk.get("source", "github"),
                    "achievement_bullets": chunk.get("achievement_bullets", []) or [],
                    "chunk": {
                        "project_name": chunk.get("project_name", ""),
                        "tech_stack": chunk.get("tech_stack", []),
                        "skills_demonstrated": chunk.get("skills_demonstrated", []),
                        "problem_solved": chunk.get("problem_solved", ""),
                        "impact_metrics": chunk.get("impact_metrics", ""),
                    },
                },
            )
        ],
    )
    return point_id


def search_candidates(jd_embedding: list[float], limit: int = 50) -> list[dict[str, Any]]:
    cfg = load_qdrant_config()
    client = get_qdrant_client(cfg)
    print(
        f"[qdrant_helpers.search] collection={cfg.collection_name} url={cfg.url} "
        f"embedding_dim={len(jd_embedding)} limit={limit}"
    )
    print(f"[qdrant_helpers.search] embedding_preview={jd_embedding[:8]}")

    open_to_work_filter = Filter(
        must=[
            FieldCondition(
                key="open_to_work",
                match=MatchValue(value=True),
            )
        ]
    )
    print(f"[qdrant_helpers.search] using filter={open_to_work_filter}")

    hits = client.query_points(
        collection_name=cfg.collection_name,
        query=jd_embedding,
        query_filter=open_to_work_filter,
        limit=limit,
        with_payload=True,
    ).points
    print(f"[qdrant_helpers.search] filtered_hits_count={len(hits)}")

    if not hits:
        print("[qdrant_helpers.search] no filtered hits; retrying WITHOUT filter for diagnostics")
        unfiltered_hits = client.query_points(
            collection_name=cfg.collection_name,
            query=jd_embedding,
            limit=limit,
            with_payload=True,
        ).points
        print(f"[qdrant_helpers.search] unfiltered_hits_count={len(unfiltered_hits)}")
        if unfiltered_hits:
            print("[qdrant_helpers.search] open_to_work filter appears to be blocking results; using unfiltered hits")
            hits = unfiltered_hits

    grouped: dict[str, dict[str, Any]] = {}
    for hit in hits:
        payload = hit.payload or {}
        uid = payload.get("user_id")
        if not uid:
            continue
        grouped.setdefault(uid, {"user_id": uid, "chunks": [], "scores": []})
        grouped[uid]["chunks"].append(payload.get("chunk", {}))
        grouped[uid]["scores"].append(float(hit.score or 0.0))

    out: list[dict[str, Any]] = []
    for row in grouped.values():
        scores = row["scores"]
        out.append(
            {
                "user_id": row["user_id"],
                "chunks": row["chunks"],
                "scores": scores,
                "avg_score": (sum(scores) / len(scores)) if scores else 0.0,
            }
        )
    out.sort(key=lambda x: x["avg_score"], reverse=True)
    print(
        f"[qdrant_helpers.search] candidates_found={len(out)} "
        f"top_user={(out[0]['user_id'] if out else None)}"
    )
    return out


def delete_user_chunks(user_id: str) -> None:
    cfg = load_qdrant_config()
    client = get_qdrant_client(cfg)
    client.delete(
        collection_name=cfg.collection_name,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id))]
            )
        ),
    )
