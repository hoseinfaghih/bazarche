"""Interpret export timestamps and convert them to a common UTC timeline."""
from __future__ import annotations

import re
from zoneinfo import ZoneInfo

import jdatetime
import pandas as pd

TEHRAN = ZoneInfo("Asia/Tehran")
ASCII_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_JALALI_TIMESTAMP = re.compile(
    r"(?P<year>1[0-6][0-9]{2})(?P<separator>[/\-])(?P<month>[0-9]{1,2})"
    r"(?P=separator)(?P<day>[0-9]{1,2})(?P<time>[ T].*)?"
)


def parse_timestamp(value: str) -> pd.Timestamp:
    """Parse ISO-8601 or a Jalali date with optional ISO time and offset."""
    value = value.strip().translate(ASCII_DIGITS)
    if match := _JALALI_TIMESTAMP.fullmatch(value):
        gregorian = jdatetime.date(
            int(match["year"]), int(match["month"]), int(match["day"])
        ).togregorian()
        value = gregorian.isoformat() + (match["time"] or "")
    result = pd.to_datetime(value, format="ISO8601")
    if pd.isna(result):
        raise ValueError("timestamp is missing")
    if result.tzinfo is None:
        result = result.tz_localize(TEHRAN, ambiguous="NaT", nonexistent="NaT")
        if pd.isna(result):
            raise ValueError("timestamp is ambiguous or nonexistent in Asia/Tehran")
    return result.tz_convert("UTC").as_unit("ns")
