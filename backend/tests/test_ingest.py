from __future__ import annotations

from io import BytesIO, StringIO
from pathlib import Path

import pandas as pd
import pytest

from app.analysis import parse_now
from app.ingest import COLUMNS, load_messages

HEADER = ",".join(COLUMNS)


def test_loads_all_clean_rows(sample_csv: Path) -> None:
    df = load_messages(sample_csv)
    assert list(df["message_id"]) == ["M001", "M002", "M003", "M004"]
    assert "does not work" in df.loc[3, "body"]


def test_iso_timestamps_are_utc(sample_csv: Path) -> None:
    df = load_messages(sample_csv)
    assert df.loc[0, "received_at"] == pd.Timestamp("2026-10-26T08:00:00Z")
    assert str(df["received_at"].dt.tz) == "UTC"
    assert pd.isna(df.loc[1, "answered_at"])


@pytest.mark.parametrize(("value", "utc"), [
    ("۱۴۰۵/۰۵/۲۳ ۰۶:۵۴", "2026-08-14T03:24:00Z"),
    ("1405/05/23 06:54+02:00", "2026-08-14T04:54:00Z"),
    ("١٤٠٥/٠٥/٢٣ ٠٦:٥٤", "2026-08-14T03:24:00Z"),
    ("2026-08-14T06:54:00", "2026-08-14T03:24:00Z"),
    ("2026-08-14T06:54:00-04:00", "2026-08-14T10:54:00Z"),
    ("2026-08-14T06:54:00.123456789Z", "2026-08-14T06:54:00.123456789Z"),
    ("1403/12/30 00:00", "2025-03-19T20:30:00Z"),
])
def test_export_and_reference_time_share_parser(value: str, utc: str) -> None:
    expected = pd.Timestamp(utc)
    assert parse_now(value) == expected
    content = f"{HEADER}\nM1,C1,email,{value},,Subject,Body,,high"
    assert load_messages(StringIO(content)).loc[0, "received_at"] == expected


def test_bom_and_exact_ids_and_body_are_preserved() -> None:
    content = f'{HEADER}\r\n 001 ,C1,email,2026-10-26T08:00:00Z,,Title,"  يك\r\nLine  ",,low'
    df = load_messages(BytesIO(content.encode("utf-8-sig")))
    assert df.loc[0, "message_id"] == " 001 "
    assert df.loc[0, "body"] == "  يك\r\nLine  "


def test_unsupported_file_encoding_is_rejected() -> None:
    with pytest.raises(UnicodeDecodeError):
        load_messages(BytesIO(HEADER.encode("utf-16")))


def test_invalid_and_short_records_between_valid_rows_are_kept() -> None:
    warnings = []
    content = (
        f"{HEADER}\n"
        "A,C1,email,2026-10-26T08:00:00Z,bad,S,Body,,high\n"
        ",C2,email,bad,2026-10-26T08:00:00Z,S,Body2,,high\n"
        "SHORT,C3\n"
        "A,C4,email,2026-10-26T08:00:00Z,2026-10-26T07:59:00Z,S,Body4,,high\n"
        "  \n"
    )
    df = load_messages(StringIO(content), warnings)
    assert list(df["message_id"]) == ["A", "", "SHORT", "A"]
    assert df["answered_at"].isna().all()
    assert {(w["source_row"], w["code"]) for w in warnings} >= {
        (2, "invalid_answered_at"), (2, "duplicate_message_id"),
        (3, "missing_message_id"), (3, "invalid_received_at"),
        (3, "unverifiable_answered_at"), (4, "unexpected_field_count"),
        (5, "duplicate_message_id"), (5, "answer_before_receipt"),
    }


def test_broken_quoted_row_does_not_swallow_following_row() -> None:
    warnings = []
    content = (
        f"{HEADER}\n"
        'Broken,C1,email,2026-10-26T08:00:00Z,,Subject,"unclosed body\n'
        "Next,C2,email,2026-10-26T08:30:00Z,,Subject,Second body,,high\n"
    )
    df = load_messages(StringIO(content), warnings)
    assert list(df["message_id"]) == ["Broken", "Next"]
    assert {"source_row": 2, "code": "malformed_csv_record"} in warnings


def test_missing_columns_on_readable_header_do_not_prevent_ingest() -> None:
    warnings = []
    df = load_messages(StringIO("\nmessage_id,body\nM1,written body"), warnings)
    assert df.loc[0, "source_row"] == 3
    assert df.loc[0, "message_id"] == "M1"
    assert df.loc[0, "body"] == "written body"
    assert {"source_row": 2, "code": "missing_column_received_at"} in warnings
