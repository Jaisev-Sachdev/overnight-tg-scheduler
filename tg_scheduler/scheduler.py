"""Core scheduling logic: time parsing and message dispatch."""
from __future__ import annotations

import logging
import re
from typing import Optional

import arrow

logger = logging.getLogger(__name__)


def parse_time(time_str: str) -> arrow.Arrow:
    """
    Parse an absolute or relative time string into an Arrow UTC datetime.

    Relative formats:  "1m", "30m", "2h", "1d", "1w"
                       "in 30m", "in 2h", "in 1d"
    Absolute formats:  "2026-02-27 10:00", "2026-02-27T10:00:00",
                       "tomorrow 9am", "Friday 2pm"

    Returns:
        arrow.Arrow in UTC.

    Raises:
        ValueError: If the string cannot be parsed.
    """
    s = time_str.strip().lower()

    # Strip optional leading "in "
    if s.startswith("in "):
        s = s[3:].strip()

    # Relative: number + unit (m, h, d, w)
    rel_match = re.fullmatch(r"(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|week|weeks)", s)
    if rel_match:
        amount = int(rel_match.group(1))
        unit_raw = rel_match.group(2)
        unit_map = {
            "m": "minutes", "min": "minutes", "mins": "minutes",
            "minute": "minutes", "minutes": "minutes",
            "h": "hours", "hr": "hours", "hrs": "hours",
            "hour": "hours", "hours": "hours",
            "d": "days", "day": "days", "days": "days",
            "w": "weeks", "week": "weeks", "weeks": "weeks",
        }
        unit = unit_map[unit_raw]
        return arrow.utcnow().shift(**{unit: amount})

    # Natural language shorthands
    if s == "tomorrow":
        return arrow.utcnow().shift(days=1).floor("day").shift(hours=9)
    if s in ("tonight", "tonight"):
        return arrow.utcnow().floor("day").shift(hours=20)

    # Absolute: try arrow parsing
    formats = [
        "YYYY-MM-DD HH:mm",
        "YYYY-MM-DD HH:mm:ss",
        "YYYY-MM-DDTHH:mm:ss",
        "YYYY-MM-DDTHH:mm:ssZZ",
        "YYYY-MM-DD",
        "MM/DD/YYYY HH:mm",
        "DD-MM-YYYY HH:mm",
    ]
    for fmt in formats:
        try:
            return arrow.get(time_str.strip(), fmt).replace(tzinfo="local").to("UTC")
        except Exception:
            pass

    # Last resort: arrow's deformat / dateutil fallback
    try:
        return arrow.get(time_str.strip()).to("UTC")
    except Exception:
        pass

    raise ValueError(
        f"Cannot parse time: '{time_str}'. "
        "Use formats like '2026-02-27 10:00', 'in 30m', '2h', '1d'."
    )
