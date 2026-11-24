# SchemeSathi

**Ask questions about Indian government welfare schemes or securities regulation. Get answers taken only from official documents, with a citation for every claim.** If the documents don't cover a question, it says so.

Pick the source from the dropdown before asking:

| Corpus | Documents | Indexed |
|---|---|---|
| **Welfare schemes** | Official guidelines, FAQs and factsheets for 15 central schemes (PM-KISAN, PM-KMY, PM-JAY, PMAY, PM Ujjwala, APY, PMJJBY, PMSBY, Sukanya Samriddhi, PM Vishwakarma, PM SVANidhi, NSAP, Stand-Up India, MGNREGA) from `.gov.in` / `.nic.in` sites | 20 PDFs, 543 chunks |
| **Financial regulation (SEBI)** | SEBI circulars scraped from sebi.gov.in | 299 circulars, 2,151 chunks |

Scheme answers are organised as *What it is / Who is eligible / Benefits / How to apply*, using only the headings the retrieved passages support.

**Live demo:** _coming soon_ · ![demo](docs/demo.gif) _(GIF placeholder)_

Hybrid retrieval (BM25 + dense, fused with Reciprocal Rank Fusion) → cross-encoder reranking → a relevance gate → Gemini (with an optional OpenRouter fallback) answering from the top 5 passages → a post-generation citation check. The chunking, fusion, reranking and evaluation are written from scratch, with no LangChain or LlamaIndex in the pipeline.

## Architecture

```mermaid
flowchart LR
    subgraph Offline
      A[sebi.gov.in<br/>circular PDFs] -->|scraper, 1-2 s delay,<br/>robots.txt| B[PyMuPDF parse<br/>+ clean]
      B --> C[Structure-aware<br/>chunker]
      C --> D[(Qdrant<br/>bge-small vectors)]
      C --> E[(BM25 index<br/>bm25s)]
    end
    subgraph Query
      Q[Question] --> D & E
      D -->|top 50| F[RRF fusion k=60]
      E -->|top 50| F
      F -->|top 10| G[Cross-encoder<br/>bge-reranker-base]
      G -->|top 5| H{Relevance gate<br/>top score ≥ t?}
      H -->|no| N["Not found"<br/>no LLM call]
      H -->|yes| L[Gemini<br/>cite every claim]
      L --> V[Citation check<br/>drop invalid n]
      V --> R[Answer + citations<br/>+ latency breakdown]
    end
```

## Results

**Only the SEBI corpus has been evaluated so far.** The welfare-schemes corpus uses the same pipeline but has no eval set yet, so no numbers are claimed for it.

SEBI numbers come from `backend/eval/results/2026-11-24T01-42-00.json`. The eval set has **137 questions** (114 answerable, 23 unanswerable). They were drafted by an LLM from sampled chunks, then reviewed by an LLM (Claude), not a human:
- 8 drafts were rejected; the reasons are in `backend/eval/rejected_ids.txt`.
- 4 were edited to name the circular they ask about.
- 5 non-tax unanswerable questions were added.

**Retrieval** (a hit means the gold circular plus ≥30% of the gold passage's 5-grams)

| Config | Chunking | Recall@5 | Recall@10 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (bge-small) | structure | 0.746 | 0.838 | 0.670 | 25 | 36 |
| BM25 | structure | **0.939** | 0.961 | 0.818 | <1 | <1 |
| hybrid (RRF) | structure | 0.833 | 0.921 | 0.725 | 24 | 28 |
| hybrid + rerank | structure | 0.882 | 0.921 | 0.832 | 7620 | 10123 |
| BM25 | naive | **0.939** | **0.974** | **0.845** | <1 | <1 |

Latencies were measured on a laptop CPU that was running other jobs, so the reranker figure is pessimistic. These evals reranked 30 candidates. The API now defaults to 10 (`RERANK_CANDIDATES`), which measured about 3x faster on CPU (9.3 s down to 3.6 s for one query) with a near-identical top 5.

**Generation**: BM25 over structure chunks, answers from `gemini-3.5-flash-lite`

| Metric | Value |
|---|---|
| Refusal accuracy (unanswerable) | 0.957 (22/23) |
| False refusal rate (answerable) | 0.018 |
| Answers with invalid citations | 0.000 |
| Cost per query (notional, paid-tier prices) | $0.00084 |

This config has no reranker, so the relevance gate never fires; every refusal is the LLM declining from its context. Generation for hybrid + rerank stopped after 17 questions on the free-tier daily quota and is not reported.

**RAGAS** (earlier run, on the 140-question *unreviewed* draft set, `2026-11-23T19-44-49.json`): faithfulness 0.940, answer relevancy 0.894, context precision 0.748. These were judged by `gemini-3.1-flash-lite` on 33 of a seeded sample of 40 answers; the other 7 hit the daily quota.

## Key design decisions

- **Hybrid retrieval.** Dense embeddings match paraphrases ("time limit" vs "within 2 working days"). BM25 matches exact regulatory tokens that embeddings blur: circular numbers, regulation names, "Regulation 19F(1)". The table above shows what each contributes.
- **RRF instead of score blending.** BM25 scores have no upper bound, while cosine similarities sit around 0.3–0.9. RRF only looks at ranks, so it needs no normalisation and no weight tuning. k=60 is the standard constant and stops one retriever's #1 hit from dominating.
- **bge-reranker-base.** A cross-encoder reads the query and passage together, which makes it much more accurate than a bi-encoder. It only re-scores the top 10 fused hits (30 in the evals), so CPU latency stays bounded. Its sigmoid scores (0–1) are comparable across queries, which makes a single gate threshold meaningful.
- **Structure-aware chunking.** Circulars are numbered (`3.`, `3.2.`, `5.2.3.`). The chunker cuts at those markers and packs paragraphs of the same section up to about 400 tokens. Tiny sections merge with their neighbours, and each chunk carries its section heading and page numbers. Chunks are capped near 400 tokens because bge-small and the reranker both truncate at 512.
- **Relevance gate.** If the reranker's top score is below a threshold, the API returns "not found" without calling the LLM. That saves cost and removes the most common route to hallucination: an LLM given weak context. The threshold is chosen from the eval set (see `threshold_sweep` in the results JSON).
- **Citation check.** The model's `[n]` markers are normalised (`[1, 2]` becomes `[1][2]`). Numbers that don't map to a retrieved passage are stripped and counted, and the eval reports how often that happens.
- **Measuring across chunkings.** Naive and structure chunks have different ids. A retrieved chunk counts as relevant if it comes from the gold circular and contains at least 30% of the gold passage's word 5-grams. That lets both chunkers be scored against the same question set.

## What didn't work / what I'd do next

- **BM25 beat everything on recall. That is partly an artefact of the eval set.** The questions were drafted by an LLM *from* specific chunks, so they reuse those chunks' exact wording, and lexical matching thrives on that. Real users paraphrase, and that is where dense retrieval and the reranker should earn their place. The reranker already gives hybrid the best MRR among structure configs (0.832). Next: human-review the set and add paraphrased questions written without looking at the source passage.
- **Hybrid scored below BM25 alone.** On this set dense retrieval is the weaker signal, and RRF weights both lists equally, so dense noise pulls good BM25 hits down the ranking. A weighted RRF, or reranking BM25's candidates directly, is the obvious next experiment.
- **Structure-aware chunking did not beat naive windows.** Both reached 0.939 Recall@5 under BM25, and naive was slightly ahead on MRR (0.845 vs 0.818). Its value is in metadata (section headings and page numbers for citations), not in recall here. The first version also produced 99-token chunks on average, which retrieved poorly, until tiny sections were merged up to about 200 tokens.
- **The cross-encoder is the latency budget.** It adds about 6 s p50 on a contended laptop CPU for 30 candidates. Cutting the candidates to 10–15, or using a smaller reranker, would be the first optimisation before deploy.
- **The free-tier LLM quota shaped the whole project.** The daily request caps (20/day for the larger model, 500/day for flash-lite) forced flash-lite models, an on-disk response cache so reruns cost nothing, a sampled RAGAS run, and several resumed runs. The API now falls back from Gemini to Gemma on the same key, which has a separate free quota, and then to OpenRouter (`OPENROUTER_API_KEY`). That keeps the app answering when one quota runs out. Evals always pin a single model, so the reported numbers never mix models.
- **What I'd do next:** build an eval set for the welfare-schemes corpus, have a human review both sets, re-tune the gate threshold on a hybrid+rerank generation run, try weighted fusion, and add a small paraphrase-robustness test set.

## Run it locally

```bash
python -m venv .venv && .venv/Scripts/activate        # macOS/Linux: source .venv/bin/activate
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements.txt
cp .env.example .env                                   # then set GEMINI_API_KEY
python backend/scripts/ingest_schemes.py && python backend/scripts/chunk.py --corpus schemes && python backend/scripts/build_index.py --corpus schemes
python backend/scripts/ingest.py --limit 300 && python backend/scripts/chunk.py && python backend/scripts/build_index.py   # SEBI corpus
uvicorn app.main:app --app-dir backend --port 8000     # frontend: cd frontend && npm i && npm run dev
```

Other scripts:

| Script | Purpose |
|---|---|
| `backend/scripts/ingest.py --local-dir pdfs/` | Fallback: ingest any folder of PDFs |
| `backend/scripts/search.py "query" --mode hybrid --rerank` | Inspect retrieval with scores |
| `backend/scripts/make_eval_draft.py` | LLM-drafted eval questions from sampled chunks |
| `backend/scripts/review_eval.py` | Accept / edit / reject drafts → `eval/questions.jsonl` |
| `backend/scripts/run_eval.py` | All configs → `eval/results/<timestamp>.{json,md}` |

Tests and lint: `pytest -q && ruff check . && ruff format --check .`

## API

| Endpoint | |
|---|---|
| `POST /ask` | `{question, corpus: schemes\|sebi, mode: dense\|bm25\|hybrid, rerank, filters: {date_from, date_to, department}}` → answer, citations, latency per stage, tokens, cost |
| `POST /ask/stream` | Same, as Server-Sent Events: `token` events, then one `done` event with the full response |
| `GET /health`, `GET /stats?corpus=schemes` | Liveness; document/chunk counts and index version per corpus |

Limits: 20 questions per IP per day (`RATE_LIMIT_PER_DAY`), 500-character questions. Identical questions are served from an in-memory cache.

## Deploy

**Qdrant Cloud (free tier).** Create a cluster, then push the vectors from your laptop:

```bash
QDRANT_URL=https://<cluster>.cloud.qdrant.io QDRANT_API_KEY=... python backend/scripts/build_index.py --variant structure
```

**Backend on Google Cloud Run** (2 GiB, scales to zero). The BM25 index and both models are baked into the image, so a cold start never downloads anything.

```bash
gcloud artifacts repositories create schemesathi --repository-format=docker --location=asia-south1
gcloud auth configure-docker asia-south1-docker.pkg.dev
docker build -f backend/Dockerfile -t asia-south1-docker.pkg.dev/$PROJECT/schemesathi/api .
docker push asia-south1-docker.pkg.dev/$PROJECT/schemesathi/api
printf '%s' "$GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-
printf '%s' "$QDRANT_API_KEY" | gcloud secrets create qdrant-api-key --data-file=-
gcloud run deploy schemesathi-api --image asia-south1-docker.pkg.dev/$PROJECT/schemesathi/api \
  --region asia-south1 --memory 2Gi --cpu 2 --min-instances 0 --max-instances 2 --allow-unauthenticated \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest,QDRANT_API_KEY=qdrant-api-key:latest \
  --set-env-vars QDRANT_URL=https://<cluster>.cloud.qdrant.io,CORS_ORIGINS=https://<your-app>.vercel.app
```

The Cloud Run service account needs `roles/secretmanager.secretAccessor`. `--max-instances 2` caps spend, and the per-IP limit is per instance.

**Frontend on Vercel.** Import the repo, set the root directory to `frontend`, and set `NEXT_PUBLIC_API_URL` to the Cloud Run URL.

**CI.** `.github/workflows/ci.yml` runs ruff, pytest and the frontend lint/build on every push. The optional `deploy` job (set `DEPLOY_ENABLED=true`) builds the image and deploys it on merges to `main`.

> **Set a GCP budget alert before deploying:** Billing → Budgets & alerts → e.g. ₹500/month with alerts at 50/90/100%. A public LLM endpoint is a cost risk, even with rate limiting.

## Docker (local)

```bash
docker compose up -d qdrant
QDRANT_URL=http://localhost:6333 python backend/scripts/build_index.py --variant structure
docker compose up --build        # API :8000, UI :3000
```

---
Not legal advice. Circulars © SEBI; this project links to the originals and does not redistribute them.
