"""Unit tests for phase5.env_loader."""

from __future__ import annotations

from pathlib import Path

from phase5.env_loader import load_dotenv


def test_load_dotenv_sets_missing_keys_only(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "NEO4J_URI=bolt://localhost:7687\n"
        "NEO4J_PASSWORD=from-file\n"
        "# comment\n"
        "EMPTY=\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("NEO4J_URI", raising=False)
    monkeypatch.setenv("NEO4J_PASSWORD", "already-set")

    loaded = load_dotenv(env_file)
    assert loaded == env_file
    assert loaded is not None
    import os

    assert os.environ["NEO4J_URI"] == "bolt://localhost:7687"
    assert os.environ["NEO4J_PASSWORD"] == "already-set"


def test_load_dotenv_missing_file_returns_none(tmp_path: Path) -> None:
    assert load_dotenv(tmp_path / "nope.env") is None
