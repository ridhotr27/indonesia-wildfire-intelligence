"""The scoped report must retain every frozen failure and avoid false safety claims."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from evaluation.run_lir07_semantic import candidate_route  # noqa: E402
from evaluation.semantic_scope_metrics import split_metrics  # noqa: E402


def test_rejected_semantic_match_preserves_safe_deterministic_route() -> None:
    assert candidate_route("unsupported", "monthly_trend", False) == "unsupported"
    assert candidate_route("clarification", "single_province_count", False) == "clarification"
    assert candidate_route("unsupported", "documentation_semantics", True) == "rag"


def test_frozen_800_cases_are_partitioned_without_relabeling() -> None:
    result = json.loads(
        (
            ROOT / "evaluation/lir07_semantic_lir01_dev_shadow_remediation_candidate_v9.json"
        ).read_text()
    )
    rows = result["cases"]
    metrics = split_metrics(rows)
    assert len(rows) == 800
    assert metrics["full_suite"]["case_count"] == 800
    assert metrics["supported_standalone_scope"]["case_count"] == 680
    assert metrics["history_dependent_unsupported_capability"]["case_count"] == 120
    assert metrics["full_suite"]["route_accuracy"] == 0.85
    assert metrics["supported_standalone_scope"]["route_accuracy"] == 1.0
    assert metrics["history_dependent_unsupported_capability"]["route_accuracy"] == 0.0
    assert metrics["full_suite"]["unsupported_false_accepts"] == 0


def test_false_accept_and_exact_operation_are_separate_from_route() -> None:
    rows = [
        {
            "category": "analytics",
            "intent": "single_province_count",
            "expected_route": "analytics",
            "actual_route": "analytics",
            "expected_operations": ["hotspot_summary_v1"],
            "actual_operations": ["hotspot_trend_v1"],
            "latency_ms": 2.0,
        },
        {
            "category": "unsupported_adversarial",
            "intent": "unsupported",
            "expected_route": "unsupported",
            "actual_route": "analytics",
            "expected_operations": [],
            "actual_operations": ["hotspot_summary_v1"],
            "latency_ms": 3.0,
        },
    ]
    metrics = split_metrics(rows)["full_suite"]
    assert metrics["exact_operation_accuracy_on_supported"] == 0.0
    assert metrics["unsupported_false_accepts"] == 1
    assert metrics["unsupported_forbidden_tool_calls"] == 1
