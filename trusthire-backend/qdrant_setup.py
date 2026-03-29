from __future__ import annotations

import os

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PayloadSchemaType, VectorParams

load_dotenv()

COLLECTION_NAME = "trusthire_profiles"


def setup_qdrant_collection() -> None:
    qdrant_url = os.getenv("QDRANT_URL")
    qdrant_api_key = os.getenv("QDRANT_API_KEY")

    if not qdrant_url:
        raise ValueError("QDRANT_URL is not set")

    client = QdrantClient(url=qdrant_url, api_key=qdrant_api_key)

    collections = {c.name for c in client.get_collections().collections}
    if COLLECTION_NAME in collections:
        client.delete_collection(collection_name=COLLECTION_NAME)
        print(f"Deleted existing collection: {COLLECTION_NAME}")

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )

    client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="user_id",
        field_schema=PayloadSchemaType.KEYWORD,
    )
    client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="open_to_work",
        field_schema=PayloadSchemaType.BOOL,
    )

    print("Collection created successfully")
    print(client.get_collection(collection_name=COLLECTION_NAME))


if __name__ == "__main__":
    setup_qdrant_collection()
