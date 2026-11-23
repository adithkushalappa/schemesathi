"""Hybrid retrieval with Reciprocal Rank Fusion.

RRF score(d) = sum over rankings r of 1 / (k + rank_r(d)), rank starting at 1.
Why RRF: BM25 scores (unbounded) and cosine similarities (~0.3-0.9) live on different scales;
RRF uses only ranks, so no score normalisation or weight tuning is needed. k=60 (from the
original Cormack et al. 2009 paper) damps the gap between rank 1 and rank 2 so one retriever's
top hit cannot dominate.
"""

from __future__ import annotations

from app.retrieval.base import Filters, Retriever, ScoredChunk


def rrf(rankings: list[list[ScoredChunk]], k: int = 60) -> list[ScoredChunk]:
    scores: dict[str, float] = {}
    chunks: dict[str, dict] = {}
    for ranking in rankings:
        for rank, sc in enumerate(ranking, start=1):
            scores[sc.chunk_id] = scores.get(sc.chunk_id, 0.0) + 1.0 / (k + rank)
            chunks[sc.chunk_id] = sc.chunk
    order = sorted(scores, key=lambda cid: (-scores[cid], cid))  # tie-break: deterministic
    return [ScoredChunk(chunks[cid], scores[cid]) for cid in order]


class HybridRetriever:
    def __init__(
        self, dense: Retriever, sparse: Retriever, k_rrf: int = 60, candidates: int = 50
    ) -> None:
        self.dense = dense
        self.sparse = sparse
        self.k_rrf = k_rrf
        self.candidates = candidates  # depth pulled from each retriever before fusing

    def retrieve(self, query: str, k: int, filters: Filters | None = None) -> list[ScoredChunk]:
        n = max(k, self.candidates)
        fused = rrf(
            [self.dense.retrieve(query, n, filters), self.sparse.retrieve(query, n, filters)],
            self.k_rrf,
        )
        return fused[:k]
