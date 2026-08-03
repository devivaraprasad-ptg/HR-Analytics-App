# Docker — Neo4j + FastAPI + React UI

Run the graph database, Phase 5 API, and executive UI together with Docker Compose.

## Prerequisites

1. Docker Desktop (local) or Docker Engine + Compose on EC2  
2. Gold data volume already imported (one-time):

```powershell
cd hr_project\HR
python -m phase3.jobs.run_export_pilot --tier 1
.\phase3\load\load_local_docker.ps1 -Password "change-me-local"
```

That creates Docker volume `hr_neo4j_pilot_data`. Compose reuses the **volume**.

## Start everything

```powershell
cd hr_project\HR

# If a standalone Neo4j container is running from the load script:
docker rm -f hr-neo4j-pilot

copy docker\.env.example docker\.env
# Edit docker\.env if needed (password must match the load step)

docker compose -f docker/docker-compose.yml --env-file docker/.env up -d --build
```

## URLs

| Service | URL |
|---------|-----|
| **UI** | http://localhost:8080 |
| API health | http://localhost:8001/api/health |
| API docs | http://localhost:8001/docs |
| Neo4j Browser | http://localhost:7474 |

The UI nginx proxies `/api` to the FastAPI container, so the browser only needs port **8080**.

Expect `"neo4j": true` from `/api/health`.

## Bedrock / Ask AI (AWS SSO — no keys in `.env`)

Ask AI needs Amazon Bedrock. Prefer mounting your host SSO cache:

1. Login on the host:
   ```powershell
   aws sso login --profile Gen-AI-Dev-Team-061051234909
   ```
2. In `docker/.env` set (no access keys):
   ```env
   AWS_PROFILE=Gen-AI-Dev-Team-061051234909
   AWS_CONFIG_DIR=C:/Users/YOUR_USERNAME/.aws
   ```
3. Recreate the API so it mounts `.aws`:
   ```powershell
   docker compose -f docker/docker-compose.yml --env-file docker/.env up -d --force-recreate api
   ```

When SSO expires, run `aws sso login` again (no need to edit `.env`). Do **not** set empty `AWS_ACCESS_KEY_ID` in the container — that breaks the credential chain.

## Optional: Vite on the host (dev)

```powershell
cd phase5\web
npm run dev
```

Open http://localhost:5173 — still works alongside Docker API/Neo4j.

## Stop

```powershell
docker compose -f docker/docker-compose.yml --env-file docker/.env down
```

(`down` does not delete the external Neo4j volume.)

## Rebuild

```powershell
docker compose -f docker/docker-compose.yml --env-file docker/.env up -d --build
```
