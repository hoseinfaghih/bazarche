"""Calculate attention eligibility and SLA without invoking classification."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from .sla import SLA_MINUTES, business_duration_between

_MINUTE = pd.Timedelta(minutes=1)
_SLA = SLA_MINUTES * _MINUTE


@dataclass(frozen=True)
class AttentionStatus:
    eligible: bool | None
    remaining: pd.Timedelta | None = None

    @property
    def is_urgent(self) -> bool:
        return self.remaining is not None and self.remaining <= pd.Timedelta(0)

    @property
    def minutes_left(self) -> float | None:
        return self.remaining / _MINUTE if self.remaining is not None else None

    @property
    def display_minutes_left(self) -> int | None:
        if self.remaining is None:
            return None
        # Integer ceiling preserves the sign of a partial minute before the deadline.
        return -(-self.remaining // _MINUTE)


def evaluate_attention(
    severity: str | None,
    received_at: datetime | None,
    group_answered_at: datetime | None,
    now: datetime,
    *,
    canonical: bool,
) -> AttentionStatus:
    # A missing receipt is immaterial once the group is closed, low severity,
    # or this row is already known to be a resend.
    if not canonical or severity in ("low", "medium"):
        return AttentionStatus(False)
    if pd.notna(group_answered_at) and group_answered_at <= now:
        return AttentionStatus(False)
    if pd.notna(received_at) and received_at > now:
        return AttentionStatus(False)
    if severity != "high" or pd.isna(received_at):
        return AttentionStatus(None)
    return AttentionStatus(True, _SLA - business_duration_between(received_at, now))
