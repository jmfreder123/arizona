"""
analyzer.py - Analyze superintendent bio text to extract structured fields.

Two modes:
  1. Regex/keyword mode  – always available, no API key required.
  2. AI mode (optional)  – uses Claude claude-opus-4-6 when ANTHROPIC_API_KEY is set.
"""

import json
import logging
import re
from typing import Dict, Optional

try:
    import gender_guesser.detector as gender_detector
    _GG = gender_detector.Detector()
    _GG_AVAILABLE = True
except ImportError:
    _GG_AVAILABLE = False

logger = logging.getLogger(__name__)

_DEGREE_PATTERNS = [
    r"\bPh\.?D\.?\b", r"\bEd\.?D\.?\b",
    r"\bDoctor(?:ate)?\b", r"\bdoctoral\b",
    r"\bMaster(?:s)?(?:'s)?\s+(?:of|in|degree)\b",
    r"\bM\.Ed\b", r"\bM\.A\b", r"\bM\.S\b", r"\bM\.B\.A\b", r"\bEd\.S\b",
    r"\bSpecialist\s+(?:degree|in)\b",
    r"\bearned\s+(?:a|an|her|his|their)\s+(?:master|doctorate|ph\.?d|ed\.?d)",
    r"\bholds?\s+(?:a|an|her|his|their)\s+(?:master|doctorate|ph\.?d|ed\.?d)",
]

_MONTHS = ("January|February|March|April|May|June|July|August|"
           "September|October|November|December")

_PRIOR_SUPT_PATTERNS = [
    r"(?:former|previously)\s+superintendent",
    r"served\s+as\s+superintendent\s+(?:of|for|at)\b",
    r"has\s+(?:led|served)\s+(?:as\s+)?superintendent\s+(?:of|for|at)\b",
    r"superintendent\s+for\s+\d+\s+years?\s+(?:in|at|for)\b",
    r"superintendent\s+in\s+(?!" + _MONTHS + r"\b)(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)",
    r"superintendent\s+(?:of|at)\s+(?!" + _MONTHS + r"\b)(?:[A-Z][a-z]+)",
]

_PRIOR_DIST_ADMIN_PATTERNS = [
    r"(?:former|previously|prior)\s+(?:assistant|deputy|associate)\s+superintendent",
    r"(?:served|working)\s+as\s+(?:(?:an?|the)\s+)?(?:assistant|deputy|associate)\s+superintendent",
    r"\bas\s+(?:assistant|deputy|associate)\s+superintendent\b",
    r"(?:director|coordinator|administrator)\s+(?:of|for)\b",
    r"district[\s-]level\s+(?:administrator|administration)",
    r"cabinet[\s-]level\s+position",
    r"(?:curriculum|instruction|assessment|human\s+resources|finance|operations)\s+director",
    r"chief\s+(?:academic|operating|financial|human\s+resources|curriculum)\s+officer",
]

_PRIOR_PRINCIPAL_PATTERNS = [
    r"(?:former|previously|prior|served as)\s+principal",
    r"as\s+(?:(?:a|an|the)\s+)?principal\s+(?:at|of|for)",
    r"building\s+principal", r"school\s+principal", r"principal\s+experience",
    r"served\s+as\s+(?:a\s+)?principal",
    r"principal\s+(?:at|of|for)\s+[A-Z][a-z]",
]

_INTERNAL_PATTERNS = [
    r"(?:promoted|elevated|selected|chosen)\s+from\s+within",
    r"internal\s+(?:candidate|hire|promotion)",
    r"(?:previously|formerly)\s+(?:served|worked|employed)\s+(?:in|at|for)\s+(?:the\s+)?district",
    r"within[\s-]the[\s-]district",
    r"long[\s-]time\s+(?:educator|administrator|employee)\s+(?:in|of|for|with)\s+(?:the\s+)?district",
]

_EXTERNAL_PATTERNS = [
    r"(?:comes?|came|joining|joined)\s+(?:to\s+the\s+district\s+)?from\s+(?!with)",
    r"previously\s+(?:served|worked|led)\s+(?:the\s+)?(?!district)[A-Z]\w+\s+(?:school|unified|district)",
    r"hired\s+from\s+(?:outside|another)",
    r"brought\s+(?:in\s+)?from",
]


class BioAnalyzer:
    def __init__(self, config=None):
        self.config = config
        self._ai_enabled = getattr(config, "USE_AI_ANALYSIS", False) if config else False
        self._api_key = getattr(config, "ANTHROPIC_API_KEY", "") if config else ""

    def analyze(self, bio_text: str, name: Optional[str] = None,
                district_name: Optional[str] = None) -> Dict[str, str]:
        if self._ai_enabled and bio_text:
            result = self._analyze_with_ai(bio_text, name, district_name)
            if result:
                return result
        return self._analyze_with_regex(bio_text, name)

    def _analyze_with_regex(self, bio_text: str, name: Optional[str]) -> Dict[str, str]:
        text = bio_text or ""
        result: Dict[str, str] = {
            "gender": self.infer_gender(name),
            "hire_date": "",
            "prior_superintendent": self._yes_no(_match_any(text, _PRIOR_SUPT_PATTERNS)),
            "prior_district_admin": self._yes_no(_match_any(text, _PRIOR_DIST_ADMIN_PATTERNS)),
            "prior_principal": self._yes_no(_match_any(text, _PRIOR_PRINCIPAL_PATTERNS)),
            "internal_external": self._internal_external(text),
            "advanced_degree": self._yes_no(_match_any(text, _DEGREE_PATTERNS)),
        }
        hire = self._extract_hire_date(text)
        result["hire_date"] = hire or ""
        if not result["gender"]:
            result["gender"] = self._gender_from_pronouns(text)
        return result

    @staticmethod
    def _yes_no(matched: bool) -> str:
        return "Yes" if matched else ""

    def _internal_external(self, text: str) -> str:
        is_internal = _match_any(text, _INTERNAL_PATTERNS)
        is_external = _match_any(text, _EXTERNAL_PATTERNS)
        if is_internal and not is_external:
            return "Internal"
        if is_external and not is_internal:
            return "External"
        return ""

    @staticmethod
    def _extract_hire_date(text: str) -> Optional[str]:
        patterns = [
            r"(?:joined|became|appointed|named|hired|began serving|started)(?: as)?\s+superintendent\s+in\s+(\w+\s+\d{4}|\d{4})",
            r"superintendent\s+since\s+(\w+\s+\d{4}|\d{4})",
            r"has\s+(?:served|been)\s+as\s+superintendent\s+since\s+(\w+\s+\d{4}|\d{4})",
            r"serving\s+as\s+superintendent\s+since\s+(\w+\s+\d{4}|\d{4})",
            r"superintendent\s+(?:effective|beginning|starting)\s+(\w+\s+\d{4}|\d{4})",
            r"named\s+superintendent\s+(?:in|on|for)\s+(\w+\s+\d{4}|\d{4})",
            r"(\w+\s+\d{4}),?\s+(?:she|he|they)\s+(?:joined|became|was appointed)",
        ]
        for p in patterns:
            m = re.search(p, text, re.IGNORECASE)
            if m:
                return m.group(1)
        return None

    @staticmethod
    def _gender_from_pronouns(text: str) -> str:
        lower = text.lower()
        she = len(re.findall(r"\b(?:she|her|hers)\b", lower))
        he = len(re.findall(r"\b(?:he|him|his)\b", lower))
        they = len(re.findall(r"\b(?:they|them|their)\b", lower))
        if she > he and she > they:
            return "Female"
        if he > she and he > they:
            return "Male"
        return ""

    def infer_gender(self, name: Optional[str]) -> str:
        if not name:
            return ""
        for prefix in ("Mr.", "Mr"):
            if name.startswith(prefix):
                return "Male"
        for prefix in ("Mrs.", "Ms.", "Miss"):
            if name.startswith(prefix):
                return "Female"
        first_name = name.strip().split()[0]
        if _GG_AVAILABLE:
            guess = _GG.get_gender(first_name)
            if guess in ("male", "mostly_male"):
                return "Male"
            if guess in ("female", "mostly_female"):
                return "Female"
        return ""

    def _analyze_with_ai(self, bio_text: str, name: Optional[str],
                         district_name: Optional[str]) -> Optional[Dict[str, str]]:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=self._api_key)
            prompt = f"""You are analyzing a school superintendent's biography to extract structured data.

Superintendent name: {name or 'Unknown'}
District: {district_name or 'Unknown'} (Arizona)

Biography text:
\"\"\"
{bio_text[:3000]}
\"\"\"

Extract the following fields and return ONLY a JSON object:

{{
  "gender": "Male | Female | Unknown",
  "hire_date": "month year or just year they became superintendent at this district, or empty string",
  "prior_superintendent": "Yes | No | Unknown (superintendent at a DIFFERENT district before this job)",
  "prior_district_admin": "Yes | No | Unknown (district-level admin role before: asst supt, director, coordinator)",
  "prior_principal": "Yes | No | Unknown (was a school principal before this job)",
  "internal_external": "Internal | External | Unknown (Internal = promoted from within this same district)",
  "advanced_degree": "Yes | No | Unknown (has master's, specialist, or doctorate degree)"
}}

Return ONLY the JSON, no commentary."""

            message = client.messages.create(
                model="claude-opus-4-6",
                max_tokens=512,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text.strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
            data = json.loads(raw)
            return {
                "gender": _coerce(data.get("gender"), ("Male", "Female")),
                "hire_date": str(data.get("hire_date", "")),
                "prior_superintendent": _coerce(data.get("prior_superintendent"), ("Yes", "No")),
                "prior_district_admin": _coerce(data.get("prior_district_admin"), ("Yes", "No")),
                "prior_principal": _coerce(data.get("prior_principal"), ("Yes", "No")),
                "internal_external": _coerce(data.get("internal_external"), ("Internal", "External")),
                "advanced_degree": _coerce(data.get("advanced_degree"), ("Yes", "No")),
            }
        except Exception as exc:
            logger.warning(f"  AI analysis failed, falling back to regex: {exc}")
            return None


def _match_any(text: str, patterns: list) -> bool:
    for p in patterns:
        if re.search(p, text, re.IGNORECASE):
            return True
    return False


def _coerce(value: Optional[str], allowed: tuple) -> str:
    if isinstance(value, str) and value in allowed:
        return value
    return ""
