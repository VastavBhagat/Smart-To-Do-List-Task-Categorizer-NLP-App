# core/postprocess.py
"""
Output formatting utilities for task data.
"""
from __future__ import annotations
from typing import Optional
from datetime import datetime


def fmt_deadline(deadline_dt: Optional[datetime]) -> str:
    """Format a datetime as 'YYYY-MM-DD HH:MM' for display and storage."""
    if not deadline_dt:
        return ""
    return deadline_dt.strftime("%Y-%m-%d %H:%M")
