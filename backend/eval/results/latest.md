Eval set: `questions.jsonl` — 137 questions (114 answerable, 23 unanswerable), 2151 indexed chunks from 299 circulars.

### Retrieval

| Config | Chunking | Recall@5 | Recall@10 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense | structure | 0.746 | 0.838 | 0.670 | 25 | 36 |
| bm25 | structure | 0.939 | 0.961 | 0.818 | 0 | 0 |
| hybrid | structure | 0.833 | 0.921 | 0.725 | 24 | 28 |
| hybrid+rerank | structure | 0.882 | 0.921 | 0.832 | 7620 | 10123 |
| bm25 | naive | 0.939 | 0.974 | 0.845 | 0 | 1 |

### Generation — bm25 (structure), gemini-3.5-flash-lite

| Metric | Value |
|---|---|
| Refusal accuracy (unanswerable) | 0.957 |
| False refusal rate (answerable) | 0.018 |
| Answers with invalid citations | 0.000 |
| Relevance-gate threshold | 0.5 |
| Latency retrieval p50 / p95 (ms) | 0 / 0 |
| Latency generation p50 / p95 (ms) | 9 / 11 |
| Latency total p50 / p95 (ms) | 9 / 12 |
| Cost per query (notional USD) | 0.00084 |

### Generation — hybrid+rerank (structure), google/gemma-4-31b-it:free

| Metric | Value |
|---|---|
| Refusal accuracy (unanswerable) | n/a |
| False refusal rate (answerable) | n/a |
| Answers with invalid citations | n/a |
| Relevance-gate threshold | 0.5 |
| Cost per query (notional USD) | 0.00000 |
