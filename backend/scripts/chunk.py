"""Parse every PDF in metadata.jsonl and write both chunk sets.

    python backend/scripts/chunk.py [--corpus schemes]
-> <corpus dir>/chunks.jsonl (structure-aware) and chunks_naive.jsonl
"""

import argparse
import json
import statistics
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.ingestion.chunker import naive_chunks, structure_chunks  # noqa: E402
from app.ingestion.parser import parse_pdf  # noqa: E402

MIN_DOC_CHARS = 200  # less than this = scanned image PDF with no text layer; skip


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--corpus", choices=["sebi", "schemes"], default="sebi")
    root = settings.corpus_dir(p.parse_args().corpus)
    metas = [json.loads(x) for x in (root / "metadata.jsonl").open(encoding="utf-8") if x.strip()]
    outputs = {"chunks.jsonl": structure_chunks, "chunks_naive.jsonl": naive_chunks}
    results: dict[str, list] = {k: [] for k in outputs}
    skipped = 0
    for meta in metas:
        lines = parse_pdf(meta["pdf_path"])
        if sum(len(ln.text) for ln in lines) < MIN_DOC_CHARS:
            skipped += 1
            continue
        for name, fn in outputs.items():
            results[name].extend(fn(lines, meta))

    print(f"docs: {len(metas) - skipped} (skipped {skipped} without text layer)")
    for name, chunks in results.items():
        with (root / name).open("w", encoding="utf-8") as f:
            for c in chunks:
                f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
        sizes = [c.n_tokens for c in chunks]
        print(
            f"{name}: {len(chunks)} chunks, tokens avg {statistics.mean(sizes):.0f} "
            f"min {min(sizes)} max {max(sizes)}"
        )


if __name__ == "__main__":
    main()
