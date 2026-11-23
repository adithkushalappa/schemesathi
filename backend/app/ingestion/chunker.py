"""Two chunkers so evaluation can compare them.

structure_chunks: SEBI circulars are numbered ("1.", "3.2.", "5.2.3."). We cut the text into
  "units" at those markers, then greedily pack consecutive units of the SAME top-level
  section into chunks up to MAX_TOKENS. A unit larger than that is split recursively on
  sub-clause markers "(a)", then sentence ends, then whitespace, with ~15% overlap.
  Docs with too few markers fall back to the recursive splitter over the whole text.
naive_chunks: fixed windows of words with the same overlap, ignoring structure.

Size: ~400 tokens. The spec allows 400-600, but bge-small and bge-reranker both truncate at
512 tokens (reranker input = query + passage), so the low end keeps whole chunks visible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.ingestion.parser import Line

MAX_TOKENS = 400
MIN_TOKENS = 200
OVERLAP = 0.15
MIN_MARKERS = 3

# "3." / "3.2." / "5.2.3. text" / "4.1 text". Each number group <= 2 digits so years,
# amounts ("2026.", "500.") are not mistaken for paragraph numbers.
MARKER_RE = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)\.(?:\s+|$)(.*)|^(\d{1,2}(?:\.\d{1,2})+)\s+(.*)")
SEPARATORS = [r"\s+(?=\([a-z]{1,4}\)\s)", r"(?<=[.;:])\s+", r"\s+"]


def n_tokens(text: str) -> int:
    # ponytail: word-count estimate (~1.3 tokens/word for legal English); swap for the
    # model tokenizer if chunk sizes ever need to be exact.
    return round(len(text.split()) * 1.3)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    circular_no: str
    date: str
    department: str
    section: str
    pages: list[int]
    source_url: str
    text: str
    n_tokens: int = 0


@dataclass
class _Unit:
    number: str  # "" for preamble
    lines: list[Line] = field(default_factory=list)

    @property
    def top(self) -> str:
        return self.number.split(".")[0]

    @property
    def text(self) -> str:
        return " ".join(ln.text for ln in self.lines)

    @property
    def pages(self) -> list[int]:
        return sorted({ln.page for ln in self.lines})


# ---------- recursive splitter ----------


def recursive_split(
    text: str, max_tokens: int = MAX_TOKENS, overlap: float = OVERLAP, level: int = 0
) -> list[str]:
    if n_tokens(text) <= max_tokens:
        return [text]
    if level >= len(SEPARATORS):
        return [text]
    pieces = [p for p in re.split(SEPARATORS[level], text) if p.strip()]
    if len(pieces) == 1:
        return recursive_split(text, max_tokens, overlap, level + 1)
    # Pieces still too big get split further before packing.
    small: list[str] = []
    for p in pieces:
        small.extend(recursive_split(p, max_tokens, overlap, level + 1))
    joiner = " "
    out: list[str] = []
    window: list[str] = []
    for p in small:
        if window and n_tokens(joiner.join(window + [p])) > max_tokens:
            out.append(joiner.join(window))
            # Carry the tail of the previous window forward as overlap.
            carry: list[str] = []
            for q in reversed(window):
                if n_tokens(joiner.join([q] + carry)) > max_tokens * overlap:
                    break
                carry.insert(0, q)
            window = carry
        window.append(p)
    if window:
        out.append(joiner.join(window))
    return out


# ---------- structure-aware ----------


def _units(lines: list[Line]) -> list[_Unit]:
    units = [_Unit("")]
    for ln in lines:
        m = MARKER_RE.match(ln.text)
        if m:
            number = m.group(1) or m.group(3)
            rest = (m.group(2) if m.group(1) else m.group(4)) or ""
            units.append(_Unit(number))
            if rest.strip():
                units[-1].lines.append(Line(rest.strip(), ln.page))
        else:
            units[-1].lines.append(ln)
    return [u for u in units if u.lines]


def _heading(unit: _Unit) -> str:
    """Top-level paras often start with a short title line: '3.' / 'Manager led accreditation'."""
    first = unit.lines[0].text
    if "." not in unit.number and len(first.split()) <= 10 and not first.endswith((".", ",", ";")):
        return first
    return ""


def structure_chunks(lines: list[Line], meta: dict) -> list[Chunk]:
    units = _units(lines)
    if sum(1 for u in units if u.number) < MIN_MARKERS:
        return _fallback(lines, meta, "s")

    headings: dict[str, str] = {}
    for u in units:
        if u.number and "." not in u.number and (h := _heading(u)):
            headings[u.top] = h

    # Group consecutive units by top-level section, then pack within the group.
    groups: list[list[_Unit]] = []
    for u in units:
        if groups and groups[-1][0].top == u.top:
            groups[-1].append(u)
        else:
            groups.append([u])

    pieces: list[tuple[str, list[int], str]] = []  # (text, pages, section label)
    for g in groups:
        top = g[0].top
        name = "Preamble" if not top else f"{top}. {headings.get(top, '')}".strip()
        batch: list[_Unit] = []

        def flush(batch: list[_Unit], name: str = name) -> None:
            if not batch:
                return
            nums = [u.number for u in batch if u.number]
            rng = f" (paras {nums[0]}-{nums[-1]})" if len(nums) > 1 else ""
            text = " ".join(f"{u.number}. {u.text}" if u.number else u.text for u in batch)
            pages = sorted({p for u in batch for p in u.pages})
            pieces.append((text, pages, name + rng))

        for u in g:
            utext = f"{u.number}. {u.text}" if u.number else u.text
            if n_tokens(utext) > MAX_TOKENS:
                flush(batch)
                batch = []
                # ponytail: sub-splits inherit the whole unit's page list, not per-piece pages.
                label = f"{name} (para {u.number})" if u.number else name
                pieces.extend((t, u.pages, label) for t in recursive_split(utext))
                continue
            cur = " ".join(x.text for x in batch)
            if batch and n_tokens(cur + " " + utext) > MAX_TOKENS:
                flush(batch)
                batch = []
            batch.append(u)
        flush(batch)

    # Many sections are one or two sentences. Merge neighbours while the running chunk is
    # under MIN_TOKENS so retrieval units are not 10-word fragments; a section boundary is
    # still the only place a merge can happen.
    merged: list[tuple[str, list[int], str]] = []
    for text, pages, sec in pieces:
        if merged:
            mt, mp, ms = merged[-1]
            if n_tokens(mt) < MIN_TOKENS and n_tokens(mt + " " + text) <= MAX_TOKENS:
                merged[-1] = (mt + " " + text, sorted(set(mp) | set(pages)), f"{ms}; {sec}")
                continue
        merged.append((text, pages, sec))
    return [_make(meta, "s", i, sec, pages, text) for i, (text, pages, sec) in enumerate(merged)]


def _fallback(lines: list[Line], meta: dict, tag: str) -> list[Chunk]:
    text = " ".join(ln.text for ln in lines)
    pages = sorted({ln.page for ln in lines})
    return [_make(meta, tag, i, "", pages, t) for i, t in enumerate(recursive_split(text))]


# ---------- naive ----------


def naive_chunks(
    lines: list[Line], meta: dict, size: int = MAX_TOKENS, overlap: float = OVERLAP
) -> list[Chunk]:
    words = [(w, ln.page) for ln in lines for w in ln.text.split()]
    win = round(size / 1.3)  # tokens -> words, same estimate as n_tokens
    step = max(1, round(win * (1 - overlap)))
    out = []
    for i, start in enumerate(range(0, max(len(words), 1), step)):
        part = words[start : start + win]
        if not part:
            break
        out.append(
            _make(meta, "n", i, "", sorted({p for _, p in part}), " ".join(w for w, _ in part))
        )
        if start + win >= len(words):
            break
    return out


def _make(meta: dict, tag: str, i: int, section: str, pages: list[int], text: str) -> Chunk:
    return Chunk(
        chunk_id=f"{meta['doc_id']}-{tag}{i:03d}",
        doc_id=meta["doc_id"],
        title=meta["title"],
        circular_no=meta["circular_no"],
        date=meta["date"],
        department=meta["department"],
        section=section,
        pages=pages,
        source_url=meta["source_url"] or meta.get("pdf_url", ""),
        text=text,
        n_tokens=n_tokens(text),
    )
