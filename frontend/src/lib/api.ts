export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Mode = "dense" | "hybrid" | "hybrid+rerank";
export type Corpus = "schemes" | "sebi";

export interface Citation {
  n: number;
  chunk_id: string;
  title: string;
  circular_no: string;
  date: string;
  section: string;
  pages: number[];
  url: string;
  snippet: string;
  doc_id: string;
  scheme: string;
}

export interface AnswerResponse {
  answer: string;
  found: boolean;
  citations: Citation[];
  invalid_citations: number[];
  retrieval_mode: string;
  reranked: boolean;
  top_score: number | null;
  latency_ms: Record<string, number>;
  tokens_used: Record<string, number>;
  cost_usd: number;
}

/** POST /ask/stream and parse the SSE body. EventSource can't POST, so read the stream. */
export async function askStream(
  question: string,
  mode: Mode,
  corpus: Corpus,
  onToken: (t: string) => void,
  signal?: AbortSignal,
): Promise<AnswerResponse> {
  const res = await fetch(`${API_URL}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      corpus,
      mode: mode === "hybrid+rerank" ? "hybrid" : mode,
      rerank: mode === "hybrid+rerank",
    }),
    signal,
  });
  if (!res.ok || !res.body) {
    const detail = await res.json().catch(() => null);
    const msg = detail?.detail;
    throw new Error(
      typeof msg === "string" ? msg : Array.isArray(msg) ? msg[0]?.msg : `HTTP ${res.status}`,
    );
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      const event = block.match(/^event: (.*)$/m)?.[1];
      const data = JSON.parse(block.match(/^data: (.*)$/m)?.[1] ?? "{}");
      if (event === "token") onToken(data.text);
      else if (event === "done") return data as AnswerResponse;
      else if (event === "error") throw new Error(`Server error: ${data.detail}`);
    }
  }
  throw new Error("Stream ended without a final answer");
}

/** The source PDF, served by the API from the ingested copy (opens at the cited page). */
export const docUrl = (corpus: Corpus, docId: string, page?: number) =>
  `${API_URL}/docs/${corpus}/${encodeURIComponent(docId)}.pdf${page ? `#page=${page}` : ""}`;

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const d = await res.json().catch(() => null);
    throw new Error(typeof d?.detail === "string" ? d.detail : `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export type Vote = "up" | "down";

export const sendFeedback = (body: {
  question: string;
  answer: string;
  corpus: Corpus;
  vote: Vote;
  chunk_ids: string[];
  comment?: string;
}) =>
  fetch(`${API_URL}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).then((r) => json<{ ok: boolean }>(r));

export interface FeedbackSummary {
  total: number;
  up: number;
  down: number;
  recent: { ts: string; question: string; vote: Vote; corpus: Corpus; comment: string }[];
}
export const getFeedback = () => fetch(`${API_URL}/feedback/summary`).then((r) => json<FeedbackSummary>(r));

export interface ExplainRow {
  rank: number;
  chunk_id: string;
  title: string;
  scheme: string;
  snippet: string;
  rerank: number;
  rrf_rank: number | null;
  rrf: number | null;
  dense_rank: number | null;
  dense: number | null;
  bm25_rank: number | null;
  bm25: number | null;
}
export interface Explain {
  question: string;
  corpus: Corpus;
  candidates: Record<string, number>;
  threshold: number;
  ms: number;
  rows: ExplainRow[];
}
export const explain = (question: string, corpus: Corpus) =>
  fetch(`${API_URL}/explain`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, corpus }),
  }).then((r) => json<Explain>(r));
