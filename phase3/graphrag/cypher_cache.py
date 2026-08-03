"""In-process LRU cache of successful question → Cypher mappings."""

from __future__ import annotations

import re
import threading
from collections import OrderedDict


def normalize_cache_key(question: str) -> str:
    """Stable cache key: trim, lowercase, collapse whitespace."""
    text = (question or "").strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


class CypherCache:
    """Thread-safe LRU of normalized question → Cypher."""

    def __init__(self, max_size: int = 256) -> None:
        self._max_size = max(1, max_size)
        self._data: OrderedDict[str, str] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, question: str) -> str | None:
        key = normalize_cache_key(question)
        if not key:
            return None
        with self._lock:
            cypher = self._data.get(key)
            if cypher is None:
                return None
            self._data.move_to_end(key)
            return cypher

    def put(self, question: str, cypher: str) -> None:
        key = normalize_cache_key(question)
        cleaned = (cypher or "").strip()
        if not key or not cleaned:
            return
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = cleaned
            while len(self._data) > self._max_size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


# Process-wide cache shared by Ask AI GraphRAG path.
cypher_cache = CypherCache()
