"""Generate Neo4j constraint DDL from node_mappings.yaml."""

from __future__ import annotations

import argparse
from pathlib import Path

from phase3.mapping import load_node_mappings

OUTPUT_PATH = Path(__file__).resolve().parents[1] / "load" / "constraints.cypher"


def generate_constraints(tier: int | None = None) -> str:
    spec = load_node_mappings()
    lines: list[str] = []
    for node in spec["nodes"]:
        if tier is not None and node["tier"] > tier:
            continue
        label = node["label"]
        key = node["id_field"]
        lines.append(
            f"CREATE CONSTRAINT {key}_{label.lower()} IF NOT EXISTS "
            f"FOR (n:{label}) REQUIRE n.{key} IS UNIQUE;"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Neo4j constraints.cypher")
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    parser.add_argument("--tier", type=int, default=None)
    args = parser.parse_args(argv)

    ddl = generate_constraints(args.tier)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(ddl, encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
