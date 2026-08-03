#!/usr/bin/env bash
# Local Neo4j pilot load via Docker (no AWS). Requires Docker.
# Usage: bash phase3/load/load_local_docker.sh [--scale pilot] [--password secret]
set -euo pipefail

SCALE="pilot"
NEO4J_PASSWORD="${NEO4J_PASSWORD:-hr-poc-local}"
CONTAINER_NAME="hr-neo4j-${SCALE}"
NEO4J_IMAGE="${NEO4J_IMAGE:-neo4j:5.26-community}"
VOLUME_NAME="hr_neo4j_${SCALE}_data"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scale) SCALE="$2"; CONTAINER_NAME="hr-neo4j-${SCALE}"; VOLUME_NAME="hr_neo4j_${SCALE}_data"; shift 2 ;;
    --password) NEO4J_PASSWORD="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
IMPORT_DIR="${REPO_ROOT}/data/gold_import/scale=${SCALE}"
NODES_DIR="${IMPORT_DIR}/nodes"
RELS_DIR="${IMPORT_DIR}/rels"
CONSTRAINTS="${REPO_ROOT}/phase3/load/constraints.cypher"

if [[ ! -d "$NODES_DIR" ]]; then
  echo "Missing ${NODES_DIR}. Run: python -m phase3.jobs.run_export_pilot --tier 1"
  exit 1
fi

label_from_file() {
  basename "$1" .csv
}

echo "==> Stopping/removing existing container ${CONTAINER_NAME} (if any)"
docker rm -f "${CONTAINER_NAME}" 2>/dev/null || true

NODE_ARGS=()
for f in "$NODES_DIR"/*.csv; do
  [[ -f "$f" ]] || continue
  NODE_ARGS+=("--nodes=$(label_from_file "$f")=/import/nodes/$(basename "$f")")
done

REL_ARGS=()
for f in "$RELS_DIR"/*.csv; do
  [[ -f "$f" ]] || continue
  REL_ARGS+=("--relationships=$(label_from_file "$f")=/import/rels/$(basename "$f")")
done

if [[ ${#NODE_ARGS[@]} -eq 0 ]]; then
  echo "No node CSV files in ${NODES_DIR}"
  exit 1
fi

echo "==> Offline import into Docker volume ${VOLUME_NAME}"
docker volume rm "${VOLUME_NAME}" 2>/dev/null || true
docker volume create "${VOLUME_NAME}" >/dev/null

docker run --rm \
  -v "${IMPORT_DIR}:/import:ro" \
  -v "${VOLUME_NAME}:/data" \
  "${NEO4J_IMAGE}" \
  neo4j-admin database import full neo4j \
    "${NODE_ARGS[@]}" \
    "${REL_ARGS[@]}" \
    --overwrite-destination=true

echo "==> Starting Neo4j on bolt://localhost:7687 (browser http://localhost:7474)"
docker run -d \
  --name "${CONTAINER_NAME}" \
  -p 7474:7474 -p 7687:7687 \
  -e "NEO4J_AUTH=neo4j/${NEO4J_PASSWORD}" \
  -v "${VOLUME_NAME}:/data" \
  "${NEO4J_IMAGE}"

echo "==> Waiting for Neo4j to accept connections..."
for i in $(seq 1 60); do
  if docker exec "${CONTAINER_NAME}" cypher-shell -u neo4j -p "${NEO4J_PASSWORD}" "RETURN 1" >/dev/null 2>&1; then
    echo "Neo4j ready after ${i} attempts"
    break
  fi
  sleep 2
  if [[ "$i" -eq 60 ]]; then
    echo "Neo4j did not become ready in time"
    docker logs "${CONTAINER_NAME}" | tail -30
    exit 1
  fi
done

echo "==> Applying constraints"
docker exec -i "${CONTAINER_NAME}" cypher-shell -u neo4j -p "${NEO4J_PASSWORD}" < "${CONSTRAINTS}"

echo ""
echo "Done. Point Phase 5 at this instance:"
echo "  cp phase5/.env.example phase5/.env"
echo "  # set NEO4J_PASSWORD=${NEO4J_PASSWORD} in phase5/.env"
echo "  export NEO4J_URI=bolt://localhost:7687"
echo "  export NEO4J_USER=neo4j"
echo "  export NEO4J_PASSWORD=${NEO4J_PASSWORD}"
echo "  python -m phase5.start_api"
echo "  python -m phase3.validate_gold --config phase2/config/pilot.yaml --tier 1"
