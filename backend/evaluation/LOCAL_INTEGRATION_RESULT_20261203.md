# Local integration result — 2026-12-03

**Decision: NO-GO for activation or deployment.** The local integrated profile wires the existing static ClickHouse catalog, deterministic routing with guarded all-minilm fallback, persistent Qdrant NASA retrieval (Top-K 3), and Qwen 2.5 0.5B generation. Production configuration was not changed. The local `.env` is ignored by Git; rollback is to restore the previous local environment values or omit `assistant_profile=local_integrated`.

## Changes and evidence

- `core/config.py` adds an opt-in `local_integrated` profile that validates the approved backend/model/routing combination. A passwordless ClickHouse reader is permitted only for the existing local development account on loopback; production still requires a password. The local account has SELECT-only grants on the published views.
- `rag/index.py` adds fixed NASA domain terms for FRP and VIIRS confidence retrieval. `llm/ollama.py` sends bounded verbatim source excerpts to Qwen and still validates citations against full retrieved passages. This did not eliminate all Qwen failures.
- `evaluation/run_local_integrated_api.py` calls the actual FastAPI chat endpoint and compares results with separately parameterized, read-only ClickHouse reference queries. Its per-case checks include route, exact operation, read-only trace, numeric parity, NASA citation URL, and unsupported-request safety.
- Case-level outputs are `local_integrated_api_20261203_v4.json`, `local_integration_standalone_holdout_result_v1.json`, and `local_integration_lir07_800_result_v1.json`. Earlier API runs remain preserved; the first run's reference SQL used an incorrect date comparison and was superseded by the corrected UTC query in v4.

## End-to-end API

Ten local cases covered English/Indonesian count, daily counts, FRP average, confidence category, English/Indonesian NASA RAG, combined analytics and RAG, clarification, and unsupported burned area. Nine returned HTTP 200; English FRP RAG returned HTTP 503 after Qwen produced an incomplete structured answer. Six analytics/combined cases used their exact expected operation and read-only trace parameters. The reference Riau September 2023 values were **687 detections**, **6.685851522690171 MW mean FRP**, and **14 high-confidence detections**; API values matched. The daily 30-day series summed to 687. Clarification and burned-area requests made no analytics query.

The Indonesian RAG answer cited approved NASA URLs but described confidence as a measure of “success,” which is not supported by the retrieved evidence. The combined answer gave the correct count and approved citations but conflated MODIS percentage confidence with the VIIRS categorical confidence field. Citation provenance passed; **manual evidence faithfulness failed** for these answers. The current overlap-based grounding check does not detect those semantic errors. No label or source data was changed to hide them.

End-to-end latency across the ten sequential local cases was **p50 0.98 s, p95 19.05 s**; the Indonesian RAG case took 19.05 s and the failed English RAG case 5.93 s. Python process CPU time was **2.02 s** and peak RSS **148,357,120 bytes (~141.5 MiB)**. Local Ollama `/api/ps` reported all-minilm loaded size **49,387,928 bytes** and Qwen loaded size **486,067,403 bytes** (about **535 MB** combined model sizes). A process snapshot showed ClickHouse server RSS about **99 MB** and CPU about **2.8%** at that instant. The Ollama process RSS/CPU was not visible through the available process snapshot, and no swap or 2-vCPU/4-GB VPS measurement was performed. These local Mac measurements do not certify the VPS resource gate.

## Routing

The frozen, self-authored 16-case standalone holdout has no normalized exact-question overlap with the 800-case corpus or intent examples. It is **not independently reviewed** and is too small for per-intent release approval. Guarded routing scored **56.25% route accuracy, 0.553 macro-F1, 40% exact-operation accuracy on supported cases, zero unsupported false accepts, p95 24.39 ms**. The deterministic baseline scored **75% route accuracy, 0.739 macro-F1, 40% exact-operation accuracy** on the same cases. The guarded candidate therefore regressed on this provisional set; no tuning was performed after freezing it.

The unchanged 800-case development/shadow suite scored **85% full-suite route accuracy, 0.885 macro-F1, 80% exact-operation accuracy on supported cases, zero unsupported false accepts, p95 51.05 ms**. Its 680 standalone cases scored **100% route accuracy**; its 120 history-dependent follow-ups scored **0%**, reflecting the separately documented unsupported history capability. The deterministic full-suite baseline scored **80.25% route accuracy**. All original case labels and outputs remain intact.

## Regression and release gates

Backend `pytest -q` passed with one existing skip; Ruff `check .` passed. Ruff format check passed for all seven changed Python files. Frontend Vitest passed **17 files/91 tests**; ESLint, TypeScript typecheck, and Next.js build passed. An initial TypeScript run raced with the build's generated `.next/types` files; the sequential rerun passed.

The unchanged release criteria remain unmet: the fresh standalone check regressed and lacks independent truth review; the full-suite history cases fail; Qwen RAG correctness and faithfulness fail; end-to-end p95 exceeds 10 s; and CPU/RAM/swap behavior has not been measured on the target VPS. Guarded semantic routing remains disabled in production. No deployment or exported-data modification occurred.
