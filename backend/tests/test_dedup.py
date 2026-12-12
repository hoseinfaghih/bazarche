from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.dedup import canonical_rows, mark_duplicates, normalize_body
from app.ingest import load_messages


def test_normalize_body_whitespace_and_case() -> None:
    assert normalize_body("  Hello   THERE\n friend ") == "hello there friend"
    assert normalize_body("  يك\tCAFe\u0301 ۱۲! ") == "یک café ۱۲!"


def test_resent_message_marked_as_duplicate(sample_csv: Path) -> None:
    df = load_messages(sample_csv)
    assert canonical_rows(df).tolist() == [0, 1, 0, 3]
    assert mark_duplicates(df).tolist() == [None, None, "M001", None]


def test_same_text_from_different_customers_is_not_duplicate() -> None:
    df = pd.DataFrame(
        {
            "message_id": ["A", "B"],
            "customer_id": ["C1", "C2"],
            "body": ["Where is my parcel?", "Where is my parcel?"],
            "received_at": pd.to_datetime(["2026-10-26T08:00:00Z", "2026-10-26T08:05:00Z"]),
        }
    )
    assert canonical_rows(df).tolist() == [0, 1]


def test_original_uses_valid_chronology_then_csv_order() -> None:
    df = pd.DataFrame({
        "customer_id": ["C1", "C1", "C1", "C1", "", "", "C1", "C1", "C1"],
        "body": ["يك ۱۲!", "یک ۱۲!", "یک ۱۲!", "یک ۱۲!", "یک ۱۲!", "یک ۱۲!",
                 "یک 12!", "یک ۱۲.", "یک ۱۲!"],
        "received_at": pd.to_datetime([
            "2026-10-26", "2026-10-25", None, "2026-10-25", "2026-10-25", "2026-10-25",
            "2026-10-25", "2026-10-25", "2026-10-26",
        ]),
    })
    assert canonical_rows(df).tolist() == [1, 1, 1, 1, 4, 5, 6, 7, 1]
