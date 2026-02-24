"""
searcher.py - Web search helpers using DuckDuckGo (no API key required).
"""

import logging
import re
import time
from typing import Optional

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

try:
    # Package was renamed from duckduckgo-search to ddgs
    from ddgs import DDGS
    _DDGS_AVAILABLE = True
except ImportError:
    try:
        from duckduckgo_search import DDGS  # type: ignore[no-redef]
        _DDGS_AVAILABLE = True
    except ImportError:
        _DDGS_AVAILABLE = False
        logger.warning("ddgs package not installed – web search disabled. Run: pip install ddgs")


class WebSearcher:
    def __init__(self, config):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update(config.HEADERS)
        self._ddgs = DDGS() if _DDGS_AVAILABLE else None

    def find_district_website(self, district_name: str) -> Optional[str]:
        query = f'"{district_name}" Arizona school district official site'
        results = self._search(query, max_results=5)
        for r in results:
            url = r.get("href", "")
            if re.search(r"\.(org|us|net|k12\.az\.us)", url) and not self._is_social(url):
                return url
        for r in results:
            url = r.get("href", "")
            if url and not self._is_social(url):
                return url
        return None

    def find_linkedin_profile(self, superintendent_name: str, district_name: str) -> Optional[str]:
        """
        Search for a superintendent's LinkedIn profile URL.
        Returns the URL only — profile content is NOT scraped (LinkedIn ToS).
        """
        query = (
            f'site:linkedin.com/in "{superintendent_name}" '
            f'superintendent "{district_name}" Arizona'
        )
        results = self._search(query, max_results=5)
        for r in results:
            url = r.get("href", "")
            if "linkedin.com/in/" in url:
                return self._clean_linkedin_url(url)

        query2 = f'site:linkedin.com/in "{superintendent_name}" superintendent Arizona'
        for r in self._search(query2, max_results=3):
            url = r.get("href", "")
            if "linkedin.com/in/" in url:
                return self._clean_linkedin_url(url)
        return None

    def find_hire_announcement(self, superintendent_name: str, district_name: str) -> str:
        query = (
            f'"{superintendent_name}" superintendent "{district_name}" '
            f'Arizona hired appointed biography'
        )
        results = self._search(query, max_results=5)
        for r in results:
            url = r.get("href", "")
            if not url or self._is_social(url) or "linkedin.com" in url:
                continue
            text = self._fetch_text(url)
            if text and len(text) > 200:
                return text[:4000]
        return ""

    def _search(self, query: str, max_results: int = 5):
        if not self._ddgs:
            return []
        try:
            time.sleep(self.config.REQUEST_DELAY * 0.5)
            results = list(self._ddgs.text(query, max_results=max_results))
            return results
        except Exception as exc:
            logger.debug(f"  DDG search error for '{query}': {exc}")
            return []

    def _fetch_text(self, url: str) -> str:
        try:
            resp = self.session.get(url, timeout=self.config.REQUEST_TIMEOUT)
            if resp.status_code != 200:
                return ""
            soup = BeautifulSoup(resp.text, "lxml")
            for tag in soup(["script", "style", "nav", "footer"]):
                tag.decompose()
            return soup.get_text(" ", strip=True)
        except Exception as exc:
            logger.debug(f"  Fetch error for {url}: {exc}")
            return ""

    @staticmethod
    def _is_social(url: str) -> bool:
        social = ("facebook.com", "twitter.com", "instagram.com", "youtube.com", "yelp.com")
        return any(s in url for s in social)

    @staticmethod
    def _clean_linkedin_url(url: str) -> str:
        m = re.match(r"(https?://(?:www\.)?linkedin\.com/in/[^/?#]+)", url)
        return m.group(1) if m else url
