from __future__ import annotations

import argparse
import os
from pathlib import Path

import boto3

from phase1.generator.config_loader import GeneratorConfig, load_config


def upload_bronze(cfg: GeneratorConfig, local_root: Path, overwrite: bool = False) -> None:
    bucket = os.environ.get("BRONZE_BUCKET", cfg.bronze_bucket)
    region = os.environ.get("AWS_REGION", cfg.aws_region)
    prefix = f"bronze/scale={cfg.scale}"

    session = boto3.Session(region_name=region)
    s3 = session.client("s3")

    for path in local_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(local_root).as_posix()
        key = f"{prefix}/{rel}"
        if not overwrite:
            try:
                s3.head_object(Bucket=bucket, Key=key)
                continue
            except s3.exceptions.ClientError:
                pass
        print(f"Uploading s3://{bucket}/{key}")
        s3.upload_file(str(path), bucket, key)

    print(f"Upload complete: s3://{bucket}/{prefix}/")


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload Bronze data to S3")
    parser.add_argument("--config", required=True)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    cfg = load_config(args.config)
    local_root = Path(cfg.output_dir) / f"scale={cfg.scale}"
    upload_bronze(cfg, local_root, overwrite=args.overwrite)


if __name__ == "__main__":
    main()
