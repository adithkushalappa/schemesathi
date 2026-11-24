"""Build dense (Qdrant) + BM25 indexes for one or both chunking variants.

python backend/scripts/build_index.py                 # both variants
python backend/scripts/build_index.py --variant structure
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.retrieval import pipeline  # noqa: E402
from app.retrieval.base import load_chunks  # noqa: E402
from app.retrieval.sparse import BM25Retriever  # noqa: E402

FILES = {"structure": "chunks.jsonl", "naive": "chunks_naive.jsonl"}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--variant", choices=[*FILES, "all"], default="all")
    p.add_argument("--corpus", choices=["sebi", "schemes"], default="sebi")
    a = p.parse_args()
    root = settings.corpus_dir(a.corpus)
    variants = list(FILES) if a.variant == "all" else [a.variant]
    for v in variants:
        chunks = load_chunks(root / FILES[v])
        t = time.perf_counter()
        BM25Retriever.build(chunks, pipeline.bm25_dir(v, a.corpus))
        pipeline.dense(v, a.corpus).build(chunks)
        print(f"{v}: indexed {len(chunks)} chunks in {time.perf_counter() - t:.1f}s")
    info = {
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "embed_model": settings.embed_model,
        "variants": variants,
        "corpus": a.corpus,
    }
    (root / "index_version.json").write_text(json.dumps(info), "utf-8")


if __name__ == "__main__":
    main()
