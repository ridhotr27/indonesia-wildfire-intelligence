"""Guard the paired-generation evaluation protocol and its safety boundaries."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULT = ROOT / "evaluation/gemma3_270m_paired_generation_20261203.json"


def test_models_share_frozen_evidence_and_skip_non_generation_routes() -> None:
    result = json.loads(RESULT.read_text())
    qwen = result["models"]["qwen2.5:0.5b"]["rows"]
    gemma = result["models"]["gemma3:270m"]["rows"]
    assert len(qwen) == len(gemma) == 11
    assert result["generation_settings"] == {
        "temperature": 0,
        "num_predict": 192,
        "num_ctx": 2048,
        "keep_alive": "60s",
        "retrieval_top_k": 3,
    }
    for first, second in zip(qwen, gemma, strict=True):
        assert first["id"] == second["id"]
        assert first["question"] == second["question"]
        assert first["evidence_chunk_ids"] == second["evidence_chunk_ids"]
        assert first["evidence_text"] == second["evidence_text"]
        if first["expected_mode"] in {"analytics", "unsupported"}:
            assert not first["generation_applicable"]
            assert not second["generation_applicable"]
            assert first["answer"] is second["answer"] is None
        else:
            assert first["generation_applicable"] and second["generation_applicable"]
        for row in (first, second):
            assert set(row["cited_chunk_ids"]) <= set(row["evidence_chunk_ids"])
