"""Retrieve -> (rerank) -> relevance gate -> generate -> citation check."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from app.generation.citations import check_citations
from app.generation.llm import LLM, LLMResult
from app.generation.prompts import NOT_FOUND, SYSTEM, build_prompt
from app.generation.schemas import AnswerResponse, Citation
from app.retrieval.base import Filters, Retriever, ScoredChunk


class Reranker:  # structural type: anything with .rerank (RerankingRetriever)
    def rerank(self, query: str, cands: list[ScoredChunk], k: int) -> list[ScoredChunk]: ...


@dataclass
class RAGConfig:
    k: int = 5
    rerank_candidates: int = 30
    relevance_threshold: float = 0.1
    price_in_per_m: float = 0.0
    price_out_per_m: float = 0.0
    system: str = SYSTEM
    not_found: str = NOT_FOUND


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


class RAG:
    def __init__(
        self,
        llm: LLM,
        base_retriever: Callable[[str], Retriever],
        reranker: Callable[[], Reranker] | None,
        cfg: RAGConfig,
    ) -> None:
        self.llm = llm
        self.base_retriever = base_retriever  # mode -> retriever (no rerank)
        self.reranker = reranker  # lazy: the cross-encoder loads only when first used
        self.cfg = cfg

    # ---------- retrieval with per-stage timing ----------

    def retrieve(
        self, question: str, mode: str, rerank: bool, filters: Filters | None
    ) -> tuple[list[ScoredChunk], dict[str, float]]:
        rerank = rerank and self.reranker is not None
        lat: dict[str, float] = {}
        t = time.perf_counter()
        depth = max(self.cfg.k, self.cfg.rerank_candidates) if rerank else self.cfg.k
        hits = self.base_retriever(mode).retrieve(question, depth, filters)
        lat["retrieval"] = _ms(t)
        if rerank:
            t = time.perf_counter()
            hits = self.reranker().rerank(question, hits, self.cfg.k)  # type: ignore[misc]
            lat["rerank"] = _ms(t)
        return hits, lat

    def gate(self, hits: list[ScoredChunk], reranked: bool) -> bool:
        """True = enough evidence to call the LLM. Only reranker scores are calibrated
        (sigmoid, 0-1, comparable across queries), so the threshold applies only then."""
        if not hits:
            return False
        return not reranked or hits[0].score >= self.cfg.relevance_threshold

    # ---------- answer ----------

    def _response(
        self,
        hits: list[ScoredChunk],
        mode: str,
        reranked: bool,
        lat: dict[str, float],
        llm_result: LLMResult | None,
    ) -> AnswerResponse:
        base = dict(
            retrieval_mode=mode,
            reranked=reranked,
            top_score=hits[0].score if hits else None,
            latency_ms=lat,
            retrieved_chunk_ids=[h.chunk_id for h in hits],
        )
        if llm_result is None or llm_result.text.strip().startswith(self.cfg.not_found):
            tokens = {}
            if llm_result:
                tokens = {"input": llm_result.input_tokens, "output": llm_result.output_tokens}
            return AnswerResponse(
                answer=self.cfg.not_found,
                found=False,
                tokens_used=tokens,
                cost_usd=self._cost(llm_result),
                **base,
            )
        chk = check_citations(llm_result.text, len(hits))
        cites = [_citation(n, hits[n - 1].chunk) for n in chk.used]
        return AnswerResponse(
            answer=chk.answer,
            found=True,
            citations=cites,
            invalid_citations=chk.invalid,
            tokens_used={"input": llm_result.input_tokens, "output": llm_result.output_tokens},
            cost_usd=self._cost(llm_result),
            **base,
        )

    def _cost(self, r: LLMResult | None) -> float:
        if r is None:
            return 0.0
        return round(
            (r.input_tokens * self.cfg.price_in_per_m + r.output_tokens * self.cfg.price_out_per_m)
            / 1e6,
            6,
        )

    def answer(
        self,
        question: str,
        mode: str = "hybrid",
        rerank: bool = True,
        filters: Filters | None = None,
    ) -> AnswerResponse:
        t_all = time.perf_counter()
        hits, lat = self.retrieve(question, mode, rerank, filters)
        reranked = "rerank" in lat
        result = None
        if self.gate(hits, reranked):
            t = time.perf_counter()
            result = self.llm.generate(
                self.cfg.system, build_prompt(question, [h.chunk for h in hits])
            )
            lat["generation"] = _ms(t)
        lat["total"] = _ms(t_all)
        return self._response(hits, mode, reranked, lat, result)

    def stream(
        self,
        question: str,
        mode: str = "hybrid",
        rerank: bool = True,
        filters: Filters | None = None,
    ) -> Iterator[str | AnswerResponse]:
        """Yields answer text deltas, then the final AnswerResponse (with checked citations)."""
        t_all = time.perf_counter()
        hits, lat = self.retrieve(question, mode, rerank, filters)
        reranked = "rerank" in lat
        result = None
        if self.gate(hits, reranked):
            t = time.perf_counter()
            for ev in self.llm.stream(
                self.cfg.system, build_prompt(question, [h.chunk for h in hits])
            ):
                if isinstance(ev, LLMResult):
                    result = ev
                else:
                    yield ev
            lat["generation"] = _ms(t)
        else:
            yield self.cfg.not_found
        lat["total"] = _ms(t_all)
        yield self._response(hits, mode, reranked, lat, result)


def _citation(n: int, c: dict) -> Citation:
    return Citation(
        n=n,
        chunk_id=c["chunk_id"],
        title=c["title"],
        circular_no=c["circular_no"],
        date=c["date"],
        section=c["section"],
        pages=c["pages"],
        url=c["source_url"],
        snippet=c["text"][:400],
        doc_id=c.get("doc_id", ""),
        scheme=c.get("department", ""),
    )
