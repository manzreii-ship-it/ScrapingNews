from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional, Tuple

MONTH_MAP = {
    "jan": 1, "january": 1, "januari": 1,
    "feb": 2, "february": 2, "februari": 2,
    "mar": 3, "march": 3, "maret": 3,
    "apr": 4, "april": 4,
    "may": 5, "mei": 5,
    "jun": 6, "june": 6, "juni": 6,
    "jul": 7, "july": 7, "juli": 7,
    "aug": 8, "august": 8, "agustus": 8, "agu": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "oktober": 10, "okt": 10,
    "nov": 11, "november": 11, "nop": 11,
    "dec": 12, "december": 12, "desember": 12, "des": 12,
}


def get_rolling_seven_year_cutoff(now: Optional[datetime] = None) -> datetime:
    ref = now or datetime.now(timezone.utc)
    day = 28 if (ref.month == 2 and ref.day == 29) else ref.day
    return datetime(ref.year - 7, ref.month, day, 0, 0, 0, tzinfo=timezone.utc)


def get_rolling_seven_year_cutoff_iso(now: Optional[datetime] = None) -> str:
    return get_rolling_seven_year_cutoff(now).strftime("%Y-%m-%d")


def parse_valid_publication_date(
    raw_date: Optional[str],
    fallback_year: Optional[int] = None,
) -> Optional[Tuple[int, Optional[int], Optional[int], datetime]]:
    max_year = datetime.now(timezone.utc).year + 1
    s = (raw_date or "").strip()
    if s:
        iso_m = re.search(r"\b((?:19|20)\d{2})(?:[-/.](\d{1,2})(?:[-/.](\d{1,2}))?)?\b", s)
        if iso_m:
            year = int(iso_m.group(1))
            month = int(iso_m.group(2)) if iso_m.group(2) else None
            day = int(iso_m.group(3)) if iso_m.group(3) else None
            if 1900 <= year <= max_year:
                if month is not None and not (1 <= month <= 12):
                    return None
                if day is not None and not (1 <= day <= 31):
                    return None
                m_eff = month if month is not None else 12
                d_eff = min(day, 28) if (day is not None and month == 2 and day > 28) else (day if day is not None else (28 if month else 31))
                try:
                    dt = datetime(year, m_eff, d_eff, 23, 59, 59, tzinfo=timezone.utc)
                    return year, month, day, dt
                except ValueError:
                    return None

        rfc_m = re.search(r"\b(?:(\d{1,2})\s+)?([A-Za-z]{3,9})\s+((?:19|20)\d{2})\b", s)
        if rfc_m:
            day = int(rfc_m.group(1)) if rfc_m.group(1) else None
            month = MONTH_MAP.get(rfc_m.group(2).lower())
            year = int(rfc_m.group(3))
            if month is not None and 1900 <= year <= max_year:
                d_eff = min(day, 28) if (day is not None and month == 2 and day > 28) else (day if day is not None else 28)
                try:
                    dt = datetime(year, month, d_eff, 23, 59, 59, tzinfo=timezone.utc)
                    return year, month, day, dt
                except ValueError:
                    return None

        pm_m = re.search(r"\b((?:19|20)\d{2})\s+([A-Za-z]{3,9})(?:\s+(\d{1,2}))?\b", s)
        if pm_m:
            year = int(pm_m.group(1))
            month = MONTH_MAP.get(pm_m.group(2).lower())
            day = int(pm_m.group(3)) if pm_m.group(3) else None
            if month is not None and 1900 <= year <= max_year:
                d_eff = min(day, 28) if (day is not None and month == 2 and day > 28) else (day if day is not None else 28)
                try:
                    dt = datetime(year, month, d_eff, 23, 59, 59, tzinfo=timezone.utc)
                    return year, month, day, dt
                except ValueError:
                    return None

    if fallback_year and 1900 <= fallback_year <= max_year:
        dt = datetime(fallback_year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        return fallback_year, None, None, dt

    return None


def is_within_rolling_seven_years(
    raw_date: Optional[str],
    fallback_year: Optional[int] = None,
    now: Optional[datetime] = None,
) -> bool:
    parsed = parse_valid_publication_date(raw_date, fallback_year)
    if parsed is None:
        return False
    year, month, _, dt = parsed
    cutoff = get_rolling_seven_year_cutoff(now)
    if year < cutoff.year:
        return False
    if year == cutoff.year and month is None:
        return True
    return dt >= cutoff
