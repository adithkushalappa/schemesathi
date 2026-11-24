from __future__ import annotations

from pydantic import BaseModel, Field


class Citation(BaseModel):
    n: int  # the [n] used in the answer text
    chunk_id: str
    title: str
    circular_no: str
    date: str
    section: str
    pages: list[int]
    url: str
    snippet: str
    doc_id: str = ""
    scheme: str = ""  # the scheme (schemes corpus) or SEBI department


class AnswerResponse(BaseModel):
    answer: str
    found: bool
    citations: list[Citation] = Field(default_factory=list)
    invalid_citations: list[int] = Field(default_factory=list)
    retrieval_mode: str
    reranked: bool
    top_score: float | None = None
    latency_ms: dict[str, float] = Field(default_factory=dict)
    tokens_used: dict[str, int] = Field(default_factory=dict)
    cost_usd: float = 0.0
    retrieved_chunk_ids: list[str] = Field(default_factory=list)  # for eval / debugging
