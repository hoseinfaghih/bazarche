"""Load CSV records in file order and collect nonblocking data warnings."""
from __future__ import annotations

import csv
import io
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import IO

import pandas as pd

from .diagnostics import DataWarning, warn
from .timestamps import parse_timestamp

COLUMNS = [
    "message_id", "customer_id", "channel", "received_at", "answered_at",
    "subject", "body", "order_ref", "severity_hint",
]

# Accommodate a field as large as the dashboard's upload limit.
csv.field_size_limit(max(csv.field_size_limit(), 20 * 1024 * 1024))


def _read_records(stream: io.StringIO) -> Iterator[tuple[list[str], bool]]:
    reader = csv.reader(iter(stream.readline, ""), strict=True)
    while True:
        start = stream.tell()
        try:
            yield next(reader), False
        except StopIteration:
            return
        except csv.Error:
            # A broken quote can consume later physical lines. Recover the
            # current line and let the next record start on the following one.
            stream.seek(start)
            line = stream.readline()
            try:
                row = next(csv.reader([line]))
            except csv.Error:
                row = []
            reader = csv.reader(iter(stream.readline, ""), strict=True)
            yield row, True


def _read_time(
    value: str, column: str, row: int, warnings: list[DataWarning],
) -> pd.Timestamp | None:
    if not value.strip():
        if column == "received_at":
            warn(warnings, row, "missing_received_at")
        return None
    try:
        return parse_timestamp(value)
    except (ValueError, OverflowError):
        warn(warnings, row, f"invalid_{column}")
        return None


def load_messages(
    source: str | Path | IO[bytes] | IO[str], warnings: list[DataWarning] | None = None,
) -> pd.DataFrame:
    """Keep every identifiable CSV record, including rows with invalid fields."""
    warnings = [] if warnings is None else warnings
    content = Path(source).read_bytes() if isinstance(source, (str, Path)) else source.read()
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content.removeprefix("\ufeff")
    records = enumerate(_read_records(io.StringIO(text, newline="")), start=1)
    header_row, (header, malformed) = next(
        ((number, (fields, broken)) for number, (fields, broken) in records
         if broken or any(field.strip() for field in fields)),
        (1, ([], False)),
    )
    header = [column.strip() for column in header]
    positions = {column: header.index(column) for column in COLUMNS if column in header}
    if malformed or not positions:
        raise ValueError("CSV header has no usable support export schema")
    for column in COLUMNS:
        if column not in positions:
            warn(warnings, header_row, f"missing_column_{column}")
        elif header.count(column) > 1:
            warn(warnings, header_row, f"duplicate_column_{column}")

    messages = []
    for row_number, (fields, malformed) in records:
        if not malformed and not any(field.strip() for field in fields):
            continue
        if malformed:
            warn(warnings, row_number, "malformed_csv_record")
        if len(fields) != len(header):
            warn(warnings, row_number, "unexpected_field_count")
        row = dict.fromkeys(COLUMNS, "")
        row.update({column: fields[pos] for column, pos in positions.items() if pos < len(fields)})
        row["source_row"] = row_number
        for column in ("message_id", "customer_id", "channel", "body"):
            if not row[column].strip():
                warn(warnings, row_number, f"missing_{column}")
        row["severity_hint"] = row["severity_hint"].strip().lower()
        if row["severity_hint"] not in ("", "low", "medium", "high"):
            warn(warnings, row_number, "invalid_severity_hint")
        received = _read_time(row["received_at"], "received_at", row_number, warnings)
        answered = _read_time(row["answered_at"], "answered_at", row_number, warnings)
        if answered is not None:
            if received is None:
                warn(warnings, row_number, "unverifiable_answered_at")
                answered = None
            elif answered < received:
                warn(warnings, row_number, "answer_before_receipt")
                answered = None
        row.update(received_at=received, answered_at=answered)
        messages.append(row)

    id_counts = Counter(row["message_id"] for row in messages if row["message_id"].strip())
    for row in messages:
        if id_counts[row["message_id"]] > 1:
            warn(warnings, row["source_row"], "duplicate_message_id")
    df = pd.DataFrame(messages, columns=[*COLUMNS, "source_row"])
    for column in ("received_at", "answered_at"):
        df[column] = pd.to_datetime(df[column], utc=True)
    return df
