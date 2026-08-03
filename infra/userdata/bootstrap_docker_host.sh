#!/bin/bash
# EC2 bootstrap — install Docker, sync app + gold_import from S3, load Neo4j, start compose.
# Placeholders are substituted by CDK at synth/deploy time.
set -euo pipefail
exec > >(tee /var/log/hr-analytics-bootstrap.log | logger -t hr-analytics-bootstrap -s 2>/dev/console) 2>&1

BUCKET="__BUCKET__"
APP_PREFIX="__APP_PREFIX__"
GOLD_PREFIX="__GOLD_PREFIX__"
SECRET_ARN="__SECRET_ARN__"
AWS_REGION="__AWS_REGION__"
GOLD_SCALE="__GOLD_SCALE__"
CORS_ORIGINS="__CORS_ORIGINS__"
BEDROCK_MODEL_ID="__BEDROCK_MODEL_ID__"
API_PORT="__API_PORT__"
APP_ROOT="/opt/hr-analytics"
VOLUME_NAME="hr_neo4j_${GOLD_SCALE}_data"
MARKER="${APP_ROOT}/.neo4j_loaded"
NEO4J_IMAGE="neo4j:5.26-community"

export AWS_DEFAULT_REGION="${AWS_REGION}"
export AWS_REGION="${AWS_REGION}"

echo "==> Installing Docker Engine + Compose plugin (Amazon Linux 2023)"
dnf update -y
dnf install -y docker aws-cli jq git
systemctl enable --now docker
usermod -aG docker ec2-user || true

if ! docker compose version >/dev/null 2>&1; then
  mkdir -p /usr/local/lib/docker/cli-plugins
  curl -fsSL "https://github.com/docker/compose/releases/download/v2.29.7/docker-compose-linux-x86_64" \
    -o /usr/local/lib/docker/cli-plugins/docker-compose
  chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
fi

echo "==> Fetching Neo4j password from Secrets Manager"
NEO4J_PASSWORD="$(aws secretsmanager get-secret-value \
  --secret-id "${SECRET_ARN}" \
  --region "${AWS_REGION}" \
  --query SecretString \
  --output text | jq -r '.password // .')"
if [[ -z "${NEO4J_PASSWORD}" || "${NEO4J_PASSWORD}" == "null" ]]; then
  echo "Failed to resolve Neo4j password from ${SECRET_ARN}"
  exit 1
fi

echo "==> Syncing application sources from s3://${BUCKET}/${APP_PREFIX}"
mkdir -p "${APP_ROOT}"
aws s3 sync "s3://${BUCKET}/${APP_PREFIX}/" "${APP_ROOT}/" --region "${AWS_REGION}" --delete

IMPORT_DIR="${APP_ROOT}/data/gold_import/scale=${GOLD_SCALE}"
mkdir -p "${IMPORT_DIR}"
echo "==> Syncing gold_import from s3://${BUCKET}/${GOLD_PREFIX}/scale=${GOLD_SCALE}"
aws s3 sync "s3://${BUCKET}/${GOLD_PREFIX}/scale=${GOLD_SCALE}/" "${IMPORT_DIR}/" \
  --region "${AWS_REGION}" || true

# Compose expects an external volume named hr_neo4j_{scale}_data
if ! docker volume inspect "${VOLUME_NAME}" >/dev/null 2>&1; then
  docker volume create "${VOLUME_NAME}" >/dev/null
fi

NODES_DIR="${IMPORT_DIR}/nodes"
if [[ -d "${NODES_DIR}" ]] && compgen -G "${NODES_DIR}/*.csv" >/dev/null && [[ ! -f "${MARKER}" ]]; then
  echo "==> Offline Neo4j import into volume ${VOLUME_NAME}"
  docker rm -f "hr-neo4j-${GOLD_SCALE}" 2>/dev/null || true

  NODE_ARGS=()
  for f in "${NODES_DIR}"/*.csv; do
    label="$(basename "${f}" .csv)"
    NODE_ARGS+=("--nodes=${label}=/import/nodes/$(basename "${f}")")
  done
  REL_ARGS=()
  if [[ -d "${IMPORT_DIR}/rels" ]]; then
    for f in "${IMPORT_DIR}/rels"/*.csv; do
      [[ -f "${f}" ]] || continue
      alias="$(basename "${f}" .csv)"
      REL_ARGS+=("--relationships=${alias}=/import/rels/$(basename "${f}")")
    done
  fi

  docker run --rm \
    -v "${IMPORT_DIR}:/import:ro" \
    -v "${VOLUME_NAME}:/data" \
    "${NEO4J_IMAGE}" \
    neo4j-admin database import full neo4j \
      "${NODE_ARGS[@]}" \
      "${REL_ARGS[@]}" \
      --overwrite-destination=true

  # Temporary container to apply constraints, then remove so compose owns Neo4j
  docker run -d --name "hr-neo4j-bootstrap" \
    -e "NEO4J_AUTH=neo4j/${NEO4J_PASSWORD}" \
    -v "${VOLUME_NAME}:/data" \
    "${NEO4J_IMAGE}"

  for i in $(seq 1 60); do
    if docker exec "hr-neo4j-bootstrap" cypher-shell -u neo4j -p "${NEO4J_PASSWORD}" "RETURN 1" >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done

  CONSTRAINTS="${APP_ROOT}/phase3/load/constraints.cypher"
  if [[ -f "${CONSTRAINTS}" ]]; then
    docker exec -i "hr-neo4j-bootstrap" cypher-shell -u neo4j -p "${NEO4J_PASSWORD}" < "${CONSTRAINTS}" || true
  fi
  docker rm -f "hr-neo4j-bootstrap" 2>/dev/null || true
  touch "${MARKER}"
  echo "==> Neo4j volume loaded"
else
  echo "==> Skipping Neo4j import (no CSVs under ${NODES_DIR} or already loaded)"
fi

PUBLIC_IP="$(curl -fsS --connect-timeout 2 http://169.254.169.254/latest/meta-data/public-ipv4 || true)"
if [[ -n "${PUBLIC_IP}" ]]; then
  CORS_ORIGINS="${CORS_ORIGINS},http://${PUBLIC_IP}:${API_PORT}"
fi

cat > "${APP_ROOT}/docker/.env" <<EOF
NEO4J_PASSWORD=${NEO4J_PASSWORD}
NEO4J_HTTP_PORT=7474
NEO4J_BOLT_PORT=7687
NEO4J_VOLUME_NAME=${VOLUME_NAME}
PHASE5_API_PORT=${API_PORT}
CORS_ORIGINS=${CORS_ORIGINS}
AWS_REGION=${AWS_REGION}
AWS_DEFAULT_REGION=${AWS_REGION}
BEDROCK_MODEL_ID=${BEDROCK_MODEL_ID}
EOF
chmod 600 "${APP_ROOT}/docker/.env"

echo "==> Building and starting Docker Compose (Neo4j + FastAPI)"
cd "${APP_ROOT}"
docker rm -f hr-neo4j-pilot hr-analytics-api 2>/dev/null || true
docker compose -f docker/docker-compose.yml --env-file docker/.env up -d --build

echo "==> Bootstrap complete. API health: http://127.0.0.1:${API_PORT}/api/health"
