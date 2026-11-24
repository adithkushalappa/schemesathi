"use client";

import { useRef, useState } from "react";
import { askStream, type AnswerResponse, type Citation, type Corpus, type Mode } from "../lib/api";

const CORPORA: Record<Corpus, { label: string; placeholder: string; source: string; examples: string[] }> = {
  schemes: {
    label: "Welfare schemes",
    placeholder: "Ask about a government scheme, e.g. who is eligible, benefits, how to apply…",
    source: "Open official document ↗",
    examples: [
      "Who is eligible for PM-KISAN and how much do farmers get?",
      "How can a poor household get a free LPG connection under Ujjwala?",
      "What does Ayushman Bharat PM-JAY cover for senior citizens above 70?",
      "What is the premium and cover under PMJJBY?",
      "What is the RBI repo rate?",
    ],
  },
  sebi: {
    label: "Financial regulation (SEBI)",
    placeholder: "Ask about SEBI circulars, e.g. disclosure timelines, margin rules…",
    source: "Open original circular on sebi.gov.in ↗",
    examples: [
      "What is the minimum securities market exposure for an individual to be an accredited investor?",
      "How long is accreditation determined by a Manager valid?",
      "What are the revised margin requirements for commodity derivatives?",
      "What changed for net settlement of funds by mutual fund schemes in the cash market?",
      "What is the RBI repo rate?",
    ],
  },
};

const MODES: { id: Mode; label: string; hint: string }[] = [
  { id: "dense", label: "Dense", hint: "bge-small embeddings only" },
  { id: "hybrid", label: "Hybrid", hint: "BM25 + dense, fused with RRF" },
  { id: "hybrid+rerank", label: "Hybrid + rerank", hint: "RRF then cross-encoder" },
];

const MAX = 500;

export default function Chat() {
  const [q, setQ] = useState("");
  const [corpus, setCorpus] = useState<Corpus>("schemes");
  const [mode, setMode] = useState<Mode>("hybrid+rerank");
  const cfg = CORPORA[corpus];
  const [text, setText] = useState("");
  const [res, setRes] = useState<AnswerResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const abort = useRef<AbortController | null>(null);

  async function ask(question: string) {
    const clean = question.trim();
    if (clean.length < 3 || busy) return;
    abort.current?.abort();
    abort.current = new AbortController();
    setQ(clean);
    setBusy(true);
    setText("");
    setRes(null);
    setErr(null);
    setOpen(null);
    try {
      const r = await askStream(clean, mode, corpus, (t) => setText((s) => s + t), abort.current.signal);
      setRes(r);
      setText(r.answer); // final text has invalid citations stripped
    } catch (e) {
      if ((e as Error).name !== "AbortError") setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-5">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(q);
        }}
        className="space-y-3"
      >
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label htmlFor="corpus" className="text-muted">
            Search in
          </label>
          <select
            id="corpus"
            value={corpus}
            disabled={busy}
            onChange={(e) => {
              setCorpus(e.target.value as Corpus);
              setText("");
              setRes(null);
              setErr(null);
            }}
            className="rounded-lg border border-line bg-panel px-3 py-1.5 outline-none focus:border-accent focus:ring-2 focus:ring-accent/30"
          >
            {(Object.keys(CORPORA) as Corpus[]).map((c) => (
              <option key={c} value={c}>
                {CORPORA[c].label}
              </option>
            ))}
          </select>
        </div>
        <label htmlFor="q" className="sr-only">
          Question
        </label>
        <textarea
          id="q"
          value={q}
          maxLength={MAX}
          rows={3}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              ask(q);
            }
          }}
          placeholder={cfg.placeholder}
          className="w-full resize-y rounded-lg border border-line bg-panel p-3 text-base outline-none focus:border-accent focus:ring-2 focus:ring-accent/30"
        />
        <div className="flex flex-wrap items-center gap-3">
          <fieldset className="flex rounded-lg border border-line p-0.5 text-sm" aria-label="Retrieval mode">
            {MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                title={m.hint}
                aria-pressed={mode === m.id}
                onClick={() => setMode(m.id)}
                className={`rounded-md px-3 py-1.5 transition-colors ${
                  mode === m.id ? "bg-accent text-white" : "text-muted hover:text-fg"
                }`}
              >
                {m.label}
              </button>
            ))}
          </fieldset>
          <span className="ml-auto text-xs text-muted tabular-nums">
            {q.length}/{MAX}
          </span>
          <button
            type="submit"
            disabled={busy || q.trim().length < 3}
            className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
          >
            {busy ? "Searching…" : "Ask"}
          </button>
        </div>
      </form>

      <div className="flex flex-wrap gap-2">
        {cfg.examples.map((e) => (
          <button
            key={e}
            onClick={() => ask(e)}
            disabled={busy}
            className="rounded-full border border-line px-3 py-1 text-left text-xs text-muted hover:border-accent hover:text-fg disabled:opacity-40"
          >
            {e}
          </button>
        ))}
      </div>

      {err && (
        <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {err}
        </p>
      )}

      {(text || busy) && (
        <article className="space-y-4 rounded-lg border border-line bg-panel p-4" aria-live="polite">
          <p className="whitespace-pre-wrap leading-relaxed">
            {text ? renderWithCites(text, res?.citations ?? [], setOpen) : <span className="text-muted">Retrieving passages…</span>}
          </p>

          {res && res.citations.length > 0 && (
            <ol className="space-y-2 border-t border-line pt-3 text-sm">
              {res.citations.map((c) => (
                <CitationItem key={c.n} c={c} source={cfg.source} open={open === c.n} toggle={() => setOpen(open === c.n ? null : c.n)} />
              ))}
            </ol>
          )}

          {res && <Details r={res} />}
        </article>
      )}
    </section>
  );
}

function renderWithCites(text: string, cites: Citation[], setOpen: (n: number) => void) {
  const known = new Set(cites.map((c) => c.n));
  // Only **bold** is rendered (scheme answers use it for headings); everything else is plain text.
  return text.split(/(\[\d+\]|\*\*[^*\n]+\*\*)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4)
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    const m = part.match(/^\[(\d+)\]$/);
    if (!m || !known.has(+m[1])) return part;
    const n = +m[1];
    return (
      <button
        key={i}
        onClick={() => setOpen(n)}
        className="mx-0.5 rounded bg-accent/15 px-1 text-xs font-semibold text-accent align-super"
        aria-label={`Show source ${n}`}
      >
        {n}
      </button>
    );
  });
}

function CitationItem({
  c,
  source,
  open,
  toggle,
}: {
  c: Citation;
  source: string;
  open: boolean;
  toggle: () => void;
}) {
  return (
    <li className="rounded-md border border-line">
      <button onClick={toggle} aria-expanded={open} className="flex w-full gap-2 p-2 text-left">
        <span className="font-semibold text-accent">[{c.n}]</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{c.title}</span>
          <span className="block text-xs text-muted">
            {[c.date, c.circular_no, c.section, `p. ${c.pages.join(", ")}`].filter(Boolean).join(" · ")}
          </span>
        </span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-line p-2 text-xs">
          <blockquote className="border-l-2 border-accent pl-2 text-muted">{c.snippet}…</blockquote>
          {c.url && (
            <a href={c.url} target="_blank" rel="noopener noreferrer" className="text-accent underline">
              {source}
            </a>
          )}
        </div>
      )}
    </li>
  );
}

function Details({ r }: { r: AnswerResponse }) {
  return (
    <details className="text-xs text-muted">
      <summary className="cursor-pointer select-none">
        Details · {r.retrieval_mode}
        {r.reranked ? " + rerank" : ""} · {Math.round(r.latency_ms.total ?? 0)} ms
      </summary>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
        {Object.entries(r.latency_ms).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd className="tabular-nums text-fg">{Math.round(v)} ms</dd>
          </div>
        ))}
        <div>
          <dt>sources used</dt>
          <dd className="text-fg">{r.citations.length}</dd>
        </div>
        <div>
          <dt>top score</dt>
          <dd className="tabular-nums text-fg">{r.top_score?.toFixed(3) ?? "–"}</dd>
        </div>
        <div>
          <dt>tokens in / out</dt>
          <dd className="tabular-nums text-fg">
            {r.tokens_used.input ?? 0} / {r.tokens_used.output ?? 0}
          </dd>
        </div>
        {!r.found && (
          <div className="col-span-2">
            <dt>status</dt>
            <dd className="text-fg">{r.tokens_used.input ? "model refused" : "relevance gate: LLM skipped"}</dd>
          </div>
        )}
      </dl>
    </details>
  );
}
