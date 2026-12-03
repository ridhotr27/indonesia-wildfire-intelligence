"""Paired local NASA retrieval comparison over already indexed source snapshots."""

from __future__ import annotations

import argparse
import json
import resource
import statistics
from pathlib import Path
from time import perf_counter
from urllib.parse import urlparse

from wildfire_api.llm.ollama import OllamaEmbeddings, OllamaHttpClient
from wildfire_api.rag.index import load_manifest
from wildfire_api.rag.persistence import load_persistent_index

ROOT = Path(__file__).resolve().parents[1]


def measure(index, questions: list[dict], *, top_k: int) -> dict:
    rows = []
    times = []
    for question in questions:
        started = perf_counter()
        passages = index.retrieve(question["question"], limit=top_k)
        times.append((perf_counter() - started) * 1000)
        observed = [passage.document_id for passage in passages]
        relevant = set(question["relevant_documents"])
        first = next(
            (rank for rank, document_id in enumerate(observed, 1) if document_id in relevant), None
        )
        evidence = " ".join(passage.text.casefold() for passage in passages)
        citations_valid = all(
            urlparse(str(passage.url)).hostname in {"www.earthdata.nasa.gov", "earthdata.nasa.gov"}
            and passage.content_hash
            and passage.untrusted_content
            for passage in passages
        )
        rows.append(
            {
                "id": question["id"],
                "observed_document_ids": observed,
                "recalled": first is not None,
                "reciprocal_rank": 1 / first if first else 0.0,
                "support_terms_present": all(
                    term.casefold() in evidence for term in question["support_terms"]
                ),
                "citation_metadata_valid": citations_valid,
                "retrieved_characters": sum(len(passage.text) for passage in passages),
            }
        )
    return {
        "question_count": len(rows),
        "recall_at_k": statistics.mean(row["recalled"] for row in rows),
        "mrr_at_k": statistics.mean(row["reciprocal_rank"] for row in rows),
        "support_term_rate": statistics.mean(row["support_terms_present"] for row in rows),
        "citation_metadata_valid_rate": statistics.mean(
            row["citation_metadata_valid"] for row in rows
        ),
        "mean_retrieved_characters": statistics.mean(row["retrieved_characters"] for row in rows),
        "latency_ms_p50": statistics.median(times),
        "latency_ms_p95": sorted(times)[round((len(times) - 1) * 0.95)],
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hashing-index", type=Path, default=ROOT / "data/qdrant-local-hashing")
    parser.add_argument("--semantic-index", type=Path, default=ROOT / "data/qdrant-lir08")
    parser.add_argument("--benchmark", type=Path, default=ROOT / "evaluation/q01_benchmark_v1.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    questions = [
        q
        for q in json.loads(args.benchmark.read_text())["questions"]
        if q.get("relevant_documents")
    ]
    sources = load_manifest()
    semantic_embedding = OllamaEmbeddings(
        client=OllamaHttpClient("http://127.0.0.1:11434", 60.0), model="all-minilm"
    )
    before_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    hashing = load_persistent_index(
        storage_path=args.hashing_index,
        approved_sources=sources,
        expected_embedding_name="local-hashing-v1",
        retrieval_profile="hybrid_rrf",
    )
    try:
        old = measure(hashing, questions, top_k=args.top_k)
    finally:
        hashing.close()
    semantic = load_persistent_index(
        storage_path=args.semantic_index,
        approved_sources=sources,
        embeddings=semantic_embedding,
        expected_embedding_name="ollama:all-minilm",
        retrieval_profile="hybrid_rrf",
        expected_chunking_profile="structure-title-1400-200-v1",
    )
    try:
        new = measure(semantic, questions, top_k=args.top_k)
    finally:
        semantic.close()
    result = {
        "benchmark": str(args.benchmark),
        "top_k": args.top_k,
        "hashing": old,
        "semantic": new,
        "process_peak_rss_raw": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "process_peak_rss_delta_raw": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        - before_rss,
        "limitations": [
            "Existing indexes have different source snapshots and chunking profiles; "
            "this is not an embedding-only ablation.",
            "Support terms and citation metadata are proxies, not manual answer "
            "faithfulness or citation claim audits.",
            "RSS excludes the external Ollama process and is not a 2-vCPU/4-GB VPS measurement.",
        ],
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: {m: v for m, v in value.items() if m != "rows"}
                for k, value in result.items()
                if k in {"hashing", "semantic"}
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
