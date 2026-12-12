"""Duplicate detection: the same customer resending the same text."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

_WHITESPACE = re.compile(r"\s+")
_BODY_CHARACTERS = str.maketrans(
    "يكABCDEFGHIJKLMNOPQRSTUVWXYZ", "یکabcdefghijklmnopqrstuvwxyz"
)


def normalize_body(text: str) -> str:
    """Canonical form of a message body used for duplicate comparison.

    Applies NFC, collapses whitespace, and normalizes Arabic Yeh/Kaf and
    ASCII letter case. The original text remains available for classification.
    """
    text = unicodedata.normalize("NFC", text or "")
    text = _WHITESPACE.sub(" ", text)
    return text.strip().translate(_BODY_CHARACTERS)


def dedup_key(customer_id: str, body: str) -> tuple[str, str] | None:
    customer = customer_id.strip()
    text = normalize_body(body)
    if not customer or not text:
        return None
    return customer, text


def canonical_rows(df: pd.DataFrame) -> pd.Series:
    """Map each row to its original, using file order to break timestamp ties."""
    keys = [dedup_key(c, b) for c, b in zip(df["customer_id"], df["body"])]
    order = df.assign(_key=keys, _pos=range(len(df))).sort_values(
        ["received_at", "_pos"], na_position="last"
    )

    canonical_for_key: dict[tuple[str, str], int] = {}
    originals = {
        idx: idx if key is None else canonical_for_key.setdefault(key, idx)
        for idx, key in zip(order.index, order["_key"])
    }
    return pd.Series(originals, dtype="int64").reindex(df.index)


def mark_duplicates(df: pd.DataFrame, originals: pd.Series | None = None) -> pd.Series:
    """Return each resend's original message ID for the external contract."""
    if originals is None:
        originals = canonical_rows(df)
    return originals.map(df["message_id"]).where(originals != df.index, None)
