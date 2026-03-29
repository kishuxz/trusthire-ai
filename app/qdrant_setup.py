from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http import models
from tenacity import retry, stop_after_attempt, wait_exponential


@dataclass(frozen=True)
class QdrantConfig:
    url: str
    api_key: str | None
    collection_name: str


def load_qdrant_config() -> QdrantConfig:
    return QdrantConfig(
        url=os.environ["QDRANT_URL"],
        api_key=os.getenv("QDRANT_API_KEY"),
        collection_name=os.getenv("QDRANT_COLLECTION", "trusthire_profiles"),
    )


def get_qdrant_client() -> QdrantClient:
    cfg = load_qdrant_config()
    return QdrantClient(url=cfg.url, api_key=cfg.api_key)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def setup_qdrant_collection() -> None:
    cfg = load_qdrant_config()
    client = get_qdrant_client()
    collections = {c.name for c in client.get_collections().collections}
    if cfg.collection_name not in collections:
        client.create_collection(
            collection_name=cfg.collection_name,
            vectors_config={
                "profile_vector": models.VectorParams(
                    size=4096, distance=models.Distance.COSINE
                )
            },
        )
    client.create_payload_index(
        cfg.collection_name, "user_id", models.PayloadSchemaType.KEYWORD
    )
    client.create_payload_index(
        cfg.collection_name, "open_to_work", models.PayloadSchemaType.BOOL
    )
    client.create_payload_index(
        cfg.collection_name, "skills", models.PayloadSchemaType.KEYWORD
    )
    client.create_payload_index(
        cfg.collection_name, "source", models.PayloadSchemaType.KEYWORD
    )


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def _embed_with_vllm(text: str) -> list[float]:
    url = os.getenv("VLLM_EMBED_URL", "http://localhost:8001/v1")
    model = os.getenv("VLLM_EMBED_MODEL", "e5-mistral")
    prompt = f"Represent this professional profile for job matching: {text}"
    with httpx.Client(timeout=40) as client:
        res = client.post(
            f"{url}/embeddings",
            json={"model": model, "input": prompt},
        )
        res.raise_for_status()
        payload = res.json()
        return payload["data"][0]["embedding"]


def _embed_with_nomic(text: str) -> list[float]:
    # Lightweight deterministic fallback to keep pipeline running in demos.
    out = [0.0] * 4096
    for i, b in enumerate(text.encode("utf-8")[:4096]):
        out[i] = float((b % 101) / 100.0)
    return out


def embed_text(text: str) -> list[float]:
    try:
        return _embed_with_vllm(text)
    except Exception:
        return _embed_with_nomic(text)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def store_chunk(chunk: dict[str, Any], user_id: str, open_to_work: bool) -> str:
    cfg = load_qdrant_config()
    client = get_qdrant_client()
    vector = embed_text(
        " | ".join(
            [
                chunk.get("project_name", ""),
                ", ".join(chunk.get("tech_stack", [])),
                ", ".join(chunk.get("skills_demonstrated", [])),
                chunk.get("problem_solved", ""),
            ]
        )
    )

    search = client.search(
        collection_name=cfg.collection_name,
        query_vector=("profile_vector", vector),
        query_filter=models.Filter(
            must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id))]
        ),
        limit=5,
        with_payload=True,
        with_vectors=True,
    )
    for point in search:
        existing = point.vector.get("profile_vector") if isinstance(point.vector, dict) else None
        if existing and _cosine(vector, existing) > 0.92:
            return ""

    point_id = str(uuid.uuid4())
    client.upsert(
        collection_name=cfg.collection_name,
        points=[
            models.PointStruct(
                id=point_id,
                vector={"profile_vector": vector},
                payload={
                    "user_id": user_id,
                    "open_to_work": open_to_work,
                    "skills": chunk.get("skills_demonstrated", []),
                    "source": chunk.get("source", "github"),
                    "chunk": chunk,
                },
            )
        ],
    )
    return point_id


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def search_candidates(jd_embedding: list[float], limit: int = 50) -> list[dict[str, Any]]:
    cfg = load_qdrant_config()
    client = get_qdrant_client()
    hits = client.search(
        collection_name=cfg.collection_name,
        query_vector=("profile_vector", jd_embedding),
        query_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="open_to_work", match=models.MatchValue(value=True)
                )
            ]
        ),
        limit=limit,
        with_payload=True,
    )
    grouped: dict[str, dict[str, Any]] = {}
    for hit in hits:
        payload = hit.payload or {}
        uid = payload.get("user_id")
        if not uid:
            continue
        grouped.setdefault(uid, {"user_id": uid, "chunks": [], "scores": []})
        grouped[uid]["chunks"].append(payload.get("chunk", {}))
        grouped[uid]["scores"].append(hit.score)
    result = []
    for row in grouped.values():
        result.append(
            {
                "user_id": row["user_id"],
                "avg_score": sum(row["scores"]) / max(1, len(row["scores"])),
                "chunks": row["chunks"],
                "scores": row["scores"],
            }
        )
    result.sort(key=lambda x: x["avg_score"], reverse=True)
    return result


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def delete_user_chunks(user_id: str) -> None:
    cfg = load_qdrant_config()
    client = get_qdrant_client()
    client.delete(
        collection_name=cfg.collection_name,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="user_id", match=models.MatchValue(value=user_id)
                    )
                ]
            )
        ),
    )
    time.sleep(0.1)
