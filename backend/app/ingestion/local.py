"""Fallback: ingest any folder of PDFs dropped in manually.

Metadata is best-effort from the PDF itself: circular number and date via regex on page 1,
title from PDF metadata or the longest early line. source_url is left empty unless the user
supplies one later.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF

from app.ingestion.scraper import CircularMeta, parse_department

CIRC_NO_RE = re.compile(r"(SEBI/HO/[A-Za-z0-9/\-()_ .]+?/\d{4}/\d+|HO/[\d/()\-A-Za-z ]+?/\s?\d{4})")
DATE_RE = re.compile(r"\b([A-Z][a-z]+ \d{1,2}, \d{4})\b")


def guess_meta(text: str) -> tuple[str, str]:
    m = CIRC_NO_RE.search(text)
    circular_no = " ".join(m.group(1).split()) if m else ""
    date = ""
    for d in DATE_RE.findall(text[:2000]):
        try:
            date = datetime.strptime(d, "%B %d, %Y").date().isoformat()
            break
        except ValueError:
            continue
    return circular_no, date


def ingest_folder(src: Path, raw_dir: Path, metadata_path: Path) -> int:
    raw_dir.mkdir(parents=True, exist_ok=True)
    seen = set()
    if metadata_path.exists():
        seen = {
            json.loads(line)["doc_id"]
            for line in metadata_path.open(encoding="utf-8")
            if line.strip()
        }
    added = 0
    with metadata_path.open("a", encoding="utf-8") as out:
        for pdf in sorted(src.glob("*.pdf")):
            doc_id = "local-" + hashlib.sha1(pdf.read_bytes()).hexdigest()[:12]  # content hash
            if doc_id in seen:
                continue
            with fitz.open(pdf) as doc:
                first = doc[0].get_text() if doc.page_count else ""
                title = (doc.metadata or {}).get("title") or ""
            if not title:
                lines = [ln.strip() for ln in first.splitlines()[:40] if len(ln.strip()) > 15]
                title = max(lines, key=len) if lines else pdf.stem
            circular_no, date = guess_meta(first)
            dest = raw_dir / f"{doc_id}.pdf"
            shutil.copyfile(pdf, dest)
            meta = CircularMeta(
                doc_id=doc_id,
                title=title,
                circular_no=circular_no,
                date=date,
                department=parse_department(circular_no),
                source_url="",
                pdf_url="",
                pdf_path=dest.as_posix(),
            )
            out.write(json.dumps(asdict(meta), ensure_ascii=False) + "\n")
            seen.add(doc_id)
            added += 1
    return added
