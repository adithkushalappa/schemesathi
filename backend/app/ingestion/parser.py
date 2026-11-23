"""PDF -> cleaned lines tagged with page numbers.

Cleaning rules (from inspecting the corpus, see Phase 2 notes):
- "Page 2 of 5" / bare page numbers / "- 3 -"  -> dropped.
- Lines repeated on >= 60% of a doc's pages (running headers/footers) -> dropped.
- Signature block ("Yours faithfully" ... until an Annexure or end) -> dropped: names and
  designations are noise for retrieval.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF

PAGE_NO_RE = re.compile(r"^(page\s*\d+(\s*of\s*\d+)?|-?\s*\d{1,3}\s*-?)$", re.I)
SIGN_START_RE = re.compile(r"^yours\s+(faithfully|sincerely)", re.I)
ANNEX_RE = re.compile(r"^(annexure|annex|appendix|schedule)\b", re.I)


@dataclass
class Line:
    text: str
    page: int  # 1-based


def extract_pages(pdf_path: str | Path) -> list[list[str]]:
    with fitz.open(pdf_path) as doc:
        return [[ln.strip() for ln in p.get_text().splitlines()] for p in doc]


def clean(pages: list[list[str]]) -> list[Line]:
    n = len(pages)
    # Count each distinct line once per page; frequent ones are headers/footers.
    freq = Counter(ln for p in pages for ln in set(p) if ln)
    repeated = {ln for ln, c in freq.items() if n >= 3 and c / n >= 0.6}

    out: list[Line] = []
    in_signature = False
    for pno, page in enumerate(pages, start=1):
        for ln in page:
            if not ln or PAGE_NO_RE.match(ln) or ln in repeated:
                continue
            if SIGN_START_RE.match(ln):
                in_signature = True
                continue
            if in_signature and not ANNEX_RE.match(ln):
                continue
            in_signature = False
            out.append(Line(ln, pno))
    return out


def parse_pdf(pdf_path: str | Path) -> list[Line]:
    return clean(extract_pages(pdf_path))
