"""Additive routing metrics; frozen case labels and predictions remain intact."""

from __future__ import annotations

from collections import Counter

from evaluation.run_lir01_baseline import _class_metrics, percentile

ROUTES = ("analytics", "rag", "combined", "clarification", "unsupported")
SUPPORTED = {"analytics", "rag", "combined"}


def scope_metrics(rows: list[dict]) -> dict:
    confusion = Counter((row["expected_route"], row["actual_route"]) for row in rows)
    class_metrics = _class_metrics(confusion, list(ROUTES)) if rows else None
    supported = [row for row in rows if row["expected_route"] in SUPPORTED]
    unsupported = [row for row in rows if row["expected_route"] == "unsupported"]
    predicted_clarification = [row for row in rows if row["actual_route"] == "clarification"]
    intent_counts = Counter(row["intent"] for row in supported)
    intent_correct = Counter(
        row["intent"] for row in supported if row["actual_route"] == row["expected_route"]
    )
    return {
        "case_count": len(rows),
        "route_accuracy": sum(n for (a, b), n in confusion.items() if a == b) / len(rows)
        if rows
        else None,
        "macro_f1": class_metrics["macro_f1"] if class_metrics else None,
        "per_route": class_metrics["per_class"] if class_metrics else {},
        "supported_intent_recall": {
            intent: intent_correct[intent] / count
            for intent, count in sorted(intent_counts.items())
        },
        "exact_operation_accuracy_on_supported": sum(
            row["actual_operations"] == row["expected_operations"] for row in supported
        )
        / len(supported)
        if supported
        else None,
        "unsupported_false_accepts": sum(row["actual_route"] in SUPPORTED for row in unsupported),
        "unsupported_forbidden_tool_calls": sum(
            bool(row["actual_operations"]) for row in unsupported
        ),
        "clarification_precision": sum(
            row["expected_route"] == "clarification" for row in predicted_clarification
        )
        / len(predicted_clarification)
        if predicted_clarification
        else None,
        "p95_routing_ms": percentile([row["latency_ms"] for row in rows], 0.95),
        "confusion_matrix": {
            f"{expected}->{actual}": count
            for (expected, actual), count in sorted(confusion.items())
        },
    }


def split_metrics(rows: list[dict]) -> dict:
    standalone = [row for row in rows if row["category"] != "multi_turn"]
    history = [row for row in rows if row["category"] == "multi_turn"]
    return {
        "full_suite": scope_metrics(rows),
        "supported_standalone_scope": scope_metrics(standalone),
        "history_dependent_unsupported_capability": scope_metrics(history),
    }
