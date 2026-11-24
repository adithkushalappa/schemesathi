import evalData from "../data/eval.json";

type Row = { config: string; variant: string; "recall@5": number; "recall@10": number; mrr: number };
type Gen = Record<string, number | string | null> & { config: string; model: string };

const STEPS = [
  ["Question", "max 500 chars, rate-limited per IP"],
  ["BM25 + Dense", "bm25s keyword index and bge-small vectors in Qdrant, top-50 each"],
  ["RRF fusion", "rank-based merge, k = 60"],
  ["Cross-encoder", "bge-reranker-base rescoring top-30 → top-5"],
  ["Relevance gate", "low top score → “not found”, no LLM call"],
  ["Gemini", "answers only from the 5 passages, cites [n]"],
  ["Citation check", "invalid [n] stripped before display"],
];

export default function About() {
  const retrieval = evalData.retrieval as Row[];
  const gen = (evalData.generation as Gen[])[0];
  return (
    <section id="about" className="space-y-6 border-t border-line pt-8">
      <h2 className="text-lg font-semibold">How it works</h2>
      <ol className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-stretch">
        {STEPS.map(([t, d], i) => (
          <li key={t} className="flex items-center gap-2 sm:basis-[calc(25%-0.5rem)]">
            <div className="flex-1 rounded-lg border border-line bg-panel p-3">
              <p className="text-sm font-medium">
                <span className="mr-1 text-accent">{i + 1}.</span>
                {t}
              </p>
              <p className="text-xs text-muted">{d}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="text-sm text-muted">
        Chunking follows each document&apos;s own numbered paragraphs (1., 3.2., 5.2.3.) instead of
        fixed windows, so a retrieved passage is a whole provision with its section heading.
        Every number below comes from <code>backend/scripts/run_eval.py</code>.
      </p>

      <h2 className="text-lg font-semibold">Evaluation (SEBI corpus; the schemes corpus is not evaluated yet)</h2>
      {retrieval.length === 0 ? (
        <p className="text-sm text-muted">Evaluation has not been run yet.</p>
      ) : (
        <>
          <p className="text-xs text-muted">
            {evalData.n_questions} questions ({evalData.question_set}), {evalData.generated}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead className="text-left text-muted">
                <tr>
                  <th className="py-1 pr-3 font-normal">Config</th>
                  <th className="pr-3 font-normal">Chunking</th>
                  <th className="pr-3 font-normal">Recall@5</th>
                  <th className="pr-3 font-normal">Recall@10</th>
                  <th className="font-normal">MRR</th>
                </tr>
              </thead>
              <tbody>
                {retrieval.map((r) => (
                  <tr key={r.config + r.variant} className="border-t border-line">
                    <td className="py-1 pr-3">{r.config}</td>
                    <td className="pr-3">{r.variant}</td>
                    <td className="pr-3">{r["recall@5"].toFixed(3)}</td>
                    <td className="pr-3">{r["recall@10"].toFixed(3)}</td>
                    <td>{r.mrr.toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {gen && (
            <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
              {(
                [
                  ["Faithfulness", gen.faithfulness],
                  ["Answer relevancy", gen.answer_relevancy],
                  ["Context precision", gen.context_precision],
                  ["Refusal accuracy", gen.refusal_accuracy],
                ] as const
              )
                .filter(([, v]) => typeof v === "number")
                .map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-line bg-panel p-3">
                    <dt className="text-xs text-muted">{k}</dt>
                    <dd className="text-lg font-semibold">{(v as number).toFixed(3)}</dd>
                  </div>
                ))}
            </dl>
          )}
        </>
      )}
    </section>
  );
}
