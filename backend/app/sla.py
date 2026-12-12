"""Business-hours arithmetic for the Tehran support calendar."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import jdatetime
import pandas as pd

from .timestamps import TEHRAN

BUSINESS_START = time(9)
BUSINESS_END = time(17)
BUSINESS_WEEKDAYS = frozenset({0, 1, 2, 5, 6})
SLA_MINUTES = 120
_HOLIDAYS_1405 = (
    (1, 1), (1, 2), (1, 3), (1, 4), (1, 12), (1, 13), (1, 25),
    (3, 7), (3, 14), (3, 15), (4, 5), (4, 6), (5, 15), (5, 23), (5, 25),
    (6, 1), (6, 10), (8, 24), (10, 3), (10, 17), (11, 5), (11, 22),
    (12, 10), (12, 20), (12, 21), (12, 29),
)
HOLIDAYS = frozenset(
    jdatetime.date(1405, month, day).togregorian() for month, day in _HOLIDAYS_1405
)


def is_business_day(day: date) -> bool:
    return day.weekday() in BUSINESS_WEEKDAYS and day not in HOLIDAYS


def business_duration_between(start: datetime, end: datetime) -> pd.Timedelta:
    """Intersect the half-open interval with Tehran shifts, preserving precision."""
    start = _tehran_time(start)
    end = _tehran_time(end)
    total = pd.Timedelta(0)
    if end <= start:
        return total

    day = start.date()
    while day <= end.date():
        if is_business_day(day):
            opens = pd.Timestamp(datetime.combine(day, BUSINESS_START, TEHRAN))
            closes = pd.Timestamp(datetime.combine(day, BUSINESS_END, TEHRAN))
            lo, hi = max(opens, start), min(closes, end)
            if hi > lo:
                total += hi - lo
        day += timedelta(days=1)
    return total


def _tehran_time(value: datetime) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    return ts.tz_localize(TEHRAN) if ts.tzinfo is None else ts.tz_convert(TEHRAN)


def business_hours_between(start: datetime, end: datetime) -> float:
    return business_duration_between(start, end) / pd.Timedelta(hours=1)
