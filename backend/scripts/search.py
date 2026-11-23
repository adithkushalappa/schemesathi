"""python backend/scripts/search.py "query" --mode hybrid --rerank [-k 5] [--department CFD]"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.retrieval.base import Filters  # noqa: E402
from app.retrieval.pipeline import get_retriever  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("query")
    p.add_argument("--mode", choices=["dense", "bm25", "hybrid"], default="hybrid")
    p.add_argument("--rerank", action="store_true")
    p.add_argument("--variant", choices=["structure", "naive"], default="structure")
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--department")
    p.add_argument("--date-from")
    p.add_argument("--date-to")
    a = p.parse_args()

    r = get_retriever(a.mode, a.rerank, a.variant)
    t = time.perf_counter()
    hits = r.retrieve(a.query, a.k, Filters(a.date_from, a.date_to, a.department))
    print(f"{len(hits)} hits in {(time.perf_counter() - t) * 1000:.0f} ms\n")
    for i, h in enumerate(hits, 1):
        c = h.chunk
        print(f"[{i}] {h.score:.4f}  {c['chunk_id']}  {c['date']}  {c['department']}")
        print(f"    {c['title'][:90]}")
        print(f"    § {c['section'][:90]}  pages {c['pages']}")
        print(f"    {c['text'][:200]}...\n")


if __name__ == "__main__":
    main()
