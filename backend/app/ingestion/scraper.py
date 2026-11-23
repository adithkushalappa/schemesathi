"""SEBI circulars scraper.

How the site works (probed 2026-11-22):
- Listing page (GET) renders page 0 of the circulars table, 25 rows per page.
- Further pages come from an AJAX POST to getnewslistinfo.jsp with `doDirect=<page index>`.
  The site's WAF blocks that POST unless it carries the session cookie from the listing page
  and a Referer, so we keep one httpx.Client (cookie jar) and send browser-like headers.
- Each row links to a detail page holding the circular number and the PDF (usually inside
  an <iframe src='../../../web/?file=<pdf url>'>).
"""

from __future__ import annotations

import json
import random
import re
import time
import urllib.robotparser
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

BASE = "https://www.sebi.gov.in"
LISTING_URL = f"{BASE}/sebiweb/home/HomeAction.do?doListing=yes&sid=1&ssid=7&smid=0"
AJAX_URL = f"{BASE}/sebiweb/ajax/home/getnewslistinfo.jsp"

# SEBI department codes as they appear inside circular numbers,
# e.g. "SEBI/HO/MRD/MRD-PoD-1/P/CIR/2024/12" -> MRD.
DEPARTMENTS = {
    "AFD",
    "CDMRD",
    "CFD",
    "DDHS",
    "DEPA",
    "DOS",
    "EFD",
    "IMD",
    "ISD",
    "ITD",
    "IVD",
    "LAD",
    "MIRSD",
    "MRD",
    "MSD",
    "OIAE",
    "OSD",
    "SED",
    "GSD",
    "HRD",
    "NIC",
}


@dataclass
class CircularMeta:
    doc_id: str
    title: str
    circular_no: str
    date: str  # ISO yyyy-mm-dd
    department: str
    source_url: str  # human-readable detail page (what we cite)
    pdf_url: str
    pdf_path: str


# ---------- pure parsing helpers (unit-tested, no network) ----------


def parse_listing(html: str) -> list[dict[str, str]]:
    """Return [{date, title, url}] rows from a listing page or AJAX fragment."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        a = tr.find("a", href=True)
        if len(tds) < 2 or a is None or "/legal/circulars/" not in a["href"]:
            continue
        date = datetime.strptime(tds[0].get_text(strip=True), "%b %d, %Y").date().isoformat()
        rows.append(
            {"date": date, "title": a.get("title") or a.get_text(strip=True), "url": a["href"]}
        )
    return rows


def doc_id_from_url(url: str) -> str:
    """Detail URLs end in _<numeric id>.html — a stable id across reruns."""
    m = re.search(r"_(\d+)\.html$", url)
    return m.group(1) if m else re.sub(r"\W+", "-", url)[-40:]


def parse_detail(html: str) -> tuple[str, str | None]:
    """Return (circular_no, pdf_url or None) from a circular detail page."""
    m = re.search(r"Circular No\.?:\s*</span>\s*<span>([^<]*)</span>", html)
    circular_no = " ".join(m.group(1).split()) if m else ""
    pdf = re.search(  # extension is sometimes ".PDF"
        r"https?://www\.sebi\.gov\.in/sebi_data/attachdocs/[^'\"\s]+?\.pdf", html, re.I
    )
    return circular_no, pdf.group(0) if pdf else None


def parse_department(circular_no: str) -> str:
    for token in re.split(r"[/\-\s()]+", circular_no.upper()):
        code = token.rstrip("0123456789")  # "ITD5" -> "ITD"
        if code in DEPARTMENTS:
            return code
    return ""


# ---------- network ----------


class SebiScraper:
    def __init__(
        self,
        raw_dir: Path,
        metadata_path: Path,
        user_agent: str,
        delay: tuple[float, float] = (1.0, 2.0),
    ) -> None:
        self.raw_dir = raw_dir
        self.metadata_path = metadata_path
        self.delay = delay
        self.client = httpx.Client(
            headers={"User-Agent": user_agent}, timeout=60, follow_redirects=True
        )
        self.robots = urllib.robotparser.RobotFileParser(f"{BASE}/robots.txt")
        self.robots.read()
        self.user_agent = user_agent

    def _request(self, method: str, url: str, **kw) -> httpx.Response:
        if not self.robots.can_fetch(self.user_agent, url):
            raise PermissionError(f"robots.txt disallows {url}")
        for attempt in range(3):
            time.sleep(random.uniform(*self.delay) * (attempt * 4 + 1))  # polite + backoff
            try:
                r = self.client.request(method, url, **kw)
                r.raise_for_status()
                break
            except httpx.TransportError:  # SEBI sometimes drops connections mid-response
                if attempt == 2:
                    raise
        if "Unauthorized Request Blocked" in r.text[:2000]:
            raise RuntimeError(f"SEBI WAF blocked {url}")
        return r

    def iter_listing(self) -> Iterator[dict[str, str]]:
        yield from parse_listing(self._request("GET", LISTING_URL).text)
        page = 1
        while True:
            form = {
                "nextValue": "1",
                "next": "n",
                "search": "",
                "fromDate": "",
                "toDate": "",
                "fromYear": "",
                "toYear": "",
                "deptId": "-1",
                "sid": "1",
                "ssid": "7",
                "smid": "0",
                "ssidhidden": "7",
                "intmid": "-1",
                "sText": "Legal",
                "ssText": "Circulars",
                "smText": "",
                "doDirect": str(page),
            }
            html = self._request(
                "POST",
                AJAX_URL,
                data=form,
                headers={
                    "Referer": LISTING_URL,
                    "Origin": BASE,
                    "X-Requested-With": "XMLHttpRequest",
                },
            ).text
            rows = parse_listing(html)
            if not rows:
                return
            yield from rows
            page += 1

    def _load_done(self) -> dict[str, dict]:
        if not self.metadata_path.exists():
            return {}
        with self.metadata_path.open(encoding="utf-8") as f:
            return {(d := json.loads(line))["doc_id"]: d for line in f if line.strip()}

    def run(self, limit: int) -> int:
        """Collect `limit` circulars (already-cached ones count). Returns number newly added."""
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        done = self._load_done()
        added = 0
        have = len(done)
        with self.metadata_path.open("a", encoding="utf-8") as out:
            for row in self.iter_listing():
                if have >= limit:
                    break
                doc_id = doc_id_from_url(row["url"])
                if doc_id in done:
                    continue  # cached: no detail or PDF request on rerun
                try:
                    circular_no, pdf_url = parse_detail(self._request("GET", row["url"]).text)
                    if not pdf_url:
                        print(f"  skip (no PDF): {row['title'][:70]}")
                        continue
                    pdf_path = self.raw_dir / f"{doc_id}.pdf"
                    if not pdf_path.exists():
                        pdf_path.write_bytes(self._request("GET", pdf_url).content)
                except (httpx.HTTPError, RuntimeError) as e:
                    print(f"  error {row['url']}: {e}")
                    continue
                meta = CircularMeta(
                    doc_id=doc_id,
                    title=row["title"],
                    circular_no=circular_no,
                    date=row["date"],
                    department=parse_department(circular_no),
                    source_url=row["url"],
                    pdf_url=pdf_url,
                    pdf_path=pdf_path.as_posix(),
                )
                out.write(json.dumps(asdict(meta), ensure_ascii=False) + "\n")
                out.flush()  # crash-safe: progress survives an interrupted run
                done[doc_id] = asdict(meta)
                added += 1
                have += 1
                print(f"  [{have}/{limit}] {row['date']} {row['title'][:70]}")
        return added
