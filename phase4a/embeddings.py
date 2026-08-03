"""Amazon Bedrock embedding client (Titan Text Embeddings V2)."""

from __future__ import annotations

import json
import logging
import time
from typing import Sequence

import boto3

from phase4a.config import VectorSearchConfig, load_config

logger = logging.getLogger(__name__)


def _bedrock_runtime(cfg: VectorSearchConfig):
    return boto3.client("bedrock-runtime", region_name=cfg.aws_region)


def truncate_text(text: str, max_chars: int) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rstrip() + "…"


def embed_texts(
    texts: Sequence[str],
    *,
    cfg: VectorSearchConfig | None = None,
    max_retries: int = 4,
) -> list[list[float]]:
    """Embed one or more texts with Bedrock. Returns vectors aligned to input order."""
    cfg = cfg or load_config()
    client = _bedrock_runtime(cfg)
    vectors: list[list[float]] = []

    for raw in texts:
        text = truncate_text(raw, cfg.max_text_chars)
        if not text:
            raise ValueError("Cannot embed empty review text")

        body = {
            "inputText": text,
            "dimensions": cfg.embedding_dimensions,
            "normalize": True,
        }
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                response = client.invoke_model(
                    modelId=cfg.embedding_model_id,
                    body=json.dumps(body),
                    contentType="application/json",
                    accept="application/json",
                )
                payload = json.loads(response["body"].read())
                embedding = payload.get("embedding")
                if not isinstance(embedding, list) or not embedding:
                    raise RuntimeError(f"Bedrock returned no embedding: {payload!r}")
                if len(embedding) != cfg.embedding_dimensions:
                    raise RuntimeError(
                        f"Expected {cfg.embedding_dimensions}-d embedding, got {len(embedding)}"
                    )
                vectors.append([float(x) for x in embedding])
                last_error = None
                break
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                sleep_s = min(2**attempt, 16)
                logger.warning(
                    "Bedrock embed attempt %s/%s failed (%s); retry in %ss",
                    attempt + 1,
                    max_retries,
                    exc,
                    sleep_s,
                )
                time.sleep(sleep_s)
        if last_error is not None:
            raise RuntimeError(f"Failed to embed text after {max_retries} attempts") from last_error

    return vectors


def embed_query(text: str, *, cfg: VectorSearchConfig | None = None) -> list[float]:
    return embed_texts([text], cfg=cfg)[0]
