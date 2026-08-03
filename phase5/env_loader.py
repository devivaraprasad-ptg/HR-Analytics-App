"""Load local Neo4j / AWS settings from a .env file if present."""

from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(path: Path | None = None) -> Path | None:
    """Parse KEY=VALUE lines into os.environ (does not override existing vars)."""
    candidates: list[Path] = []
    if path is not None:
        candidates.append(path)
    here = Path(__file__).resolve().parent
    candidates.extend(
        [
            here / ".env",
            here.parent / ".env",
            Path.cwd() / ".env",
        ]
    )

    for env_path in candidates:
        if not env_path.is_file():
            continue
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip("'").strip('"')
            if key and key not in os.environ:
                os.environ[key] = value
        return env_path
    return None
