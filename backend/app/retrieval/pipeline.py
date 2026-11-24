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
Corpus = Literal["sebi", "schemes"]


@cache
def embedder() -> SentenceTransformer:
    return SentenceTransformer(settings.embed_model, device="cpu")


@cache
def cross_encoder() -> CrossEncoder:
    return CrossEncoder(settings.rerank_model, device="cpu", max_length=512)


@cache
def _qdrant(corpus: Corpus = "sebi"):
    # embedded mode: one on-disk store per corpus (each is locked by its process)
    return qdrant_client(
        settings.qdrant_url,
        settings.qdrant_api_key,
        str(settings.corpus_dir(corpus) / "qdrant"),
    )


def collection(variant: Variant, corpus: Corpus = "sebi") -> str:
    return f"{corpus}_{variant}"


def bm25_dir(variant: Variant, corpus: Corpus = "sebi"):
    return settings.corpus_dir(corpus) / f"bm25_{variant}"


@cache
def dense(variant: Variant = "structure", corpus: Corpus = "sebi") -> DenseRetriever:
    return DenseRetriever(_qdrant(corpus), collection(variant, corpus), embedder())


@cache
def bm25(variant: Variant = "structure", corpus: Corpus = "sebi") -> BM25Retriever:
    return BM25Retriever.load(bm25_dir(variant, corpus))


def get_retriever(
    mode: Mode, rerank: bool, variant: Variant = "structure", corpus: Corpus = "sebi"
) -> Retriever:
    base: Retriever
    if mode == "dense":
        base = dense(variant, corpus)
    elif mode == "bm25":
        base = bm25(variant, corpus)
    else:
        base = HybridRetriever(
            dense(variant, corpus),
            bm25(variant, corpus),
            settings.rrf_k,
            settings.fusion_candidates,
        )
    if rerank and settings.rerank_enabled:
        return RerankingRetriever(base, cross_encoder(), settings.rerank_candidates)
    return base


def build_rag(
    llm=None, variant: Variant = "structure", disk_cache: bool = False, corpus: Corpus = "sebi"
):
    """Wire the RAG pipeline from settings. Pass `llm` to override (tests).
    disk_cache=True memoises LLM calls on disk (eval reproducibility); the API instead
    caches whole answers in memory, and Cloud Run's disk is ephemeral anyway."""
    from app.generation.llm import CachedLLM, FallbackLLM, GeminiLLM, GroqLLM, OpenRouterLLM
    from app.generation.prompts import PROMPTS
    from app.generation.rag import RAG, RAGConfig

    if llm is None:
        # chain: Gemini -> Gemma (same key, separate free quota) -> OpenRouter (if set).
        # Each step fails over fast instead of backing off on a 429.
        backup = GeminiLLM(settings.gemini_api_key, settings.gemini_fallback_model, retries=2)
        if settings.openrouter_api_key:
            backup = FallbackLLM(
                backup, OpenRouterLLM(settings.openrouter_api_key, settings.openrouter_model)
            )
        llm = FallbackLLM(
            GeminiLLM(settings.gemini_api_key, settings.gemini_model, retries=1), backup
        )
        if settings.groq_api_key:  # Groq -> Gemini -> Gemma -> OpenRouter
            llm = FallbackLLM(GroqLLM(settings.groq_api_key, settings.groq_model), llm)
        if disk_cache:
            llm = CachedLLM(llm, settings.llm_cache_dir)
    cfg = RAGConfig(
        k=settings.top_k,
        rerank_candidates=settings.rerank_candidates,
        relevance_threshold=settings.relevance_threshold,
        price_in_per_m=settings.price_in_per_m,
        price_out_per_m=settings.price_out_per_m,
        system=PROMPTS[corpus][0],
        not_found=PROMPTS[corpus][1],
    )
    reranker = None
    if settings.rerank_enabled:

        def reranker():
            return RerankingRetriever(None, cross_encoder())  # type: ignore[arg-type]

    return RAG(llm, lambda mode: get_retriever(mode, False, variant, corpus), reranker, cfg)
