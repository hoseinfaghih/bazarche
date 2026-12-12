"""Order reference extraction."""
from __future__ import annotations

import re

from .diagnostics import DataWarning, warn
from .timestamps import ASCII_DIGITS

_FIELD = re.compile(r"BZ-([0-9]+)", re.IGNORECASE)
_IN_TEXT = re.compile(r"(?<!\w)BZ-([0-9]+)(?!\w)", re.IGNORECASE)


def extract_order_ref(
    order_ref: str | None, body: str | None,
    *, row: int = 0, warnings: list[DataWarning] | None = None,
) -> str | None:
    """Prefer the explicit ``order_ref`` field; fall back to scanning the body."""
    field = (order_ref or "").strip().translate(ASCII_DIGITS)
    match = _FIELD.fullmatch(field)
    explicit = f"BZ-{match[1]}" if match else None
    text_refs = list(dict.fromkeys(
        f"BZ-{m[1]}" for m in _IN_TEXT.finditer((body or "").translate(ASCII_DIGITS))
    ))
    if warnings is not None:
        if field and explicit is None:
            warn(warnings, row, "invalid_order_ref")
        if explicit and any(ref != explicit for ref in text_refs):
            warn(warnings, row, "order_ref_conflict")
        if len(text_refs) > 1:
            warn(warnings, row, "multiple_order_refs_in_body")
    return explicit or next(iter(text_refs), None)
