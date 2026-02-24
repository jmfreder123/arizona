"""
config.py - Configuration for Arizona Superintendent Scraper
"""
import os


class Config:
    # --- Request settings ---
    REQUEST_DELAY = 2.0       # seconds between requests (be polite)
    REQUEST_TIMEOUT = 20      # seconds per request
    MAX_RETRIES = 3

    # --- Search settings ---
    SEARCH_RESULTS_LIMIT = 5  # number of search results to examine

    # --- Browser-like headers to avoid simple bot blocks ---
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
    }

    # --- Output ---
    OUTPUT_FILE = "az_superintendents.xlsx"
    PROGRESS_FILE = "scraper_progress.csv"
    LOG_FILE = "scraper.log"
    DISTRICTS_CACHE = "az_districts_cache.json"

    # --- Optional Claude AI analysis ---
    # Set ANTHROPIC_API_KEY in your environment for AI-enhanced bio parsing.
    # Without it the tool falls back to regex/keyword matching.
    ANTHROPIC_API_KEY: str = os.environ.get("ANTHROPIC_API_KEY", "")
    USE_AI_ANALYSIS: bool = bool(os.environ.get("ANTHROPIC_API_KEY", ""))
