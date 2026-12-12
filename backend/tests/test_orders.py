from __future__ import annotations

import pytest

from app.orders import extract_order_ref


def test_order_ref_from_field() -> None:
    assert extract_order_ref("BZ-48219", "") == "BZ-48219"


def test_order_ref_from_body_when_field_empty() -> None:
    assert extract_order_ref("", "my order bz-77310 is late") == "BZ-77310"
    assert extract_order_ref("", "no order mentioned") is None


@pytest.mark.parametrize(("field", "body", "expected"), [
    ("BZ-۰۱۲۳", "", "BZ-0123"),
    ("", "سفارش (bz-١٢۳)", "BZ-123"),
    ("Invalid BZ-22", "order bz-12۳", "BZ-123"),
    ("", "XBZ-123 or BZ-12abc then BZ-456", "BZ-456"),
    ("BZ-7", "BZ-8 then BZ-9", "BZ-7"),
    ("", "BZ-8 then BZ-9", "BZ-8"),
    ("BZ-１２３", "", None),
])
def test_order_token_normalization(field: str, body: str, expected: str | None) -> None:
    assert extract_order_ref(field, body) == expected


def test_order_conflicts_and_multiple_distinct_numbers_are_diagnosed() -> None:
    warnings = []
    assert extract_order_ref("BZ-۱", "BZ-١ / BZ-۲", row=2, warnings=warnings) == "BZ-1"
    assert warnings == [
        {"source_row": 2, "code": "order_ref_conflict"},
        {"source_row": 2, "code": "multiple_order_refs_in_body"},
    ]
