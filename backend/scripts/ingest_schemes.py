"""Download official government welfare-scheme documents into the `schemes` corpus.

    python backend/scripts/ingest_schemes.py
-> data/schemes/raw/*.pdf + data/schemes/metadata.jsonl (same schema as SEBI circulars)
Then: python backend/scripts/chunk.py --corpus schemes && build_index.py --corpus schemes
"""

import hashlib
import json
import ssl
import sys
import time
from dataclasses import asdict
from pathlib import Path

import fitz  # PyMuPDF
import httpx
import truststore

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.ingestion.scraper import CircularMeta  # noqa: E402

# (scheme, document title, official URL). All on government domains.
SOURCES = [
    (
        "PM-KISAN",
        "PM-KISAN Revised Operational Guidelines",
        "https://pmkisan.gov.in/Documents/RevisedPM-KISANOperationalGuidelines(English).pdf",
    ),
    (
        "PM-KISAN",
        "PM-KISAN Frequently Asked Questions",
        "https://fw.pmkisan.gov.in/Documents/FAQPMKISAN.pdf",
    ),
    (
        "PM-KMY",
        "Pradhan Mantri Kisan Maandhan Yojana Operational Guidelines",
        "https://pmkisan.gov.in/Documents/PM-KMY - Operational Guidelines.pdf",
    ),
    (
        "APY",
        "Atal Pension Yojana factsheet (PIB, 2025)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/may/doc202558551701.pdf",
    ),
    (
        "PMJJBY",
        "PMJJBY factsheet (PIB, 2025)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/may/doc202558551501.pdf",
    ),
    (
        "PMSBY",
        "PMSBY factsheet (PIB, 2025)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/may/doc202558551401.pdf",
    ),
    (
        "PMAY-U",
        "PMAY-Urban 2.0 Operational Guidelines",
        "https://pmaymis.gov.in/PMAYMIS2_2024/Operational-Guidelines-of-PMAY-U-2.pdf",
    ),
    (
        "PMAY",
        "Pradhan Mantri Awas Yojana booklet (PIB)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2021/sep/PMAY%20Eng.pdf",
    ),
    (
        "PMUY",
        "PM Ujjwala Yojana SoP for additional connections (2023)",
        "https://mopng.gov.in/files/marketing/lpg/75L-PMUY-SoP-10102023-(1).pdf",
    ),
    (
        "PMUY",
        "PM Ujjwala Yojana booklet (PIB)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2021/oct/doc202110101.pdf",
    ),
    (
        "NSAP",
        "National Social Assistance Programme Guidelines",
        "https://ssepd.odisha.gov.in/sites/default/files/2024-04/Guideline%20on%20National%20Social%20Assistance%20Programme%20-%20NSAP.pdf",
    ),
    (
        "Stand-Up India",
        "Stand-Up India factsheet (PIB, 2022)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2022/apr/doc20224535601.pdf",
    ),
    (
        "Stand-Up India",
        "Stand-Up India FAQ (PIB, 2022)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2022/apr/doc20224535701.pdf",
    ),
    (
        "MGNREGA",
        "NREGA Operational Guidelines 2008",
        "https://ncst.nic.in/uploads-dev/important_reports/The%20Narega%202005,%20Operational%20Guidelines%202008,%20Min.%20of%20Rural%20Dev.pdf",
    ),
    (
        "APY",
        "Atal Pension Yojana Subscriber Information Brochure (PFRDA)",
        "https://www.pfrda.org.in/documents/33652/307349/APY Subscriber Information Brochure English",  # noqa: E501
    ),
    (
        "SSY",
        "Sukanya Samriddhi Account factsheet (PIB, 2022)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2022/jan/doc20221207101.pdf",
    ),
    (
        "PM-JAY",
        "AB PM-JAY Beneficiary Identification Guidelines",
        "https://cdnbbsr.s3waas.gov.in/s3169779d3852b32ce8b1a1724dbf5217d/uploads/2022/05/2022051092.pdf",
    ),
    (
        "PM-JAY",
        "AB PM-JAY guidelines for senior citizens aged 70+ (2024)",
        "https://cdnbbsr.s3waas.gov.in/s3169779d3852b32ce8b1a1724dbf5217d/uploads/2024/11/20241104222942183.pdf",
    ),
    (
        "PM-Vishwakarma",
        "PM Vishwakarma factsheet (PIB, 2023)",
        "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2023/sep/doc2023918253401.pdf",
    ),
]


def main() -> None:
    root = settings.corpus_dir("schemes")
    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    meta_path = root / "metadata.jsonl"
    done = (
        {json.loads(x)["pdf_url"] for x in meta_path.open(encoding="utf-8")}
        if meta_path.exists()
        else set()
    )
    # OS-native verification (fetches missing intermediates; several gov.in servers omit them)
    http = httpx.Client(
        headers={"User-Agent": settings.scrape_user_agent},
        timeout=60,
        follow_redirects=True,
        verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
    )
    ok = failed = 0
    with meta_path.open("a", encoding="utf-8") as out:
        for scheme, title, url in SOURCES:
            if url in done:
                continue
            try:
                r = http.get(url)
                r.raise_for_status()
                if not r.content.startswith(b"%PDF"):
                    raise ValueError(f"not a PDF ({r.headers.get('content-type')})")
                fitz.open(stream=r.content, filetype="pdf").close()  # reject corrupt files
            except Exception as e:
                print(f"FAIL {scheme}: {title}: {e}")
                failed += 1
                continue
            doc_id = "sch-" + hashlib.sha1(r.content).hexdigest()[:12]
            dest = raw / f"{doc_id}.pdf"
            dest.write_bytes(r.content)
            meta = CircularMeta(
                doc_id=doc_id,
                title=title,
                circular_no="",
                date="",
                department=scheme,
                source_url=url,
                pdf_url=url,
                pdf_path=dest.as_posix(),
            )
            out.write(json.dumps(asdict(meta), ensure_ascii=False) + "\n")
            print(f"ok   {scheme}: {title} ({len(r.content) // 1024} KB)")
            ok += 1
            time.sleep(1)  # polite
    print(f"downloaded {ok}, failed {failed} -> {meta_path}")


if __name__ == "__main__":
    main()
