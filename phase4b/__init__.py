"""Phase 4b — GraphRAG Q&A (re-exports Phase 3 implementation for doc alignment).

Canonical implementation lives in ``phase3.graphrag``. This package provides a
stable Phase-4b import path matching the original build specification.
"""

from __future__ import annotations

from phase3.graphrag.pipeline import run_fixed_cypher, run_question, validate_cypher
from phase3.graphrag.retriever import build_retriever, retrieve_cypher
from phase3.graphrag.schema_text import build_schema_text

__all__ = [
    "build_retriever",
    "build_schema_text",
    "retrieve_cypher",
    "run_fixed_cypher",
    "run_question",
    "validate_cypher",
]
