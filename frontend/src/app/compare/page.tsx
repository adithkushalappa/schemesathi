"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import Frame from "../../components/Frame";
import { Thinking, renderAnswer } from "../../components/answer";
import { PdfViewer } from "../../components/Modals";
import { askStream, type AnswerResponse, type Citation } from "../../lib/api";
import { SCHEMES, overviewQuestion, schemeById } from "../../data/schemes";

type Side = { text: string; res?: AnswerResponse; error?: string; busy: boolean };
const empty: Side = { text: "", busy: false };

function initialA() {
  try {
    const a = new URLSearchParams(window.location.search).get("a");
    return a && schemeById(a) ? a : "PMJJBY";
  } catch {
    return "PMJJBY";
  }
}

function ComparePage() {
  const [a, setA] = useState(initialA);
  const [b, setB] = useState(() => (initialA() === "PMSBY" ? "PMJJBY" : "PMSBY"));
  const [sides, setSides] = useState<[Side, Side]>([empty, empty]);
  const [viewer, setViewer] = useState<Citation | null>(null);

  const run = () => {
    [a, b].forEach((id, i) => {
      const s = schemeById(id)!;
      const set = (p: Partial<Side>) => setSides((cur) => (i === 0 ? [{ ...cur[0], ...p }, cur[1]] : [cur[0], { ...cur[1], ...p }]));
      set({ text: "", res: undefined, error: undefined, busy: true });
      let text = "";
      askStream(overviewQuestion(s), "hybrid+rerank", "schemes", (t) => set({ text: (text += t) }))
        .then((res) => set({ text: res.answer, res, busy: false }))
        .catch((e) => set({ error: (e as Error).message, busy: false }));
    });
  };

  const busy = sides.some((s) => s.busy);
  return (
    <Frame title="Compare schemes" lede="Two schemes side by side, each answered from its own official documents with citations.">
      <div className="sc-compare-bar">
        <Pick label="First scheme" value={a} onChange={setA} />
        <span className="sc-vs">vs</span>
        <Pick label="Second scheme" value={b} onChange={setB} />
        <button className="sc-solid" onClick={run} disabled={busy || a === b}>
          {busy ? "Comparing…" : "Compare"}
        </button>
      </div>
      {a === b && <p className="sc-muted">Pick two different schemes.</p>}
      <div className="sc-compare">
        {[a, b].map((id, i) => {
          const side = sides[i];
          const known = new Set(side.res?.citations.map((c) => c.n) ?? []);
          return (
            <section key={i} className="sc-card">
              <div className="sc-meta">
                <span className="sc-kicker">
                  <i /> {schemeById(id)?.name}
                </span>
                {side.res && <span className="sc-stats">{(side.res.latency_ms.total / 1000).toFixed(1)} s</span>}
              </div>
              {side.error ? (
                <p className="sc-err">{side.error}</p>
              ) : side.text ? (
                <div className="sc-answer">
                  {renderAnswer(side.text, known, (n) => setViewer(side.res?.citations.find((c) => c.n === n) ?? null), null)}
                </div>
              ) : side.busy ? (
                <Thinking label="Reading the scheme documents…" />
              ) : (
                <p className="sc-muted">Press Compare.</p>
              )}
              {side.res && side.res.citations.length > 0 && (
                <ul className="sc-src-chips" aria-label="Sources">
                  {side.res.citations.map((c) => (
                    <li key={c.n}>
                      <button onClick={() => setViewer(c)}>
                        <b>{c.n}</b> {c.title}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
      {viewer && <PdfViewer c={viewer} corpus="schemes" onClose={() => setViewer(null)} />}
    </Frame>
  );
}

function Pick({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="sc-field">
      <span className="sc-sr">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {SCHEMES.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </select>
    </label>
  );
}

// reads ?a= from the URL on first render, so render on the client only
export default dynamic(() => Promise.resolve(ComparePage), { ssr: false });
