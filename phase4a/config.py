"""Phase 4a configuration — Bedrock embedding model + Neo4j vector index."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class VectorSearchConfig:
    """Runtime settings for embedding generation and similarity search."""

    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str
    aws_region: str
    embedding_model_id: str
    embedding_dimensions: int
    index_name: str
    embedding_property: str
    batch_size: int
    max_text_chars: int
    similarity_function: str


def load_config() -> VectorSearchConfig:
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD is required for Phase 4a vector search")

    dims = int(os.environ.get("BEDROCK_EMBEDDING_DIMENSIONS", "1024"))
    if dims not in {256, 512, 1024}:
        raise ValueError(
            f"BEDROCK_EMBEDDING_DIMENSIONS must be 256, 512, or 1024 for Titan V2; got {dims}"
        )

    batch_size = int(os.environ.get("PHASE4A_EMBED_BATCH_SIZE", "32"))
    if batch_size < 1 or batch_size > 200:
        raise ValueError("PHASE4A_EMBED_BATCH_SIZE must be between 1 and 200")

    return VectorSearchConfig(
        neo4j_uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        neo4j_user=os.environ.get("NEO4J_USER", "neo4j"),
        neo4j_password=password,
        aws_region=os.environ.get("AWS_REGION", "us-west-2"),
        embedding_model_id=os.environ.get(
            "BEDROCK_EMBEDDING_MODEL_ID",
            "amazon.titan-embed-text-v2:0",
        ),
        embedding_dimensions=dims,
        index_name=os.environ.get("PHASE4A_VECTOR_INDEX", "performance_review_embedding"),
        embedding_property=os.environ.get("PHASE4A_EMBEDDING_PROPERTY", "embedding"),
        batch_size=batch_size,
        max_text_chars=int(os.environ.get("PHASE4A_MAX_TEXT_CHARS", "8000")),
        similarity_function=os.environ.get("PHASE4A_SIMILARITY", "cosine"),
    )
