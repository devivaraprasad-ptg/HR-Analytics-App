#!/usr/bin/env bash
# Bulk import Gold CSVs into Neo4j via neo4j-admin (self-hosted EC2).
# Usage: bash phase3/load/bulk_import.sh --scale pilot [--import-dir /path/to/gold_import/scale=pilot]
set -euo pipefail

SCALE="pilot"
IMPORT_DIR=""
NEO4J_HOME="${NEO4J_HOME:-/var/lib/neo4j}"
DB_NAME="${NEO4J_DATABASE:-neo4j}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scale) SCALE="$2"; shift 2 ;;
    --import-dir) IMPORT_DIR="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [[ -z "$IMPORT_DIR" ]]; then
  IMPORT_DIR="${REPO_ROOT}/data/gold_import/scale=${SCALE}"
fi

NODES_DIR="${IMPORT_DIR}/nodes"
RELS_DIR="${IMPORT_DIR}/rels"

if [[ ! -d "$NODES_DIR" ]]; then
  echo "Missing nodes dir: $NODES_DIR — run export first."
  exit 1
fi

echo "Import scale=${SCALE} from ${IMPORT_DIR}"

# Build node file args (label from filename, not Employee.csv)
NODE_ARGS=()
for f in "$NODES_DIR"/*.csv; do
  [[ -f "$f" ]] || continue
  label="$(basename "$f" .csv)"
  NODE_ARGS+=("--nodes=${label}=${f}")
done

REL_ARGS=()
for f in "$RELS_DIR"/*.csv; do
  [[ -f "$f" ]] || continue
  alias="$(basename "$f" .csv)"
  REL_ARGS+=("--relationships=${alias}=${f}")
done

if [[ ${#NODE_ARGS[@]} -eq 0 ]]; then
  echo "No node CSV files found."
  exit 1
fi

echo "Stopping Neo4j before offline import..."
if command -v systemctl &>/dev/null; then
  sudo systemctl stop neo4j || true
fi

sudo -u neo4j "${NEO4J_HOME}/bin/neo4j-admin" database import full \
  "${DB_NAME}" \
  "${NODE_ARGS[@]}" \
  "${REL_ARGS[@]}" \
  --overwrite-destination=true

echo "Import complete. Start Neo4j and apply constraints if not pre-applied:"
echo "  sudo systemctl start neo4j"
echo "  cypher-shell -f ${REPO_ROOT}/phase3/load/constraints.cypher"
