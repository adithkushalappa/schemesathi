from app.generation.citations import check_citations
from app.generation.llm import CachedLLM, FakeLLM, LLMResult
from app.generation.prompts import NOT_FOUND, build_prompt
from app.generation.rag import RAG, RAGConfig
from app.retrieval.base import ScoredChunk


def chunk(i: int) -> dict:
    return {
        "chunk_id": f"c{i}",
        "title": f"T{i}",
        "circular_no": "X",
        "date": "2026-01-01",
        "section": "3. S",
        "pages": [1],
        "source_url": f"u{i}",
        "text": f"text {i}",
    }


def test_citation_check_strips_invalid_and_splits_groups():
    r = check_citations("A [1]. B [2, 7]. C [9]. D [1][3].", 3)
    assert r.answer == "A [1]. B [2]. C. D [1][3]."
    assert r.used == [1, 2, 3]
    assert r.invalid == [7, 9]


def test_prompt_numbers_chunks():
    p = build_prompt("q?", [chunk(1), chunk(2)])
    assert "[1] T1" in p and "[2] T2" in p and p.endswith("Question: q?")


class FixedRetriever:
    def __init__(self, hits):
        self.hits = hits

    def retrieve(self, q, k, filters=None):
        return self.hits[:k]


class FixedReranker:
    def __init__(self, score):
        self.score = score

    def rerank(self, q, cands, k):
        return [ScoredChunk(c.chunk, self.score) for c in cands[:k]]


def rag(llm, score=0.9, hits=None):
    hits = [ScoredChunk(chunk(i), 1.0) for i in range(1, 4)] if hits is None else hits
    return RAG(
        llm,
        lambda m: FixedRetriever(hits),
        lambda: FixedReranker(score),
        RAGConfig(k=3, relevance_threshold=0.5, price_in_per_m=1e6, price_out_per_m=0),
    )


def test_answer_maps_citations_and_reports_stages():
    llm = FakeLLM("Limit is 5 crore [2]. Also [5].")
    r = rag(llm).answer("q")
    assert r.found and r.answer == "Limit is 5 crore [2]. Also."
    assert [c.chunk_id for c in r.citations] == ["c2"] and r.citations[0].n == 2
    assert r.invalid_citations == [5]
    assert {"retrieval", "rerank", "generation", "total"} <= r.latency_ms.keys()
    assert r.cost_usd == r.tokens_used["input"]  # price 1e6/M => $1 per input token


def test_relevance_gate_skips_llm():
    llm = FakeLLM()
    r = rag(llm, score=0.2).answer("q")
    assert not r.found and r.answer == NOT_FOUND and llm.calls == 0


def test_gate_not_applied_without_rerank_but_empty_hits_refuse():
    llm = FakeLLM()
    assert rag(llm, score=0.0).answer("q", rerank=False).found
    assert not rag(llm, hits=[]).answer("q", rerank=False).found


def test_model_refusal_has_no_citations():
    r = rag(FakeLLM(NOT_FOUND)).answer("q")
    assert not r.found and r.citations == []


def test_stream_yields_deltas_then_response():
    evs = list(rag(FakeLLM("A [1].")).stream("q"))
    assert "".join(e for e in evs if isinstance(e, str)).strip() == "A [1]."
    assert evs[-1].citations[0].chunk_id == "c1"


def test_cached_llm(tmp_path):
    inner = FakeLLM("x")
    c = CachedLLM(inner, tmp_path)
    assert c.generate("s", "p") == c.generate("s", "p") == LLMResult("x", 1, 1)
    assert inner.calls == 1


def test_fallback_llm_switches_on_error_and_not_mid_stream():
    from app.generation.llm import FallbackLLM

    class Boom(FakeLLM):
        def generate(self, system, prompt):
            raise RuntimeError("429")

    class MidStreamBoom(FakeLLM):
        def stream(self, system, prompt):
            yield "partial "
            raise RuntimeError("drop")

    backup = FakeLLM("Backup [1].")
    assert FallbackLLM(Boom(), backup).generate("s", "p").text == "Backup [1]."
    assert "".join(e for e in FallbackLLM(Boom(), backup).stream("s", "p") if isinstance(e, str))
    try:
        list(FallbackLLM(MidStreamBoom(), backup).stream("s", "p"))
        raise AssertionError("should re-raise after first token")
    except RuntimeError:
        pass


def test_fullwidth_citations_are_normalised():
    c = check_citations("Cover is Rs 5 lakh【1】 and more【5†5.1】.", n_sources=5)
    assert c.answer == "Cover is Rs 5 lakh[1] and more[5]." and c.used == [1, 5]
