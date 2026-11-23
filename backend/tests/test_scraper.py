from app.ingestion.local import guess_meta
from app.ingestion.scraper import doc_id_from_url, parse_department, parse_detail, parse_listing

LISTING = """<table><tr role='row'><th>Date</th><th>Title</th></tr>
<tr role='row' class='odd'><td>Nov 05, 2026</td>
<td><a href="https://www.sebi.gov.in/legal/circulars/nov-2026/review-of-x_105618.html"
 title="Review of X" class="points"> Review of X</a></td></tr></table>"""

DETAIL = """<span>Circular No.:  </span>
<span>HO/19/34/11(6)2026-AFD-POD1/I/25244/ 2026</span>
<iframe src='../../../web/?file=https://www.sebi.gov.in/sebi_data/attachdocs/nov-2026/1793874966416.pdf'>"""


def test_parse_listing():
    rows = parse_listing(LISTING)
    assert rows == [
        {
            "date": "2026-11-05",
            "title": "Review of X",
            "url": "https://www.sebi.gov.in/legal/circulars/nov-2026/review-of-x_105618.html",
        }
    ]
    assert doc_id_from_url(rows[0]["url"]) == "105618"


def test_parse_detail_and_department():
    no, pdf = parse_detail(DETAIL)
    assert no == "HO/19/34/11(6)2026-AFD-POD1/I/25244/ 2026"
    assert pdf == "https://www.sebi.gov.in/sebi_data/attachdocs/nov-2026/1793874966416.pdf"
    assert parse_department(no) == "AFD"
    assert parse_department("SEBI/HO/MRD/MRD-PoD-1/P/CIR/2024/12") == "MRD"
    assert parse_detail("<p>nothing</p>") == ("", None)


def test_guess_meta_local():
    no, date = guess_meta("CIRCULAR\nSEBI/HO/CFD/PoD-2/P/CIR/2024/7\nJanuary 05, 2024\nTo all")
    assert no == "SEBI/HO/CFD/PoD-2/P/CIR/2024/7"
    assert date == "2024-01-05"


def test_edge_cases_seen_live():
    assert parse_department("HO/53/12/13(2)2026-ITD5-M2IPC/I/24856/2026") == "ITD"
    _, pdf = parse_detail(
        "<iframe src='x?file=https://www.sebi.gov.in/sebi_data/attachdocs/a/1.PDF'>"
    )
    assert pdf == "https://www.sebi.gov.in/sebi_data/attachdocs/a/1.PDF"
