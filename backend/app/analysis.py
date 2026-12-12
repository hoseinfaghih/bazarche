"""End-to-end analysis pipeline shared by the API and the CLI."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

import pandas as pd

from .classify import classify_messages
from .config import Settings, get_settings
from .dedup import canonical_rows, mark_duplicates
from .diagnostics import DataWarning
from .ingest import load_messages
from .orders import extract_order_ref
from .sla import BUSINESS_END, BUSINESS_START, BUSINESS_WEEKDAYS, HOLIDAYS, SLA_MINUTES
from .timestamps import TEHRAN, parse_timestamp
from .urgency import evaluate_attention

logger = logging.getLogger(__name__)


def parse_now(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    return parse_timestamp(value)


def _iso(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).tz_convert("UTC").isoformat().replace("+00:00", "Z")


def enrich(
    df: pd.DataFrame, now: datetime, settings: Settings, warnings: list[DataWarning],
) -> tuple[pd.DataFrame, dict]:
    """Enrich each record and use original row identity for group calculations."""
    df = df.copy()
    df["order_ref"] = [
        extract_order_ref(row.order_ref, row.body, row=row.source_row, warnings=warnings)
        for row in df.itertuples(index=False)
    ]
    df["canonical_row"] = canonical_rows(df)
    canonical = df["canonical_row"] == df.index
    df["duplicate_of"] = mark_duplicates(df, df["canonical_row"])
    assessments, classification_metrics = classify_messages(df[canonical], settings)
    labels = df["canonical_row"].map(assessments)
    df["category"] = [assessment.result.category for assessment in labels]
    df["severity"] = [assessment.result.severity for assessment in labels]
    df["classification_source"] = [assessment.source for assessment in labels]
    df["classification_fallback_reason"] = [assessment.fallback_reason for assessment in labels]
    df["group_answered_at"] = df.groupby("canonical_row")["answered_at"].transform("min")

    df["attention"] = [
        evaluate_attention(severity, received, answered, now, canonical=is_original)
        for severity, received, answered, is_original in zip(
            df["severity"], df["received_at"], df["group_answered_at"], canonical,
        )
    ]
    df["is_urgent"] = [attention.is_urgent for attention in df["attention"]]
    return df, classification_metrics


def build_report(
    df: pd.DataFrame, now: datetime, warnings: list[DataWarning],
    classification_metrics: dict, include_details: bool,
) -> dict[str, Any]:
    unique = df.loc[df["canonical_row"] == df.index]
    counts = unique["category"].value_counts()

    messages: list[dict[str, Any]] = []
    for row in df.itertuples(index=False):
        item: dict[str, Any] = {
            "message_id": row.message_id,
            "category": row.category,
            "is_urgent": bool(row.is_urgent),
            "order_ref": row.order_ref,
            "duplicate_of": row.duplicate_of,
        }
        if include_details:
            item.update(
                {
                    "customer_id": row.customer_id,
                    "channel": row.channel,
                    "received_at": _iso(row.received_at),
                    "answered_at": _iso(row.answered_at),
                    "subject": row.subject,
                    "body": row.body,
                    "severity": row.severity,
                    "severity_hint": row.severity_hint,
                    "classification_source": row.classification_source,
                    "classification_fallback_reason": row.classification_fallback_reason,
                    "source_row": row.source_row,
                    "original_source_row": int(df.at[row.canonical_row, "source_row"]),
                    "group_answered_at": _iso(row.group_answered_at),
                    "attention_eligible": row.attention.eligible,
                    "business_minutes_left": row.attention.minutes_left,
                    "business_minutes_left_display": row.attention.display_minutes_left,
                }
            )
        messages.append(item)

    report = {
        "total_unique_messages": int(len(unique)),
        "category_counts": {str(k): int(v) for k, v in counts.items()},
        "urgent_message_ids": sorted(unique.loc[unique["is_urgent"].astype(bool), "message_id"].tolist()),
        "messages": messages,
    }
    if include_details:
        attention_rows = sorted(
            (row for row in unique.itertuples(index=False) if row.attention.eligible),
            key=lambda row: (row.attention.remaining, row.source_row),
        )
        report.update(
            attention_source_rows=[row.source_row for row in attention_rows],
            data_warnings=warnings,
            classification_metrics=classification_metrics,
            sla={
                "reference_time": _iso(now),
                "timezone": TEHRAN.key,
                "working_weekdays": [day + 1 for day in sorted(BUSINESS_WEEKDAYS)],
                "shift_start": BUSINESS_START.isoformat(timespec="minutes"),
                "shift_end": BUSINESS_END.isoformat(timespec="minutes"),
                "holidays": [day.isoformat() for day in sorted(HOLIDAYS)],
                "threshold_minutes": SLA_MINUTES,
            },
        )
    return report


def analyze(
    source: str | Path | IO[bytes] | IO[str],
    now: datetime | None = None,
    settings: Settings | None = None,
    include_details: bool = False,
) -> dict[str, Any]:
    settings = settings or get_settings()
    now = parse_now(now.isoformat() if now is not None else None)
    warnings: list[DataWarning] = []
    df, classification_metrics = enrich(load_messages(source, warnings), now, settings, warnings)
    for warning in warnings:
        logger.warning("CSV row %d: %s", warning["source_row"], warning["code"])
    logger.info("Classification: %s", classification_metrics)
    return build_report(df, now, warnings, classification_metrics, include_details)
