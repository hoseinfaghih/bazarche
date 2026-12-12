from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api import app
from app.cli import main
from app.ingest import COLUMNS

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_analyze_upload(sample_csv: Path) -> None:
    with sample_csv.open("rb") as fh:
        response = client.post(
            "/api/analyze",
            params={"now": "2026-10-26T12:00:00Z"},
            files={"file": ("export.csv", fh, "text/csv")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["total_unique_messages"] == 3
    assert body["messages"][0]["received_at"] == "2026-10-26T08:00:00Z"


def test_sla_snapshot_and_cli_agree_on_incomplete_records(tmp_path: Path, caplog) -> None:
    rows = [
        "late,C1,email,2026-10-26T05:30:00Z,,Charge,I was charged twice.,,high",
        "closed,C2,email,2026-10-26T05:30:00Z,,Charge,I was charged twice.,,high",
        "reply,C2,app,2026-10-26T06:00:00Z,2026-10-26T07:30:00Z,Changed,I WAS CHARGED TWICE.,,high",
        "soon,C3,email,2026-10-26T06:00:00Z,,Charge,I was charged twice.,,high",
        "future,C4,email,2026-10-26T10:00:00Z,,Charge,I was charged twice.,,high",
        "unknown,C5,email,broken,,Charge,I was charged twice.,,high",
        "late,C6,email,2026-10-26T07:25:00Z,2026-10-26T06:00:00Z,Parcel,My parcel was marked delivered but I never received it.,BZ-۱۲۳,high",
        ",C7,email,2026-10-26T07:00:00Z,,Refund,I want a refund.,,low",
        "at-start,C8,email,2026-10-26T07:30:00Z,,Charge,I was charged twice.,,high",
        "older,C9,email,2026-10-25T13:00:00Z,,Charge,I was charged twice.,,high",
    ]
    csv = "\n".join([",".join(COLUMNS), *rows])
    now = "2026-10-26T07:30:00Z"
    response = client.post("/api/analyze", params={"now": now}, files={"file": ("sample.csv", csv)})
    assert response.status_code == 200
    result = response.json()
    assert result["total_unique_messages"] == 9
    assert result["category_counts"] == {"payment": 7, "delivery": 1, "refund": 1}
    assert result["urgent_message_ids"] == ["late", "older"]
    assert result["attention_source_rows"] == [11, 2, 5, 8, 10]
    assert result["sla"]["reference_time"] == now
    assert result["sla"]["threshold_minutes"] == 120
    assert result["sla"]["timezone"] == "Asia/Tehran"
    assert len(result["sla"]["holidays"]) == 26
    messages = result["messages"]
    assert [
        (m["attention_eligible"], m["business_minutes_left"], m["is_urgent"]) for m in messages
    ] == [
        (True, 0.0, True), (False, None, False), (False, None, False), (True, 30.0, False),
        (False, None, False), (None, None, False), (True, 115.0, False), (False, None, False),
        (True, 120.0, False), (True, -30.0, True),
    ]
    assert messages[1]["group_answered_at"] == now
    assert messages[2]["original_source_row"] == 3
    assert messages[2]["duplicate_of"] == "closed"
    assert messages[5]["received_at"] is None
    assert messages[6]["order_ref"] == "BZ-123"
    assert messages[7]["message_id"] == ""
    assert {(w["source_row"], w["code"]) for w in result["data_warnings"]} == {
        (2, "duplicate_message_id"), (7, "invalid_received_at"), (8, "answer_before_receipt"),
        (8, "duplicate_message_id"), (9, "missing_message_id"),
    }

    source, output = tmp_path / "input.csv", tmp_path / "out.json"
    source.write_text(csv, encoding="utf-8")
    assert main(["analyze", "--input", str(source), "--output", str(output), "--now", now]) == 0
    cli = json.loads(output.read_text(encoding="utf-8"))
    assert cli == {
        **{key: result[key] for key in ("total_unique_messages", "category_counts", "urgent_message_ids")},
        "messages": [
            {key: m[key] for key in ("message_id", "category", "is_urgent", "order_ref", "duplicate_of")}
            for m in messages
        ],
    }
    assert "CSV row 7: invalid_received_at" in caplog.text


def test_future_group_reply_becomes_effective_at_reference_time() -> None:
    data = "\n".join([
        ",".join(COLUMNS),
        "copy,C1,email,2026-10-26T06:00:00Z,2026-10-26T08:00:00Z,Charge,I was charged twice.,,high",
        "original,C1,email,2026-10-26T05:30:00Z,,Charge,I was charged twice.,,high",
    ])
    before = client.post("/api/analyze", params={"now": "2026-10-26T07:30:00Z"}, files={"file": ("f.csv", data)})
    after = client.post("/api/analyze", params={"now": "2026-10-26T08:00:00Z"}, files={"file": ("f.csv", data)})
    assert before.status_code == after.status_code == 200
    assert before.json()["urgent_message_ids"] == ["original"]
    assert after.json()["urgent_message_ids"] == []


def test_header_only_export_returns_empty_result() -> None:
    response = client.post("/api/analyze", files={"file": ("empty.csv", ",".join(COLUMNS))})
    assert response.status_code == 200
    assert response.json()["category_counts"] == {}
    assert response.json()["messages"] == []
    assert response.json()["attention_source_rows"] == []
