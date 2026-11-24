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
