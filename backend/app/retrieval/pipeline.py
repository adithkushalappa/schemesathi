"""Build a retriever for a given mode. Models load once and are shared across modes."""

from __future__ import annotations

from functools import cache
from typing import Literal

from sentence_transformers import CrossEncoder, SentenceTransformer

from app.config import settings
from app.retrieval.base import Retriever
from app.retrieval.dense import DenseRetriever, qdrant_client
from app.retrieval.fusion import HybridRetriever
from app.retrieval.reranker import RerankingRetriever
from app.retrieval.sparse import BM25Retriever

Mode = Literal["dense", "bm25", "hybrid"]
Variant = Literal["structure", "naive"]


@cache
def embedder() -> SentenceTransformer:
    return SentenceTransformer(settings.embed_model, device="cpu")


@cache
def cross_encoder() -> CrossEncoder:
    return CrossEncoder(settings.rerank_model, device="cpu", max_length=512)


@cache
def _qdrant():
    return qdrant_client(
        settings.qdrant_url, settings.qdrant_api_key, str(settings.data_dir / "qdrant")
    )


def collection(variant: Variant) -> str:
    return f"sebi_{variant}"


def bm25_dir(variant: Variant):
    return settings.data_dir / f"bm25_{variant}"


@cache
def dense(variant: Variant = "structure") -> DenseRetriever:
    return DenseRetriever(_qdrant(), collection(variant), embedder())


@cache
def bm25(variant: Variant = "structure") -> BM25Retriever:
    return BM25Retriever.load(bm25_dir(variant))


def get_retriever(mode: Mode, rerank: bool, variant: Variant = "structure") -> Retriever:
    base: Retriever
    if mode == "dense":
        base = dense(variant)
    elif mode == "bm25":
        base = bm25(variant)
    else:
        base = HybridRetriever(
            dense(variant), bm25(variant), settings.rrf_k, settings.fusion_candidates
        )
    if rerank and settings.rerank_enabled:
        return RerankingRetriever(base, cross_encoder(), settings.rerank_candidates)
    return base


def build_rag(llm=None, variant: Variant = "structure", disk_cache: bool = False):
    """Wire the RAG pipeline from settings. Pass `llm` to override (tests).
    disk_cache=True memoises LLM calls on disk (eval reproducibility); the API instead
    caches whole answers in memory, and Cloud Run's disk is ephemeral anyway."""
    from app.generation.llm import CachedLLM, FallbackLLM, GeminiLLM, OpenRouterLLM
    from app.generation.rag import RAG, RAGConfig

    if llm is None:
        if settings.openrouter_api_key:  # fail over fast instead of backing off on 429
            llm = FallbackLLM(
                GeminiLLM(settings.gemini_api_key, settings.gemini_model, retries=1),
                OpenRouterLLM(settings.openrouter_api_key, settings.openrouter_model),
            )
        else:
            llm = GeminiLLM(settings.gemini_api_key, settings.gemini_model)
        if disk_cache:
            llm = CachedLLM(llm, settings.llm_cache_dir)
    cfg = RAGConfig(
        k=settings.top_k,
        rerank_candidates=settings.rerank_candidates,
        relevance_threshold=settings.relevance_threshold,
        price_in_per_m=settings.price_in_per_m,
        price_out_per_m=settings.price_out_per_m,
    )
    reranker = None
    if settings.rerank_enabled:

        def reranker():
            return RerankingRetriever(None, cross_encoder())  # type: ignore[arg-type]

    return RAG(llm, lambda mode: get_retriever(mode, False, variant), reranker, cfg)
