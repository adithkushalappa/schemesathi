from app.retrieval.base import Filters, ScoredChunk
from app.retrieval.fusion import HybridRetriever, rrf
from app.retrieval.sparse import BM25Retriever


def sc(cid: str, score: float = 1.0, **kw) -> ScoredChunk:
    return ScoredChunk({"chunk_id": cid, **kw}, score)


def test_rrf_math_and_order():
    a = [sc("x"), sc("y"), sc("z")]
    b = [sc("y"), sc("w")]
    out = rrf([a, b], k=60)
    assert [o.chunk_id for o in out] == ["y", "x", "w", "z"]
    assert abs(out[0].score - (1 / 62 + 1 / 61)) < 1e-12
    assert abs(out[1].score - 1 / 61) < 1e-12


def test_rrf_ignores_raw_scores():
    # A huge BM25 score must not dominate: only ranks matter.
    out = rrf([[sc("a", 999.0), sc("b", 998.0)], [sc("b", 0.1), sc("a", 0.05)]])
    assert abs(out[0].score - out[1].score) < 1e-12


def test_filters():
    f = Filters(date_from="2026-01-01", department="cfd")
    assert f.match({"date": "2026-05-01", "department": "CFD"})
    assert not f.match({"date": "2025-12-31", "department": "CFD"})
    assert not f.match({"date": "2026-05-01", "department": "MRD"})
    assert Filters().empty


class Fixed:
    def __init__(self, hits):
        self.hits = hits

    def retrieve(self, query, k, filters=None):
        return self.hits[:k]


def test_hybrid_combines_both():
    h = HybridRetriever(Fixed([sc("d1"), sc("d2")]), Fixed([sc("s1"), sc("d2")]))
    assert h.retrieve("q", 1)[0].chunk_id == "d2"


def test_bm25_roundtrip_and_filter(tmp_path):
    chunks = [
        {
            "chunk_id": "1",
            "title": "Insider trading",
            "section": "",
            "date": "2024-01-01",
            "department": "CFD",
            "text": "disclosure of trading by insiders within two days",
        },
        {
            "chunk_id": "2",
            "title": "Mutual funds",
            "section": "",
            "date": "2026-01-01",
            "department": "IMD",
            "text": "expense ratio of mutual fund schemes",
        },
        {
            "chunk_id": "3",
            "title": "Margins",
            "section": "",
            "date": "2026-01-01",
            "department": "MRD",
            "text": "margin framework for derivatives",
        },
    ]
    BM25Retriever.build(chunks, tmp_path)
    r = BM25Retriever.load(tmp_path)
    assert r.retrieve("insider trading disclosure", 2)[0].chunk_id == "1"
    assert r.retrieve("insider trading disclosure", 2, Filters(department="IMD")) == []


def test_eval_relevance_rule_and_metrics():
    from app.evaluation import gold_hits, recall_at, reciprocal_rank

    gold = "the minimum exposure shall be inr five crore for an individual investor today"
    q = {"gold_chunk_ids": ["d1-s003"], "gold_texts": [gold]}
    ranked = [
        {"doc_id": "d2", "text": gold},  # same text, wrong circular -> not relevant
        {"doc_id": "d1", "text": "unrelated paragraph about margins and settlement cycles"},
        {"doc_id": "d1", "text": "preface words " + gold[:60] + " and more"},  # naive window
    ]
    hits = gold_hits(ranked, q)
    assert hits == [3]
    assert recall_at(hits, 2) == 0 and recall_at(hits, 5) == 1
    assert abs(reciprocal_rank(hits) - 1 / 3) < 1e-9
