"""FastAPI entrypoint for Phase 5 executive UI."""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from phase5.api.ask.service import suggested_questions
from phase5.api.metrics.service import load_catalog, neo4j_reachable, tier2_available
from phase5.api.reviews.service import reviews_search_available
from phase5.api.routes_ask import router as ask_router
from phase5.api.routes_metrics import router as metrics_router
from phase5.api.routes_reviews import router as reviews_router

_DEFAULT_CORS = "http://localhost:5173,http://127.0.0.1:5173"


def _cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", _DEFAULT_CORS)
    origins = [part.strip() for part in raw.split(",") if part.strip()]
    return origins or _DEFAULT_CORS.split(",")


app = FastAPI(title="HR Analytics Executive API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(metrics_router)
app.include_router(ask_router)
app.include_router(reviews_router)


@app.get("/api/health")
def health():
    neo4j_ok = False
    try:
        neo4j_ok = neo4j_reachable()
    except Exception:  # noqa: BLE001
        neo4j_ok = False
    return {
        "status": "ok" if neo4j_ok else "degraded",
        "neo4j": neo4j_ok,
        "bedrock_configured": bool(os.environ.get("AWS_REGION") or os.environ.get("BEDROCK_MODEL_ID")),
        "tier2_available": tier2_available() if neo4j_ok else False,
        "reviews_search_available": reviews_search_available() if neo4j_ok else False,
    }


@app.get("/api/catalog")
def catalog():
    data = load_catalog()
    return {
        "overview_kpis": data.get("overview_kpis", []),
        "suggested_questions": suggested_questions(),
        "tier2_questions": data.get("tier2_questions", []),
        "rules": data.get("rules", {}),
        "tabs": data.get("tabs", {}),
        "tier2_available": tier2_available() if neo4j_reachable() else False,
        "reviews_search_available": reviews_search_available(),
    }
