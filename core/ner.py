# core/ner.py
"""
Named Entity Recognition — regex-based extraction of emails, times,
people, projects, and locations from task descriptions.
"""
from __future__ import annotations
from typing import Dict, List
import re

# ──────────────── Patterns ────────────────

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Time: requires am/pm, colon-minutes, or o'clock to avoid matching bare numbers
# like "buy 5 apples" → previously matched "5" as a time
TIME_RE = re.compile(
    r"\b([01]?\d|2[0-3]):[0-5]\d\b"                # 14:30, 9:00
    r"|\b([01]?\d|2[0-3])\s?(?:am|pm)\b"            # 3pm, 11 am
    r"|\b([01]?\d|2[0-3])\s*o'?clock\b",            # 5 o'clock
    re.I,
)

# People: only if preceded by "with" OR includes Dr/Prof title
PEOPLE_RE = re.compile(
    r"\bwith\s+(?P<with_name>[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\b"       # with Priya
    r"|(?P<title_name>(?:dr|prof)\.?\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\b",  # Dr Smith
    re.I,
)

# Projects/academic keywords
PROJECT_RE = re.compile(
    r"\b(?:project|repo|module|paper|assignment|engineering)\s+([A-Za-z0-9\-_. ]+)",
    re.I,
)

# Locations: common venues
LOCATION_RE = re.compile(
    r"\b(hospital|clinic|medical\s?centre|center|centre|campus|library"
    r"|office|room\s?\w+|building\s?\w+)\b",
    re.I,
)

# ──────────────── Extractor ────────────────

def extract_entities(text: str) -> Dict[str, List[str]]:
    """
    Extract structured entities from a task string.

    Returns a dict of lists, e.g.:
        {"time": ["6pm"], "person": ["Dr Ruchika"], "location": ["hospital"]}

    Empty entity types are omitted from the result.
    """
    ents: Dict[str, List[str]] = {
        "email": [],
        "time": [],
        "person": [],
        "project": [],
        "location": [],
    }

    # Emails
    ents["email"] = EMAIL_RE.findall(text)

    # Times: collect the full matched string
    for m in re.finditer(TIME_RE, text):
        ents["time"].append(m.group(0))

    # People (use named groups for clarity)
    for m in PEOPLE_RE.finditer(text):
        name = m.group("with_name") or m.group("title_name") or ""
        name = name.strip()
        # Guard against obvious false positives
        if name and name.lower() not in {"big", "the", "a"}:
            ents["person"].append(name)

    # Projects
    for m in PROJECT_RE.finditer(text):
        ents["project"].append(m.group(1).strip())

    # Locations
    for m in LOCATION_RE.finditer(text):
        ents["location"].append(m.group(0))

    # Drop empty lists
    return {k: v for k, v in ents.items() if v}
