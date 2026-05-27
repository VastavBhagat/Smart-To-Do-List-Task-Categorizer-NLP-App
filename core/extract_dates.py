# core/extract_dates.py
"""
Deadline extraction from natural-language task descriptions.
Handles relative dates (today, tomorrow, next Friday), explicit dates (d/m/y),
time expressions (3pm, 14:30, morning), and anchor-word heuristics.
"""
from __future__ import annotations
import re
import datetime as dt
from typing import Optional, Tuple
from dateutil import tz
from dateutil.relativedelta import relativedelta, MO, TU, WE, TH, FR, SA, SU

from core.preprocess import normalize as _preprocess_normalize

# ====== CONFIG ======
USER_TZ = "Australia/Sydney"

WEEKDAYS = {
    "monday": MO, "mon": MO,
    "tuesday": TU, "tue": TU,
    "wednesday": WE, "wed": WE,
    "thursday": TH, "thu": TH,
    "friday": FR, "fri": FR,
    "saturday": SA, "sat": SA,
    "sunday": SU, "sun": SU,
}

# Words that indicate what the time should attach to
ANCHORS = (
    "deadline", "due", "by", "before", "submit",
    "meeting", "meet", "call",
    "appointment", "appt", "interview",
    "class", "lecture", "seminar", "exam", "presentation",
)

# ====== HELPERS ======
def _now(tzname: str = USER_TZ) -> dt.datetime:
    """Return the current time in the given timezone."""
    return dt.datetime.now(tz.gettz(tzname))


def _parse_numeric_date(s: str, base: dt.datetime) -> Optional[dt.date]:
    """Try to extract a numeric date (d/m/y or y-m-d) from the string."""
    # d/m[/y]
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", s)
    if m:
        d, mth, yr = int(m.group(1)), int(m.group(2)), m.group(3)
        year = int(yr) if yr else base.year
        if year < 100:
            year += 2000
        try:
            return dt.date(year, mth, d)
        except ValueError:
            return None
    # y-m-d
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m:
        y, mth, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return dt.date(y, mth, d)
        except ValueError:
            return None
    return None


def _next_weekday(base: dt.datetime, wd_word: str, which: str) -> dt.date:
    """Calculate the next occurrence of a named weekday."""
    rel = WEEKDAYS.get(wd_word, WEEKDAYS.get(wd_word[:3]))
    if not rel:
        return base.date()
    if which == "this":
        target = base + relativedelta(weekday=rel(+0))
        if target.date() < base.date():
            target = target + dt.timedelta(days=7)
        return target.date()
    # default → next
    target = base + relativedelta(weekday=rel(+1))
    return target.date()


def _find_anchor_index(text: str) -> int:
    """Find the position of the last anchor word (deadline, meeting, etc.)."""
    it = list(re.finditer("|".join(ANCHORS), text, flags=re.I))
    return it[-1].start() if it else len(text)  # prefer the last anchor


def _time_from_matches(text: str) -> Tuple[Optional[int], Optional[int], int, int, int]:
    """
    Extract a time expression from the text.

    Returns (hour, minute, explicit_flag, start_idx, end_idx).
    - explicit_flag: 1 if we saw an explicit hh:mm / am/pm / number+o'clock
                     0 if inferred from 'morning/afternoon/evening/noon/midnight'
    """
    # (a) hh:mm
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", text)
    if m:
        h, mn = int(m.group(1)), int(m.group(2))
        return h % 24, mn % 60, 1, m.start(), m.end()

    # (b) h am/pm
    m = re.search(r"\b(\d{1,2})\s?(am|pm)\b", text)
    if m:
        h = int(m.group(1)) % 12
        if m.group(2).lower() == "pm":
            h += 12
        return h, 0, 1, m.start(), m.end()

    # (c) o'clock
    m = re.search(r"\b(\d{1,2})\s*o'?clock\b", text)
    if m:
        h = int(m.group(1)) % 24
        return h, 0, 1, m.start(), m.end()

    # (d) period (+ optional number): evening 9, morning 7 etc.
    m = re.search(r"\b(morning|afternoon|evening|noon|midnight)\b(?:\s*(\d{1,2}))?", text)
    if m:
        word = m.group(1).lower()
        num = m.group(2)
        base_hour = {
            "morning": 9, "afternoon": 15, "evening": 21,
            "noon": 12, "midnight": 0,
        }[word]
        if num:
            n = int(num) % 24
            # map period to am/pm if needed
            if word in ("evening", "afternoon") and n < 12:
                n += 12
            if word == "morning" and n == 12:
                n = 0
            return n, 0, 1, m.start(), m.end()
        return base_hour, 0, 0, m.start(), m.end()

    return None, None, 0, -1, -1


def _choose_day(text: str, anchor_idx: int, base: dt.datetime) -> Optional[dt.date]:
    """Choose which day the deadline refers to."""
    # 1) explicit numeric date
    d = _parse_numeric_date(text, base)
    if d:
        return d

    # 2) today / tomorrow
    if re.search(r"\btoday\b", text):
        return base.date()
    if re.search(r"\btomorrow\b", text):
        return (base + dt.timedelta(days=1)).date()

    # 3) choose weekday nearest to anchor (prefer one BEFORE or just left of time)
    candidates = []
    for m in re.finditer(
        r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday"
        r"|mon|tue|wed|thu|fri|sat|sun)\b",
        text,
    ):
        which = "next"
        # look 3 words before the weekday for 'this'/'next'
        left = text[max(0, m.start() - 20):m.start()]
        if re.search(r"\bthis\b", left):
            which = "this"
        candidates.append((m.start(), m.group().lower(), which))
    if not candidates:
        return None
    # distance to anchor
    ix, wd, which = min(candidates, key=lambda t: abs(t[0] - anchor_idx))
    return _next_weekday(base, wd, which)


# ====== MAIN ======
def parse_deadline(raw: str, user_tz: str = USER_TZ) -> Tuple[Optional[dt.datetime], str, str]:
    """
    Parse a natural-language deadline from a task string.

    Returns (local_dt, iso_utc, matched_phrase).
    - local_dt is tz-aware in user's timezone.
    - iso_utc is 'YYYY-MM-DDTHH:MM:SSZ' or ''.
    - matched_phrase is the time phrase we acted on.
    """
    if not raw or not raw.strip():
        return None, "", ""

    # Use the consolidated normaliser from preprocess.py
    text = _preprocess_normalize(raw)
    base = _now(user_tz)
    anchor_idx = _find_anchor_index(text)

    # pick the time that appears AFTER the anchor if present; else last time in text
    times = [(m.start(), m.end()) for m in re.finditer(
        r"(\d{1,2}:\d{2})|(\d{1,2}\s?(am|pm))|(midnight|noon|morning|afternoon|evening)|(\d{1,2}\s*o'?clock)",
        text,
    )]
    if times:
        after = [sp for sp in times if sp[0] >= anchor_idx]
        span = after[-1] if after else times[-1]
        time_phrase = text[span[0]:span[1]]
    else:
        time_phrase = text

    # compute hour/minute + explicit flag
    hour, minute, explicit, t_s, t_e = _time_from_matches(time_phrase)

    # choose day to attach
    day = _choose_day(text, anchor_idx, base)

    # defaults if still missing
    if day is None:
        # if we mentioned next/this weekday earlier in text, use that
        mw = re.search(
            r"\b(next|this)\s+(mon|tue|wed|thu|fri|sat|sun"
            r"|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            text,
        )
        if mw:
            which, wd = mw.group(1).lower(), mw.group(2).lower()
            day = _next_weekday(base, wd, which)
        else:
            # otherwise assume today/tomorrow depending on anchor
            day = base.date() if "today" in text else (base + dt.timedelta(days=1)).date()

    if hour is None:
        # no explicit time words → smart defaults by anchor type
        # deadlines: 17:00; meetings: 10:00
        if re.search(r"deadline|due|by|before|submit", text):
            hour, minute = 17, 0
        else:
            hour, minute = 10, 0

    # build local datetime
    local = dt.datetime.combine(day, dt.time(hour, minute), tzinfo=tz.gettz(user_tz))
    utc_dt = local.astimezone(tz.UTC)
    iso_utc = utc_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return local, iso_utc, time_phrase
