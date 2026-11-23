"""Cross-encoder reranking stage.

Bi-encoders (dense) embed query and passage separately, so they are fast but coarse. A
cross-encoder reads query and passage together and scores relevance directly - much more
accurate but O(candidates) model calls, so we only run it on the top-N fused candidates.
"""

from __future__ import annotations

from sentence_transformers import CrossEncoder

from app.retrieval.base import Filters, Retriever, ScoredChunk


class RerankingRetriever:
    def __init__(self, base: Retriever, model: CrossEncoder, candidates: int = 30) -> None:
        self.base = base
        self.model = model
        self.candidates = candidates

    def rerank(self, query: str, cands: list[ScoredChunk], k: int) -> list[ScoredChunk]:
        if not cands:
            return []
        # bge-reranker has one output logit; sentence-transformers applies a sigmoid, so
        # scores are in [0, 1] and comparable across queries (used by the relevance gate).
        scores = self.model.predict([(query, c.chunk["text"]) for c in cands], batch_size=16)
        ranked = sorted(zip(cands, scores, strict=True), key=lambda x: -float(x[1]))
        return [ScoredChunk(c.chunk, float(s)) for c, s in ranked[:k]]

    def retrieve(self, query: str, k: int, filters: Filters | None = None) -> list[ScoredChunk]:
        return self.rerank(query, self.base.retrieve(query, max(k, self.candidates), filters), k)
