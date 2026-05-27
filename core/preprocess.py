# core/preprocess.py
"""
Text normalisation pipeline — typo fixes, fuzzy canonicalisation,
and midnight edge-case handling.
"""
from __future__ import annotations
import re
from typing import Optional
from datetime import datetime, timedelta

# Graceful fallback if rapidfuzz is not installed
try:
    from rapidfuzz.process import extractOne as _fuzzy_match
except ImportError:
    _fuzzy_match = None

# Canonical forms for fuzzy matching against user typos
CANON = [
    "today", "tomorrow",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
    "midnight", "noon",
]

# Common abbreviations and typos that fuzzy matching may miss
_TYPO_FIXES = {
    r"\bnexr\b": "next",
    r"\bnxt\b":  "next",
    r"\btomm?ar?ow\b": "tomorrow",
    r"\btmrw?\b": "tomorrow",
    r"\b8oclock\b": "8 o'clock",
    r"\b(\d{1,2})oclock\b": r"\1 o'clock",
}


def _fuzzy_tokens(text: str) -> str:
    """Replace each token with its closest canonical match (score ≥ 88)."""
    if _fuzzy_match is None:
        return text  # rapidfuzz not available — skip fuzzy correction
    out = []
    for w in text.split():
        match = _fuzzy_match(w.lower(), CANON, score_cutoff=88)
        out.append(match[0] if match else w)
    return " ".join(out)


def _fix_typos(text: str) -> str:
    """Apply regex-based typo corrections."""
    t = text.lower()
    for rx, rep in _TYPO_FIXES.items():
        t = re.sub(rx, rep, t, flags=re.I)
    return t


def normalize(text: str) -> str:
    """
    Full normalisation pipeline for a raw task string:
    1. Strip whitespace
    2. Fix common typos via regex
    3. Fuzzy-match tokens to canonical day/month names
    4. Collapse whitespace
    """
    t = (text or "").strip()
    if not t:
        return ""
    t = _fix_typos(t)
    t = _fuzzy_tokens(t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def normalize_midnight(dt: Optional[datetime]) -> Optional[datetime]:
    """
    If a datetime falls on 23:59 or 24:00, roll forward to midnight
    of the next day (00:00) for cleaner deadline display.
    """
    if dt and dt.strftime("%H:%M") in ("23:59", "24:00"):
        return (dt + timedelta(days=1)).replace(hour=0, minute=0)
    return dt