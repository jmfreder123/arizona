#!/usr/bin/env python3
"""
Arizona School Superintendent Scraper
======================================
Usage:
    python main.py                  # full run
    python main.py --limit 5       # test with 5 districts
    python main.py --resume        # resume after interruption
    python main.py --no-search     # skip web searches (faster)
"""

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

import pandas as pd
from tqdm import tqdm

from analyzer import BioAnalyzer
from config import Config
from districts import get_arizona_districts
from exporter import DataExporter
from scraper import DistrictScraper
from searcher import WebSearcher


def _setup_logging(log_file: str) -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(
        level=logging.INFO, format=fmt,
        handlers=[logging.FileHandler(log_file, encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
    )


logger = logging.getLogger(__name__)


def process_district(district, scraper, searcher, analyzer, do_search) -> Dict:
    record: Dict = {
        "School District": district["name"],
        "School District Website": district.get("website", ""),
        "Current Superintendent": "", "Hire Date": "", "Gender": "",
        "Email or Phone": "", "Prior Superintendent Experience": "",
        "Prior District Administration Experience": "",
        "Prior Principal Experience": "", "Internal vs External Hire": "",
        "Advanced Degree": "", "Public Profile": "", "Notes": "",
    }

    website = record["School District Website"]
    if not website and do_search:
        logger.info(f"  Searching for district website …")
        website = searcher.find_district_website(district["name"])
        record["School District Website"] = website or ""

    if not website:
        record["Notes"] = "No website found"
        return record

    logger.info(f"  Scraping {website} …")
    supt_data = scraper.get_superintendent_info(website)

    bio_text = ""
    if supt_data:
        record["Current Superintendent"] = supt_data.get("name") or ""
        record["Email or Phone"] = supt_data.get("contact") or ""
        record["Hire Date"] = supt_data.get("hire_date") or ""
        bio_text = supt_data.get("bio") or ""
        profile_url = supt_data.get("profile_url") or ""
    else:
        profile_url = ""

    superintendent_name = record["Current Superintendent"]
    linkedin_url: Optional[str] = None

    if do_search and superintendent_name:
        logger.info(f"  Searching LinkedIn for {superintendent_name} …")
        linkedin_url = searcher.find_linkedin_profile(superintendent_name, district["name"])
        if not bio_text or not record["Hire Date"]:
            logger.info(f"  Searching for hire announcement …")
            news_text = searcher.find_hire_announcement(superintendent_name, district["name"])
            bio_text = bio_text or news_text

    parts: List[str] = []
    if linkedin_url:
        parts.append(linkedin_url)
    if profile_url and profile_url != linkedin_url:
        parts.append(profile_url)
    record["Public Profile"] = " | ".join(parts)

    if bio_text or superintendent_name:
        analysis = analyzer.analyze(bio_text=bio_text, name=superintendent_name,
                                    district_name=district["name"])
        if not record["Gender"]:
            record["Gender"] = analysis.get("gender", "")
        if not record["Hire Date"]:
            record["Hire Date"] = analysis.get("hire_date", "")
        record["Prior Superintendent Experience"] = analysis.get("prior_superintendent", "")
        record["Prior District Administration Experience"] = analysis.get("prior_district_admin", "")
        record["Prior Principal Experience"] = analysis.get("prior_principal", "")
        record["Internal vs External Hire"] = analysis.get("internal_external", "")
        record["Advanced Degree"] = analysis.get("advanced_degree", "")

    return record


def parse_args():
    p = argparse.ArgumentParser(description="Scrape Arizona school district superintendent information.")
    p.add_argument("--output", default="az_superintendents.xlsx")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--delay", type=float, default=2.0)
    p.add_argument("--no-search", action="store_true")
    p.add_argument("--refresh-districts", action="store_true")
    return p.parse_args()


def main():
    args = parse_args()
    config = Config()
    config.REQUEST_DELAY = args.delay
    _setup_logging(config.LOG_FILE)

    logger.info("=" * 65)
    logger.info("  Arizona School Superintendent Scraper")
    logger.info("=" * 65)
    if config.USE_AI_ANALYSIS:
        logger.info("  AI analysis: ENABLED (Claude claude-opus-4-6)")
    else:
        logger.info("  AI analysis: disabled (set ANTHROPIC_API_KEY to enable)")

    scraper = DistrictScraper(config)
    searcher = WebSearcher(config)
    analyzer = BioAnalyzer(config)
    exporter = DataExporter()
    do_search = not args.no_search

    logger.info("\nLoading Arizona school districts …")
    districts = get_arizona_districts(force_refresh=args.refresh_districts)
    if args.limit:
        districts = districts[: args.limit]
    logger.info(f"  {len(districts)} districts to process.\n")

    progress_path = Path(config.PROGRESS_FILE)
    processed_names: Set[str] = set()
    results: List[Dict] = []

    if args.resume and progress_path.exists():
        existing = pd.read_csv(progress_path)
        processed_names = set(existing["School District"].dropna())
        results = existing.to_dict("records")
        logger.info(f"Resuming — {len(processed_names)} districts already processed.\n")

    with tqdm(districts, desc="Districts", unit="district") as pbar:
        for district in pbar:
            name = district["name"]
            pbar.set_description(name[:45])
            if name in processed_names:
                continue
            logger.info(f"\nProcessing: {name}")
            try:
                record = process_district(district, scraper, searcher, analyzer, do_search)
            except Exception as exc:
                logger.error(f"  Unhandled error: {exc}", exc_info=True)
                record = {"School District": name,
                          "School District Website": district.get("website", ""),
                          "Notes": f"Error: {exc}"}
            results.append(record)
            pd.DataFrame(results).to_csv(progress_path, index=False)
            time.sleep(config.REQUEST_DELAY)

    output_path = Path(args.output)
    exporter.to_excel(results, output_path)
    exporter.to_csv(results, output_path.with_suffix(".csv"))

    logger.info("\n" + "=" * 65)
    logger.info(f"  Done!  {len(results)} districts processed.")
    logger.info(f"  Excel → {output_path}")
    logger.info(f"  CSV   → {output_path.with_suffix('.csv')}")


if __name__ == "__main__":
    main()
