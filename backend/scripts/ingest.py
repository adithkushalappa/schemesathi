"""Collect SEBI circulars.

python backend/scripts/ingest.py --limit 50          # scrape sebi.gov.in
python backend/scripts/ingest.py --local-dir pdfs/   # fallback: ingest a folder of PDFs
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.ingestion.local import ingest_folder  # noqa: E402
from app.ingestion.scraper import SebiScraper  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--limit",
        type=int,
        default=settings.scrape_limit,
        help="total circulars wanted (cached ones count)",
    )
    p.add_argument("--local-dir", type=Path, help="ingest PDFs from this folder instead")
    a = p.parse_args()

    if a.local_dir:
        n = ingest_folder(a.local_dir, settings.raw_dir, settings.metadata_path)
    else:
        n = SebiScraper(
            settings.raw_dir,
            settings.metadata_path,
            settings.scrape_user_agent,
            (settings.scrape_delay_min, settings.scrape_delay_max),
        ).run(a.limit)
    print(f"added {n} documents -> {settings.metadata_path}")


if __name__ == "__main__":
    main()
