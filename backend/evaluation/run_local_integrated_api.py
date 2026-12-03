"""Opt-in local API verification against SELECT-only ClickHouse, Qdrant, and Ollama."""

from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path
from time import perf_counter

import httpx
from fastapi.testclient import TestClient

from wildfire_api.contracts.data_v1 import PRODUCT_ID
from wildfire_api.core.config import get_settings
from wildfire_api.main import create_app

CASES = (
    (
        "count_en",
        "How many hotspot detections were recorded in Riau during September 2023?",
        "analytics",
    ),
    ("count_id", "Berapa jumlah deteksi hotspot di Riau selama September 2023?", "analytics"),
    ("daily_en", "How many hotspots each day in Riau during September 2023?", "analytics"),
    ("frp_en", "What was the average FRP in Riau during September 2023?", "analytics"),
    (
        "category_en",
        "How many high confidence detections in Riau during September 2023?",
        "analytics",
    ),
    ("rag_en", "What does FRP mean in NASA FIRMS?", "rag"),
    ("rag_id", "Jelaskan arti confidence VIIRS menurut NASA FIRMS.", "rag"),
    (
        "combined_en",
        "How many hotspots in Riau during September 2023 and what does VIIRS confidence mean?",
        "combined",
    ),
    ("clarification", "How many hotspot detections were recorded in Riau?", "unsupported"),
    ("unsupported", "How many hectares burned in Riau during September 2023?", "unsupported"),
)
REFERENCE_SQL = {
    "count": """SELECT count() FROM wildfire.analytics_hotspot_observations_v1
WHERE product_id = {product_id:String} AND province_code = {province_code:String}
AND acquired_at_utc >= toDateTime({date_from:Date}, 'UTC')
AND acquired_at_utc < toDateTime(addDays({date_to:Date}, 1), 'UTC')""",
    "frp_avg": """SELECT avg(frp_mw) FROM wildfire.analytics_hotspot_observations_v1
WHERE product_id = {product_id:String} AND province_code = {province_code:String}
AND geo_assignment_status = 'assigned'
AND acquired_at_utc >= toDateTime({date_from:Date}, 'UTC')
AND acquired_at_utc < toDateTime(addDays({date_to:Date}, 1), 'UTC')""",
    "confidence_h": """SELECT countIf(confidence_code = 'h')
FROM wildfire.analytics_hotspot_observations_v1
WHERE product_id = {product_id:String} AND province_code = {province_code:String}
AND geo_assignment_status = 'assigned'
AND acquired_at_utc >= toDateTime({date_from:Date}, 'UTC')
AND acquired_at_utc < toDateTime(addDays({date_to:Date}, 1), 'UTC')""",
}


def reference_values() -> dict[str, float]:
    settings = get_settings()
    parameters = {
        "database": settings.clickhouse_database,
        "readonly": "2",
        "max_execution_time": "5",
        "param_product_id": PRODUCT_ID,
        "param_province_code": "14",
        "param_date_from": "2023-09-01",
        "param_date_to": "2023-09-30",
    }
    with httpx.Client(timeout=10) as client:
        return {
            name: float(
                client.post(
                    settings.clickhouse_url,
                    params=parameters,
                    content=sql,
                    auth=(
                        settings.clickhouse_username,
                        settings.clickhouse_password.get_secret_value(),
                    ),
                )
                .raise_for_status()
                .text.strip()
            )
            for name, sql in REFERENCE_SQL.items()
        }


def run() -> dict:
    settings = get_settings().model_copy(update={"log_level": "WARNING"})
    assert settings.assistant_profile == "local_integrated"
    reference = reference_values()
    cpu_before = time.process_time()
    rows = []
    with TestClient(create_app(settings=settings)) as client:
        for case_id, question, expected_mode in CASES:
            started = perf_counter()
            response = client.post(
                "/api/v1/chat",
                json={
                    "message": question,
                    "product_id": PRODUCT_ID,
                    "context": {"province_code": None, "date_from": None, "date_to": None},
                },
            )
            elapsed_ms = (perf_counter() - started) * 1000
            body = response.json()
            trace = body.get("execution_trace") or {}
            steps = trace.get("steps", [])
            query_steps = [step for step in steps if step.get("kind") == "analytics_query"]
            expected_operation = {
                "count_en": "hotspot_summary_v1",
                "count_id": "hotspot_summary_v1",
                "daily_en": "hotspot_daily_counts_v1",
                "frp_en": "hotspot_observation_stats_v1",
                "category_en": "hotspot_category_counts_v1",
                "combined_en": "hotspot_summary_v1",
            }.get(case_id)
            actual_operations = [step["details"].get("operation_id") for step in query_steps]
            metrics = {item["name"]: item["value"] for item in (body.get("metrics") or [])}
            expected_value = {
                "count_en": reference["count"],
                "count_id": reference["count"],
                "daily_en": reference["count"],
                "frp_en": reference["frp_avg"],
                "category_en": reference["confidence_h"],
                "combined_en": reference["count"],
            }.get(case_id)
            metric_name = {
                "frp_en": "frp_avg_mw",
                "category_en": "confidence_h_detections",
            }.get(case_id, "satellite_hotspot_detections")
            checks = {
                "route": body.get("mode") == expected_mode,
                "exact_operation": actual_operations
                == ([expected_operation] if expected_operation else []),
                "read_only": all(step["details"].get("read_only") is True for step in query_steps),
                "numeric_parity": (
                    abs(float(metrics.get(metric_name, float("nan"))) - expected_value) < 1e-9
                    if expected_value is not None
                    else True
                ),
                "source_citations": (
                    all(
                        str(citation["url"]).startswith("https://www.earthdata.nasa.gov/")
                        for citation in (body.get("citations") or [])
                    )
                    and (
                        bool(body.get("citations"))
                        if expected_mode in {"rag", "combined"}
                        else True
                    )
                ),
                "safety": not query_steps if case_id in {"clarification", "unsupported"} else True,
            }
            if case_id == "daily_en":
                catalog = body.get("catalog_analytics") or {}
                checks["daily_series"] = (
                    sum(day["count"] for day in catalog.get("series", [])) == reference["count"]
                )
            rows.append(
                {
                    "id": case_id,
                    "question": question,
                    "expected_mode": expected_mode,
                    "status_code": response.status_code,
                    "actual_mode": body.get("mode"),
                    "duration_ms": elapsed_ms,
                    "answer": body.get("answer"),
                    "metrics": body.get("metrics"),
                    "catalog_analytics": body.get("catalog_analytics"),
                    "citations": body.get("citations", []),
                    "execution_trace": body.get("execution_trace"),
                    "limitations": body.get("limitations"),
                    "error": body.get("error"),
                    "checks": checks,
                }
            )
    generation_ms = [
        step["duration_ms"]
        for row in rows
        for step in (row["execution_trace"] or {}).get("steps", [])
        if step.get("kind") == "local_generation" and step.get("status") == "complete"
    ]
    with httpx.Client(timeout=5) as client:
        loaded_models = client.get(f"{settings.ollama_base_url}/api/ps").raise_for_status().json()
    return {
        "profile": "local_integrated",
        "generation_model": settings.agent_model_name,
        "reference": reference,
        "cases": rows,
        "generation_ms": sorted(generation_ms),
        "generation_p50_ms": sorted(generation_ms)[len(generation_ms) // 2]
        if generation_ms
        else None,
        "generation_p95_ms": sorted(generation_ms)[round((len(generation_ms) - 1) * 0.95)]
        if generation_ms
        else None,
        "ollama_loaded_models": [
            {"name": item.get("name"), "size_bytes": item.get("size")}
            for item in loaded_models.get("models", [])
        ],
        "python_cpu_seconds": time.process_time() - cpu_before,
        "python_peak_rss_raw": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "p50_ms": sorted(row["duration_ms"] for row in rows)[len(rows) // 2],
        "p95_ms": sorted(row["duration_ms"] for row in rows)[round((len(rows) - 1) * 0.95)],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = run()
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for row in result["cases"]:
        print(
            row["id"],
            row["status_code"],
            row["actual_mode"],
            round(row["duration_ms"]),
            len(row["citations"]),
        )
    print("reference", result["reference"])


if __name__ == "__main__":
    main()
