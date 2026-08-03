"""Text2Cypher retriever wiring for Bedrock + Neo4j."""

from __future__ import annotations

import os
from typing import Any

from phase3.graphrag.schema_text import build_schema_text


def get_neo4j_driver():
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD required for GraphRAG")
    return GraphDatabase.driver(uri, auth=(user, password))


def build_retriever():
    """Return Text2CypherRetriever when neo4j-graphrag and Bedrock are configured."""
    from neo4j_graphrag.retrievers import Text2CypherRetriever

    driver = get_neo4j_driver()
    schema_text = build_schema_text()
    model_id = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")

    try:
        from neo4j_graphrag.llm import BedrockLLM

        llm = BedrockLLM(model_name=model_id, region_name=os.environ.get("AWS_REGION", "us-west-2"))
    except ImportError:
        raise RuntimeError("neo4j-graphrag BedrockLLM not available — pip install neo4j-graphrag") from None

    return Text2CypherRetriever(driver=driver, llm=llm, neo4j_schema=schema_text)


def extract_cypher(result: Any) -> str:
    """Pull generated Cypher from a neo4j-graphrag RetrieverResult (or compatible)."""
    metadata = getattr(result, "metadata", None)
    if isinstance(metadata, dict):
        cypher = metadata.get("cypher")
        if isinstance(cypher, str) and cypher.strip():
            return cypher.strip()

    direct = getattr(result, "cypher", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()

    if isinstance(result, dict):
        nested = result.get("metadata") or {}
        if isinstance(nested, dict):
            cypher = nested.get("cypher")
            if isinstance(cypher, str) and cypher.strip():
                return cypher.strip()
        cypher = result.get("cypher")
        if isinstance(cypher, str) and cypher.strip():
            return cypher.strip()

    return ""


def retrieve_cypher(question: str) -> dict[str, Any]:
    retriever = build_retriever()
    result = retriever.search(query_text=question)
    cypher = extract_cypher(result)
    items = list(getattr(result, "items", None) or [])
    return {"cypher": cypher, "records": items, "item_count": len(items)}
