"""Nonblocking, content-free export diagnostics."""
from typing import TypedDict


class DataWarning(TypedDict):
    source_row: int
    code: str


def warn(warnings: list[DataWarning], row: int, code: str) -> None:
    warnings.append({"source_row": row, "code": code})
