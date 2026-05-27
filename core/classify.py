# core/classify.py
"""
Rule-based task classification using keyword voting.
"""
from __future__ import annotations
from typing import Tuple, List

ORDER: List[str] = [
    "Work", "Study", "Personal", "Project", "Errands", "Health", "Finance", "Shopping"
]

KEYWORDS = {
    "Work":     ["client", "meeting", "deadline", "report", "jira", "sprint", "deploy", "standup"],
    "Study":    ["lecture", "assignment", "exam", "anlp", "tutorial", "study", "quiz", "lab"],
    "Personal": ["birthday", "family", "call mom", "party", "vacation"],
    "Project":  ["project", "repo", "git", "paper", "design doc"],
    "Errands":  ["groceries", "pickup", "drop", "renew", "post office", "laundry"],
    "Health":   ["gym", "doctor", "yoga", "meditation", "run", "appointment",
                 "hospital", "clinic", "gp", "dentist", "physio"],
    "Finance":  ["invoice", "expense", "tax", "budget", "pay", "salary", "rent"],
    "Shopping": ["buy", "order", "cart", "amazon", "wishlist"],
}


def classify(text: str) -> Tuple[str, str, str]:
    """
    Simple keyword voting classifier.

    Returns (category, rationale, strategy).
    - Scores each category by counting how many of its keywords appear in the text.
    - If no keyword matches at all, defaults to "Personal".
    """
    t = (text or "").lower()
    scores = {k: 0 for k in ORDER}
    for cat, kws in KEYWORDS.items():
        for kw in kws:
            if kw in t:
                scores[cat] += 1

    best = max(scores, key=scores.get)

    # If nothing matched, default to "Personal"
    if all(v == 0 for v in scores.values()):
        best = "Personal"

    rationale = f"Keyword votes={scores}"
    return best, rationale, "rule-keywords"
