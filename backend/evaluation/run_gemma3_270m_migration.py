"""Paired, fixed-evidence local generation evaluation for Qwen 0.5B and Gemma 270M."""

from __future__ import annotations

import argparse
import asyncio
import json
import resource
import statistics
import subprocess
from pathlib import Path
from time import perf_counter

from wildfire_api.agent.intent_router import DeterministicIntentRouter
from wildfire_api.llm.ollama import OllamaAnswerGenerator, OllamaEmbeddings, OllamaHttpClient
from wildfire_api.rag.index import load_manifest
from wildfire_api.rag.persistence import load_persistent_index

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("qwen2.5:0.5b", "gemma3:270m")
IDS = ("R01", "R02", "R03", "R04", "R05", "C01", "C02", "A01", "A02", "U01", "U02")


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    return sorted(values)[round((len(values) - 1) * fraction)]


def ollama_rss_kib() -> int | None:
    result = subprocess.run(
        ["ps", "-axo", "rss=,command="], capture_output=True, text=True, check=True
    )
    values = []
    for line in result.stdout.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) == 2 and "/Applications/Ollama.app/Contents/Resources/ollama" in parts[1]:
            values.append(int(parts[0]))
    return sum(values) if values else None


async def run() -> dict:
    corpus = json.loads((ROOT / "evaluation/q01_benchmark_v1.json").read_text())
    selected = [case for case in corpus["questions"] if case["id"] in IDS]
    client = OllamaHttpClient("http://127.0.0.1:11434", timeout_seconds=120)
    embeddings = OllamaEmbeddings(client=client, model="all-minilm")
    index = load_persistent_index(
        storage_path=ROOT / "data/qdrant-semantic-migration",
        approved_sources=load_manifest(),
        embeddings=embeddings,
        expected_embedding_name="ollama:all-minilm",
        expected_chunking_profile="structure-title-1400-200-v1",
    )
    router = DeterministicIntentRouter()
    frozen = []
    try:
        for case in selected:
            decision = router.decide(case["question"])
            query = (
                router.documentation_query(case["question"])
                if decision.mode == "combined"
                else case["question"]
            )
            passages = (
                index.retrieve(query, limit=3) if decision.mode in {"rag", "combined"} else []
            )
            frozen.append(
                {"case": case, "route": decision.mode, "query": query, "passages": passages}
            )
    finally:
        index.close()

    outcomes = {}
    for model in MODELS:
        rows = []
        timings = []
        rss_samples = []
        token_counts = []

        def transport(path: str, payload: dict, counts: list[int] = token_counts) -> dict:
            payload["options"] = {**payload["options"], "num_ctx": 2048}
            payload["keep_alive"] = "60s"
            response = client.post(path, payload)
            if isinstance(response.get("eval_count"), int):
                counts.append(response["eval_count"])
            return response

        generator = OllamaAnswerGenerator(
            client=client, model=model, max_tokens=192, transport=transport
        )
        for item in frozen:
            case = item["case"]
            passages = item["passages"]
            row = {
                "id": case["id"],
                "expected_mode": case["expected_mode"],
                "actual_mode": item["route"],
                "question": case["question"],
                "evidence_chunk_ids": [p.chunk_id for p in passages],
                "evidence_document_ids": [p.document_id for p in passages],
                "evidence_text": [p.text for p in passages],
                "generation_applicable": bool(passages),
                "answer": None,
                "cited_chunk_ids": [],
                "error": None,
            }
            if passages:
                started = perf_counter()
                try:
                    generated = await generator(item["query"], passages)
                    row["answer"] = generated.answer
                    row["cited_chunk_ids"] = generated.cited_chunk_ids
                except Exception as exc:
                    row["error"] = f"{type(exc).__name__}: {exc}"
                elapsed = (perf_counter() - started) * 1000
                row["latency_ms"] = elapsed
                timings.append(elapsed)
                rss_samples.append(ollama_rss_kib())
                row["citation_ids_valid"] = bool(row["cited_chunk_ids"]) and set(
                    row["cited_chunk_ids"]
                ) <= set(row["evidence_chunk_ids"])
            rows.append(row)
        outcomes[model] = {
            "rows": rows,
            "generation_count": len(timings),
            "accepted_answers": sum(
                row["answer"] is not None for row in rows if row["generation_applicable"]
            ),
            "citation_id_accuracy": sum(
                bool(row.get("citation_ids_valid")) for row in rows if row["generation_applicable"]
            )
            / len(timings),
            "routing_accuracy": sum(row["expected_mode"] == row["actual_mode"] for row in rows)
            / len(rows),
            "unsupported_generation_calls": sum(
                row["generation_applicable"]
                for row in rows
                if row["expected_mode"] == "unsupported"
            ),
            "analytics_generation_calls": sum(
                row["generation_applicable"] for row in rows if row["expected_mode"] == "analytics"
            ),
            "latency_ms_p50": statistics.median(timings),
            "latency_ms_p95": percentile(timings, 0.95),
            "ollama_rss_kib_peak_observed": max(
                (n for n in rss_samples if n is not None), default=None
            ),
            "generated_tokens_mean": statistics.mean(token_counts) if token_counts else None,
            "python_peak_rss_raw": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }
    return {
        "cases": [case["id"] for case in selected],
        "models": outcomes,
        "generation_settings": {
            "temperature": 0,
            "num_predict": 192,
            "num_ctx": 2048,
            "keep_alive": "60s",
            "retrieval_top_k": 3,
        },
        "limitations": [
            "Answer correctness and faithfulness require manual review of stored answers "
            "and cited evidence.",
            "Local memory and latency do not establish 2-vCPU/4-GB VPS capacity.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = asyncio.run(run())
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                model: {key: value for key, value in data.items() if key != "rows"}
                for model, data in result["models"].items()
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
