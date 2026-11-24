"use client";

import { useRouter } from "next/navigation";
import Frame from "../../components/Frame";
import { PixelIcon } from "../../components/ui/mosaic-prompt-template";
import { docUrl } from "../../lib/api";
import { handOff } from "../../lib/handoff";
import { SCHEMES, docsFor, overviewQuestion } from "../../data/schemes";

export default function SchemesPage() {
  const router = useRouter();
  return (
    <Frame title="Schemes" lede={`${SCHEMES.length} central schemes, answered from ${20} official documents. Pick one to ask about it, or open its source documents.`}>
      <ul className="sc-grid">
        {SCHEMES.map((s) => {
          const docs = docsFor(s.id);
          return (
            <li key={s.id} className="sc-scheme">
              <div className="sc-scheme-top">
                <PixelIcon name={s.icon} />
                <h2>{s.name}</h2>
              </div>
              <p className="sc-scheme-short">{s.short}</p>
              <p className="sc-scheme-for">
                <span>For</span> {s.forWhom}
              </p>
              {docs.length > 0 && (
                <ul className="sc-scheme-docs" aria-label={`${s.name} documents`}>
                  {docs.map((d) => (
                    <li key={d.doc_id}>
                      <a href={docUrl("schemes", d.doc_id)} target="_blank" rel="noopener noreferrer">
                        {d.title} ↗
                      </a>
                    </li>
                  ))}
                </ul>
              )}
              <div className="sc-scheme-actions">
                <button
                  className="sc-solid"
                  onClick={() => {
                    handOff({ q: overviewQuestion(s), corpus: "schemes" });
                    router.push("/chat");
                  }}
                >
                  Ask about it
                </button>
                <button className="sc-ghost" onClick={() => router.push(`/compare?a=${encodeURIComponent(s.id)}`)}>
                  Compare
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </Frame>
  );
}
