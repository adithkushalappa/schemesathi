"""Review draft eval questions one by one: [a]ccept / [e]dit / [r]eject / [q]uit.

    python backend/scripts/review_eval.py
Reads eval/questions_draft.jsonl, appends decisions to eval/questions.jsonl. Resumable:
questions already in questions.jsonl (or rejected) are skipped on the next run.
"""

import json
import sys
import textwrap
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
DRAFT = EVAL_DIR / "questions_draft.jsonl"
FINAL = EVAL_DIR / "questions.jsonl"
REJECTED = EVAL_DIR / "rejected_ids.txt"


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()] if p.exists() else []


def show(row: dict, i: int, total: int) -> None:
    print("\n" + "=" * 90)
    print(f"[{i}/{total}] {row['id']}  type={row['type']}  gold={row['gold_chunk_ids']}")
    print(f"\nQ: {row['question']}\nA: {row['reference_answer']}\n")
    for t in row["gold_texts"]:
        print(textwrap.indent(textwrap.fill(t, 88), "  | "))
        print()


def main() -> None:
    drafts = read_jsonl(DRAFT)
    done = {r["id"] for r in read_jsonl(FINAL)}
    if REJECTED.exists():
        done |= set(REJECTED.read_text().split())
    todo = [r for r in drafts if r["id"] not in done]
    print(f"{len(todo)} to review ({len(done)} already done)")
    for i, row in enumerate(todo, 1):
        show(row, i, len(todo))
        while (c := input("[a]ccept [e]dit [r]eject [q]uit > ").strip().lower()) not in "aerq":
            pass
        if c == "q":
            sys.exit(0)
        if c == "r":
            with REJECTED.open("a") as f:
                f.write(row["id"] + "\n")
            continue
        if c == "e":
            row["question"] = input("question (enter = keep): ").strip() or row["question"]
            row["reference_answer"] = (
                input("answer (enter = keep): ").strip() or row["reference_answer"]
            )
            t = input(f"type [{row['type']}] (enter = keep): ").strip()
            row["type"] = t or row["type"]
            if row["type"] == "unanswerable":
                row["gold_doc_ids"], row["gold_chunk_ids"], row["gold_texts"] = [], [], []
        row["reviewed"] = True
        with FINAL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
