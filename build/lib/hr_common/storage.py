from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

import boto3

from hr_common.config import SilverRunConfig


def _is_s3(uri: str) -> bool:
    return uri.startswith("s3://")


def _local_path(uri: str) -> Path:
    return Path(uri)


def write_text(cfg: SilverRunConfig, uri: str, content: str) -> None:
    if _is_s3(uri):
        parsed = urlparse(uri)
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        boto3.client("s3", region_name=cfg.aws_region).put_object(
            Bucket=bucket, Key=key, Body=content.encode("utf-8")
        )
        return
    path = _local_path(uri)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(cfg: SilverRunConfig, uri: str, payload: dict) -> None:
    write_text(cfg, uri, json.dumps(payload, indent=2))
