from __future__ import annotations

import uuid
from typing import Callable


class IdFactory:
    def __init__(self, prefix: str = ""):
        self._prefix = prefix
        self._counter = 0

    def next(self, label: str = "") -> str:
        self._counter += 1
        base = f"{self._prefix}{label}{self._counter:08d}" if label else f"{self._prefix}{self._counter:08d}"
        return base

    def uuid(self, label: str = "") -> str:
        return f"{self._prefix}{label}{uuid.uuid4().hex[:12]}"


def prefix_columns(df, mapping: dict[str, str], rename_only: dict[str, str] | None = None):
    """Rename canonical id columns to source-prefixed bronze columns."""
    import pandas as pd

    out = df.copy()
    for old, new in (rename_only or {}).items():
        if old in out.columns:
            out = out.rename(columns={old: new})
    for col, new_col in mapping.items():
        if col in out.columns:
            out = out.rename(columns={col: new_col})
    return out
