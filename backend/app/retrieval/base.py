"""Shared types for every retriever: retrieve(query, k, filters) -> list[ScoredChunk]."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class Filters:
    date_from: str | None = None  # ISO yyyy-mm-dd, inclusive
    date_to: str | None = None
    department: str | None = None

    def match(self, chunk: dict) -> bool:
        d = chunk.get("date") or ""
        if self.date_from and (not d or d < self.date_from):
            return False
        if self.date_to and (not d or d > self.date_to):
            return False
        return not (self.department and chunk.get("department") != self.department.upper())

    @property
    def empty(self) -> bool:
        return not (self.date_from or self.date_to or self.department)


@dataclass
class ScoredChunk:
    chunk: dict
    score: float

    @property
    def chunk_id(self) -> str:
        return self.chunk["chunk_id"]


class Retriever(Protocol):
    def retrieve(self, query: str, k: int, filters: Filters | None = None) -> list[ScoredChunk]: ...


def load_chunks(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def embed_text(chunk: dict) -> str:
    """Text both retrievers index. Prefixing title + section ("contextual chunk header") lets a
    chunk that says only "the timeline shall be 2 days" match a query naming the regulation."""
    return f"{chunk['title']}\n{chunk['section']}\n{chunk['text']}"
