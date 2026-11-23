Eval set: `questions_draft.jsonl` — 140 questions (119 answerable, 21 unanswerable), 2151 indexed chunks from 299 circulars.

### Retrieval

| Config | Chunking | Recall@5 | Recall@10 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense | structure | 0.731 | 0.819 | 0.658 | 23 | 46 |
| bm25 | structure | 0.916 | 0.945 | 0.798 | 0 | 0 |
| hybrid | structure | 0.815 | 0.899 | 0.707 | 23 | 28 |
| hybrid+rerank | structure | 0.870 | 0.908 | 0.812 | 6427 | 9029 |
| bm25 | naive | 0.924 | 0.958 | 0.819 | 0 | 0 |

### Generation — bm25 (structure), gemini-3.5-flash-lite

| Metric | Value |
|---|---|
| RAGAS faithfulness | 0.940 |
| RAGAS answer relevancy | 0.894 |
| RAGAS context precision | 0.748 |
| RAGAS n scored | 33.000 |
| Refusal accuracy (unanswerable) | 0.905 |
| False refusal rate (answerable) | 0.025 |
| Answers with invalid citations | 0.000 |
| Relevance-gate threshold | 0.5 |
| Latency retrieval p50 / p95 (ms) | 0 / 1 |
| Latency generation p50 / p95 (ms) | 9 / 11 |
| Latency total p50 / p95 (ms) | 10 / 11 |
| Cost per query (notional USD) | 0.00084 |
