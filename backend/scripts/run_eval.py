"""Evaluate every retrieval configuration, then generation for the chosen one(s).

    python backend/scripts/run_eval.py                       # full run
    python backend/scripts/run_eval.py --limit 10 --no-ragas # smoke test

Retrieval metrics need no LLM, so all configs run on all questions. Generation (answers +
RAGAS judge) costs LLM calls, so it runs only for --gen-configs (default: the best retrieval
config). All LLM calls are cached on disk; temperature 0. Reruns are free and identical.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.evaluation import gold_hits, pct, recall_at, reciprocal_rank  # noqa: E402
from app.generation.llm import FakeLLM  # noqa: E402
from app.retrieval import pipeline  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
CONFIGS = {
    "dense": ("dense", False),
    "bm25": ("bm25", False),
    "hybrid": ("hybrid", False),
    "hybrid+rerank": ("hybrid", True),
}
THRESHOLDS = [0.0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5]


RAGAS_SAMPLE = 0
CORPUS = "sebi"
JUDGE_MODEL = settings.eval_llm_model
ANSWER_LLM = ""
ANSWER_LLM_FOR: list[str] = []


def load_questions() -> tuple[list[dict], str]:
    final = EVAL_DIR / "questions.jsonl"
    path = final if final.exists() and final.stat().st_size else EVAL_DIR / "questions_draft.jsonl"
    return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()], path.name


def eval_retrieval(qs: list[dict], name: str, variant: str, depth: int = 10) -> dict:
    mode, rerank = CONFIGS[name]
    rag = pipeline.build_rag(llm=FakeLLM(), variant=variant, corpus=CORPUS)
    rag.cfg.k = depth
    per_q, lat = [], {"retrieval": [], "rerank": []}
    for q in qs:
        hits, ms = rag.retrieve(q["question"], mode, rerank, None)
        for stage, v in ms.items():
            lat[stage].append(v)
        row = {"id": q["id"], "type": q["type"], "top_score": hits[0].score if hits else None}
        if q["type"] != "unanswerable":
            gh = gold_hits([h.chunk for h in hits], q)
            row |= {"r5": recall_at(gh, 5), "r10": recall_at(gh, 10), "rr": reciprocal_rank(gh)}
        per_q.append(row)
    ans = [r for r in per_q if "r5" in r]

    def mean(key: str, rows: list[dict] = ans) -> float:
        return round(statistics.mean(r[key] for r in rows), 4) if rows else 0.0

    by_type = {
        t: {"n": len(rs), "recall@5": mean("r5", rs), "mrr": mean("rr", rs)}
        for t in sorted({r["type"] for r in ans})
        if (rs := [r for r in ans if r["type"] == t])
    }
    return {
        "config": name,
        "variant": variant,
        "n_answerable": len(ans),
        "recall@5": mean("r5"),
        "recall@10": mean("r10"),
        "mrr": mean("rr"),
        "by_type": by_type,
        "latency_ms": {
            s: {"p50": round(pct(v, 50), 1), "p95": round(pct(v, 95), 1)}
            for s, v in lat.items()
            if v
        },
        "per_question": per_q,
    }


def sweep_threshold(per_q: list[dict]) -> tuple[list[dict], float]:
    """Pick the relevance-gate threshold from reranker top scores, no LLM needed:
    balanced accuracy of 'refuse unanswerable' vs 'keep answerable'."""
    un = [r["top_score"] or 0.0 for r in per_q if r["type"] == "unanswerable"]
    an = [r["top_score"] or 0.0 for r in per_q if r["type"] != "unanswerable"]
    rows = []
    for t in THRESHOLDS:
        refuse = sum(s < t for s in un) / len(un) if un else 0.0
        keep = sum(s >= t for s in an) / len(an) if an else 0.0
        rows.append(
            {
                "threshold": t,
                "unanswerable_gated": round(refuse, 3),
                "answerable_kept": round(keep, 3),
                "balanced": round((refuse + keep) / 2, 3),
            }
        )
    # Ties -> lower threshold (prefer answering; the LLM can still refuse by itself).
    best = max(rows, key=lambda r: (r["balanced"], -r["threshold"]))
    return rows, best["threshold"]


def eval_generation(qs: list[dict], name: str, variant: str, threshold: float, ragas: bool) -> dict:
    mode, rerank = CONFIGS[name]
    llm = None
    if ANSWER_LLM and (not ANSWER_LLM_FOR or name in ANSWER_LLM_FOR):
        # "gemini:<model>" or "openrouter:<model>", e.g. when the default model's quota is spent
        from app.generation.llm import CachedLLM, GeminiLLM, OpenRouterLLM

        provider, model = ANSWER_LLM.split(":", 1)
        inner = (
            GeminiLLM(settings.gemini_api_key, model)
            if provider == "gemini"
            else OpenRouterLLM(settings.openrouter_api_key, model)
        )
        llm = CachedLLM(inner, settings.llm_cache_dir)
    else:  # plain Gemini, no fallback chain: one model per reported number
        from app.generation.llm import CachedLLM, GeminiLLM

        llm = CachedLLM(
            GeminiLLM(settings.gemini_api_key, settings.gemini_model), settings.llm_cache_dir
        )
    rag = pipeline.build_rag(llm=llm, variant=variant, disk_cache=True, corpus=CORPUS)
    rag.cfg.relevance_threshold = threshold
    chunk_text = {c["chunk_id"]: c["text"] for c in pipeline.bm25(variant, CORPUS).chunks}
    rows, lat, costs = [], {}, []
    for i, q in enumerate(qs, 1):
        try:
            r = rag.answer(q["question"], mode, rerank)
        except Exception as e:  # daily free-tier quota: keep what we have, rerun tomorrow
            code = getattr(e, "code", None) or getattr(
                getattr(e, "response", None), "status_code", None
            )
            if code != 429:
                raise
            print(f"  quota exhausted at {i}/{len(qs)}; answers so far are cached")
            break
        for s, v in r.latency_ms.items():
            lat.setdefault(s, []).append(v)
        costs.append(r.cost_usd)
        rows.append({"q": q, "r": r})
        print(f"  gen [{i}/{len(qs)}] found={r.found} {q['question'][:60]}")

    un = [x for x in rows if x["q"]["type"] == "unanswerable"]
    an = [x for x in rows if x["q"]["type"] != "unanswerable"]
    out = {
        "config": name,
        "variant": variant,
        "model": rag.llm.model,
        "n_generated": len(rows),  # < n_questions means quota stopped the run early
        "relevance_threshold": threshold,
        "refusal_accuracy": round(sum(not x["r"].found for x in un) / len(un), 4) if un else None,
        "false_refusal_rate": round(sum(not x["r"].found for x in an) / len(an), 4) if an else None,
        "invalid_citation_rate": round(sum(bool(x["r"].invalid_citations) for x in an) / len(an), 4)
        if an
        else None,
        "latency_ms": {
            s: {"p50": round(pct(v, 50), 1), "p95": round(pct(v, 95), 1)} for s, v in lat.items()
        },
        "cost_per_query_usd": round(statistics.mean(costs), 6) if costs else 0.0,
        "answers": [
            {
                "id": x["q"]["id"],
                "found": x["r"].found,
                "answer": x["r"].answer,
                "retrieved": x["r"].retrieved_chunk_ids,
            }
            for x in rows
        ],
    }
    if ragas:
        scored = [x for x in an if x["r"].found]
        if RAGAS_SAMPLE and len(scored) > RAGAS_SAMPLE:  # free-tier judge quota
            scored = random.Random(42).sample(scored, RAGAS_SAMPLE)
        out["ragas"] = run_ragas(
            [
                {
                    "user_input": x["q"]["question"],
                    "response": x["r"].answer,
                    "retrieved_contexts": [chunk_text[c] for c in x["r"].retrieved_chunk_ids],
                    "reference": x["q"]["reference_answer"],
                }
                for x in scored
            ]
        )
        out["ragas"]["n"] = len(scored)
    return out


def run_ragas(samples: list[dict]) -> dict:
    # RAGAS uses LangChain wrappers internally; that is eval-only tooling, not the pipeline.
    from langchain_core.embeddings import Embeddings
    from langchain_google_genai import ChatGoogleGenerativeAI
    from ragas import EvaluationDataset, RunConfig, evaluate
    from ragas.cache import DiskCacheBackend
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, ResponseRelevancy

    if not samples:
        return {}
    cache = DiskCacheBackend(str(settings.data_dir / "ragas_cache"))
    judge = LangchainLLMWrapper(
        ChatGoogleGenerativeAI(
            model=JUDGE_MODEL, temperature=0, google_api_key=settings.gemini_api_key
        ),
        cache=cache,
    )

    class LocalEmb(Embeddings):  # local bge-small, free; ragas' own HF class is broken in 0.4.4
        def embed_documents(self, texts):
            return pipeline.embedder().encode(texts, normalize_embeddings=True).tolist()

        def embed_query(self, text):
            return self.embed_documents([text])[0]

    emb = LangchainEmbeddingsWrapper(LocalEmb())
    res = evaluate(
        EvaluationDataset.from_list(samples),
        metrics=[
            Faithfulness(),
            ResponseRelevancy(strictness=1),
            LLMContextPrecisionWithReference(),
        ],
        llm=judge,
        embeddings=emb,
        run_config=RunConfig(max_workers=1, timeout=900, max_retries=8, max_wait=90),
        show_progress=True,
    )
    df = res.to_pandas()
    cols = {
        "faithfulness": "faithfulness",
        "answer_relevancy": "answer_relevancy",
        "llm_context_precision_with_reference": "context_precision",
    }
    out = {v: round(float(df[k].mean()), 4) for k, v in cols.items() if k in df}
    out["n_scored"] = int(df[[k for k in cols if k in df]].notna().all(axis=1).sum())
    return out


def markdown(res: dict) -> str:
    L = [
        f"Eval set: `{res['question_set']}` — {res['n_questions']} questions "
        f"({res['n_answerable']} answerable, {res['n_unanswerable']} unanswerable), "
        f"{res['n_chunks']} indexed chunks from {res['n_docs']} circulars.",
        "",
        "### Retrieval",
        "",
        "| Config | Chunking | Recall@5 | Recall@10 | MRR | p50 ms | p95 ms |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in res["retrieval"]:
        tot = [sum(r["latency_ms"][s][p] for s in r["latency_ms"]) for p in ("p50", "p95")]
        L.append(
            f"| {r['config']} | {r['variant']} | {r['recall@5']:.3f} | {r['recall@10']:.3f}"
            f" | {r['mrr']:.3f} | {tot[0]:.0f} | {tot[1]:.0f} |"
        )
    for g in res["generation"]:
        L += [
            "",
            f"### Generation — {g['config']} ({g['variant']}), {g['model']}",
            "",
            "| Metric | Value |",
            "|---|---|",
        ]
        for k, v in (g.get("ragas") or {}).items():
            if k != "n":
                L.append(f"| RAGAS {k.replace('_', ' ')} | {v:.3f} |")
        for label, key in [
            ("Refusal accuracy (unanswerable)", "refusal_accuracy"),
            ("False refusal rate (answerable)", "false_refusal_rate"),
            ("Answers with invalid citations", "invalid_citation_rate"),
        ]:
            v = g[key]
            L.append(f"| {label} | {'n/a' if v is None else f'{v:.3f}'} |")
        L.append(f"| Relevance-gate threshold | {g['relevance_threshold']} |")
        for s, v in g["latency_ms"].items():
            L.append(f"| Latency {s} p50 / p95 (ms) | {v['p50']:.0f} / {v['p95']:.0f} |")
        L.append(f"| Cost per query (notional USD) | {g['cost_per_query_usd']:.5f} |")
    return "\n".join(L) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, help="first N questions only (smoke test)")
    p.add_argument(
        "--gen-configs",
        default="best",
        help="comma list of configs to run generation for, 'best', or 'none'",
    )
    p.add_argument("--no-ragas", action="store_true")
    p.add_argument("--corpus", choices=["sebi", "schemes"], default="sebi")
    p.add_argument("--answer-llm", default="", help="gemini:<id> or openrouter:<id>")
    p.add_argument("--answer-llm-for", default="", help="configs it applies to (default: all)")
    p.add_argument("--judge-model", default=settings.eval_llm_model, help="RAGAS judge (Gemini)")
    p.add_argument("--ragas-sample", type=int, default=40, help="answered questions to judge")
    p.add_argument("--fresh", action="store_true", help="recompute retrieval, ignore cache")
    a = p.parse_args()
    global RAGAS_SAMPLE, ANSWER_LLM, ANSWER_LLM_FOR, CORPUS, EVAL_DIR, JUDGE_MODEL
    CORPUS, JUDGE_MODEL = a.corpus, a.judge_model
    if CORPUS != "sebi":
        EVAL_DIR = EVAL_DIR / CORPUS
    RAGAS_SAMPLE, ANSWER_LLM = a.ragas_sample, a.answer_llm
    ANSWER_LLM_FOR = a.answer_llm_for.split(",") if a.answer_llm_for else []

    qs, qset = load_questions()
    qs = qs[: a.limit] if a.limit else qs
    chunks = pipeline.bm25("structure", CORPUS).chunks
    res: dict = {
        "corpus": CORPUS,
        "timestamp": time.strftime("%Y-%m-%dT%H-%M-%S"),
        "question_set": qset,
        "reviewed": sum(q.get("reviewed", False) for q in qs),
        "n_questions": len(qs),
        "n_answerable": sum(q["type"] != "unanswerable" for q in qs),
        "n_unanswerable": sum(q["type"] == "unanswerable" for q in qs),
        "n_docs": len({c["doc_id"] for c in chunks}),
        "n_chunks": len(chunks),
        "settings": {
            "embed_model": settings.embed_model,
            "rerank_model": settings.rerank_model,
            "rrf_k": settings.rrf_k,
            "rerank_candidates": settings.rerank_candidates,
        },
        "retrieval": [],
        "generation": [],
    }
    # Retrieval is LLM-free but ~30 min on CPU: persist it, and reuse it when the question
    # set is unchanged (e.g. rerunning after a generation-quota failure).
    rcache = EVAL_DIR / "results" / "retrieval_cache.json"
    key = [q["id"] + q["question"] for q in qs]
    if not a.fresh and rcache.exists() and json.loads(rcache.read_text("utf-8"))["key"] == key:
        res["retrieval"] = json.loads(rcache.read_text("utf-8"))["retrieval"]
        print("retrieval: reused cached results (pass --fresh to recompute)")
        best = max(res["retrieval"][:4], key=lambda r: (r["recall@5"], r["mrr"]))
    else:
        for name in CONFIGS:
            print(f"retrieval: {name}")
            res["retrieval"].append(eval_retrieval(qs, name, "structure"))
        best = max(res["retrieval"], key=lambda r: (r["recall@5"], r["mrr"]))
        print(f"best structure config: {best['config']} -> rerun with naive chunking")
        res["retrieval"].append(eval_retrieval(qs, best["config"], "naive"))
        rcache.parent.mkdir(parents=True, exist_ok=True)
        rcache.write_text(json.dumps({"key": key, "retrieval": res["retrieval"]}), "utf-8")

    threshold = settings.relevance_threshold
    rr = next(r for r in res["retrieval"] if r["config"] == "hybrid+rerank")
    res["threshold_sweep"], threshold = sweep_threshold(rr["per_question"])
    print(f"relevance threshold chosen: {threshold}")

    gen = {"best": [best["config"]], "none": []}.get(a.gen_configs, a.gen_configs.split(","))
    for name in gen:
        print(f"generation: {name}")
        res["generation"].append(
            eval_generation(qs, name, "structure", threshold, ragas=not a.no_ragas)
        )

    out = EVAL_DIR / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{res['timestamp']}.json").write_text(json.dumps(res, indent=1, default=str), "utf-8")
    md = markdown(res)
    (out / f"{res['timestamp']}.md").write_text(md, "utf-8")
    (out / "latest.md").write_text(md, "utf-8")
    # Compact copy for the frontend's About section (no per-question data).
    fe = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "data"
        / ("eval.json" if CORPUS == "sebi" else f"eval_{CORPUS}.json")
    )
    if fe.parent.exists() and not a.limit:
        summary = {
            "generated": res["timestamp"],
            "question_set": qset,
            "n_questions": res["n_questions"],
            "retrieval": [
                {k: r[k] for k in ("config", "variant", "recall@5", "recall@10", "mrr")}
                for r in res["retrieval"]
            ],
            "generation": [
                {
                    "config": g["config"],
                    "model": g["model"],
                    "refusal_accuracy": g["refusal_accuracy"],
                    **(g.get("ragas") or {}),
                }
                for g in res["generation"]
            ],
        }
        fe.write_text(json.dumps(summary, indent=1), "utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
