"""Reviews vector search HTTP routes."""

from __future__ import annotations

from pydantic import BaseModel, Field

from fastapi import APIRouter

from phase5.api.reviews import service as reviews_service

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=25)


@router.get("/status")
def status():
    return {"available": reviews_service.reviews_search_available()}


@router.post("/search")
def search(body: SearchRequest):
    return reviews_service.search_reviews(body.query.strip(), top_k=body.top_k)
