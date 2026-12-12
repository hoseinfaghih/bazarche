"""Reproduce the phase-03 benchmark using the fixed, manually labeled development slice."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from app.analysis import parse_now
from app.classify import classify_keywords, classify_messages
from app.config import CATEGORIES, SEVERITIES, get_settings
from app.dedup import canonical_rows
from app.ingest import load_messages
from app.urgency import evaluate_attention

ROOT = Path(__file__).resolve().parents[2]
MODEL = "gpt-4.1-mini-2025-04-14"
REFERENCE_TIME = "2026-08-24T07:00:00Z"


def _fraction(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def _binary(expected: list, actual: list, label) -> dict:
    pairs = list(zip(expected, actual, strict=True))
    tp = sum(left == right == label for left, right in pairs)
    fp = sum(left != label and right == label for left, right in pairs)
    fn = sum(left == label and right != label for left, right in pairs)
    return {"precision": _fraction(tp, tp + fp), "recall": _fraction(tp, tp + fn),
            "f1": _fraction(2 * tp, 2 * tp + fp + fn),
            "tp": tp, "fp": fp, "fn": fn, "support": tp + fn}


def _evaluate(labels: list, predictions: list, expected_urgent: list, urgent: list) -> dict:
    expected_categories = [category for _, category, *_ in labels]
    predicted_categories = [category for category, _ in predictions]
    scores = {
        category: _binary(expected_categories, predicted_categories, category)
        for category in CATEGORIES
    }
    return {
        "accuracy": _fraction(
            sum(expected == actual for expected, actual in zip(expected_categories, predicted_categories)),
            len(labels),
        ),
        "macro_f1": round(sum(score["f1"] or 0 for score in scores.values()) / len(scores), 6),
        "category_scores": scores,
        "confusion_matrix": {
            category: [sum(actual == output and expected == category
                           for expected, actual in zip(expected_categories, predicted_categories))
                       for output in CATEGORIES]
            for category in CATEGORIES
        },
        "high_severity": _binary([row[2] for row in labels], [row[1] for row in predictions], "high"),
        "urgency": _binary(expected_urgent, urgent, True),
        "errors": [
            {"message_id": label[0], "expected": label[1:3], "observed": list(prediction),
             "expected_urgent": expected, "observed_urgent": actual}
            for label, prediction, expected, actual in zip(labels, predictions, expected_urgent, urgent)
            if label[1:3] != list(prediction) or expected != actual
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="use the authorized pilot endpoint")
    parser.add_argument("--validation", action="store_true", help="score the separate offline validation slice")
    parser.add_argument("--cache", type=Path, help="use a dedicated pilot SQLite cache")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.live and args.validation:
        parser.error("the validation slice is offline only")
    if args.live and (not settings.llm_base_url or settings.llm_model != MODEL or not args.cache):
        parser.error(f"--live requires LLM_BASE_URL, LLM_MODEL={MODEL} and --cache")
    sample_name, sample_size = ("validation", 32) if args.validation else ("development", 48)
    labels = json.loads((ROOT / "reports" / "phase-03" / f"{sample_name}-labels.json").read_text(encoding="utf-8"))
    if len(labels) != sample_size or len({label[0] for label in labels}) != sample_size:
        parser.error(f"this benchmark requires the fixed slice of {sample_size} distinct development messages")
    if any(label[1] not in CATEGORIES or label[2] not in SEVERITIES for label in labels):
        parser.error("invalid reference label")

    frame = load_messages(ROOT / "data" / "messages_sample.csv")
    originals = canonical_rows(frame)
    frame["group_answered_at"] = frame.groupby(originals)["answered_at"].transform("min")
    frame = frame.loc[originals == frame.index].set_index("message_id")
    sample = frame.loc[[label[0] for label in labels]].reset_index()
    now = parse_now(REFERENCE_TIME)

    def urgency(severities: list[str]) -> list[bool]:
        return [
            evaluate_attention(severity, row.received_at, row.group_answered_at, now, canonical=True).is_urgent
            for severity, row in zip(severities, sample.itertuples(index=False), strict=True)
        ]

    expected_urgent = urgency([row[2] for row in labels])
    start = perf_counter()
    baseline = [(classify_keywords(row.subject, row.body), row.severity_hint)
                for row in sample.itertuples(index=False)]
    baseline_elapsed = round(perf_counter() - start, 6)
    offline_settings = replace(settings, llm_base_url=None)
    local, local_usage = classify_messages(sample, offline_settings)

    def score(predictions: list, usage: dict) -> dict:
        scored = _evaluate(labels, predictions, expected_urgent, urgency([s for _, s in predictions]))
        scored["usage"] = usage
        scored["invalid_output_rate"] = _fraction(
            usage.get("predictions_rejected", 0), usage.get("predictions_expected", 0)
        )
        return scored

    report = {
        "slice": sample_name,
        "messages": len(labels),
        "language_counts": dict(Counter(row[3] for row in labels)),
        "reference_time": REFERENCE_TIME,
        "category_order": list(CATEGORIES),
        "legacy_keyword_and_hint": score(baseline, {"requests": 0, "elapsed_seconds": baseline_elapsed}),
        "local_rules_and_fallback": score([(a.result.category, a.result.severity) for a in local], local_usage),
    }
    if args.live:
        pilot = replace(settings, llm_batch_size=16, llm_request_budget=6,
                        llm_cache_path=args.cache)
        hybrid, usage = classify_messages(sample, pilot)
        report["live_hybrid"] = score([(a.result.category, a.result.severity) for a in hybrid], usage)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
