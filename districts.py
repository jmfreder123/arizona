"""
districts.py - Load all Arizona school districts.

Primary source: Urban Institute Education Data API (wraps NCES Common Core of Data).
Fallback:       Partial hardcoded list of major AZ districts.

Each district dict has keys:
  name, website, county, city, nces_id, type, state
"""

import json
import logging
import time
from pathlib import Path
from typing import Dict, List

import requests

logger = logging.getLogger(__name__)

# Arizona FIPS code
_AZ_FIPS = 4

# Most recent CCD survey year available via Urban Institute
_CCD_YEAR = 2022

# Local cache to avoid re-fetching on every run
_CACHE_FILE = Path("az_districts_cache.json")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def get_arizona_districts(force_refresh: bool = False) -> List[Dict]:
    """Return list of Arizona school districts, loading from cache when possible."""
    if not force_refresh and _CACHE_FILE.exists():
        logger.info("Loading districts from cache …")
        with open(_CACHE_FILE) as f:
            districts = json.load(f)
        logger.info(f"  {len(districts)} districts loaded from cache.")
        return districts

    districts = _fetch_from_urban_institute()

    if not districts:
        logger.warning("Urban Institute API unavailable – using fallback list.")
        districts = _fallback_districts()

    # Save cache
    with open(_CACHE_FILE, "w") as f:
        json.dump(districts, f, indent=2)
    logger.info(f"Cached {len(districts)} districts to {_CACHE_FILE}")
    return districts


# ---------------------------------------------------------------------------
# Data sources
# ---------------------------------------------------------------------------

def _fetch_from_urban_institute() -> List[Dict]:
    """Fetch AZ local education agencies from the Urban Institute Education Data API."""
    districts: List[Dict] = []
    page = 1

    while True:
        url = (
            f"https://educationdata.urban.org/api/v1/school-districts/ccd/directory/"
            f"{_CCD_YEAR}/?state_fips={_AZ_FIPS}&per_page=200&page={page}"
        )
        try:
            logger.info(f"  Fetching districts page {page} from Urban Institute …")
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.error(f"  Urban Institute fetch failed (page {page}): {exc}")
            break

        results = data.get("results", [])
        if not results:
            break

        for d in results:
            agency_type = d.get("agency_type", 0)
            # Types 1-3 are regular local school districts / supervisory unions
            if agency_type in (1, 2, 3):
                districts.append(
                    {
                        "name": (d.get("lea_name") or "").strip(),
                        "website": (d.get("website") or "").strip(),
                        "county": (d.get("county_name") or "").strip(),
                        "city": (d.get("city_location") or "").strip(),
                        "nces_id": str(d.get("leaid", "")),
                        "type": _agency_label(agency_type),
                        "state": "AZ",
                    }
                )

        if not data.get("next"):
            break
        page += 1
        time.sleep(0.5)

    logger.info(f"  Urban Institute returned {len(districts)} AZ districts.")
    return districts


def _agency_label(code: int) -> str:
    return {
        1: "Local school district",
        2: "Local school district (component)",
        3: "Supervisory union",
    }.get(code, "Unknown")


# ---------------------------------------------------------------------------
# Hardcoded fallback (major / well-known AZ districts)
# ---------------------------------------------------------------------------

def _fallback_districts() -> List[Dict]:
    """Partial list used only when the API is unreachable."""
    raw = [
        ("Agua Fria Union High School District",    "https://www.aguafria.org",          "Maricopa"),
        ("Alhambra Elementary School District",     "https://www.alhambraaz.org",         "Maricopa"),
        ("Amphitheater Unified School District",    "https://www.amphi.com",              "Pima"),
        ("Balsz Elementary School District",        "https://www.balsz.org",              "Maricopa"),
        ("Cartwright Elementary School District",   "https://www.cartwright.k12.az.us",   "Maricopa"),
        ("Cave Creek Unified School District",      "https://www.ccusd.org",              "Maricopa"),
        ("Chandler Unified School District",        "https://www.cusd80.com",             "Maricopa"),
        ("Creighton Elementary School District",    "https://www.creightonschools.org",   "Maricopa"),
        ("Deer Valley Unified School District",     "https://www.dvusd.org",              "Maricopa"),
        ("Dysart Unified School District",          "https://www.dysart.org",             "Maricopa"),
        ("Flagstaff Unified School District",       "https://www.fusd1.org",              "Coconino"),
        ("Flowing Wells Unified School District",   "https://www.flowingwells.org",       "Pima"),
        ("Fountain Hills Unified School District",  "https://www.fhusd.org",              "Maricopa"),
        ("Gilbert Public Schools",                  "https://www.gilbertschools.net",     "Maricopa"),
        ("Glendale Elementary School District",     "https://www.gesd40.org",             "Maricopa"),
        ("Glendale Union High School District",     "https://www.guhsdaz.org",            "Maricopa"),
        ("Higley Unified School District",          "https://www.husd.org",               "Maricopa"),
        ("Isaac Elementary School District",        "https://www.isaacschools.org",       "Maricopa"),
        ("Kyrene Elementary School District",       "https://www.kyrene.org",             "Maricopa"),
        ("Laveen Elementary School District",       "https://www.laveeneld.org",          "Maricopa"),
        ("Litchfield Elementary School District",   "https://www.lesd.org",               "Maricopa"),
        ("Madison Elementary School District",      "https://www.madisonaz.org",          "Maricopa"),
        ("Mesa Public Schools",                     "https://www.mpsaz.org",              "Maricopa"),
        ("Murphy Elementary School District",       "https://www.murphyschools.org",      "Maricopa"),
        ("Nogales Unified School District",         "https://www.nusd.k12.az.us",         "Santa Cruz"),
        ("Osborn Elementary School District",       "https://www.osbornschools.org",      "Maricopa"),
        ("Paradise Valley Unified School District", "https://www.pvschools.net",          "Maricopa"),
        ("Peoria Unified School District",          "https://www.pusd11.net",             "Maricopa"),
        ("Phoenix Elementary School District",      "https://www.phxschools.org",         "Maricopa"),
        ("Phoenix Union High School District",      "https://www.phoenixunion.org",       "Maricopa"),
        ("Prescott Unified School District",        "https://www.prescottschools.com",    "Yavapai"),
        ("Queen Creek Unified School District",     "https://www.qcusd.org",              "Maricopa"),
        ("Roosevelt Elementary School District",    "https://www.rooseveltelementary.org","Maricopa"),
        ("Scottsdale Unified School District",      "https://www.susd.org",               "Maricopa"),
        ("Sunnyside Unified School District",       "https://www.susd12.org",             "Pima"),
        ("Tempe Elementary School District",        "https://www.tempeschools.org",       "Maricopa"),
        ("Tempe Union High School District",        "https://www.tempunion.org",          "Maricopa"),
        ("Tolleson Elementary School District",     "https://www.tesd.org",               "Maricopa"),
        ("Tolleson Union High School District",     "https://www.tuhsd.org",              "Maricopa"),
        ("Tucson Unified School District",          "https://www.tusd1.org",              "Pima"),
        ("Washington Elementary School District",   "https://www.wesdschools.org",        "Maricopa"),
        ("Wickenburg Unified School District",      "https://www.wusd9.org",              "Maricopa"),
        ("Wilson Elementary School District",       "https://www.wilsonsd.org",           "Maricopa"),
        ("Yuma Elementary School District",         "https://www.yuma.org",               "Yuma"),
        ("Yuma Union High School District",         "https://www.yumaunion.org",          "Yuma"),
    ]
    return [
        {"name": n, "website": w, "county": c, "city": "", "nces_id": "", "type": "Local school district", "state": "AZ"}
        for n, w, c in raw
    ]
