/** Paragraphs, "- " / "1." lists, **bold** headings, and [n] citation chips. Everything else is text. */
export function renderAnswer(text: string, known: Set<number>, onCite: (n: number) => void, open: number | null) {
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
    if (/^\*{1,2}[^*]+\*{1,2}:?$/.test(line.trim())) return <h3 key={i}>{line.trim().replace(/\*/g, "").replace(/:$/, "")}</h3>;
    return <p key={i}>{inline(line, `${i}-`)}</p>;
  });
}

/** Pixel "thinking" mark: the template's spark, cells pulsing in turn. */
export function Thinking({ label }: { label?: string }) {
  const cells = [
    [3, 0], [3, 1], [2, 2], [3, 2], [4, 2], [0, 3], [1, 3], [2, 3], [3, 3], [4, 3], [5, 3], [6, 3], [2, 4], [3, 4], [4, 4], [3, 5], [3, 6],
  ];
  return (
    <span className="sc-think" role="status">
      <svg viewBox="0 0 7 7" aria-hidden="true">
        {cells.map(([x, y], i) => (
          <rect key={i} x={x + 0.08} y={y + 0.08} width={0.84} height={0.84} rx={0.12} style={{ animationDelay: `${((x + y) % 7) * 0.09}s` }} />
        ))}
      </svg>
      {label && <span>{label}</span>}
    </span>
  );
}
