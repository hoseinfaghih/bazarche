from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from app.analysis import analyze, parse_now
from app.cli import main
from app.config import Settings
from app.ingest import COLUMNS
from app.llm import BatchResult, Classification, LLMClient


def test_category_counts_use_unique_messages(sample_csv: Path) -> None:
    report = analyze(sample_csv, now=parse_now("2026-10-26T10:00:00Z"))
    assert report["total_unique_messages"] == 3
    assert sum(report["category_counts"].values()) == 3
    assert report["category_counts"]["delivery"] == 1
    assert report["category_counts"]["account"] == 1


def test_cli_writes_output_schema(sample_csv: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    assert main(["analyze", "--input", str(sample_csv), "--output", str(out),
                 "--now", "2026-10-26T12:00:00Z"]) == 0

    report = json.loads(out.read_text(encoding="utf-8"))
    assert set(report) == {"total_unique_messages", "category_counts",
                           "urgent_message_ids", "messages"}
    assert len(report["messages"]) == 4
    first = report["messages"][0]
    assert set(first) == {"message_id", "category", "is_urgent", "order_ref", "duplicate_of"}
    assert first["order_ref"] == "BZ-10234"
    assert report["messages"][2]["duplicate_of"] == "M001"
    assert report["urgent_message_ids"] == ["M002"]


def test_llm_classification_uses_row_position_for_repeated_ids(monkeypatch, tmp_path) -> None:
    def classify_batch(self, client, messages, usage):
        assert [m["id"] for m in messages] == ["m1", "m2"]
        return BatchResult({"m2": Classification("payment", "low"),
                            "m1": Classification("delivery", "medium")}, {})

    monkeypatch.setattr(LLMClient, "classify_batch", classify_batch)
    csv = "\n".join([
        ",".join(COLUMNS),
        "same,C1,email,2026-10-26T05:30:00Z,,Parcel,Where is the second shipment?,,low",
        "same,C2,email,2026-10-26T05:30:00Z,,Payment,The card shows two pending transactions.,,low",
    ])
    settings = Settings("http://mock.invalid/v1", None, "test-model", 1,
                        llm_cache_path=tmp_path / "cache.sqlite3")
    report = analyze(StringIO(csv), now=parse_now("2026-10-26T07:30:00Z"), settings=settings)
    assert [m["category"] for m in report["messages"]] == ["delivery", "payment"]
