"use client";

// Visual language from "Mosaic Prompt Template" by Kedhareswer Naidu (MIT): dark mosaic
// backdrop, liquid-glass cards, the same composer, pixel type, lime accent.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { askStream, sendFeedback, type AnswerResponse, type Citation, type Corpus, type Mode, type Vote } from "../lib/api";
import { clearPending, peekPending } from "../lib/handoff";
import { schemeById } from "../data/schemes";
import { Thinking, renderAnswer } from "./answer";
import { Mark, NavLinks, ThemeButton, useTheme } from "./Frame";
import { ExplainView, PdfViewer } from "./Modals";
import { PixelIcon, PixelText } from "./ui/mosaic-prompt-template";

type Turn = { q: string; corpus: Corpus; mode: Mode; answer: string; res?: AnswerResponse; error?: string; vote?: Vote };
type Session = { id: string; title: string; at: number; turns: Turn[] };

const STORE = "schemesathi-sessions";
const MAX = 500;

const CORPORA: Record<Corpus, { label: string; icon: string; source: string; examples: string[] }> = {
  schemes: {
    label: "Welfare schemes",
    icon: "spark",
    source: "Official source",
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
    source: "Circular on sebi.gov.in",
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

function loadSessions(): Session[] {
  try {
    const v = JSON.parse(localStorage.getItem(STORE) ?? "[]");
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

/** Three follow-ups about the scheme the answer cited most. */
function followUps(t: Turn): string[] {
  if (!t.res?.found || t.corpus !== "schemes") return [];
  const counts = new Map<string, number>();
  t.res.citations.forEach((c) => c.scheme && counts.set(c.scheme, (counts.get(c.scheme) ?? 0) + 1));
  const top = [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];
  if (!top) return [];
  const name = schemeById(top)?.name ?? top;
  return [`How do I apply for ${name}?`, `What documents are needed for ${name}?`, `Who is not eligible for ${name}?`].filter(
    (q) => q.toLowerCase() !== t.q.toLowerCase(),
  );
}

export default function Console() {
  const [pending] = useState(peekPending);
  const [sessions, setSessions] = useState<Session[]>(loadSessions);
  const [activeId, setActiveId] = useState(() => (pending.q ? "" : (sessions[0]?.id ?? "")));
  const [corpus, setCorpus] = useState<Corpus>(pending.corpus ?? "schemes");
  const [mode, setMode] = useState<Mode>(pending.mode ?? "hybrid+rerank");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [menu, setMenu] = useState(false);
  const [focus, setFocus] = useState<{ turn: number; n: number } | null>(null);
  const [search, setSearch] = useState("");
  const [viewer, setViewer] = useState<{ c: Citation; corpus: Corpus } | null>(null);
  const [explainQ, setExplainQ] = useState<{ q: string; corpus: Corpus } | null>(null);
  const [theme, toggleTheme] = useTheme();
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const searchBox = useRef<HTMLInputElement>(null);
  const started = useRef(false);

  const active = sessions.find((s) => s.id === activeId);
  const turns = active?.turns ?? [];
  const last = turns[turns.length - 1];
  const shownTurn = focus && focus.turn < turns.length ? focus.turn : turns.length - 1;
  const shown = turns[shownTurn];
  const needle = search.trim().toLowerCase();
  const visible = needle ? sessions.filter((s) => s.turns.some((t) => t.q.toLowerCase().includes(needle))) : sessions;

  useEffect(() => {
    try {
      localStorage.setItem(STORE, JSON.stringify(sessions.slice(0, 30)));
    } catch {}
  }, [sessions]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length, last?.answer]);

  // keyboard: "/" focuses the composer, Ctrl/Cmd+K searches history, Esc closes drawer/menu
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (window.innerWidth < 900) setDrawer(true);
        setTimeout(() => searchBox.current?.focus(), 30);
      } else if (e.key === "/" && !typing) {
        e.preventDefault();
        input.current?.focus();
      } else if (e.key === "Escape") {
        setDrawer(false);
        setMenu(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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

  const vote = (i: number, v: Vote) => {
    const t = turns[i];
    if (!active || !t.res || t.vote) return;
    const sid = active.id;
    patch(sid, i, { vote: v });
    sendFeedback({ question: t.q, answer: t.answer.slice(0, 6000), corpus: t.corpus, vote: v, chunk_ids: t.res.citations.map((c) => c.chunk_id) }).catch(() =>
      patch(sid, i, { vote: undefined }),
    );
  };

  // the question handed over by another page
  useEffect(() => {
    clearPending();
    if (started.current || !pending.q) return;
    started.current = true;
    queueMicrotask(() => send(pending.q!, newSession(), corpus, mode));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function newChat() {
    setActiveId("");
    setFocus(null);
    setDrawer(false);
    input.current?.focus();
  }

  const ready = draft.trim().length >= 3 && !busy;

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
      <label className="sc-search">
        <span className="sc-sr">Search history</span>
        <input ref={searchBox} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search history" />
        <kbd>Ctrl K</kbd>
      </label>
      <ul className="sc-hist">
        {visible.length === 0 && <li className="sc-muted">{sessions.length ? "No matches." : "Your questions appear here."}</li>}
        {visible.map((s) => (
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
    <div className="sc-root" data-theme={theme}>
      <div className="sc-sky" aria-hidden="true" />

      <aside className="sc-side" aria-label="History">
        <Link href="/" className="sc-brand sc-side-brand" aria-label="SchemeSathi home">
          <Mark /> <span>SchemeSathi</span>
        </Link>
        {history}
        <p className="sc-side-foot">
          <kbd>/</kbd> type · <kbd>Ctrl K</kbd> search · <kbd>Esc</kbd> close
          <br />
          Answers from official documents only. Not legal or financial advice.
        </p>
      </aside>

      <div className="sc-center">
        <header className="sc-head">
          <Link href="/" className="sc-brand sc-head-brand" aria-label="SchemeSathi home">
            <Mark /> <span>SchemeSathi</span>
          </Link>
          <NavLinks />
          <div className="sc-head-actions">
            <ThemeButton theme={theme} toggle={toggleTheme} />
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
                <p className="sc-empty-links">
                  Not sure what applies to you? <Link href="/eligibility">Check eligibility</Link> · <Link href="/schemes">Browse schemes</Link>
                </p>
              </section>
            ) : (
              turns.map((t, i) => (
                <TurnView
                  key={i}
                  t={t}
                  live={busy && i === turns.length - 1}
                  last={i === turns.length - 1}
                  busy={busy}
                  active={focus?.turn === i ? focus.n : null}
                  onCite={(n) => setFocus(focus?.turn === i && focus.n === n ? null : { turn: i, n })}
                  onView={(c) => setViewer({ c, corpus: t.corpus })}
                  onVote={(v) => vote(i, v)}
                  onExplain={() => setExplainQ({ q: t.q, corpus: t.corpus })}
                  onFollow={(q) => send(q, active, t.corpus, t.mode)}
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
              ref={input}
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
            busy ? <Thinking label="Searching the documents…" /> : <p className="sc-muted">No sources for this answer.</p>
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
                    onView={() => setViewer({ c, corpus: shown.corpus })}
                  />
                ))}
                {shown.res.citations.length === 0 && <li className="sc-muted">No passages were cited.</li>}
              </ol>
              <Pipeline r={shown.res} onExplain={() => setExplainQ({ q: shown.q, corpus: shown.corpus })} />
            </>
          )}
        </div>
      </aside>

      {drawer && <div className="sc-scrim" onClick={() => setDrawer(false)} />}
      <aside className="sc-drawer" data-open={drawer} aria-label="History" aria-hidden={!drawer}>
        <div className="sc-drawer-head">
          <NavLinks />
          <button className="sc-x" onClick={() => setDrawer(false)} aria-label="Close history">
            ✕
          </button>
        </div>
        {history}
      </aside>

      {viewer && <PdfViewer c={viewer.c} corpus={viewer.corpus} onClose={() => setViewer(null)} />}
      {explainQ && <ExplainView question={explainQ.q} corpus={explainQ.corpus} onClose={() => setExplainQ(null)} />}
    </div>
  );
}

function TurnView(props: {
  t: Turn;
  live: boolean;
  last: boolean;
  busy: boolean;
  active: number | null;
  onCite: (n: number) => void;
  onView: (c: Citation) => void;
  onVote: (v: Vote) => void;
  onExplain: () => void;
  onFollow: (q: string) => void;
}) {
  const { t, live, active, onCite } = props;
  const r = t.res;
  const known = new Set(r?.citations.map((c) => c.n) ?? []);
  const open = r?.citations.find((c) => c.n === active);
  const next = props.last && !props.busy ? followUps(t) : [];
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
          <Thinking label="Searching the documents, reranking, writing a cited answer…" />
        )}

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
            {open && <SourceDetail c={open} source={CORPORA[t.corpus].source} onView={() => props.onView(open)} />}
          </div>
        )}

        {r && (
          <div className="sc-card-foot">
            <div className="sc-vote" role="group" aria-label="Was this helpful?">
              {t.vote ? (
                <span className="sc-muted">Thanks for the feedback.</span>
              ) : (
                <>
                  <span className="sc-muted">Helpful?</span>
                  <button onClick={() => props.onVote("up")} aria-label="Helpful">
                    👍
                  </button>
                  <button onClick={() => props.onVote("down")} aria-label="Not helpful">
                    👎
                  </button>
                </>
              )}
            </div>
            <button className="sc-link" onClick={props.onExplain}>
              How were passages ranked?
            </button>
            <details className="sc-pipe sc-inline">
              <summary>Timings</summary>
              <Pipeline r={r} bare />
            </details>
          </div>
        )}
      </div>
      {next.length > 0 && (
        <ul className="sc-sugg sc-follow" aria-label="Follow-up questions">
          {next.map((q) => (
            <li key={q}>
              <button onClick={() => props.onFollow(q)}>{q}</button>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

function SourceDetail({ c, source, onView }: { c: Citation; source: string; onView: () => void }) {
  return (
    <div className="sc-src">
      <p className="sc-src-title">
        [{c.n}] {c.title}
      </p>
      <p className="sc-src-meta">{[c.date, c.circular_no, c.section, c.pages.length ? `p. ${c.pages.join(", ")}` : ""].filter(Boolean).join(" · ")}</p>
      <blockquote>{c.snippet}…</blockquote>
      <p className="sc-viewer-links">
        {c.doc_id && (
          <button className="sc-link" onClick={onView}>
            View page {c.pages[0] ?? ""}
          </button>
        )}
        {c.url && (
          <a href={c.url} target="_blank" rel="noopener noreferrer">
            {source} ↗
          </a>
        )}
      </p>
    </div>
  );
}

function InspCard({ c, hot, source, onClick, onView }: { c: Citation; hot: boolean; source: string; onClick: () => void; onView: () => void }) {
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
          <p className="sc-viewer-links">
            {c.doc_id && (
              <button className="sc-link" onClick={onView}>
                View page {c.pages[0] ?? ""}
              </button>
            )}
            {c.url && (
              <a href={c.url} target="_blank" rel="noopener noreferrer">
                {source} ↗
              </a>
            )}
          </p>
        </div>
      )}
    </li>
  );
}

function Pipeline({ r, bare, onExplain }: { r: AnswerResponse; bare?: boolean; onExplain?: () => void }) {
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
      {onExplain && (
        <button className="sc-mini sc-explain-btn" onClick={onExplain}>
          See how passages were ranked
        </button>
      )}
    </section>
  );
}
