from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import settings


class FilterIn(BaseModel):
    date_from: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_to: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    department: str | None = Field(None, max_length=10, pattern=r"^[A-Za-z]+$")


class AskRequest(BaseModel):
    question: str = Field(min_length=3)
    corpus: Literal["sebi", "schemes"] = "sebi"
    mode: Literal["dense", "bm25", "hybrid"] = "hybrid"
    rerank: bool = True
    filters: FilterIn | None = None

    @field_validator("question")
    @classmethod
    def _limit(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) > settings.max_question_chars:
            raise ValueError(f"question longer than {settings.max_question_chars} characters")
        return v
