from app.ingestion.chunker import (
    MAX_TOKENS,
    n_tokens,
    naive_chunks,
    recursive_split,
    structure_chunks,
)
from app.ingestion.parser import Line, clean

META = {
    "doc_id": "d1",
    "title": "T",
    "circular_no": "C",
    "date": "2026-01-01",
    "department": "AFD",
    "source_url": "u",
}

SAMPLE = """CIRCULAR
Sub: Review of the framework for Accredited Investors
1.
With an objective to ease accreditation, the regulations have been amended.
2.
The modalities are specified below.
3.
Manager led accreditation
3.1.
A Manager may determine an investor's accredited status at onboarding.
3.2.
A determination made by a Manager shall be recognised across the Group.
4.
Validity of accreditation
4.1 Accreditation shall be valid for three years.
The amount of INR 500.
"""


def lines(text: str, page: int = 1) -> list[Line]:
    return [Line(t.strip(), page) for t in text.splitlines() if t.strip()]


def test_structure_respects_sections_and_headings():
    chunks = structure_chunks(lines(SAMPLE), META)
    # Tiny sample sections all merge into one chunk; the label keeps every section name.
    assert chunks[0].section.startswith("Preamble; 1.")
    assert "3. Manager led accreditation (paras 3-3.2)" in chunks[0].section
    assert "4. Validity of accreditation" in chunks[0].section
    # "500." is an amount, not a new paragraph.
    assert "4.1. Accreditation shall be valid for three years. The amount of INR 500." in (
        chunks[0].text
    )
    assert chunks[0].chunk_id == "d1-s000"


def test_sections_not_mixed_when_large():
    big = "word " * 250
    text = f"1.\nFirst\n1.1. {big}\n2.\nSecond\n2.1. {big}"
    chunks = structure_chunks(lines(text), META)
    assert not any("1.1." in c.text and "2.1." in c.text for c in chunks)


def test_long_unit_is_split_with_overlap_and_size_cap():
    body = " ".join(f"Sentence number {i} says something regulatory." for i in range(300))
    parts = recursive_split(body)
    assert len(parts) > 1
    assert all(n_tokens(p) <= MAX_TOKENS for p in parts)
    # Overlap: the next part starts with text the previous part ended with.
    assert parts[1].split(".")[0] in parts[0]


def test_subclause_markers_preferred_over_sentences():
    body = " ".join(f"({chr(97 + i)}) clause " + "word " * 60 for i in range(10))
    parts = recursive_split(body)
    assert all(p.startswith("(") for p in parts)


def test_fallback_when_no_numbering():
    text = "Plain text without numbers. " * 200
    chunks = structure_chunks(lines(text), META)
    assert len(chunks) > 1 and all(c.section == "" for c in chunks)


def test_naive_windows_cover_all_words_and_track_pages():
    ls = lines("alpha " * 600, 1) + lines("beta " * 600, 2)
    chunks = naive_chunks(ls, META)
    joined = " ".join(c.text for c in chunks)
    assert joined.count("alpha") >= 600 and joined.count("beta") >= 600
    assert chunks[0].pages == [1] and chunks[-1].pages == [2]


def test_clean_drops_page_numbers_repeats_and_signature():
    pages = [
        ["CIRCULAR", "Real text one", "Page 1 of 3"],
        ["CIRCULAR", "Real text two", "2"],
        ["CIRCULAR", "Yours faithfully", "A Person", "General Manager", "Annexure A", "Table"],
    ]
    out = [ln.text for ln in clean(pages)]
    assert out == ["Real text one", "Real text two", "Annexure A", "Table"]
