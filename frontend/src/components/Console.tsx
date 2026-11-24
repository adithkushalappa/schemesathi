"use client";

// Layout and type language follow "Agent Console Template" by Kedhareswer Naidu (MIT):
// sessions | transcript | inspector, mono uppercase labels, quiet sage palette.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  askStream,
  type AnswerResponse,
  type Citation,
  type Corpus,
  type Mode,
} from "../lib/api";

type Turn = {
  q: string;
  corpus: Corpus;
  mode: Mode;
  answer: string;
  res?: AnswerResponse;
  error?: string;
};
type Session = { id: string; title: string; at: number; turns: Turn[] };

const CORPORA: Record<
  Corpus,
  { label: string; short: string; examples: string[]; source: string }
> = {
  schemes: {
    label: "Welfare schemes",
    short: "Schemes",
    source: "Open official document",
    examples: [
      "Who is eligible for PM-KISAN and how much do farmers get?",
      "How can a poor household get a free LPG connection under Ujjwala?",
      "What does Ayushman Bharat PM-JAY cover for senior citizens above 70?",
      "What is the premium and cover under PMJJBY?",
    ],
  },
  sebi: {
    label: "SEBI rules",
    short: "SEBI",
    source: "Open circular on sebi.gov.in",
    examples: [
      "How long is accreditation determined by a Manager valid?",
      "What are the revised margin requirements for commodity derivatives?",
      "What is the minimum contract value for equity index derivatives?",
    ],
  },
};
const MODES: { id: Mode; label: string }[] = [
  { id: "hybrid+rerank", label: "Hybrid + rerank" },
  { id: "hybrid", label: "Hybrid" },
  { id: "dense", label: "Dense" },
];
const STORE = "schemesathi-sessions";
const MAX = 500;

const stamp = () => Date.now();
const newSession = (): Session => ({
  id: crypto.randomUUID(),
  title: "New question",
  at: stamp(),
  turns: [],
});

function load(): Session[] {
  try {
    const s = JSON.parse(localStorage.getItem(STORE) ?? "[]");
    return Array.isArray(s) ? s : [];
  } catch {
    return [];
  }
}

// ?q=&corpus=&mode= from the landing page (read once; this component is client-only)
function fromUrl() {
  const p = new URLSearchParams(window.location.search);
  const c = p.get("corpus");
  const m = p.get("mode");
  return {
    q0: p.get("q")?.slice(0, 500) || undefined,
    corpus0: c === "sebi" || c === "schemes" ? (c as Corpus) : undefined,
    mode0: m === "dense" || m === "hybrid" || m === "hybrid+rerank" ? (m as Mode) : undefined,
  };
}

export default function Console() {
  const [{ q0, corpus0, mode0 }] = useState(fromUrl);
  // client-only component (see ConsoleClient), so history can be read on first render
  const [sessions, setSessions] = useState<Session[]>(load);
  const [activeId, setActiveId] = useState<string>(() =>
    q0 ? "" : (load()[0]?.id ?? ""),
  );
  const [corpus, setCorpus] = useState<Corpus>(corpus0 ?? "schemes");
  const [mode, setMode] = useState<Mode>(mode0 ?? "hybrid+rerank");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [openSide, setOpenSide] = useState(false);
  const [focus, setFocus] = useState<{ turn: number; n: number } | null>(null);
  const abort = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const started = useRef(false);

  const active = sessions.find((s) => s.id === activeId);
  const turns = active?.turns ?? [];
  const last = turns.length ? turns[turns.length - 1] : undefined;
  const inspected = focus ? turns[focus.turn] : last;

  // persist
  useEffect(() => {
    try {
      localStorage.setItem(STORE, JSON.stringify(sessions.slice(0, 30)));
    } catch {}
  }, [sessions]);

  const patchTurn = (sid: string, i: number, patch: Partial<Turn>) => {
    setSessions((all) =>
      all.map((s) =>
        s.id === sid
          ? {
              ...s,
              turns: s.turns.map((t, j) => (j === i ? { ...t, ...patch } : t)),
            }
          : s,
      ),
    );
  };

  const ask = async (
    question: string,
    sid: string,
    index: number,
    c: Corpus,
    m: Mode,
  ) => {
    abort.current?.abort();
    abort.current = new AbortController();
    setBusy(true);
    setFocus(null);
    let text = "";
    try {
      const res = await askStream(
        question,
        m,
        c,
        (t) => {
          text += t;
          patchTurn(sid, index, { answer: text });
        },
        abort.current.signal,
      );
      patchTurn(sid, index, { answer: res.answer, res });
    } catch (e) {
      if ((e as Error).name !== "AbortError")
        patchTurn(sid, index, { error: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const send = (raw: string, target?: Session) => {
    const question = raw.trim();
    if (question.length < 3 || busy) return;
    const base = target ?? active ?? newSession();
    const turn: Turn = { q: question, corpus, mode, answer: "" };
    const next: Session = {
      ...base,
      title: base.turns.length ? base.title : question.slice(0, 60),
      at: stamp(),
      turns: [...base.turns, turn],
    };
    setSessions((all) => [next, ...all.filter((s) => s.id !== next.id)]);
    setActiveId(next.id);
    setDraft("");
    setOpenSide(false);
    ask(question, next.id, next.turns.length - 1, corpus, mode);
  };

  // run the question handed over by the landing page, once
  useEffect(() => {
    if (started.current || !q0) return;
    started.current = true;
    window.history.replaceState(null, "", "/chat");
    queueMicrotask(() => send(q0, newSession()));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    scroller.current?.scrollTo({
      top: scroller.current.scrollHeight,
      behavior: "smooth",
    });
  }, [turns.length, last?.answer]);

  const remove = (id: string) => {
    setSessions((all) => all.filter((s) => s.id !== id));
    if (id === activeId) setActiveId("");
  };

  return (
    <div className="flex h-svh w-full overflow-hidden bg-bg text-ink">
      {/* sessions */}
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-72 flex-col border-r border-line bg-side transition-transform lg:static lg:translate-x-0 ${
          openSide ? "translate-x-0 shadow-xl" : "-translate-x-full"
        }`}
        aria-label="Question history"
      >
        <div className="flex h-12 items-center gap-2 border-b border-line px-4">
          <Link
            href="/"
            className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.18em]"
          >
            <Mark /> SchemeSathi
          </Link>
          <button
            className="ml-auto rounded p-1 text-muted hover:text-ink lg:hidden"
            onClick={() => setOpenSide(false)}
            aria-label="Close history"
          >
            ✕
          </button>
        </div>
        <div className="flex items-center justify-between px-4 pt-4 pb-2">
          <span className="label">History</span>
          <button
            className="rounded-md border border-line px-2 py-0.5 text-sm hover:border-accent hover:text-accent"
            onClick={() => {
              setActiveId("");
              setOpenSide(false);
            }}
            aria-label="New question"
          >
            + New
          </button>
        </div>
        <ul className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-4">
          {sessions.length === 0 && (
            <li className="px-2 py-3 text-sm text-muted">
              Your questions appear here.
            </li>
          )}
          {sessions.map((s) => (
            <li key={s.id} className="group relative">
              <button
                onClick={() => {
                  setActiveId(s.id);
                  setOpenSide(false);
                }}
                className={`w-full rounded-md px-3 py-2 text-left text-sm ${
                  s.id === activeId
                    ? "bg-panel font-medium shadow-sm"
                    : "text-muted hover:bg-panel/60 hover:text-ink"
                }`}
              >
                <span className="block truncate pr-5">{s.title}</span>
                <span className="font-mono text-[10px] uppercase tracking-wider text-muted">
                  {CORPORA[s.turns[0]?.corpus ?? "schemes"].short} ·{" "}
                  {s.turns.length} q
                </span>
              </button>
              <button
                onClick={() => remove(s.id)}
                className="absolute top-2 right-2 hidden rounded px-1 text-xs text-muted hover:text-ink group-hover:block"
                aria-label={`Delete ${s.title}`}
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
        <p className="border-t border-line px-4 py-3 text-[11px] leading-snug text-muted">
          Answers come only from official documents. Not legal or financial
          advice.
        </p>
      </aside>
      {openSide && (
        <div
          className="fixed inset-0 z-20 bg-black/30 lg:hidden"
          onClick={() => setOpenSide(false)}
        />
      )}

      {/* transcript */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line px-4">
          <button
            className="rounded p-1 text-muted hover:text-ink lg:hidden"
            onClick={() => setOpenSide(true)}
            aria-label="Open history"
          >
            ☰
          </button>
          <span className="truncate font-mono text-xs uppercase tracking-[0.14em] text-muted">
            {CORPORA[corpus].label} <span className="opacity-50">/</span>{" "}
            {MODES.find((m) => m.id === mode)?.label}
          </span>
          {busy && (
            <span className="ml-auto flex items-center gap-2 font-mono text-xs text-accent">
              <Spinner /> working
            </span>
          )}
        </header>

        <div ref={scroller} className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-8">
            {turns.length === 0 ? (
              <Empty corpus={corpus} onPick={(e) => send(e)} />
            ) : (
              turns.map((t, i) => (
                <TurnView
                  key={i}
                  t={t}
                  live={busy && i === turns.length - 1}
                  onCite={(n) => setFocus({ turn: i, n })}
                  active={focus?.turn === i ? focus.n : null}
                />
              ))
            )}
          </div>
        </div>

        {/* composer */}
        <form
          className="shrink-0 border-t border-line bg-panel/70 px-4 py-3 backdrop-blur sm:px-8"
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
        >
          <div className="mx-auto max-w-3xl">
            <label htmlFor="q" className="sr-only">
              Question
            </label>
            <textarea
              id="q"
              value={draft}
              rows={2}
              maxLength={MAX}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send(draft);
                }
              }}
              placeholder={
                turns.length
                  ? "Ask a follow-up…"
                  : "Ask about a scheme: who is eligible, benefits, how to apply…"
              }
              className="w-full resize-none rounded-lg border border-line bg-bg px-3 py-2.5 text-[15px] outline-none placeholder:text-muted focus:border-accent focus:ring-2 focus:ring-accent/25"
            />
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Segmented
                label="Documents"
                value={corpus}
                onChange={(v) => setCorpus(v as Corpus)}
                options={(Object.keys(CORPORA) as Corpus[]).map((c) => ({
                  id: c,
                  label: CORPORA[c].label,
                }))}
              />
              <select
                aria-label="Search mode"
                value={mode}
                onChange={(e) => setMode(e.target.value as Mode)}
                className="rounded-md border border-line bg-bg px-2 py-1.5 font-mono text-xs"
              >
                {MODES.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
              <span className="ml-auto font-mono text-[11px] text-muted tabular-nums">
                {draft.length}/{MAX}
              </span>
              {busy ? (
                <button
                  type="button"
                  onClick={() => abort.current?.abort()}
                  className="rounded-md border border-line px-3 py-1.5 text-sm"
                >
                  Stop
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={draft.trim().length < 3}
                  className="rounded-md bg-accent px-4 py-1.5 text-sm font-medium text-accent-ink disabled:opacity-40"
                >
                  Ask ↵
                </button>
              )}
            </div>
          </div>
        </form>
      </main>

      {/* inspector */}
      <aside
        className="hidden w-[360px] shrink-0 flex-col border-l border-line bg-side xl:flex"
        aria-label="Sources and pipeline"
      >
        <div className="flex h-12 items-center border-b border-line px-5">
          <span className="label">Sources</span>
          {inspected?.res && (
            <span className="ml-auto font-mono text-[11px] text-muted">
              {inspected.res.citations.length} cited
            </span>
          )}
        </div>
        <div className="flex-1 overflow-y-auto">
          {!inspected?.res ? (
            <p className="p-5 text-sm text-muted">
              {busy
                ? "Searching the documents…"
                : "Ask a question. The passages behind the answer show up here."}
            </p>
          ) : (
            <>
              <ol className="space-y-2 p-4">
                {inspected.res.citations.map((c) => (
                  <SourceCard
                    key={c.n}
                    c={c}
                    hot={focus?.n === c.n}
                    source={CORPORA[inspected.corpus].source}
                  />
                ))}
                {inspected.res.citations.length === 0 && (
                  <li className="text-sm text-muted">
                    No passages were cited.
                  </li>
                )}
              </ol>
              <Pipeline r={inspected.res} />
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

function TurnView({
  t,
  live,
  onCite,
  active,
}: {
  t: Turn;
  live: boolean;
  onCite: (n: number) => void;
  active: number | null;
}) {
  const r = t.res;
  return (
    <section className="mb-10">
      <p className="label mb-2">Question</p>
      <h2 className="text-xl font-semibold leading-snug tracking-tight sm:text-2xl">
        {t.q}
      </h2>
      <p className="mt-3 font-mono text-[11px] uppercase tracking-wider text-muted">
        {CORPORA[t.corpus].label} · {MODES.find((m) => m.id === t.mode)?.label}
        {r && ` · ${(r.latency_ms.total / 1000).toFixed(1)} s`}
        {r && !r.found && " · not found"}
      </p>
      <div className="mt-5 border-l-2 border-accent/40 pl-4">
        {t.error ? (
          <p role="alert" className="text-sm text-red-700 dark:text-red-300">
            {t.error}
          </p>
        ) : t.answer ? (
          <div
            className="answer leading-relaxed"
            aria-live={live ? "polite" : undefined}
          >
            {renderAnswer(
              t.answer,
              new Set(r?.citations.map((c) => c.n) ?? []),
              onCite,
              active,
            )}
            {live && <span className="caret" />}
          </div>
        ) : (
          <Steps />
        )}
      </div>
      {/* sources inline below xl, where the inspector is hidden */}
      {r && r.citations.length > 0 && (
        <ol className="mt-4 space-y-2 xl:hidden">
          {r.citations.map((c) => (
            <SourceCard
              key={c.n}
              c={c}
              hot={active === c.n}
              source={CORPORA[t.corpus].source}
            />
          ))}
        </ol>
      )}
    </section>
  );
}

function Steps() {
  return (
    <ol className="space-y-1.5 font-mono text-xs text-muted">
      {[
        "Searching keywords and meaning",
        "Reranking the best passages",
        "Writing a cited answer",
      ].map((s, i) => (
        <li
          key={s}
          className="step flex items-center gap-2"
          style={{ animationDelay: `${i * 0.9}s` }}
        >
          <span className="dot" /> {s}
        </li>
      ))}
    </ol>
  );
}

/** Paragraphs, "- " bullets, "1." lists, **bold**, and [n] citation chips. Everything else is text. */
function renderAnswer(
  text: string,
  known: Set<number>,
  onCite: (n: number) => void,
  active: number | null,
) {
  const inline = (line: string, key: string) =>
    line.split(/(\[\d+\]|\*\*[^*\n]+\*\*)/g).map((part, i) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4)
        return <strong key={key + i}>{part.slice(2, -2)}</strong>;
      const m = part.match(/^\[(\d+)\]$/);
      if (m && known.has(+m[1]))
        return (
          <button
            key={key + i}
            onClick={() => onCite(+m[1])}
            className={`cite ${active === +m[1] ? "cite-on" : ""}`}
            aria-label={`Show source ${m[1]}`}
          >
            {m[1]}
          </button>
        );
      return part;
    });
  return text.split(/\n+/).map((line, i) => {
    const bullet = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)$/);
    if (bullet)
      return (
        <p key={i} className="li">
          {inline(bullet[1], `${i}-`)}
        </p>
      );
    if (/^\*\*[^*]+\*\*:?$/.test(line.trim()))
      return (
        <h3 key={i} className="mt-4 mb-1 font-semibold">
          {line.trim().replace(/\*\*/g, "").replace(/:$/, "")}
        </h3>
      );
    return (
      <p key={i} className="mb-2">
        {inline(line, `${i}-`)}
      </p>
    );
  });
}

function SourceCard({
  c,
  hot,
  source,
}: {
  c: Citation;
  hot: boolean;
  source: string;
}) {
  const [toggled, setOpen] = useState(false);
  const open = toggled || hot;
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (hot)
      ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [hot]);
  return (
    <li
      ref={ref}
      className={`rounded-lg border bg-panel text-sm transition-colors ${hot ? "border-accent" : "border-line"}`}
    >
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full gap-3 p-3 text-left"
      >
        <span className="font-mono text-xs font-semibold text-accent">
          [{c.n}]
        </span>
        <span className="min-w-0 flex-1">
          <span className="block font-medium leading-snug">{c.title}</span>
          <span className="mt-0.5 block font-mono text-[10px] uppercase tracking-wider text-muted">
            {[
              c.date,
              c.circular_no,
              c.pages.length ? `p. ${c.pages.join(", ")}` : "",
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
        </span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-line px-3 py-2.5 text-xs">
          {c.section && (
            <p className="font-mono text-[10px] uppercase tracking-wider text-muted">
              {c.section}
            </p>
          )}
          <blockquote className="leading-relaxed text-muted">
            {c.snippet}…
          </blockquote>
          {c.url && (
            <a
              href={c.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-block font-medium text-accent underline underline-offset-2"
            >
              {source} ↗
            </a>
          )}
        </div>
      )}
    </li>
  );
}

function Pipeline({ r }: { r: AnswerResponse }) {
  const stages = ["retrieval", "rerank", "generation"].filter(
    (k) => r.latency_ms[k] != null,
  );
  const total = r.latency_ms.total || 1;
  return (
    <div className="border-t border-line p-5">
      <p className="label mb-3">Pipeline</p>
      <ul className="space-y-2.5">
        {stages.map((k) => (
          <li key={k}>
            <div className="flex justify-between font-mono text-[11px]">
              <span className="uppercase tracking-wider text-muted">{k}</span>
              <span className="tabular-nums">
                {(r.latency_ms[k] / 1000).toFixed(2)} s
              </span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-line">
              <div
                className="h-1.5 rounded-full bg-accent"
                style={{
                  width: `${Math.max(2, (100 * r.latency_ms[k]) / total)}%`,
                }}
              />
            </div>
          </li>
        ))}
      </ul>
      <dl className="mt-4 grid grid-cols-2 gap-3 font-mono text-[11px]">
        <Stat k="Total" v={`${(total / 1000).toFixed(2)} s`} />
        <Stat k="Top score" v={r.top_score?.toFixed(3) ?? "–"} />
        <Stat
          k="Tokens in/out"
          v={`${r.tokens_used.input ?? 0} / ${r.tokens_used.output ?? 0}`}
        />
        <Stat
          k="Status"
          v={
            r.found
              ? "answered"
              : r.tokens_used.input
                ? "model declined"
                : "gate: not found"
          }
        />
      </dl>
    </div>
  );
}

const Stat = ({ k, v }: { k: string; v: string }) => (
  <div>
    <dt className="uppercase tracking-wider text-muted">{k}</dt>
    <dd className="mt-0.5 tabular-nums">{v}</dd>
  </div>
);

function Empty({
  corpus,
  onPick,
}: {
  corpus: Corpus;
  onPick: (q: string) => void;
}) {
  return (
    <div className="pt-6 sm:pt-16">
      <p className="label mb-3">{CORPORA[corpus].label}</p>
      <h1 className="max-w-xl text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
        Ask a question. Every answer cites the official document it came from.
      </h1>
      <p className="mt-3 max-w-xl text-muted">
        If the documents don&apos;t cover it, SchemeSathi says so instead of
        guessing.
      </p>
      <ul className="mt-8 grid gap-2 sm:grid-cols-2">
        {CORPORA[corpus].examples.map((e) => (
          <li key={e}>
            <button
              onClick={() => onPick(e)}
              className="h-full w-full rounded-lg border border-line bg-panel p-3 text-left text-sm hover:border-accent"
            >
              {e}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Segmented({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { id: string; label: string }[];
}) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="flex rounded-md border border-line bg-bg p-0.5 text-xs"
    >
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="radio"
          aria-checked={value === o.id}
          onClick={() => onChange(o.id)}
          className={`rounded px-2.5 py-1 transition-colors ${value === o.id ? "bg-accent text-accent-ink" : "text-muted hover:text-ink"}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

const Spinner = () => (
  <span className="inline-block size-3 animate-spin rounded-full border-2 border-accent border-t-transparent" />
);

const Mark = () => (
  <svg viewBox="0 0 34 34" className="size-5" aria-hidden="true">
    <rect width="34" height="34" rx="9" className="fill-ink" />
    <path
      d="M26 7H13a4 4 0 0 0-4 4v4a4 4 0 0 0 4 4h7v2H9v6h13a4 4 0 0 0 4-4v-4a4 4 0 0 0-4-4h-7v-2h11Z"
      className="fill-bg"
    />
  </svg>
);
