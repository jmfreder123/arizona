"""
scraper.py - Scrape district websites for superintendent information.
"""

import re
import time
import logging
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_SUPT_PATHS = [
    "/superintendent", "/superintendent/", "/about/superintendent",
    "/about-us/superintendent", "/district/superintendent",
    "/district-info/superintendent", "/district-information/superintendent",
    "/administration/superintendent", "/administration", "/leadership",
    "/about/leadership", "/our-district/superintendent",
    "/departments/superintendent", "/district/leadership",
    "/about/administration", "/district/administration",
    "/superintendent-message", "/meet-the-superintendent",
    "/about/meet-the-superintendent", "/district/our-superintendent",
]

_SUPT_KEYWORDS = [
    "superintendent", "district leadership", "district administration",
    "meet the superintendent", "superintendent's message", "superintendent's corner",
]

_NAV_KEYWORDS = ["superintendent", "leadership", "administration", "about us", "about"]


class DistrictScraper:
    def __init__(self, config):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update(config.HEADERS)

    def get_superintendent_info(self, district_website: str) -> Optional[Dict]:
        if not district_website:
            return None
        base_url = district_website.rstrip("/")
        if not base_url.startswith("http"):
            base_url = "https://" + base_url

        supt_url = self._find_superintendent_page(base_url)
        if supt_url:
            result = self._scrape_page(supt_url)
        else:
            logger.debug(f"  No dedicated superintendent page found on {base_url}, trying homepage.")
            result = self._scrape_page(base_url)

        if result:
            result.setdefault("profile_url", supt_url or base_url)
        return result

    def _get(self, url: str) -> Optional[requests.Response]:
        for attempt in range(self.config.MAX_RETRIES):
            try:
                resp = self.session.get(url, timeout=self.config.REQUEST_TIMEOUT, allow_redirects=True)
                if resp.status_code == 200:
                    return resp
                return None
            except requests.exceptions.RequestException as exc:
                logger.debug(f"  Request error (attempt {attempt + 1}): {exc}")
                time.sleep(1.5 ** attempt)
        return None

    def _find_superintendent_page(self, base_url: str) -> Optional[str]:
        domain = urlparse(base_url).netloc
        for path in _SUPT_PATHS:
            url = base_url + path
            resp = self._get(url)
            if resp and self._is_superintendent_page(resp.text):
                logger.info(f"  Found superintendent page: {resp.url}")
                return resp.url
            time.sleep(0.2)

        resp = self._get(base_url)
        if not resp:
            return None

        soup = BeautifulSoup(resp.text, "lxml")
        nav_links = self._candidate_nav_links(soup, base_url, domain)
        for link_url in nav_links:
            resp2 = self._get(link_url)
            if resp2 and self._is_superintendent_page(resp2.text):
                logger.info(f"  Found superintendent page via nav: {resp2.url}")
                return resp2.url
            time.sleep(0.2)
        return None

    def _is_superintendent_page(self, html: str) -> bool:
        lower = html.lower()
        return any(kw in lower for kw in _SUPT_KEYWORDS)

    def _candidate_nav_links(self, soup: BeautifulSoup, base_url: str, domain: str) -> List[str]:
        candidates: List[str] = []
        nav_tags = soup.find_all(["nav", "header"]) or [soup]
        all_links = []
        for tag in nav_tags:
            all_links.extend(tag.find_all("a", href=True))
        for a in all_links:
            text = a.get_text(strip=True).lower()
            if any(kw in text for kw in _NAV_KEYWORDS):
                full = urljoin(base_url, a["href"])
                if urlparse(full).netloc == domain and full not in candidates:
                    candidates.append(full)
        return candidates[:10]

    def _scrape_page(self, url: str) -> Optional[Dict]:
        resp = self._get(url)
        if not resp:
            return None
        soup = BeautifulSoup(resp.text, "lxml")
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()

        return {
            "name": self._extract_name(soup),
            "contact": self._extract_contact(soup),
            "hire_date": self._extract_hire_date(self._extract_bio(soup)),
            "bio": self._extract_bio(soup),
            "profile_url": url,
        }

    def _extract_name(self, soup: BeautifulSoup) -> Optional[str]:
        # Strategy A: JSON-LD structured data
        for script in soup.find_all("script", {"type": "application/ld+json"}):
            try:
                import json
                data = json.loads(script.string or "")
                items = data if isinstance(data, list) else [data]
                for item in items:
                    if item.get("@type") == "Person":
                        name = item.get("name", "")
                        if name:
                            return self._clean_name(name)
            except Exception:
                pass

        # Strategy B: Headings near "superintendent" text
        for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
            text = heading.get_text(strip=True)
            if self._looks_like_name(text):
                parent_text = (heading.parent or soup).get_text().lower()
                if "superintendent" in parent_text:
                    return self._clean_name(text)

        # Strategy C: Line-by-line scan
        lines = [ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip()]
        for i, line in enumerate(lines):
            if re.search(r"\bsuperintendent\b", line, re.IGNORECASE):
                for j in (i - 1, i + 1, i - 2, i + 2):
                    if 0 <= j < len(lines) and self._looks_like_name(lines[j]):
                        return self._clean_name(lines[j])

        # Strategy D: Common CSS selectors
        for selector in [".superintendent-name", ".supt-name",
                         "[class*='superintendent'] h2", "[class*='superintendent'] h3",
                         ".staff-name", ".leader-name"]:
            try:
                el = soup.select_one(selector)
                if el and self._looks_like_name(el.get_text(strip=True)):
                    return self._clean_name(el.get_text(strip=True))
            except Exception:
                pass
        return None

    def _looks_like_name(self, text: str) -> bool:
        if not text or len(text) > 60 or len(text) < 5:
            return False
        if not re.match(r"^[A-Za-z\s.\-']+$", text):
            return False
        words = text.split()
        if not (2 <= len(words) <= 5):
            return False
        if not all(w[0].isupper() for w in words if w):
            return False
        _noise = {"school", "district", "elementary", "high", "unified", "the", "and",
                  "our", "about", "administration", "leadership", "office", "welcome",
                  "message", "board", "contact", "home"}
        if {w.lower() for w in words} & _noise:
            return False
        return True

    def _clean_name(self, name: str) -> str:
        name = re.sub(r"^(Dr\.|Mr\.|Mrs\.|Ms\.|Prof\.)\s*", "", name, flags=re.IGNORECASE)
        name = re.sub(r",?\s*(Ph\.?D\.?|Ed\.?D\.?|M\.Ed\.?|Ed\.S\.?|MBA|M\.A\.|M\.S\.)$",
                      "", name, flags=re.IGNORECASE)
        return name.strip()

    def _extract_contact(self, soup: BeautifulSoup) -> Optional[str]:
        for a in soup.find_all("a", href=True):
            if a["href"].startswith("mailto:"):
                email = a["href"].replace("mailto:", "").split("?")[0].strip()
                if email and "@" in email:
                    return email
        text = soup.get_text(" ")
        emails = re.findall(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", text)
        for email in emails:
            if not any(junk in email.lower() for junk in ("example", "test@", "noreply")):
                return email
        phones = re.findall(r"(?:\+1[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}", text)
        if phones:
            return phones[0]
        return None

    def _extract_bio(self, soup: BeautifulSoup) -> str:
        main = (soup.find("main")
                or soup.find("div", id=re.compile(r"content|main|body", re.I))
                or soup.find("div", class_=re.compile(r"content|main|body|article", re.I))
                or soup.find("article") or soup.body)
        if not main:
            return ""
        paragraphs = [p.get_text(" ", strip=True) for p in main.find_all("p")]
        paragraphs = [p for p in paragraphs if len(p) > 40]
        if paragraphs:
            return " ".join(paragraphs)[:4000]
        return (main.get_text(" ", strip=True))[:4000]

    def _extract_hire_date(self, text: str) -> Optional[str]:
        patterns = [
            r"(?:joined|became|appointed|named|hired|began serving|started)(?: as)?\s+superintendent\s+in\s+(\w+\s+\d{4}|\d{4})",
            r"superintendent\s+since\s+(\w+\s+\d{4}|\d{4})",
            r"has\s+(?:served|been)\s+as\s+superintendent\s+since\s+(\w+\s+\d{4}|\d{4})",
            r"serving\s+as\s+superintendent\s+since\s+(\w+\s+\d{4}|\d{4})",
            r"superintendent\s+(?:effective|beginning|starting)\s+(\w+\s+\d{4}|\d{4})",
            r"named\s+superintendent\s+(?:in|on|for)\s+(\w+\s+\d{4}|\d{4})",
        ]
        for p in patterns:
            m = re.search(p, text, re.IGNORECASE)
            if m:
                return m.group(1)
        return None
