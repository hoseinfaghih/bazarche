from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from app.sla import HOLIDAYS, business_hours_between, is_business_day
from app.timestamps import parse_timestamp
from app.urgency import evaluate_attention


@pytest.mark.parametrize(("start", "end", "hours"), [
    ("2026-10-26T06:30Z", "2026-10-26T08:30Z", 2),
    ("2026-10-26T04:30Z", "2026-10-26T06:30Z", 1),
    ("2026-10-26T14:30Z", "2026-10-26T17:00Z", 0),
    ("2026-10-26T12:30Z", "2026-10-27T06:30Z", 2),
    ("2026-10-21T12:30Z", "2026-10-24T06:30Z", 2),
    ("2026-10-22T05:30Z", "2026-10-23T13:30Z", 0),
    ("2026-10-24T05:30Z", "2026-10-24T13:30Z", 8),
    ("2026-03-31T12:30Z", "2026-04-04T06:30Z", 2),  # Wednesday is an official holiday.
    ("2026-10-24T05:30Z", "2026-10-28T13:30Z", 40),
    ("2026-10-26T05:30Z", "2026-10-26T13:30Z", 8),
    ("2026-10-26T05:29Z", "2026-10-26T05:30Z", 0),
    ("2026-10-26T13:30Z", "2026-10-26T13:31Z", 0),
    ("2026-10-26T09:00Z", "2026-10-26T09:00Z", 0),
    ("2026-10-26T09:01Z", "2026-10-26T09:00Z", 0),
    ("2025-04-01T05:30Z", "2025-04-01T13:30Z", 8),
    ("2026-10-26T09:00+03:30", "2026-10-26T09:00+01:30", 2),
])
def test_business_calendar(start: str, end: str, hours: float) -> None:
    assert business_hours_between(parse_timestamp(start), parse_timestamp(end)) == hours


def test_all_26_holidays_against_independent_gregorian_dates() -> None:
    # Gregorian dates independently converted with ICU's Persian calendar.
    dates = """
        2026-03-21 2026-03-22 2026-03-23 2026-03-24 2026-04-01 2026-04-02
        2026-04-14 2026-05-28 2026-06-04 2026-06-05 2026-06-26 2026-06-27
        2026-08-06 2026-08-14 2026-08-16 2026-08-23 2026-09-01 2026-11-15
        2026-12-24 2027-01-07 2027-01-25 2027-02-11 2027-03-01 2027-03-11
        2027-03-12 2027-03-20
    """
    assert HOLIDAYS == {date.fromisoformat(day) for day in dates.split()}
    assert all(not is_business_day(day) for day in HOLIDAYS)


@pytest.mark.parametrize(("now", "urgent", "display"), [
    ("2026-10-26T07:29:59.999999999Z", False, 1),
    ("2026-10-26T07:30:00Z", True, 0),
    ("2026-10-26T07:30:00.000000001Z", True, 0),
    ("2026-10-26T07:31:00Z", True, -1),
])
def test_two_hour_boundary_uses_full_timestamp_precision(
    now: str, urgent: bool, display: int,
) -> None:
    start = parse_timestamp("2026-10-26T05:30:00Z")
    reference = parse_timestamp(now)
    state = evaluate_attention("high", start, None, reference, canonical=True)
    assert state.eligible is True
    assert state.is_urgent is urgent
    assert state.remaining == pd.Timedelta(hours=2) - (reference - start)
    assert state.display_minutes_left == display


@pytest.mark.parametrize(("severity", "received", "answered", "canonical", "eligible"), [
    ("high", "2026-10-26T08:00Z", None, True, False),
    ("high", None, None, True, None),
    ("low", None, None, True, False),
    ("invalid", "2026-10-26T06:00Z", None, True, None),
    ("high", "2026-10-26T06:00Z", "2026-10-26T07:30Z", True, False),
    ("high", "2026-10-26T06:00Z", "2026-10-26T07:31Z", True, True),
    ("high", "2026-10-26T06:00Z", None, False, False),
])
def test_eligibility_handles_future_unknown_answered_and_duplicate(
    severity: str, received: str | None, answered: str | None, canonical: bool,
    eligible: bool | None,
) -> None:
    state = evaluate_attention(
        severity, parse_timestamp(received) if received else None,
        parse_timestamp(answered) if answered else None,
        parse_timestamp("2026-10-26T07:30Z"), canonical=canonical,
    )
    assert state.eligible is eligible
    assert (state.minutes_left is not None) == (eligible is True)
    assert not state.is_urgent
