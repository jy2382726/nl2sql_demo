from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class SessionRow(BaseModel):
    id: int
    title: str
    created_at: str


class MessageCreate(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str = Field(min_length=1)


class MessageRow(BaseModel):
    id: int
    session_id: int
    role: Literal["user", "assistant", "system"]
    content: str
    created_at: str


class SummaryRow(BaseModel):
    session_id: int
    summary: Optional[str]
    updated_at: Optional[str]


class ChatRequest(BaseModel):
    session_id: Optional[int] = None
    question: str = Field(min_length=1)


class ChatAnswer(BaseModel):
    session_id: int
    answer: str
    chart_spec: dict
    rows: list[dict]
