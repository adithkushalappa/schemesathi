"use client";

// Visual language from "Mosaic Prompt Template" by Kedhareswer Naidu (MIT): dark mosaic
// backdrop, liquid-glass cards, the same composer, pixel type, lime accent.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { askStream, type AnswerResponse, type Citation, type Corpus, type Mode } from "../lib/api";
import { PixelIcon, PixelText } from "./ui/mosaic-prompt-template";

type Turn = { q: string; corpus: Corpus; mode: Mode; answer: string; res?: AnswerResponse; error?: string };
type Session = { id: string; title: string; at: number; turns: Turn[] };
export type Pending = { q?: string; corpus?: Corpus; mode?: Mode };

export const PENDING_KEY = "schemesathi-pending";
const STORE = "schemesathi-sessions";
const MAX = 500;

const CORPORA: Record<Corpus, { label: string; icon: string; source: string; examples: string[] }> = {
  schemes: {
    label: "Welfare schemes",
    icon: "spark",
    source: "Open official document",
    examples: [
      "Who is eligible for PM-KISAN?",
      "What is the premium and cover under PMJJBY?",
      "How do I get a free LPG connection under Ujjwala?",
      "What does PM-JAY cover for people above 70?",
    ],
  },
  sebi: {
    label: "SEBI rules",
    icon: "bars",
    source: "Open circular on sebi.gov.in",
    examples: [
      "How long is accreditation by a Manager valid?",
      "What is the minimum contract value for equity index derivatives?",
      "What are the revised margin rules for commodity derivatives?",
    ],
  },
};
const MODES: { id: Mode; label: string }[] = [
  { id: "hybrid+rerank", label: "Hybrid + rerank" },
  { id: "hybrid", label: "Hybrid" },
  { id: "dense", label: "Dense" },
];

const stamp = () => Date.now();
const newSession = (): Session => ({ id: crypto.randomUUID(), title: "New question", at: stamp(), turns: [] });

function read<T>(store: Storage, key: string, fallback: T): T {
  try {
    const v = store.getItem(key);
    return v ? (JSON.parse(v) as T) : fallback;
  } catch {
    return fallback;
  }
}

/** The landing page leaves its question here; take it exactly once. */
function takePending(): Pending {
  const p = read<Pending>(sessionStorage, PENDING_KEY, {});
  try {
    sessionStorage.removeItem(PENDING_KEY);
  } catch {}
  return p;
}

export default function Console() {
  const [pending] = useState(takePending);
  const [sessions, setSessions] = useState<Session[]>(() => read<Session[]>(localStorage, STORE, []));
  const [activeId, setActiveId] = useState(() => (pending.q ? "" : (sessions[0]?.id ?? "")));
  const [corpus, setCorpus] = useState<Corpus>(pending.corpus ?? "schemes");
  const [mode, setMode] = useState<Mode>(pending.mode ?? "hybrid+rerank");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [menu, setMenu] = useState(false);
  const [focus, setFocus] = useState<{ turn: number; n: number } | null>(null);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const started = useRef(false);

  const active = sessions.find((s) => s.id === activeId);
  const turns = active?.turns ?? [];
  const last = turns[turns.length - 1];

  useEffect(() => {
    try {
      localStorage.setItem(STORE, JSON.stringify(sessions.slice(0, 30)));
    } catch {}
  }, [sessions]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length, last?.answer]);

  const patch = (sid: string, i: number, p: Partial<Turn>) =>
    setSessions((all) => all.map((s) => (s.id === sid ? { ...s, turns: s.turns.map((t, j) => (j === i ? { ...t, ...p } : t)) } : s)));

  const ask = async (q: string, sid: string, i: number, c: Corpus, m: Mode) => {
    abort.current?.abort();
    abort.current = new AbortController();
    setBusy(true);
    let text = "";
    try {
      const res = await askStream(q, m, c, (t) => patch(sid, i, { answer: (text += t) }), abort.current.signal);
      patch(sid, i, { answer: res.answer, res });
    } catch (e) {
      if ((e as Error).name !== "AbortError") patch(sid, i, { error: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const send = (raw: string, base: Session | undefined = active, c = corpus, m = mode) => {
    const q = raw.trim();
    if (q.length < 3 || busy) return;
    const s = base ?? newSession();
    const next: Session = { ...s, title: s.turns.length ? s.title : q.slice(0, 60), at: stamp(), turns: [...s.turns, { q, corpus: c, mode: m, answer: "" }] };
    setSessions((all) => [next, ...all.filter((x) => x.id !== next.id)]);
    setActiveId(next.id);
    setDraft("");
    setFocus(null);
    ask(q, next.id, next.turns.length - 1, c, m);
  };

  // the question handed over by the landing page
  useEffect(() => {
    if (started.current || !pending.q) return;
    started.current = true;
    queueMicrotask(() => send(pending.q!, newSession(), corpus, mode));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ready = draft.trim().length >= 3 && !busy;
  // what the inspector shows: the clicked citation's turn, else the latest
  const shownTurn = focus && focus.turn < turns.length ? focus.turn : turns.length - 1;
  const shown = turns[shownTurn];

  function newChat() {
    setActiveId("");
    setFocus(null);
    setDrawer(false);
  }

  const history = (
    <>
      <div className="sc-side-head">
        <span className="sc-kicker">
          <i /> History
        </span>
        <button className="sc-mini" onClick={newChat} aria-label="New chat">
          + New
        </button>
      </div>
      <ul className="sc-hist">
        {sessions.length === 0 && <li className="sc-muted">Your questions appear here.</li>}
        {sessions.map((s) => (
          <li key={s.id}>
            <button
              data-on={s.id === activeId}
              onClick={() => {
                setActiveId(s.id);
                setFocus(null);
                setDrawer(false);
              }}
            >
              <span>{s.title}</span>
              <small>
                {CORPORA[s.turns[0]?.corpus ?? "schemes"].label} · {s.turns.length} q
              </small>
            </button>
            <button
              className="sc-del"
              aria-label={`Delete ${s.title}`}
              onClick={() => {
                setSessions((all) => all.filter((x) => x.id !== s.id));
                if (s.id === activeId) newChat();
              }}
            >
              ✕
            </button>
          </li>
        ))}
      </ul>
    </>
  );

  return (
    <div className="sc-root">
      <div className="sc-sky" aria-hidden="true" />

      {/* left: history */}
      <aside className="sc-side" aria-label="History">
        <Link href="/" className="sc-brand sc-side-brand" aria-label="SchemeSathi home">
          <Mark /> <span>SchemeSathi</span>
        </Link>
        {history}
        <p className="sc-side-foot">Answers from official documents only. Not legal or financial advice.</p>
      </aside>

      {/* centre: transcript + composer */}
      <div className="sc-center">
        <header className="sc-head">
          <Link href="/" className="sc-brand sc-head-brand" aria-label="SchemeSathi home">
            <Mark /> <span>SchemeSathi</span>
          </Link>
          <span className="sc-crumb">
            {CORPORA[corpus].label} <b>/</b> {MODES.find((m) => m.id === mode)?.label}
          </span>
          <div className="sc-head-actions">
            <button className="sc-ghost sc-drawer-btn" onClick={() => setDrawer(true)} aria-expanded={drawer}>
              History{sessions.length ? <em>{sessions.length}</em> : null}
            </button>
            <button className="sc-solid" onClick={newChat}>
              New chat
            </button>
          </div>
        </header>

        <div className="sc-scroll">
          <main className="sc-main">
            {turns.length === 0 ? (
              <section className="sc-empty">
                <h1>
                  <span className="sc-sr">Ask any scheme</span>
                  <PixelText text="Ask any scheme" className="sc-ptitle" />
                </h1>
                <p className="sc-lede">Answers come only from official documents, and every sentence cites its source.</p>
                <ul className="sc-sugg" aria-label="Example questions">
                  {CORPORA[corpus].examples.map((e) => (
                    <li key={e}>
                      <button onClick={() => send(e)}>{e}</button>
                    </li>
                  ))}
                </ul>
              </section>
            ) : (
              turns.map((t, i) => (
                <TurnView
                  key={i}
                  t={t}
                  live={busy && i === turns.length - 1}
                  active={focus?.turn === i ? focus.n : null}
                  onCite={(n) => setFocus(focus?.turn === i && focus.n === n ? null : { turn: i, n })}
                />
              ))
            )}
            <div ref={bottom} />
          </main>
        </div>

        <div className="sc-dock">
          <form
            className="sc-composer"
            onSubmit={(e) => {
              e.preventDefault();
              send(draft);
            }}
          >
            <label htmlFor="sc-q" className="sc-sr">
              Ask about a government scheme
            </label>
            <textarea
              id="sc-q"
              className="sc-input"
              value={draft}
              maxLength={MAX}
              rows={1}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send(draft);
                }
              }}
              placeholder={turns.length ? "Ask a follow-up…" : "Ask a question about a scheme…"}
            />
            <div className="sc-row">
              <div className="sc-chips" role="radiogroup" aria-label="Documents">
                {(Object.keys(CORPORA) as Corpus[]).map((c) => (
                  <button key={c} type="button" role="radio" aria-checked={corpus === c} className="sc-chip" onClick={() => setCorpus(c)}>
                    <PixelIcon name={CORPORA[c].icon} /> {CORPORA[c].label}
                  </button>
                ))}
              </div>
              <div className="sc-model">
                <button type="button" className="sc-model-btn" aria-haspopup="listbox" aria-expanded={menu} onClick={() => setMenu(!menu)}>
                  <PixelIcon name="bolt" /> {MODES.find((m) => m.id === mode)?.label} <span aria-hidden="true">▾</span>
                </button>
                {menu && (
                  <ul className="sc-menu" role="listbox" aria-label="Search mode">
                    {MODES.map((m) => (
                      <li key={m.id}>
                        <button
                          type="button"
                          role="option"
                          aria-selected={mode === m.id}
                          onClick={() => {
                            setMode(m.id);
                            setMenu(false);
                          }}
                        >
                          {m.label}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              {busy ? (
                <button type="button" className="sc-send" data-ready="true" onClick={() => abort.current?.abort()} aria-label="Stop">
                  <span className="sc-stop" />
                </button>
              ) : (
                <button type="submit" className="sc-send" data-ready={ready} disabled={!ready} aria-label="Ask">
                  <PixelIcon name="arrow" />
                </button>
              )}
            </div>
          </form>
        </div>
      </div>

      {/* right: sources + pipeline for the shown turn */}
      <aside className="sc-insp" aria-label="Sources and pipeline">
        <div className="sc-side-head">
          <span className="sc-kicker">
            <i /> Sources
          </span>
          {shown?.res && <span className="sc-count">{shown.res.citations.length} cited</span>}
        </div>
        <div className="sc-insp-body">
          {!shown ? (
            <p className="sc-muted">Ask a question. The passages behind the answer show up here.</p>
          ) : !shown.res ? (
            <p className="sc-muted">{busy ? "Searching the documents…" : "No sources for this answer."}</p>
          ) : (
            <>
              {shownTurn !== turns.length - 1 && <p className="sc-insp-note">Showing: {shown.q}</p>}
              <ol className="sc-insp-list">
                {shown.res.citations.map((c) => (
                  <InspCard
                    key={c.n}
                    c={c}
                    hot={focus?.turn === shownTurn && focus.n === c.n}
                    source={CORPORA[shown.corpus].source}
                    onClick={() => setFocus({ turn: shownTurn, n: c.n })}
                  />
                ))}
                {shown.res.citations.length === 0 && <li className="sc-muted">No passages were cited.</li>}
              </ol>
              <Pipeline r={shown.res} />
            </>
          )}
        </div>
      </aside>

      {/* history drawer (narrow screens) */}
      {drawer && <div className="sc-scrim" onClick={() => setDrawer(false)} />}
      <aside className="sc-drawer" data-open={drawer} aria-label="History" aria-hidden={!drawer}>
        <div className="sc-drawer-head">
          <button className="sc-x" onClick={() => setDrawer(false)} aria-label="Close history">
            ✕
          </button>
        </div>
        {history}
      </aside>
    </div>
  );
}

function TurnView({ t, live, active, onCite }: { t: Turn; live: boolean; active: number | null; onCite: (n: number) => void }) {
  const r = t.res;
  const known = new Set(r?.citations.map((c) => c.n) ?? []);
  const open = r?.citations.find((c) => c.n === active);
  return (
    <article className="sc-turn">
      <p className="sc-q">{t.q}</p>
      <div className="sc-card">
        <div className="sc-meta">
          <span className="sc-kicker">
            <i /> {CORPORA[t.corpus].label}
          </span>
          {r && (
            <span className="sc-stats">
              {r.found ? "answered" : "not found"} · {(r.latency_ms.total / 1000).toFixed(1)} s
            </span>
          )}
        </div>
        {t.error ? (
          <p role="alert" className="sc-err">
            {t.error}
          </p>
        ) : t.answer ? (
          <div className="sc-answer" aria-live={live ? "polite" : undefined}>
            {renderAnswer(t.answer, known, onCite, active)}
            {live && <span className="sc-caret" />}
          </div>
        ) : (
          <Steps />
        )}
        {/* inline sources: only where the inspector is hidden */}
        {r && r.citations.length > 0 && (
          <div className="sc-sources sc-inline">
            <ul className="sc-src-chips" aria-label="Sources">
              {r.citations.map((c) => (
                <li key={c.n}>
                  <button data-on={active === c.n} aria-expanded={active === c.n} onClick={() => onCite(c.n)}>
                    <b>{c.n}</b> {c.title}
                  </button>
                </li>
              ))}
            </ul>
            {open && <SourceDetail c={open} source={CORPORA[t.corpus].source} />}
          </div>
        )}
        {r && (
          <details className="sc-pipe sc-inline">
            <summary>How this answer was made</summary>
            <Pipeline r={r} bare />
          </details>
        )}
      </div>
    </article>
  );
}

function SourceDetail({ c, source }: { c: Citation; source: string }) {
  return (
    <div className="sc-src">
      <p className="sc-src-title">
        [{c.n}] {c.title}
      </p>
      <p className="sc-src-meta">{[c.date, c.circular_no, c.section, c.pages.length ? `p. ${c.pages.join(", ")}` : ""].filter(Boolean).join(" · ")}</p>
      <blockquote>{c.snippet}…</blockquote>
      {c.url && (
        <a href={c.url} target="_blank" rel="noopener noreferrer">
          {source} ↗
        </a>
      )}
    </div>
  );
}

function InspCard({ c, hot, source, onClick }: { c: Citation; hot: boolean; source: string; onClick: () => void }) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (hot) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [hot]);
  return (
    <li ref={ref} className="sc-icard" data-hot={hot}>
      <button onClick={onClick} aria-expanded={hot}>
        <b>[{c.n}]</b>
        <span>
          <span className="sc-icard-title">{c.title}</span>
          <small>{[c.date, c.circular_no, c.pages.length ? `p. ${c.pages.join(", ")}` : ""].filter(Boolean).join(" · ")}</small>
        </span>
      </button>
      {hot && (
        <div className="sc-icard-body">
          {c.section && <p className="sc-src-meta">{c.section}</p>}
          <blockquote>{c.snippet}…</blockquote>
          {c.url && (
            <a href={c.url} target="_blank" rel="noopener noreferrer">
              {source} ↗
            </a>
          )}
        </div>
      )}
    </li>
  );
}

function Pipeline({ r, bare }: { r: AnswerResponse; bare?: boolean }) {
  const parts = (["retrieval", "rerank", "generation"] as const).filter((k) => r.latency_ms[k] != null);
  const total = r.latency_ms.total || 1;
  const body = (
    <>
      <ul className="sc-bars">
        {parts.map((k) => (
          <li key={k}>
            <div>
              <span>{k === "generation" ? "answer" : k}</span>
              <span>{(r.latency_ms[k] / 1000).toFixed(2)} s</span>
            </div>
            <i style={{ width: `${Math.max(3, (100 * r.latency_ms[k]) / total)}%` }} />
          </li>
        ))}
      </ul>
      <dl className="sc-kv">
        <div>
          <dt>total</dt>
          <dd>{(total / 1000).toFixed(2)} s</dd>
        </div>
        <div>
          <dt>top score</dt>
          <dd>{r.top_score?.toFixed(3) ?? "–"}</dd>
        </div>
        <div>
          <dt>tokens in / out</dt>
          <dd>
            {r.tokens_used.input ?? 0} / {r.tokens_used.output ?? 0}
          </dd>
        </div>
        <div>
          <dt>status</dt>
          <dd>{r.found ? "answered" : r.tokens_used.input ? "model declined" : "gate: not found"}</dd>
        </div>
      </dl>
    </>
  );
  if (bare) return body;
  return (
    <section className="sc-pipeline">
      <p className="sc-kicker">
        <i /> Pipeline
      </p>
      {body}
    </section>
  );
}

function Steps() {
  return (
    <ol className="sc-steps">
      {["Searching the documents", "Reranking the best passages", "Writing a cited answer"].map((s, i) => (
        <li key={s} style={{ animationDelay: `${i * 0.8}s` }}>
          <span /> {s}
        </li>
      ))}
    </ol>
  );
}

/** Paragraphs, "- " / "1." lists, **bold** headings, [n] citation chips. Everything else is text. */
function renderAnswer(text: string, known: Set<number>, onCite: (n: number) => void, open: number | null) {
  const inline = (line: string, key: string) =>
    line.split(/(\[\d+\]|\*\*[^*\n]+\*\*)/g).map((part, i) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return <strong key={key + i}>{part.slice(2, -2)}</strong>;
      const m = part.match(/^\[(\d+)\]$/);
      if (m && known.has(+m[1]))
        return (
          <button key={key + i} className="sc-cite" data-on={open === +m[1]} onClick={() => onCite(+m[1])} aria-label={`Show source ${m[1]}`}>
            {m[1]}
          </button>
        );
      return part;
    });
  return text.split(/\n+/).map((line, i) => {
    const li = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)$/);
    if (li)
      return (
        <p key={i} className="sc-li">
          {inline(li[1], `${i}-`)}
        </p>
      );
    if (/^\*\*[^*]+\*\*:?$/.test(line.trim())) return <h3 key={i}>{line.trim().replace(/\*\*/g, "").replace(/:$/, "")}</h3>;
    return <p key={i}>{inline(line, `${i}-`)}</p>;
  });
}

const Mark = () => (
  <svg viewBox="0 0 34 34" className="sc-mark" aria-hidden="true">
    <rect width="34" height="34" rx="9" fill="#f4f4f5" />
    <path d="M26 7H13a4 4 0 0 0-4 4v4a4 4 0 0 0 4 4h7v2H9v6h13a4 4 0 0 0 4-4v-4a4 4 0 0 0-4-4h-7v-2h11Z" fill="#0b0b0d" />
  </svg>
);
