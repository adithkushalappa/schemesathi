"use client";

import { useEffect, useState } from "react";
import { docUrl, explain, type Citation, type Corpus, type Explain } from "../lib/api";
import { Thinking } from "./answer";

function Modal({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: React.ReactNode }) {
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onClose]);
  return (
    <div className="sc-modal-wrap" role="dialog" aria-modal="true" aria-label={title}>
      <div className="sc-scrim" onClick={onClose} />
      <div className="sc-modal" data-wide={wide}>
        <div className="sc-modal-head">
          <span className="sc-kicker">
            <i /> {title}
          </span>
          <button className="sc-x" onClick={onClose} aria-label="Close">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

/** The cited page of the ingested PDF, with the quoted passage above it. */
export function PdfViewer({ c, corpus, onClose }: { c: Citation; corpus: Corpus; onClose: () => void }) {
  const page = c.pages[0];
  return (
    <Modal title={`Source [${c.n}] · page ${page ?? "–"}`} onClose={onClose} wide>
      <div className="sc-viewer">
        <div className="sc-viewer-quote">
          <p className="sc-src-title">{c.title}</p>
          <p className="sc-src-meta">{[c.section, c.pages.length ? `pages ${c.pages.join(", ")}` : ""].filter(Boolean).join(" · ")}</p>
          <blockquote>{c.snippet}…</blockquote>
          <p className="sc-viewer-links">
            <a href={docUrl(corpus, c.doc_id, page)} target="_blank" rel="noopener noreferrer">
              Open PDF in a new tab ↗
            </a>
            {c.url && (
              <a href={c.url} target="_blank" rel="noopener noreferrer">
                Official source ↗
              </a>
            )}
          </p>
        </div>
        {c.doc_id ? (
          <iframe className="sc-viewer-frame" title={`${c.title}, page ${page}`} src={docUrl(corpus, c.doc_id, page)} />
        ) : (
          <p className="sc-muted">This document can&apos;t be shown inline.</p>
        )}
      </div>
    </Modal>
  );
}

const fmt = (v: number | null, d = 3) => (v == null ? "–" : v.toFixed(d));
const rk = (v: number | null) => (v == null ? "—" : `#${v}`);

/** Why each passage won: BM25 and dense ranks, the RRF merge, and the cross-encoder's score. */
export function ExplainView({ question, corpus, onClose }: { question: string; corpus: Corpus; onClose: () => void }) {
  const [data, setData] = useState<Explain | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    explain(question, corpus)
      .then((d) => live && setData(d))
      .catch((e) => live && setErr((e as Error).message));
    return () => {
      live = false;
    };
  }, [question, corpus]);
  return (
    <Modal title="How the passages were ranked" onClose={onClose} wide>
      <div className="sc-explain">
        <p className="sc-explain-q">“{question}”</p>
        {err && <p className="sc-err">{err}</p>}
        {!data && !err && <Thinking label="Running BM25, dense search, fusion and the reranker…" />}
        {data && (
          <>
            <ol className="sc-flow" aria-label="Pipeline">
              <li>
                <b>{data.candidates.bm25}</b> BM25 keyword hits
              </li>
              <li>
                <b>{data.candidates.dense}</b> dense (meaning) hits
              </li>
              <li>
                <b>{data.candidates.fused}</b> after RRF fusion
              </li>
              <li>
                <b>{data.candidates.reranked}</b> reranked → top <b>{data.rows.length}</b>
              </li>
              <li>
                gate: top score ≥ <b>{data.threshold}</b>
              </li>
            </ol>
            <div className="sc-table-wrap">
              <table className="sc-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Passage</th>
                    <th title="Cross-encoder relevance, 0 to 1">Rerank</th>
                    <th title="Rank after Reciprocal Rank Fusion">RRF</th>
                    <th title="Rank and cosine similarity from bge-small embeddings">Dense</th>
                    <th title="Rank and BM25 score from keyword search">BM25</th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.chunk_id} data-top={r.rank <= 5}>
                      <td>{r.rank}</td>
                      <td>
                        <span className="sc-t-title">
                          {r.scheme && <em>{r.scheme}</em>} {r.title}
                        </span>
                        <span className="sc-t-snip">{r.snippet}…</span>
                      </td>
                      <td>
                        <span className="sc-score">
                          <i style={{ width: `${Math.round(r.rerank * 100)}%` }} />
                          {fmt(r.rerank)}
                        </span>
                      </td>
                      <td>{rk(r.rrf_rank)}</td>
                      <td>
                        {rk(r.dense_rank)} <small>{fmt(r.dense)}</small>
                      </td>
                      <td>
                        {rk(r.bm25_rank)} <small>{fmt(r.bm25, 2)}</small>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="sc-muted">
              The top 5 rows (highlighted) are what the language model was given. “—” means that retriever didn&apos;t find the
              passage in its top 50, which is what hybrid search makes up for. {data.ms} ms.
            </p>
          </>
        )}
      </div>
    </Modal>
  );
}
