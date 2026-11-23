"""Retrieval metrics + gold-relevance rule shared by run_eval and tests.

Relevance across chunkings: the naive and structure-aware chunkers produce different chunk ids,
so a retrieved chunk counts as relevant to a gold passage when it is from the same circular and
contains >= 30% of the gold passage's word 5-grams. The structure chunk itself scores 1.0; a
naive window covering the same text scores high; neighbouring chunks of the same circular
share almost no 5-grams and score ~0.
"""

from __future__ import annotations

import re
import statistics

SHINGLE = 5
MIN_OVERLAP = 0.3


def shingles(text: str) -> set[tuple[str, ...]]:
    w = re.findall(r"\w+", text.lower())
    return {tuple(w[i : i + SHINGLE]) for i in range(max(1, len(w) - SHINGLE + 1))}


def covers(chunk: dict, gold_doc: str | None, gold_sh: set) -> bool:
    if gold_doc is not None and chunk["doc_id"] != gold_doc:
        return False
    return bool(gold_sh) and len(shingles(chunk["text"]) & gold_sh) / len(gold_sh) >= MIN_OVERLAP


def gold_hits(ranked: list[dict], q: dict) -> list[int | None]:
    """For each gold passage, the 1-based rank of the first retrieved chunk covering it."""
    out: list[int | None] = []
    for cid, text in zip(q["gold_chunk_ids"], q["gold_texts"], strict=True):
        doc = cid.rsplit("-", 1)[0]
        sh = shingles(text)
        out.append(next((i for i, c in enumerate(ranked, 1) if covers(c, doc, sh)), None))
    return out


def recall_at(hits: list[int | None], k: int) -> float:
    """Fraction of gold passages found in the top k (multi-hop questions have 2)."""
    return sum(1 for h in hits if h is not None and h <= k) / len(hits)


def reciprocal_rank(hits: list[int | None]) -> float:
    found = [h for h in hits if h is not None]
    return 1.0 / min(found) if found else 0.0


def pct(xs: list[float], p: float) -> float:
    if not xs:
        return 0.0
    if len(xs) == 1:
        return xs[0]
    return statistics.quantiles(xs, n=100, method="inclusive")[round(p) - 1]
