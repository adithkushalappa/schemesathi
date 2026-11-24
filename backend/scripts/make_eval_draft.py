"""Draft eval questions with the LLM from randomly sampled chunks (seeded).

    python backend/scripts/make_eval_draft.py --n 140
    python backend/scripts/make_eval_draft.py --corpus schemes --n 50 --model gemma-4-26b-a4b-it
-> backend/eval/[<corpus>/]questions_draft.jsonl   (then review with scripts/review_eval.py)

Mix (default n=140): 45% factual, 25% numeric, 15% multi-hop, 15% unanswerable.
Multi-hop questions are built from two chunks of the SAME circular, so the answer needs both.
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.generation.llm import CachedLLM, GeminiLLM  # noqa: E402
from app.retrieval.base import load_chunks  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
SEED = 42

SYSTEM = (
    "You write evaluation questions for a retrieval system over SEBI (Securities and Exchange "
    "Board of India) circulars. Reply with one JSON object only, no markdown."
)

TEMPLATES = {
    "factual": """From the excerpt below, write ONE question a market participant might ask \
whose answer is stated in the excerpt. Do not mention "the excerpt" or "this circular"; name \
the topic instead so the question is self-contained.
JSON keys: "question", "answer" (1-2 sentences, from the excerpt only).

Circular: {title}
Excerpt:
{text}""",
    "numeric": """From the excerpt below, write ONE self-contained question whose answer is a \
specific number, amount, percentage, timeline or date stated in the excerpt. If the excerpt has \
no such figure, ask a factual question instead. Do not mention "the excerpt".
JSON keys: "question", "answer" (short, include the exact figure).

Circular: {title}
Excerpt:
{text}""",
    "multi-hop": """Below are two excerpts from the same SEBI circular. Write ONE self-contained \
question that can only be answered by combining information from BOTH excerpts. Do not mention \
"the excerpts".
JSON keys: "question", "answer" (2-3 sentences, from the excerpts only).

Circular: {title}
Excerpt A:
{text}

Excerpt B:
{text2}""",
    "unanswerable": """Read the excerpt below only to learn the topic area. Write ONE realistic \
question a user might ask a SEBI-regulation assistant that is NOT answered by SEBI circulars — \
e.g. it concerns RBI, IRDAI or income-tax rules, a specific company's private data, a future \
event, or legal advice for a personal situation. It should sound plausible next to this topic.
JSON keys: "question", "answer" (always the string "NOT_IN_CORPUS").

Topic excerpt:
{text}""",
}


# The templates are written for SEBI; other corpora swap in their own wording.
WORDING = {
    "schemes": [
        (
            "SEBI (Securities and Exchange Board of India) circulars",
            "official Indian government welfare-scheme documents",
        ),
        ("a market participant", "a citizen"),
        ('"this circular"', '"this document"'),
        ("the same SEBI circular", "the same scheme document"),
        ("Circular: {title}", "Document: {title}"),
        (
            "a SEBI-regulation assistant that is NOT answered by SEBI circulars — e.g. it concerns "
            "RBI, IRDAI or income-tax rules, a specific company's private data",
            "a government-scheme assistant that is NOT answered by official central scheme "
            "documents — e.g. it concerns a state-only scheme, a private bank or insurance "
            "product, income-tax rules, the status of one person's application",
        ),
    ]
}


def localise(text: str, corpus: str) -> str:
    for a, b in WORDING.get(corpus, []):
        text = text.replace(a, b)
    return text


def parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=140)
    p.add_argument("--corpus", choices=["sebi", "schemes"], default="sebi")
    p.add_argument("--model", default=settings.eval_llm_model, help="Gemini API model id")
    a = p.parse_args()
    system = localise(SYSTEM, a.corpus)
    templates = {k: localise(v, a.corpus) for k, v in TEMPLATES.items()}
    eval_dir = EVAL_DIR if a.corpus == "sebi" else EVAL_DIR / a.corpus

    rng = random.Random(SEED)
    chunks = [
        c
        for c in load_chunks(settings.corpus_dir(a.corpus) / "chunks.jsonl")
        if c["n_tokens"] >= 120
    ]
    by_doc: dict[str, list[dict]] = {}
    for c in chunks:
        by_doc.setdefault(c["doc_id"], []).append(c)
    multi_docs = [d for d, cs in by_doc.items() if len(cs) >= 2]

    plan = (
        ["factual"] * round(a.n * 0.45)
        + ["numeric"] * round(a.n * 0.25)
        + ["multi-hop"] * round(a.n * 0.15)
    )
    plan += ["unanswerable"] * (a.n - len(plan))

    llm = CachedLLM(GeminiLLM(settings.gemini_api_key, a.model), settings.llm_cache_dir)
    eval_dir.mkdir(parents=True, exist_ok=True)
    out_path = eval_dir / "questions_draft.jsonl"
    used: set[str] = set()
    n_ok = 0
    with out_path.open("w", encoding="utf-8") as out:
        for i, qtype in enumerate(plan):
            if qtype == "multi-hop":
                doc = rng.choice(multi_docs)
                c1, c2 = rng.sample(by_doc[doc], 2)
                gold = [c1, c2]
            else:
                c1 = rng.choice([c for c in chunks if c["chunk_id"] not in used])
                c2 = None
                gold = [] if qtype == "unanswerable" else [c1]
            used.add(c1["chunk_id"])
            prompt = templates[qtype].format(
                title=c1["title"], text=c1["text"], text2=c2["text"] if c2 else ""
            )
            obj = parse_json(llm.generate(system, prompt).text)
            if not obj or "question" not in obj:
                print(f"  [{i}] unparsable, skipped")
                continue
            row = {
                "id": f"q{i:03d}",
                "question": obj["question"].strip(),
                "reference_answer": str(obj.get("answer", "")).strip(),
                "type": qtype,
                "gold_doc_ids": sorted({c["doc_id"] for c in gold}),
                "gold_chunk_ids": [c["chunk_id"] for c in gold],
                "gold_texts": [c["text"] for c in gold],  # lets naive chunks be judged too
                "source_chunk_id": c1["chunk_id"],
                "reviewed": False,
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            n_ok += 1
            print(f"  [{i}] {qtype:12s} {row['question'][:80]}")
    print(f"wrote {n_ok} draft questions -> {out_path}")


if __name__ == "__main__":
    main()
