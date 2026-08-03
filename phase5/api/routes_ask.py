"""Ask AI HTTP routes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from fastapi import APIRouter

from phase5.api.ask import service as ask_service

router = APIRouter(prefix="/api", tags=["ask"])


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] | None = None


@router.post("/ask")
def ask(body: AskRequest):
    history = [turn.model_dump() for turn in (body.history or [])]
    return ask_service.ask_question(body.question.strip(), history=history)
