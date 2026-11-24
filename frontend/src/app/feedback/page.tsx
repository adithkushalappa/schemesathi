"use client";

import { useEffect, useState } from "react";
import Frame from "../../components/Frame";
import { Thinking } from "../../components/answer";
import { getFeedback, type FeedbackSummary } from "../../lib/api";

export default function FeedbackPage() {
  const [data, setData] = useState<FeedbackSummary | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    getFeedback()
      .then(setData)
      .catch((e) => setErr((e as Error).message));
  }, []);
  const rate = data && data.total ? Math.round((100 * data.up) / data.total) : null;
  return (
    <Frame title="Feedback" lede="Thumbs up and down from the chat. Answers marked unhelpful are the first candidates for a human-reviewed eval set.">
      {err && <p className="sc-err">{err}</p>}
      {!data && !err && <Thinking label="Loading…" />}
      {data && (
        <>
          <dl className="sc-stat-row">
            <div className="sc-card">
              <dt>Ratings</dt>
              <dd>{data.total}</dd>
            </div>
            <div className="sc-card">
              <dt>Helpful</dt>
              <dd>{data.up}</dd>
            </div>
            <div className="sc-card">
              <dt>Not helpful</dt>
              <dd>{data.down}</dd>
            </div>
            <div className="sc-card">
              <dt>Helpful rate</dt>
              <dd>{rate == null ? "–" : `${rate}%`}</dd>
            </div>
          </dl>
          <section className="sc-card">
            <p className="sc-kicker">
              <i /> Latest
            </p>
            {data.recent.length === 0 ? (
              <p className="sc-muted">No ratings yet. Use 👍 / 👎 under any answer in the chat.</p>
            ) : (
              <ul className="sc-fb-list">
                {data.recent.map((r, i) => (
                  <li key={i}>
                    <span aria-label={r.vote === "up" ? "helpful" : "not helpful"}>{r.vote === "up" ? "👍" : "👎"}</span>
                    <span className="sc-fb-q">{r.question}</span>
                    <small>
                      {r.corpus} · {r.ts.replace("T", " ")}
                    </small>
                    {r.comment && <em>“{r.comment}”</em>}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </Frame>
  );
}
