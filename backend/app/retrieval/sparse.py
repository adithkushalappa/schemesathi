"""BM25 over the same chunks, persisted to disk with bm25s."""

from __future__ import annotations

import json
from pathlib import Path

import bm25s
import numpy as np

from app.retrieval.base import Filters, ScoredChunk, embed_text


def _tok(texts: list[str]) -> list[list[str]]:
    # Lowercase + English stopwords. No stemming: legal terms ("listed" vs "listing")
    # matter, and the dense retriever already covers paraphrases.
    return bm25s.tokenize(texts, stopwords="en", return_ids=False, show_progress=False)


class BM25Retriever:
    def __init__(self, index: bm25s.BM25, chunks: list[dict]) -> None:
        self.index = index
        self.chunks = chunks

    @classmethod
    def build(cls, chunks: list[dict], out_dir: Path) -> BM25Retriever:
        index = bm25s.BM25()  # defaults: k1=1.5, b=0.75 (Lucene variant)
        index.index(_tok([embed_text(c) for c in chunks]), show_progress=False)
        out_dir.mkdir(parents=True, exist_ok=True)
        index.save(str(out_dir))
        (out_dir / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False), "utf-8")
        return cls(index, chunks)

    @classmethod
    def load(cls, out_dir: Path) -> BM25Retriever:
        chunks = json.loads((out_dir / "chunks.json").read_text("utf-8"))
        return cls(bm25s.BM25.load(str(out_dir)), chunks)

    def retrieve(self, query: str, k: int, filters: Filters | None = None) -> list[ScoredChunk]:
        # Score every chunk, then filter: exact and simple at this corpus size (<100k chunks).
        scores = self.index.get_scores(_tok([query])[0])
        if filters and not filters.empty:
            mask = np.array([filters.match(c) for c in self.chunks])
            scores = np.where(mask, scores, -np.inf)
        top = np.argsort(-scores)[:k]
        return [ScoredChunk(self.chunks[i], float(scores[i])) for i in top if scores[i] > 0]
